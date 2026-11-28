#!/usr/bin/env python3
"""Frozen v9 pairwise/trajectory evaluation on sealed independent recordings.

The script is deliberately inert when the sealed manifest has no blind records.
It evaluates controlled injected pixel bias only and does not claim natural-bias
correction. All profiles and thresholds are imported from the frozen v9 code.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.run_rgbd_c import TRUE_COEFFICIENTS, correction_features
from experiments.run_v7_trajectory import compose
from slam_reliability.c_v3 import scheduled_pnp, subset_schedule
from slam_reliability.c_v5 import hysteresis_refinement
from slam_reliability.c_v7 import pose_loss, valid_pose
from slam_reliability.c_v9 import PROFILES, run_profile, frozen_receipt, evaluate_accuracy_gate
from slam_reliability.rgbd_backend import RGBDSequence, invert_pose, reference_poses

LABEL_SEEDS = [11, 23, 37]
SAMPLER_SEEDS = [101, 211]
METHODS = [
    "no_correction", "legacy_contrast", "legacy_robust", "half", "full",
    "extra_ransac", "dual_conservative", "dual_balanced", "dual_gain",
]


def load_models(seed: int) -> dict[str, np.ndarray]:
    p = ROOT / "results/v9_models" / f"frozen_functional_seed_{seed}.npz"
    with np.load(p, allow_pickle=False) as z:
        return {k: np.asarray(z[k], float) for k in z.files}


def eval_record(record: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    root = Path(record["root"])
    seq = RGBDSequence(root, use_cache=True)
    gt = reference_poses(root, [x.timestamp for x in seq.features])
    per_run = []
    pair_rows = []
    for label_seed in LABEL_SEEDS:
        model = load_models(label_seed)
        for sampler_seed in SAMPLER_SEEDS:
            refs, base, half, full = [], [], [], []
            legacy_contrast, legacy_robust, extra = [], [], []
            seconds = {m: 0.0 for m in METHODS}
            for current in range(1, len(seq.features)):
                match = seq.matches(current - 1, current)
                f = correction_features(match.source_pixels, match.points, 1.0)
                injected = np.asarray(match.pixels, float) + f @ TRUE_COEFFICIENTS
                ids = np.arange(len(match.points), dtype=np.int64)
                schedule = subset_schedule(ids, sampler_seed * 1000003 + current, hypotheses=48, sample_size=6)
                schedule_extra = subset_schedule(ids, sampler_seed * 1000003 + current, hypotheses=144, sample_size=6)
                reference = invert_pose(gt[current - 1]) @ gt[current] if gt[current - 1] is not None and gt[current] is not None else np.full((4, 4), np.nan)
                refs.append(reference)

                t0 = time.perf_counter(); bpose, bmask, binfo = scheduled_pnp(match.points, injected, schedule, correspondence_ids=ids); seconds["no_correction"] += time.perf_counter() - t0
                corrected_full = injected - f @ model["beta_functional_nominal"]
                t0 = time.perf_counter(); fpose, _, _ = scheduled_pnp(match.points, corrected_full, schedule, correspondence_ids=ids); seconds["full"] += time.perf_counter() - t0
                corrected_half = injected - .5 * (f @ model["beta_functional_nominal"])
                t0 = time.perf_counter()
                if bpose is None:
                    hpose = None
                else:
                    hpose, _, _ = hysteresis_refinement(match.points, corrected_half, bpose, bmask, tau_in=3.0, tau_out=4.0)
                seconds["half"] += time.perf_counter() - t0

                cpx = injected - f @ model["beta_legacy_contrast"]
                t0 = time.perf_counter(); cpose, _, _ = scheduled_pnp(match.points, cpx, schedule, correspondence_ids=ids); seconds["legacy_contrast"] += time.perf_counter() - t0
                rpx = injected - f @ model["beta_legacy_robust"]
                t0 = time.perf_counter(); rpose, _, _ = scheduled_pnp(match.points, rpx, schedule, correspondence_ids=ids); seconds["legacy_robust"] += time.perf_counter() - t0
                t0 = time.perf_counter(); epose, _, _ = scheduled_pnp(match.points, injected, schedule_extra, correspondence_ids=ids); seconds["extra_ransac"] += time.perf_counter() - t0
                base.append(bpose); half.append(hpose); full.append(fpose)
                legacy_contrast.append(cpose); legacy_robust.append(rpose); extra.append(epose)

            outputs: dict[str, tuple[list, list[str] | None, int]] = {
                "no_correction": (base, None, 0), "half": (half, None, 0), "full": (full, None, 0),
                "legacy_contrast": (legacy_contrast, None, 0), "legacy_robust": (legacy_robust, None, 0),
                "extra_ransac": (extra, None, 0),
            }
            for profile in PROFILES:
                poses, modes, _, state = run_profile(half, full, profile)
                outputs[f"dual_{profile}"] = (poses, modes, state.switches)
            base_loss = np.asarray([pose_loss(p, r) for p, r in zip(base, refs)], float)
            valid_ref = np.asarray([valid_pose(r) for r in refs])
            base_sum = max(float(base_loss[valid_ref].sum()), 1e-30)
            base_traj, _ = compose(base, np.asarray(refs), None, None)
            for method, (poses, modes, switches) in outputs.items():
                loss = np.asarray([pose_loss(p, r) for p, r in zip(poses, refs)], float)
                delta = loss[valid_ref] - base_loss[valid_ref]
                traj, _ = compose(poses, np.asarray(refs), modes, None)
                row = {
                    "sequence": record["name"], "label_seed": label_seed, "sampler_seed": sampler_seed,
                    "method": method, "pairs": int(valid_ref.sum()),
                    "pair_gain": float(-delta.sum() / base_sum),
                    "pair_harm": float(np.mean(delta > 1e-12)),
                    "pair_severe": float(np.mean(delta > 1e-3)),
                    "translation_drift_reduction": float(1 - traj["translation_rmse_m"] / base_traj["translation_rmse_m"]),
                    "rotation_drift_reduction": float(1 - traj["rotation_rmse_deg"] / base_traj["rotation_rmse_deg"]),
                    "estimator_failures": int(traj["failures"]),
                    "full_fraction": float(np.mean(np.asarray(modes) == "F")) if modes is not None else (1.0 if method in {"full", "legacy_contrast", "legacy_robust"} else 0.0),
                    "mode_switches": int(switches), "seconds": float(seconds.get(method, np.nan)),
                }
                per_run.append(row)
                for pos, (p, r, l, bl) in enumerate(zip(poses, refs, loss, base_loss)):
                    pair_rows.append({
                        "sequence": record["name"], "label_seed": label_seed, "sampler_seed": sampler_seed,
                        "pair_position": pos, "method": method, "pose_valid": valid_pose(p),
                        "reference_valid": valid_pose(r), "pose_loss": l, "baseline_loss": bl,
                        "harm": bool(l - bl > 1e-12), "severe": bool(l - bl > 1e-3),
                        "mode": None if modes is None else modes[pos],
                    })
    return pd.DataFrame(per_run), pd.DataFrame(pair_rows)


def aggregate(runs: pd.DataFrame):
    record = runs.groupby(["sequence", "method"], as_index=False).agg(
        pair_gain=("pair_gain", "mean"), pair_harm=("pair_harm", "mean"),
        pair_severe=("pair_severe", "mean"), translation_drift_reduction=("translation_drift_reduction", "mean"),
        rotation_drift_reduction=("rotation_drift_reduction", "mean"), estimator_failures=("estimator_failures", "mean"),
        full_fraction=("full_fraction", "mean"), mode_switches=("mode_switches", "mean"), seconds=("seconds", "mean"),
    )
    summary = record.groupby("method", as_index=False).agg(
        records=("sequence", "count"), pair_gain=("pair_gain", "mean"), worst_pair_gain=("pair_gain", "min"),
        pair_harm=("pair_harm", "mean"), pair_severe=("pair_severe", "mean"),
        translation_drift_reduction=("translation_drift_reduction", "mean"),
        rotation_drift_reduction=("rotation_drift_reduction", "mean"),
        estimator_failures=("estimator_failures", "sum"), full_fraction=("full_fraction", "mean"),
        mode_switches=("mode_switches", "mean"), seconds=("seconds", "mean"),
    )
    return record, summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, default=ROOT / "data_v9/split_manifest.json")
    ap.add_argument("--output", type=Path, default=ROOT / "results/v9_blind")
    args = ap.parse_args(); args.output.mkdir(parents=True, exist_ok=True)
    if not args.manifest.exists():
        payload = {"status": "no-go", "reason": "sealed split manifest unavailable", "blind_test": False}
        (args.output / "completion.json").write_text(json.dumps(payload, indent=2) + "\n")
        print(json.dumps(payload, indent=2)); return
    manifest = json.loads(args.manifest.read_text())
    blind = [r for r in manifest["records"] if r.get("role") == "blind" and r.get("eligible", True)]
    if len(blind) < 6:
        payload = {"status": "no-go", "reason": "fewer than six eligible independent blind recordings", "blind_records": len(blind), "blind_test": False}
        (args.output / "completion.json").write_text(json.dumps(payload, indent=2) + "\n")
        print(json.dumps(payload, indent=2)); return
    runs, pairs = [], []
    for record in blind:
        r, p = eval_record(record); runs.append(r); pairs.append(p)
    runs = pd.concat(runs, ignore_index=True); pairs = pd.concat(pairs, ignore_index=True)
    record, summary = aggregate(runs)
    runs.to_csv(args.output / "run_metrics.csv", index=False); pairs.to_csv(args.output / "pair_rows.csv", index=False)
    record.to_csv(args.output / "record_metrics.csv", index=False); summary.to_csv(args.output / "summary.csv", index=False)
    rows = {m: record[record.method == m].to_dict("records") for m in record.method.unique()}
    gate = evaluate_accuracy_gate(rows["dual_balanced"], rows["half"], rows["full"])
    payload = {"status": "pass" if gate.passed else "no-go", "blind_test": True, "profiles": frozen_receipt(), "gate": {"passed": gate.passed, "checks": dict(gate.checks), "details": dict(gate.details)}}
    (args.output / "completion.json").write_text(json.dumps(payload, indent=2) + "\n")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
