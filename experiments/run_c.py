#!/usr/bin/env python3
"""Reproducible controlled reference-error correction experiment.

This generates affine feature-correction data. It does not run a SLAM backend,
does not use camera images, and does not establish statistical bound coverage.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from slam_reliability.c_correction import (
    contrast_basis, covariance_aware_gls, contrast_gls,
    identifiability_diagnostics, solve_robust_linear,
)


def phi(q):
    q = np.asarray(q)
    return np.stack([np.ones_like(q), q, q * q - 1.0 / 3.0], axis=-1)


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def calibrated_covariance(rng, groups, per_group, anchors, config):
    # Each calibration pair repeats the same unknown signal and reference mean.
    # Its difference removes that fixed mean without requiring true w.
    nc = config["calibration_routes"]
    sw, sg, sa = config["weak_sigma"], config["shared_noise_sigma"], config["anchor_sigma"]
    diff = (sw * rng.normal(size=(nc, per_group))
            + sg * rng.normal(size=(nc, 1)))
    centered = diff - diff.mean(axis=1, keepdims=True)
    est_sw2 = float(np.sum(centered ** 2) / (nc * (per_group - 1)))
    est_sg2 = max(float(np.var(diff.mean(axis=1), ddof=1) - est_sw2 / per_group), 0.0)
    anchor_diff = sa * rng.normal(size=nc)
    est_sa2 = float(np.var(anchor_diff, ddof=1))
    n = groups * per_group + anchors
    N = np.zeros((n, groups))
    for g in range(groups):
        N[g * per_group:(g + 1) * per_group, g] = 1.
    true_cov = np.diag([sw * sw] * (groups * per_group) + [sa * sa] * anchors) + sg * sg * N @ N.T
    estimated_cov = (np.diag([est_sw2] * (groups * per_group) + [est_sa2] * anchors)
                     + est_sg2 * N @ N.T)
    supplied_cov = config["covariance_inflation"] * estimated_cov
    return N, true_cov, supplied_cov, {
        "estimated_weak_variance": est_sw2,
        "estimated_shared_noise_variance": est_sg2,
        "estimated_anchor_variance": est_sa2,
        "min_eigenvalue_supplied_minus_true": float(np.linalg.eigvalsh(supplied_cov - true_cov)[0]),
        "coverage_status": "empirical inflation only; no finite-sample or conditional coverage claim",
        "calibration_construction": "direct draws from the analytic distribution of independent repeated-pair differences divided by sqrt(2)",
    }


def bootstrap_seed_ci(differences, rng, draws=2000):
    d = np.asarray(differences)
    indices = rng.integers(0, len(d), size=(draws, len(d)))
    values = np.mean(d[indices], axis=1)
    return [float(x) for x in np.quantile(values, [0.025, 0.975])]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", nargs="+", type=int, default=[11, 23, 37, 53, 71])
    parser.add_argument("--train-replicates", type=int, default=20)
    parser.add_argument("--test-routes", type=int, default=16)
    parser.add_argument("--output", type=Path, default=ROOT / "results")
    args = parser.parse_args()
    outdir = args.output
    outdir.mkdir(parents=True, exist_ok=True)
    config = {
        "scope": "controlled synthetic affine feature-correction; no SLAM backend",
        "seeds": args.seeds, "training_routes_per_seed": 16,
        "observations_per_training_route": 4, "anchors_per_seed": 8,
        "calibration_routes": 40, "test_routes_per_seed": args.test_routes,
        "observations_per_test_route": 16, "training_noise_replicates": args.train_replicates,
        "weak_sigma": 0.08, "shared_noise_sigma": 0.05, "anchor_sigma": 0.25,
        "test_measurement_sigma": 0.08, "covariance_inflation": 1.5,
        "assumed_leakage_radius": 0.4, "ridge_lambda": 1.0,
        "true_coefficients": [0.25, 0.4, -0.2],
        "conditions": {
            "clean_reference": {"shared_mean_scale": 0.0, "leakage_norm": 0.0, "inside_assumed_set": True},
            "exact_shared_offset": {"shared_mean_scale": 2.0, "leakage_norm": 0.0, "inside_assumed_set": True},
            "bounded_loading_leak": {"shared_mean_scale": 2.0, "leakage_norm": 0.4, "inside_assumed_set": True},
            "beyond_bound_stress": {"shared_mean_scale": 2.0, "leakage_norm": 0.8, "inside_assumed_set": False},
        },
        "sampling_units": "original route; training-noise replicates are repeated measurements, not new environments",
        "primary_metric": "held-out bias-prediction MSE, averaged within route then training replicate and seed",
        "secondary_metric": "corrected measurement MSE including fresh held-out measurement noise",
        "comparison": "same H, anchors, training label draws, covariance information and held-out feature draws",
        "calibration": "variance components from independent same-design repeated-pair differences; no true bias labels used",
        "uncertainty_radius_source": "declared controlled data-generating bound, not learned from the noisy reference",
        "confidence_interval": "descriptive percentile bootstrap over seed-level paired means (five seed clusters by default)",
        "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    write_json(outdir / "c_protocol.json", config)
    start = time.perf_counter()
    w = np.asarray(config["true_coefficients"])
    M = np.diag([1.0, 1.0 / 3.0, 4.0 / 45.0])
    metrics = []
    seed_records = []
    solver_records = []
    splits = []
    fields = ["seed", "condition", "train_noise_replicate", "test_route", "method",
              "prediction_mse", "corrected_measurement_mse", "coefficient_squared_error",
              "inside_assumed_leakage_set"]
    with (outdir / "c_route_metrics.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for seed in args.seeds:
            rng = np.random.default_rng(seed)
            groups, per_group, anchors = 16, 4, 8
            nw = groups * per_group
            # Corruption descriptors vary within original routes. These are
            # observed synthetic covariates, not ground-truth online inputs.
            qweak = np.clip(rng.uniform(-0.2, 0.2, size=(groups, 1))
                            + np.array([-0.9, -0.3, 0.3, 0.9])[None, :], -1, 1).ravel()
            qanchor = np.linspace(-0.95, 0.95, anchors)
            H = phi(np.r_[qweak, qanchor])
            N, covariance_true, covariance, calibration = calibrated_covariance(rng, groups, per_group, anchors, config)
            B = np.zeros((H.shape[0], 2)); B[:nw] = H[:nw, 1:]
            K_naive = np.linalg.pinv(H)
            K_source = covariance_aware_gls(H, covariance)
            K_contrast = contrast_gls(H, covariance, N)
            K_raw_exact = covariance_aware_gls(H, covariance, N)
            equivalence_error = float(np.max(np.abs(K_contrast - K_raw_exact)))
            K_anchor = np.zeros((3, H.shape[0])); K_anchor[:, nw:] = np.linalg.pinv(H[nw:])
            C = contrast_basis(N)
            hc, sc = C @ H, C @ covariance @ C.T
            rhs = hc.T @ np.linalg.solve(sc, C)
            K_ridge = np.linalg.solve(rhs @ H + config["ridge_lambda"] * np.eye(3), rhs)
            solver_start = time.perf_counter()
            robust = solve_robust_linear(H, covariance, N, B,
                                         radius=config["assumed_leakage_radius"], metric=M,
                                         max_iter=1500, tol=2e-7)
            solver_seconds = time.perf_counter() - solver_start
            robust_oracle = solve_robust_linear(H, covariance_true, N, B,
                                                radius=config["assumed_leakage_radius"], metric=M,
                                                max_iter=1500, tol=2e-7)
            estimators = {
                "no_correction": np.zeros_like(K_naive),
                "naive_ols": K_naive,
                "source_covariance_gls": K_source,
                "anchor_only": K_anchor,
                "exact_contrast_gls": K_contrast,
                "ridge_fixed": K_ridge,
                "robust_linear_calibrated": robust.K,
                "robust_linear_oracle_cov": robust_oracle.K,
            }
            no_anchor_info = identifiability_diagnostics(H[:nw], N[:nw], covariance[:nw, :nw])
            info = identifiability_diagnostics(H, N, covariance)
            solver_records.append({
                "seed": seed, "calibrated_model": robust.to_dict(),
                "oracle_covariance_model": robust_oracle.to_dict(),
                "solve_seconds_calibrated": solver_seconds,
                "contrast_raw_gls_max_difference": equivalence_error,
                "without_anchor_rank": no_anchor_info["rank"],
                "with_anchor_rank": info["rank"],
                "without_anchor_eigenvalues": no_anchor_info["eigenvalues"].tolist(),
                "with_anchor_eigenvalues": info["eigenvalues"].tolist(),
                "calibration": calibration,
                "true_model_worst_case_risk": float(np.trace(M @ robust.K @ covariance_true @ robust.K.T)
                    + config["assumed_leakage_radius"] ** 2 * np.linalg.eigvalsh(B.T @ robust.K.T @ M @ robust.K @ B)[-1]),
            })
            np.savez_compressed(outdir / f"c_model_seed_{seed}.npz", H=H, nuisance=N,
                                covariance_true=covariance_true, covariance_supplied=covariance,
                                bounded_loading=B, metric=M, true_coefficients=w,
                                **{f"K_{key}": value for key, value in estimators.items()})
            train_ids = [f"s{seed}_train_route_{i:03d}" for i in range(groups)]
            calibration_ids = [f"s{seed}_calibration_route_{i:03d}" for i in range(config["calibration_routes"])]
            test_ids = [f"s{seed}_test_route_{i:03d}" for i in range(args.test_routes)]
            assert not (set(train_ids) & set(calibration_ids) or set(train_ids) & set(test_ids)
                        or set(calibration_ids) & set(test_ids))
            splits.append({"seed": seed, "train_routes": train_ids, "calibration_routes": calibration_ids,
                           "test_routes": test_ids, "anchor_ids": [f"s{seed}_anchor_{i:03d}" for i in range(anchors)]})
            test_q = rng.uniform(-1, 1, size=(args.test_routes, config["observations_per_test_route"]))
            Xtest = phi(test_q)
            truth_bias = Xtest @ w
            test_noise = config["test_measurement_sigma"] * rng.normal(size=(args.train_replicates, *test_q.shape))
            training_noise = rng.multivariate_normal(np.zeros(H.shape[0]), covariance_true, size=args.train_replicates)
            reference_offsets = rng.normal(size=(args.train_replicates, groups))
            leakage_dirs = rng.normal(size=(args.train_replicates, 2))
            leakage_dirs /= np.linalg.norm(leakage_dirs, axis=1, keepdims=True)
            raw_data = {"test_features": Xtest, "test_true_bias": truth_bias,
                        "test_measurement_noise": test_noise, "training_sensor_noise": training_noise,
                        "reference_offset_draws": reference_offsets, "leakage_direction_draws": leakage_dirs}
            for condition, setting in config["conditions"].items():
                labels = ((H @ w)[None, :] + training_noise
                          + setting["shared_mean_scale"] * reference_offsets @ N.T
                          + setting["leakage_norm"] * leakage_dirs @ B.T)
                raw_data[f"training_labels_{condition}"] = labels
                for method, K in estimators.items():
                    fitted = labels @ K.T
                    predicted = np.einsum("rtp,kp->krt", Xtest, fitted)
                    difference = predicted - truth_bias[None, :, :]
                    prediction_mse = np.mean(difference ** 2, axis=2)
                    corrected_mse = np.mean((test_noise - difference) ** 2, axis=2)
                    coefficient_se = np.sum((fitted - w[None, :]) ** 2, axis=1)
                    seed_records.append({"seed": seed, "condition": condition, "method": method,
                                         "prediction_mse": float(prediction_mse.mean()),
                                         "corrected_measurement_mse": float(corrected_mse.mean()),
                                         "coefficient_squared_error": float(coefficient_se.mean())})
                    for replicate in range(args.train_replicates):
                        for route, route_id in enumerate(test_ids):
                            row = {"seed": seed, "condition": condition, "train_noise_replicate": replicate,
                                   "test_route": route_id, "method": method,
                                   "prediction_mse": float(prediction_mse[replicate, route]),
                                   "corrected_measurement_mse": float(corrected_mse[replicate, route]),
                                   "coefficient_squared_error": float(coefficient_se[replicate]),
                                   "inside_assumed_leakage_set": setting["inside_assumed_set"]}
                            writer.writerow(row)
                    # These are repeated training-label realizations with a
                    # known controlled truth, not extra independent scenes.
                    metrics.append((seed, condition, method, float(prediction_mse.mean())))
            np.savez_compressed(outdir / f"c_data_seed_{seed}.npz", **raw_data)
            print(json.dumps({"seed": seed, "C_fw_gap": robust.gap, "C_iterations": robust.iterations,
                              "C_seconds": solver_seconds, "C_complete": True}), flush=True)

    summary_rows = []
    bootstrap_rng = np.random.default_rng(20261124)
    for condition in config["conditions"]:
        for method in estimators:
            rows = [x for x in seed_records if x["condition"] == condition and x["method"] == method]
            baseline = [x for x in seed_records if x["condition"] == condition and x["method"] == "exact_contrast_gls"]
            diffs = [x["prediction_mse"] - b["prediction_mse"] for x, b in zip(rows, baseline)]
            summary_rows.append({
                "condition": condition, "method": method,
                "prediction_mse": float(np.mean([x["prediction_mse"] for x in rows])),
                "corrected_measurement_mse": float(np.mean([x["corrected_measurement_mse"] for x in rows])),
                "paired_delta_prediction_mse_vs_exact_contrast_gls": float(np.mean(diffs)),
                "seed_bootstrap_95pct_interval": bootstrap_seed_ci(diffs, bootstrap_rng),
                "seed_clusters": len(rows),
            })
    summary = {
        "experiment": "C controlled affine correction pilot",
        "status": "completed",
        "scope": config["scope"],
        "wall_seconds": time.perf_counter() - start,
        "num_seed_clusters": len(args.seeds),
        "num_training_noise_replicates_per_seed": args.train_replicates,
        "num_original_test_routes": len(args.seeds) * args.test_routes,
        "all_solver_constraints_below_1e_minus_8": all(max(r["calibrated_model"]["signal_residual"], r["calibrated_model"]["nuisance_residual"]) < 1e-8 for r in solver_records),
        "max_calibrated_solver_gap": max(r["calibrated_model"]["gap"] for r in solver_records),
        "all_solvers_converged": all(r["calibrated_model"]["converged"] for r in solver_records),
        "max_contrast_gls_equivalence_error": max(r["contrast_raw_gls_max_difference"] for r in solver_records),
        "known_true_covariance_contained_in_supplied_covariance_count": sum(r["calibration"]["min_eigenvalue_supplied_minus_true"] >= -1e-12 for r in solver_records),
        "known_true_model_worst_case_risk_within_supplied_objective_count": sum(r["true_model_worst_case_risk"] <= r["calibrated_model"]["primal_objective"] + 1e-10 for r in solver_records),
        "weak_labels_only_information_rank": [r["without_anchor_rank"] for r in solver_records],
        "weak_plus_anchor_information_rank": [r["with_anchor_rank"] for r in solver_records],
        "results": summary_rows,
        "limitations": [
            "No image frontend, feature encoder training, camera geometry, trajectory estimation, or ORB-SLAM3 execution is included in this C experiment.",
            "The affine data-generating family and aggregate bounded leakage directions are supplied by construction.",
            "Calibration inflation is empirical and is not a distribution-free conditional covariance upper bound.",
            "The oracle-covariance method has privileged simulation information and is a mechanism comparator only.",
            "No- and exact-reference conditions deliberately retain a nonzero robust uncertainty radius to expose conservatism cost.",
            "The beyond-bound condition intentionally violates the declared mean-error uncertainty set.",
            "Only five independent seed clusters by default; the bootstrap interval is descriptive and does not establish new-environment generalization.",
            "K minimizes risk within the supplied nominal signal-preserving linear class, not over every bounded-parameter estimator.",
        ],
    }
    write_json(outdir / "c_summary.json", summary)
    write_json(outdir / "c_solver_diagnostics.json", solver_records)
    write_json(outdir / "c_splits.json", splits)
    write_json(outdir / "c_seed_metrics.json", seed_records)
    print(json.dumps({"complete": True, "summary": str(outdir / "c_summary.json"),
                      "wall_seconds": summary["wall_seconds"], "rows": len(args.seeds) * len(config["conditions"]) * len(estimators) * args.train_replicates * args.test_routes}, indent=2))


if __name__ == "__main__":
    main()
