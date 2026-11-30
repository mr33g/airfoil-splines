"""Plot data helpers for desktop visualization."""
import numpy as np


def calculate_error_comb_data(curve, data, signed_residuals, *, scale=100, parameters=None):
    """Display signed normal residuals along unit curve normals at closest points.

    Normals point toward increasing y for LE-to-TE curves; negative residuals
    extend along that normal and positive ones in the opposite direction.
    Tooth length is scaled normal (perpendicular) deviation.
    """
    from airfoil_splines_core import project_closest_u

    if curve is None or data is None or signed_residuals is None:
        return []
    points = np.asarray(data, dtype=float)
    residuals = np.asarray(signed_residuals, dtype=float)
    if points.ndim != 2 or points.shape[1] != 2 or residuals.shape != (len(points),):
        return []
    valid = np.isfinite(points).all(axis=1) & np.isfinite(residuals)
    points, residuals = points[valid], residuals[valid]
    if not len(points):
        return []
    order = np.argsort(points[:, 0], kind="stable")
    points, residuals = points[order], residuals[order]
    if parameters is None:
        u = project_closest_u(curve, points)
    else:
        u = np.asarray(parameters)[valid][order]
    anchors = curve(u)
    tangent = curve(u, nu=1)
    speed = np.linalg.norm(tangent, axis=1)
    regular = np.isfinite(speed) & (speed > 1e-14)
    anchors, tangent, speed, residuals = anchors[regular], tangent[regular], speed[regular], residuals[regular]
    normal = np.column_stack((-tangent[:, 1], tangent[:, 0])) / speed[:, None]
    normal[tangent[:, 0] < 0] *= -1
    tips = anchors - float(scale) * residuals[:, None] * normal
    return np.stack((anchors, tips), axis=1).tolist()
