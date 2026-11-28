"""Tier 2. Direct odometry on registered RGB and raw depth, source then target."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from importlib import import_module, metadata
from time import perf_counter
import numpy as np

from ..contracts.pose import (ConfigReceipt, PoseEstimate, RuntimeTrace, array_hash,
                              camera_matrix, immutable, rigid)
from ..rgbd_backend import invert_pose


@dataclass(frozen=True, eq=False)
class RGBDProblem:
    source_rgb: np.ndarray
    source_depth: np.ndarray
    target_rgb: np.ndarray
    target_depth: np.ndarray
    K: np.ndarray
    input_sha256: str = field(init=False)

    def __post_init__(self):
        arrays = []
        for key in ("source_rgb", "source_depth", "target_rgb", "target_depth"):
            a = immutable(getattr(self, key))
            object.__setattr__(self, key, a)
            arrays.append(a)
        k = camera_matrix(self.K)
        object.__setattr__(self, "K", k)
        object.__setattr__(self, "input_sha256", array_hash(*arrays, k))


@dataclass(frozen=True)
class Open3DAdapter:
    term: str
    initialization: str = "identity"
    depth_scale: float = 5000.
    depth_trunc: float = 4.
    max_depth_diff: float = .03
    iterations: tuple[int, ...] = (20, 10, 5)

    def __post_init__(self):
        object.__setattr__(self, "iterations", tuple(self.iterations))
        if self.term not in ("color", "hybrid") or self.initialization not in ("identity", "pnp"):
            raise ValueError("unknown odometry term or initialization")
        options = [self.depth_scale, self.depth_trunc, self.max_depth_diff]
        if not np.isfinite(options).all() or min(options) <= 0 or not self.iterations or any(
                type(i) is not int or i < 1 for i in self.iterations):
            raise ValueError("invalid odometry parameters")

    @property
    def receipt(self):
        try:
            version = metadata.version("open3d")
        except metadata.PackageNotFoundError:
            version = "unavailable"
        return ConfigReceipt.create("open3d_" + self.term, self.initialization, "open3d-" + version,
                                    **asdict(self))

    def estimate(self, problem: RGBDProblem, seed: int, *, baseline=None):
        start = perf_counter()
        pose = reason = solver = prior_hash = None
        prefix = ()
        if self.initialization == "pnp" and baseline is not None:
            prefix = (("pnp_initialization", baseline.runtime.end_to_end_seconds),)
        try:
            o3d = import_module("open3d")
            init = np.eye(4)
            if self.initialization == "pnp":
                if baseline is None or baseline.pose is None:
                    raise ValueError("missing_pnp_initialization")
                init = invert_pose(baseline.pose)
                prior_hash = array_hash(baseline.pose)
            elif baseline is not None:
                raise ValueError("unexpected_initialization")
            height, width = problem.source_depth.shape
            k = problem.K
            intrinsic = o3d.camera.PinholeCameraIntrinsic(width, height, k[0, 0], k[1, 1], k[0, 2], k[1, 2])
            def rgbd(rgb, depth):
                if (rgb.shape != (height, width, 3) or rgb.dtype != np.uint8
                        or depth.shape != (height, width) or depth.dtype not in (np.uint16, np.float32)
                        or not np.any((depth > 0) & (depth < self.depth_scale * self.depth_trunc))):
                    raise ValueError("invalid_rgbd_frame")
                return o3d.geometry.RGBDImage.create_from_color_and_depth(
                    o3d.geometry.Image(rgb.copy()), o3d.geometry.Image(depth.copy()),
                    depth_scale=self.depth_scale, depth_trunc=self.depth_trunc, convert_rgb_to_intensity=True)
            source = rgbd(problem.source_rgb, problem.source_depth)
            target = rgbd(problem.target_rgb, problem.target_depth)
            odom = o3d.pipelines.odometry
            option = odom.OdometryOption(o3d.utility.IntVector(list(self.iterations)),
                                         self.max_depth_diff, 0., self.depth_trunc)
            jac = (odom.RGBDOdometryJacobianFromColorTerm() if self.term == "color"
                   else odom.RGBDOdometryJacobianFromHybridTerm())
            begin = perf_counter()
            ok, transform, information = odom.compute_rgbd_odometry(source, target, intrinsic, init, jac, option)
            solver = perf_counter() - begin
            if not ok or not rigid(transform) or not np.isfinite(information).all():
                raise ValueError("odometry_failed")
            pose = invert_pose(transform)
        except (ImportError, OSError):
            reason = "dependency_unavailable"
        except (RuntimeError, ValueError) as exc:
            reason = str(exc)
        elapsed = perf_counter() - start
        trace = RuntimeTrace(prefix + (("odometry", elapsed),), elapsed, solver)
        return PoseEstimate(pose, reason, trace, problem.input_sha256, self.receipt, seed,
                            prerequisite_sha256=prior_hash)
