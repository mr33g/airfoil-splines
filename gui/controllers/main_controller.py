"""Main controller for the Airfoil Splines GUI."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QObject

from gui.airfoil_model import AirfoilModel
from gui.main_window import MainWindow

from .file_controller import FileController
from .ui_state_controller import UIStateController
from .bspline_controller import BSplineController


class MainController(QObject):
    """Main controller that orchestrates all other controllers and handles signal routing."""

    def __init__(self, window: MainWindow):
        super().__init__(window)

        self.window = window
        window.controller = self
        self.processor = AirfoilModel()

        self.ui_state_controller = UIStateController(self.processor, self.window)
        self.file_controller = FileController(self.processor, self.window, self.ui_state_controller)
        self.bspline_controller = BSplineController(self.processor, self.window)

        self.window.bspline_controller = self.bspline_controller

        self.processor.log_message.connect(self.window.status_log.append)
        self.processor.plot_update_requested.connect(self._update_plot_from_processor)

        self._connect_signals()

        self.ui_state_controller.update_comb_labels()
        self.ui_state_controller.update_button_states()

        self.processor.log_message.emit("Application started. Load an airfoil .dat or .bsp file to begin.")

    def _connect_signals(self) -> None:
        fp = self.window.file_panel
        fp.load_button.clicked.connect(self.file_controller.load_airfoil_file)
        fp.export_dxf_button.clicked.connect(self.file_controller.export_dxf)
        fp.export_bsp_button.clicked.connect(self.file_controller.export_bsp_file)
        fp.export_dat_button.clicked.connect(self.file_controller.export_dat_file)

        airfoil = self.window.airfoil_settings_panel
        airfoil.apply_button.clicked.connect(self.ui_state_controller.handle_apply_parameters)
        airfoil.reset_button.clicked.connect(self.ui_state_controller.handle_reset_thickness)
        airfoil.te_thickness_input.textChanged.connect(self.ui_state_controller.handle_thickness_input_changed)
        airfoil.chord_length_input.textChanged.connect(self.ui_state_controller.handle_chord_input_changed)
        airfoil.fit_bias_slider.valueChanged.connect(self.ui_state_controller.handle_fit_bias_changed)

        comb = self.window.comb_panel
        comb.comb_scale_slider.valueChanged.connect(self.ui_state_controller.handle_comb_params_changed)
        comb.comb_density_slider.valueChanged.connect(self.ui_state_controller.handle_comb_params_changed)
        error_comb = self.window.error_comb_panel
        error_comb.comb_scale_slider.valueChanged.connect(self.ui_state_controller.handle_comb_params_changed)

    def _update_plot_from_processor(self, plot_data: dict[str, Any]) -> None:
        chord_length_mm = self.ui_state_controller.applied_chord_mm

        plot_data_without_chord = {k: v for k, v in plot_data.items() if k != "chord_length_mm"}
        self.window.plot_widget.plot_airfoil(
            **plot_data_without_chord,
            chord_length_mm=chord_length_mm,
        )
        self.ui_state_controller.update_button_states()
