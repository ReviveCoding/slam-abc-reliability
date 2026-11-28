"""Calibration-only grid, deterministic selection and split-bound freeze."""
from __future__ import annotations

from dataclasses import asdict
from functools import lru_cache
from itertools import product
import numpy as np
import pandas as pd

from ..baselines.opencv import OpenCVAdapter, PnPConfig, SOLVERS
from ..baselines.open3d import Open3DAdapter
from .artifacts import bundle, manifest, read_json, read_receipt, write_json
from .matrix import REPEATS, defaults, sparse_matrix
from .metrics import aggregate, aligned, runtime_complete

ORDER = ["severe_harm", "failures", "worst_record_loss", "record_equal_loss", "runtime"]


def preblind_receipt(destination):
    """Record the unselected grid when verification precedes independent acquisition."""
    if destination.exists():
        return read_receipt(destination, "BASELINE_FREEZE_RECEIPT.json")
    with bundle(destination) as stage:
        entries = registry()
        write_json(stage / "BASELINE_REGISTRY.json", entries)
        columns = ["solver", "candidate", "config_sha256", *ORDER]
        pd.DataFrame(columns=columns).to_csv(stage / "CALIBRATION_RESULTS.csv", index=False, lineterminator="\n")
        hashes = "".join(f"{r['sha256']}  {k}\n" for k, r in sorted(entries.items()))
        (stage / "CONFIG_HASHES.txt").write_text(hashes, encoding="utf-8", newline="\n")
        payload = manifest(stage, status="blocked_no_sealed_calibration", frozen=False, selection={},
                           calibration_records=0, config_hash_scope="registered defaults and candidates")
        write_json(stage / "BASELINE_FREEZE_RECEIPT.json", payload)
    return payload


def grid():
    candidates = {}
    for solver in SOLVERS:
        configs = ([PnPConfig(lm_iterations=n) for n in (20, 50)] if solver == "mask_lm" else
                   [PnPConfig(iterations=n, reprojection_px=px, confidence=.99, lm_iterations=lm)
                    for n, px, lm in product((100, 300), (2., 3., 4., 6., 8.), (20, 50))])
        for i, config in enumerate(configs):
            candidates[f"{solver}_c{i}"] = OpenCVAdapter(solver, config, "candidate")
    return candidates


def registry():
    adapters = {**defaults(), **grid()}
    adapters.update({f"open3d_{term}_{init}": Open3DAdapter(term, init)
                     for term, init in product(("color", "hybrid"), ("identity", "pnp"))})
    return {k: {**asdict(a.receipt), "sha256": a.receipt.sha256} for k, a in adapters.items()}


def score(record, adapters):
    rows = []
    for key, adapter in adapters.items():
        r = record[record.method == key]
        rows.append({"solver": adapter.solver, "candidate": key, "config_sha256": adapter.receipt.sha256,
                     "severe_harm": r.pair_severe.mean(), "failures": r.estimator_failures.sum(),
                     "worst_record_loss": r.mean_loss.max(), "record_equal_loss": r.mean_loss.mean(),
                     "runtime": r.end_to_end_seconds.mean()})
    return pd.DataFrame(rows)


def select(scores):
    candidates = grid()
    if (set(scores.candidate) != set(candidates) or scores.candidate.duplicated().any()
            or not np.isfinite(scores[ORDER]).all().all() or (scores[ORDER] < 0).any().any()
            or (scores.runtime <= 0).any()):
        raise ValueError("incomplete or invalid calibration grid")
    for row in scores.itertuples():
        a = candidates[row.candidate]
        if row.solver != a.solver or row.config_sha256 != a.receipt.sha256:
            raise ValueError("calibration configuration mismatch")
    best = scores.sort_values([*ORDER, "candidate"]).drop_duplicates("solver")
    return {r.solver: r.candidate for r in best.itertuples()}


def primary_tier1(scores, chosen):
    """Select the preregistered primary standard comparator using calibration only."""
    selected = scores[scores.apply(lambda r: chosen.get(r["solver"]) == r["candidate"], axis=1)]
    if len(selected) != len(SOLVERS) or set(selected.solver) != set(SOLVERS):
        raise ValueError("primary Tier-1 selection is incomplete")
    row = selected.sort_values([*ORDER, "candidate"]).iloc[0]
    return {"solver": row.solver, "candidate": row.candidate,
            "method": row.solver + "_frozen", "config_sha256": row.config_sha256,
            "selection_order": list(ORDER)}


def calibrate(folder, split_hash, records):
    if len(records) != 4 or any(r["role"] != "calibration" for r in records):
        raise ValueError("four sealed calibration records required")
    with bundle(folder) as stage:
        candidates = grid()
        raw = sparse_matrix(records, candidates, controls=False)
        _, record, _ = aggregate(raw)
        raw.to_csv(stage / "pair_rows.csv", index=False, lineterminator="\n")
        score(record, candidates).to_csv(stage / "CALIBRATION_RESULTS.csv", index=False, lineterminator="\n")
        write_json(stage / "BASELINE_REGISTRY.json", registry())
        write_json(stage / "calibration.json", manifest(stage, split_sha256=split_hash,
                   role="calibration", records=sorted(r["canonical_id"] for r in records)))


@lru_cache(maxsize=8)
def audit_calibration(folder):
    receipt = read_receipt(folder, "calibration.json")
    raw = pd.read_csv(folder / "pair_rows.csv", float_precision="round_trip", low_memory=False)
    candidates = grid()
    aligned(raw, {"no_correction", *candidates}, REPEATS)
    if (sorted(raw.sequence.unique()) != receipt["records"] or receipt["role"] != "calibration"
            or len(receipt["records"]) != 4 or not all(runtime_complete(r) for r in raw.itertuples())):
        raise ValueError("calibration records or runtime incomplete")
    scores = pd.read_csv(folder / "CALIBRATION_RESULTS.csv", float_precision="round_trip")
    chosen = select(scores)
    indexed = scores.set_index("candidate")
    entries = read_json(folder / "BASELINE_REGISTRY.json")
    for key, group in raw[raw.method != "no_correction"].groupby("method"):
        if set(group.config_sha256) != {entries[key]["sha256"]} or entries[key]["sha256"] != candidates[key].receipt.sha256:
            raise ValueError("calibration input config mismatch")
        valid = group[group.reference_valid]
        physical = valid.groupby(["sequence", "pair"])[["pose_loss", "baseline_loss", "pose_valid"]].mean()
        means = physical.pose_loss.groupby(level="sequence").mean()
        severe = physical.pose_loss - physical.baseline_loss > .001
        expected = [severe.groupby(level="sequence").mean().mean(), (1 - physical.pose_valid).sum(),
                    means.max(), means.mean(), group.groupby("sequence").end_to_end_seconds.mean().mean()]
        if not np.allclose(indexed.loc[key, ORDER].to_numpy(float), expected, atol=1e-12, rtol=1e-10):
            raise ValueError("calibration score readback mismatch")
    return receipt, chosen


def freeze(calibration, destination, split_hash, records):
    receipt, chosen = audit_calibration(calibration)
    if (receipt["split_sha256"] != split_hash or receipt["role"] != "calibration" or len(records) != 4
            or any(r["role"] != "calibration" for r in records)
            or receipt["records"] != sorted(r["canonical_id"] for r in records)):
        raise ValueError("freeze requires calibration evidence from the same split")
    candidates = grid()
    scores = pd.read_csv(calibration / "CALIBRATION_RESULTS.csv", float_precision="round_trip")
    primary = primary_tier1(scores, chosen)
    with bundle(destination) as stage:
        config = {s: asdict(candidates[k].config) for s, k in chosen.items()}
        adapters = frozen_adapters(config)
        hashes = {k: a.receipt.sha256 for k, a in adapters.items()}
        (stage / "CONFIG_HASHES.txt").write_text("".join(f"{v}  {k}\n" for k, v in sorted(hashes.items())),
                                               encoding="utf-8", newline="\n")
        write_json(stage / "BASELINE_FREEZE_RECEIPT.json", manifest(stage, split_sha256=split_hash,
                   calibration_sha256=receipt["sha256"], selection=chosen, primary_tier1=primary,
                   config=config, config_hashes=hashes, selection_order=ORDER))


def frozen_adapters(config):
    if set(config) != set(SOLVERS):
        raise ValueError("incomplete frozen configurations")
    return {s + "_frozen": OpenCVAdapter(s, PnPConfig(**options), "frozen") for s, options in config.items()}


def load_frozen(root, split_hash):
    receipt = read_receipt(root / "freeze", "BASELINE_FREEZE_RECEIPT.json")
    calibration, chosen = audit_calibration(root / "calibration")
    if (receipt["split_sha256"] != split_hash or calibration["split_sha256"] != split_hash
            or receipt["calibration_sha256"] != calibration["sha256"]):
        raise ValueError("freeze belongs to a different split or calibration")
    expected = {key: asdict(grid()[candidate].config) for key, candidate in chosen.items()}
    scores = pd.read_csv(root / "calibration" / "CALIBRATION_RESULTS.csv", float_precision="round_trip")
    primary = primary_tier1(scores, chosen)
    if (receipt["selection"] != chosen or receipt["config"] != expected
            or receipt.get("primary_tier1") != primary):
        raise ValueError("freeze differs from calibration selection")
    adapters = frozen_adapters(receipt["config"])
    if receipt["config_hashes"] != {k: a.receipt.sha256 for k, a in adapters.items()}:
        raise ValueError("frozen configuration or library version changed")
    return adapters, receipt["sha256"]
