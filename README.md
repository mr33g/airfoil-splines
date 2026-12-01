# Airfoil Splines

A desktop application for automatically fitting smooth B-spline curves to airfoil coordinate data and exporting the result for use in CAD software.

## Installation

### Automatic Installation

Download and execute the latest `.msi` installer package.

### Manual Installation

#### Requirements

- Python 3.10 or later
- Windows, macOS, or Linux

#### Installation Procedure

1. Clone this repository and `mr33g/airfoil-splines-core` into sibling folders named `airfoil-splines` and `airfoil-splines-core`.

2. Create and activate a virtual environment (recommended):
   ```sh
   python -m venv .venv
   .venv\Scripts\activate      # Windows
   source .venv/bin/activate   # macOS/Linux
   ```

3. Install dependencies:
   ```sh
   python -m pip install -r requirements.txt
   ```

`airfoil-splines-core` is installed in editable mode from the sibling folder. To use a different location, install it with `python -m pip install -e /path/to/airfoil-splines-core` and install the remaining dependencies separately. Packaged installers include the library; end users do not need a separate checkout.

#### Dependencies

| Package | Purpose |
| --- | --- |
| `numpy` | Numerical operations |
| `scipy` | B-spline fitting and optimization |
| `PySide6` | Qt GUI framework |
| `pyqtgraph` | Interactive plotting |
| `ezdxf` | DXF file export |
| `airfoil-splines-core` | Shared automatic fitter and coordinate loading |
| `pyinstaller` | Installer utilities |

## Usage

### Starting the Application

```sh
python run_gui.py
```

### Workflow

1. **Load Airfoil Data**  
   Click *Load Airfoil File* and select a `.dat` (Selig or Lednicer) or `.bsp` file.
   - Loading a `.dat` file normalizes the coordinates to unit chord with the leading edge at the origin and **automatically runs the degree-5 exact-G3 B-spline fitter** (`auto_fit_airfoil`) with closest-point normal-distance residuals and curvature guards.
   - Loading a `.bsp` file displays the saved B-spline directly (and computes normal-distance error metrics if a matching `.dat` file is present in the same folder).

2. **Inspect Curvature and Error**  
   - Use the **Curvature Comb** and **Error Comb** sliders to inspect curvature continuity and signed normal (perpendicular) deviation against the original `.dat` coordinates.

3. **Airfoil Parameters & Trailing Edge Thickening**  
   Enter chord length and trailing-edge thickness in millimeters and click *Apply* (or click *Reset* to restore the original trailing-edge thickness scaled to the current chord). Changing only chord length scales the trailing-edge thickness proportionally; changing both applies both new values. The trailing-edge offset uses an exponential chordwise blend that preserves leading-edge geometry, and the airfoil is automatically refitted when normalized thickness changes.

4. **Export**  
   - *Export DXF*: Exports upper and lower NURBS B-spline curves scaled to the applied chord length.
   - *Export BSP*: Saves control points and knot vectors in the JSON-based `.bsp` format used for tool interchange.
   - *Export DAT*: Saves a resampled coordinate file in Selig format.

   The DXF and BSP save dialogs include **Export loft-compatible splines**. When selected, the exported file uses the derived fixed-X representation from `airfoil-splines-core` (degree 4, 35 control points per surface, exact `x(u) = u²`, shared uniform knot vector). The conversion error is written to the status log. This option is off by default and does not apply to DAT export.

### Configuration

Runtime defaults are defined in `gui/config.py` (inheriting fitter defaults from `airfoil_splines_core.config`).
For packaged app installs, the installer ships a user-editable `airfoil_splines.config.json` next to `AirfoilSplines.exe` in the install folder. If this file exists, matching uppercase keys override defaults at startup. You can also point to a custom file with `AIRFOIL_SPLINES_CONFIG`.

Override lookup order:
1. Path from `AIRFOIL_SPLINES_CONFIG` (if set)
2. `airfoil_splines.config.json` next to the executable
3. `airfoil_splines.config.json` in the project root (development fallback)

Available keys include UI/display preferences (`DEFAULT_CHORD_LENGTH_MM`, `DEFAULT_TE_THICKNESS_MM`, `ENABLE_BSP_EXPORT`, `ENABLE_DAT_EXPORT`, `PLOT_POINTS_PER_SURFACE`, `COMB_DENSITY_*`, `COMB_SCALE_DEFAULT`, `DEBUG_WORKER_LOGGING`) as well as all `AUTO_FIT_*` fitter and curvature-guard thresholds (see `setup/default-config.json` and `airfoil-splines-core/README.md`).

## Background & Architecture

Airfoil coordinates from sources like the UIUC database are discrete point sets. Importing these directly into CAD software typically results in polylines or low-quality splines that introduce surface artifacts.

`airfoil-splines-core` owns coordinate parsing/normalization, automatic degree-5 exact-G3 fitting, normal-distance error metrics, fixed-x conversion, and BSP/DAT I/O. This app owns Qt controls, plotting, background jobs, import workflow, and DXF export.

`gui/fit_session.py` holds desktop fitting state; `gui/airfoil_model.py` bridges the source model to Qt signals. Workers operate on a candidate session and the GUI adopts it only after success, preserving the previous result if an operation fails.

## Tests

Run `python -m unittest discover -s tests -v` from the app folder after installing dependencies. The suite includes numerical integration and offscreen Qt tests for loading, automatic fitting, TE thickening, error comb calculation, and exports.

## License

MIT License
