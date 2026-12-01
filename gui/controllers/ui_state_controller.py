"""Enable desktop controls and translate thickness units at the UI boundary."""
import math
from gui import config


class UIStateController:
    def __init__(self, processor, window):
        self.processor = processor
        self.window = window
        self.applied_chord_mm = float(config.DEFAULT_CHORD_LENGTH_MM)
        self._te_edited_since_apply = False
        self._updating_inputs = False

    def update_comb_labels(self):
        comb = self.window.comb_panel
        comb.comb_scale_label.setText(f"{comb.comb_scale_slider.value() / 1000:.3f}")
        comb.comb_density_label.setText(str(comb.comb_density_slider.value()))
        error_comb = self.window.error_comb_panel
        error_comb.comb_scale_label.setText(f"{error_comb.comb_scale_slider.value()}×")

    def _parse_positive_chord(self) -> float | None:
        try:
            chord = float(self.window.airfoil_settings_panel.chord_length_input.text())
        except ValueError:
            return None
        return chord if math.isfinite(chord) and chord > 0 else None

    def _parse_nonneg_thickness(self) -> float | None:
        try:
            thickness = float(self.window.airfoil_settings_panel.te_thickness_input.text())
        except ValueError:
            return None
        return thickness if math.isfinite(thickness) and thickness >= 0 else None

    def _source_thickness(self) -> float:
        if self.processor.upper_data is None or self.processor.lower_data is None:
            return 0.0
        return abs(float(self.processor.upper_data[-1, 1] - self.processor.lower_data[-1, 1]))

    def _applied_te_ratio(self) -> float:
        session_te = self.window.bspline_controller.session.te_thickness
        return float(session_te) if session_te is not None else self._source_thickness()

    def _set_te_text_programmatically(self, thickness_mm: float) -> None:
        self._updating_inputs = True
        try:
            self.window.airfoil_settings_panel.te_thickness_input.setText(f"{thickness_mm:.3f}")
        finally:
            self._updating_inputs = False

    def sync_inputs_to_applied(self) -> None:
        self._te_edited_since_apply = False
        self._set_te_text_programmatically(self._applied_te_ratio() * self.applied_chord_mm)

    def on_parameters_applied(self, chord_mm: float) -> None:
        self.applied_chord_mm = float(chord_mm)
        self.sync_inputs_to_applied()

    def update_button_states(self):
        controller = self.window.bspline_controller
        fitted = controller.bspline_processor.is_fitted()
        available = not controller.busy
        fp = self.window.file_panel
        airfoil, comb = self.window.airfoil_settings_panel, self.window.comb_panel

        chord = self._parse_positive_chord()
        thickness = self._parse_nonneg_thickness()
        valid = chord is not None and thickness is not None

        if valid:
            chord_changed = abs(chord - self.applied_chord_mm) > 1e-6
            applied_te_mm = round(self._applied_te_ratio() * self.applied_chord_mm, 3)
            te_changed = abs(thickness - applied_te_mm) > 1e-6
            can_apply = chord_changed or te_changed
        else:
            can_apply = False

        ref_chord = chord if chord is not None else self.applied_chord_mm
        orig_te_mm = round(self._source_thickness() * ref_chord, 3)
        custom_applied = (
            controller.session.te_thickness is not None
            and abs(controller.session.te_thickness - self._source_thickness()) > 1e-9
        )
        input_differs_from_orig = thickness is None or abs(thickness - orig_te_mm) > 1e-6

        airfoil.apply_button.setText("Apply")
        airfoil.apply_button.setEnabled(available and fitted and can_apply)
        airfoil.reset_button.setEnabled(
            available and fitted and (custom_applied or input_differs_from_orig)
        )

        fp.load_button.setEnabled(available)
        fp.export_dxf_button.setEnabled(available and fitted)
        fp.export_bsp_button.setEnabled(available and fitted and config.ENABLE_BSP_EXPORT)
        fp.export_dat_button.setEnabled(available and fitted and config.ENABLE_DAT_EXPORT)

        comb.comb_scale_slider.setEnabled(available and fitted)
        comb.comb_density_slider.setEnabled(available and fitted)
        error_available = available and fitted and self.processor.error_reference_available
        self.window.error_comb_panel.comb_scale_slider.setEnabled(error_available)

    def handle_comb_params_changed(self):
        self.update_comb_labels()
        controller = self.window.bspline_controller
        if controller.bspline_processor.is_fitted() and not controller.busy:
            controller._update_plot_with_bsplines()

    def handle_apply_parameters(self):
        chord = self._parse_positive_chord()
        thickness = self._parse_nonneg_thickness()
        if chord is None or thickness is None:
            self.processor.log_message.emit(
                "Enter a positive chord length and a nonnegative finite TE thickness."
            )
            return

        controller = self.window.bspline_controller
        if not self._te_edited_since_apply:
            scaled_mm = self._applied_te_ratio() * chord
            self.on_parameters_applied(chord)
            if controller.bspline_processor.is_fitted() and not controller.busy:
                controller._update_plot_with_bsplines()
            self.processor.log_message.emit(
                f"Applied chord length {chord:g} mm (TE thickness {scaled_mm:.3f} mm)."
            )
            self.update_button_states()
            return

        target_te_ratio = thickness / chord
        source_te_ratio = self._source_thickness()
        applied_te_ratio = self._applied_te_ratio()

        if abs(target_te_ratio - source_te_ratio) <= 1e-9:
            if controller.session.te_thickness is None:
                self.on_parameters_applied(chord)
                if controller.bspline_processor.is_fitted() and not controller.busy:
                    controller._update_plot_with_bsplines()
                self.processor.log_message.emit(
                    f"Applied chord length {chord:g} mm (TE thickness {thickness:.3f} mm)."
                )
                self.update_button_states()
            else:
                controller.remove_te_thickening(pending_chord_mm=chord)
            return

        if abs(target_te_ratio - applied_te_ratio) <= 1e-9:
            self.on_parameters_applied(chord)
            if controller.bspline_processor.is_fitted() and not controller.busy:
                controller._update_plot_with_bsplines()
            self.processor.log_message.emit(
                f"Applied chord length {chord:g} mm (TE thickness {thickness:.3f} mm)."
            )
            self.update_button_states()
            return

        controller.apply_te_thickening(target_te_ratio * 100.0, pending_chord_mm=chord)

    def handle_reset_thickness(self):
        controller = self.window.bspline_controller
        chord = self._parse_positive_chord() or self.applied_chord_mm
        orig_mm = self._source_thickness() * chord
        self._te_edited_since_apply = False
        self._set_te_text_programmatically(orig_mm)

        if controller.session.te_thickness is not None:
            controller.remove_te_thickening(pending_chord_mm=chord)
            return

        self.update_button_states()

    def prepare_for_loaded_airfoil(self):
        chord = self._parse_positive_chord()
        if chord is not None:
            self.applied_chord_mm = chord
        else:
            self._updating_inputs = True
            try:
                self.window.airfoil_settings_panel.chord_length_input.setText(
                    f"{self.applied_chord_mm:g}"
                )
            finally:
                self._updating_inputs = False
        self.sync_inputs_to_applied()

    def reset_ui_for_new_airfoil(self):
        self.window.bspline_controller.reset()
        self.prepare_for_loaded_airfoil()
        self.processor.emit_plot_update()
        self.update_comb_labels()
        self.update_button_states()

    def handle_chord_input_changed(self):
        if self._updating_inputs:
            return
        chord = self._parse_positive_chord()
        if (
            not self._te_edited_since_apply
            and chord is not None
            and self.processor.upper_data is not None
        ):
            self._set_te_text_programmatically(self._applied_te_ratio() * chord)
        self.update_button_states()

    def handle_thickness_input_changed(self):
        if self._updating_inputs:
            return
        chord = self._parse_positive_chord() or self.applied_chord_mm
        thickness = self._parse_nonneg_thickness()
        expected_mm = round(self._applied_te_ratio() * chord, 3)
        self._te_edited_since_apply = thickness is None or abs(thickness - expected_mm) > 1e-6
        self.update_button_states()
