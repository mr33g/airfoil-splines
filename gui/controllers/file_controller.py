"""File operations controller for the Airfoil Splines GUI.

Handles loading airfoil data files and exporting B-spline models.
"""

from __future__ import annotations

import os
import math
from typing import Any
import numpy as np

from PySide6.QtWidgets import QDialog, QFileDialog
from scipy import interpolate

from gui.airfoil_model import AirfoilModel
from gui import config
from utils.dxf_exporter import export_bspline_to_dxf
from airfoil_splines_core import (
    AirfoilProcessor,
    convert_for_pso,
    convert_to_fixed_x,
    export_bspline_to_bsp,
    load_bspline_from_bsp,
)
from airfoil_splines_core.data_loader import export_airfoil_to_selig_format
from gui.fit_session import FitSession, SplineModel
from gui.widgets.spline_export_dialog import SplineExportDialog


class _FixedXExportModel:
    """Expose a fixed-x conversion through the existing exporter contracts."""

    def __init__(self, conversion, *, is_sharp_te: bool) -> None:
        self.fitted = True
        self.fitted_degree = (conversion.degree, conversion.degree)
        self.degree = conversion.degree
        self.is_sharp_te = bool(is_sharp_te)
        self.upper_curve = conversion.upper_curve
        self.lower_curve = conversion.lower_curve
        self.upper_control_points = conversion.upper_control_points
        self.lower_control_points = conversion.lower_control_points
        self.upper_knot_vector = conversion.upper_knot_vector
        self.lower_knot_vector = conversion.lower_knot_vector

    @property
    def degree_upper(self) -> int:
        return self.degree

    @property
    def degree_lower(self) -> int:
        return self.degree


class FileController:
    """Handles file loading and export operations."""
    
    def __init__(self, processor: AirfoilModel, window: Any, ui_state_controller: Any = None):
        self.processor = processor
        self.window = window
        self.ui_state_controller = ui_state_controller

    def _get_bspline_processor(self):
        """Return the canonical B-spline processor instance."""
        bspline_controller = getattr(self.window, "bspline_controller", None)
        if bspline_controller is not None:
            bspline_proc = getattr(bspline_controller, "bspline_processor", None)
            if bspline_proc is not None:
                return bspline_proc
        return getattr(self.window, "bspline_processor", None)

    def _choose_spline_export(
        self,
        title: str,
        default_filename: str,
        name_filter: str,
        *,
        allow_pso: bool = False,
    ) -> tuple[str, str]:
        """Return a save path and the representation requested for this export."""
        dialog = SplineExportDialog(
            self.window,
            title,
            default_filename,
            name_filter,
            allow_pso=allow_pso,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return "", "standard"
        selected = dialog.selectedFiles()
        if not selected:
            return "", "standard"
        return selected[0], dialog.export_mode

    def _export_model(self, bspline_proc, export_mode: str | bool):
        """Derive the optional loft or PSO representation without changing the fit."""
        mode = ("loft" if export_mode else "standard") if isinstance(export_mode, bool) else str(export_mode)
        if mode == "standard":
            return bspline_proc
        if mode == "pso":
            conversion = convert_for_pso(
                bspline_proc.upper_curve,
                bspline_proc.lower_curve,
            )
            self.processor.log_message.emit(
                f"PSO-ready export (Boehm): degree {conversion.degree}, "
                f"poles {conversion.source_poles[0]}/{conversion.source_poles[1]} -> "
                f"{conversion.poles[0]}/{conversion.poles[1]} "
                f"(max span {conversion.max_pole_spans[0]:.3f}/{conversion.max_pole_spans[1]:.3f}, "
                f"max drift {conversion.max_error_over_chord * 1e6:.3e} ppm)."
            )
            return conversion
        if mode != "loft":
            raise ValueError(f"Unsupported spline export mode: {mode}")
        conversion = convert_to_fixed_x(
            bspline_proc.upper_curve,
            bspline_proc.lower_curve,
        )
        upper, lower = conversion.side_max_errors_over_chord
        self.processor.log_message.emit(
            f"Loft-compatible export: degree {conversion.degree}, "
            f"{conversion.pole_count} control points; conversion max "
            f"{conversion.max_error_over_chord * 1e6:.3f} ppm "
            f"(upper/lower {upper * 1e6:.3f}/{lower * 1e6:.3f} ppm)."
        )
        return _FixedXExportModel(
            conversion,
            is_sharp_te=bspline_proc.is_sharp_te,
        )
    
    def load_airfoil_file(self) -> None:
        """Handle loading an airfoil data file."""
        file_path, _ = QFileDialog.getOpenFileName(
            self.window,
            "Load Airfoil Data / BSP",
            "",
            "Airfoil/BSP Files (*.dat *.bsp);;Airfoil Data Files (*.dat);;BSP Files (*.bsp);;All Files (*)",
        )

        if not file_path:
            return

        try:
            suffix = os.path.splitext(file_path)[1].lower()
            if suffix == ".bsp":
                if self._load_bsp_file(file_path):
                    self.processor.log_message.emit(
                        f"Successfully loaded BSP '{os.path.basename(file_path)}'."
                    )
                    self.window.file_panel.file_path_label.setText(os.path.basename(file_path))
                    if self.ui_state_controller:
                        self.ui_state_controller.update_button_states()
                else:
                    self.processor.log_message.emit(
                        f"Failed to load BSP '{os.path.basename(file_path)}'. Check file format and content."
                    )
            elif self.processor.load_airfoil_data_and_initialize_model(file_path):
                self.processor.log_message.emit(
                    f"Successfully loaded '{os.path.basename(file_path)}'."
                )
                
                self.window.file_panel.file_path_label.setText(os.path.basename(file_path))
                # Reset UI state and automatically fit the loaded .dat airfoil
                if self.ui_state_controller:
                    self.ui_state_controller.reset_ui_for_new_airfoil()
                bspline_controller = getattr(self.window, "bspline_controller", None)
                if bspline_controller is not None:
                    bspline_controller.fit_bspline()
            else:
                self.processor.log_message.emit(
                    f"Failed to load '{os.path.basename(file_path)}'. Check file format and content."
                )
        except Exception as exc:  # pragma: no cover – unexpected error path
            self.processor.log_message.emit(
                f"An unexpected error occurred during file loading: {exc}"
            )

    def _load_bsp_file(self, file_path: str) -> bool:
        """Adopt a validated model atomically, with an optional measured DAT reference."""
        data = load_bspline_from_bsp(file_path)
        session = FitSession()
        upper_curve = interpolate.BSpline(data.upper_knots, data.upper_control_points, data.upper_degree)
        lower_curve = interpolate.BSpline(data.lower_knots, data.lower_control_points, data.lower_degree)
        session.model = SplineModel.from_curves(upper_curve, lower_curve)
        model = session.model
        source = AirfoilProcessor(logger_func=self.processor.log_message.emit)
        reference_path = self._find_matching_dat_for_bsp(file_path)
        has_reference = False
        if reference_path:
            has_reference = source.load_airfoil_data_and_initialize_model(reference_path)
        if not has_reference:
            source.upper_data, source.lower_data = self._sample_bsp_curves(model.upper_curve, model.lower_curve)
            source.airfoil_name = data.airfoil_name
        self.processor.source = source
        self.processor.error_reference_available = has_reference
        self.processor.error_metrics = {}
        controller = self.window.bspline_controller
        controller.session = session
        controller._sync_model()
        if self.ui_state_controller:
            self.ui_state_controller.prepare_for_loaded_airfoil()
        controller._update_final_error_metrics()
        controller._update_plot_with_bsplines()
        return True

    def _sample_bsp_curves(self, upper_curve, lower_curve) -> tuple[np.ndarray, np.ndarray]:
        sample_count = max(200, int(config.PLOT_POINTS_PER_SURFACE))
        t_values = np.linspace(0.0, 1.0, sample_count)
        if len(t_values) > 0:
            t_values[-1] = min(t_values[-1], 1.0 - 1e-12)
        return upper_curve(t_values), lower_curve(t_values)

    def _find_matching_dat_for_bsp(self, bsp_path: str) -> str | None:
        bsp = os.path.abspath(bsp_path)
        base_dir = os.path.dirname(bsp)
        stem = os.path.splitext(os.path.basename(bsp))[0].lower()
        try:
            for name in os.listdir(base_dir):
                path = os.path.join(base_dir, name)
                if not os.path.isfile(path):
                    continue
                file_stem, ext = os.path.splitext(name)
                if ext.lower() == ".dat" and file_stem.lower() == stem:
                    return path
        except OSError:
            return None
        return None
    

    def export_dxf(self) -> None:
        """Export the current B-spline model as a DXF file."""
        bspline_proc = self._get_bspline_processor()
        if (
            bspline_proc is None
            or not getattr(bspline_proc, "fitted", False)
            or getattr(bspline_proc, "upper_control_points", None) is None
            or getattr(bspline_proc, "lower_control_points", None) is None
        ):
            self.processor.log_message.emit(
                "Error: B-spline model not available for export. Please fit B-spline first."
            )
            return

        if self.ui_state_controller is not None:
            chord_length_mm = self.ui_state_controller.applied_chord_mm
        else:
            try:
                chord_length_mm = float(
                    self.window.airfoil_settings_panel.chord_length_input.text()
                )
                if not math.isfinite(chord_length_mm) or chord_length_mm <= 0:
                    raise ValueError("Chord length must be positive.")
            except ValueError:
                self.processor.log_message.emit(
                    "Error: Invalid chord length. Please enter a number."
                )
                return

        default_filename = self._get_default_dxf_filename()
        file_path, export_mode = self._choose_spline_export(
            "Save B-spline DXF File",
            default_filename,
            "DXF Files (*.dxf)",
            allow_pso=False,
        )
        if not file_path:
            self.processor.log_message.emit("B-spline DXF export cancelled by user.")
            return

        try:
            export_model = self._export_model(bspline_proc, export_mode)
        except Exception as exc:
            self.processor.log_message.emit(
                f"Could not create loft-compatible DXF representation: {exc}"
            )
            return

        dxf_doc = export_bspline_to_dxf(
            export_model,
            chord_length_mm,
            self.processor.log_message.emit,
        )

        if not dxf_doc:
            self.processor.log_message.emit(
                "B-spline DXF export failed during document creation."
            )
            return

        try:
            dxf_doc.saveas(file_path)
            self.processor.log_message.emit(
                f"B-spline DXF export successful to '{os.path.basename(file_path)}'."
            )
            self.processor.log_message.emit(
                "Note: For correct scale in CAD software, ensure import settings are configured for millimeters."
            )
        except IOError as exc:
            self.processor.log_message.emit(f"Could not save DXF file: {exc}")
    
    def _get_default_dxf_filename(self) -> str:
        """Return a safe default filename based on the loaded profile."""
        import re

        profile_name = getattr(self.processor, "airfoil_name", None)
        if profile_name:
            sanitized = re.sub(r"[^A-Za-z0-9\-_]+", "_", profile_name)
            if sanitized:
                return f"{sanitized}.dxf"
        return "airfoil.dxf" 

    def export_dat_file(self) -> None:
        """Export the current B-spline model as a high-resolution .dat file."""
        if not config.ENABLE_DAT_EXPORT:
            self.processor.log_message.emit("DAT export is disabled in config.")
            return

        # Get the number of points per surface from the UI
        try:
            points_per_surface = self.window.file_panel.points_per_surface_input.value()
        except ValueError:
            self.processor.log_message.emit(
                "Error: Invalid number of points. Please enter a valid number."
            )
            return

        # Get the current airfoil name
        airfoil_name = getattr(self.processor, "airfoil_name", "airfoil")
        if not airfoil_name:
            airfoil_name = "airfoil"

        # Check if B-spline is available and fitted
        bspline_proc = self._get_bspline_processor()
        try:
            bspline_fitted = bool(getattr(bspline_proc, "fitted", False))
        except Exception:
            bspline_fitted = False

        if not bspline_fitted or getattr(bspline_proc, "upper_curve", None) is None or \
           getattr(bspline_proc, "lower_curve", None) is None:
            self.processor.log_message.emit(
                "Error: B-spline model not available for export. Please fit B-spline first."
            )
            return

        try:
            t_values = np.linspace(0.0, 1.0, points_per_surface)
            if len(t_values) > 0:
                t_values[-1] = min(t_values[-1], 1.0 - 1e-12)
            upper_points = bspline_proc.upper_curve(t_values)
            lower_points = bspline_proc.lower_curve(t_values)

            # Default filename
            default_filename = self._get_default_dat_filename(f"{airfoil_name}_bspline")

            file_path, _ = QFileDialog.getSaveFileName(
                self.window,
                "Save B-spline High-Resolution .dat File",
                default_filename,
                "DAT Files (*.dat);;All Files (*)",
            )
            if not file_path:
                self.processor.log_message.emit(".dat export cancelled by user.")
                return

            export_airfoil_to_selig_format(upper_points, lower_points, airfoil_name, file_path)
            self.processor.log_message.emit(
                f"B-spline .dat export successful to '{os.path.basename(file_path)}'."
            )
            self.processor.log_message.emit(
                f"Exported {len(upper_points)} points per surface in Selig format."
            )
        except Exception as exc:
            self.processor.log_message.emit(
                f"Error during B-spline .dat export: {exc}"
            )

    def _get_default_dat_filename(self, airfoil_name: str) -> str:
        """Return a safe default filename for .dat export based on the loaded profile."""
        import re

        if airfoil_name:
            sanitized = re.sub(r"[^A-Za-z0-9\-_]+", "_", airfoil_name)
            if sanitized:
                return f"{sanitized}_highres.dat"
        return "airfoil_highres.dat"

    def export_bsp_file(self) -> None:
        """Export the current B-spline model as a .bsp file."""
        if not config.ENABLE_BSP_EXPORT:
            self.processor.log_message.emit("BSP export is disabled in config.")
            return

        bspline_proc = self._get_bspline_processor()
        try:
            bspline_fitted = bool(getattr(bspline_proc, "fitted", False))
        except Exception:
            bspline_fitted = False

        if not bspline_fitted:
            self.processor.log_message.emit(
                "Error: B-spline model not available for export. Please fit B-spline first."
            )
            return

        airfoil_name = getattr(self.processor, "airfoil_name", "airfoil") or "airfoil"
        default_filename = self._get_default_bsp_filename(airfoil_name)

        file_path, export_mode = self._choose_spline_export(
            "Save B-spline .bsp File",
            default_filename,
            "BSP Files (*.bsp);;All Files (*)",
            allow_pso=True,
        )
        if not file_path:
            self.processor.log_message.emit(".bsp export cancelled by user.")
            return

        try:
            export_model = self._export_model(bspline_proc, export_mode)
        except Exception as exc:
            self.processor.log_message.emit(
                f"Could not create derived BSP representation: {exc}"
            )
            return

        ok = export_bspline_to_bsp(
            export_model,
            airfoil_name,
            file_path,
            self.processor.log_message.emit,
        )
        if ok:
            self.processor.log_message.emit(
                f"B-spline .bsp export successful to '{os.path.basename(file_path)}'."
            )
        else:
            self.processor.log_message.emit("Error during B-spline .bsp export.")

    def _get_default_bsp_filename(self, airfoil_name: str) -> str:
        """Return a safe default filename for .bsp export based on the loaded profile."""
        import re

        if airfoil_name:
            sanitized = re.sub(r"[^A-Za-z0-9\-_]+", "_", airfoil_name)
            if sanitized:
                return f"{sanitized}.bsp"
        return "airfoil.bsp"
