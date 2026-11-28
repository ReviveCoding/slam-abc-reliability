"""C v2: known-zero correction, explicit leakage, and prelabel anchor design.

All uncertainty here is a supplied controlled model. Neither a GLS optimum
nor a rank check is a statistical coverage or downstream-pose certificate.
"""
from __future__ import annotations

from dataclasses import dataclass
import time
import numpy as np
import cv2

from .c_correction import covariance_aware_gls, contrast_basis
from .rgbd_backend import K as CAMERA_K, invert_pose


@dataclass
class CorrectionFit:
    name: str
    K: np.ndarray
    coefficients: np.ndarray
    zero_boundary: bool
    common_anchor_offset: bool
    leakage_mode: str
    fit_seconds: float
    signal_residual: float
    nuisance_residual: float
    leakage_residual: float


def fit_correction(H, labels, covariance, nuisance, bounded_loading, *,
                   name="zero_offset_robust", zero_boundary=True,
                   common_anchor_offset=True, leakage_mode="bounded",
                   radius=1., anchor_mask=None) -> CorrectionFit:
    """Fit a fixed-design correction with a scalar additive leakage direction.

    A scalar bounded direction is exactly equivalent to covariance inflation
    in the signal-preserving class. Joint GLS instead fits its unrestricted
    coefficient as a nuisance, at a potentially larger variance cost.
    """
    started = time.perf_counter()
    H, y, S, N, b = map(lambda x: np.asarray(x, dtype=float),
                        (H, labels, covariance, nuisance, bounded_loading))
    if H.ndim != 2 or H.shape[1] < 2 or not np.allclose(H[:, 0], 1.):
        raise ValueError("H must contain a leading unit intercept")
    if y.shape[0] != len(H) or b.shape != (len(H), 1):
        raise ValueError("matched labels and one supplied leakage direction are required")
    if radius < 0 or not np.isfinite(radius):
        raise ValueError("radius must be finite and nonnegative")
    if leakage_mode not in {"none", "bounded", "joint"}:
        raise ValueError("unknown leakage mode")
    if common_anchor_offset and not zero_boundary:
        raise ValueError("a free physical intercept and free anchor offset are confounded")
    anchor = ~np.any(N != 0, axis=1) if anchor_mask is None else np.asarray(anchor_mask, bool)
    h = H[:, 1:] if zero_boundary else H
    n = np.column_stack((N, anchor.astype(float))) if common_anchor_offset else N
    if leakage_mode == "joint":
        n = np.column_stack((n, b))
    effective = S + radius ** 2 * (b @ b.T) if leakage_mode == "bounded" else S
    k = covariance_aware_gls(h, effective, n)
    beta = k @ y
    coefficients = np.vstack((np.zeros((1, y.shape[1])), beta)) if zero_boundary else beta
    return CorrectionFit(name, k, coefficients, zero_boundary, common_anchor_offset,
                         leakage_mode, time.perf_counter() - started,
                         float(np.max(np.abs(k @ h - np.eye(h.shape[1])))),
                         float(np.max(np.abs(k @ n))) if n.shape[1] else 0.,
                         float(np.max(np.abs(k @ b))))


def fit_variants(H, labels, covariance, nuisance, bounded_loading, radius=1.):
    definitions = {
        "legacy_contrast": (False, False, "none"),
        "legacy_robust": (False, False, "bounded"),
        "zero_unbiased_contrast": (True, False, "none"),
        "zero_unbiased_robust": (True, False, "bounded"),
        "zero_unbiased_joint": (True, False, "joint"),
        "zero_offset_contrast": (True, True, "none"),
        "zero_offset_robust": (True, True, "bounded"),
        "zero_offset_joint": (True, True, "joint"),
    }
    return {name: fit_correction(H, labels, covariance, nuisance, bounded_loading,
             name=name, zero_boundary=z, common_anchor_offset=o,
             leakage_mode=m, radius=radius)
            for name, (z, o, m) in definitions.items()}


def correction_features(source_pixels, source_points, strength):
    pixels, points = np.asarray(source_pixels), np.asarray(source_points)
    k = np.broadcast_to(np.asarray(strength, float), (len(points),))
    return np.column_stack((np.ones(len(k)), k,
           k * (pixels[:, 0] - CAMERA_K[0, 2]) / CAMERA_K[0, 0],
           k * (pixels[:, 1] - CAMERA_K[1, 2]) / CAMERA_K[1, 1],
           k * points[:, 2] / 4.))


def apply_correction(pixels, features, coefficients, alpha=1.):
    if not 0 <= alpha <= 1:
        raise ValueError("alpha must lie in [0, 1]")
    return np.asarray(pixels) - alpha * (np.asarray(features) @ np.asarray(coefficients))


def select_anchor_indices(Hweak, nuisance_weak, leakage_weak, candidates, *,
                          weak_variance=.01, anchor_variance=.25, budget=20,
                          zero_witnesses=4, radius=1., metric=None,
                          criterion="task", leakage_mode="bounded"):
    """Prelabel greedy design for beta with nuisance leakage and anchor offset.

    Hweak/candidates contain the four zero-boundary signal columns. The scalar
    leakage has a quadratic penalty 1/radius**2 in bounded mode, exactly the
    rank-one covariance model. Joint mode has no penalty. Anchor labels are
    never arguments. Four zero-signal witnesses are retained by default.
    """
    hw, n, bw, ha = map(np.asarray, (Hweak, nuisance_weak, leakage_weak, candidates))
    p = hw.shape[1]
    if criterion not in {"uniform", "information", "task"}:
        raise ValueError("unknown selection criterion")
    if not zero_witnesses <= budget <= len(ha) or weak_variance <= 0 or anchor_variance <= 0:
        raise ValueError("invalid budget or variance")
    zeros = np.flatnonzero(np.linalg.norm(ha, axis=1) == 0)
    if len(zeros) < zero_witnesses:
        raise ValueError("insufficient zero-boundary witnesses")
    selected = list(map(int, zeros[:zero_witnesses]))
    positive = [i for i in range(len(ha)) if i not in set(zeros)]
    if criterion == "uniform":
        indices = np.linspace(0, len(positive)-1, budget-zero_witnesses, dtype=int)
        return np.asarray(selected + [positive[i] for i in indices], int)
    c = contrast_basis(n, n_rows=len(hw))
    zw = np.column_stack((hw, bw.reshape(-1), np.zeros(len(hw))))
    info = (c @ zw).T @ (c @ zw) / weak_variance
    if leakage_mode == "bounded":
        if radius <= 0:
            raise ValueError("positive radius required for bounded design")
        info[p, p] += 1 / radius ** 2
    elif leakage_mode != "joint":
        raise ValueError("design supports bounded or joint leakage")
    za = np.column_stack((ha, np.zeros(len(ha)), np.ones(len(ha))))
    if selected:
        info += za[selected].T @ za[selected] / anchor_variance
    m = np.eye(p) if criterion == "information" or metric is None else np.asarray(metric)
    remaining = set(positive)
    while len(selected) < budget:
        best = None
        for i in sorted(remaining):
            trial = info + np.outer(za[i], za[i]) / anchor_variance
            vals = np.linalg.eigvalsh((trial+trial.T)*.5)
            rank = int(np.sum(vals > 1e-10 * max(vals[-1], 1.)))
            if rank == len(trial):
                covariance_beta = np.linalg.inv(trial)[:p, :p]
                score = float(np.trace(m @ covariance_beta))
            else:
                # Rank is the first key. Within rank-deficient candidates,
                # prefer more observed information without pretending a finite
                # variance exists in the unidentified directions.
                score = -float(np.log(np.maximum(vals[vals > 1e-10*max(vals[-1], 1.)], 1e-300)).sum())
            key = (len(trial)-rank, score, i)
            if best is None or key < best[0]:
                best = (key, i, trial)
        _, i, info = best
        selected.append(i); remaining.remove(i)
    return np.asarray(selected, int)


def fixed_inlier_pose(points, pixels, mask, initializer):
    """Diagnostic LM with a shared mask and initializer; not production RANSAC."""
    start = time.perf_counter()
    mask = np.asarray(mask, bool)
    if initializer is None or mask.sum() < 8:
        return None, {"valid": False, "seconds": time.perf_counter()-start,
                      "inliers": int(mask.sum()), "diagnostic": True}
    camera_reference = invert_pose(initializer)
    rvec = cv2.Rodrigues(camera_reference[:3, :3])[0]
    tvec = camera_reference[:3, 3].copy().reshape(3, 1)
    rvec, tvec = cv2.solvePnPRefineLM(np.asarray(points)[mask], np.asarray(pixels)[mask],
                                   CAMERA_K, None, rvec, tvec)
    out = np.eye(4); out[:3, :3] = cv2.Rodrigues(rvec)[0]; out[:3, 3] = tvec.ravel()
    out = invert_pose(out)
    valid = bool(np.isfinite(out).all())
    return out if valid else None, {"valid": valid, "seconds": time.perf_counter()-start,
                                  "inliers": int(mask.sum()), "diagnostic": True}
