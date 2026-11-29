"""Recompute the sealed canonical repeat and run v11 Phase 2 readback."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import os
from pathlib import Path
import sys
from time import perf_counter

THREADS = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "BLIS_NUM_THREADS",
           "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS", "GOTO_NUM_THREADS")
for variable in THREADS:
    os.environ[variable] = "1"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd

from slam_reliability.c_v7 import DualModeState, dual_mode_step
from slam_reliability.c_v9 import PROFILES
from slam_reliability.contracts.dataset import read_split, verified
from slam_reliability.contracts.environment import assert_v10_environment
from slam_reliability.contracts.pose import canonical
from slam_reliability.dataset_v9 import sha256_file
from slam_reliability.evaluation.artifacts import bundle, manifest, read_json, write_json
from slam_reliability.evaluation.calibration import frozen_adapters
from slam_reliability.evaluation.matrix import models
from slam_reliability.evaluation.recordings import iter_sparse
from slam_reliability.v11.candidates import (
    ALL, ONLINE, baseline_checks, candidate_context, common_context, diagnostic_endpoints,
    distance, online_endpoints, residuals,
)
from slam_reliability.v11.evidence import USECOLS
from slam_reliability.v11.oracles import endpoint_loss

V10 = ROOT / "results/v10_baselines"
RESULTS = ROOT / "results/v11_validity_risk_value"
SPLIT = "63ae668b8a4cf50f8e2d3ede15d57e175eb5c47628e3f22339ddbfd48f8dc3cd"
RAW = "42ead6c62b2a5ba17652a13c4ab82b59f718120e1d0aed94a1eafe4a60f6b956"
FREEZE = "7e70138add55ab09b48f6275bc6d6d2d4a2c55231dc8d3a39f862e69e49ae878"
KEY = ["sequence", "pair"]


def csv(path, frame):
    options = {"method": "gzip", "mtime": 0, "compresslevel": 6} if path.suffix == ".gz" else None
    frame.to_csv(path, index=False, lineterminator="\n", float_format="%.17g", compression=options)


def read_csv(path):
    return pd.read_csv(path, float_precision="round_trip", keep_default_na=False, na_values=[""])


def encoded(pose):
    return "" if pose is None else canonical(pose.tolist())


def load_sources():
    protocol = read_json(ROOT / "protocol_v11.json")
    acquisition = verified(read_json(V10 / "data/ACQUISITION_AND_READINESS_RECEIPT.json"))
    if acquisition["sealed_split_sha256"] != SPLIT or protocol["canonical_repeat"] != [11, 101]:
        raise ValueError("canonical split or repeat changed")
    freeze = read_json(V10 / "freeze/BASELINE_FREEZE_RECEIPT.json")
    raw = read_json(V10 / "data/RAW_ARTIFACT_MANIFEST.json")
    verified(raw)
    verified(freeze)
    if (freeze["sha256"], freeze["split_sha256"], raw["sha256"]) != (FREEZE, SPLIT, RAW):
        raise ValueError("v10 freeze or raw manifest changed")
    adapter = frozen_adapters(freeze["config"])["mask_lm_frozen"]
    if adapter.receipt.sha256 != freeze["config_hashes"]["mask_lm_frozen"]:
        raise ValueError("mask-LM configuration changed")
    records, expected, sources = [], [], []
    for role, folder, group in (("calibration", "calibration", "v10_calibration"),
                                 ("blind", "sparse_blind", "v10_blind_reused_in_phase_1")):
        seal, selected = read_split(V10 / "split/manifest.json", role)
        if seal != SPLIT or sorted(r["canonical_id"] for r in selected) != sorted(protocol["development_only"][group]):
            raise ValueError("recording outside phase 2 split")
        records.extend(selected)
        path = V10 / folder / "pair_rows.csv"
        file = next(item for item in raw["files"] if item["path"] == path.relative_to(ROOT).as_posix())
        if path.stat().st_size != file["bytes"] or sha256_file(path) != file["sha256"]:
            raise ValueError(f"frozen matrix changed: {folder}")
        sources.append(file)
        names = {"no_correction": "N", freeze["selection"]["mask_lm"]: "M"} if role == "calibration" else {
            "no_correction": "N", "mask_lm_frozen": "M", "half": "H", "full": "F",
            "dual_balanced": "balanced", "dual_gain": "gain"}
        with pd.read_csv(path, usecols=USECOLS + ["inliers"], chunksize=8192, keep_default_na=False,
                         float_precision="round_trip") as chunks:
            parts = [part[(part.label_seed == 11) & (part.sampler_seed == 101) & part.method.isin(names)]
                     for part in chunks]
        block = pd.concat(parts).replace({"method": names})
        expected_keys = pd.MultiIndex.from_product([[r["canonical_id"] for r in selected],
                                                     range(1, 240), names.values()])
        actual = pd.MultiIndex.from_frame(block[[*KEY, "method"]])
        if not actual.is_unique or len(actual) != len(expected_keys) or not expected_keys.isin(actual).all():
            raise ValueError("incomplete canonical v10 comparison schedule")
        expected.append(block)
    return records, pd.concat(expected), sources, adapter.config.lm_iterations


def verify_frozen(rows, endpoints, modes, p, ref, seed):
    for row in rows.itertuples():
        action = modes.get(row.method, row.method)
        # The frozen profiles explicitly return an invalid H pose on mode N.
        e = endpoints["H" if row.method in modes and action == "N" else action]
        loss = float(endpoint_loss(e.pose, ref)) if ref is not None and e.pose is not None else 1.
        if (row.input_sha256 != p.input_sha256 or row.reference != encoded(ref)
                or row.rng_seed != seed or row.reference_valid != (ref is not None)
                or row.pose != encoded(e.pose) or row.pose_valid != (e.pose is not None)
                or row.failure_reason != e.reason or row.inliers != e.mask.sum()
                or (row.method in modes and row.mode != action)
                or not np.isclose(loss, row.pose_loss, rtol=1e-9, atol=1e-12)):
            raise ValueError(f"v10 readback mismatch at {row.sequence}/{row.pair}/{row.method}: "
                             f"input={row.input_sha256 == p.input_sha256} pose={row.pose == encoded(e.pose)} "
                             f"mask={row.inliers}/{e.mask.sum()} reason={row.failure_reason}/{e.reason}")


def record_run(record, expected, iterations):
    assert_v10_environment()
    name = record["canonical_id"]
    if sha256_file(record["source_archive"]) != record["archive_sha256"]:
        raise ValueError("archive changed since sealing")
    subset = read_json(Path(record["root"]) / "subset_manifest.json")
    verified(subset)
    if subset["sha256"] != record["subset_manifest_sha256"]:
        raise ValueError("subset manifest changed")
    model = models()[11]
    rows, pairs = [], []
    states = {k: DualModeState() for k in ("balanced", "gain")}
    previous = {}
    frozen = dict(tuple(expected.groupby("pair")))
    for i, p, f, ref, frontend in iter_sparse(record):
        seed = 101 * 1000003 + i
        online, schedule, sched_time, pred_time = online_endpoints(p, f, model, seed, iterations)
        base, full = online["N"], online["F"]
        modes = {k: dual_mode_step(online["H"].pose, full.pose, state, PROFILES[k].config())[0]
                 for k, state in states.items()}
        verify_frozen(frozen[i], online, modes, p, ref, seed)
        start = perf_counter()
        base_res = residuals(p, p.image_points, base.pose)
        checks = baseline_checks(p, base)
        check_time = perf_counter() - start
        common = {**checks, **common_context(p, base, full, schedule)}
        prior = {f"previous_{k}": previous.get(k, np.nan)
                 for k in ("motion_m", "residual_median_px", "inlier_fraction", "balanced_duration")}
        previous = dict(motion_m=common["baseline_motion_m"],
                        residual_median_px=np.median(base_res[base.mask]) if base.mask.any() else np.nan,
                        inlier_fraction=base.mask.mean() if len(base.mask) else np.nan,
                        balanced_duration=states["balanced"].mode_duration)
        pair = dict(sequence=name, pair=i, label_seed=11, sampler_seed=101, rng_seed=seed,
                    input_sha256=p.input_sha256, reference=encoded(ref), reference_valid=ref is not None,
                    balanced_mode=modes["balanced"], gain_mode=modes["gain"], v10_role=record["role"])
        pairs.append({**pair, **common, **prior})
        if ref is None:
            continue
        diagnostic, true_time = diagnostic_endpoints(p, f, base, schedule, iterations)
        for action, e in {**online, **diagnostic}.items():
            start = perf_counter()
            features = candidate_context(p, e, base, base_res)
            feature_time = perf_counter() - start
            dt, dr = distance(e.pose, ref)
            shared = frontend + sched_time
            if action not in ("F", "TF", "N"):
                shared += base.seconds
            correction_time = 0 if action in ("N", "M") else pred_time if action in ONLINE else true_time
            rows.append(dict(sequence=name, pair=i, action=action, label_seed=11, sampler_seed=101,
                             input_sha256=p.input_sha256, pose=encoded(e.pose), failure_reason=e.reason,
                             mask_hex=np.packbits(e.mask, bitorder="little").tobytes().hex(),
                             mask_length=len(e.mask), hypothesis=e.hypothesis,
                             loss=1. if e.pose is None else float(endpoint_loss(e.pose, ref)),
                             translation_error_m=dt, rotation_error_rad=dr,
                             frontend_s=frontend, schedule_s=sched_time, correction_s=correction_time,
                             solver_stage_s=e.seconds, candidate_s=shared + correction_time + e.seconds,
                             baseline_check_s=check_time, candidate_check_s=feature_time, **features))
    if [row["pair"] for row in pairs] != list(range(1, 240)):
        raise ValueError("recomputation skipped a physical pair")
    return name, pd.DataFrame(rows), pd.DataFrame(pairs)


def validate_alignment(rows, pairs):
    index = pairs.set_index(KEY, verify_integrity=True)
    covered = index[index.reference_valid]
    expected = pd.MultiIndex.from_tuples([(*key, a) for key in covered.index for a in ALL])
    actual = rows.set_index([*KEY, "action"], verify_integrity=True)
    if len(actual) != len(expected) or not expected.isin(actual.index).all():
        raise ValueError("missing or unexpected candidate")
    hashes = covered.input_sha256.reindex(actual.index.droplevel("action"))
    if not np.array_equal(hashes, actual.input_sha256):
        raise ValueError("candidate input hash mismatch")
    invalid = actual.valid.eq(0)
    if (not actual.loss.map(np.isfinite).all() or not actual.loc[invalid, "loss"].eq(1.).all()
            or not np.array_equal(invalid, actual.failure_reason.fillna("").ne(""))
            or not np.array_equal(invalid, actual.pose.fillna("").eq(""))):
        raise ValueError("invalid candidate loss or failure receipt")


def candidates(destination, workers):
    env = assert_v10_environment()
    if workers not in (1, 2):
        raise ValueError("one or two workers required")
    records, expected, sources, iterations = load_sources()
    with bundle(destination / "candidates") as stage:
        blocks = []
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(record_run, r, expected[expected.sequence == r["canonical_id"]], iterations)
                       for r in records]
            for future in as_completed(futures):
                block = future.result()
                blocks.append(block)
                print(f"{block[0]}: {len(block[1])} candidates", flush=True)
        rows = pd.concat([b[1] for b in sorted(blocks)], ignore_index=True)
        pairs = pd.concat([b[2] for b in sorted(blocks)], ignore_index=True)
        validate_alignment(rows, pairs)
        csv(stage / "canonical.csv.gz", rows)
        csv(stage / "pairs.csv.gz", pairs)
        write_json(stage / "receipt.json", manifest(
            stage, evidence_role="development_only", canonical_repeat=[11, 101], split_sha256=SPLIT,
            freeze_sha256=FREEZE, raw_manifest_sha256=RAW, raw_sources=sources,
            model_sha256=sha256_file(ROOT / "results/v9_models/frozen_functional_seed_11.npz"),
            injection_source_sha256=sha256_file(ROOT / "experiments/run_rgbd_c.py"),
            environment={k: env[k] for k in ("python_version", "virtual_environment_name", "packages", "lock_sha256")},
            threads={v: os.environ[v] for v in THREADS}, workers=workers,
            sources=[{k: r[k] for k in ("canonical_id", "role", "archive_sha256", "source_content_sha256",
                                         "subset_manifest_sha256")} for r in records],
            verified_v10_method_rows=len(expected), scheduled=len(pairs), covered=int(pairs.reference_valid.sum()),
            candidate_rows=len(rows), invalid=int(rows.valid.eq(0).sum())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["candidates", "analyze", "all"])
    parser.add_argument("--workers", type=int, choices=(1, 2), default=2)
    parser.add_argument("--output", type=Path, default=RESULTS, help="Use a fresh directory for reproduction")
    args = parser.parse_args()
    assert_v10_environment()
    if args.stage in ("all", "candidates"):
        candidates(args.output, args.workers)
    if args.stage in ("all", "analyze"):
        from slam_reliability.v11.phase2_analysis import analyze
        analyze(args.output)
