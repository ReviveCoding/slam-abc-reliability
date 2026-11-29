"""Canonical v11 geometry. Keep reference scoring and controlled truth out of online generation."""
from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter

import cv2
import numpy as np

from ..c_v3 import scheduled_pnp, subset_schedule
from ..c_v5 import hysteresis_refinement, pose_to_extrinsic, residuals_at_pose, score_schedule
from ..contracts.pose import rigid
from ..rgbd_backend import K, invert_pose, pose_error, projection_jacobian

PARTIAL = ("P25", "P50", "P75", "P100")
ONLINE = ("N", "M", *PARTIAL, "H", "F")
ORACLE = ("T25", "T50", "T75", "T100", "TF")
ALL = ONLINE + ORACLE


@dataclass
class Endpoint:
    pose: np.ndarray | None
    mask: np.ndarray
    reason: str
    seconds: float
    pixels: np.ndarray
    hypothesis: int


def schedule_endpoint(p, schedule, delta=None):
    start = perf_counter()
    uv = p.image_points if delta is None else p.image_points - delta
    pose, mask, info = scheduled_pnp(p.object_points, uv, schedule)
    return Endpoint(pose, mask, info["failure_reason"] or "", perf_counter() - start,
                    uv, info["selected_hypothesis"])


def fixed_endpoint(p, baseline, delta, iterations):
    """v10 frozen mask-LM initialization and termination, changing only target pixels."""
    start = perf_counter()
    pixels = p.image_points if delta is None else p.image_points - delta
    mask = baseline.mask
    pose = None
    reason = ""
    try:
        if baseline.pose is None:
            raise ValueError("missing_or_mismatched_baseline")
        if mask.sum() < 4:
            raise ValueError("insufficient_inliers_for_lm")
        rv, tv = pose_to_extrinsic(baseline.pose)
        rv, tv = cv2.solvePnPRefineLM(
            p.object_points[mask], pixels[mask], p.K, None, rv, tv,
            criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT,
                      iterations, float(np.finfo(np.float32).eps)))
        ext = np.eye(4)
        ext[:3, :3] = cv2.Rodrigues(rv)[0]
        ext[:3, 3] = tv.ravel()
        if not rigid(ext) or np.any((p.object_points[mask] @ ext[:3, :3].T + tv.ravel())[:, 2] <= 0):
            raise ValueError("invalid_pose_or_nonpositive_inlier_depth")
        pose = invert_pose(ext)
    except cv2.error as exc:
        reason = f"opencv_error:{exc.func}:{exc.code}"
    except (ValueError, np.linalg.LinAlgError) as exc:
        reason = str(exc)
    return Endpoint(pose, mask, reason, perf_counter() - start, pixels, baseline.hypothesis)


def online_endpoints(p, features, model, seed, iterations):
    start = perf_counter()
    if not np.array_equal(p.K, K):
        raise ValueError("scheduled solver requires the frozen v10 camera")
    schedule = subset_schedule(np.arange(len(p.image_points)), seed, hypotheses=48)
    schedule_seconds = perf_counter() - start
    base = schedule_endpoint(p, schedule)
    out = {"N": base, "M": fixed_endpoint(p, base, None, iterations)}
    start = perf_counter()
    correction = features @ model
    prediction_seconds = perf_counter() - start
    for step, action in enumerate(PARTIAL, 1):
        out[action] = fixed_endpoint(p, base, (.25 * step) * correction, iterations)
    start = perf_counter()
    uv = p.image_points - .5 * correction
    if base.pose is None:
        pose, mask, reason = None, base.mask, "invalid_baseline"
    else:
        pose, mask, info = hysteresis_refinement(p.object_points, uv, base.pose, base.mask,
                                                 tau_in=3., tau_out=4.)
        reason = info["failure_reason"] or ""
    out["H"] = Endpoint(pose, mask, reason, perf_counter() - start, uv, base.hypothesis)
    out["F"] = schedule_endpoint(p, schedule, correction)
    return out, schedule, schedule_seconds, prediction_seconds


def diagnostic_endpoints(p, features, baseline, schedule, iterations):
    from experiments.run_rgbd_c import TRUE_COEFFICIENTS

    start = perf_counter()
    controlled = features @ TRUE_COEFFICIENTS
    seconds = perf_counter() - start
    out = {action: fixed_endpoint(p, baseline, (.25 * step) * controlled, iterations)
           for step, action in enumerate(ORACLE[:-1], 1)}
    out["TF"] = schedule_endpoint(p, schedule, controlled)
    return out, seconds


def jaccard(a, b):
    union = np.count_nonzero(a | b)
    return np.count_nonzero(a & b) / union if union else np.nan


def quantiles(values, fractions):
    return np.quantile(values, fractions) if len(values) else np.full(len(fractions), np.nan)


def distance(a, b):
    if a is None or b is None:
        return np.nan, np.nan
    error = pose_error(a, b)
    return np.linalg.norm(error[:3]), np.linalg.norm(error[3:])


def residuals(p, uv, pose):
    if pose is None or not len(uv):
        return np.full(len(uv), np.nan)
    return np.linalg.norm(residuals_at_pose(p.object_points, uv, pose), axis=1)


def baseline_checks(p, base):
    cond = np.nan
    if base.pose is not None and base.mask.any():
        jac = projection_jacobian(p.object_points[base.mask], base.pose).reshape(-1, 6)
        cond = np.linalg.cond(jac)
    mt, mr = distance(base.pose, np.eye(4))
    return dict(baseline_jac_condition=cond, baseline_motion_m=mt, baseline_motion_rad=mr)


def common_context(p, base, full, schedule):
    # Replay the same minimal subsets at the baseline pixels. Dispersion is within this seed.
    hypotheses = score_schedule(p.object_points, p.image_points, schedule)
    top = hypotheses[:2]
    poses = []
    for h in top:
        ext = np.eye(4)
        ext[:3, :3] = cv2.Rodrigues(h.rvec)[0]
        ext[:3, 3] = h.tvec.ravel()
        poses.append(invert_pose(ext))
    dispersion = distance(*poses) if len(poses) == 2 else (np.nan, np.nan)
    inlier_gap = top[0].inliers - top[1].inliers if len(top) == 2 else np.nan
    if top and base.hypothesis >= 0 and top[0].index != base.hypothesis:
        raise ValueError("hypothesis replay differs from scheduled baseline")
    z = p.object_points[:, 2]
    depth = quantiles(z, [.1, .5, .9])
    source_uv = p.object_points[:, :2] / z[:, None] * p.K.diagonal()[:2] + p.K[:2, 2]
    motion = np.linalg.norm(source_uv - p.image_points, axis=1)
    dt, dr = distance(base.pose, full.pose)
    return dict(correspondences=len(z), depth_p10_m=depth[0], depth_median_m=depth[1],
                depth_p90_m=depth[2], flow_median_px=quantiles(motion, [.5])[0],
                hypothesis_inlier_gap=inlier_gap,
                hypothesis_dispersion_m=dispersion[0], hypothesis_dispersion_rad=dispersion[1],
                baseline_full_translation_m=dt, baseline_full_rotation_rad=dr,
                baseline_full_jaccard=jaccard(base.mask, full.mask))


def candidate_context(p, endpoint, base, base_residual):
    uv = endpoint.pixels
    mask = endpoint.mask
    d = residuals(p, uv, endpoint.pose)
    pre = residuals(p, uv, base.pose)
    r50, r90, r95 = quantiles(d[mask], [.5, .9, .95])
    shift = np.linalg.norm(p.image_points - uv, axis=1)
    dx, dr = distance(base.pose, endpoint.pose)
    selected = p.image_points[mask]
    center = p.K[:2, 2]
    quad = (selected[:, 0] >= center[0]).astype(int) + 2 * (selected[:, 1] >= center[1])
    span = np.ptp(selected, axis=0) if len(selected) else np.zeros(2)
    return dict(valid=int(endpoint.pose is not None), inliers=int(mask.sum()),
                mask_jaccard=jaccard(mask, base.mask),
                residual_mask_jaccard=jaccard(d <= 3., base.mask) if endpoint.pose is not None else np.nan,
                crossing_fraction=np.mean((pre <= 3.) != (base_residual <= 3.))
                if base.pose is not None and len(pre) else np.nan,
                correction_p95_px=quantiles(shift, [.95])[0], shift_m=dx, shift_rad=dr,
                residual_median_px=r50, residual_p90_px=r90, residual_p95_px=r95,
                quadrants=len(np.unique(quad)), bbox_area_fraction=span.prod() / (640 * 480))
