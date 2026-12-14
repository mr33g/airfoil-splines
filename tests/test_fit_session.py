import unittest
from unittest.mock import patch

import numpy as np

from airfoil_splines_core import AirfoilProcessor, convert_to_fixed_x
from airfoil_splines_core.auto_fit import nose_continuity_metrics
from gui.fit_session import (
    FitSession,
    SplineModel,
    auto_fit_config_for_bias,
    default_auto_fit_config,
)


def source_data():
    source = AirfoilProcessor(logger_func=lambda _: None)
    x = np.linspace(0, 1, 81)
    y = 0.12 * np.sqrt(x) * (1 - x)
    source.upper_data = np.column_stack((x, y))
    source.lower_data = np.column_stack((x, -y))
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

    def test_session_fits_without_pso_config_and_converts_post_fit(self):
        from airfoil_splines_core import auto_fit_airfoil, convert_for_pso

        with patch("gui.fit_session.auto_fit_airfoil", wraps=auto_fit_airfoil) as fit:
            self.session.apply_parameters(self.source, te_thickness=None, fit_bias=0.5)
            self.assertEqual(fit.call_args.args[2], auto_fit_config_for_bias(0.5))
        pso = convert_for_pso(self.session.model.upper_curve, self.session.model.lower_curve)
        self.assertGreaterEqual(pso.poles[0], 8)
        self.assertGreaterEqual(pso.poles[1], 8)
        self.assertLessEqual(pso.max_pole_spans[0], 0.34 + 1e-12)
        self.assertLessEqual(pso.max_pole_spans[1], 0.34 + 1e-12)
        self.assertLess(pso.max_error_over_chord, 1e-14)

    def test_fit_bias_scaling_and_session_apply_parameters(self):
        base = default_auto_fit_config()
        self.assertEqual(auto_fit_config_for_bias(0.0, base), base)

        smooth = auto_fit_config_for_bias(-1.0, base)
        accurate = auto_fit_config_for_bias(1.0, base)
        self.assertGreater(smooth.target_max_ppm, base.target_max_ppm)
        self.assertLess(accurate.target_max_ppm, base.target_max_ppm)
        self.assertEqual(smooth.max_poles, base.max_poles)
        self.assertEqual(accurate.max_poles, base.max_poles)
        self.assertEqual(smooth.min_spacing_fraction, base.min_spacing_fraction)
        self.assertEqual(accurate.min_spacing_fraction, base.min_spacing_fraction)
        self.assertLess(smooth.max_fwd_slope_rebound, base.max_fwd_slope_rebound)
        self.assertGreater(accurate.max_fwd_slope_rebound, base.max_fwd_slope_rebound)
        self.assertLess(smooth.aft_turn_prominence, base.aft_turn_prominence)
        self.assertGreater(accurate.aft_turn_prominence, base.aft_turn_prominence)

        msg = self.session.apply_parameters(self.source, te_thickness=0.005, fit_bias=0.5)
        self.assertIn("balance +50%", msg)
        self.assertAlmostEqual(self.session.te_thickness, 0.005)
        self.assertAlmostEqual(self.session.fit_bias, 0.5)

        model = self.session.model
        with patch("gui.fit_session.auto_fit_airfoil", side_effect=ValueError("failure")):
            with self.assertRaises(ValueError):
                self.session.apply_parameters(self.source, te_thickness=0.01, fit_bias=-0.5)
        self.assertAlmostEqual(self.session.te_thickness, 0.005)
        self.assertAlmostEqual(self.session.fit_bias, 0.5)
        self.assertIs(self.session.model, model)


class DesktopConfigTests(unittest.TestCase):
    KEPT_AUTO_FIT_KEYS = (
        "AUTO_FIT_DEGREE",
        "AUTO_FIT_CONTINUITY",
        "AUTO_FIT_TARGET_MAX_PPM",
        "AUTO_FIT_TARGET_RMS_PPM",
        "AUTO_FIT_MAX_POLES",
        "AUTO_FIT_ALLOW_ASYMMETRIC",
    )
    REMOVED_AUTO_FIT_KEYS = (
        "AUTO_FIT_MIN_SPACING_FRACTION",
        "AUTO_FIT_NOISE_MAX_MULTIPLIER",
        "AUTO_FIT_NOISE_RMS_MULTIPLIER",
        "AUTO_FIT_MIN_RELATIVE_IMPROVEMENT",
        "AUTO_FIT_AFT_TURN_PROMINENCE",
        "AUTO_FIT_MAX_TV_JUMP_RATIO",
        "AUTO_FIT_MAX_TV_JUMP_WITH_TURNS_RATIO",
        "AUTO_FIT_MAX_EXTRA_TURNS_TV_RATIO",
        "AUTO_FIT_GUARD_MIN_RMS_DROP",
        "AUTO_FIT_MAX_TE_CURVATURE_JUMP",
        "AUTO_FIT_GUARD_MAX_REF_MULTIPLIER",
        "AUTO_FIT_FWD_X_MIN",
        "AUTO_FIT_FWD_X_MAX",
        "AUTO_FIT_MAX_FWD_ASINH_EXCESS_TV",
        "AUTO_FIT_FWD_ASINH_MIN_JUMP",
        "AUTO_FIT_AUTO_SEARCH",
    )

    @staticmethod
    def _config_defaults_copy():
        from gui import config as gui_config

        return {
            name: getattr(gui_config, name)
            for name in dir(gui_config)
            if name.isupper()
        }

    def test_shipped_json_configs_keep_only_safe_auto_fit_keys(self):
        import json
        from pathlib import Path
        from gui import config as gui_config

        root = Path(__file__).resolve().parents[1]
        for rel in ("setup/default-config.json", "airfoil_splines.config.json"):
            with self.subTest(config=rel):
                payload = json.loads((root / rel).read_text(encoding="utf-8-sig"))
                self.assertIsInstance(payload, dict)
                for key in self.KEPT_AUTO_FIT_KEYS:
                    self.assertIn(key, payload)
                for key in self.REMOVED_AUTO_FIT_KEYS:
                    self.assertNotIn(key, payload)
                    self.assertFalse(hasattr(gui_config, key))
                for key in payload:
                    self.assertTrue(hasattr(gui_config, key), key)

    def test_valid_auto_fit_overrides_apply_and_build_auto_fit_config(self):
        import json
        import tempfile
        from pathlib import Path
        from airfoil_splines_core import AutoFitConfig
        from gui import config as gui_config

        target = self._config_defaults_copy()
        overrides = {
            "AUTO_FIT_DEGREE": 4,
            "AUTO_FIT_CONTINUITY": 2,
            "AUTO_FIT_TARGET_MAX_PPM": 80.0,
            "AUTO_FIT_TARGET_RMS_PPM": 20.0,
            "AUTO_FIT_MAX_POLES": 14,
            "AUTO_FIT_ALLOW_ASYMMETRIC": False,
        }
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            cfg_path.write_text(json.dumps(overrides), encoding="utf-8")
            gui_config._apply_overrides_from_path(cfg_path, target)

        for key, value in overrides.items():
            self.assertEqual(target[key], value)
        cfg = AutoFitConfig(
            degree=target["AUTO_FIT_DEGREE"],
            continuity=target["AUTO_FIT_CONTINUITY"],
            target_max_ppm=target["AUTO_FIT_TARGET_MAX_PPM"],
            target_rms_ppm=target["AUTO_FIT_TARGET_RMS_PPM"],
            max_poles=target["AUTO_FIT_MAX_POLES"],
            allow_asymmetric=target["AUTO_FIT_ALLOW_ASYMMETRIC"],
        )
        self.assertEqual(cfg.degree, 4)
        self.assertEqual(cfg.continuity, 2)
        self.assertEqual(cfg.max_poles, 14)
        self.assertFalse(cfg.allow_asymmetric)

    def test_invalid_and_removed_overrides_are_ignored(self):
        import json
        import tempfile
        from pathlib import Path
        from gui import config as gui_config

        target = self._config_defaults_copy()
        baseline = target.copy()
        bad_overrides = {
            "AUTO_FIT_DEGREE": 2,
            "AUTO_FIT_CONTINUITY": 4,
            "AUTO_FIT_TARGET_MAX_PPM": 0,
            "AUTO_FIT_TARGET_RMS_PPM": -1,
            "AUTO_FIT_MAX_POLES": 3,
            "AUTO_FIT_AUTO_SEARCH": False,
        }
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            cfg_path.write_text(json.dumps(bad_overrides), encoding="utf-8")
            gui_config._apply_overrides_from_path(cfg_path, target)

        self.assertEqual(target, baseline)

    def test_cross_field_max_poles_is_raised_for_high_degree(self):
        import json
        import tempfile
        from pathlib import Path
        from airfoil_splines_core import AutoFitConfig
        from gui import config as gui_config

        target = self._config_defaults_copy()
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            cfg_path.write_text(
                json.dumps({"AUTO_FIT_DEGREE": 8, "AUTO_FIT_MAX_POLES": 6}),
                encoding="utf-8",
            )
            gui_config._apply_overrides_from_path(cfg_path, target)

        self.assertEqual(target["AUTO_FIT_DEGREE"], 8)
        self.assertGreaterEqual(target["AUTO_FIT_MAX_POLES"], 9)
        cfg = AutoFitConfig(
            degree=target["AUTO_FIT_DEGREE"],
            continuity=target["AUTO_FIT_CONTINUITY"],
            target_max_ppm=target["AUTO_FIT_TARGET_MAX_PPM"],
            target_rms_ppm=target["AUTO_FIT_TARGET_RMS_PPM"],
            max_poles=target["AUTO_FIT_MAX_POLES"],
            allow_asymmetric=target["AUTO_FIT_ALLOW_ASYMMETRIC"],
        )
        self.assertGreaterEqual(cfg.max_poles, cfg.degree + 1)
