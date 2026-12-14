"""Save dialog with options that affect spline representation only."""

from __future__ import annotations

from PySide6.QtWidgets import QCheckBox, QFileDialog


class SplineExportDialog(QFileDialog):
    """A save dialog that keeps the loft-conversion choice local to export."""

    def __init__(
        self,
        parent,
        title: str,
        default_filename: str,
        name_filter: str,
        *,
        allow_pso: bool = False,
    ) -> None:
        super().__init__(parent, title, default_filename, name_filter)
        self.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        self.setFileMode(QFileDialog.FileMode.AnyFile)
        self.setOption(QFileDialog.Option.DontUseNativeDialog, True)
        self.selectFile(default_filename)

        self.loft_compatible_checkbox = QCheckBox(
            "Export loft-compatible splines", self
        )
        self.loft_compatible_checkbox.setToolTip(
            "Export a derived degree-4, 35-point spline representation with "
            "fixed control-point X positions and a shared knot vector. This "
            "improves CAD loft compatibility without changing the fitted airfoil."
        )
        layout = self.layout()
        layout.addWidget(
            self.loft_compatible_checkbox,
            layout.rowCount(),
            0,
            1,
            layout.columnCount(),
        )

        self.pso_compatible_checkbox: QCheckBox | None = None
        if allow_pso:
            self.pso_compatible_checkbox = QCheckBox(
                "Export PSO-ready splines (Boehm knot insertion)", self
            )
            self.pso_compatible_checkbox.setToolTip(
                "Insert knots via Boehm's algorithm without changing curve geometry so "
                "fixed-x PSO optimizers (e.g. Xoptfoil2) have well-spaced control points "
                "(8-12 poles, max span <= 0.34)."
            )
            layout.addWidget(
                self.pso_compatible_checkbox,
                layout.rowCount(),
                0,
                1,
                layout.columnCount(),
            )
            self.loft_compatible_checkbox.toggled.connect(
                lambda checked: checked and self.pso_compatible_checkbox.setChecked(False)
            )
            self.pso_compatible_checkbox.toggled.connect(
                lambda checked: checked and self.loft_compatible_checkbox.setChecked(False)
            )

    @property
    def export_loft_compatible(self) -> bool:
        return self.loft_compatible_checkbox.isChecked()

    @property
    def export_pso_compatible(self) -> bool:
        return bool(
            self.pso_compatible_checkbox is not None
            and self.pso_compatible_checkbox.isChecked()
        )

    @property
    def export_mode(self) -> str:
        if self.export_loft_compatible:
            return "loft"
        if self.export_pso_compatible:
            return "pso"
        return "standard"
