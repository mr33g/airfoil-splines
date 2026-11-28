"""Desktop fit state and operations; numerical work belongs to airfoil-splines-core."""
from copy import deepcopy
import numpy as np
from airfoil_splines_core import BSplineProcessor, fit_with_recovery
from airfoil_splines_core.bspline_helper import apply_te_thickness_to_reference
from airfoil_splines_core.optimization import vertical_error_metrics


class FitSession:
    def __init__(self, degree):
        self.model = BSplineProcessor(degree)
        self.te_thickness = None
        self.is_cubic = False
        self.cubic_parameters = None

    def fit(self, source, *, degree, counts, continuity, smoothing, preserve_knots=False):
        upper, lower = source.upper_data, source.lower_data
        if upper is None or lower is None:
            raise ValueError("Load airfoil data first.")
        if self.te_thickness is not None:
            upper, lower = apply_te_thickness_to_reference(upper, lower, self.te_thickness)
        knots = None
        if preserve_knots and self.model.is_fitted():
            requested_degree = degree if isinstance(degree, tuple) else (degree, degree)
            if tuple(requested_degree) == self.model.fitted_degree:
                knots = (self.model.upper_knot_vector, self.model.lower_knot_vector)
        recovery = fit_with_recovery(
            degree, upper, lower, counts,
            continuity=continuity, smoothing_weight=smoothing,
            upper_te_tangent_vector=source.upper_te_tangent_vector,
            lower_te_tangent_vector=source.lower_te_tangent_vector, knot_vectors=knots)
        if not recovery:
            raise ValueError(recovery.failure_message)
        self.model = recovery.processor
        self.is_cubic = False
        self.cubic_parameters = None
        if not recovery.fallback_used:
            return recovery.result.message
        return (
            f'Fit recovered: requested G{continuity} smoothing={smoothing:g}; '
            f'using G{recovery.effective_continuity} '
            f'smoothing={recovery.effective_smoothing:g}.')

    def fit_cubic(self, source):
        from scipy.interpolate import BSpline
        from airfoil_splines_core.data_loader import _build_cubic_contour_spline

        upper, lower = (np.array(s, copy=True) for s in source.error_reference_data())
        if len(upper) < 2 or len(lower) < 2 or not np.allclose(upper[0], lower[0], atol=1e-12):
            raise ValueError("Cubic interpolation requires upper/lower DAT surfaces with a shared nose point.")
        contour = np.vstack((upper[::-1], lower[1:]))
        points, s, xs, ys = _build_cubic_contour_spline(contour)
        sx, sy = BSpline.from_power_basis(xs), BSpline.from_power_basis(ys)
        curve = BSpline(sx.t, np.column_stack((sx.c, sy.c)), 3)
        nose_index = int(np.argmin(np.linalg.norm(points - upper[0], axis=1)))
        nose = s[nose_index]
        if nose <= s[0] or nose >= s[-1]:
            raise ValueError("Cannot split the cubic at the DAT nose.")
        curve = curve.insert_knot(nose, 4 - np.count_nonzero(curve.t == nose))
        split = int(np.flatnonzero(curve.t == nose)[0])
        ut = (nose - curve.t[:split+4][::-1]) / (nose - s[0])
        lt = (curve.t[split:] - nose) / (s[-1] - nose)
        curves = (BSpline(ut, curve.c[:split][::-1], 3), BSpline(lt, curve.c[split:], 3))
        model = BSplineProcessor(3)
        parameters = []
        for side, c, data in zip(("upper", "lower"), curves, (upper, lower)):
            setattr(model, side + "_curve", c)
            setattr(model, side + "_control_points", c.c.copy())
            setattr(model, side + "_knot_vector", c.t.copy())
            setattr(model, "num_cp_" + side, len(c.c))
            setattr(model, side + "_original_data", data.copy())
            side_points = points[:nose_index+1] if side == "upper" else points[nose_index:]
            offset = 0 if side == "upper" else nose_index
            indices = offset + np.array([np.argmin(np.linalg.norm(side_points - point, axis=1)) for point in data])
            parameters.append((nose - s[indices]) / (nose - s[0]) if side == "upper" else (s[indices] - nose) / (s[-1] - nose))
        model.is_cubic_diagnostic = True
        model.fitted = True
        model.fitted_degree = (3, 3)
        model.is_sharp_te = bool(np.linalg.norm(upper[-1] - lower[-1]) <= 1e-8)
        self.model = model
        self.te_thickness = None
        self.is_cubic = True
        self.cubic_parameters = parameters
        return "Cubic interpolation of original DAT points (core chord-length method, no smoothing)."

    def insert(self, surface):
        candidate = deepcopy(self.model)
        if not candidate.insert_knot_at_max_error(surface):
            raise ValueError(candidate.last_error_message or "Knot insertion failed.")
        self.model = candidate
        return f"Inserted knot on {surface} surface."

    def thicken(self, source, thickness):
        if not self.model.is_fitted():
            raise ValueError("Fit a model before changing trailing-edge thickness.")
        if thickness is not None and (not np.isfinite(thickness) or thickness < 0):
            raise ValueError("Trailing-edge thickness must be finite and nonnegative.")
        previous = self.te_thickness
        self.te_thickness = thickness
        try:
            self.fit(source, degree=self.model.fitted_degree,
                     counts=(self.model.num_cp_upper, self.model.num_cp_lower),
                     continuity=3 if self.model.enforce_g3 else 2 if self.model.enforce_g2 else 1,
                     smoothing=self.model.smoothing_weight, preserve_knots=True)
        except Exception:
            self.te_thickness = previous
            raise
        return "Trailing-edge thickness removed." if thickness is None else "Trailing-edge thickness applied."

    def error_metrics(self, source):
        upper, lower = source.error_reference_data()
        if self.te_thickness is not None:
            upper, lower = apply_te_thickness_to_reference(upper, lower, self.te_thickness)
        if self.is_cubic:
            result = {}
            for side, curve, data, u in zip(("upper", "lower"), (self.model.upper_curve, self.model.lower_curve),
                                           (upper, lower), self.cubic_parameters):
                residual = curve(u)[:, 1] - data[:, 1]
                idx = int(np.argmax(np.abs(residual)))
                result[side] = dict(signed_residuals=residual, abs_residuals=np.abs(residual),
                    sum_sq=float(residual @ residual), rms=float(np.sqrt(np.mean(residual**2))),
                    max_error=float(abs(residual[idx])), max_error_idx=idx, u_at_max_error=float(u[idx]),
                    parameters=u)
            return result
        return {side: vertical_error_metrics(curve, data) for side, curve, data in (
            ("upper", self.model.upper_curve, upper), ("lower", self.model.lower_curve, lower))}
