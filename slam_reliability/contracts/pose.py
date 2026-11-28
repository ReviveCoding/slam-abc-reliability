"""Receipts use canonical JSON and length-delimited, ordered array hashes."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import json
import math
from typing import ClassVar, Protocol, TypeVar

import numpy as np

CONVENTION = "T_reference_current (current camera to reference camera, metres)"
FAILURE_LOSS = 1.0


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def immutable(array, dtype=None):
    a = np.asarray(array, dtype=dtype)
    if a.dtype.hasobject:
        raise ValueError("object arrays are unsupported")
    return np.frombuffer(a.tobytes(order="C"), dtype=a.dtype).reshape(a.shape)


def array_hash(*arrays):
    h = hashlib.sha256(CONVENTION.encode())
    for a in arrays:
        h.update(canonical([a.shape, a.dtype.str, a.nbytes]).encode())
        h.update(np.ascontiguousarray(a).data)
    return h.hexdigest()


def camera_matrix(K):
    k = immutable(K, "<f8")
    if (k.shape != (3, 3) or not np.isfinite(k).all() or min(k[0, 0], k[1, 1]) <= 0
            or k[0, 1] != 0 or k[1, 0] != 0 or not np.array_equal(k[2], [0, 0, 1])):
        raise ValueError("expected a finite pinhole camera with zero skew")
    return k


def rigid(pose):
    if pose is None:
        return False
    p = np.asarray(pose)
    return (p.shape == (4, 4) and np.isfinite(p).all()
            and np.allclose(p[3], [0, 0, 0, 1], atol=1e-8)
            and np.allclose(p[:3, :3].T @ p[:3, :3], np.eye(3), atol=1e-6)
            and abs(np.linalg.det(p[:3, :3]) - 1) < 1e-6)


@dataclass(frozen=True, eq=False)
class PoseProblem:
    object_points: np.ndarray
    image_points: np.ndarray
    K: np.ndarray
    input_sha256: str = field(init=False)
    convention: ClassVar[str] = CONVENTION

    def __post_init__(self):
        obj = immutable(self.object_points, "<f8")
        img = immutable(self.image_points, "<f8")
        k = camera_matrix(self.K)
        if obj.shape != (len(obj), 3) or img.shape != (len(obj), 2):
            raise ValueError("ordered Nx3 and Nx2 correspondences required")
        for key, value in (("object_points", obj), ("image_points", img), ("K", k),
                           ("input_sha256", array_hash(obj, img, k))):
            object.__setattr__(self, key, value)


@dataclass(frozen=True)
class ConfigReceipt:
    method: str
    variant: str
    library: str
    parameters_json: str

    @classmethod
    def create(cls, method, variant, library, **parameters):
        return cls(method, variant, library, canonical(parameters))

    @property
    def sha256(self):
        return digest(asdict(self))


@dataclass(frozen=True)
class RuntimeTrace:
    """Disjoint measured wall-clock stages. Shared prerequisite costs are charged once."""
    stages: tuple[tuple[str, float], ...]
    incremental_seconds: float
    solver_seconds: float | None = None

    def __post_init__(self):
        object.__setattr__(self, "stages", tuple((k, float(v)) for k, v in self.stages))
        names = [k for k, _ in self.stages]
        if (not names or len(names) != len(set(names))
                or any(not k or not math.isfinite(v) or v <= 0 for k, v in self.stages)
                or not 0 < self.incremental_seconds <= self.end_to_end_seconds
                or self.solver_seconds is not None and not 0 < self.solver_seconds <= self.end_to_end_seconds):
            raise ValueError("invalid or missing runtime")

    @property
    def end_to_end_seconds(self):
        return math.fsum(v for _, v in self.stages)

    def with_prefix(self, stages):
        return RuntimeTrace(tuple(stages) + self.stages, self.incremental_seconds, self.solver_seconds)


@dataclass(frozen=True, eq=False)
class PoseEstimate:
    pose: np.ndarray | None
    reason: str | None
    runtime: RuntimeTrace
    input_sha256: str
    config: ConfigReceipt
    seed: int
    mask: np.ndarray | None = None
    reprojection_rmse_px: float | None = None
    prerequisite_sha256: str | None = None
    convention: ClassVar[str] = CONVENTION
    failure_loss: ClassVar[float] = FAILURE_LOSS

    def __post_init__(self):
        if self.pose is None:
            if not self.reason:
                raise ValueError("failure requires a reason")
        elif self.reason or not rigid(self.pose):
            raise ValueError("invalid successful pose")
        else:
            object.__setattr__(self, "pose", immutable(self.pose, "<f8"))
        if self.mask is not None:
            object.__setattr__(self, "mask", immutable(self.mask, bool))

    @property
    def inlier_count(self):
        return None if self.mask is None else int(self.mask.sum())

    @property
    def inlier_fraction(self):
        return None if self.mask is None else self.inlier_count / max(len(self.mask), 1)


Problem = TypeVar("Problem", contravariant=True)


class BaselineAdapter(Protocol[Problem]):
    @property
    def receipt(self) -> ConfigReceipt: ...
    def estimate(self, problem: Problem, seed: int, *, baseline: PoseEstimate | None = None) -> PoseEstimate: ...
