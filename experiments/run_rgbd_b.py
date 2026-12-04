"""Actual TUM RGB-D B pilot: extra keyframe interventions in ORB/PnP odometry.

No bundle adjustment, loop closure, async queue, or processing-delay treatment.
This is a small real-image integration audit, not an ORB-SLAM3 benchmark.
"""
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
from slam_reliability.rgbd_backend import (
    RGBDSequence, KeyframeTracker, TrackerState, reference_poses, invert_pose, pose_error,
)
from slam_reliability.b_policy import QuadraticRegressor, usable_time_bounds, paired_gain_bounds


def json_write(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, sort_keys=True), encoding="utf-8")


def csv_write(path, rows):
    if rows:
        with Path(path).open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)


def evaluation_reference(sequence):
    references = reference_poses(sequence.path, [f.timestamp for f in sequence.features])
    initial_index = next((i for i, ref in enumerate(references) if ref is not None), None)
    if initial_index is None:
        raise ValueError("no reference pose available for common initial alignment")
    anchor = invert_pose(references[initial_index])
    aligned = [None if ref is None else anchor @ ref for ref in references]
    return initial_index, aligned


def tracker_initial(sequence, index):
    return KeyframeTracker(sequence, TrackerState(index=index, keyframe=index))


def value_features(raw_features, index, frame_count, horizon_frames):
    # Remaining recording length is a declared finite-episode metadata feature.
    return np.r_[raw_features, min(horizon_frames, frame_count - index - 1) / horizon_frames]


def fixed_decision(name, f):
    if name == "native":
        return False
    if name == "aggressive":
        return True
    if name == "risk_heuristic":
        return bool(f[2] < 0.12 or f[3] < 0.65 or f[4] > 0.36)
    if name == "age4_heuristic":
        return bool(f[0] >= 0.5)
    raise ValueError(name)


def event_errors(sequence, events, aligned_reference):
    p, r, valid, durations = [], [], [], []
    for event in events:
        index = event["index"]
        reference = aligned_reference[index]
        if reference is None:
            p.append(np.nan)
            r.append(np.nan)
        else:
            error = pose_error(event["pose"], reference)
            p.append(float(np.linalg.norm(error[:3])))
            r.append(float(np.linalg.norm(error[3:])))
        valid.append(event["valid"])
        durations.append(sequence.features[index].timestamp - sequence.features[index - 1].timestamp)
    return np.asarray(p), np.asarray(r), np.asarray(valid, bool), np.asarray(durations)


def score_events(sequence, events, aligned_reference, *, pos_threshold, rot_threshold,
                 pos_bound=0.0, rot_bound=0.0):
    errors = event_errors(sequence, events, aligned_reference)
    return score_errors(errors, pos_threshold, rot_threshold, pos_bound, rot_bound)


def score_errors(errors, pos_threshold, rot_threshold, pos_bound=0.0, rot_bound=0.0):
    p, r, valid, durations = errors
    bounds = usable_time_bounds(p, pos_threshold, pos_bound, valid=valid, dt=durations,
                               reference_rotation_errors=r, rotation_threshold=rot_threshold,
                               reference_rotation_bounds=rot_bound)
    known_valid = valid & np.isfinite(p) & np.isfinite(r)
    quality = np.zeros(len(valid))
    quality[known_valid] = np.exp(-0.5 * ((p[known_valid] / pos_threshold) ** 2 + (r[known_valid] / rot_threshold) ** 2))
    qualified = bounds["point_mask"]
    known_outcome = ~valid | (np.isfinite(p) & np.isfinite(r))
    failed_accuracy = known_outcome & ~qualified
    failures = int(np.count_nonzero(failed_accuracy & ~np.r_[False, failed_accuracy[:-1]]))
    recoveries = int(np.count_nonzero(qualified[1:] & failed_accuracy[:-1]))
    tracking_failures = int(np.count_nonzero(~valid & np.r_[True, valid[:-1]]))
    tracking_recoveries = int(np.count_nonzero(valid[1:] & ~valid[:-1]))
    return {
        "point_seconds": bounds["point_seconds"], "lower_seconds": bounds["lower_seconds"],
        "upper_seconds": bounds["upper_seconds"], "unknown_reference_seconds": bounds["unknown_reference_seconds"],
        "duration_seconds": float(durations.sum()), "valid_seconds": float(durations @ valid),
        "quality_seconds": float(durations @ quality),
        "translation_rmse_m": float(np.sqrt(np.mean(p[known_valid] ** 2))) if np.any(known_valid) else None,
        "rotation_rmse_deg": float(np.rad2deg(np.sqrt(np.mean(r[known_valid] ** 2)))) if np.any(known_valid) else None,
        "valid_pose_count": int(known_valid.sum()), "failed_pose_count": int((~valid).sum()),
        "accuracy_failure_onsets": failures, "accuracy_recoveries": recoveries,
        "tracking_failure_onsets": tracking_failures, "tracking_recoveries": tracking_recoveries,
        "position_errors": p, "rotation_errors": r, "durations": durations,
    }


def run_policy(sequence, initial_index, name, *, model=None, threshold=0.0, horizon_frames=20,
               clear_registration_cache=False):
    if clear_registration_cache:
        sequence.match_cache.clear()
        sequence.pose_cache.clear()
    tracker = tracker_initial(sequence, initial_index)
    events = []
    started = time.perf_counter()
    for index in range(initial_index + 1, len(sequence.features)):
        if name == "direct_value":
            if model is None:
                raise ValueError("direct policy requires a fitted model")
            def decision(f, index=index):
                x = value_features(f, index, len(sequence.features), horizon_frames)
                return float(model.predict(x)) > threshold
        else:
            decision = lambda f: fixed_decision(name, f)
        events.append(tracker.step(index, policy=decision))
    seconds = time.perf_counter() - started
    return tracker, events, seconds


def collect_pairs(sequence, initial_index, aligned_reference, *, horizon_frames=20,
                  pos_threshold=0.05, rot_threshold=np.deg2rad(5.0), stride=2):
    baseline = tracker_initial(sequence, initial_index)
    x, target, rows = [], [], []
    eligible_count = 0
    for index in range(initial_index + 1, len(sequence.features) - 1):
        event = baseline.step(index)
        if not event["legal"]:
            continue
        eligible_count += 1
        if (eligible_count - 1) % stride:
            continue
        initial = baseline.state.clone()
        zero = KeyframeTracker(sequence, initial)
        one = KeyframeTracker(sequence, initial)
        accepted = one.insert_current()
        if not accepted:
            raise RuntimeError("a declared eligible intervention was not accepted")
        end = min(index + horizon_frames, len(sequence.features) - 1)
        events0 = [zero.step(j) for j in range(index + 1, end + 1)]
        events1 = [one.step(j) for j in range(index + 1, end + 1)]
        s0 = score_events(sequence, events0, aligned_reference, pos_threshold=pos_threshold, rot_threshold=rot_threshold)
        s1 = score_events(sequence, events1, aligned_reference, pos_threshold=pos_threshold, rot_threshold=rot_threshold)
        delta = s1["point_seconds"] - s0["point_seconds"]
        x.append(value_features(event["features"], index, len(sequence.features), horizon_frames))
        target.append(delta)
        rows.append({"sequence": sequence.name, "checkpoint_frame": index, "endpoint_frame": end,
                     "continuation": "native", "extra_accepted": accepted,
                     "duration_seconds": s0["duration_seconds"],
                     "usable0_seconds": s0["point_seconds"], "usable1_seconds": s1["point_seconds"],
                     "delta_usable_seconds": delta, "delta_quality_seconds": s1["quality_seconds"] - s0["quality_seconds"],
                     "translation_rmse0": s0["translation_rmse_m"], "translation_rmse1": s1["translation_rmse_m"],
                     "rotation_rmse0_deg": s0["rotation_rmse_deg"], "rotation_rmse1_deg": s1["rotation_rmse_deg"],
                     "failed0": s0["failed_pose_count"], "failed1": s1["failed_pose_count"],
                     "keyframes0": zero.state.keyframe_count - initial.keyframe_count,
                     "keyframes1": one.state.keyframe_count - initial.keyframe_count,
                     "partial_final_window": end - index < horizon_frames})
    return np.asarray(x), np.asarray(target), rows


def strip_arrays(summary):
    return {k: v for k, v in summary.items() if not isinstance(v, np.ndarray)}


def policy_comparisons(route_rows, reference_rows):
    """Descriptive route contrasts and conditional reference sensitivity only."""
    comparisons = []
    for split in ("train", "calibration", "locked_test"):
        selected = {r["policy"]: r for r in route_rows if r["split"] == split}
        for baseline in ("native", "risk_heuristic"):
            action, control = selected["direct_value"], selected[baseline]
            intervals = []
            for bound_action in reference_rows:
                if bound_action["split"] != split or bound_action["policy"] != "direct_value":
                    continue
                bound_control = next(r for r in reference_rows if r["split"] == split
                    and r["policy"] == baseline
                    and r["assumed_position_bound_m"] == bound_action["assumed_position_bound_m"]
                    and r["assumed_rotation_bound_deg"] == bound_action["assumed_rotation_bound_deg"])
                lower, upper = paired_gain_bounds(bound_action, bound_control)
                intervals.append({"assumed_position_bound_m": bound_action["assumed_position_bound_m"],
                                  "assumed_rotation_bound_deg": bound_action["assumed_rotation_bound_deg"],
                                  "gain_lower_seconds": lower, "gain_upper_seconds": upper})
            comparisons.append({"split": split, "policy": "direct_value", "baseline": baseline,
                                "gain_accuracy_qualified_seconds": action["point_seconds"] - control["point_seconds"],
                                "extra_keyframe_difference": action["extra_keyframes"] - control["extra_keyframes"],
                                "reference_sensitivity": intervals,
                                "uncertainty": "one original route, descriptive only; reference assumptions are unvalidated"})
    return comparisons


def audit_existing(data_path, output):
    """Replay frozen policies and paired outcomes after backend boundary fixes.

    No training, threshold selection, or protocol change takes place. Additional
    failure/recovery counts and route contrasts are descriptive diagnostics.
    """
    previous = json.loads((output / "rgbd_b_summary.json").read_text())
    protocol = previous["protocol"]
    saved_model = np.load(output / "rgbd_b_model.npz")
    model = QuadraticRegressor(saved_model["coefficient"])
    threshold = float(saved_model["threshold"])
    saved_trajectories = np.load(output / "rgbd_b_trajectories.npz")
    with (output / "rgbd_b_frame_results.csv").open() as f:
        frame_rows = list(csv.DictReader(f))
    with (output / "rgbd_b_paired_effects.csv").open() as f:
        pair_rows = list(csv.DictReader(f))
    checks = []
    updated_rows = []
    for split, sequence_name in protocol["split"].items():
        print(f"RGBD B frozen audit: {split}", flush=True)
        sequence = RGBDSequence(data_path / sequence_name)
        initial, references = evaluation_reference(sequence)
        register = sequence.registration
        observed = {}
        def audited_registration(reference, current):
            result = register(reference, current)
            relative, _, details = result
            observed[(reference, current)] = {
                "zero_rmse": details.get("reprojection_rmse_px") == 0,
                "nonfinite_returned_pose": relative is not None and not np.isfinite(relative).all(),
                "pose_returned_despite_invalid_flag": relative is not None and not details.get("valid", False),
            }
            return result
        sequence.registration = audited_registration
        route_checks = []
        for old in previous["whole_route_results"]:
            if old["split"] != split:
                continue
            tracker, events, _ = run_policy(sequence, initial, old["policy"], model=model,
                threshold=threshold, horizon_frames=protocol["pair_horizon_frames"])
            score = score_events(sequence, events, references,
                pos_threshold=protocol["position_threshold_m"],
                rot_threshold=np.deg2rad(protocol["rotation_threshold_deg"]))
            poses = np.asarray([e["pose"] for e in events])
            prior = saved_trajectories[f"{split}_{old['policy']}"]
            rows = [r for r in frame_rows if r["split"] == split and r["policy"] == old["policy"]]
            equal = len(rows) == len(events) and all(
                (e["index"], e["extra_keyframe"], e["native_keyframe"], e["valid"]) ==
                (int(r["frame"]), r["extra"] == "True", r["native"] == "True", r["valid"] == "True")
                for e, r in zip(events, rows))
            difference = float(np.max(np.abs(poses - prior)))
            value_difference = float(score["point_seconds"] - old["point_seconds"])
            route_checks.append({"policy": old["policy"], "max_pose_entry_difference": difference,
                "actions_and_validity_equal": equal, "qualified_seconds_difference": value_difference})
            enriched = dict(old)
            for key in ("accuracy_failure_onsets", "accuracy_recoveries", "tracking_failure_onsets", "tracking_recoveries"):
                enriched[key] = score[key]
            updated_rows.append(enriched)
        _, _, new_pairs = collect_pairs(sequence, initial, references,
            horizon_frames=protocol["pair_horizon_frames"], pos_threshold=protocol["position_threshold_m"],
            rot_threshold=np.deg2rad(protocol["rotation_threshold_deg"]), stride=protocol["pair_checkpoint_stride"])
        old_pairs = {int(r["checkpoint_frame"]): r for r in pair_rows if r["split"] == split}
        pair_equal = len(old_pairs) == len(new_pairs) and all(
            r["checkpoint_frame"] in old_pairs and abs(r["delta_usable_seconds"] -
                float(old_pairs[r["checkpoint_frame"]]["delta_usable_seconds"])) < 1e-12
            for r in new_pairs)
        counts = {key: sum(int(v[key]) for v in observed.values()) for key in
            ("zero_rmse", "nonfinite_returned_pose", "pose_returned_despite_invalid_flag")}
        checks.append({"split": split, "unique_registration_pairs": len(observed),
                       **counts, "route_checks": route_checks,
                       "paired_checkpoint_count": len(new_pairs), "paired_targets_equal": pair_equal})
    consistent = all(r["paired_targets_equal"] and all(c["actions_and_validity_equal"] and
        c["max_pose_entry_difference"] == 0 and c["qualified_seconds_difference"] == 0 for c in r["route_checks"])
        for r in checks)
    audit = {"frozen_model_retrained": False, "original_backend_sha256": protocol["backend_sha256"],
             "audited_backend_sha256": hashlib.sha256((ROOT / "slam_reliability" / "rgbd_backend.py").read_bytes()).hexdigest(),
             "all_primary_results_unchanged": consistent, "checks": checks}
    json_write(output / "rgbd_b_backend_audit.json", audit)
    if not consistent:
        raise RuntimeError("backend replay changed original B results; inspect audit before claiming unchanged")
    comparisons = policy_comparisons(updated_rows, previous["reference_sensitivity"])
    previous["whole_route_results"] = updated_rows
    previous["policy_comparisons"] = comparisons
    previous["backend_boundary_audit"] = audit
    json_write(output / "rgbd_b_summary.json", previous)
    json_write(output / "rgbd_b_policy_comparisons.json", comparisons)
    csv_write(output / "rgbd_b_route_results.csv", updated_rows)
    print(json.dumps(audit, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=ROOT / "data")
    parser.add_argument("--output", type=Path, default=ROOT / "results")
    parser.add_argument("--audit-existing", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if args.audit_existing:
        audit_existing(args.data, args.output)
        return
    tau_p, tau_r, horizon = 0.05, np.deg2rad(5.0), 20
    threshold_candidates = [0.0, 0.02, 0.05, 0.10, 0.25, 0.50]
    sensitivity = [(0.0, 0.0), (0.005, 0.5), (0.010, 1.0), (0.020, 2.0)]
    protocol = {
        "evidence_level": "actual_TUM_RGBD_images_in_small_ORB_PnP_keyframe_odometry_backend",
        "backend_not_ORB_SLAM3": True,
        "no_BA_no_loopclosure_no_async_queue_no_delay_treatment": True,
        "split": {"train": "rgbd_dataset_freiburg1_xyz", "calibration": "rgbd_dataset_freiburg1_rpy",
                  "locked_test": "rgbd_dataset_freiburg1_desk"},
        "feature_inputs": ["keyframe_age", "match_count", "inlier_count", "inlier_fraction", "reprojection_rmse", "past_validity", "remaining_window_fraction"],
        "forbidden_features": ["ground_truth_pose", "pose_error", "future_image", "reference_uncertainty"],
        "position_threshold_m": tau_p, "rotation_threshold_deg": 5.0,
        "pair_horizon_frames": horizon, "pair_checkpoint_stride": 2,
        "continuation_policy": "native", "extra_activation": "immediate at eligible current pose",
        "ridge_penalty": 2.0, "threshold_candidates_seconds": threshold_candidates,
        "calibration_selection": "whole-rpy reference accuracy-qualified duration, then fewer extras, then higher threshold",
        "reference_sensitivity_grid_position_m_rotation_deg": sensitivity,
        "reference_bound_status": "hypothetical sensitivity assumptions, not validated TUM reference bounds",
        "alignment": "common first reference-covered frame; no per-policy trajectory alignment",
        "uncertainty": "one route per split, no frame bootstrap or statistical superiority claim",
        "learned_policy_scope": "native-continuation rolling-window value proxy evaluated as a repeated controller; no monotonic-improvement guarantee",
        "timing_scope": "geometry-and-policy timing excludes offline feature extraction and real async scheduling; utility does not apply a measured deadline",
        "backend_sha256": hashlib.sha256((ROOT / "slam_reliability" / "rgbd_backend.py").read_bytes()).hexdigest(),
    }
    # Written before loading or evaluating the locked desk sequence.
    json_write(args.output / "rgbd_b_protocol.json", protocol)
    sequence_names = protocol["split"]
    train = RGBDSequence(args.data / sequence_names["train"])
    first_train, ref_train = evaluation_reference(train)
    print("RGBD B: train pairs xyz", flush=True)
    x, y, training_rows = collect_pairs(train, first_train, ref_train, horizon_frames=horizon,
                                       pos_threshold=tau_p, rot_threshold=tau_r)
    if not len(x):
        raise RuntimeError("no eligible training checkpoints")
    model = QuadraticRegressor.fit(x, y, penalty=2.0)
    calibration = RGBDSequence(args.data / sequence_names["calibration"])
    first_cal, ref_cal = evaluation_reference(calibration)
    candidates = []
    print("RGBD B: calibrating whole rpy route", flush=True)
    for threshold in threshold_candidates:
        tracker, events, _ = run_policy(calibration, first_cal, "direct_value", model=model,
                                       threshold=threshold, horizon_frames=horizon)
        score = score_events(calibration, events, ref_cal, pos_threshold=tau_p, rot_threshold=tau_r)
        candidates.append({"threshold_seconds": threshold, "point_seconds": score["point_seconds"],
                           "extra_keyframes": tracker.state.extra_requests,
                           "translation_rmse_m": score["translation_rmse_m"]})
    chosen = max(candidates, key=lambda c: (round(c["point_seconds"], 9), -c["extra_keyframes"], c["threshold_seconds"]))
    threshold = chosen["threshold_seconds"]
    json_write(args.output / "rgbd_b_calibration.json", {"candidates": candidates, "selected": chosen,
                                                        "test_opened": False})
    np.savez_compressed(args.output / "rgbd_b_model.npz", coefficient=model.coefficient, threshold=threshold)
    # Evaluation occurs only after the model and calibration decision are frozen.
    test = RGBDSequence(args.data / sequence_names["locked_test"])
    first_test, ref_test = evaluation_reference(test)
    all_rows, trajectory_rows, sensitivity_rows, pair_rows = [], [], [], []
    for row in training_rows:
        pair_rows.append({"split": "train", **row})
    all_trajectories = {}
    datasets = [("train", train, first_train, ref_train),
                ("calibration", calibration, first_cal, ref_cal),
                ("locked_test", test, first_test, ref_test)]
    modes = ["native", "risk_heuristic", "age4_heuristic", "aggressive", "direct_value"]
    for split, sequence, initial, references in datasets:
        print(f"RGBD B: evaluating {split} {sequence.name}", flush=True)
        for mode in modes:
            tracker, events, runtime = run_policy(sequence, initial, mode, model=model, threshold=threshold,
                                                 horizon_frames=horizon, clear_registration_cache=True)
            errors = event_errors(sequence, events, references)
            score = score_errors(errors, tau_p, tau_r)
            row = {"split": split, "sequence": sequence.name, "policy": mode,
                   "initial_reference_frame": initial, "frames": len(sequence.features),
                   **strip_arrays(score), "extra_keyframes": tracker.state.extra_requests,
                   "total_keyframes": tracker.state.keyframe_count,
                   "geometry_and_policy_seconds": runtime}
            all_rows.append(row)
            all_trajectories[f"{split}_{mode}"] = np.asarray([e["pose"] for e in events])
            for j, event in enumerate(events):
                trajectory_rows.append({"split": split, "sequence": sequence.name, "policy": mode,
                                        "frame": event["index"], "timestamp": event["timestamp"],
                                        "valid": event["valid"], "legal_extra": event["legal"],
                                        "extra": event["extra_keyframe"], "native": event["native_keyframe"],
                                        "keyframe_before": event["keyframe_before"],
                                        "inliers": event["inliers"], "matches": event["matches"],
                                        "position_error_m": score["position_errors"][j],
                                        "rotation_error_deg": float(np.rad2deg(score["rotation_errors"][j]))})
            positions, rotations, valid, durations = errors
            for pbound, rbound_deg in sensitivity:
                bounds = usable_time_bounds(
                    positions, tau_p, pbound, valid=valid, dt=durations,
                    reference_rotation_errors=rotations, rotation_threshold=tau_r,
                    reference_rotation_bounds=np.deg2rad(rbound_deg),
                )
                sensitivity_rows.append({"split": split, "sequence": sequence.name, "policy": mode,
                                         "assumed_position_bound_m": pbound, "assumed_rotation_bound_deg": rbound_deg,
                                         "lower_seconds": bounds["lower_seconds"], "upper_seconds": bounds["upper_seconds"],
                                         "point_seconds": bounds["point_seconds"]})
        if split != "train":
            _, _, rows = collect_pairs(sequence, initial, references, horizon_frames=horizon,
                                        pos_threshold=tau_p, rot_threshold=tau_r)
            pair_rows.extend({"split": split, **row} for row in rows)
    # A/A repeat re-runs PnP after clearing pose and match caches.
    aa0, e0, _ = run_policy(test, first_test, "direct_value", model=model, threshold=threshold,
                            clear_registration_cache=True)
    aa1, e1, _ = run_policy(test, first_test, "direct_value", model=model, threshold=threshold,
                            clear_registration_cache=True)
    max_pose_difference = float(max(np.max(np.abs(a["pose"] - b["pose"])) for a, b in zip(e0, e1)))
    aa_actions_equal = all((a["extra_keyframe"], a["native_keyframe"], a["valid"]) ==
                          (b["extra_keyframe"], b["native_keyframe"], b["valid"]) for a, b in zip(e0, e1))
    csv_write(args.output / "rgbd_b_route_results.csv", all_rows)
    csv_write(args.output / "rgbd_b_frame_results.csv", trajectory_rows)
    csv_write(args.output / "rgbd_b_paired_effects.csv", pair_rows)
    csv_write(args.output / "rgbd_b_reference_sensitivity.csv", sensitivity_rows)
    comparisons = policy_comparisons(all_rows, sensitivity_rows)
    json_write(args.output / "rgbd_b_policy_comparisons.json", comparisons)
    np.savez_compressed(args.output / "rgbd_b_trajectories.npz", **all_trajectories)
    pair_summary = []
    for split in ("train", "calibration", "locked_test"):
        rows = [r for r in pair_rows if r["split"] == split]
        delta = np.array([r["delta_usable_seconds"] for r in rows])
        delta_quality = np.array([r["delta_quality_seconds"] for r in rows])
        pair_summary.append({"split": split, "checkpoints": len(rows),
                             "positive_usable_effects": int((delta > 1e-8).sum()),
                             "negative_usable_effects": int((delta < -1e-8).sum()),
                             "zero_usable_effects": int((abs(delta) <= 1e-8).sum()),
                             "mean_usable_effect_seconds": float(delta.mean()),
                             "min_usable_effect_seconds": float(delta.min()), "max_usable_effect_seconds": float(delta.max()),
                             "positive_quality_effects": int((delta_quality > 1e-8).sum()),
                             "negative_quality_effects": int((delta_quality < -1e-8).sum())})
    summary = {"protocol": protocol, "chosen_threshold_seconds": threshold,
               "training_pairs": len(training_rows), "pair_summary": pair_summary,
               "whole_route_results": all_rows,
               "policy_comparisons": comparisons,
               "aa_fresh_registration_max_pose_entry_difference": max_pose_difference,
               "aa_actions_equal": aa_actions_equal,
               "reference_sensitivity": sensitivity_rows,
               "interpretation": "one original sequence per split; real image intervention pilot, no statistical generalization or delay benefit established"}
    json_write(args.output / "rgbd_b_summary.json", summary)
    print(json.dumps({"completed": True, "threshold": threshold, "pair_summary": pair_summary,
                      "aa_pose_difference": max_pose_difference, "aa_actions_equal": aa_actions_equal,
                      "route_results": all_rows}, indent=2), flush=True)


if __name__ == "__main__":
    main()
