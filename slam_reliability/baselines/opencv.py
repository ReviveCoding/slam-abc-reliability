"""Tier 1. All solvers consume the same unmodified pinhole correspondence array."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from time import perf_counter

import cv2
import numpy as np

from ..contracts.pose import ConfigReceipt, PoseEstimate, PoseProblem, RuntimeTrace, array_hash, rigid
from ..rgbd_backend import invert_pose

FLAGS = {"iterative": cv2.SOLVEPNP_ITERATIVE, "epnp": cv2.SOLVEPNP_EPNP,
         "ap3p": cv2.SOLVEPNP_AP3P, "p3p": cv2.SOLVEPNP_P3P}
SOLVERS = (*FLAGS, "mask_lm")


@dataclass(frozen=True)
class PnPConfig:
    iterations: int = 100
    reprojection_px: float = 8.
    confidence: float = .99
    lm_iterations: int = 20

    def __post_init__(self):
        if (type(self.iterations) is not int or self.iterations < 1
                or not np.isfinite(self.reprojection_px) or self.reprojection_px <= 0
                or not 0 < self.confidence < 1
                or type(self.lm_iterations) is not int or self.lm_iterations < 1):
            raise ValueError("invalid PnP configuration")


@dataclass(frozen=True)
class OpenCVAdapter:
    solver: str
    config: PnPConfig | None = None
    variant: str = "library_default"

    def __post_init__(self):
        if self.solver not in SOLVERS or self.variant not in {"library_default", "candidate", "frozen"}:
            raise ValueError("unknown PnP solver or variant")
        if (self.config is None) != (self.variant == "library_default"):
            raise ValueError("library defaults must omit explicit settings")

    @property
    def receipt(self):
        params = asdict(self.config or PnPConfig())
        if self.solver == "mask_lm":
            params = {"lm_iterations": params["lm_iterations"], "ransac": False}
        params["lm_epsilon"] = float(np.finfo(np.float32).eps)
        return ConfigReceipt.create(self.solver, self.variant, "opencv-" + cv2.__version__, **params)

    def estimate(self, problem: PoseProblem, seed: int, *, baseline=None):
        start = perf_counter()
        x, uv, k = problem.object_points, problem.image_points, problem.K
        pose = reason = rmse = solver_seconds = prior_hash = None
        mask = np.zeros(len(x), bool)
        prefix = ()
        if self.solver == "mask_lm" and baseline is not None:
            prefix = (("baseline", baseline.runtime.end_to_end_seconds),)
        try:
            if not np.isfinite(x).all() or not np.isfinite(uv).all() or np.any(x[:, 2] <= 0):
                raise ValueError("invalid_correspondence_depth_or_coordinate")
            if self.solver == "mask_lm":
                if baseline is None or baseline.pose is None or baseline.input_sha256 != problem.input_sha256:
                    raise ValueError("missing_or_mismatched_baseline")
                if baseline.mask is None or baseline.mask.shape != mask.shape:
                    raise ValueError("invalid_baseline_mask")
                mask = baseline.mask.copy()
                prior_hash = array_hash(baseline.pose, mask)
                ext = invert_pose(baseline.pose)
                rv = cv2.Rodrigues(ext[:3, :3])[0]
                tv = ext[:3, 3:4].copy()
            else:
                # P3P and AP3P are legitimate four-correspondence minimal solvers.
                # Iterative and EPnP use a conservative six-correspondence admission
                # contract in this study so every admitted run can be refined uniformly.
                minimum = 4 if self.solver in {"ap3p", "p3p"} else 6
                if len(x) < minimum:
                    raise ValueError("insufficient_correspondences_for_ransac")
                if np.linalg.matrix_rank(x - x[0]) < 2:
                    raise ValueError("degenerate_geometry")
                options = {}
                if self.config is not None:
                    options.update(iterationsCount=self.config.iterations,
                                   reprojectionError=self.config.reprojection_px,
                                   confidence=self.config.confidence)
                cv2.setRNGSeed(int(seed) % 2147483647)
                begin = perf_counter()
                ok, rv, tv, ids = cv2.solvePnPRansac(x, uv, k, None, flags=FLAGS[self.solver], **options)
                solver_seconds = perf_counter() - begin
                if not ok or ids is None:
                    raise ValueError("ransac_no_consensus")
                mask[ids.ravel()] = True
            if mask.sum() < 4:
                raise ValueError("insufficient_inliers_for_lm")
            options = {}
            if self.config is not None:
                options["criteria"] = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT,
                                       self.config.lm_iterations, float(np.finfo(np.float32).eps))
            begin = perf_counter()
            rv, tv = cv2.solvePnPRefineLM(x[mask], uv[mask], k, None, rv, tv, **options)
            solver_seconds = (solver_seconds or 0.) + (perf_counter() - begin)
            ext = np.eye(4)
            ext[:3, :3] = cv2.Rodrigues(rv)[0]
            ext[:3, 3] = tv.ravel()
            if not rigid(ext) or np.any((x[mask] @ ext[:3, :3].T + tv.ravel())[:, 2] <= 0):
                raise ValueError("invalid_pose_or_nonpositive_inlier_depth")
            projected = cv2.projectPoints(x[mask], rv, tv, k, None)[0].reshape(-1, 2)
            rmse = float(np.sqrt(np.mean(np.sum((projected - uv[mask]) ** 2, axis=1))))
            if not np.isfinite(rmse):
                raise ValueError("invalid_reprojection")
            pose = invert_pose(ext)
        except cv2.error as exc:
            reason = f"opencv_error:{exc.func}:{exc.code}"
        except (ValueError, np.linalg.LinAlgError) as exc:
            reason = str(exc)
        elapsed = perf_counter() - start
        trace = RuntimeTrace(prefix + (("opencv", elapsed),), elapsed, solver_seconds)
        return PoseEstimate(pose, reason, trace, problem.input_sha256, self.receipt, seed, mask, rmse, prior_hash)
