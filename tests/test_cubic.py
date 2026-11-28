import unittest
import numpy as np
from gui.fit_session import FitSession
from test_fit_session import source_data
from airfoil_splines_core.data_loader import _build_cubic_contour_spline

class CubicTests(unittest.TestCase):
    def test_interpolates_original_points_and_shares_core_contour(self):
        source = source_data()
        upper, lower = source.error_reference_data()
        original = (upper.copy(), lower.copy())
        session = FitSession(4)
        session.fit_cubic(source)
        for curve, data, u in zip((session.model.upper_curve, session.model.lower_curve),
                                 original, session.cubic_parameters):
            np.testing.assert_allclose(curve(u), data, atol=1e-12)
        contour = np.vstack((upper[::-1], lower[1:]))
        points, s, xs, ys = _build_cubic_contour_spline(contour)
        nose = s[len(upper)-1]
        u = np.linspace(0, 1, 501)
        for curve, t in ((session.model.upper_curve, nose*(1-u)),
                         (session.model.lower_curve, nose+(s[-1]-nose)*u)):
            np.testing.assert_allclose(curve(u), np.c_[xs(t), ys(t)], atol=1e-12)
        np.testing.assert_array_equal(upper, original[0])
        np.testing.assert_array_equal(lower, original[1])
        self.assertTrue(session.is_cubic)
        self.assertIsNone(session.te_thickness)
