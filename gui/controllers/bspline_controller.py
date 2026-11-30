"""Translate desktop actions into isolated airfoil-splines-core session operations."""
from copy import deepcopy
from PySide6.QtCore import QObject
from gui.fit_session import FitSession
from gui.workers.bspline_worker import BSplineWorker


class BSplineController(QObject):
    def __init__(self, processor, window):
        super().__init__(window)
        self.processor = processor
        self.window = window
        self.session = FitSession()
        self._current_worker = None
        self._sync_model()

    @property
    def bspline_processor(self):
        return self.session.model

    @property
    def busy(self):
        return self._current_worker is not None

    def _sync_model(self):
        self.window.bspline_processor = self.session.model
        self.processor.display_te_thickness = self.session.te_thickness

    def reset(self):
        self.session = FitSession()
        self.processor.error_metrics = {}
        self._sync_model()

    def fit_bspline(self):
        if not self.processor.error_reference_available:
            self.window.status_log.append("Fitting requires original DAT reference points.")
            return False
        source = self.processor.source
        return self._start("Fitting B-spline", lambda session: session.fit(source))

    def apply_te_thickening(self, te_thickness_percent):
        source = self.processor.source
        return self._start("Applying TE thickness", lambda session: session.thicken(source, te_thickness_percent / 100.0))

    def remove_te_thickening(self):
        source = self.processor.source
        return self._start("Removing TE thickness", lambda session: session.thicken(source, None))

    def _start(self, label, operation):
        if self.busy:
            self.window.status_log.append("A fitting operation is already running.")
            return False
        if self.processor.upper_data is None:
            self.window.status_log.append("Load airfoil data first.")
            return False
        self._current_worker = BSplineWorker(deepcopy(self.session), operation, self)
        self._current_worker.finished.connect(self._on_finished)
        self.window.status_log.start_spinner(label)
        self._set_buttons_enabled(False)
        self._current_worker.start()
        return True

    def _on_finished(self):
        worker = self._current_worker
        self._current_worker = None
        self.window.status_log.stop_spinner()
        self.window.status_log.append(worker.message)
        try:
            if worker.success:
                self.session = worker.session
                self._sync_model()
                self._update_final_error_metrics()
                self._update_plot_with_bsplines()
                if self.session.te_thickness is None:
                    self.window.controller.ui_state_controller._calculate_initial_thickness()
        finally:
            worker.deleteLater()
            self._set_buttons_enabled(True)

    def _set_buttons_enabled(self, enabled):
        self.window.file_panel.setEnabled(enabled)
        self.window.airfoil_settings_panel.setEnabled(enabled)
        self.window.comb_panel.setEnabled(enabled)
        self.window.error_comb_panel.setEnabled(enabled)
        if enabled:
            self.window.controller.ui_state_controller.update_button_states()

    def _update_final_error_metrics(self):
        if not self.processor.error_reference_available:
            self.processor.error_metrics = {}
            return
        self.processor.error_metrics = self.session.error_metrics(self.processor.source)
        upper, lower = (self.processor.error_metrics[side] for side in ("upper", "lower"))
        self.window.status_log.append(
            f"Normal error: max {upper['max_error'] * 1e6:.1f} / {lower['max_error'] * 1e6:.1f} ppm "
            f"({upper['max_error'] * 100:.4f} / {lower['max_error'] * 100:.4f} % chord); "
            f"RMS {upper['rms'] * 1e6:.1f} / {lower['rms'] * 1e6:.1f} ppm (upper/lower)."
        )

    def _update_plot_with_bsplines(self):
        comb = self.window.comb_panel
        comb_data = self.bspline_processor.calculate_curvature_comb_data(
            num_points_per_segment=comb.comb_density_slider.value(),
            scale_factor=comb.comb_scale_slider.value() / 1000.0,
        )
        error_comb = self.window.error_comb_panel
        self.processor.emit_plot_update(
            bspline_processor=self.bspline_processor,
            comb_bspline=comb_data,
            error_comb_scale=error_comb.comb_scale_slider.value(),
        )
