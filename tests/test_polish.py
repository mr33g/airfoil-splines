import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import time
import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from PySide6.QtWidgets import QApplication
from airfoil_splines_core.curvature_fit import CurvatureFitResult
from airfoil_splines_core.bspline_helper import apply_te_thickness_to_reference
from gui.fit_session import FitSession
from gui.main_window import MainWindow
from gui.controllers import MainController
from test_fit_session import source_data


class PolishTests(unittest.TestCase):
    def setUp(self):
        self.source = source_data()
        self.session = FitSession(4)
        self.session.fit(self.source, degree=4, counts=8, continuity=2, smoothing=.0007)

    def result(self, accepted):
        seed = (deepcopy(self.session.model.upper_curve), deepcopy(self.session.model.lower_curve))
        candidate = deepcopy(seed)
        candidate[0].c[3, 1] += 1e-6
        return CurvatureFitResult(seed, candidate,
            {'max_source_vertical_ppm': 200}, {'max_source_vertical_ppm': 99 if accepted else 150},
            'converged' if accepted else 'target_not_reached', accepted, True, accepted)

    def test_accepts_polish_and_updates_export_model(self):
        result = self.result(True)
        self.session.model.enforce_g3 = True
        with patch('airfoil_splines_core.curvature_fit.refine_reference', return_value=result) as refine:
            message = self.session.polish(self.source)
        self.assertIn('99.000', message)
        self.assertFalse(self.session.model.enforce_g3)
        self.assertTrue(self.session.model.enforce_g2)
        np.testing.assert_array_equal(self.session.model.upper_control_points, result.candidate[0].c)
        np.testing.assert_array_equal(refine.call_args.args[1], self.source.error_reference_data()[0])
        self.assertIs(self.session.polish_result, result)

    def test_rejected_and_exception_leave_geometry_unchanged(self):
        model = self.session.model
        with patch('airfoil_splines_core.curvature_fit.refine_reference', return_value=self.result(False)):
            self.assertIn('retained', self.session.polish(self.source))
        self.assertIs(self.session.model, model)
        with patch('airfoil_splines_core.curvature_fit.refine_reference', side_effect=ValueError('test failure')):
            with self.assertRaisesRegex(ValueError, 'test failure'):
                self.session.polish(self.source)
        self.assertIs(self.session.model, model)

    def test_thickness_reference_and_unsupported_knots(self):
        self.session.te_thickness = .002
        expected = apply_te_thickness_to_reference(*self.source.error_reference_data(), .002)
        with patch('airfoil_splines_core.curvature_fit.refine_reference', return_value=self.result(False)) as refine:
            self.session.polish(self.source)
        np.testing.assert_array_equal(refine.call_args.args[1], expected[0])
        self.session.model.upper_curve = self.session.model.upper_curve.insert_knot(.45)
        self.assertIsNotNone(self.session.polish_unavailable_reason())

    def test_real_core_quick_path_retains_current_fit(self):
        from airfoil_splines_core.curvature_fit._geometry import inverse_bisection
        curves = (self.session.model.upper_curve, self.session.model.lower_curve)
        x = np.linspace(0, 1, 81)
        data = tuple(np.column_stack((x, c(inverse_bisection(c, x))[:, 1])) for c in curves)
        model = self.session.model
        message = self.session.polish(SimpleNamespace(error_reference_data=lambda: data))
        self.assertIn('seed_within_target', message)
        self.assertIs(self.session.model, model)


class PolishDesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_button_wiring_busy_state_and_missing_reference(self):
        window = MainWindow()
        controller = MainController(window)
        fit = controller.bspline_controller
        try:
            self.assertFalse(window.optimizer_panel.polish_button.isEnabled())
            controller.processor.source = source_data()
            controller.processor.loaded_file_kind = '.dat'
            controller.processor.error_reference_available = True
            fit.session.fit(controller.processor.source, degree=4, counts=8, continuity=2, smoothing=.0007)
            fit._sync_model()
            controller.ui_state_controller.update_button_states()
            self.assertTrue(window.optimizer_panel.polish_button.isEnabled())
            before = fit.bspline_processor.upper_control_points.copy()
            with patch.object(FitSession, 'polish', return_value='Polish test retained current fit.') as polish:
                window.optimizer_panel.polish_button.click()
                self.assertTrue(fit.busy)
                self.assertFalse(window.optimizer_panel.polish_button.isEnabled())
                deadline = time.monotonic() + 10
                while fit.busy and time.monotonic() < deadline:
                    self.app.processEvents()
                    time.sleep(.005)
                self.assertFalse(fit.busy)
                polish.assert_called_once()
            np.testing.assert_array_equal(fit.bspline_processor.upper_control_points, before)
            self.assertTrue(window.optimizer_panel.polish_button.isEnabled())
            fit.session.is_cubic = True
            controller.ui_state_controller.update_button_states()
            self.assertFalse(window.optimizer_panel.polish_button.isEnabled())
            fit.session.is_cubic = False
            controller.processor.error_reference_available = False
            controller.ui_state_controller.update_button_states()
            self.assertFalse(window.optimizer_panel.polish_button.isEnabled())
            self.assertFalse(fit.polish())
        finally:
            window.close()
            window.deleteLater()
            self.app.processEvents()


if __name__ == '__main__':
    unittest.main()
