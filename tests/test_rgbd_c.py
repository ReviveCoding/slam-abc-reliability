import unittest
import numpy as np
from experiments.run_rgbd_c import correction_features, inject_pixels, corrected_pixels, TRUE_COEFFICIENTS


class RGBDCorrectionContractTests(unittest.TestCase):
    def setUp(self):
        self.source_px = np.array([[100., 120.], [500., 300.], [300., 220.]])
        self.xyz = np.array([[-1., -0.3, 2.], [1., 0.4, 3.], [0., 0., 1.5]])
        self.target_px = np.array([[110., 123.], [505., 302.], [299., 230.]])

    def test_clean_condition_has_exact_zero_injected_bias(self):
        features = correction_features(self.source_px, self.xyz, 0.0)
        np.testing.assert_array_equal(inject_pixels(self.target_px, features), self.target_px)
        np.testing.assert_array_equal(TRUE_COEFFICIENTS[0], [0., 0.])

    def test_oracle_removes_only_injected_component(self):
        features = correction_features(self.source_px, self.xyz, 1.0)
        corrupted = inject_pixels(self.target_px, features)
        np.testing.assert_allclose(corrected_pixels(corrupted, features, TRUE_COEFFICIENTS), self.target_px, atol=1e-12)

    def test_source_descriptor_does_not_depend_on_clean_target(self):
        before = correction_features(self.source_px, self.xyz, 0.7)
        arbitrary_other_target = self.target_px + 10000.
        after = correction_features(self.source_px, self.xyz, 0.7)
        np.testing.assert_array_equal(before, after)
        self.assertFalse(np.array_equal(arbitrary_other_target, self.target_px))

    def test_nonzero_learned_intercept_can_harm_clean_condition(self):
        features = correction_features(self.source_px, self.xyz, 0.0)
        coefficients = TRUE_COEFFICIENTS.copy(); coefficients[0] = [0.5, -0.5]
        corrected = corrected_pixels(self.target_px, features, coefficients)
        self.assertAlmostEqual(float(np.mean((corrected - self.target_px)**2)), 0.25)


if __name__ == '__main__':
    unittest.main()
