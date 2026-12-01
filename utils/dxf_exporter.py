import traceback

import ezdxf
import numpy as np


def _get_degree_pair(bspline_processor):
    """Return (upper_degree, lower_degree) from processor state."""
    fitted_degree = getattr(bspline_processor, "fitted_degree", None)
    if isinstance(fitted_degree, tuple):
        return int(fitted_degree[0]), int(fitted_degree[1])
    degree = fitted_degree if fitted_degree is not None else getattr(bspline_processor, "degree", 3)
    return int(degree), int(degree)


def _add_nurbs_surface(msp, points, degree, knots, layer, color, logger_func, name):
    spline = msp.add_open_spline(control_points=points, degree=degree, knots=knots)
    spline.dxf.layer = layer
    spline.dxf.color = color
    logger_func(f"  {name}: degree {degree} B-spline with {len(points)} control points")


def export_bspline_to_dxf(bspline_processor, chord_length_mm, logger_func):
    """Export B-spline curves to DXF as NURBS curves."""
    try:
        if not bspline_processor.fitted:
            logger_func("Error: No B-spline fit available for DXF export.")
            return None

        if chord_length_mm <= 0:
            logger_func("Error: Chord length must be positive for DXF export.")
            return None

        logger_func(
            f"Preparing B-spline DXF export with chord length: {chord_length_mm:.2f} mm..."
        )

        # Get B-spline control points and knot vectors
        upper_ctrl_pts = bspline_processor.upper_control_points
        lower_ctrl_pts = bspline_processor.lower_control_points
        upper_knots = bspline_processor.upper_knot_vector
        lower_knots = bspline_processor.lower_knot_vector

        if upper_ctrl_pts is None or lower_ctrl_pts is None:
            logger_func("Error: B-spline control points not available for DXF export.")
            return None

        if upper_knots is None or lower_knots is None:
            logger_func("Error: B-spline knot vectors not available for DXF export.")
            return None

        # Scale control points by chord length
        upper_ctrl_pts_scaled = upper_ctrl_pts * chord_length_mm
        lower_ctrl_pts_scaled = lower_ctrl_pts * chord_length_mm

        # Create DXF document
        doc = ezdxf.new('R2000')
        doc.header["$INSUNITS"] = 4  # millimeters
        msp = doc.modelspace()

        # Convert control points to format expected by ezdxf
        upper_points = [tuple(pt.tolist()) for pt in upper_ctrl_pts_scaled]
        lower_points = [tuple(pt.tolist()) for pt in lower_ctrl_pts_scaled]

        # Convert knot vectors to lists (ezdxf expects a list)
        upper_knots_list = upper_knots.tolist()
        lower_knots_list = lower_knots.tolist()

        degree_upper, degree_lower = _get_degree_pair(bspline_processor)
        logger_func(f"Creating curves: degrees U={degree_upper}, L={degree_lower}")
        logger_func(f"  Upper knot vector: {len(upper_knots_list)} knots")
        logger_func(f"  Lower knot vector: {len(lower_knots_list)} knots")

        _add_nurbs_surface(
            msp,
            upper_points,
            degree_upper,
            upper_knots_list,
            "AIRFOIL_UPPER",
            1,
            logger_func,
            "Upper surface",
        )
        _add_nurbs_surface(
            msp,
            lower_points,
            degree_lower,
            lower_knots_list,
            "AIRFOIL_LOWER",
            5,
            logger_func,
            "Lower surface",
        )

        # Add trailing edge connector if needed (for blunt trailing edge)
        if not bspline_processor.is_sharp_te:
            if not np.allclose(upper_ctrl_pts_scaled[-1], lower_ctrl_pts_scaled[-1]):
                msp.add_line(
                    tuple(upper_ctrl_pts_scaled[-1].tolist()),
                    tuple(lower_ctrl_pts_scaled[-1].tolist()),
                    dxfattribs={'layer': 'TRAILING_EDGE_CONNECTOR', 'color': 2}  # Yellow
                )
                logger_func("  Added trailing edge connector for blunt trailing edge")

        logger_func("B-spline DXF export completed successfully.")
        return doc

    except Exception as e:
        logger_func(f"Error during B-spline DXF export: {e}")
        logger_func(traceback.format_exc())
        return None
