"""Run the preregistered B synthetic pilot, saving raw evidence and model weights."""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys
import time
from dataclasses import asdict
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from slam_reliability.b_policy import (
    Config, State, FixedPolicy, DirectValuePolicy, OccupancyValuePolicy,
    QuadraticRegressor, generate_stream, rollout, collect_pairs,
    repeated_intervention_counterexample, usable_time_bounds, paired_gain_bounds,
)


def write_csv(path, rows):
    if not rows:
        return
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def save_json(path, data):
    Path(path).write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")


def make_streams(seed, split, count, config, shift=False):
    split_offset = {"train": 10000, "calibration": 20000, "test": 30000, "shift": 40000}[split]
    return [generate_stream(seed * 100000 + split_offset + i,
                            f"s{seed}_{split}_route{i:03d}", config, shift=shift)
            for i in range(count)]


def evaluate(streams, policy, config):
    rows = []
    for stream in streams:
        start = time.perf_counter()
        out = rollout(stream, policy, config, checkpoint_stride=0)
        row = {"route_id": stream.route_id, "policy": policy.name, **out.summary()}
        row["wallclock_ms"] = (time.perf_counter() - start) * 1000
        rows.append(row)
    return rows


def tune_policy(factory, calibration_streams, config, thresholds):
    candidates = []
    for threshold in thresholds:
        policy = factory(threshold)
        rows = evaluate(calibration_streams, policy, config)
        candidates.append({"threshold": threshold,
                           "mean_reference_seconds": float(np.mean([r["point_seconds"] for r in rows])),
                           "mean_requests": float(np.mean([r["requests"] for r in rows]))})
    # No true pose outcomes are used for policy selection.
    winner = max(candidates, key=lambda c: (round(c["mean_reference_seconds"], 10), -c["mean_requests"], c["threshold"]))
    return factory(winner["threshold"]), candidates


def bootstrap_mean_ci(values, seed=9182, draws=2000):
    values = np.asarray(values, float)
    if not len(values):
        return [None, None]
    rng = np.random.default_rng(seed)
    means = values[rng.integers(0, len(values), (draws, len(values)))].mean(axis=1)
    return [float(x) for x in np.quantile(means, [0.025, 0.975])]


def summarize_rows(rows):
    out = []
    native = {r["route_id"]: r for r in rows if r["policy"] == "native"}
    for split in ("test", "shift"):
        for name in sorted({r["policy"] for r in rows}):
            subset = [r for r in rows if r["split"] == split and r["policy"] == name]
            if not subset:
                continue
            gains = np.array([r["true_seconds"] - native[r["route_id"]]["true_seconds"] for r in subset])
            lower = np.array([r["lower_seconds"] - native[r["route_id"]]["upper_seconds"] for r in subset])
            upper = np.array([r["upper_seconds"] - native[r["route_id"]]["lower_seconds"] for r in subset])
            if name == "native":
                lower[:] = upper[:] = 0.0  # Same outcome compared with itself.
            out.append({
                "split": split, "policy": name, "routes": len(subset),
                "mean_true_seconds": float(np.mean([r["true_seconds"] for r in subset])),
                "mean_gain_vs_native_seconds": float(gains.mean()),
                "route_bootstrap_95ci": bootstrap_mean_ci(gains),
                "mean_reference_gain_lower": float(lower.mean()),
                "mean_reference_gain_upper": float(upper.mean()),
                "gain_interval_contains_truth_fraction": float(np.mean((gains >= lower - 1e-10) & (gains <= upper + 1e-10))),
                "mean_requests": float(np.mean([r["requests"] for r in subset])),
                "mean_refused": float(np.mean([r["refused"] for r in subset])),
                "mean_canceled": float(np.mean([r["canceled"] for r in subset])),
                "mean_failure_onsets": float(np.mean([r["failure_onsets"] for r in subset])),
                "mean_recoveries": float(np.mean([r["recoveries"] for r in subset])),
                "mean_latency_p95_seconds": float(np.mean([r["latency_p95_seconds"] for r in subset])),
                "mean_route_runtime_ms": float(np.mean([r["wallclock_ms"] for r in subset])),
                "route_loss_fraction": float(np.mean(gains < -1e-8)),
            })
    return out


def summarize_comparisons(rows):
    result = []
    for split in ("test", "shift"):
        lookup = {(r["route_id"], r["policy"]): r["true_seconds"] for r in rows if r["split"] == split}
        route_ids = sorted({r["route_id"] for r in rows if r["split"] == split})
        for policy, baseline in (("direct_pi2", "delay_aware"), ("direct_pi2", "direct_pi1"),
                                 ("joint_occupancy_pi2", "direct_pi2"), ("reference_interval_pi2", "direct_pi2")):
            delta = np.array([lookup[(rid, policy)] - lookup[(rid, baseline)] for rid in route_ids])
            result.append({"split": split, "policy": policy, "baseline": baseline, "routes": len(delta),
                           "mean_gain_seconds": float(delta.mean()),
                           "route_bootstrap_95ci": bootstrap_mean_ci(delta, seed=70231, draws=4000),
                           "wins": int((delta > 1e-9).sum()), "losses": int((delta < -1e-9).sum()),
                           "ties": int((abs(delta) <= 1e-9).sum())})
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, nargs="+", default=[11, 23, 37])
    parser.add_argument("--train-routes", type=int, default=32)
    parser.add_argument("--calibration-routes", type=int, default=12)
    parser.add_argument("--test-routes", type=int, default=24)
    parser.add_argument("--shift-routes", type=int, default=12)
    parser.add_argument("--horizon-steps", type=int, default=120)
    parser.add_argument("--output", type=Path, default=ROOT / "results")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    config = Config(horizon_steps=args.horizon_steps)
    thresholds = [0.0, 0.1, 0.25, 0.5, 1.0]
    protocol = {
        "evidence_level": "controlled_synthetic_software_system_surrogate_not_SLAM",
        "config": asdict(config), "seeds": args.seeds,
        "route_counts_per_seed": {"train": args.train_routes, "calibration": args.calibration_routes,
                                  "test": args.test_routes, "shift": args.shift_routes},
        "threshold_grid_seconds": thresholds, "ridge_penalty": 2.0,
        "policy_iterations": 2,
        "selection": "reference-based whole-route usable time; ties favor fewer requests and then higher threshold",
        "training_labels": "same-checkpoint 1->continuation and 0->continuation; fixed common episode endpoint",
        "reference_bounds": "known deterministic bounds from simulator generator; not estimated on a real dataset",
        "calibration_claim": "empirical held-out tuning only, no uniform conditional or distribution-free policy guarantee",
        "confidence_intervals": "descriptive route bootstrap; includes independent synthetic routes but not training-model uncertainty",
        "occupancy_model": "18 joint quality/execution/load time-occupancy categories, policy-specific; no dense Markov transition model",
        "state_features": "past residual proxy, current texture/motion/load, keyframe ages, queue, latency, remaining horizon, request budget, validity",
        "forbidden_features": "reference error, true drift, future sensor stream",
        "source_sha256": hashlib.sha256((ROOT / "slam_reliability" / "b_policy.py").read_bytes()).hexdigest(),
    }
    save_json(args.output / "b_protocol.json", protocol)
    start_all = time.perf_counter()
    all_rows, paired_rows, diagnostics, calibration_records, models = [], [], [], [], {}
    for seed in args.seeds:
        print(f"B seed {seed}: collecting policy-specific pairs", flush=True)
        train = make_streams(seed, "train", args.train_routes, config)
        calibration = make_streams(seed, "calibration", args.calibration_routes, config)
        test = make_streams(seed, "test", args.test_routes, config)
        shifted = make_streams(seed, "shift", args.shift_routes, config, shift=True)
        native = FixedPolicy("native")
        pair0 = collect_pairs(train, native, config, checkpoint_stride=4, add_request_branch=True)
        model0 = QuadraticRegressor.fit(pair0["x"], pair0["targets"])
        policy1, cal1 = tune_policy(lambda th: DirectValuePolicy(model0, th, native, False, "direct_pi1"),
                                   calibration, config, thresholds)
        pair1 = collect_pairs(train, policy1, config, checkpoint_stride=3, add_request_branch=True)
        model1 = QuadraticRegressor.fit(pair1["x"], pair1["targets"])
        policy2, cal2 = tune_policy(lambda th: DirectValuePolicy(model1, th, policy1, False, "direct_pi2"),
                                   calibration, config, thresholds)
        interval_policy = DirectValuePolicy(model1, 0.0, policy1, True, "reference_interval_pi2")
        # Occupancy comparator is fitted to the exact same pi1-conditioned pairs.
        occ_models = (QuadraticRegressor.fit(pair1["x"], pair1["occupancy0"]),
                      QuadraticRegressor.fit(pair1["x"], pair1["occupancy1"]))
        occ_policy, cal_occ = tune_policy(lambda th: OccupancyValuePolicy(occ_models, th, policy1, "joint_occupancy_pi2"),
                                         calibration, config, thresholds)
        cal_pairs = collect_pairs(calibration, policy1, config, checkpoint_stride=6)
        prediction = model1.predict(cal_pairs["x"])[:, 0]
        empirical_radius = float(np.quantile(np.abs(prediction - cal_pairs["targets"][:, 0]), 0.90))
        radius_policy = DirectValuePolicy(model1, empirical_radius, policy1, False, "empirical_radius_pi2")
        policies = [native, FixedPolicy("always_request"), FixedPolicy("risk_threshold"),
                    FixedPolicy("delay_aware"), policy1, policy2, interval_policy, occ_policy, radius_policy]
        for split, streams in (("test", test), ("shift", shifted)):
            for policy in policies:
                rows = evaluate(streams, policy, config)
                all_rows.extend({"seed": seed, "split": split, **row} for row in rows)
        # Frozen test pairs audit conditional effect predictions, not policy tuning.
        heldout = collect_pairs(test, policy1, config, checkpoint_stride=6)
        pred = model1.predict(heldout["x"])
        dtrue = np.array([r["delta_true"] for r in heldout["rows"]])
        nontrivial = np.abs(dtrue) > 0.2
        a0 = rollout(test[0], policy2, config, checkpoint_stride=0)
        a1 = rollout(test[0], policy2, config, checkpoint_stride=0)
        diagnostics.append({
            "seed": seed, "training_pairs_pi0": len(pair0["rows"]), "training_pairs_pi1": len(pair1["rows"]),
            "calibration_pairs": len(cal_pairs["rows"]), "test_pairs": len(heldout["rows"]),
            "pi1_threshold": policy1.threshold, "pi2_threshold": policy2.threshold,
            "occupancy_threshold": occ_policy.threshold, "empirical_90_radius": empirical_radius,
            "heldout_reference_effect_rmse": float(np.sqrt(np.mean((pred[:, 0] - heldout["targets"][:, 0]) ** 2))),
            "heldout_true_effect_rmse": float(np.sqrt(np.mean((pred[:, 0] - dtrue) ** 2))),
            "heldout_nontrivial_sign_accuracy": float(np.mean((pred[nontrivial, 0] > 0) == (dtrue[nontrivial] > 0))) if np.any(nontrivial) else None,
            "heldout_nontrivial_pair_count": int(nontrivial.sum()),
            "heldout_empirical_radius_coverage_reference_label": float(np.mean(np.abs(pred[:, 0] - heldout["targets"][:, 0]) <= empirical_radius)),
            "known_reference_interval_contains_true_pair_fraction": float(np.mean((dtrue >= heldout["targets"][:, 1] - 1e-10) & (dtrue <= heldout["targets"][:, 2] + 1e-10))),
            "aa_records_exactly_equal": a0.records == a1.records,
            "aa_state_exactly_equal": asdict(a0.final_state) == asdict(a1.final_state),
        })
        for split, pairs in (("train_pi0", pair0), ("train_pi1", pair1), ("calibration_pi1", cal_pairs), ("test_pi1", heldout)):
            for j, row in enumerate(pairs["rows"]):
                paired_rows.append({"seed": seed, "split": split, **row})
        for name, candidates in (("direct_pi1", cal1), ("direct_pi2", cal2), ("joint_occupancy_pi2", cal_occ)):
            calibration_records.extend({"seed": seed, "policy": name, **c} for c in candidates)
        models[f"seed_{seed}_pi0"] = model0.coefficient
        models[f"seed_{seed}_pi1"] = model1.coefficient
        models[f"seed_{seed}_occupancy0"] = occ_models[0].coefficient
        models[f"seed_{seed}_occupancy1"] = occ_models[1].coefficient
        print(f"B seed {seed}: {len(pair0['rows'])}+{len(pair1['rows'])} training pairs; test complete", flush=True)
    write_csv(args.output / "b_route_results.csv", all_rows)
    write_csv(args.output / "b_paired_effects.csv", paired_rows)
    write_csv(args.output / "b_calibration_candidates.csv", calibration_records)
    np.savez_compressed(args.output / "b_model_coefficients.npz", **models)
    comparisons = summarize_comparisons(all_rows)
    save_json(args.output / "b_policy_comparisons.json", comparisons)
    summary = {"evidence_level": protocol["evidence_level"], "protocol": protocol,
               "aggregate": summarize_rows(all_rows), "diagnostics": diagnostics,
               "strong_baseline_and_incremental_comparisons": comparisons,
               "bound_note": "Native versus itself is exactly zero. Other branch intervals use conservative interval subtraction and do not exploit all shared-reference coupling.",
               "counterexamples": {"repeated_policy": repeated_intervention_counterexample(),
                                   "reference_sign_flip": {"true_gain_seconds": -1.0, "reference_gain_seconds": 1.0,
                                                            "reference_error": -0.02, "threshold": 0.10,
                                                            "baseline_estimate": 0.09, "action_estimate": -0.11}},
               "total_wallclock_seconds": time.perf_counter() - start_all,
               "implementation_scope": "finite-horizon surrogate, quadratic value and occupancy heads; no ORB-SLAM3 integration, no LSTM training, no real-robot guarantee"}
    save_json(args.output / "b_summary.json", summary)
    print(json.dumps({"completed": True, "seconds": summary["total_wallclock_seconds"],
                      "routes": len(all_rows), "paired_outcomes": len(paired_rows),
                      "diagnostics": diagnostics, "aggregate": summary["aggregate"]}, indent=2), flush=True)


if __name__ == "__main__":
    main()
