import unittest
import numpy as np
from scipy.interpolate import BSpline
from gui.plot_data import calculate_error_comb_data

class ErrorCombTests(unittest.TestCase):
    def test_normals_signed_lengths_and_all_points(self):
        curve = BSpline([0, 0, 1, 1], [[0, 0], [1, 1]], 1)
        t = np.linspace(0.1, 0.9, 21)
        residual = np.linspace(-.002, .002, 21)
        normal = np.array([-1., 1.]) / np.sqrt(2)
        data = np.c_[t, t] - residual[:, None] * normal[None, :]
        segments = np.asarray(calculate_error_comb_data(curve, data, residual, scale=10))
        self.assertEqual(len(segments), len(data))
        vectors = segments[:, 1] - segments[:, 0]
        np.testing.assert_allclose(segments[:, 0], np.c_[t, t], atol=1e-12)
        np.testing.assert_allclose(vectors @ np.array([1., 1.]), 0, atol=1e-14)
        np.testing.assert_allclose(vectors @ normal, -10*residual, atol=1e-14)

    def test_missing_and_mismatched_references_are_not_fabricated(self):
        curve = BSpline([0, 0, 1, 1], [[0, 0], [1, 0]], 1)
        self.assertEqual(calculate_error_comb_data(None, None, None), [])
        self.assertEqual(calculate_error_comb_data(curve, [[0, 0]], [0, 1]), [])
