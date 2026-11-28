"""Controlled stochastic initial experiment for A; no images or SLAM backend.

Run from project root: PYTHONPATH=. python experiments/run_a.py
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import time

import numpy as np

from slam_reliability.a_recovery import (
    empirical_calibration_radii, estimate_joint_moments, gain_from_moments,
    product_pose_loss, reference_radius, solve_recovery, sym,
)


REGIMES = ("shared_static_noise", "biased_dynamics", "mixed_axes", "weak_signal")
REFERENCE_LEVELS = (0.0, 0.1, 1.4)
METHODS = {
    "oracle_full": ("full", "oracle"),
    "learned_full_naive": ("full", "naive"),
    "learned_scalar_naive": ("scalar_pose_subspace", "naive"),
    "learned_diagonal_naive": ("diagonal", "naive"),
    "learned_full_stat_only": ("full", "statistical"),
    "learned_scalar_robust": ("scalar_pose_subspace", "robust"),
    "learned_diagonal_robust": ("diagonal", "robust"),
    "learned_rank_one_robust": ("rank_one", "robust"),
    "learned_full_robust": ("full", "robust"),
}


def regime_parameters(regime: str) -> dict:
    scale = np.array([0.12, 0.12, 0.12, 0.08, 0.08, 0.08])
    mean = np.zeros(6)
    offset = np.zeros(6)
    if regime == "shared_static_noise":
        slope = -np.ones(6)
        mean = np.array([0.02, -0.01, 0.015, 0.005, 0, -0.005])
        noise_scale = scale.copy()
    elif regime == "biased_dynamics":
        slope = np.ones(6) * 1.4
        offset = np.array([0.08, -0.04, 0.05, 0.04, -0.02, 0.03])
        noise_scale = scale.copy()
    elif regime == "mixed_axes":
        slope = np.array([-1, -1, -1, 1.4, 1.4, 1.4])
        noise_scale = scale.copy()
    elif regime == "weak_signal":
        slope = -np.ones(6) * 0.12
        noise_scale = scale * 1.8
    else:
        raise ValueError(regime)
    return {"scale": scale, "mean": mean, "offset": offset,
            "slope": slope, "noise_scale": noise_scale}


def generate_routes(seed: int, regime: str, split: str, routes: int,
                    frames: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    split_code = {"train": 11, "calibration": 29, "test": 71}[split]
    rng = np.random.default_rng(np.random.SeedSequence([seed, REGIMES.index(regime), split_code]))
    p = regime_parameters(regime)
    # Bounded Rademacher pose errors make the rotation chart branch-safe.
    common_error = rng.choice([-1.0, 1.0], size=(routes, 1, 6)) * 0.6
    local_error = rng.choice([-1.0, 1.0], size=(routes, frames, 6)) * 0.8
    error = p["mean"] + (common_error + local_error) * p["scale"]
    common_noise = rng.normal(size=(routes, 1, 6)) * 0.6
    local_noise = rng.normal(size=(routes, frames, 6)) * 0.8
    noise1 = (common_noise + local_noise) * p["noise_scale"]
    noise2 = rng.normal(size=(routes, frames, 6)) * p["noise_scale"] * 0.5
    first = error * p["slope"] + noise1 + p["offset"]
    innovations = np.concatenate([first, noise1 + noise2], axis=-1)
    ids = np.repeat([f"seed{seed}_{regime}_{split}_{i:04d}" for i in range(routes)], frames)
    error = error.reshape(-1, 6)
    assert np.linalg.norm(error[:, 3:], axis=1).max() < np.pi
    return error, innovations.reshape(-1, 12), ids


def true_moments(regime: str) -> dict:
    p = regime_parameters(regime)
    covariance = np.diag(p["scale"]**2)
    n1 = np.diag(p["noise_scale"]**2)
    n2 = n1 * 0.25
    slope = np.diag(p["slope"])
    z_mean = slope @ p["mean"] + p["offset"]
    error_second = covariance + np.outer(p["mean"], p["mean"])
    c = np.concatenate([slope @ covariance + np.outer(z_mean, p["mean"]), np.zeros((6, 6))])
    m = np.block([[slope @ covariance @ slope.T + n1 + np.outer(z_mean, z_mean), n1],
                  [n1, n1 + n2]])
    return {"c": c, "m": m, "error_second_moment": error_second}


def bootstrap_interval(values: np.ndarray, seed: int = 123) -> list[float]:
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(values), size=(1200, len(values)))
    return np.quantile(np.mean(values[indices], axis=1), [0.025, 0.975]).tolist()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="results")
    parser.add_argument("--seeds", type=int, nargs="+", default=[17, 43, 89])
    parser.add_argument("--train-routes", type=int, default=80)
    parser.add_argument("--calibration-routes", type=int, default=60)
    parser.add_argument("--test-routes", type=int, default=80)
    parser.add_argument("--frames", type=int, default=24)
    args = parser.parse_args()
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    g = np.concatenate([np.eye(6), np.zeros((6, 6))], axis=1)
    w = np.eye(6)
    rows, solver_rows, calibration_rows, split_ledger = [], [], [], []
    max_majorization_violation = 0.0

    for seed in args.seeds:
        for regime in REGIMES:
            datasets = {
                split: generate_routes(seed, regime, split, count, args.frames)
                for split, count in (("train", args.train_routes),
                                     ("calibration", args.calibration_routes),
                                     ("test", args.test_routes))
            }
            sets = [set(values[2]) for values in datasets.values()]
            assert not any(sets[i] & sets[j] for i in range(3) for j in range(i + 1, 3))
            for split, data in datasets.items():
                split_ledger.extend({"route_id": route, "split": split, "seed": seed, "regime": regime}
                                    for route in np.unique(data[2]))
            train_e, train_z, _ = datasets["train"]
            cal_e, cal_z, cal_ids = datasets["calibration"]
            test_e, test_z, test_ids = datasets["test"]
            truth = true_moments(regime)
            base_losses = product_pose_loss(test_e, np.zeros_like(test_e))
            base_route_losses = base_losses.reshape(args.test_routes, args.frames).mean(axis=1)
            oracle = solve_recovery(truth["c"], truth["m"], g, w, budget=3.0)
            for reference_level in REFERENCE_LEVELS:
                # Chart-label error delta_ref = reference_level * e0.  This
                # deliberately permits strong correlation and sign reversal.
                train = estimate_joint_moments((1 - reference_level) * train_e, train_z)
                radii = empirical_calibration_radii(
                    train, (1 - reference_level) * cal_e, cal_z, cal_ids, g, w,
                    np.random.default_rng(np.random.SeedSequence([seed, REGIMES.index(regime), 113])),
                    bootstrap_replicates=96,
                )
                eta = reference_level * np.sqrt(np.trace(w @ truth["error_second_moment"]))
                eps_ref = reference_radius(eta, train["m"] + radii["epsilon_m"] * np.eye(12), g, w)
                true_a = -sym(truth["c"] @ w @ g)
                estimated_a = -sym(train["c"] @ w @ g)
                calibration_rows.append({
                    "seed": seed, "regime": regime, "reference_level": reference_level,
                    **radii, "eta_reference": eta, "epsilon_a_reference": eps_ref,
                    "true_a_error": float(np.linalg.norm(true_a - estimated_a, 2)),
                    "actual_a_bound_holds_in_controlled_model": bool(
                        np.linalg.norm(true_a - estimated_a, 2) <= radii["epsilon_a_statistical"] + eps_ref + 1e-12),
                    "actual_m_bound_holds_in_controlled_model": bool(
                        np.linalg.eigvalsh(sym(train["m"] + radii["epsilon_m"] * np.eye(12) - truth["m"]))[0] >= -1e-12),
                    "reference_bound_provenance": "known_controlled_DGP_total_chart_error_second_moment",
                })
                for name, (method, uncertainty) in METHODS.items():
                    eps_a = 0.0
                    eps_m = 0.0
                    if uncertainty == "oracle":
                        result = oracle
                    else:
                        if uncertainty in {"statistical", "robust"}:
                            eps_a, eps_m = radii["epsilon_a_statistical"], radii["epsilon_m"]
                        if uncertainty == "robust":
                            eps_a += eps_ref
                        result = solve_recovery(train["c"], train["m"], g, w,
                                                epsilon_a=eps_a, epsilon_m=eps_m,
                                                budget=3.0, method=method)
                    increments = test_z @ result.q @ g.T
                    physical = product_pose_loss(test_e, increments)
                    proxy = np.sum((test_e + increments)**2, axis=1)
                    max_majorization_violation = max(max_majorization_violation,
                                                    float(np.max(physical - proxy)))
                    route_physical = physical.reshape(args.test_routes, args.frames).mean(axis=1)
                    route_proxy = proxy.reshape(args.test_routes, args.frames).mean(axis=1)
                    actual_expected_gain = gain_from_moments(result.q, truth["c"], truth["m"], g, w)
                    for index, route in enumerate(np.unique(test_ids)):
                        rows.append({
                            "seed": seed, "regime": regime, "reference_level": reference_level,
                            "method": name, "route_id": route,
                            "baseline_physical_loss": float(base_route_losses[index]),
                            "corrected_physical_loss": float(route_physical[index]),
                            "physical_gain": float(base_route_losses[index] - route_physical[index]),
                            "corrected_quadratic_proxy_loss": float(route_proxy[index]),
                            "predicted_gain_lower_bound": result.gain_lower_bound,
                            "true_expected_quadratic_gain": actual_expected_gain,
                            "trace_q": result.diagnostics["trace_q"],
                            "active": bool(result.diagnostics["trace_q"] > 1e-8),
                        })
                    solver_rows.append({
                        "seed": seed, "regime": regime, "reference_level": reference_level,
                        "method": name, "iterations": result.iterations, "seconds": result.seconds,
                        "fw_gap": result.fw_gap, "gain_lower_bound": result.gain_lower_bound,
                        "true_expected_quadratic_gain": actual_expected_gain,
                        "nominal_lower_bound_actually_holds": bool(actual_expected_gain + 1e-10 >= result.gain_lower_bound),
                        "epsilon_a": eps_a, "epsilon_m": eps_m,
                        **result.diagnostics,
                    })
            print(json.dumps({"completed_seed": seed, "regime": regime}), flush=True)

    def write_csv(name: str, records: list[dict]) -> None:
        with (out / name).open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(records[0]))
            writer.writeheader()
            writer.writerows(records)

    write_csv("a_route_results.csv", rows)
    write_csv("a_solver_diagnostics.csv", solver_rows)
    write_csv("a_calibration.csv", calibration_rows)
    write_csv("a_split_ledger.csv", split_ledger)
    aggregate = []
    for regime in REGIMES:
        for reference_level in REFERENCE_LEVELS:
            for method in METHODS:
                selected = [r for r in rows if r["regime"] == regime and r["reference_level"] == reference_level
                            and r["method"] == method]
                gains = np.array([r["physical_gain"] for r in selected])
                baseline = float(np.mean([r["baseline_physical_loss"] for r in selected]))
                seed_means = {str(seed): float(np.mean([r["physical_gain"] for r in selected if r["seed"] == seed]))
                              for seed in args.seeds}
                aggregate.append({"regime": regime, "reference_level": reference_level, "method": method,
                                  "test_routes": len(selected), "mean_baseline_loss": baseline,
                                  "mean_corrected_loss": baseline - float(gains.mean()),
                                  "mean_gain": float(gains.mean()),
                                  "relative_loss_reduction_percent": float(100 * gains.mean() / baseline),
                                  "route_bootstrap_95_percent_ci_gain": bootstrap_interval(gains),
                                  "fraction_routes_harmed": float(np.mean(gains < -1e-12)),
                                  "fraction_active": float(np.mean([r["active"] for r in selected])),
                                  "seed_mean_gain": seed_means})
    full_robust = [r for r in solver_rows if r["method"] == "learned_full_robust"]
    summary = {
        "experiment": "A controlled stochastic six-DoF one-step pose correction",
        "scope": "synthetic_correlated_innovations_not_real_image_SLAM_or_ORB_SLAM3",
        "seeds": args.seeds, "regimes": list(REGIMES), "reference_levels": list(REFERENCE_LEVELS),
        "train_routes_per_seed_regime": args.train_routes,
        "calibration_routes_per_seed_regime": args.calibration_routes,
        "test_routes_per_seed_regime": args.test_routes,
        "frames_per_route": args.frames, "state_dimension": 6, "innovation_dimension": 12,
        "trace_budget": 3.0, "metric": "position_squared_norm_plus_rotation_geodesic_squared_radians",
        "scalar_baseline": "Q=q_R_Rtranspose_with_R_spanning_range_Gtranspose_no_nullspace_trace_waste",
        "fitted_head": "context_stratified_empirical_PSD_raw_second_moment",
        "context_information": "synthetic_regime_code_is_observed_not_inferred_from_images",
        "calibration_status": "empirical_route_cluster_bootstrap_no_distribution_free_conditional_guarantee",
        "confidence_interval_scope": "held_out_route_resampling_conditional_on_the_three_fitted_models_not_training_uncertainty",
        "reference_model": "chart_label_error_delta_reference_equals_level_times_e0",
        "reference_eta_source": "known_DGP_second_moment_not_estimated_from_test_outcomes",
        "solver_scope": "full_Q_projected_gradient_followed_by_exact_algebraic_reduction_no_reduced_solver_speed_claim",
        "max_observed_physical_minus_proxy_loss": max_majorization_violation,
        "all_full_robust_solutions_feasible": all(r["feasible"] for r in full_robust),
        "max_full_robust_fw_gap": max(r["fw_gap"] for r in full_robust),
        "max_full_robust_reduction_operator_error": max(r["preservation_error"] for r in full_robust),
        "full_robust_actual_moment_bound_checks_passed": sum(
            r["actual_a_bound_holds_in_controlled_model"] and r["actual_m_bound_holds_in_controlled_model"]
            for r in calibration_rows),
        "moment_bound_checks_total": len(calibration_rows),
        "full_robust_true_gain_lower_bound_checks_passed": sum(r["nominal_lower_bound_actually_holds"] for r in full_robust),
        "true_gain_lower_bound_checks_total": len(full_robust),
        "elapsed_seconds": time.perf_counter() - started,
        "aggregate": aggregate,
    }
    (out / "a_summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps({key: value for key, value in summary.items() if key != "aggregate"}, indent=2))


if __name__ == "__main__":
    main()
