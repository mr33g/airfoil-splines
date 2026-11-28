import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
import ezdxf
import numpy as np
from PySide6.QtWidgets import QApplication, QFileDialog
from airfoil_splines_core import export_bspline_to_bsp, load_bspline_from_bsp
from airfoil_splines_core.data_loader import export_airfoil_to_selig_format, load_airfoil_data
from gui.main_window import MainWindow
from gui.controllers import MainController
from gui.widgets.spline_export_dialog import SplineExportDialog
from test_fit_session import source_data


class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name)
        source = source_data()
        self.dat = self.path / "profile.dat"
        export_airfoil_to_selig_format(source.upper_data, source.lower_data, "Test foil", self.dat)
        self.window = MainWindow()
        self.controller = MainController(self.window)
        self.fit = self.controller.bspline_controller
        self.load(self.dat)

    def tearDown(self):
        self.wait()
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()
        self.temp.cleanup()

    def load(self, path):
        with patch.object(QFileDialog, 'getOpenFileName', return_value=(str(path), '')):
            self.controller.file_controller.load_airfoil_file()

    def wait(self):
        deadline = time.monotonic() + 60
        while self.fit.busy and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(.005)
        self.assertFalse(self.fit.busy, "Worker did not finish")
        self.app.processEvents()

    def fitted(self):
        self.window.optimizer_panel.fit_bspline_button.click()
        self.wait()
        self.assertTrue(self.fit.bspline_processor.is_fitted())

    def test_load_fit_reset_and_one_surface_insertion(self):
        self.assertIsNotNone(self.controller.processor.upper_data)
        self.assertEqual(self.window.optimizer_panel.initial_cp_spin.value(), 8)
        self.assertEqual(self.window.optimizer_panel.smoothness_penalty_slider.value(), 7)
        self.assertEqual(self.window.optimizer_panel.smoothness_penalty_spin.value(), 7)
        self.assertAlmostEqual(self.window.optimizer_panel.smoothness_penalty_value(), 0.0007)
        self.fitted()
        model = self.fit.bspline_processor
        self.assertIsNotNone(self.controller.processor._last_plot_data['comb_bspline'])
        self.window.optimizer_panel.initial_cp_spin.setValue(8)
        self.assertIs(self.fit.bspline_processor, model)
        self.assertFalse(self.fit.busy)
        self.window.optimizer_panel.upper_insert_btn.click()
        self.wait()
        self.assertEqual(self.fit.bspline_processor.num_cp_upper, model.num_cp_upper + 1)
        self.assertEqual(self.fit.bspline_processor.num_cp_lower, model.num_cp_lower)
        self.window.optimizer_panel.fit_bspline_button.click()
        self.wait()
        self.assertEqual(self.fit.bspline_processor.num_cp_upper, 8)
        self.assertEqual(self.fit.bspline_processor.num_cp_lower, 8)
        self.load(self.dat)
        self.assertFalse(self.fit.bspline_processor.is_fitted())
        self.assertFalse(self.window.file_panel.export_bsp_button.isEnabled())

    def test_loft_compatible_exports_are_derived_without_changing_fit(self):
        self.assertFalse(hasattr(self.window.optimizer_panel, 'add_second_stage_button'))
        self.fitted()
        model = self.fit.bspline_processor
        upper = model.upper_control_points.copy()
        fc = self.controller.file_controller

        bsp = self.path / 'loft-compatible.bsp'
        with patch.object(fc, '_choose_spline_export', return_value=(str(bsp), True)):
            fc.export_bsp_file()
        data = load_bspline_from_bsp(bsp)
        self.assertEqual(data.upper_degree, 4)
        self.assertEqual(data.lower_degree, 4)
        self.assertEqual(len(data.upper_control_points), 35)
        self.assertEqual(len(data.lower_control_points), 35)

        dxf = self.path / 'loft-compatible.dxf'
        with patch.object(fc, '_choose_spline_export', return_value=(str(dxf), True)):
            fc.export_dxf()
        self.assertTrue(dxf.is_file())
        splines = list(ezdxf.readfile(dxf).modelspace().query('SPLINE'))
        self.assertEqual(len(splines), 2)
        self.assertTrue(all(spline.dxf.degree == 4 for spline in splines))
        self.assertTrue(all(len(spline.control_points) == 35 for spline in splines))

        np.testing.assert_array_equal(model.upper_control_points, upper)
        self.assertIs(self.fit.bspline_processor, model)
        self.assertNotIn('second_stage_max_error', self.controller.processor._last_plot_data)

        dialog = SplineExportDialog(self.window, 'Export', 'airfoil.bsp', 'BSP Files (*.bsp)')
        self.assertEqual(
            dialog.loft_compatible_checkbox.text(),
            'Export loft-compatible splines',
        )
        self.assertFalse(dialog.export_loft_compatible)
        self.assertIn('degree-4, 35-point', dialog.loft_compatible_checkbox.toolTip())
        dialog.close()

    def test_smoothing_slider_uses_human_friendly_linear_scale(self):
        opt = self.window.optimizer_panel
        for ui_value, weight in ((0, 0.0), (1, 0.0001), (7, 0.0007),
                                 (100, 0.01)):
            with self.subTest(ui_value=ui_value):
                opt.smoothness_penalty_slider.setValue(ui_value)
                self.assertEqual(opt.smoothness_penalty_spin.value(), ui_value)
                self.assertAlmostEqual(opt.smoothness_penalty_value(), weight)

    def test_thickness_controls_and_worker_isolation(self):
        self.fitted()
        model = self.fit.bspline_processor
        panel = self.window.airfoil_settings_panel
        panel.chord_length_input.setText('100')
        panel.te_thickness_input.setText('1')
        panel.toggle_thickening_button.click()
        self.assertTrue(self.fit.busy)
        self.assertIs(self.fit.bspline_processor, model)
        self.assertFalse(self.window.file_panel.isEnabled())
        self.wait()
        self.assertAlmostEqual(self.fit.bspline_processor.upper_curve(1)[1] - self.fit.bspline_processor.lower_curve(1)[1], .01)
        self.assertEqual(panel.toggle_thickening_button.text(), 'Remove')
        panel.toggle_thickening_button.click()
        self.wait()
        self.assertIsNone(self.fit.session.te_thickness)
        self.assertEqual(panel.toggle_thickening_button.text(), 'Apply')

    def test_exports_and_bsp_import_with_and_without_reference(self):
        self.fitted()
        fc = self.controller.file_controller
        for suffix, export in [('bsp', fc.export_bsp_file), ('dxf', fc.export_dxf)]:
            target = self.path / ('export.' + suffix)
            with patch.object(fc, '_choose_spline_export', return_value=(str(target), False)):
                export()
            self.assertTrue(target.is_file(), suffix)
        target = self.path / 'export.dat'
        with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(target), '')):
            fc.export_dat_file()
        self.assertTrue(target.is_file(), 'dat')
        bsp = self.path / 'export.bsp'
        data = load_bspline_from_bsp(bsp)
        np.testing.assert_allclose(data.upper_control_points, self.fit.bspline_processor.upper_control_points)
        self.load(bsp)
        self.assertTrue(self.controller.processor.error_reference_available)
        self.assertIn('upper', self.controller.processor.error_metrics)
        (self.path / 'export.dat').unlink()
        self.load(bsp)
        self.assertFalse(self.controller.processor.error_reference_available)
        self.assertEqual(self.controller.processor.error_metrics, {})
        self.assertTrue(self.fit.bspline_processor.is_fitted())
        self.fit.insert_knot('lower')
        self.wait()
        self.assertEqual(self.fit.bspline_processor.num_cp_lower, len(data.lower_control_points) + 1)

    def test_failed_file_load_keeps_model(self):
        self.fitted()
        previous = self.fit.bspline_processor
        invalid = self.path / 'invalid.bsp'
        invalid.write_text('{}')
        self.load(invalid)
        self.assertIs(self.fit.bspline_processor, previous)
        self.assertTrue(previous.is_fitted())

    def test_invalid_chord_and_thickness_do_not_start_worker(self):
        self.fitted()
        panel = self.window.airfoil_settings_panel
        for chord, thickness in [('0', '1'), ('nan', '1'), ('100', '-1')]:
            panel.chord_length_input.setText(chord)
            panel.te_thickness_input.setText(thickness)
            self.controller.ui_state_controller.handle_toggle_thickening()
            self.assertFalse(self.fit.busy)

    def test_continuity_refit_preserves_knots_and_degree_change_is_applied(self):
        self.fitted()
        opt = self.window.optimizer_panel
        opt.upper_insert_btn.click()
        self.wait()
        knots = self.fit.bspline_processor.upper_knot_vector.copy()
        opt.g3_checkbox.setChecked(True)
        self.wait()
        self.assertTrue(self.fit.bspline_processor.enforce_g3)
        np.testing.assert_array_equal(self.fit.bspline_processor.upper_knot_vector, knots)
        opt.bspline_degree_spin.setValue(5)
        self.wait()
        self.assertEqual(self.fit.bspline_processor.fitted_degree, (5,5))
        opt.smoothness_penalty_slider.setValue(30)
        self.assertEqual(opt.smoothness_penalty_spin.value(), 30)
        opt.smoothness_penalty_slider.sliderReleased.emit()
        self.wait()
        self.assertAlmostEqual(self.fit.bspline_processor.smoothing_weight, 0.003)
        opt.smoothness_penalty_slider.setValue(1)
        self.assertAlmostEqual(opt.smoothness_penalty_value(), 0.0001)
        opt.smoothness_penalty_spin.setValue(100)
        self.assertEqual(opt.smoothness_penalty_slider.value(), 100)
        opt.smoothness_penalty_spin.editingFinished.emit()
        self.wait()
        self.assertAlmostEqual(self.fit.bspline_processor.smoothing_weight, 0.01)

    def test_chord_updates_applied_thickness_units(self):
        self.fitted()
        panel = self.window.airfoil_settings_panel
        panel.chord_length_input.setText('100')
        panel.te_thickness_input.setText('1')
        panel.toggle_thickening_button.click()
        self.wait()
        panel.chord_length_input.setText('200')
        panel.chord_length_input.editingFinished.emit()
        self.assertAlmostEqual(float(panel.te_thickness_input.text()), 2)
        self.assertAlmostEqual(self.fit.session.te_thickness, .01)
        payload = self.controller.processor._last_plot_data
        self.assertAlmostEqual(payload['upper_data'][-1,1] - payload['lower_data'][-1,1], .01)

    def test_failed_worker_keeps_model_and_reenables_controls(self):
        self.fitted()
        model = self.fit.bspline_processor
        def fail(session):
            raise ValueError('expected failure')
        self.fit._start('Failure test', fail)
        self.wait()
        self.assertIs(self.fit.bspline_processor, model)
        self.assertTrue(self.window.file_panel.isEnabled())
        self.assertTrue(self.window.optimizer_panel.isEnabled())


    def test_error_comb_controls_match_metrics_without_refitting(self):
        from gui.widgets.airfoil_plot_widget import KEY_ERROR_COMB, KEY_ERROR_COMB_TIPS
        self.fitted()
        model = self.fit.bspline_processor
        panel = self.window.error_comb_panel
        panel.comb_scale_slider.setValue(1)
        payload = self.controller.processor._last_plot_data
        for side, data, segments in zip(("upper", "lower"),
                (payload["upper_data"], payload["lower_data"]), payload["comb_error"]):
            segments = np.asarray(segments)
            self.assertEqual(len(segments), len(data))
            residual = self.controller.processor.error_metrics[side]["signed_residuals"]
            np.testing.assert_allclose(np.linalg.norm(segments[:, 1] - segments[:, 0], axis=1),
                                       np.abs(residual), atol=1e-14)
        self.assertFalse(hasattr(panel, "comb_density_slider"))
        panel.comb_scale_slider.setValue(250)
        self.assertIs(model, self.fit.bspline_processor)
        self.assertFalse(self.fit.busy)
        self.assertEqual(panel.comb_scale_label.text(), "250×")
        plot = self.window.plot_widget
        plot.plot_items[KEY_ERROR_COMB][0].setVisible(False)
        self.assertFalse(plot.plot_items[KEY_ERROR_COMB_TIPS][0].isVisible())
        panel.comb_scale_slider.setValue(251)
        self.assertFalse(plot.plot_items[KEY_ERROR_COMB][0].isVisible())
        self.assertFalse(plot.plot_items[KEY_ERROR_COMB_TIPS][0].isVisible())
        self.controller.processor.error_reference_available = False
        self.controller.processor.error_metrics = {}
        self.fit._update_plot_with_bsplines()
        self.assertNotIn(KEY_ERROR_COMB, plot.plot_items)
        self.assertFalse(panel.comb_scale_slider.isEnabled())


    def test_cubic_replaces_fit_and_is_dat_only(self):
        opt = self.window.optimizer_panel
        self.assertTrue(opt.fit_cubic_button.isEnabled())
        self.fitted()
        previous = self.fit.bspline_processor
        opt.fit_cubic_button.click()
        self.wait()
        self.assertTrue(self.fit.session.is_cubic)
        self.assertIsNot(self.fit.bspline_processor, previous)
        self.assertEqual(self.fit.bspline_processor.fitted_degree, (3, 3))
        self.assertFalse(opt.smoothness_penalty_spin.isEnabled())
        self.assertFalse(opt.upper_insert_btn.isEnabled())
        self.assertIn("Cubic", self.controller.processor._last_plot_data["curve_label"])
        self.assertLess(self.controller.processor.error_metrics["lower"]["max_error"], 1e-12)
        self.assertIsNotNone(self.controller.processor._last_plot_data["comb_error"])
        opt.fit_bspline_button.click()
        self.wait()
        self.assertFalse(self.fit.session.is_cubic)
        self.assertTrue(opt.smoothness_penalty_spin.isEnabled())
        bsp = self.path / "profile.bsp"
        export_bspline_to_bsp(self.fit.bspline_processor, "Test foil", bsp)
        self.load(bsp)
        self.assertTrue(self.controller.processor.error_reference_available)
        self.assertFalse(opt.fit_cubic_button.isEnabled())
        self.assertFalse(self.fit.fit_cubic())
        self.load(self.dat)
        self.assertTrue(opt.fit_cubic_button.isEnabled())
