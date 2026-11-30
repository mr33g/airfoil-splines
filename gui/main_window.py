"""Main window layout for the Airfoil Splines GUI."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
)
from PySide6.QtCore import Qt

from gui.widgets import (
    FileControlPanel,
    AirfoilSettingsWidget,
    CombPanelWidget,
    ErrorCombPanelWidget,
    StatusLogWidget,
    AirfoilPlotWidget,
)


__all__ = ["MainWindow"]


class MainWindow(QMainWindow):
    """Top-level window that arranges all GUI widgets."""

    def __init__(self) -> None:
        super().__init__()

        self.setWindowTitle("Airfoil Splines")
        self.resize(1200, 800)

        central = QWidget()
        self.setCentralWidget(central)

        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)

        control_layout = QVBoxLayout()
        control_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self.file_panel = FileControlPanel(self)
        self.airfoil_settings_panel = AirfoilSettingsWidget(self)
        self.comb_panel = CombPanelWidget(self)
        self.error_comb_panel = ErrorCombPanelWidget(self)
        self.status_log = StatusLogWidget(self)

        control_layout.addWidget(self.file_panel)
        control_layout.addWidget(self.airfoil_settings_panel)
        control_layout.addWidget(self.comb_panel)
        control_layout.addWidget(self.error_comb_panel)
        control_layout.addWidget(self.status_log, 1)

        main_layout.addLayout(control_layout, 1)

        plot_layout = QVBoxLayout()
        self.plot_widget = AirfoilPlotWidget(self)
        plot_layout.addWidget(self.plot_widget)

        main_layout.addLayout(plot_layout, 3)

    def closeEvent(self, event):
        controller = getattr(self, "bspline_controller", None)
        if controller is not None and controller.busy:
            self.status_log.append("Please wait for the fitting operation before closing.")
            event.ignore()
        else:
            super().closeEvent(event)
