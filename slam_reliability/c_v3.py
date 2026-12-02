"""C v3: estimable correction functionals and explicitly scheduled PnP.

The GLS risk is a fixed supplied linear-model risk, not a probability of
downstream pose harm. Observed source features define the conditional target.
Physical-geometry uncertainty is a separate set-valued sensitivity analysis.
No pose reference, corruption truth, or outcome is accepted by online helpers.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import time
from typing import Sequence

import cv2
import numpy as np

from .c_correction import covariance_aware_gls, identifiability_diagnostics
from .rgbd_backend import K as CAMERA_K, invert_pose, projection_jacobian
from .c_v2 import correction_features


def _finite_matrix(value, name):
    a = np.asarray(value, dtype=float)
    if a.ndim != 2 or not np.isfinite(a).all():
        raise ValueError(f"{name} must be a finite matrix")
    return a


def loading_risk_matrix(covariance, nominal_loading, directions=None, *,
                        radius=1., loading_radius=0., zeta=1.):
    """Conservative quadratic risk matrix for one bounded uncertain loading.

    y=H beta+N nu+(b0+D v)u+eps, |u|<=radius, ||v||<=loading_radius.
    At loading_radius==0 the exact rank-one model is recovered, without the
    Young-inequality inflation. This matrix is not the noise covariance.
    """
    s = _finite_matrix(covariance, "covariance")
    b = np.asarray(nominal_loading, dtype=float).reshape(-1, 1)
    if s.shape != (len(b), len(b)) or not np.isfinite(b).all():
        raise ValueError("covariance and loading dimensions differ")
    if not np.allclose(s, s.T, rtol=1e-10, atol=1e-12):
        raise ValueError("covariance must be symmetric")
    np.linalg.cholesky(s)
    if not np.isfinite([radius, loading_radius, zeta]).all() or radius < 0 or loading_radius < 0 or zeta <= 0:
        raise ValueError("invalid radii or zeta")
    if loading_radius == 0 or radius == 0:
        return s + radius**2 * (b @ b.T)
    d = np.zeros((len(b), 0)) if directions is None else _finite_matrix(directions, "directions")
    if d.shape[0] != len(b):
        raise ValueError("loading direction row mismatch")
    return s + radius**2 * ((1 + zeta) * (b @ b.T)
                            + (1 + 1 / zeta) * loading_radius**2 * (d @ d.T))


@dataclass
class FunctionalFit:
    K: np.ndarray
    estimate: np.ndarray
    noise_covariance: np.ndarray
    risk_matrix: np.ndarray
    target: np.ndarray
    diagnostics: dict
    seconds: float


def fit_functional(H, labels, covariance, nuisance, target, *,
                   nominal_loading=None, loading_directions=None, radius=1.,
                   loading_radius=0., zeta=1., metric=None, rtol=1e-10):
    """Estimate L beta directly, requiring K H=L and K N=0.

    A supplied positive-definite output metric changes the reported risk but
    not this fixed-R BLUE operator. Rank/target units use the audited v2
    routines. Estimability is tested before a finite covariance is returned.
    """
    started = time.perf_counter()
    h, s, n, target = (_finite_matrix(x, name) for x, name in
                       [(H, "H"), (covariance, "covariance"),
                        (nuisance, "nuisance"), (target, "target")])
    y = np.asarray(labels, dtype=float)
    if y.ndim == 1:
        y = y[:, None]
    if y.ndim != 2 or len(y) != len(h) or not np.isfinite(y).all():
        raise ValueError("labels must be finite and match H")
    b = np.zeros((len(h), 1)) if nominal_loading is None else nominal_loading
    r = loading_risk_matrix(s, b, loading_directions, radius=radius,
                            loading_radius=loading_radius, zeta=zeta)
    diagnostic = identifiability_diagnostics(h, n, r, target, rtol)
    if not diagnostic["target_identifiable"]:
        raise ValueError("requested correction functional is not identifiable")
    k = covariance_aware_gls(h, r, n, target=target, rtol=rtol)
    noise = k @ s @ k.T
    risk = k @ r @ k.T
    w = np.eye(len(target)) if metric is None else _finite_matrix(metric, "metric")
    if w.shape != (len(target), len(target)) or not np.allclose(w, w.T):
        raise ValueError("metric must be symmetric and target-dimensional")
    np.linalg.cholesky(w)
    diagnostic = {**diagnostic,
                  "signal_residual": float(np.max(np.abs(k @ h - target))) if target.size else 0.,
                  "nuisance_residual": float(np.max(np.abs(k @ n))) if n.size else 0.,
                  "reported_weighted_risk": float(np.trace(w @ risk)),
                  "risk_scope": "fixed-design linear-model MSE upper bound per independent output channel; no PnP guarantee"}
    return FunctionalFit(k, k @ y, noise, risk, target, diagnostic,
                         time.perf_counter() - started)


def target_estimability(H, covariance, nuisance, target, *,
                        target_directions: Sequence[np.ndarray] = (),
                        pose_map=None, rtol=1e-10):
    """Route an estimable pixel target or only its local pose effect.

    Checking every affine direction is equivalent to checking the whole
    full-dimensional uncertainty ball for exact nullspace annihilation. At
    finite tolerance this remains a numerical classification, not proof of
    an exact physical zero. An unknown L can remain set-valued even if each
    of its possible targets is separately estimable.
    """
    l = _finite_matrix(target, "target")
    directions = [_finite_matrix(a, "target_direction") for a in target_directions]
    if any(a.shape != l.shape for a in directions):
        raise ValueError("target perturbation shape mismatch")
    all_targets = [l] + directions
    pixel_checks = [identifiability_diagnostics(H, nuisance, covariance, a, rtol)
                    for a in all_targets]
    pixel_ok = all(x["target_identifiable"] for x in pixel_checks)
    pose_checks = []
    pose_ok = False
    if pose_map is not None:
        g = _finite_matrix(pose_map, "pose_map")
        if g.shape[1] != l.shape[0]:
            raise ValueError("pose map and target dimensions differ")
        pose_checks = [identifiability_diagnostics(H, nuisance, covariance, g @ a, rtol)
                       for a in all_targets]
        pose_ok = all(x["target_identifiable"] for x in pose_checks)
    return {
        "route": "pixel" if pixel_ok else ("local_pose_effect" if pose_ok else "abstain"),
        "nominal_pixel_identifiable": bool(pixel_checks[0]["target_identifiable"]),
        "all_pixel_targets_identifiable": bool(pixel_ok),
        "all_local_pose_targets_identifiable": bool(pose_ok),
        "nominal_leakage": float(pixel_checks[0]["target_normalized_null_residual"]),
        "perturbation_leakage": [float(x["target_normalized_null_residual"]) for x in pixel_checks[1:]],
        "pose_leakage": [float(x["target_normalized_null_residual"]) for x in pose_checks],
        "target_set_may_still_be_non_singleton": bool(directions),
        "scope": "supplied fixed H/N/covariance; numerical functional estimability; local pose effect is not pose improvement",
    }


def target_risk_proxy(features, coefficients, coefficient_risk):
    """Observable RMS signal and supplied linear-target risk, not pose risk."""
    f = _finite_matrix(features, "features")
    beta = _finite_matrix(coefficients, "coefficients")
    risk = _finite_matrix(coefficient_risk, "coefficient_risk")
    if f.shape[1] != len(beta) or risk.shape != (len(beta), len(beta)):
        raise ValueError("feature/coefficient/risk dimensions differ")
    if len(f) == 0:
        return {"signal_mse": 0., "risk_per_coordinate": 0., "risk_to_signal": 0.}
    prediction = f @ beta
    signal = float(np.mean(prediction**2))
    bound = max(float(np.mean(np.einsum("ij,jk,ik->i", f, risk, f))), 0.)
    return {"signal_mse": signal, "risk_per_coordinate": bound,
            "risk_to_signal": float(np.sqrt(bound / max(signal, 1e-30)))}


def choose_strength(features, coefficients, coefficient_risk, *,
                    allowed=(0., .25, .5, 1.), fixed_alpha=1., adaptive=False,
                    risk_multiplier=1., identified=True, known_zero=False):
    """Choose one strength before running corrected PnP.

    Adaptive shrinkage is an observable plug-in heuristic. The risk proxy is
    not a calibrated pointwise radius; this function makes no harm guarantee.
    """
    choices = np.asarray(allowed, dtype=float)
    if choices.ndim != 1 or not len(choices) or np.any(choices < 0) or np.any(choices > 1) or 0. not in choices:
        raise ValueError("allowed strengths must include zero and lie in [0,1]")
    if not np.isfinite([fixed_alpha, risk_multiplier]).all() or not 0 <= fixed_alpha <= 1 or risk_multiplier < 0:
        raise ValueError("invalid alpha or risk multiplier")
    details = target_risk_proxy(features, coefficients, coefficient_risk)
    if known_zero or not identified:
        return 0., {**details, "reason": "known_zero" if known_zero else "unidentified"}
    proposed = fixed_alpha
    if adaptive:
        proposed *= max(0., 1. - risk_multiplier * details["risk_to_signal"])
    alpha = float(np.max(choices[choices <= proposed + 1e-14]))
    return alpha, {**details, "reason": "observable_risk_shrink" if adaptive else "fixed_development_strength"}


def correct_pixels(pixels, features, coefficients, alpha, *, known_zero=False):
    raw = _finite_matrix(pixels, "pixels")
    if not np.isfinite(alpha) or not 0 <= alpha <= 1:
        raise ValueError("alpha must lie in [0,1]")
    if known_zero or alpha == 0:
        return raw.copy()
    f, b = _finite_matrix(features, "features"), _finite_matrix(coefficients, "coefficients")
    if len(f) != len(raw) or b.shape[1] != raw.shape[1]:
        raise ValueError("correction target shape mismatch")
    return raw - alpha * (f @ b)


def apply_model_policy(pixels, source_pixels, source_points, strength, arrays, policy):
    """Public replay/online API for one frozen model and observed features.

    ``strength`` is the externally known amount of controlled added corruption.
    In a natural-image deployment it is not an available clean-image detector.
    ``arrays`` is a frozen npz/dict with beta_NAME and risk_NAME entries.
    No reference pose or true corruption coefficients are arguments.
    """
    started = time.perf_counter()
    f = correction_features(source_pixels, source_points, strength)
    name = policy["base"]
    beta = np.asarray(arrays["beta_" + name])
    risk = np.asarray(arrays["risk_" + name])
    zero = bool(policy.get("known_zero", True) and float(strength) == 0.)
    alpha, details = choose_strength(
        f, beta, risk, fixed_alpha=float(policy.get("alpha", 1.)),
        adaptive=policy.get("mode", "fixed") == "adaptive",
        risk_multiplier=float(policy.get("risk_multiplier", 1.)),
        identified=bool(policy.get("identified", True)), known_zero=zero)
    corrected = correct_pixels(pixels, f, beta, alpha, known_zero=zero)
    details.update(alpha=alpha, base=name, policy_mode=policy.get("mode", "fixed"),
                   seconds=time.perf_counter() - started)
    return corrected, details


def subset_schedule(ids, seed, *, hypotheses=48, sample_size=6):
    """Generate actual physical correspondence IDs, invariant to row order."""
    ids = np.asarray(ids, dtype=np.int64)
    if ids.ndim != 1 or len(np.unique(ids)) != len(ids):
        raise ValueError("correspondence IDs must be unique")
    if hypotheses <= 0 or sample_size < 4:
        raise ValueError("invalid schedule dimensions")
    if len(ids) < sample_size:
        return np.empty((0, sample_size), dtype=np.int64)
    rng = np.random.default_rng(int(seed))
    canonical = np.sort(ids)
    return np.stack([np.sort(rng.choice(canonical, sample_size, replace=False))
                     for _ in range(hypotheses)])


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


def fixed_branch_pose_map(points, pose, inlier_mask, *, damping=1e-6):
    """Regularized Gauss-Newton local effect on a fixed PnP branch.

    This is a local sensitivity surrogate, not an exact implicit derivative of
    hard RANSAC and not a global pose-accuracy certificate. Caller must retain
    the fixed initializer and inlier identities if using it diagnostically.
    """
    pts = _finite_matrix(points, "points")
    mask = np.asarray(inlier_mask, bool)
    if mask.shape != (len(pts),) or mask.sum() < 8:
        raise ValueError("a valid fixed inlier branch is required")
    j = projection_jacobian(pts[mask], pose).reshape(-1, 6)
    normal = j.T @ j
    ridge = damping * max(float(np.trace(normal) / 6), 1.)
    return np.linalg.solve(normal + ridge * np.eye(6), j.T)
