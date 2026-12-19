"""Optional development paths. Historical evaluations import the frozen modules directly."""

from __future__ import annotations

import hashlib
import time

import cv2
import numpy as np

from .b_policy import (
    Config, Policy, Rollout, Stream, features, paired_gain_bounds, paired_rollout, rollout,
)
from .c_v3 import _finite_matrix
from .rgbd_backend import K as CAMERA_K, invert_pose


def paired_summary(run: Rollout) -> dict:
    """Compute only the fields consumed by the paired estimator."""
    def seconds(key):
        return float(sum(row[key] for row in run.records) * run.config.dt)

    return {
        "true_seconds": seconds("true_ok"),
        "point_seconds": seconds("observed_ok"),
        "lower_seconds": seconds("lower_ok"),
        "upper_seconds": seconds("upper_ok"),
        "requests": run.final_state.requests,
        "refused": run.final_state.refused,
    }


def collect_pairs(streams: list[Stream], continuation: Policy, config: Config,
                  checkpoint_stride: int = 4, add_request_branch: bool = False) -> dict:
    xs, targets, occupancy0, occupancy1, rows = [], [], [], [], []
    for stream in streams:
        base = rollout(stream, continuation, config, checkpoint_stride=checkpoint_stride)
        checkpoints = list(base.checkpoints)
        if add_request_branch:
            for initial in base.checkpoints[::3]:
                branch = rollout(stream, continuation, config, initial=initial, first_action=1,
                                 checkpoint_stride=checkpoint_stride * 2)
                checkpoints.extend(cp for cp in branch.checkpoints[1:2])
        seen = set()
        for state in checkpoints:
            key = (state.tick, round(state.drift, 8), state.requests, state.reflected,
                   tuple((j.kind, round(j.remaining, 6)) for j in state.queue))
            if key in seen:
                continue
            seen.add(key)
            zero, one = paired_rollout(state, stream, continuation, config)
            s0, s1 = paired_summary(zero), paired_summary(one)
            lower, upper = paired_gain_bounds(s1, s0)
            xs.append(features(state, stream, config))
            targets.append([s1["point_seconds"] - s0["point_seconds"], lower, upper])
            occupancy0.append(zero.occupancy())
            occupancy1.append(one.occupancy())
            rows.append({"route_id": stream.route_id, "continuation_policy": continuation.name,
                         "tick": state.tick, "remaining_seconds": (config.horizon_steps - state.tick) * config.dt,
                         "delta_reference": targets[-1][0], "delta_true": s1["true_seconds"] - s0["true_seconds"],
                         "delta_lower": lower, "delta_upper": upper,
                         "requests0": s0["requests"], "requests1": s1["requests"],
                         "refused0": s0["refused"], "refused1": s1["refused"],
                         "point0": s0["point_seconds"], "point1": s1["point_seconds"],
                         "true0": s0["true_seconds"], "true1": s1["true_seconds"]})
    return {"x": np.asarray(xs), "targets": np.asarray(targets),
            "occupancy0": np.asarray(occupancy0), "occupancy1": np.asarray(occupancy1), "rows": rows}


def scheduled_pnp(points, pixels, schedule, *, correspondence_ids=None,
                  threshold=3., minimum_inliers=8, refine_iterations=20):
    """EPNP hypotheses on explicit subsets, fixed MSAC tie-break and one LM.

    All requested hypotheses are attempted. There is no confidence-based early
    stopping, no reliance on OpenCV's global RNG, and no GT input. Matching and
    correspondence construction precede this estimator. Inlier IDs are those
    selected before refinement; final residuals are also logged separately.
    """
    start = time.perf_counter()
    points, pixels = _finite_matrix(points, "points"), _finite_matrix(pixels, "pixels")
    if points.shape[1] != 3 or pixels.shape != (len(points), 2):
        raise ValueError("expected matched Nx3 points and Nx2 pixels")
    ids = np.arange(len(points), dtype=np.int64) if correspondence_ids is None else np.asarray(correspondence_ids, dtype=np.int64)
    if ids.shape != (len(points),) or len(np.unique(ids)) != len(ids):
        raise ValueError("correspondence IDs must be unique and matched")
    sched = np.asarray(schedule, dtype=np.int64)
    if sched.ndim != 2 or (len(sched) and sched.shape[1] < 4):
        raise ValueError("invalid subset schedule")
    if threshold <= 0 or minimum_inliers < 4 or refine_iterations < 1:
        raise ValueError("invalid PnP settings")
    mask = np.zeros(len(points), dtype=bool)
    details = {
        "valid": False, "matches": len(points), "inliers": 0,
        "hypotheses_requested": len(sched), "hypotheses_attempted": 0,
        "hypotheses_valid": 0, "invalid_hypotheses": 0, "selected_hypothesis": -1,
        "refinement_attempted": False, "refinement_iterations_limit": refine_iterations,
        "schedule_sha256": hashlib.sha256(np.ascontiguousarray(sched).tobytes()).hexdigest(),
        "inlier_ids": [], "initial_pose": None, "failure_reason": None,
        "score_rule": "maximum inlier count, then minimum sum clipped squared residual, then schedule index",
        "early_stopping": False,
    }
    def finish(pose):
        details["seconds"] = time.perf_counter() - start
        return pose, mask, details
    if len(points) < minimum_inliers or not len(sched):
        details["failure_reason"] = "insufficient_correspondences_or_schedule"
        return finish(None)
    index = {int(v): i for i, v in enumerate(ids)}
    try:
        mapped = np.fromiter((index[int(i)] for i in sched.flat), dtype=np.intp, count=sched.size).reshape(sched.shape)
    except KeyError as error:
        raise ValueError("schedule references an unavailable physical ID") from error
    # Canonical output-order reduction also makes numerical tie-break sums
    # invariant to a caller's harmless row permutation.
    canonical = np.argsort(ids)
    best = None
    for hi, row in enumerate(mapped):
        if len(np.unique(row)) != len(row):
            raise ValueError("hypothesis subset repeats a physical correspondence")
        details["hypotheses_attempted"] += 1
        try:
            ok, rvec, tvec = cv2.solvePnP(np.ascontiguousarray(points[row]),
                                        np.ascontiguousarray(pixels[row]),
                                        CAMERA_K, None, flags=cv2.SOLVEPNP_EPNP)
            if not ok or not np.isfinite(rvec).all() or not np.isfinite(tvec).all():
                raise ValueError("invalid minimal PnP")
            rot = cv2.Rodrigues(rvec)[0]
            camera = points @ rot.T + tvec.ravel()
            depth = camera[:, 2]
            projected = camera[:, :2] / np.maximum(depth[:, None], 1e-12)
            projected = projected * np.array([CAMERA_K[0, 0], CAMERA_K[1, 1]]) + CAMERA_K[:2, 2]
            residual = np.sum((projected - pixels)**2, axis=1)
            residual = np.where((depth > 1e-8) & np.isfinite(residual), residual, np.inf)
            inside = residual <= threshold**2
            key = (-int(inside.sum()), float(np.minimum(residual[canonical], threshold**2).sum()), hi)
            details["hypotheses_valid"] += 1
            if best is None or key < best[0]:
                best = (key, rvec.copy(), tvec.copy(), inside.copy())
        except (cv2.error, ValueError, FloatingPointError):
            details["invalid_hypotheses"] += 1
    if best is None or -best[0][0] < minimum_inliers:
        details["failure_reason"] = "no_consensus_with_minimum_inliers"
        return finish(None)
    key, rvec, tvec, selected_mask = best
    mask[:] = selected_mask
    before = np.eye(4)
    before[:3, :3] = cv2.Rodrigues(rvec)[0]
    before[:3, 3] = tvec.ravel()
    details.update(inliers=int(mask.sum()), selected_hypothesis=int(key[2]),
                   inlier_ids=sorted(int(x) for x in ids[mask]),
                   initial_pose=invert_pose(before).tolist(),
                   selected_score=float(key[1]), refinement_attempted=True)
    rows = canonical[mask[canonical]]
    try:
        rvec, tvec = cv2.solvePnPRefineLM(
            np.ascontiguousarray(points[rows]), np.ascontiguousarray(pixels[rows]),
            CAMERA_K, None, rvec, tvec,
            criteria=(cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_COUNT,
                      int(refine_iterations), 1e-8))
        camera_reference = np.eye(4)
        camera_reference[:3, :3] = cv2.Rodrigues(rvec)[0]
        camera_reference[:3, 3] = tvec.ravel()
        pose = invert_pose(camera_reference)
        projection = cv2.projectPoints(points[rows], rvec, tvec, CAMERA_K, None)[0].reshape(-1, 2)
        residual_norms = np.linalg.norm(projection - pixels[rows], axis=1)
        rmse = float(np.sqrt(np.mean(residual_norms**2)))
        selected_depth = (points[rows] @ camera_reference[:3, :3].T + tvec.ravel())[:, 2]
        positive_fraction = float(np.mean(selected_depth > 1e-8))
        details.update(post_refinement_positive_depth_fraction=positive_fraction,
                       post_refinement_inliers_within_threshold=int(np.sum(residual_norms <= threshold)),
                       post_refinement_p95_residual_px=float(np.quantile(residual_norms, .95)),
                       post_refinement_max_residual_px=float(np.max(residual_norms)))
        if not np.isfinite(pose).all() or not np.isfinite(rmse):
            raise ValueError("nonfinite refined pose")
        if positive_fraction < 1.:
            details["failure_reason"] = "post_refinement_nonpositive_inlier_depth"
            return finish(None)
        details.update(valid=True, reprojection_rmse_px=rmse)
        return finish(pose)
    except (cv2.error, ValueError):
        details["failure_reason"] = "refinement_failed"
        return finish(None)
