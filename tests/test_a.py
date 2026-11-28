"""Meaningful contract and counterexample checks for method A."""

import unittest
import numpy as np
from scipy.spatial.transform import Rotation

from slam_reliability.a_recovery import (
    apply_product_update, estimate_joint_moments, gain_from_moments,
    minimum_trace_reduction, native_right_se3_translation,
    product_pose_loss, project_q, reference_radius, solve_recovery,
)


class RecoveryContracts(unittest.TestCase):
    def test_scalar_closed_form_and_projected_solver_agree(self):
        args = (np.array([[-1.0]]), np.array([[2.0]]), np.ones((1, 1)), np.ones((1, 1)))
        for method in ("scalar", "diagonal", "full", "rank_one"):
            result = solve_recovery(*args, budget=1, method=method)
            self.assertAlmostEqual(result.q[0, 0], 0.5, places=7)
            self.assertAlmostEqual(result.gain_lower_bound, 0.5, places=7)
            self.assertLess(result.fw_gap, 1e-8)

    def test_adverse_cross_moment_abstains(self):
        result = solve_recovery(np.array([[1.0]]), np.array([[2.0]]),
                                np.ones((1, 1)), np.ones((1, 1)))
        np.testing.assert_array_equal(result.q, np.zeros((1, 1)))
        self.assertEqual(result.gain_lower_bound, 0.0)

    def test_scalar_pose_subspace_does_not_waste_trace_in_nullspace(self):
        c = np.array([[-1.0], [0.0]])
        m = np.diag([2.0, 100.0])
        g = np.array([[1.0, 0.0]])
        result = solve_recovery(c, m, g, np.ones((1, 1)), budget=0.5,
                                method="scalar_pose_subspace")
        np.testing.assert_allclose(result.q, np.diag([0.5, 0.0]))
        self.assertAlmostEqual(result.gain_lower_bound, 0.5)

    def test_zero_budget_and_zero_operator(self):
        c, m, g, w = -np.eye(2), np.eye(2), np.eye(2), np.eye(2)
        np.testing.assert_array_equal(solve_recovery(c, m, g, w, budget=0).q, np.zeros((2, 2)))
        np.testing.assert_array_equal(solve_recovery(c, m, g * 0, w).q, np.zeros((2, 2)))

    def test_projection_psd_contraction_and_trace(self):
        q = project_q(np.array([[2.0, 1.2], [1.2, -0.7]]), 0.7)
        eigenvalues = np.linalg.eigvalsh(q)
        self.assertGreaterEqual(eigenvalues[0], -1e-12)
        self.assertLessEqual(eigenvalues[-1], 1 + 1e-12)
        self.assertLessEqual(np.trace(q), 0.7 + 1e-12)

    def test_raw_moments_retain_bias(self):
        moments = estimate_joint_moments(np.array([[2.0], [2.0]]), np.array([[3.0], [3.0]]))
        np.testing.assert_allclose(moments["gamma"], [[4, 6], [6, 9]])

    def test_low_rank_lift_preserves_update_and_reduces_trace(self):
        rng = np.random.default_rng(44)
        g = rng.normal(size=(3, 8))
        q = project_q(rng.normal(size=(8, 8)), 2.5)
        result = minimum_trace_reduction(g, q)
        np.testing.assert_allclose(g @ result["q_min"], g @ q, atol=2e-10)
        self.assertLessEqual(result["trace_reduced"], result["trace_original"] + 1e-10)
        self.assertGreaterEqual(result["q_minus_q_min_min_eigenvalue"], -1e-10)
        self.assertLessEqual(result["rank_q_min"], 3)

    def test_cross_channel_noise_information_is_useful(self):
        # z1=-e+n1; z2=n1+n2, all primitive variables unit variance.
        c = np.array([[-1.0], [0.0]])
        m = np.array([[2.0, 1.0], [1.0, 2.0]])
        g = np.array([[1.0, 0.0]])
        w = np.ones((1, 1))
        full = solve_recovery(c, m, g, w, budget=1, tol=1e-10)
        diagonal = solve_recovery(c, m, g, w, budget=1, method="diagonal")
        self.assertGreater(full.gain_lower_bound, diagonal.gain_lower_bound + 0.03)
        self.assertLess(full.q[0, 1], -0.05)
        self.assertLess(full.fw_gap, 1e-8)
        np.testing.assert_allclose(g @ full.q_reduced, g @ full.q, atol=1e-9)

    def test_residual_selection_changes_gain(self):
        e = np.array([-4.0, 4.0, 1.0, -1.0])
        z = np.array([1.0, -1.0, 2.0, -2.0])
        base = np.mean(e**2)
        always = np.mean((e + 0.4 * z)**2)
        selected = np.mean((e + 0.4 * z * (np.abs(z) == 2))**2)
        self.assertAlmostEqual(base, 8.5)
        self.assertAlmostEqual(always, 8.1)
        self.assertAlmostEqual(selected, 9.62)
        self.assertLess(always, base)
        self.assertGreater(selected, base)

    def test_rotation_metric_restriction_is_necessary(self):
        a = np.array([0.4, 0, 0])
        dr = np.array([0.2, 0.2, 0])
        actual = (Rotation.from_rotvec(dr).inv() * Rotation.from_rotvec(a)).as_rotvec()
        self.assertLessEqual(actual @ actual, (a - dr) @ (a - dr) + 1e-12)
        anisotropic = np.diag([1, 1, 100])
        self.assertLess((a - dr) @ anisotropic @ (a - dr), a @ anisotropic @ a)
        self.assertGreater(actual @ anisotropic @ actual, a @ anisotropic @ a)

    def test_product_pose_loss_and_native_adapter(self):
        dp = np.array([1.0, 0, 0])
        dr = np.array([0.0, 0, np.pi / 2])
        rho = native_right_se3_translation(dp, dr, np.eye(3))
        jacobian = np.array([[2 / np.pi, -2 / np.pi, 0], [2 / np.pi, 2 / np.pi, 0], [0, 0, 1]])
        np.testing.assert_allclose(jacobian @ rho, dp, atol=1e-12)
        p, r = apply_product_update(np.zeros(3), np.eye(3), np.r_[dp, dr])
        np.testing.assert_allclose(p, dp)
        np.testing.assert_allclose(r, Rotation.from_rotvec(dr).as_matrix())
        e = np.array([[0.1, -0.1, 0.0, -0.4, 0.0, 0.0]])
        d = np.array([[0.02, 0.0, 0.0, 0.2, 0.2, 0.0]])
        self.assertLessEqual(product_pose_loss(e, d)[0], np.sum((e + d)**2) + 1e-12)

    def test_reference_bound_protects_against_reversed_labels(self):
        # true C=+1 makes all positive corrections harmful. Reference delta=1.4e
        # gives label C_y=-0.4, misleading naive learning.
        g = w = np.ones((1, 1))
        m = np.array([[2.0]])
        c_true = np.ones((1, 1))
        c_label = np.array([[-0.4]])
        naive = solve_recovery(c_label, m, g, w)
        eta = 1.4
        conservative = solve_recovery(c_label, m, g, w,
                                      epsilon_a=reference_radius(eta, m, g, w))
        self.assertLess(gain_from_moments(naive.q, c_true, m, g, w), 0)
        np.testing.assert_array_equal(conservative.q, np.zeros((1, 1)))

    def test_invalid_covariance_is_rejected(self):
        with self.assertRaises(ValueError):
            solve_recovery(np.ones((1, 1)), np.array([[-1.0]]), np.ones((1, 1)), np.ones((1, 1)))


if __name__ == "__main__":
    unittest.main()
