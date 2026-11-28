"""A: conditional-moment, reference-aware pose correction.

This module implements the audited one-step algorithm.  It does not insert
observations into a persistent map and is not a replacement for bundle
adjustment.  The solver optimizes full Q; ``minimum_trace_reduction`` is an
exact algebraic postprocessing operation, not a faster reduced solver.
"""

from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Any

import numpy as np
from scipy.spatial.transform import Rotation


def sym(a: np.ndarray) -> np.ndarray:
    a = np.asarray(a, dtype=float)
    return (a + a.T) / 2.0


def _psd(a: np.ndarray, name: str, tolerance: float = 1e-9) -> np.ndarray:
    a = sym(a)
    if not np.all(np.isfinite(a)):
        raise ValueError(f"{name} must be finite")
    values = np.linalg.eigvalsh(a)
    if values[0] < -tolerance * max(1.0, float(np.linalg.norm(a, 2))):
        raise ValueError(f"{name} must be positive semidefinite")
    return a


def project_capped_simplex(values: np.ndarray, budget: float) -> np.ndarray:
    """Euclidean projection onto 0 <= x <= 1 and sum(x) <= budget."""
    values = np.asarray(values, dtype=float)
    if budget < 0 or not np.isfinite(budget):
        raise ValueError("budget must be finite and nonnegative")
    if budget == 0:
        return np.zeros_like(values)
    x = np.clip(values, 0.0, 1.0)
    if x.sum() <= budget:
        return x
    low = float(np.min(values) - 1.0)
    high = float(np.max(values))
    for _ in range(75):
        midpoint = (low + high) / 2.0
        if np.clip(values - midpoint, 0.0, 1.0).sum() > budget:
            low = midpoint
        else:
            high = midpoint
    return np.clip(values - high, 0.0, 1.0)


def project_q(q: np.ndarray, budget: float) -> np.ndarray:
    """Frobenius projection onto the PSD contraction and trace constraint."""
    values, vectors = np.linalg.eigh(sym(q))
    return sym((vectors * project_capped_simplex(values, budget)) @ vectors.T)


def _linear_oracle(gradient: np.ndarray, budget: float, diagonal: bool = False) -> np.ndarray:
    if diagonal:
        values = np.diag(gradient)
        vectors = np.eye(len(values))
    else:
        values, vectors = np.linalg.eigh(sym(gradient))
    weights = np.zeros(len(values))
    remaining = budget
    for index in np.argsort(values)[::-1]:
        if values[index] <= 0 or remaining <= 0:
            break
        weights[index] = min(1.0, remaining)
        remaining -= weights[index]
    return sym((vectors * weights) @ vectors.T)


def gain_from_moments(q: np.ndarray, c: np.ndarray, m: np.ndarray,
                      g: np.ndarray, w: np.ndarray) -> float:
    """Exact conditional expected quadratic gain when c and m are true moments."""
    a = -sym(c @ w @ g)
    s = sym(g.T @ w @ g)
    return float(2.0 * np.trace(a @ q) - np.trace(s @ q @ m @ q))


@dataclass
class RecoveryResult:
    q: np.ndarray
    q_reduced: np.ndarray
    gain_lower_bound: float
    reduced_gain_lower_bound: float
    fw_gap: float
    method: str
    iterations: int
    seconds: float
    diagnostics: dict[str, Any]

    @property
    def Q(self) -> np.ndarray:
        """Capitalized alias for callers using the mathematical notation."""
        return self.q


def minimum_trace_reduction(g: np.ndarray, q: np.ndarray) -> dict[str, Any]:
    """Compute Q_min = F.T (F R)^dagger F, preserving GQ numerically.

    The SVD and pseudoinverse use machine-precision rank tolerances.  Returned
    operator-preservation and feasibility residuals must be checked by callers.
    Observation sparsity or block constraints are not preserved in general.
    """
    g = np.asarray(g, dtype=float)
    q = sym(q)
    _, singular, vt = np.linalg.svd(g, full_matrices=False)
    tolerance = (max(g.shape) * np.finfo(float).eps * singular[0]
                 if singular.size and singular[0] else 0.0)
    rank = int(np.sum(singular > tolerance))
    r = vt[:rank].T
    f = r.T @ q
    u = sym(f @ r)
    if rank == 0 or not np.any(q):
        q_min = np.zeros_like(q)
    else:
        eigenvalues, eigenvectors = np.linalg.eigh(u)
        cutoff = max(1, rank) * np.finfo(float).eps * max(float(eigenvalues[-1]), 0.0) * 5
        inverse = np.zeros_like(eigenvalues)
        keep = eigenvalues > cutoff
        inverse[keep] = 1.0 / eigenvalues[keep]
        u_dagger = (eigenvectors * inverse) @ eigenvectors.T
        q_min = sym(f.T @ u_dagger @ f)
    eigenvalues = np.linalg.eigvalsh(q_min)
    return {
        "q_min": q_min,
        "R": r,
        "F": f,
        "H": g @ r,
        "rank_g": rank,
        "rank_q_min": int(np.linalg.matrix_rank(q_min, tol=1e-9)),
        "preservation_error": float(np.linalg.norm(g @ (q_min - q), ord="fro")),
        "q_minus_q_min_min_eigenvalue": float(np.linalg.eigvalsh(sym(q - q_min))[0]),
        "q_min_min_eigenvalue": float(eigenvalues[0]),
        "q_min_max_eigenvalue": float(eigenvalues[-1]),
        "trace_original": float(np.trace(q)),
        "trace_reduced": float(np.trace(q_min)),
    }


def solve_recovery(c: np.ndarray, m: np.ndarray, g: np.ndarray, w: np.ndarray,
                   epsilon_a: float = 0.0, epsilon_m: float = 0.0,
                   budget: float | None = None, method: str = "full",
                   max_iter: int = 2500, tol: float = 1e-9) -> RecoveryResult:
    """Maximize the audited conservative gain over Q.

    Parameters use lowercase names; C is E[z e0.T], M is E[z z.T], G maps
    innovations to the error chart, and W is the task metric.  ``full`` and
    ``diagonal`` use monotone-restarted accelerated projected gradients.  The
    Frank-Wolfe gap is a computable global suboptimality upper bound for the
    corresponding full/diagonal feasible convex set.  ``rank_one`` enumerates
    positive eigendirections of the robust A matrix; it is a feasible heuristic,
    not a globally optimal rank-one solver.  ``scalar`` solves Q=qI exactly.
    ``scalar_pose_subspace`` solves Q=q R R.T, with R spanning range(G.T),
    and avoids spending trace budget on the null space of G.

    Statistical validity requires the supplied uncertainty bounds to hold.
    Empirical calibration alone does not establish that condition.
    """
    started = time.perf_counter()
    c, g = np.asarray(c, dtype=float), np.asarray(g, dtype=float)
    m, w = _psd(m, "M"), _psd(w, "W")
    if g.ndim != 2:
        raise ValueError("G must be a matrix")
    state_dim, observation_dim = g.shape
    if c.shape != (observation_dim, state_dim) or m.shape != (observation_dim, observation_dim):
        raise ValueError("C or M dimension mismatch")
    if w.shape != (state_dim, state_dim) or not np.isfinite(c).all() or not np.isfinite(g).all():
        raise ValueError("W dimension mismatch or nonfinite C/G")
    if epsilon_a < 0 or epsilon_m < 0:
        raise ValueError("uncertainty radii must be nonnegative")
    budget = float(observation_dim if budget is None else budget)
    if not np.isfinite(budget) or budget < 0:
        raise ValueError("budget must be finite and nonnegative")
    budget = min(budget, float(observation_dim))
    if method not in {"full", "diagonal", "scalar", "scalar_pose_subspace", "rank_one", "none"}:
        raise ValueError("unknown method")
    a = -sym(c @ w @ g) - epsilon_a * np.eye(observation_dim)
    s = sym(g.T @ w @ g)
    m_bar = m + epsilon_m * np.eye(observation_dim)

    def value(q: np.ndarray) -> float:
        return float(2 * np.trace(a @ q) - np.trace(s @ q @ m_bar @ q))

    def gradient(q: np.ndarray) -> np.ndarray:
        return sym(2 * a - s @ q @ m_bar - m_bar @ q @ s)

    scalar_projector = np.eye(observation_dim)
    scalar_dimension = observation_dim
    if method == "scalar_pose_subspace":
        _, singular, vt = np.linalg.svd(g, full_matrices=False)
        cutoff = max(g.shape) * np.finfo(float).eps * (singular[0] if len(singular) else 0.0)
        scalar_dimension = int(np.sum(singular > cutoff))
        scalar_projector = vt[:scalar_dimension].T @ vt[:scalar_dimension]
    q = np.zeros((observation_dim, observation_dim))
    iterations = 0
    if budget and method != "none":
        if method in {"scalar", "scalar_pose_subspace"}:
            numerator = float(np.trace(a @ scalar_projector))
            denominator = float(np.trace(s @ scalar_projector @ m_bar @ scalar_projector))
            upper = min(1.0, budget / scalar_dimension) if scalar_dimension else 0.0
            strength = (np.clip(numerator / denominator, 0, upper)
                        if denominator > 1e-20 else (upper if numerator > 0 else 0.0))
            q = scalar_projector * strength
            iterations = 1
        elif method == "rank_one":
            eigenvalues, eigenvectors = np.linalg.eigh(a)
            best_value = 0.0
            for index in np.flatnonzero(eigenvalues > 0):
                vector = eigenvectors[:, index]
                denominator = float((vector @ s @ vector) * (vector @ m_bar @ vector))
                upper = min(1.0, budget)
                strength = (np.clip(eigenvalues[index] / denominator, 0, upper)
                            if denominator > 1e-20 else upper)
                candidate = strength * np.outer(vector, vector)
                candidate_value = value(candidate)
                if candidate_value > best_value:
                    q, best_value = candidate, candidate_value
            iterations = len(eigenvalues)
        elif float(np.linalg.eigvalsh(a)[-1]) > 0:
            diagonal = method == "diagonal"

            def project(candidate: np.ndarray) -> np.ndarray:
                return (np.diag(project_capped_simplex(np.diag(candidate), budget))
                        if diagonal else project_q(candidate, budget))

            lipschitz = 2 * np.linalg.norm(s, 2) * np.linalg.norm(m_bar, 2)
            if lipschitz < 1e-20:
                q = _linear_oracle(2 * a, budget, diagonal)
                iterations = 1
            else:
                extrapolated = q.copy()
                momentum = 1.0
                for iterations in range(1, max_iter + 1):
                    candidate = project(extrapolated + gradient(extrapolated) / lipschitz)
                    if value(candidate) + 1e-14 < value(q):
                        extrapolated = q.copy()
                        momentum = 1.0
                        candidate = project(q + gradient(q) / lipschitz)
                    new_momentum = (1 + np.sqrt(1 + 4 * momentum**2)) / 2
                    extrapolated = candidate + ((momentum - 1) / new_momentum) * (candidate - q)
                    q, momentum = candidate, new_momentum
                    if iterations % 10 == 0 or iterations == max_iter:
                        grad = gradient(q)
                        gap = float(np.sum(grad * (_linear_oracle(grad, budget, diagonal) - q)))
                        if gap <= tol:
                            break
    if value(q) < 0:
        q = np.zeros_like(q)
    grad = gradient(q)
    if method in {"scalar", "scalar_pose_subspace"}:
        upper = min(1.0, budget / scalar_dimension) if scalar_dimension else 0.0
        endpoint = scalar_projector * (upper if np.trace(grad @ scalar_projector) > 0 else 0)
    else:
        endpoint = _linear_oracle(grad, budget, method == "diagonal")
    gap = max(0.0, float(np.sum(grad * (endpoint - q))))
    reduction = minimum_trace_reduction(g, q)
    q_reduced = reduction.pop("q_min")
    reduction.pop("R")
    reduction.pop("F")
    reduction.pop("H")
    eigenvalues = np.linalg.eigvalsh(q)
    reduction.update({
        "q_min_eigenvalue": float(eigenvalues[0]),
        "q_max_eigenvalue": float(eigenvalues[-1]),
        "trace_q": float(np.trace(q)),
        "budget": budget,
        "lambda_max_robust_a": float(np.linalg.eigvalsh(a)[-1]),
        "feasible": bool(eigenvalues[0] >= -1e-8 and eigenvalues[-1] <= 1 + 1e-8
                         and np.trace(q) <= budget + 1e-8),
        "statistical_guarantee": "conditional_on_valid_supplied_moment_and_reference_bounds",
        "solver": "full_matrix_projected_gradient_then_algebraic_reduction",
        "gap_scope": ("full_feasible_set" if method in {"full", "rank_one", "none"}
                      else f"{method}_feasible_set"),
    })
    return RecoveryResult(q, q_reduced, value(q), value(q_reduced), gap,
                          method, iterations, time.perf_counter() - started, reduction)


def estimate_joint_moments(errors: np.ndarray, innovations: np.ndarray) -> dict[str, np.ndarray]:
    """Empirical RAW second moments, retaining nonzero mean error."""
    errors, innovations = np.asarray(errors, float), np.asarray(innovations, float)
    if errors.ndim != 2 or innovations.ndim != 2 or len(errors) != len(innovations) or not len(errors):
        raise ValueError("matching nonempty sample matrices are required")
    u = np.concatenate([errors, innovations], axis=1)
    gamma = sym(u.T @ u / len(u))
    n = errors.shape[1]
    return {"gamma": gamma, "error_second_moment": gamma[:n, :n],
            "c": gamma[n:, :n], "m": gamma[n:, n:]}


def fit_context_moments(errors: np.ndarray, innovations: np.ndarray,
                        contexts: np.ndarray) -> dict[str, dict[str, np.ndarray]]:
    contexts = np.asarray(contexts).astype(str)
    return {key: estimate_joint_moments(errors[contexts == key], innovations[contexts == key])
            for key in np.unique(contexts)}


def empirical_calibration_radii(train: dict[str, np.ndarray],
                                calibration_errors: np.ndarray,
                                calibration_innovations: np.ndarray,
                                route_ids: np.ndarray, g: np.ndarray,
                                w: np.ndarray, rng: np.random.Generator,
                                bootstrap_replicates: int = 128,
                                quantile: float = 0.95) -> dict[str, float | str]:
    """Route-cluster bootstrap diagnostic radii; NOT conditional certificates.

    Radius = train/calibration discrepancy + bootstrap variation of the
    calibration moment.  Reference-label error is added separately using
    ``reference_radius``.  All frames within each route stay together.
    """
    ids = np.asarray(route_ids)
    moments = []
    sizes = []
    for route in np.unique(ids):
        selection = ids == route
        moments.append(estimate_joint_moments(calibration_errors[selection],
                                             calibration_innovations[selection])["gamma"])
        sizes.append(int(selection.sum()))
    if len(moments) < 2:
        raise ValueError("at least two independent calibration routes required")
    moments = np.asarray(moments)
    sizes = np.asarray(sizes)
    gamma = np.average(moments, axis=0, weights=sizes)
    state_dim = g.shape[0]
    calibration_c = gamma[state_dim:, :state_dim]
    calibration_m = gamma[state_dim:, state_dim:]
    a_train = -sym(train["c"] @ w @ g)
    a_calibration = -sym(calibration_c @ w @ g)
    a_deviations, m_deviations = [], []
    for _ in range(bootstrap_replicates):
        indices = rng.integers(0, len(moments), len(moments))
        sampled = np.average(moments[indices], axis=0, weights=sizes[indices])
        sampled_a = -sym(sampled[state_dim:, :state_dim] @ w @ g)
        a_deviations.append(float(np.linalg.norm(sampled_a - a_calibration, 2)))
        m_deviations.append(float(np.linalg.norm(sampled[state_dim:, state_dim:] - calibration_m, 2)))
    epsilon_a = float(np.linalg.norm(a_train - a_calibration, 2) + np.quantile(a_deviations, quantile))
    epsilon_m = float(max(0.0, np.linalg.eigvalsh(sym(calibration_m - train["m"]))[-1])
                      + np.quantile(m_deviations, quantile))
    return {"epsilon_a_statistical": epsilon_a, "epsilon_m": epsilon_m,
            "calibration_routes": len(moments), "bootstrap_replicates": bootstrap_replicates,
            "quantile": quantile, "status": "empirical_cluster_bootstrap_not_formal_coverage"}


def reference_radius(eta: float, m_bar: np.ndarray, g: np.ndarray, w: np.ndarray) -> float:
    """Conservative contribution from E[delta_ref.T W delta_ref|h] <= eta^2."""
    if eta < 0:
        raise ValueError("eta must be nonnegative")
    eigenvalues, eigenvectors = np.linalg.eigh(_psd(w, "W"))
    w_sqrt = (eigenvectors * np.sqrt(np.maximum(eigenvalues, 0))) @ eigenvectors.T
    return float(eta * np.sqrt(max(0.0, np.linalg.eigvalsh(_psd(m_bar, "Mbar"))[-1]))
                 * np.linalg.norm(w_sqrt @ g, 2))


def product_pose_loss(errors: np.ndarray, increments: np.ndarray,
                      w_position: np.ndarray | None = None,
                      rotation_weight: float = 1.0) -> np.ndarray:
    """Physical pose loss for the audited product update in a baseline chart.

    errors = [p0-p_true, -Log(R0.T R_true)], and increments = [dp, dr].
    R0 is eliminated by left-invariance.  Arbitrary rotational anisotropy and
    translation/rotation cross terms are deliberately not supported.
    """
    errors, increments = np.atleast_2d(errors), np.atleast_2d(increments)
    if errors.shape != increments.shape or errors.shape[1] != 6:
        raise ValueError("expected matching arrays of six-dimensional errors")
    wp = np.eye(3) if w_position is None else _psd(w_position, "W_position")
    if wp.shape != (3, 3) or rotation_weight < 0:
        raise ValueError("invalid pose metric")
    position = errors[:, :3] + increments[:, :3]
    rotation = (Rotation.from_rotvec(increments[:, 3:]).inv()
                * Rotation.from_rotvec(-errors[:, 3:])).magnitude()
    return np.einsum("ni,ij,nj->n", position, wp, position) + rotation_weight * rotation**2


def apply_product_update(position: np.ndarray, rotation_matrix: np.ndarray,
                          increment: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    increment = np.asarray(increment, float)
    return (np.asarray(position, float) + increment[:3],
            np.asarray(rotation_matrix, float) @ Rotation.from_rotvec(increment[3:]).as_matrix())


def native_right_se3_translation(position_increment: np.ndarray,
                                 rotation_increment: np.ndarray,
                                 baseline_rotation: np.ndarray) -> np.ndarray:
    """Translation twist producing the product position step in right SE(3)."""
    phi = np.asarray(rotation_increment, float)
    theta = float(np.linalg.norm(phi))
    x, y, z = phi
    skew = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    if theta < 1e-7:
        jacobian = np.eye(3) + 0.5 * skew + skew @ skew / 6.0
    else:
        jacobian = (np.eye(3) + (1 - np.cos(theta)) / theta**2 * skew
                    + (theta - np.sin(theta)) / theta**3 * (skew @ skew))
    return np.linalg.solve(jacobian, np.asarray(baseline_rotation, float).T @ position_increment)
