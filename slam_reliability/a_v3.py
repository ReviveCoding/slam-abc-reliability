"""A v3: action-specific convex error sets and final finite-pose verification.

All error sets live in q = sqrt(W) e coordinates.  A set becomes a coverage
statement only if its caller supplies a valid statistical/physical construction.
The empirical RGB-D adapter below deliberately makes no such claim.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import numpy as np
from scipy.optimize import brentq
from scipy.spatial.transform import Rotation

from .a_v2 import W, RidgeCorrection, continuous_geometry_features

SQRT_W = np.sqrt(np.diag(W))
INV_SQRT_W = 1.0 / SQRT_W


def _orthogonal_columns(matrix, rows, rank_rtol=1e-12):
    u = np.asarray(matrix, float)
    if u.size == 0:
        return np.empty((rows, 0))
    if u.ndim != 2 or u.shape[0] != rows or not np.isfinite(u).all():
        raise ValueError('invalid unrestricted direction matrix')
    left, values, _ = np.linalg.svd(u, full_matrices=False)
    if not len(values) or values[0] == 0:
        return np.empty((rows, 0))
    return left[:, values > rank_rtol * values[0]]


@dataclass
class ConvexErrorSet:
    """E = mu + S B_2 + range(U) + reference_radius B_2.

    Unbounded nuisance directions are not replaced by tiny variances. Finite
    precision orthogonality uses the declared roundoff tolerance; this is not
    an interval-arithmetic floating-point proof.
    """
    mu: np.ndarray
    shape: np.ndarray
    unrestricted: np.ndarray | None = None
    reference_radius: float = 0.0
    empty: bool = False
    reason: str = 'valid_model_set'

    def __post_init__(self):
        self.mu = np.asarray(self.mu, float)
        self.shape = np.asarray(self.shape, float)
        if self.mu.ndim != 1 or self.shape.ndim != 2 or self.shape.shape[0] != len(self.mu):
            raise ValueError('shape mismatch')
        if not np.isfinite(self.mu).all() or not np.isfinite(self.shape).all():
            raise ValueError('finite center and shape required')
        if not np.isfinite(self.reference_radius) or self.reference_radius < 0:
            raise ValueError('reference_radius must be finite and nonnegative')
        self.unrestricted = _orthogonal_columns(
            np.empty((len(self.mu), 0)) if self.unrestricted is None else self.unrestricted,
            len(self.mu))
        self.projector = np.eye(len(self.mu)) - self.unrestricted @ self.unrestricted.T
        self._shape_projected = self.projector @ self.shape
        self._left, self._singular, self._right = np.linalg.svd(self._shape_projected, full_matrices=False)

    @classmethod
    def from_observation_ball(cls, y, h, radius, reference_radius=0., rank_rtol=1e-12):
        """Construct {q: ||y+Hq||<=radius}, optionally expanded by a known ball.

        H is assumed fixed and known in the supplied weighted coordinate units.
        Singular values below the explicit relative threshold are treated as
        numerically unobserved, not as a certified rank of an uncertain H.
        """
        y, h = np.asarray(y, float), np.asarray(h, float)
        if y.ndim != 1 or h.ndim != 2 or h.shape[0] != len(y):
            raise ValueError('observation dimensions disagree')
        if not np.isfinite(y).all() or not np.isfinite(h).all() or radius < 0 or not np.isfinite(radius):
            raise ValueError('invalid observation set')
        left, singular, right = np.linalg.svd(h, full_matrices=True)
        rank = int(np.sum(singular > (singular[0] * rank_rtol if len(singular) and singular[0] else 0)))
        ur, vr = left[:, :rank], right[:rank].T
        sr = singular[:rank]
        residual = y - ur @ (ur.T @ y)
        remain = float(radius * radius - residual @ residual)
        tolerance = 128 * np.finfo(float).eps * max(radius * radius, float(y @ y), np.finfo(float).tiny)
        mu = -vr @ ((ur.T @ y) / sr) if rank else np.zeros(h.shape[1])
        if remain < -tolerance:
            return cls(mu, np.empty((h.shape[1], 0)), right[rank:].T,
                       reference_radius, True, 'inconsistent_observation_ball')
        shape = vr * (np.sqrt(max(0., remain)) / sr) if rank else np.empty((h.shape[1], 0))
        return cls(mu, shape, right[rank:].T, reference_radius)

    def _nearest_base(self, target):
        if self.empty:
            raise ValueError('empty set has no projection')
        target = np.asarray(target, float)
        b = self.projector @ (self.mu - target)
        s = self._singular
        coeff = self._left.T @ b
        tol = np.finfo(float).eps * max(self._shape_projected.shape, default=1) * (s[0] if len(s) else 0.)
        positive = s > tol
        unconstrained = np.zeros_like(s)
        unconstrained[positive] = -coeff[positive] / s[positive]
        if np.linalg.norm(unconstrained) <= 1.:
            reduced = unconstrained
        else:
            ss = s * s
            def equation(lam):
                return float(np.sum((s[positive] * coeff[positive] / (ss[positive] + lam)) ** 2) - 1.)
            upper = max(float(np.linalg.norm(s * coeff)), np.finfo(float).tiny)
            while equation(upper) > 0:
                upper *= 2.
            lam = brentq(equation, 0., upper, xtol=max(1e-300, 1e-14 * upper), rtol=1e-14)
            reduced = np.zeros_like(s)
            reduced[positive] = -s[positive] * coeff[positive] / (ss[positive] + lam)
        correction = self._left @ (s * reduced)
        return target + b + correction

    def nearest_origin(self):
        q = self._nearest_base(np.zeros_like(self.mu))
        norm = np.linalg.norm(q)
        if norm <= self.reference_radius:
            return np.zeros_like(q)
        return q * (1. - self.reference_radius / norm)

    def contains(self, q, atol=1e-10):
        if self.empty:
            return False
        q = np.asarray(q, float)
        if q.shape != self.mu.shape or not np.isfinite(q).all():
            return False
        nearest = self._nearest_base(q)
        return bool(np.linalg.norm(nearest - q) <= self.reference_radius + atol)

    def lower_gain(self, weighted_action, orthogonality_rtol=1e-12):
        v = np.asarray(weighted_action, float)
        if self.empty:
            return -np.inf
        if v.shape != self.mu.shape or not np.isfinite(v).all():
            raise ValueError('invalid action')
        if np.linalg.norm(self.unrestricted.T @ v) > orthogonality_rtol * max(np.linalg.norm(v), np.finfo(float).tiny):
            return -np.inf
        return float(-2 * self.mu @ v - 2 * np.linalg.norm(self.shape.T @ v)
                     - 2 * self.reference_radius * np.linalg.norm(v) - v @ v)

    def ray_action(self, direction, max_alpha=1., project_unidentified=True):
        v = np.asarray(direction, float)
        if self.empty or max_alpha <= 0:
            return np.zeros_like(self.mu), {'alpha': 0., 'reason': self.reason if self.empty else 'zero_cap'}
        if project_unidentified:
            v = self.projector @ v
        b = float(v @ v)
        if b <= np.finfo(float).tiny:
            return np.zeros_like(v), {'alpha': 0., 'reason': 'zero_direction'}
        a = float(-2 * self.mu @ v - 2 * np.linalg.norm(self.shape.T @ v)
                  - 2 * self.reference_radius * np.linalg.norm(v))
        alpha = min(max_alpha, max(0., a / (2 * b)))
        answer = alpha * v
        return answer, {'alpha': float(alpha), 'reason': 'positive_ray_gain' if alpha > 0 else 'nonpositive_ray_gain'}


def cap_action(action, translation_cap=.03, rotation_cap=.05):
    d = np.asarray(action, float)
    if d.shape != (6,) or not np.isfinite(d).all():
        raise ValueError('finite six dimensional action required')
    if translation_cap < 0 or rotation_cap < 0:
        raise ValueError('negative physical cap')
    alpha = 1.
    for start, end, cap in [(0, 3, translation_cap), (3, 6, rotation_cap)]:
        norm = np.linalg.norm(d[start:end])
        if norm > 0:
            alpha = min(alpha, cap / norm)
    return d * alpha, float(alpha)


def product_pose_update(pose, action):
    result = np.asarray(pose, float).copy()
    result[:3, 3] += action[:3]
    result[:3, :3] = result[:3, :3] @ Rotation.from_rotvec(action[3:]).as_matrix()
    return result


def endpoint_action(baseline, candidate):
    baseline, candidate = np.asarray(baseline, float), np.asarray(candidate, float)
    if baseline.shape != (4, 4) or candidate.shape != (4, 4):
        raise ValueError('poses must be 4 by 4')
    if not np.isfinite(baseline).all() or not np.isfinite(candidate).all():
        raise ValueError('finite poses required')
    for pose in (baseline, candidate):
        if not np.allclose(pose[3], [0., 0., 0., 1.], rtol=0., atol=1e-9):
            raise ValueError('invalid homogeneous pose row')
        rotation = pose[:3, :3]
        if (np.linalg.norm(rotation.T @ rotation - np.eye(3), ord=2) > 1e-9
                or abs(np.linalg.det(rotation) - 1.) > 1e-9):
            raise ValueError('pose rotation is not SO(3) within declared tolerance')
    return np.r_[candidate[:3, 3] - baseline[:3, 3],
                 Rotation.from_matrix(baseline[:3, :3].T @ candidate[:3, :3]).as_rotvec()]


def final_pose_candidate(baseline, candidate, error_set, translation_cap=.03, rotation_cap=.05):
    """Evaluate actual endpoint action; no reference pose is accepted.

    If capping changes a candidate, this returns the actual capped pose. The
    support score is a physical loss-gain lower bound only when the supplied
    error set contains the true principal product-coordinate error.
    """
    d, alpha = cap_action(endpoint_action(baseline, candidate), translation_cap, rotation_cap)
    pose = product_pose_update(baseline, d)
    # Recompute from endpoints, avoiding use of a mismatched internal SE(3) twist.
    actual = endpoint_action(baseline, pose)
    lower = error_set.lower_gain(SQRT_W * actual)
    return pose, actual, {'lower_gain': lower, 'cap_alpha': alpha,
                          'active': bool(np.linalg.norm(actual) > 1e-12),
                          'roundoff_unrestricted_residual': float(np.linalg.norm(error_set.unrestricted.T @ (SQRT_W * actual)))}


def support_select(error_set, directions, translation_cap=.03, rotation_cap=.05, margin=1e-14):
    """Existing directions are proposals; all returned actions are reevaluated."""
    candidates = {'none': (np.zeros(6), 0., {'reason': 'none', 'cap_alpha': 1.})}
    if error_set.empty:
        return np.zeros(6), 'none', candidates
    for name, direction in directions.items():
        v0 = error_set.projector @ (SQRT_W * np.asarray(direction))
        v, detail = error_set.ray_action(v0)
        d, cap = cap_action(INV_SQRT_W * v, translation_cap, rotation_cap)
        candidates[name + '_ray'] = (d, error_set.lower_gain(SQRT_W * d), {**detail, 'cap_alpha': cap})
    d, cap = cap_action(-INV_SQRT_W * error_set.nearest_origin(), translation_cap, rotation_cap)
    candidates['projection'] = (d, error_set.lower_gain(SQRT_W * d), {'reason': 'origin_projection', 'cap_alpha': cap})
    eligible = [(value[1], name) for name, value in candidates.items() if np.isfinite(value[1]) and value[1] > margin]
    selected = max(eligible)[1] if eligible else 'none'
    return candidates[selected][0].copy(), selected, candidates


@dataclass
class FrozenErrorSetModel:
    center_model: RidgeCorrection
    residual_shape: np.ndarray
    radius: float
    provenance: dict

    def predict(self, z, g, j, reference_radius=0.):
        z, g, j = np.asarray(z), np.asarray(g), np.asarray(j)
        x = continuous_geometry_features(z[None], g[None], j[None])
        center = -self.center_model.predict(x)[0] * SQRT_W
        return ConvexErrorSet(center, np.asarray(self.residual_shape) * self.radius,
                              reference_radius=reference_radius)

    @classmethod
    def load(cls, path, radius_quantile=None):
        path = Path(path)
        data = json.loads(path.read_text())
        r = data['center_model']
        ridge = RidgeCorrection(*(np.asarray(r[k]) for k in ('mean', 'scale', 'coef')))
        q = str(radius_quantile if radius_quantile is not None else data['report_quantile'])
        return cls(ridge, np.asarray(data['residual_shape']), float(data['radii'][q]),
                   {'model_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                    'radius_quantile': float(q), 'coverage_status': 'empirical_development_set_no_probability_guarantee'})
