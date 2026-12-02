"""Desktop fit state and operations; numerical work belongs to airfoil-splines-core."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.interpolate import BSpline

from airfoil_splines_core import (
    AutoFitConfig,
    auto_fit_airfoil,
    auto_fit_config_for_bias as core_auto_fit_config_for_bias,
    bspline_helper,
    normal_error_metrics,
)
from airfoil_splines_core.bspline_helper import apply_te_thickness_to_reference
from gui import config as gui_config


def default_auto_fit_config() -> AutoFitConfig:
    """Build AutoFitConfig from desktop config (including JSON overrides)."""
    return AutoFitConfig(
        degree=gui_config.AUTO_FIT_DEGREE,
        continuity=gui_config.AUTO_FIT_CONTINUITY,
        target_max_ppm=gui_config.AUTO_FIT_TARGET_MAX_PPM,
        target_rms_ppm=gui_config.AUTO_FIT_TARGET_RMS_PPM,
        max_poles=gui_config.AUTO_FIT_MAX_POLES,
        allow_asymmetric=gui_config.AUTO_FIT_ALLOW_ASYMMETRIC,
        noise_max_multiplier=gui_config.AUTO_FIT_NOISE_MAX_MULTIPLIER,
        noise_rms_multiplier=gui_config.AUTO_FIT_NOISE_RMS_MULTIPLIER,
        min_relative_improvement=gui_config.AUTO_FIT_MIN_RELATIVE_IMPROVEMENT,
        aft_turn_prominence=gui_config.AUTO_FIT_AFT_TURN_PROMINENCE,
        max_tv_jump_ratio=gui_config.AUTO_FIT_MAX_TV_JUMP_RATIO,
        max_tv_jump_with_turns_ratio=gui_config.AUTO_FIT_MAX_TV_JUMP_WITH_TURNS_RATIO,
        max_extra_turns_tv_ratio=gui_config.AUTO_FIT_MAX_EXTRA_TURNS_TV_RATIO,
        guard_min_rms_drop=gui_config.AUTO_FIT_GUARD_MIN_RMS_DROP,
        max_te_curvature_jump=gui_config.AUTO_FIT_MAX_TE_CURVATURE_JUMP,
        guard_max_ref_multiplier=gui_config.AUTO_FIT_GUARD_MAX_REF_MULTIPLIER,
        fwd_x_min=gui_config.AUTO_FIT_FWD_X_MIN,
        fwd_x_max=gui_config.AUTO_FIT_FWD_X_MAX,
        max_fwd_asinh_excess_tv=gui_config.AUTO_FIT_MAX_FWD_ASINH_EXCESS_TV,
        fwd_asinh_min_jump=gui_config.AUTO_FIT_FWD_ASINH_MIN_JUMP,
        min_spacing_fraction=gui_config.AUTO_FIT_MIN_SPACING_FRACTION,
    )


def default_fit_bias() -> float:
    """Return clamped default fit bias in [-1.0, 1.0] from desktop config."""
    return float(np.clip(gui_config.DEFAULT_FIT_BIAS_PERCENT / 100.0, -1.0, 1.0))


def auto_fit_config_for_bias(
    bias: float, base: AutoFitConfig | None = None
) -> AutoFitConfig:
    """Scale AutoFitConfig smoothly between -1.0 (Smooth) and +1.0 (Accurate)."""
    return core_auto_fit_config_for_bias(bias, base or default_auto_fit_config())


@dataclass
class SplineModel:
    """Lightweight spline container compatible with desktop plotting and exporters."""

    upper_curve: BSpline | None = None
    lower_curve: BSpline | None = None
    upper_control_points: np.ndarray | None = None
    lower_control_points: np.ndarray | None = None
    upper_knot_vector: np.ndarray | None = None
    lower_knot_vector: np.ndarray | None = None
    degree_upper: int = 5
    degree_lower: int = 5
    fitted_degree: tuple[int, int] | None = None
    num_cp_upper: int = 0
    num_cp_lower: int = 0
    is_sharp_te: bool = True
    fitted: bool = False

    def is_fitted(self) -> bool:
        return bool(self.fitted and self.upper_curve is not None and self.lower_curve is not None)

    def calculate_curvature_comb_data(self, num_points_per_segment: int = 200, scale_factor: float = 0.050):
        if not self.is_fitted():
            return None
        return bspline_helper.calculate_curvature_comb_data(
            self.upper_curve, self.lower_curve, num_points_per_segment, scale_factor
        )

    @classmethod
    def from_curves(cls, upper_curve: BSpline, lower_curve: BSpline) -> SplineModel:
        u_cp = np.asarray(upper_curve.c, dtype=float).copy()
        l_cp = np.asarray(lower_curve.c, dtype=float).copy()
        u_kv = np.asarray(upper_curve.t, dtype=float).copy()
        l_kv = np.asarray(lower_curve.t, dtype=float).copy()
        du, dl = int(upper_curve.k), int(lower_curve.k)
        return cls(
            upper_curve=BSpline(u_kv, u_cp, du),
            lower_curve=BSpline(l_kv, l_cp, dl),
            upper_control_points=u_cp,
            lower_control_points=l_cp,
            upper_knot_vector=u_kv,
            lower_knot_vector=l_kv,
            degree_upper=du,
            degree_lower=dl,
            fitted_degree=(du, dl),
            num_cp_upper=len(u_cp),
            num_cp_lower=len(l_cp),
            is_sharp_te=bool(np.linalg.norm(u_cp[-1] - l_cp[-1]) <= 1e-8),
            fitted=True,
        )


class FitSession:
    def __init__(self):
        self.model = SplineModel()
        self.te_thickness = None
        self.fit_bias = default_fit_bias()
        self.auto_fit_result = None

    def fit(self, source, config: AutoFitConfig | None = None) -> str:
        """Fit a degree-5 exact-G3 B-spline automatically using normal-distance residuals."""
        upper, lower = source.error_reference_data()
        if upper is None or lower is None:
            raise ValueError("Load airfoil data first.")
        upper, lower = np.array(upper, copy=True), np.array(lower, copy=True)
        if self.te_thickness is not None:
            upper, lower = apply_te_thickness_to_reference(upper, lower, self.te_thickness)
        active_cfg = config or auto_fit_config_for_bias(self.fit_bias)
        result = auto_fit_airfoil(upper, lower, active_cfg)
        if result.curves is None or not result.valid_geometry:
            raise ValueError(f"Auto fit failed ({result.status}).")

        self.model = SplineModel.from_curves(result.upper_curve, result.lower_curve)
        self.auto_fit_result = result

        max_ppm = result.metrics["max_normal_ppm"]
        rms_ppm = result.metrics["rms_normal_ppm"]
        bias_pct = int(round(self.fit_bias * 100))
        bias_tag = f", balance {bias_pct:+d}%" if config is None and bias_pct != 0 else ""
        return (
            f"Auto fit (deg {result.degree}, G{result.continuity}{bias_tag}, "
            f"poles {result.poles[0]}/{result.poles[1]}): {result.status} — "
            f"normal max {max_ppm:.1f} ppm, RMS {rms_ppm:.1f} ppm ({result.seconds:.2f} s)."
        )

    def apply_parameters(self, source, *, te_thickness, fit_bias: float) -> str:
        if not self.model.is_fitted():
            raise ValueError("Fit a model before applying parameters.")
        if te_thickness is not None and (not np.isfinite(te_thickness) or te_thickness < 0):
            raise ValueError("Trailing-edge thickness must be finite and nonnegative.")
        if not np.isfinite(fit_bias):
            raise ValueError("Fit balance bias must be finite.")
        clamped_bias = float(np.clip(fit_bias, -1.0, 1.0))
        prev_te = self.te_thickness
        prev_bias = self.fit_bias
        te_changed = (prev_te is None) != (te_thickness is None) or (
            prev_te is not None and te_thickness is not None and abs(prev_te - te_thickness) > 1e-9
        )
        bias_changed = abs(prev_bias - clamped_bias) > 1e-9
        self.te_thickness = te_thickness
        self.fit_bias = clamped_bias
        try:
            fit_msg = self.fit(source)
        except Exception:
            self.te_thickness = prev_te
            self.fit_bias = prev_bias
            raise
        if te_changed and not bias_changed:
            return (
                "Trailing-edge thickness removed."
                if te_thickness is None
                else "Trailing-edge thickness applied."
            )
        return fit_msg

    def thicken(self, source, thickness) -> str:
        if not self.model.is_fitted():
            raise ValueError("Fit a model before changing trailing-edge thickness.")
        if thickness is not None and (not np.isfinite(thickness) or thickness < 0):
            raise ValueError("Trailing-edge thickness must be finite and nonnegative.")
        return self.apply_parameters(source, te_thickness=thickness, fit_bias=self.fit_bias)

    def error_metrics(self, source):
        upper, lower = source.error_reference_data()
        if self.te_thickness is not None:
            upper, lower = apply_te_thickness_to_reference(upper, lower, self.te_thickness)
        return {
            side: normal_error_metrics(curve, data)
            for side, curve, data in (
                ("upper", self.model.upper_curve, upper),
                ("lower", self.model.lower_curve, lower),
            )
        }
