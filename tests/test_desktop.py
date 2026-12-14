import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PySide6.QtWidgets import QApplication

from airfoil_splines_core import load_bspline_from_bsp
from gui.controllers import MainController
from gui.main_window import MainWindow
from gui.widgets.spline_export_dialog import SplineExportDialog


def _sample_dat_text():
    beta = np.linspace(0.0, np.pi, 41)
    x = 0.5 * (1.0 - np.cos(beta))
    yt = 0.12 / 0.2 * (
        0.2969 * np.sqrt(x) - 0.1260 * x - 0.3516 * x**2 + 0.2843 * x**3 - 0.1036 * x**4
    )
    pts = np.vstack((np.column_stack((x, yt))[::-1], np.column_stack((x[1:], -yt[1:]))))
    return "Test foil\n" + "\n".join(f"{px:.8f} {py:.8f}" for px, py in pts) + "\n"


class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = MainWindow()
        self.controller = MainController(self.window)
        self.fit = self.controller.bspline_controller

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def wait(self, timeout=15.0):
        deadline = time.monotonic() + timeout
        while self.fit.busy and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.005)
        self.assertFalse(self.fit.busy)

    def load_dat(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "profile.dat"
            path.write_text(_sample_dat_text(), encoding="utf-8")
            with patch("gui.controllers.file_controller.QFileDialog.getOpenFileName", return_value=(str(path), "")):
                self.controller.file_controller.load_airfoil_file()

    def test_no_optimizer_panel_and_auto_fit_on_load(self):
        self.assertFalse(hasattr(self.window, "optimizer_panel"))
        self.assertFalse(hasattr(self.window, "fit_button"))
        self.assertFalse(hasattr(self.window, "fit_cubic_button"))
        self.load_dat()
        self.wait()
        self.assertTrue(self.fit.bspline_processor.is_fitted())
        self.assertEqual(self.fit.bspline_processor.fitted_degree, (5, 5))
        self.assertIn("Normal error:", self.window.status_log._text_edit.toPlainText())
        self.assertIsNotNone(self.controller.processor._last_plot_data["comb_error"])

        panel = self.window.airfoil_settings_panel
        self.assertEqual(panel.apply_button.text(), "Apply")
        self.assertFalse(panel.apply_button.isEnabled())
        self.assertFalse(panel.reset_button.isEnabled())

        # Thickness apply & reset
        panel.te_thickness_input.setText("0.400")
        self.assertTrue(panel.apply_button.isEnabled())
        self.assertTrue(panel.reset_button.isEnabled())
        panel.apply_button.click()
        self.wait()
        self.assertEqual(panel.apply_button.text(), "Apply")
        self.assertFalse(panel.apply_button.isEnabled())
        self.assertTrue(panel.reset_button.isEnabled())
        self.assertAlmostEqual(self.fit.session.te_thickness, 0.400 / 200.0)

        # Changing only chord scales thickness and enables Apply without refitting
        panel.chord_length_input.setText("400")
        self.assertEqual(panel.te_thickness_input.text(), "0.800")
        self.assertTrue(panel.apply_button.isEnabled())
        panel.apply_button.click()
        self.assertFalse(panel.apply_button.isEnabled())
        self.assertEqual(self.controller.ui_state_controller.applied_chord_mm, 400.0)
        self.assertAlmostEqual(self.fit.session.te_thickness, 0.400 / 200.0)

        # Changing both thickness and chord (in either order) applies both new values
        panel.te_thickness_input.setText("0.900")
        panel.chord_length_input.setText("300")
        self.assertEqual(panel.te_thickness_input.text(), "0.900")
        self.assertTrue(panel.apply_button.isEnabled())
        panel.apply_button.click()
        self.wait()
        self.assertFalse(panel.apply_button.isEnabled())
        self.assertEqual(self.controller.ui_state_controller.applied_chord_mm, 300.0)
        self.assertAlmostEqual(self.fit.session.te_thickness, 0.900 / 300.0)

        # Reset restores original thickness scaled to current chord
        orig_scaled = self.controller.ui_state_controller._source_thickness() * 300.0
        panel.reset_button.click()
        self.wait()
        self.assertIsNone(self.fit.session.te_thickness)
        self.assertEqual(panel.te_thickness_input.text(), f"{orig_scaled:.3f}")
        self.assertFalse(panel.apply_button.isEnabled())
        self.assertFalse(panel.reset_button.isEnabled())
        self.assertEqual(panel.fit_bias_slider.value(), 0)
        self.assertEqual(panel.fit_bias_label.text(), "Auto (0%)")
        self.assertFalse(hasattr(panel, "reset_bias_button"))

        # Moving Fit Balance slider updates label and enables Apply without immediate refit
        panel.fit_bias_slider.setValue(-45)
        self.assertEqual(panel.fit_bias_label.text(), "Smooth (-45%)")
        self.assertTrue(panel.apply_button.isEnabled())
        self.assertAlmostEqual(self.fit.session.fit_bias, 0.0)

        # Returning slider to applied value disables Apply again without refitting
        panel.fit_bias_slider.setValue(0)
        self.assertEqual(panel.fit_bias_label.text(), "Auto (0%)")
        self.assertFalse(panel.apply_button.isEnabled())

        # Applying a non-zero Fit Balance refits and disables Apply until changed again
        panel.fit_bias_slider.setValue(60)
        self.assertEqual(panel.fit_bias_label.text(), "Accurate (+60%)")
        self.assertTrue(panel.apply_button.isEnabled())
        panel.apply_button.click()
        self.wait()
        self.assertAlmostEqual(self.fit.session.fit_bias, 0.60)
        self.assertFalse(panel.apply_button.isEnabled())
        self.assertIn("balance +60%", self.window.status_log._text_edit.toPlainText())

    def test_bsp_export_modes_standard_loft_and_pso(self):
        self.load_dat()
        self.wait()
        with tempfile.TemporaryDirectory() as tmp:
            bsp_path = Path(tmp) / "out.bsp"
            with patch.object(self.controller.file_controller, "_choose_spline_export", return_value=(str(bsp_path), "standard")):
                self.controller.file_controller.export_bsp_file()
            self.assertTrue(bsp_path.is_file())

            loft_path = Path(tmp) / "loft.bsp"
            with patch.object(self.controller.file_controller, "_choose_spline_export", return_value=(str(loft_path), "loft")):
                self.controller.file_controller.export_bsp_file()
            self.assertTrue(loft_path.is_file())

            pso_path = Path(tmp) / "pso.bsp"
            with patch.object(self.controller.file_controller, "_choose_spline_export", return_value=(str(pso_path), "pso")):
                self.controller.file_controller.export_bsp_file()
            self.assertTrue(pso_path.is_file())
            loaded_pso = load_bspline_from_bsp(str(pso_path))
            self.assertGreaterEqual(len(loaded_pso.upper_control_points), 8)
            self.assertGreaterEqual(len(loaded_pso.lower_control_points), 8)
            self.assertLessEqual(float(np.max(np.diff(loaded_pso.upper_control_points[1:, 0]))), 0.34 + 1e-12)
            self.assertLessEqual(float(np.max(np.diff(loaded_pso.lower_control_points[1:, 0]))), 0.34 + 1e-12)
            self.assertIn("PSO-ready export (Boehm)", self.window.status_log._text_edit.toPlainText())

    def test_export_dialog_modes_are_mutually_exclusive_and_no_settings_pso_checkbox(self):
        self.assertFalse(hasattr(self.window.airfoil_settings_panel, "pso_checkbox"))

        dialog = SplineExportDialog(
            self.window, "Save BSP", "test.bsp", "BSP Files (*.bsp)", allow_pso=True
        )
        self.assertEqual(dialog.export_mode, "standard")
        assert dialog.pso_compatible_checkbox is not None
        dialog.pso_compatible_checkbox.setChecked(True)
        self.assertEqual(dialog.export_mode, "pso")
        self.assertFalse(dialog.loft_compatible_checkbox.isChecked())

        dialog.loft_compatible_checkbox.setChecked(True)
        self.assertEqual(dialog.export_mode, "loft")
        self.assertFalse(dialog.pso_compatible_checkbox.isChecked())

        dialog.loft_compatible_checkbox.setChecked(False)
        self.assertEqual(dialog.export_mode, "standard")


if __name__ == "__main__":
    unittest.main()
