"""General airfoil parameters panel: chord length, trailing-edge thickness, thickening action."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QGroupBox,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QWidget,
)

from gui import config


class AirfoilSettingsWidget(QGroupBox):
    """Allows editing chord length and trailing-edge thickening."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Airfoil Parameters", parent)

        # Inputs
        self.chord_length_input = QLineEdit(str(config.DEFAULT_CHORD_LENGTH_MM))
        self.chord_length_input.setFixedWidth(80)

        self.te_thickness_input = QLineEdit(str(config.DEFAULT_TE_THICKNESS_MM))
        self.te_thickness_input.setFixedWidth(80)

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

        # TE thickness row with Apply and Reset buttons
        te_row = QHBoxLayout()
        te_row.addWidget(QLabel("TE Thickness (mm):"))
        te_row.addWidget(self.te_thickness_input)
        te_row.addWidget(self.apply_button)
        te_row.addWidget(self.reset_button)
        te_row.addStretch(1)
        layout.addLayout(te_row)

        self.setLayout(layout)