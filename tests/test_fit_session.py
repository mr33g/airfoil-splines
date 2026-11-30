import unittest
from unittest.mock import patch

import numpy as np

from airfoil_splines_core import AirfoilProcessor, convert_to_fixed_x
from airfoil_splines_core.auto_fit import nose_continuity_metrics
from gui.fit_session import FitSession, SplineModel


def source_data():
    source = AirfoilProcessor(logger_func=lambda _: None)
    x = np.linspace(0, 1, 81)
    y = 0.12 * np.sqrt(x) * (1 - x)
    source.upper_data = np.column_stack((x, y))
    source.lower_data = np.column_stack((x, -y))
    source.upper_display_reference_data = source.upper_data.copy()
    source.lower_display_reference_data = source.lower_data.copy()
    return source


class FitSessionTests(unittest.TestCase):
    def setUp(self):
        self.source = source_data()
        self.session = FitSession()
        self.session.fit(self.source)

    def test_auto_fit_produces_deg5_g3_model_and_normal_metrics(self):
        self.assertIs(type(self.session.model), SplineModel)
        self.assertTrue(self.session.model.is_fitted())
        self.assertEqual(self.session.model.fitted_degree, (5, 5))
        nose = nose_continuity_metrics((self.session.model.upper_curve, self.session.model.lower_curve))
        self.assertLess(nose["relative_g2_mismatch"], 1e-10)
        self.assertLess(nose["relative_g3_mismatch"], 1e-9)

        metrics = self.session.error_metrics(self.source)
        self.assertIn("parameters", metrics["upper"])
        self.assertLess(metrics["upper"]["max_error"], 1e-4)
        self.assertLess(metrics["lower"]["max_error"], 1e-4)

        fixed = convert_to_fixed_x(self.session.model.upper_curve, self.session.model.lower_curve)
        self.assertLess(fixed.max_error_over_chord, 1e-4)

    def test_thickening_retains_source_and_removes_cleanly(self):
        original = self.source.upper_data.copy()
        self.session.thicken(self.source, 0.01)
        model = self.session.model
        self.assertAlmostEqual(model.upper_curve(1)[1] - model.lower_curve(1)[1], 0.01, places=5)
        np.testing.assert_array_equal(self.source.upper_data, original)
        self.session.thicken(self.source, None)
        self.assertAlmostEqual(self.session.model.upper_curve(1)[1] - self.session.model.lower_curve(1)[1], 0.0, places=5)

    def test_failed_fit_and_thickness_preserve_previous_model(self):
        model = self.session.model
        with patch("gui.fit_session.auto_fit_airfoil", side_effect=ValueError("failure")):
            with self.assertRaises(ValueError):
                self.session.fit(self.source)
            self.assertIs(self.session.model, model)
            with self.assertRaises(ValueError):
                self.session.thicken(self.source, 0.01)
        self.assertIsNone(self.session.te_thickness)
        self.assertIs(self.session.model, model)

    def test_invalid_thickness(self):
        for thickness in (-1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                self.session.thicken(self.source, thickness)
