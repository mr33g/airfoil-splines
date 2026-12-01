"""General airfoil parameters panel: chord length, trailing-edge thickness, and fit balance."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from gui import config


def format_fit_bias_label(percent: int) -> str:
    """Format slider percentage in [-100, 100] as a human-readable fit balance label."""
    pct = max(-100, min(100, int(percent)))
    if pct < 0:
        return f"Smooth ({pct}%)"
    if pct > 0:
        return f"Accurate (+{pct}%)"
    return "Auto (0%)"


class AirfoilSettingsWidget(QGroupBox):
    """Allows editing chord length, trailing-edge thickening, and fit balance."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Airfoil Parameters", parent)

        default_bias = max(-100, min(100, int(config.DEFAULT_FIT_BIAS_PERCENT)))

        # Inputs
        self.chord_length_input = QLineEdit(str(config.DEFAULT_CHORD_LENGTH_MM))
        self.chord_length_input.setFixedWidth(80)

        self.te_thickness_input = QLineEdit(str(config.DEFAULT_TE_THICKNESS_MM))
        self.te_thickness_input.setFixedWidth(80)

        self.fit_bias_slider = QSlider(Qt.Orientation.Horizontal)
        self.fit_bias_slider.setRange(-100, 100)
        self.fit_bias_slider.setSingleStep(5)
        self.fit_bias_slider.setPageStep(10)
        self.fit_bias_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.fit_bias_slider.setTickInterval(50)
        self.fit_bias_slider.setValue(default_bias)
        self.fit_bias_slider.setToolTip(
            "Adjust tradeoff between smoother curvature combs (-100%) and tighter "
            "coordinate tracking (+100%) around Auto (0%). Click Apply to refit."
        )
        self.fit_bias_label = QLabel(format_fit_bias_label(default_bias))

        # Action buttons
        self.apply_button = QPushButton("Apply")
        self.reset_button = QPushButton("Reset")
        self.reset_button.setToolTip(
            "Restore original trailing-edge thickness scaled to the current chord length."
        )

        # Layout
        layout = QVBoxLayout()

        # Chord length row
        chord_row = QHBoxLayout()
        chord_row.addWidget(QLabel("Chord Length (mm):"))
        chord_row.addWidget(self.chord_length_input)
        chord_row.addStretch(1)
        layout.addLayout(chord_row)

        # TE thickness row with Reset button
        te_row = QHBoxLayout()
        te_row.addWidget(QLabel("TE Thickness (mm):"))
        te_row.addWidget(self.te_thickness_input)
        te_row.addWidget(self.reset_button)
        te_row.addStretch(1)
        layout.addLayout(te_row)

        # Fit balance header row
        bias_header_row = QHBoxLayout()
        bias_header_row.addWidget(QLabel("Fit Balance:"))
        bias_header_row.addWidget(self.fit_bias_label)
        bias_header_row.addStretch(1)
        layout.addLayout(bias_header_row)

        # Fit balance continuous slider row (-100% Smooth .. +100% Accurate)
        bias_slider_row = QHBoxLayout()
        bias_slider_row.addWidget(QLabel("Smooth"))
        bias_slider_row.addWidget(self.fit_bias_slider, 1)
        bias_slider_row.addWidget(QLabel("Accurate"))
        layout.addLayout(bias_slider_row)

        # Shared Apply button row
        apply_row = QHBoxLayout()
        apply_row.addWidget(self.apply_button)
        apply_row.addStretch(1)
        layout.addLayout(apply_row)

        self.setLayout(layout)
