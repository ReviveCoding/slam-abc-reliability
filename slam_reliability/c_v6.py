"""C v6 scale-adaptive and branch-preserving correction utilities.

This module extends v5 without modifying earlier implementations.  The methods
are diagnostic/research estimators; they do not provide true-pose safety unless
all stated observation-error assumptions hold.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable
import math
import time

import cv2
import numpy as np

from .c_v5 import (
    Hypothesis,
    pose_to_extrinsic,
    residuals_at_pose,
    refine_from_extrinsic,
    inlier_jaccard,
)
from .rgbd_backend import K as CAMERA_K, invert_pose


def _mat(x, name: str, cols: int | None = None) -> np.ndarray:
    a = np.asarray(x, dtype=float)
    if a.ndim != 2 or not np.isfinite(a).all() or (cols is not None and a.shape[1] != cols):
        raise ValueError(f"{name} must be a finite matrix")
    return a


def robust_component_scale(residuals: np.ndarray, mask: np.ndarray | None = None,
                           *, floor: float = 0.65, ceiling: float = 1.50) -> float:
    """Robust per-coordinate residual scale.

    The 1.4826*MAD scale is computed on x/y components, not residual norms.
    A clipped scale is returned to avoid degenerate thresholds from very small
    samples.  The clipping values are algorithm hyperparameters, not guarantees.
    """
    r = _mat(residuals, "residuals", 2)
    if mask is not None:
        m = np.asarray(mask, dtype=bool)
        if m.shape != (len(r),):
            raise ValueError("mask mismatch")
        r = r[m]
    if len(r) < 4:
        return float(floor)
    x = r.reshape(-1)
    med = float(np.median(x))
    mad = float(1.4826 * np.median(np.abs(x - med)))
    if not np.isfinite(mad) or mad < 1e-9:
        mad = float(np.sqrt(np.mean((x - med) ** 2)))
    return float(np.clip(mad, floor, ceiling))


def adaptive_thresholds(scale: float, a_in: float, a_out: float,
                        *, lower: float = 1.5, upper: float = 6.0) -> tuple[float, float]:
    if not np.isfinite(scale) or scale <= 0 or not (0 < a_in <= a_out):
        raise ValueError("invalid scale/multipliers")
    tin = float(np.clip(a_in * scale, lower, upper))
    tout = float(np.clip(a_out * scale, max(tin, lower), upper))
    return tin, tout


def exponential_smooth(current: float, previous: float | None, beta: float = 0.8) -> float:
    if not 0 <= beta < 1:
        raise ValueError("beta must be in [0,1)")
    if previous is None or not np.isfinite(previous):
        return float(current)
    return float(beta * previous + (1.0 - beta) * current)


def hard_hysteresis_mask(points, corrected_pixels, baseline_pose, baseline_mask,
                         *, tau_in: float, tau_out: float):
    if not 0 < tau_in <= tau_out:
        raise ValueError("require 0 < tau_in <= tau_out")
    norm = np.linalg.norm(residuals_at_pose(points, corrected_pixels, baseline_pose), axis=1)
    base = np.asarray(baseline_mask, dtype=bool)
    if base.shape != (len(norm),):
        raise ValueError("baseline mask mismatch")
    mask = (base & (norm <= tau_out)) | (~base & (norm <= tau_in))
    return mask, norm


def hard_hysteresis_refinement(points, corrected_pixels, baseline_pose, baseline_mask,
                               *, tau_in: float, tau_out: float,
                               report_threshold: float = 3.0, iterations: int = 20):
    mask, norm = hard_hysteresis_mask(points, corrected_pixels, baseline_pose, baseline_mask,
                                      tau_in=tau_in, tau_out=tau_out)
    rvec, tvec = pose_to_extrinsic(baseline_pose)
    pose, info = refine_from_extrinsic(points, corrected_pixels, mask, rvec, tvec,
                                       threshold=report_threshold, iterations=iterations)
    base = np.asarray(baseline_mask, dtype=bool)
    info.update(
        tau_in=float(tau_in), tau_out=float(tau_out),
        retained_baseline_inliers=int(np.sum(mask & base)),
        added_new_inliers=int(np.sum(mask & ~base)),
        removed_baseline_inliers=int(np.sum(~mask & base)),
        pre_refine_mask_size=int(mask.sum()),
        pre_refine_p95_residual=float(np.quantile(norm[mask], .95)) if mask.any() else None,
    )
    return pose, mask, info


def soft_hysteresis_weights(points, corrected_pixels, baseline_pose, baseline_mask,
                            *, tau_in: float, tau_out: float, temperature: float = 0.35,
                            weight_floor: float = 1e-3):
    if not 0 < tau_in <= tau_out or temperature <= 0:
        raise ValueError("invalid hysteresis parameters")
    norm = np.linalg.norm(residuals_at_pose(points, corrected_pixels, baseline_pose), axis=1)
    base = np.asarray(baseline_mask, dtype=bool)
    logits = np.where(base, (tau_out - norm) / temperature, (tau_in - norm) / temperature)
    logits = np.clip(logits, -60.0, 60.0)
    weights = 1.0 / (1.0 + np.exp(-logits))
    weights = np.clip(weights, weight_floor, 1.0)
    return weights, norm


def _project_with_jacobian(points: np.ndarray, rvec: np.ndarray, tvec: np.ndarray):
    proj, jac = cv2.projectPoints(np.ascontiguousarray(points), rvec, tvec, CAMERA_K, None)
    return proj.reshape(-1, 2), np.asarray(jac[:, :6], dtype=float)


def _weighted_cost(residual: np.ndarray, weights: np.ndarray, huber_delta: float) -> float:
    norm = np.linalg.norm(residual, axis=1)
    quad = norm <= huber_delta
    rho = np.where(quad, 0.5 * norm ** 2, huber_delta * (norm - 0.5 * huber_delta))
    return float(np.sum(weights * rho))


def weighted_refine_pose(points, pixels, baseline_pose, weights, *,
                         iterations: int = 12, damping: float = 1e-4,
                         huber_delta: float = 3.0, minimum_effective_points: float = 8.0):
    """Weighted robust Gauss-Newton refinement around a baseline pose.

    Weights are fixed during the solve.  This is a research implementation and
    is not a drop-in replacement for a production bundle-adjustment backend.
    """
    points = _mat(points, "points", 3)
    pixels = _mat(pixels, "pixels", 2)
    w = np.asarray(weights, dtype=float)
    if len(points) != len(pixels) or w.shape != (len(points),) or not np.isfinite(w).all():
        raise ValueError("weighted refinement input mismatch")
    started = time.perf_counter()
    info = {"valid": False, "failure_reason": None, "effective_points": float(w.sum())}
    if float(w.sum()) < minimum_effective_points or np.sum(w > 0.05) < 8:
        info.update(failure_reason="insufficient_effective_points", seconds=time.perf_counter() - started)
        return None, info
    rvec, tvec = pose_to_extrinsic(baseline_pose)
    x = np.r_[rvec.ravel(), tvec.ravel()].astype(float)
    lam = float(damping)
    try:
        prev = math.inf
        accepted = 0
        for _ in range(int(iterations)):
            rvec = x[:3].reshape(3, 1); tvec = x[3:].reshape(3, 1)
            proj, jac = _project_with_jacobian(points, rvec, tvec)
            residual = proj - pixels
            norms = np.linalg.norm(residual, axis=1)
            huber_w = np.ones_like(norms)
            large = norms > huber_delta
            huber_w[large] = huber_delta / np.maximum(norms[large], 1e-12)
            total_w = np.clip(w * huber_w, 1e-12, None)
            sw = np.repeat(np.sqrt(total_w), 2)
            rw = residual.reshape(-1) * sw
            jw = jac * sw[:, None]
            h = jw.T @ jw
            g = jw.T @ rw
            diag = np.maximum(np.diag(h), 1.0)
            step = -np.linalg.solve(h + lam * np.diag(diag), g)
            if not np.isfinite(step).all():
                raise FloatingPointError("nonfinite step")
            current = _weighted_cost(residual, w, huber_delta)
            accepted_step = False
            factor = 1.0
            for _ls in range(8):
                xn = x + factor * step
                pn, _ = _project_with_jacobian(points, xn[:3].reshape(3, 1), xn[3:].reshape(3, 1))
                rn = pn - pixels
                cost = _weighted_cost(rn, w, huber_delta)
                if cost <= current + 1e-12:
                    x = xn; prev = cost; accepted += 1; accepted_step = True; lam = max(lam * 0.5, 1e-8)
                    break
                factor *= 0.5
            if not accepted_step:
                lam = min(lam * 10.0, 1e8)
            if np.linalg.norm(factor * step) < 1e-8:
                break
        rvec = x[:3].reshape(3, 1); tvec = x[3:].reshape(3, 1)
        rot = cv2.Rodrigues(rvec)[0]
        camera = points @ rot.T + tvec.ravel()
        if np.any(camera[:, 2] <= 1e-8):
            raise ValueError("nonpositive depth")
        proj, _ = _project_with_jacobian(points, rvec, tvec)
        residual = proj - pixels
        ext = np.eye(4); ext[:3, :3] = rot; ext[:3, 3] = tvec.ravel()
        pose = invert_pose(ext)
        if not np.isfinite(pose).all():
            raise ValueError("nonfinite pose")
        norm = np.linalg.norm(residual, axis=1)
        info.update(valid=True, seconds=time.perf_counter() - started,
                    accepted_steps=int(accepted), weighted_cost=float(_weighted_cost(residual, w, huber_delta)),
                    reprojection_rmse_px=float(np.sqrt(np.mean(norm ** 2))),
                    p95_residual_px=float(np.quantile(norm, .95)), max_residual_px=float(norm.max()))
        return pose, info
    except (cv2.error, ValueError, FloatingPointError, np.linalg.LinAlgError) as exc:
        info.update(failure_reason=type(exc).__name__, seconds=time.perf_counter() - started)
        return None, info


def soft_hysteresis_refinement(points, corrected_pixels, baseline_pose, baseline_mask,
                               *, tau_in: float, tau_out: float, temperature: float = 0.35,
                               iterations: int = 12, huber_delta: float = 3.0):
    weights, norm = soft_hysteresis_weights(points, corrected_pixels, baseline_pose, baseline_mask,
                                            tau_in=tau_in, tau_out=tau_out,
                                            temperature=temperature)
    pose, info = weighted_refine_pose(points, corrected_pixels, baseline_pose, weights,
                                      iterations=iterations, huber_delta=huber_delta)
    pseudo_mask = weights >= 0.5
    base = np.asarray(baseline_mask, dtype=bool)
    info.update(tau_in=float(tau_in), tau_out=float(tau_out), temperature=float(temperature),
                mean_weight=float(np.mean(weights)), effective_weight=float(np.sum(weights)),
                retained_baseline_inliers=int(np.sum(pseudo_mask & base)),
                added_new_inliers=int(np.sum(pseudo_mask & ~base)),
                removed_baseline_inliers=int(np.sum(~pseudo_mask & base)),
                pre_refine_p95_residual=float(np.quantile(norm[pseudo_mask], .95)) if pseudo_mask.any() else None)
    return pose, pseudo_mask, info, weights


def threshold_crossing_stats(points, baseline_pixels, corrected_pixels, baseline_pose,
                             *, threshold: float = 3.0, temperature: float = 0.25):
    base = np.linalg.norm(residuals_at_pose(points, baseline_pixels, baseline_pose), axis=1)
    corr = np.linalg.norm(residuals_at_pose(points, corrected_pixels, baseline_pose), axis=1)
    hard = int(np.sum((base <= threshold) != (corr <= threshold)))
    margin = np.abs(base - threshold)
    movement = np.abs(corr - base)
    logits = np.clip((movement - margin) / max(temperature, 1e-6), -60.0, 60.0)
    soft = float(np.sum(1.0 / (1.0 + np.exp(-logits))))
    return {
        "hard_crossings": hard,
        "hard_crossing_fraction": float(hard / max(len(base), 1)),
        "soft_crossing_score": soft,
        "soft_crossing_fraction": float(soft / max(len(base), 1)),
        "median_margin_px": float(np.median(margin)),
        "minimum_margin_px": float(np.min(margin)) if len(margin) else None,
    }


def choose_strength_by_crossing(points, baseline_pixels, corrected_by_alpha, baseline_pose, *,
                                allowed=(1.0, .75, .5, .25, 0.0), threshold: float = 3.0,
                                max_hard_fraction: float | None = None,
                                max_soft_fraction: float | None = None):
    diagnostics = {}
    for alpha in allowed:
        stats = threshold_crossing_stats(points, baseline_pixels, corrected_by_alpha[float(alpha)],
                                         baseline_pose, threshold=threshold)
        diagnostics[str(float(alpha))] = stats
        if alpha == 0:
            return 0.0, diagnostics
        if max_hard_fraction is not None and stats["hard_crossing_fraction"] > max_hard_fraction:
            continue
        if max_soft_fraction is not None and stats["soft_crossing_fraction"] > max_soft_fraction:
            continue
        return float(alpha), diagnostics
    return 0.0, diagnostics


def replay_margin(hypotheses: Iterable[Hypothesis], points, pixels, *, threshold: float = 3.0,
                  top_k: int = 16):
    """Rescore baseline hypotheses and return a normalized top-2 margin."""
    points = _mat(points, "points", 3); pixels = _mat(pixels, "pixels", 2)
    scored = []
    for h in list(hypotheses)[:max(int(top_k), 1)]:
        rot = cv2.Rodrigues(h.rvec)[0]
        camera = points @ rot.T + h.tvec.ravel()
        depth = camera[:, 2]
        projected = camera[:, :2] / np.maximum(depth[:, None], 1e-12)
        projected = projected * np.array([CAMERA_K[0, 0], CAMERA_K[1, 1]]) + CAMERA_K[:2, 2]
        sq = np.sum((projected - pixels) ** 2, axis=1)
        sq = np.where((depth > 1e-8) & np.isfinite(sq), sq, np.inf)
        mask = sq <= threshold ** 2
        score = float(np.minimum(sq, threshold ** 2).sum())
        scored.append(Hypothesis(h.index, h.rvec.copy(), h.tvec.copy(), mask, int(mask.sum()), score, sq, depth > 1e-8))
    scored.sort(key=lambda h: (-h.inliers, h.clipped_score, h.index))
    if not scored:
        return None, {"valid": False, "margin": None}
    best = scored[0]
    if len(scored) == 1:
        margin = math.inf
    else:
        second = scored[1]
        if best.inliers != second.inliers:
            margin = float((best.inliers - second.inliers) / max(best.inliers, 1))
        else:
            margin = float((second.clipped_score - best.clipped_score) / max(abs(best.clipped_score), 1e-12))
    return best, {"valid": True, "margin": margin, "selected_hypothesis": best.index,
                  "inliers": best.inliers, "score": best.clipped_score, "top_k": len(scored)}


def choose_strength_by_replay(hypotheses, points, corrected_by_alpha, baseline_hypothesis: int, *,
                              allowed=(1.0, .75, .5, .25, 0.0), top_k: int = 16,
                              minimum_margin: float = 0.0, threshold: float = 3.0):
    diagnostics = {}
    for alpha in allowed:
        if alpha == 0:
            return 0.0, diagnostics
        best, info = replay_margin(hypotheses, points, corrected_by_alpha[float(alpha)],
                                   threshold=threshold, top_k=top_k)
        diagnostics[str(float(alpha))] = info
        if best is None:
            continue
        if int(best.index) != int(baseline_hypothesis):
            continue
        if info["margin"] is not None and info["margin"] < minimum_margin:
            continue
        return float(alpha), diagnostics
    return 0.0, diagnostics
