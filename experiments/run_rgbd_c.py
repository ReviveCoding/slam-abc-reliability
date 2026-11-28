#!/usr/bin/env python3
"""C integration on real TUM RGB-D correspondences with controlled pixel bias.

The clean detected target pixel is the reference for the INJECTED component
only. It is not an error-free natural feature location. External TUM poses are
used only after model freezing, for relative-PnP evaluation.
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
from slam_reliability.c_correction import covariance_aware_gls, contrast_basis, solve_robust_linear, identifiability_diagnostics
from slam_reliability.rgbd_backend import RGBDSequence, K as CAMERA_K, estimate_pose, reference_poses, invert_pose, pose_error


TRUE_COEFFICIENTS = np.array([[0., 0.], [3.0, -2.2], [1.0, 0.5], [-0.6, 0.8], [0.5, -0.3]])
METHODS = ["no_correction", "naive_noisy_label", "contrast_gls", "robust_linear", "anchor_only_ridge", "oracle_injected_bias"]


def correction_features(source_pixels, source_points, strength):
    """Use source-frame quantities, never an unavailable clean target pixel."""
    source_pixels = np.asarray(source_pixels, dtype=float)
    source_points = np.asarray(source_points, dtype=float)
    k = np.broadcast_to(np.asarray(strength, dtype=float), (len(source_pixels),))
    return np.column_stack((np.ones(len(k)), k,
                            k * (source_pixels[:, 0] - CAMERA_K[0, 2]) / CAMERA_K[0, 0],
                            k * (source_pixels[:, 1] - CAMERA_K[1, 2]) / CAMERA_K[1, 1],
                            k * source_points[:, 2] / 4.0))


def inject_pixels(clean_detected_pixels, features, coefficients=TRUE_COEFFICIENTS):
    return np.asarray(clean_detected_pixels) + np.asarray(features) @ np.asarray(coefficients)


def corrected_pixels(injected_pixels, features, coefficients):
    return np.asarray(injected_pixels) - np.asarray(features) @ np.asarray(coefficients)


def read_cached_sequence(path):
    if not (Path(path) / "pilot_features_v1.npz").is_file():
        raise RuntimeError("Shared feature cache must be built by the parent before this experiment")
    return RGBDSequence(path, use_cache=True)


def select_training_sources(sequence, count=64, anchors=20):
    """Deterministic prelabel selection; no PnP success or GT filtering."""
    selected = []
    pair_index = 1
    while len(selected) < count + anchors and pair_index < len(sequence.features):
        matches = sequence.matches(pair_index - 1, pair_index)
        if len(matches.points):
            # Descriptor matching has already happened in the fixed backend.
            # Spread the selected sources over its ordered matches.
            fractions = [0.2, 0.8] if len(selected) < count else [0.5]
            used = set()
            for fraction in fractions:
                j = min(int(fraction * len(matches.points)), len(matches.points) - 1)
                if j in used:
                    continue
                used.add(j)
                selected.append({"pair": [pair_index - 1, pair_index], "match_index": j,
                                 "source_pixels": matches.source_pixels[j].copy(),
                                 "point": matches.points[j].copy(),
                                 "clean_detected_target": matches.pixels[j].copy()})
                if len(selected) >= count + anchors:
                    break
        pair_index += 1
    if len(selected) != count + anchors:
        raise RuntimeError("Insufficient training correspondences; do not change selection based on test outcomes")
    return selected[:count], selected[count:]


def calibration_features(sequence, limit=1024):
    values = []
    provenance = []
    for i in range(1, len(sequence.features)):
        matches = sequence.matches(i - 1, i)
        if not len(matches.points):
            continue
        idx = np.linspace(0, len(matches.points) - 1, min(8, len(matches.points)), dtype=int)
        for k in [0.0, 0.5, 1.0]:
            values.extend(correction_features(matches.source_pixels[idx], matches.points[idx], k))
        provenance.append([i - 1, i])
        if len(values) >= limit:
            break
    if not values:
        raise RuntimeError("No calibration correspondences")
    return np.asarray(values[:limit]), provenance


def write_json(path, content):
    Path(path).write_text(json.dumps(content, indent=2, allow_nan=False) + "\n")


def summary_for(rows):
    available = [x for x in rows if x["pose_valid"] and x["reference_valid"]]
    return {
        "pair_evaluations": len(rows),
        "pose_valid_count": sum(x["pose_valid"] for x in rows),
        "pose_failure_count": sum(not x["pose_valid"] for x in rows),
        "reference_missing_count": sum(not x["reference_valid"] for x in rows),
        "pose_error_available_count": len(available),
        "injected_component_pixel_mse": float(np.mean([x["injected_component_pixel_mse"] for x in rows])) if rows else None,
        "relative_translation_rmse_m": float(np.sqrt(np.mean([x["translation_error_m"] ** 2 for x in available]))) if available else None,
        "relative_rotation_rmse_deg": float(np.sqrt(np.mean([x["rotation_error_deg"] ** 2 for x in available]))) if available else None,
        "mean_pnp_seconds": float(np.mean([x["pnp_seconds"] for x in rows])) if rows else None,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, default=ROOT / "data")
    parser.add_argument("--output", type=Path, default=ROOT / "results")
    parser.add_argument("--seeds", nargs="+", type=int, default=[11, 23, 37, 53, 71])
    args = parser.parse_args()
    output = args.output; output.mkdir(parents=True, exist_ok=True)
    config = {
        "experiment": "C real RGB-D correspondence and PnP pilot with controlled bias",
        "backend": "shared ORB-descriptor RGB-D PnP backend; not ORB-SLAM3",
        "training_sequence": "rgbd_dataset_freiburg1_xyz",
        "calibration_sequence": "rgbd_dataset_freiburg1_rpy",
        "locked_test_sequence": "rgbd_dataset_freiburg1_desk",
        "seeds": args.seeds, "weak_feature_groups": 64, "anchor_labels": 20,
        "training_strength_variants": [0.0, 0.5, 1.0],
        "test_conditions": {"clean_no_injection": 0.0, "injected_bias": 1.0},
        "true_injected_coefficients": TRUE_COEFFICIENTS.tolist(),
        "feature_definition": "[1, k, k*x_source_normalized, k*y_source_normalized, k*z_source/4]",
        "weak_label_sensor_sigma_px": 0.10, "anchor_label_sigma_px": 0.50,
        "weak_reference_shared_offset_sigma_px": 4.0,
        "weak_reference_leakage_coefficients_xy": [0.75, -0.60],
        "assumed_leakage_radius_each_output_px": 1.0,
        "covariance_inflation": 1.5, "anchor_ridge_lambda": 0.001,
        "methods": METHODS,
        "calibration_use": "source descriptors for fixed prediction metric; same-signal repeated-label differences for variances; no bias-truth or pose-GT tuning",
        "evaluation": "all adjacent test frame pairs, PnP failure rows retained, common frame-pair RANSAC seeds across methods",
        "reference_scope": "clean detected target pixels identify the controlled injected component only; natural detection/matching/depth errors remain",
        "ground_truth_use": "TUM reference poses used only for offline relative-pose evaluation after model freeze",
        "uncertainty_scope": "bounded loading is supplied by controlled source construction; empirical covariance inflation has no statistical coverage guarantee",
        "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    write_json(output / "rgbd_c_protocol.json", config)
    started = time.perf_counter()
    train = read_cached_sequence(args.data_root / config["training_sequence"])
    calibration = read_cached_sequence(args.data_root / config["calibration_sequence"])
    weak_sources, anchor_sources = select_training_sources(train)
    Xcal, calibration_pairs = calibration_features(calibration)
    metric = Xcal.T @ Xcal / len(Xcal)
    nweak = len(weak_sources) * 3
    source_px = np.asarray([s["source_pixels"] for s in weak_sources])
    source_xyz = np.asarray([s["point"] for s in weak_sources])
    Hweak = np.concatenate([correction_features(source_px[g:g+1].repeat(3, 0), source_xyz[g:g+1].repeat(3, 0),
                                                config["training_strength_variants"]) for g in range(len(weak_sources))])
    anchor_px = np.asarray([s["source_pixels"] for s in anchor_sources])
    anchor_xyz = np.asarray([s["point"] for s in anchor_sources])
    anchor_k = np.tile([0.0, 0.25, 0.5, 0.75, 1.0], 4)
    Hanchor = correction_features(anchor_px, anchor_xyz, anchor_k)
    H = np.vstack([Hweak, Hanchor])
    N = np.zeros((len(H), len(weak_sources)))
    for group in range(len(weak_sources)):
        N[group*3:(group+1)*3, group] = 1.0
    B = np.zeros((len(H), 1)); B[:nweak, 0] = Hweak[:, 1]
    leakage = np.asarray(config["weak_reference_leakage_coefficients_xy"])
    models = {}; fit_records = []
    for seed in args.seeds:
        rng = np.random.default_rng(seed)
        # Repeated calibrations of a fixed signal/reference cancel that mean.
        # They are controlled measurement-noise simulations on rpy sources.
        nw_cal = min(len(Xcal), 512)
        weak_pair_noise = config["weak_label_sensor_sigma_px"] * rng.normal(size=(2, nw_cal, 2))
        anchor_pair_noise = config["anchor_label_sigma_px"] * rng.normal(size=(2, 40, 2))
        weak_diff = (weak_pair_noise[0] - weak_pair_noise[1]) / np.sqrt(2.)
        anchor_diff = (anchor_pair_noise[0] - anchor_pair_noise[1]) / np.sqrt(2.)
        weak_variance = float(np.mean(np.var(weak_diff, axis=0, ddof=1)))
        anchor_variance = float(np.mean(np.var(anchor_diff, axis=0, ddof=1)))
        covariance = config["covariance_inflation"] * np.diag([weak_variance] * nweak + [anchor_variance] * len(anchor_sources))
        weak_noise = config["weak_label_sensor_sigma_px"] * rng.normal(size=(nweak, 2))
        anchor_noise = config["anchor_label_sigma_px"] * rng.normal(size=(len(anchor_sources), 2))
        shared_reference_offset = config["weak_reference_shared_offset_sigma_px"] * rng.normal(size=(len(weak_sources), 2))
        label_noise = np.vstack([weak_noise, anchor_noise])
        labels = H @ TRUE_COEFFICIENTS + N @ shared_reference_offset + B @ leakage[None, :] + label_noise
        naive = np.linalg.pinv(H) @ labels
        Kcontrast = covariance_aware_gls(H, covariance, N)
        contrast = Kcontrast @ labels
        robust_result = solve_robust_linear(H, covariance, N, B,
                                            radius=config["assumed_leakage_radius_each_output_px"], metric=metric,
                                            max_iter=300, tol=1e-8)
        robust = robust_result.K @ labels
        ridge = np.linalg.solve(Hanchor.T @ Hanchor + config["anchor_ridge_lambda"] * np.eye(5),
                                Hanchor.T @ labels[nweak:])
        models[seed] = {"no_correction": np.zeros_like(TRUE_COEFFICIENTS),
                        "naive_noisy_label": naive, "contrast_gls": contrast,
                        "robust_linear": robust, "anchor_only_ridge": ridge,
                        "oracle_injected_bias": TRUE_COEFFICIENTS.copy()}
        weak_info = identifiability_diagnostics(Hweak, N[:nweak], covariance[:nweak, :nweak])
        full_info = identifiability_diagnostics(H, N, covariance)
        fit_records.append({"seed": seed, "weak_information_rank": weak_info["rank"],
                            "full_information_rank": full_info["rank"],
                            "weak_eigenvalues": weak_info["eigenvalues"].tolist(),
                            "full_eigenvalues": full_info["eigenvalues"].tolist(),
                            "estimated_weak_variance": weak_variance, "estimated_anchor_variance": anchor_variance,
                            "solver": robust_result.to_dict(),
                            "coefficients": {name: value.tolist() for name, value in models[seed].items()}})
        np.savez_compressed(output / f"rgbd_c_model_seed_{seed}.npz", H=H, nuisance=N, bounded_loading=B,
                            covariance=covariance, metric=metric, labels=labels, label_noise=label_noise,
                            shared_reference_offset=shared_reference_offset,
                            K_contrast=Kcontrast, K_robust=robust_result.K,
                            **{f"coeff_{name}": value for name, value in models[seed].items()})
    # All models/settings are persisted before opening the locked test sequence.
    write_json(output / "rgbd_c_frozen_models.json", {
        "status": "frozen_before_test_sequence_loading",
        "weak_source_selection": [{"pair": s["pair"], "match_index": s["match_index"]} for s in weak_sources],
        "anchor_source_selection": [{"pair": s["pair"], "match_index": s["match_index"]} for s in anchor_sources],
        "calibration_pairs": calibration_pairs,
        "records": fit_records,
        "no_test_based_hyperparameter_selection": True,
    })
    sequence = read_cached_sequence(args.data_root / config["locked_test_sequence"])
    gt = reference_poses(sequence.path, [f.timestamp for f in sequence.features])
    rows = []
    fields = ["seed", "condition", "method", "reference_frame", "current_frame", "matches",
              "pose_valid", "reference_valid", "inliers", "injected_component_pixel_mse",
              "translation_error_m", "rotation_error_deg", "pnp_seconds"]
    with (output / "rgbd_c_pair_metrics.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields); writer.writeheader()
        for seed in args.seeds:
            for condition, strength in config["test_conditions"].items():
                for current in range(1, len(sequence.features)):
                    previous = current - 1
                    match = sequence.matches(previous, current)
                    features = correction_features(match.source_pixels, match.points, strength)
                    corrupted = inject_pixels(match.pixels, features)
                    reference = (invert_pose(gt[previous]) @ gt[current]
                                 if gt[previous] is not None and gt[current] is not None else None)
                    for method in METHODS:
                        pixels = corrected_pixels(corrupted, features, models[seed][method])
                        component_mse = float(np.mean((pixels - match.pixels) ** 2)) if len(pixels) else 0.0
                        pose, _, details = estimate_pose(match.points, pixels, seed=seed * 100003 + current)
                        error = pose_error(pose, reference) if pose is not None and reference is not None else None
                        row = {"seed": seed, "condition": condition, "method": method,
                               "reference_frame": previous, "current_frame": current,
                               "matches": len(match.points), "pose_valid": pose is not None,
                               "reference_valid": reference is not None, "inliers": details["inliers"],
                               "injected_component_pixel_mse": component_mse,
                               "translation_error_m": float(np.linalg.norm(error[:3])) if error is not None else None,
                               "rotation_error_deg": float(np.rad2deg(np.linalg.norm(error[3:]))) if error is not None else None,
                               "pnp_seconds": details["seconds"]}
                        rows.append(row); writer.writerow(row)
                print(json.dumps({"C_RGBD_seed": seed, "condition": condition, "completed_pairs": len(sequence.features) - 1}), flush=True)
    summaries = []
    for condition in config["test_conditions"]:
        for method in METHODS:
            selected = [r for r in rows if r["condition"] == condition and r["method"] == method]
            summaries.append({"condition": condition, "method": method, **summary_for(selected)})
    seed_summaries = [{"seed": seed, "condition": condition, "method": method,
                       **summary_for([r for r in rows if r["seed"] == seed and r["condition"] == condition and r["method"] == method])}
                      for seed in args.seeds for condition in config["test_conditions"] for method in METHODS]
    write_json(output / "rgbd_c_seed_metrics.json", seed_summaries)
    summary = {
        "status": "completed", "experiment": config["experiment"],
        "wall_seconds": time.perf_counter() - started,
        "original_training_sequences": 1, "original_calibration_sequences": 1, "original_test_sequences": 1,
        "test_sequence_frames": len(sequence.features), "original_test_frame_pairs": len(sequence.features) - 1,
        "label_noise_seeds": len(args.seeds), "total_pnp_pair_evaluations": len(rows),
        "all_test_pairs_retained": len(rows) == len(args.seeds) * len(config["test_conditions"]) * len(METHODS) * (len(sequence.features) - 1),
        "results": summaries,
        "max_solver_gap": max(record["solver"]["gap"] for record in fit_records),
        "max_signal_constraint_residual": max(record["solver"]["signal_residual"] for record in fit_records),
        "max_nuisance_constraint_residual": max(record["solver"]["nuisance_residual"] for record in fit_records),
        "limitations": [
            "This is real RGB-D image matching and relative PnP with controlled post-matching pixel-bias injection, not an ORB-SLAM3 or full SLAM benchmark.",
            "The clean detected pixel is a reference only for the added component; natural detection, matching, depth, and TUM reference-pose errors are not removed.",
            "The known corruption strength k and source-frame descriptors are available in this controlled setup; unknown natural corruption severity requires another model.",
            "Correspondences are held fixed across correction methods; this does not test redetection, reassociation, map consistency, BA, loop closure, or downstream tracking.",
            "Training, calibration and test use distinct original TUM sequences, but only one locked test sequence; adjacent frames and five noise seeds are not independent new environments.",
            "Reported pose-error means/RMSE use valid poses with available reference; failure and missing-reference counts are reported alongside them without dropping rows.",
            "Reference loading and bounded mismatch are supplied by controlled construction; real-world covariance and mean-error coverage is not certified.",
            "No metric or hyperparameter was selected after loading the locked desk test sequence.",
        ],
    }
    write_json(output / "rgbd_c_summary.json", summary)
    print(json.dumps({"C_RGBD_complete": True, "wall_seconds": summary["wall_seconds"],
                      "pair_evaluations": len(rows), "summary": str(output / "rgbd_c_summary.json")}))


if __name__ == "__main__":
    main()
