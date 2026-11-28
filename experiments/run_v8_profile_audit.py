#!/usr/bin/env python3
"""Frozen v8 policy regression and stochastic seed/sampler stress audit."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from slam_reliability.c_v7 import pose_loss, valid_pose
from slam_reliability.c_v8 import PROFILES, run_profile, frozen_receipt
from experiments.run_v7_trajectory import compose

RECORDS = ["desk2", "room", "plant", "fr1_teddy", "fr2_xyz", "fr2_desk"]
METHODS = ["no_correction", "half", "full", "dual_conservative", "dual_balanced", "dual_gain"]


def load_record(cache_root: Path, tag: str):
    z = np.load(cache_root / f"{tag}.npz")
    return {k: z[k] for k in z.files}


def evaluate_run(tag, z, si, ki):
    seed = int(z["label_seeds"][si])
    sampler = int(z["sampler_seeds"][ki])
    refs = z["references"]
    base = z["baseline"][si, ki]
    half = z["half"][si, ki]
    full = z["full"][si, ki]
    outputs = {
        "no_correction": (list(base), None, 0),
        "half": (list(half), None, 0),
        "full": (list(full), None, 0),
    }
    for name in PROFILES:
        poses, modes, diagnostics, state = run_profile(list(half), list(full), name)
        outputs[f"dual_{name}"] = (poses, modes, state.switches)

    base_losses = np.asarray([pose_loss(p, r) for p, r in zip(base, refs)])
    valid = np.asarray([valid_pose(r) for r in refs])
    base_sum = float(np.sum(base_losses[valid]))
    base_traj, _ = compose(list(base), refs, None, None)
    rows = []
    for method, (poses, modes, switches) in outputs.items():
        losses = np.asarray([pose_loss(p, r) for p, r in zip(poses, refs)])
        delta = losses[valid] - base_losses[valid]
        traj, _ = compose(poses, refs, modes, None)
        rows.append({
            "sequence": tag,
            "label_seed": seed,
            "sampler_seed": sampler,
            "canonical": bool(seed == 11 and sampler == 101),
            "method": method,
            "pairs": int(valid.sum()),
            "pair_gain": float(-delta.sum() / max(base_sum, 1e-30)),
            "pair_harm": float(np.mean(delta > 1e-12)),
            "pair_severe": float(np.mean(delta > 1e-3)),
            "translation_drift_reduction": float(1 - traj["translation_rmse_m"] / base_traj["translation_rmse_m"]),
            "rotation_drift_reduction": float(1 - traj["rotation_rmse_deg"] / base_traj["rotation_rmse_deg"]),
            "failures": int(traj["failures"]),
            "full_fraction": float(np.mean(np.asarray(modes) == "F")) if modes is not None else (1.0 if method == "full" else 0.0),
            "mode_switches": int(switches),
        })
    return rows


def summarize(runs: pd.DataFrame, group_name: str):
    q = runs.copy()
    if group_name == "canonical":
        q = q[q.canonical]
    elif group_name == "stochastic_holdout":
        q = q[~q.canonical]
    elif group_name != "all":
        raise ValueError(group_name)
    per_record = q.groupby(["sequence", "method"], as_index=False).agg(
        pair_gain=("pair_gain", "mean"),
        pair_harm=("pair_harm", "mean"),
        pair_severe=("pair_severe", "mean"),
        translation_drift_reduction=("translation_drift_reduction", "mean"),
        rotation_drift_reduction=("rotation_drift_reduction", "mean"),
        full_fraction=("full_fraction", "mean"),
        mode_switches=("mode_switches", "mean"),
        runs=("label_seed", "count"),
    )
    summary = per_record.groupby("method", as_index=False).agg(
        records=("sequence", "count"),
        pair_gain=("pair_gain", "mean"),
        median_pair_gain=("pair_gain", "median"),
        worst_pair_gain=("pair_gain", "min"),
        pair_harm=("pair_harm", "mean"),
        pair_severe=("pair_severe", "mean"),
        translation_drift_reduction=("translation_drift_reduction", "mean"),
        rotation_drift_reduction=("rotation_drift_reduction", "mean"),
        full_fraction=("full_fraction", "mean"),
        mode_switches=("mode_switches", "mean"),
    )
    per_record.insert(0, "evaluation_group", group_name)
    summary.insert(0, "evaluation_group", group_name)
    return per_record, summary


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--cache", type=Path, default=ROOT / "results/v7_pair_cache")
    p.add_argument("--output", type=Path, default=ROOT / "results/v8_profiles")
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    rows = []
    for tag in RECORDS:
        z = load_record(args.cache, tag)
        for si in range(len(z["label_seeds"])):
            for ki in range(len(z["sampler_seeds"])):
                rows.extend(evaluate_run(tag, z, si, ki))
    runs = pd.DataFrame(rows)
    runs.to_csv(args.output / "run_metrics.csv", index=False)
    all_record = []
    all_summary = []
    for group in ("canonical", "stochastic_holdout", "all"):
        record, summary = summarize(runs, group)
        all_record.append(record)
        all_summary.append(summary)
    record = pd.concat(all_record, ignore_index=True)
    summary = pd.concat(all_summary, ignore_index=True)
    record.to_csv(args.output / "record_metrics.csv", index=False)
    summary.to_csv(args.output / "profile_summary.csv", index=False)

    canonical = summary[summary.evaluation_group == "canonical"].set_index("method")
    holdout = summary[summary.evaluation_group == "stochastic_holdout"].set_index("method")
    comparison = []
    for method in sorted(set(canonical.index) & set(holdout.index)):
        c, h = canonical.loc[method], holdout.loc[method]
        comparison.append({
            "method": method,
            "canonical_pair_gain": c.pair_gain,
            "holdout_pair_gain": h.pair_gain,
            "pair_gain_shift": h.pair_gain - c.pair_gain,
            "canonical_harm": c.pair_harm,
            "holdout_harm": h.pair_harm,
            "harm_shift": h.pair_harm - c.pair_harm,
            "canonical_translation": c.translation_drift_reduction,
            "holdout_translation": h.translation_drift_reduction,
            "canonical_rotation": c.rotation_drift_reduction,
            "holdout_rotation": h.rotation_drift_reduction,
        })
    pd.DataFrame(comparison).to_csv(args.output / "stochastic_holdout_comparison.csv", index=False)
    payload = {
        "status": "development-only stochastic stress audit",
        "blind_test": False,
        "records": RECORDS,
        "runs": int(len(runs)),
        "run_groups": int(runs[["sequence", "label_seed", "sampler_seed"]].drop_duplicates().shape[0]),
        "profiles": frozen_receipt(),
        "canonical_condition": {"label_seed": 11, "sampler_seed": 101},
        "holdout_conditions": 5,
    }
    (args.output / "completion.json").write_text(json.dumps(payload, indent=2) + "\n")
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
