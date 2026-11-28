"""Geometry contracts independent of the downloaded benchmark results."""
import unittest
from types import SimpleNamespace
import numpy as np
from scipy.spatial.transform import Rotation
from slam_reliability.rgbd_backend import (invert_pose, product_update, pose_error,
    project, projection_jacobian, estimate_pose, KeyframeTracker)


class GeometryContract(unittest.TestCase):
    def setUp(self):
        self.pose = np.eye(4)
        self.pose[:3, :3] = Rotation.from_rotvec([.04, -.06, .02]).as_matrix()
        self.pose[:3, 3] = [.08, -.02, .03]
        rng = np.random.default_rng(613)
        self.points = np.column_stack([rng.uniform(-.7, .7, 100),
            rng.uniform(-.5, .5, 100), rng.uniform(1.5, 4, 100)])

    def test_inverse(self):
        np.testing.assert_allclose(invert_pose(self.pose) @ self.pose, np.eye(4), atol=1e-14)

    def test_pnp_direction_and_units(self):
        pixels = project(self.points, self.pose)
        estimated, inliers, info = estimate_pose(self.points, pixels, seed=77)
        self.assertTrue(info['valid'])
        self.assertEqual(int(inliers.sum()), len(self.points))
        np.testing.assert_allclose(estimated, self.pose, atol=1e-6)

    def test_product_update_cancels_pose_error(self):
        reference = product_update(self.pose, np.array([.01, -.02, .04, .02, -.03, .04]))
        corrected = product_update(self.pose, -pose_error(self.pose, reference))
        np.testing.assert_allclose(corrected, reference, atol=1e-14)

    def test_numerical_jacobian_predicts_pixel_change(self):
        jac = projection_jacobian(self.points, self.pose)
        delta = np.array([1e-6, -2e-6, 3e-6, 2e-6, 1e-6, -1e-6])
        actual = project(self.points, product_update(self.pose, delta))-project(self.points, self.pose)
        predicted = np.einsum('nij,j->ni', jac, delta)
        np.testing.assert_allclose(actual, predicted, atol=2e-8)

    def test_insufficient_geometry_is_explicit_failure(self):
        pose, inliers, info = estimate_pose(self.points[:4], project(self.points[:4], self.pose))
        self.assertIsNone(pose)
        self.assertFalse(info['valid'])
        self.assertEqual(int(inliers.sum()), 0)

    def dummy_sequence(self, relative, valid, rmse):
        details = {'valid': valid, 'matches': 100, 'inliers': 90,
                   'inlier_fraction': .9, 'reprojection_rmse_px': rmse, 'seconds': .001}
        return SimpleNamespace(features=[SimpleNamespace(timestamp=t) for t in [0., .1]],
            registration=lambda reference, current: (relative, np.ones(100, dtype=bool), details))

    def test_nonfinite_relative_pose_never_enters_tracker_state(self):
        bad = np.eye(4); bad[0,3] = np.nan
        tracker = KeyframeTracker(self.dummy_sequence(bad, False, 1.))
        event = tracker.step(1)
        self.assertFalse(event['valid'])
        self.assertTrue(np.isfinite(tracker.state.pose).all())
        self.assertFalse(event['extra_keyframe'])

    def test_exact_reprojection_error_is_not_missing_data(self):
        tracker = KeyframeTracker(self.dummy_sequence(np.eye(4), True, 0.))
        event = tracker.step(1)
        self.assertEqual(event['features'][4], 0.)


if __name__ == '__main__':
    unittest.main()
