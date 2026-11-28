from dataclasses import FrozenInstanceError, replace

import cv2
import numpy as np
import pytest

from slam_reliability.baselines.opencv import FLAGS, OpenCVAdapter, PnPConfig
from slam_reliability.baselines.open3d import Open3DAdapter, RGBDProblem
from slam_reliability.contracts.pose import PoseProblem, RuntimeTrace, CONVENTION
from slam_reliability.evaluation.matrix import scheduled
from slam_reliability.evaluation.smoke import example
from slam_reliability.rgbd_backend import invert_pose


def test_order_camera_and_immutable_hashes():
    p, _ = example("exact")
    x = p.object_points.copy()
    q = PoseProblem(x, p.image_points, p.K)
    x[:] = 0
    assert q.input_sha256 == p.input_sha256
    assert not q.object_points.flags.writeable
    with pytest.raises(ValueError):
        q.K.setflags(write=True)
    with pytest.raises(FrozenInstanceError):
        q.K = np.eye(3)
    assert PoseProblem(p.object_points[::-1], p.image_points[::-1], p.K).input_sha256 != p.input_sha256
    assert PoseProblem(p.object_points, p.image_points, np.eye(3)).input_sha256 != p.input_sha256


@pytest.mark.parametrize("solver", list(FLAGS))
@pytest.mark.parametrize("case", ["exact", "gaussian_noise", "outliers_20", "outliers_50", "planar", "low_parallax"])
def test_opencv_default_and_frozen(solver, case):
    p, target = example(case)
    for adapter in (OpenCVAdapter(solver), OpenCVAdapter(solver, PnPConfig(250, 3., .999, 25), "frozen")):
        e = adapter.estimate(p, 817)
        assert e.reason is None and e.convention == CONVENTION
        assert e.input_sha256 == p.input_sha256 and e.config.sha256 == adapter.receipt.sha256
        assert e.runtime.end_to_end_seconds >= e.runtime.solver_seconds > 0
        assert .47 <= e.inlier_fraction <= 1 and e.reprojection_rmse_px < 2
        np.testing.assert_allclose(e.pose, target, atol=.012 if case == "gaussian_noise" else .002)
        np.testing.assert_array_equal(adapter.estimate(p, 817).pose, e.pose)


@pytest.mark.parametrize("solver", ["ap3p", "p3p"])
def test_minimal_kernel_and_degenerate_geometries_retained(solver):
    p, reference = example("exact")
    minimal = PoseProblem(p.object_points[:4], p.image_points[:4], p.K)
    e = OpenCVAdapter(solver).estimate(minimal, 817)
    assert e.reason is None
    np.testing.assert_allclose(e.pose, reference, atol=2e-3)
    assert e.inlier_count == 4 and e.runtime.incremental_seconds > 0
    for x, uv, reason in [(p.object_points[:3], p.image_points[:3], "insufficient"),
                          (np.tile([0, 0, 2], (12, 1)), p.image_points[:12], "degenerate"),
                          (np.full((8, 3), -1.), p.image_points[:8], "invalid")]:
        failed = OpenCVAdapter(solver).estimate(PoseProblem(x, uv, p.K), 0)
        assert failed.pose is None and reason in failed.reason and failed.failure_loss == 1
        assert failed.runtime.incremental_seconds > 0


def test_mask_lm_uses_supplied_pose_and_mask_once(monkeypatch):
    p, ref = example("outliers_20")
    base = scheduled("no_correction", p, 42, 48)
    monkeypatch.setattr(cv2, "solvePnPRansac", lambda *a, **k: pytest.fail("reran RANSAC"))
    lm = OpenCVAdapter("mask_lm")
    e = lm.estimate(p, 42, baseline=base)
    np.testing.assert_array_equal(e.mask, base.mask)
    np.testing.assert_allclose(e.pose, ref, atol=1e-5)
    assert e.prerequisite_sha256 and e.runtime.end_to_end_seconds > e.runtime.incremental_seconds
    assert lm.estimate(p, 42).pose is None
    for changed in (replace(base, input_sha256="x"), replace(base, mask=np.zeros(4, bool)),
                    replace(base, mask=np.zeros(len(p.object_points), bool))):
        assert lm.estimate(p, 42, baseline=changed).reason


@pytest.mark.parametrize("stages,inc,solver", [((), 1., None), ((("x", 0.),), 0., None),
    ((("x", 1.),), np.nan, None), ((("x", 1.),), 2., None), ((("x", 1.),), .5, 0.),
    ((("x", 1.), ("x", 1.)), 1., None)])
def test_invalid_runtime(stages, inc, solver):
    with pytest.raises(ValueError):
        RuntimeTrace(stages, inc, solver)


def rgbd():
    rng = np.random.default_rng(105)
    rgb = rng.integers(0, 255, (96, 128, 3), dtype=np.uint8)
    yy, xx = np.indices(rgb.shape[:2])
    depth = (9000 + 500 * np.sin(xx / 17) + 600 * np.cos(yy / 23)).astype(np.uint16)
    k = np.array([[100, 0, 64], [0, 100, 48], [0, 0, 1]])
    return RGBDProblem(rgb, depth, rgb, depth, k)


def test_optional_import_failure(monkeypatch):
    def missing(*_):
        raise ModuleNotFoundError("open3d")
    monkeypatch.setattr("slam_reliability.baselines.open3d.import_module", missing)
    e = Open3DAdapter("color").estimate(rgbd(), 9)
    assert e.pose is None and e.reason == "dependency_unavailable" and e.runtime.end_to_end_seconds > 0


@pytest.mark.parametrize("term", ["color", "hybrid"])
def test_actual_open3d_smoke_and_direction(term, monkeypatch):
    o3d = pytest.importorskip("open3d")
    problem = rgbd()
    adapter = Open3DAdapter(term)
    actual = adapter.estimate(problem, 7)
    assert actual.reason is None and actual.runtime.solver_seconds > 0
    np.testing.assert_allclose(actual.pose, np.eye(4), atol=1e-5)
    p, _ = example("exact")
    prior = OpenCVAdapter("epnp").estimate(p, 7)
    transform = np.eye(4)
    transform[:3, 3] = [.02, .03, .04]
    def compute(source, target, K, init, jac, option):
        np.testing.assert_allclose(init, invert_pose(prior.pose))
        assert list(option.iteration_number_per_pyramid_level) == [5, 3, 1]
        assert option.depth_diff_max == pytest.approx(.07)
        assert option.depth_max == pytest.approx(5.)
        return True, transform, np.eye(6)
    monkeypatch.setattr(o3d.pipelines.odometry, "compute_rgbd_odometry", compute)
    assisted = Open3DAdapter(term, "pnp", 5000., 5., .07, (5, 3, 1))
    e = assisted.estimate(problem, 7, baseline=prior)
    np.testing.assert_allclose(e.pose, invert_pose(transform))
    assert assisted.receipt.sha256 != adapter.receipt.sha256 and e.prerequisite_sha256
