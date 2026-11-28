import unittest
from unittest.mock import patch
import numpy as np

from slam_reliability.c_correction import (
    contrast_basis, contrast_gls, covariance_aware_gls,
    identifiability_diagnostics, bounded_error_ellipsoid,
    solve_robust_linear, scalar_fusion_weight,
)


class ReferenceCorrectionTests(unittest.TestCase):
    def test_exact_common_offset_invariance(self):
        H = np.array([[1., -1.], [1., 0.], [1., 1.], [1., -0.5], [1., 0.5]])
        N = np.array([[1.], [1.], [1.], [0.], [0.]])
        cov = np.diag([0.01] * 3 + [0.25] * 2)
        K = covariance_aware_gls(H, cov, N)
        y = H @ np.array([0.3, 0.8])
        np.testing.assert_allclose(K @ (y + N[:, 0] * 1e6), K @ y, atol=1e-9)
        np.testing.assert_allclose(K @ H, np.eye(2), atol=1e-11)
        np.testing.assert_allclose(K @ N, 0.0, atol=1e-11)

    def test_full_row_rank_contrast(self):
        N = np.array([[1., 0.], [1., 0.], [0., 1.], [0., 1.]])
        C = contrast_basis(N)
        self.assertEqual(C.shape, (2, 4))
        np.testing.assert_allclose(C @ N, 0.0, atol=1e-12)
        np.testing.assert_allclose(C @ C.T, np.eye(2), atol=1e-12)

    def test_contrast_and_raw_gls_equivalence(self):
        rng = np.random.default_rng(72)
        H = rng.normal(size=(10, 3))
        N = rng.normal(size=(10, 2))
        Z = rng.normal(size=(10, 10))
        cov = Z @ Z.T + np.eye(10)
        K1 = covariance_aware_gls(H, cov, N)
        K2 = contrast_gls(H, cov, N)
        np.testing.assert_allclose(K1, K2, atol=2e-11)

    def test_approximate_loading_leak_is_not_annihilated(self):
        H = np.array([[1.], [-1.]])
        N = np.ones((2, 1))
        K = covariance_aware_gls(H, np.eye(2), N)
        w, v, eta = 0.7, 200.0, 0.01
        y = H[:, 0] * w + np.array([1., 1. + eta]) * v
        self.assertAlmostEqual(float((K @ y)[0] - w), -eta * v / 2, places=10)

    def test_unidentifiable_full_target_rejected(self):
        H = np.eye(2)
        N = np.array([[1.], [0.]])
        with self.assertRaisesRegex(ValueError, "not identifiable"):
            solve_robust_linear(H, np.eye(2), N)

    def test_identifiable_partial_target(self):
        H = np.eye(2)
        N = np.array([[1.], [0.]])
        target = np.array([[0., 1.]])
        out = solve_robust_linear(H, np.eye(2), N, target=target)
        np.testing.assert_allclose(out.K, target, atol=1e-12)

    def test_small_loading_does_not_remove_unbounded_nuisance(self):
        H = np.eye(2)
        N = np.array([[1e-12], [0.]])
        with self.assertRaisesRegex(ValueError, "not identifiable"):
            solve_robust_linear(H, np.eye(2), N)
        with self.assertRaisesRegex(ValueError, "not identifiable"):
            solve_robust_linear(H, np.eye(2), N, target=np.array([[1e-12, 0.]]))

    def test_small_signal_scale_preserves_constraint_and_risk(self):
        H = np.array([[1.], [2.]])
        covariance, B = np.eye(2), np.ones((2, 1))
        standard = solve_robust_linear(H, covariance, B=B)
        small = solve_robust_linear(H * 1e-12, covariance, B=B)
        np.testing.assert_allclose(small.K * 1e-12, standard.K, rtol=1e-12, atol=1e-12)
        np.testing.assert_allclose(small.K @ (H * 1e-12), [[1.]], atol=1e-12)
        self.assertAlmostEqual(small.primal_objective * 1e-24, standard.primal_objective, places=12)
        self.assertTrue(small.feasible)
        self.assertTrue(small.converged)

    def test_small_signal_column_survives_unit_nuisance_basis(self):
        H = np.array([[1e-12], [2e-12], [0.]])
        N = np.array([[0.], [0.], [1.]])
        out = solve_robust_linear(H, np.eye(3), N)
        np.testing.assert_allclose(out.K @ H, [[1.]], atol=1e-12)
        self.assertLess(abs(out.K[0, 2]), 1e-8)
        self.assertTrue(out.feasible)

    def test_zero_gap_cannot_certify_infeasible_solution(self):
        # Simulate numerical constraint failure in the inner linear solve.
        # The compressed objective alone would misleadingly have gap zero.
        with patch("slam_reliability.c_correction._blue", return_value=np.zeros((1, 2))):
            out = solve_robust_linear(np.ones((2, 1)), np.eye(2))
        self.assertEqual(out.gap, 0.)
        self.assertEqual(out.signal_residual, 1.)
        self.assertFalse(out.feasible)
        self.assertFalse(out.converged)

    def test_nuisance_union_does_not_rule_out_nonlinear_identification(self):
        w = 2.7
        for i in range(3):
            for v in [-1e9, -5., 0., 9., 1e9]:
                d = np.ones(3) * w
                d[i] += v
                self.assertAlmostEqual(float(np.median(d)), w)
        self.assertFalse(identifiability_diagnostics(np.ones((3, 1)), np.eye(3))["target_identifiable"])

    def test_unbiased_linear_is_not_global_bounded_minimax(self):
        risks = {k: (k - 1.0) ** 2 + k ** 2 for k in [1., 0.5]}
        self.assertEqual(risks[1.], 1.)
        self.assertEqual(risks[0.5], 0.5)

    def test_observation_improvement_can_hurt_pose(self):
        G = np.array([0.5, 0.5])
        e0, e1 = np.array([1., -1.]), np.array([0., -1.])
        self.assertLess(np.mean(e1 ** 2), np.mean(e0 ** 2))
        self.assertGreater((G @ e1) ** 2, (G @ e0) ** 2)

    def test_label_dependent_selection_changes_fixed_weight_risk(self):
        rng = np.random.default_rng(121)
        error = rng.normal(size=(250000, 2))
        actual = float(np.mean(np.max(error ** 2, axis=1)))
        self.assertAlmostEqual(actual, 1 + 2 / np.pi, delta=0.02)
        self.assertGreater(actual, 1.5)

    def test_scalar_solver_matches_analytic_minimax(self):
        H = np.ones((2, 1))
        B = np.array([[1.], [0.]])
        out = solve_robust_linear(H, np.diag([0.01, 0.25]), B=B, radius=1.0)
        t = scalar_fusion_weight(0.01, 0.25, 0., 1., 0.)
        self.assertAlmostEqual(t, 101 / 126, places=12)
        np.testing.assert_allclose(out.K, [[1 - t, t]], atol=1e-10)
        self.assertAlmostEqual(out.primal_objective, 0.20039682539682538, places=10)
        self.assertLess(out.gap, 1e-10)

    def test_ellipsoid_encloses_correlated_bounded_components(self):
        rng = np.random.default_rng(10)
        D1, D2 = rng.normal(size=(5, 2)), rng.normal(size=(5, 3))
        rho, alpha = np.array([0.3, 0.7]), np.array([0.4, 0.6])
        B = bounded_error_ellipsoid([D1, D2], rho, alpha)
        u1 = rng.normal(size=2); u1 *= rho[0] / np.linalg.norm(u1)
        u2 = rng.normal(size=3); u2 *= rho[1] / np.linalg.norm(u2)
        z = np.r_[np.sqrt(alpha[0]) * u1 / rho[0], np.sqrt(alpha[1]) * u2 / rho[1]]
        self.assertLessEqual(np.linalg.norm(z), 1 + 1e-12)
        np.testing.assert_allclose(B @ z, D1 @ u1 + D2 @ u2, atol=1e-12)

    def test_row_permutation_preserves_estimate(self):
        rng = np.random.default_rng(8)
        H, N, B = rng.normal(size=(8, 2)), np.ones((8, 1)), rng.normal(size=(8, 2))
        cov = np.diag(np.linspace(0.2, 0.8, 8))
        out1 = solve_robust_linear(H, cov, N, B, radius=0.3, max_iter=500)
        perm = rng.permutation(8)
        out2 = solve_robust_linear(H[perm], cov[np.ix_(perm, perm)], N[perm], B[perm], radius=0.3, max_iter=500)
        y = rng.normal(size=8)
        np.testing.assert_allclose(out1.K @ y, out2.K @ y[perm], atol=2e-6)
        self.assertLess(out1.signal_residual, 1e-9)
        self.assertLess(out1.nuisance_residual, 1e-9)
        self.assertGreaterEqual(out1.primal_objective + 1e-12, out1.dual_objective)
        self.assertLess(out1.gap, 1e-5)

    def test_singular_covariance_requires_explicit_regularization(self):
        with self.assertRaisesRegex(ValueError, "positive definite"):
            solve_robust_linear(np.ones((2, 1)), np.zeros((2, 2)))

    def test_covariance_parameter_validation(self):
        with self.assertRaises(ValueError):
            scalar_fusion_weight(1., 1., 2., 0., 0.)


if __name__ == "__main__":
    unittest.main()
