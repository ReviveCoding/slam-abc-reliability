"""Reference-error-aware affine correction, controlled-pilot implementation.

The optimizer is minimax only in the nominal signal-preserving linear class
K H = target, K N = 0, for the supplied fixed design and uncertainty model.
Its numerical certificate is not a statistical coverage certificate.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence
import numpy as np
from scipy.linalg import null_space, cho_factor, cho_solve
from scipy.optimize import brentq


def _sym(a: np.ndarray) -> np.ndarray:
    return (a + a.T) * 0.5


def _matrix(a, name: str) -> np.ndarray:
    out = np.asarray(a, dtype=float)
    if out.ndim != 2 or not np.isfinite(out).all():
        raise ValueError(f"{name} must be a finite two-dimensional matrix")
    return out


def _column_scales(a: np.ndarray) -> np.ndarray:
    """Stable nonzero column norms; a change of units cannot remove a column."""
    if a.shape[1] == 0:
        return np.zeros(0)
    largest = np.max(np.abs(a), axis=0) if a.shape[0] else np.zeros(a.shape[1])
    safe = np.where(largest > 0, largest, 1.)
    norm = safe * np.linalg.norm(a / safe, axis=0)
    return np.where(norm > 0, norm, 1.)


def orthonormal_columns(a, rtol: float = 1e-10) -> np.ndarray:
    a = _matrix(a, "nuisance")
    if a.shape[1] == 0:
        return np.zeros((a.shape[0], 0))
    u, s, _ = np.linalg.svd(a / _column_scales(a), full_matrices=False)
    # A nuisance's amplitude is unbounded: small loading units alone are not
    # grounds for deleting its direction. Use a relative rank tolerance.
    rank = int(np.sum(s > rtol * float(s[0]))) if s.size and s[0] > 0 else 0
    return u[:, :rank]


def contrast_basis(nuisance, *, n_rows: int | None = None,
                   rtol: float = 1e-10) -> np.ndarray:
    """Return an orthonormal full-row-rank C satisfying C @ nuisance = 0."""
    if nuisance is None:
        if n_rows is None:
            raise ValueError("n_rows is required when nuisance is None")
        return np.eye(n_rows)
    nuisance = _matrix(nuisance, "nuisance")
    if n_rows is not None and n_rows != nuisance.shape[0]:
        raise ValueError("nuisance row count mismatch")
    q = orthonormal_columns(nuisance, rtol)
    if q.shape[1] == 0:
        return np.eye(q.shape[0])
    return null_space(q.T, rcond=rtol).T


def identifiability_diagnostics(H, nuisance_exact=None, covariance=None,
                               target=None, rtol: float = 1e-10) -> dict:
    """Diagnose identifiability for a COMMON LINEAR nuisance-annihilating K.

    This is not an impossibility statement for all nonlinear estimators of a
    structured family of uncertain nuisance loadings.
    """
    H = _matrix(H, "H")
    n, p = H.shape
    C = contrast_basis(nuisance_exact, n_rows=n, rtol=rtol)
    scales = _column_scales(H)
    Hscaled = H / scales
    HC = C @ H
    HCscaled = C @ Hscaled
    if covariance is None:
        F = HC.T @ HC
        whitened = HCscaled
        reference_scale = float(np.linalg.norm(Hscaled, ord=2)) if Hscaled.size else 0.
    else:
        covariance = _matrix(covariance, "covariance")
        if covariance.shape != (n, n):
            raise ValueError("covariance shape mismatch")
        S = _sym(C @ covariance @ C.T)
        F = HC.T @ np.linalg.solve(S, HC) if C.shape[0] else np.zeros((p, p))
        whitened = np.linalg.solve(np.linalg.cholesky(S), HCscaled) if C.shape[0] else np.zeros((0, p))
        reference_scale = float(np.linalg.norm(np.linalg.solve(np.linalg.cholesky(covariance), Hscaled), ord=2)) if Hscaled.size else 0.
    F = _sym(F)
    eigvals = np.linalg.eigvalsh(F)
    _, singular, vh = np.linalg.svd(whitened, full_matrices=True)
    threshold = rtol * max(reference_scale, np.finfo(float).tiny)
    rank = int(np.sum(singular > threshold))
    null_scaled = vh[rank:].T
    # theta_scaled = diag(scales) theta. Transform both the null directions
    # and target consistently; test each target row in its own units.
    null = null_scaled / scales[:, None]
    T = np.eye(p) if target is None else _matrix(target, "target")
    if T.shape[1] != p:
        raise ValueError("target column count mismatch")
    target_null_residual = float(np.linalg.norm(T @ null, ord=2)) if null.size else 0.0
    Tscaled = T / scales
    row_scales = np.linalg.norm(Tscaled, axis=1)
    row_scales = np.where(row_scales > 0, row_scales, 1.)
    normalized_residual = float(np.max(np.linalg.norm((Tscaled / row_scales[:, None]) @ null_scaled, axis=1))) if null_scaled.size and T.shape[0] else 0.
    positive_singular = singular[:rank]
    return {
        "contrast": C,
        "information": F,
        "eigenvalues": eigvals,
        "rank": rank,
        "parameter_dimension": p,
        "null_basis": null,
        "condition_positive": (float((positive_singular[0] / positive_singular[-1]) ** 2)
                               if rank else float("inf")),
        "target_identifiable": normalized_residual <= 100 * rtol,
        "target_null_residual": target_null_residual,
        "target_normalized_null_residual": normalized_residual,
        "signal_column_scales": scales,
        "scaled_whitened_singular_values": singular,
        "rank_threshold": threshold,
        "rank_scope": "numerical rank after per-column unit normalization and covariance whitening",
        "classification": ("identified_at_tolerance" if normalized_residual <= 100 * rtol
                           else "unresolved_or_unidentifiable_at_tolerance"),
        "scope": "common linear nuisance-annihilating estimator",
    }


def bounded_error_ellipsoid(operators: Sequence[np.ndarray],
                            radii: Sequence[float], weights=None) -> np.ndarray:
    """Enclose sum_j D_j u_j, ||u_j|| <= rho_j, as B z, ||z|| <= 1.

    No independence assumption is made. Weights are fixed positive numbers
    summing to one. This is an outer enclosure, not generally the exact set.
    """
    if len(operators) == 0 or len(operators) != len(radii):
        raise ValueError("operators and radii must be nonempty and matched")
    arrays = [_matrix(D, "operator") for D in operators]
    if len({D.shape[0] for D in arrays}) != 1:
        raise ValueError("operator row counts must match")
    radii = np.asarray(radii, dtype=float)
    if not np.isfinite(radii).all() or np.any(radii < 0):
        raise ValueError("radii must be finite and nonnegative")
    alpha = np.full(len(arrays), 1.0 / len(arrays)) if weights is None else np.asarray(weights, dtype=float)
    if alpha.shape != radii.shape or np.any(alpha <= 0) or not np.isclose(alpha.sum(), 1.0):
        raise ValueError("positive enclosure weights must sum to one")
    return np.concatenate([rho * D / np.sqrt(a) for D, rho, a in zip(arrays, radii, alpha)], axis=1)


def _prepare(H, covariance, nuisance_exact, B, metric, target, rtol):
    H = _matrix(H, "H")
    n, p = H.shape
    covariance = _matrix(covariance, "covariance")
    if covariance.shape != (n, n):
        raise ValueError("covariance must have one row/column per observation")
    if not np.allclose(covariance, covariance.T, atol=1e-10, rtol=1e-10):
        raise ValueError("covariance must be symmetric")
    if np.linalg.eigvalsh(covariance)[0] <= 0:
        raise ValueError("covariance must be positive definite; add justified regularization explicitly")
    N = np.zeros((n, 0)) if nuisance_exact is None else _matrix(nuisance_exact, "nuisance_exact")
    if N.shape[0] != n:
        raise ValueError("nuisance_exact row count mismatch")
    N = orthonormal_columns(N, rtol)
    T = np.eye(p) if target is None else _matrix(target, "target")
    if T.shape[1] != p:
        raise ValueError("target column count mismatch")
    q = T.shape[0]
    metric = np.eye(q) if metric is None else _matrix(metric, "metric")
    if metric.shape != (q, q) or not np.allclose(metric, metric.T):
        raise ValueError("metric must be a symmetric target-dimensional matrix")
    if np.linalg.eigvalsh(metric)[0] < -1e-10:
        raise ValueError("metric must be positive semidefinite")
    B = np.zeros((n, 0)) if B is None else _matrix(B, "B")
    if B.shape[0] != n:
        raise ValueError("B row count mismatch")
    diagnostic = identifiability_diagnostics(H, N, covariance, T, rtol)
    if not diagnostic["target_identifiable"]:
        raise ValueError("target not identifiable at the requested numerical tolerance in the common linear nuisance-annihilating class")
    A = np.concatenate([H, N], axis=1)
    D = np.concatenate([T, np.zeros((q, N.shape[1]))], axis=1)
    # The units of a constraint column must not decide whether it is kept.
    # Normalize before the relative-rank SVD, scaling its right-hand side by
    # the same factor. This also preserves small H columns alongside a unit
    # nuisance basis. Zero columns have zero right-hand sides when identified.
    scale = np.linalg.norm(A, axis=0)
    scale = np.where(scale > 0, scale, 1.0)
    A_scaled, D_scaled = A / scale, D / scale
    # A can be rank deficient for an identifiable partial target. Compress its
    # column constraint space with an SVD and preserve the target constraints.
    ua, sa, va = np.linalg.svd(A_scaled, full_matrices=False)
    rank = int(np.sum(sa > rtol * float(sa[0]))) if sa.size and sa[0] > 0 else 0
    A_reduced = ua[:, :rank]
    D_reduced = (D_scaled @ va[:rank].T) / sa[:rank]
    return H, covariance, N, B, metric, T, A_reduced, D_reduced, diagnostic


def _blue(A: np.ndarray, D: np.ndarray, R: np.ndarray) -> np.ndarray:
    factor = cho_factor(_sym(R), lower=True, check_finite=False)
    RinvA = cho_solve(factor, A, check_finite=False)
    normal = _sym(A.T @ RinvA)
    return np.linalg.solve(normal, D.T).T @ RinvA.T


def covariance_aware_gls(H, covariance, nuisance_exact=None, *, target=None,
                        rtol: float = 1e-10) -> np.ndarray:
    """Constrained GLS with an exact nuisance, including identifiable targets."""
    args = _prepare(H, covariance, nuisance_exact, None, None, target, rtol)
    _, covariance, _, _, _, _, A, D, _ = args
    return _blue(A, D, covariance)


def contrast_gls(H, covariance, nuisance_exact, *, rtol: float = 1e-10) -> np.ndarray:
    """Full-parameter contrast GLS; equivalent to constrained GLS when identified."""
    H = _matrix(H, "H")
    C = contrast_basis(nuisance_exact, n_rows=H.shape[0], rtol=rtol)
    hc = C @ H
    sc = C @ np.asarray(covariance) @ C.T
    if not identifiability_diagnostics(H, nuisance_exact, covariance, rtol=rtol)["target_identifiable"]:
        raise ValueError("contrasts do not identify all parameters at the requested numerical tolerance")
    return covariance_aware_gls(hc, sc, rtol=rtol) @ C


@dataclass
class RobustLinearResult:
    K: np.ndarray
    U: np.ndarray
    primal_objective: float
    dual_objective: float
    gap: float
    iterations: int
    converged: bool
    signal_residual: float
    nuisance_residual: float
    information_eigenvalues: np.ndarray
    history: list[dict]
    feasible: bool = True
    signal_tolerance: float = 1e-8
    nuisance_tolerance: float = 1e-8
    scope: str = "fixed supplied model; nominal signal-preserving linear estimators"

    def to_dict(self, include_arrays: bool = False) -> dict:
        out = {
            "primal_objective": self.primal_objective,
            "dual_objective": self.dual_objective,
            "gap": self.gap,
            "iterations": self.iterations,
            "converged": self.converged,
            "signal_residual": self.signal_residual,
            "nuisance_residual": self.nuisance_residual,
            "feasible": self.feasible,
            "signal_tolerance": self.signal_tolerance,
            "nuisance_tolerance": self.nuisance_tolerance,
            "information_eigenvalues": self.information_eigenvalues.tolist(),
            "scope": self.scope,
            "history": self.history,
        }
        if include_arrays:
            out.update(K=self.K.tolist(), U=self.U.tolist())
        return out


def solve_robust_linear(H, covariance, nuisance_exact=None, B=None,
                        radius: float = 1.0, metric=None, *, target=None,
                        max_iter: int = 1000, tol: float = 1e-7,
                        rtol: float = 1e-10) -> RobustLinearResult:
    """Solve the fixed-model linear minimax problem with Frank-Wolfe dual ascent.

    min_K tr(M K covariance K.T) + radius**2 ||M**.5 K B||_op**2
    subject to K H = target and K nuisance_exact = 0.

    U is PSD with tr(U) <= radius**2. The supplied covariance must be SPD.
    If it is an estimated covariance, the gap remains an optimization
    certificate but does not certify its statistical validity. A small gap
    is a certificate only together with numerical constraint feasibility;
    ``converged`` therefore also checks the original signal and nuisance
    equalities, not just the gap of the compressed problem.
    """
    if not np.isfinite(radius) or radius < 0 or max_iter < 1 or tol <= 0:
        raise ValueError("invalid solver controls")
    args = _prepare(H, covariance, nuisance_exact, B, metric, target, rtol)
    H, covariance, N, B, M, T, A, D, diagnostic = args
    k = B.shape[1]
    U = np.zeros((k, k))
    history = []

    def evaluate(Uvalue):
        R = covariance + B @ Uvalue @ B.T
        Kvalue = _blue(A, D, R)
        KB = Kvalue @ B
        gradient = _sym(KB.T @ M @ KB)
        dual = float(np.trace(M @ Kvalue @ R @ Kvalue.T))
        eigvals, eigvecs = np.linalg.eigh(gradient) if k else (np.zeros(0), np.zeros((0, 0)))
        top = max(float(eigvals[-1]), 0.0) if k else 0.0
        variance = float(np.trace(M @ Kvalue @ covariance @ Kvalue.T))
        primal = variance + radius * radius * top
        return Kvalue, gradient, dual, primal, top, eigvecs

    for iteration in range(max_iter + 1):
        K, gradient, dual, primal, top, eigvecs = evaluate(U)
        gap = max(0.0, primal - dual)
        history.append({"iteration": iteration, "primal": primal, "dual": dual, "gap": gap})
        if gap <= tol * max(1.0, abs(primal)) or iteration == max_iter:
            break
        v = eigvecs[:, -1]
        vertex = radius * radius * np.outer(v, v)
        direction = vertex - U

        def derivative(gamma):
            _, grad, _, _, _, _ = evaluate(U + gamma * direction)
            return float(np.sum(grad * direction))

        if derivative(1.0) >= 0.0:
            step = 1.0
        else:
            step = brentq(derivative, 0.0, 1.0, xtol=1e-11, rtol=1e-11)
        U = _sym(U + step * direction)

    signal_residual = float(np.max(np.abs(K @ H - T)))
    nuisance_residual = float(np.max(np.abs(K @ N))) if N.shape[1] else 0.0
    signal_tolerance = 100 * rtol * max(float(np.max(np.abs(T))), np.finfo(float).tiny)
    nuisance_tolerance = 100 * rtol
    feasible = signal_residual <= signal_tolerance and nuisance_residual <= nuisance_tolerance
    return RobustLinearResult(
        K=K, U=U, primal_objective=primal, dual_objective=dual, gap=gap,
        iterations=iteration, converged=feasible and gap <= tol * max(1.0, abs(primal)),
        signal_residual=signal_residual, nuisance_residual=nuisance_residual,
        information_eigenvalues=diagnostic["eigenvalues"], history=history,
        feasible=feasible, signal_tolerance=signal_tolerance,
        nuisance_tolerance=nuisance_tolerance,
    )


def scalar_fusion_weight(v_contrast: float, v_anchor: float, covariance: float,
                         bias_contrast: float, bias_anchor: float) -> float:
    """Fixed-weight minimax convex fusion for separately bounded mean biases."""
    values = np.asarray([v_contrast, v_anchor, covariance, bias_contrast, bias_anchor])
    if not np.isfinite(values).all() or min(v_contrast, v_anchor, bias_contrast, bias_anchor) < 0:
        raise ValueError("invalid fusion moments")
    if covariance * covariance > v_contrast * v_anchor + 1e-12:
        raise ValueError("centered covariance is not PSD")
    denom = v_contrast + v_anchor - 2 * covariance + (bias_anchor - bias_contrast) ** 2
    if denom <= 1e-15:
        return 0.0
    numerator = v_contrast - covariance + bias_contrast ** 2 - bias_contrast * bias_anchor
    return float(np.clip(numerator / denom, 0.0, 1.0))
