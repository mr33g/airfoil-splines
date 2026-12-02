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

3. **Airfoil Parameters, Trailing Edge Thickening & Fit Balance**  
   Enter chord length and trailing-edge thickness in millimeters (click *Reset* next to TE thickness to restore the original trailing-edge gap scaled to the current chord), optionally adjust the **Fit Balance** slider between *Smooth* (`-100%`) and *Accurate* (`+100%`) around *Auto* (`0%`), and click *Apply*. Changing only chord length scales the trailing-edge thickness proportionally without refitting; changing normalized trailing-edge thickness or fit balance automatically refits the B-spline. The **Fit Balance** slider smoothly coordinates accuracy targets, noise-floor stopping, pole limits, and curvature-guard budgets around the configured baseline.

4. **Export**  
   - *Export DXF*: Exports upper and lower NURBS B-spline curves scaled to the applied chord length.
   - *Export BSP*: Saves control points and knot vectors in the JSON-based `.bsp` format used for tool interchange.
   - *Export DAT*: Saves a resampled coordinate file in Selig format.

   The DXF and BSP save dialogs include **Export loft-compatible splines**. When selected, the exported file uses the derived fixed-X representation from `airfoil-splines-core` (degree 4, 35 control points per surface, exact `x(u) = u²`, shared uniform knot vector). The conversion error is written to the status log. This option is off by default and does not apply to DAT export.

### Configuration

Runtime defaults are defined in `gui/config.py` (inheriting automatic fitter defaults from `airfoil_splines_core.config`).
For packaged app installs, the installer ships a user-editable `airfoil_splines.config.json` next to `AirfoilSplines.exe` (template in `setup/default-config.json`). Matching uppercase keys override defaults at startup; unknown or mistyped values are logged and ignored. You can also point to a custom config file via the `AIRFOIL_SPLINES_CONFIG` environment variable.

Override lookup order:
1. Path from `AIRFOIL_SPLINES_CONFIG` (if set)
2. `airfoil_splines.config.json` next to `AirfoilSplines.exe` (packaged install)
3. `airfoil_splines.config.json` in the project root (development fallback)

#### Application & Display Settings

| Key | Default | Description |
| --- | ---: | --- |
| `DEBUG_WORKER_LOGGING` | `false` (`true` in dev) | Stream detailed coordinate-normalization and step-by-step fitter logs to the status log. |
| `DEFAULT_CHORD_LENGTH_MM` | `200.0` | Initial chord length (mm) populated in *Airfoil Parameters*. |
| `DEFAULT_TE_THICKNESS_MM` | `0.0` | Fallback trailing-edge thickness (mm) before an airfoil is loaded; once loaded, `.dat` files initialize to their native trailing-edge gap scaled to the active chord. |
| `DEFAULT_FIT_BIAS_PERCENT` | `0` | Initial **Fit Balance** slider position (`-100` = maximum smoothness, `0` = automatic balanced defaults, `+100` = maximum coordinate accuracy). |
| `ENABLE_BSP_EXPORT` | `true` | Show the *Export BSP* button for JSON B-spline interchange files. |
| `ENABLE_DAT_EXPORT` | `true` | Show the *Export DAT* button for resampled Selig `.dat` files. |
| `PLOT_POINTS_PER_SURFACE` | `500` | Number of curve samples drawn per surface in the viewport. |
| `COMB_DENSITY_MIN` / `COMB_DENSITY_MAX` | `100` / `1000` | Slider range for the number of curvature-comb hairs per surface. |
| `COMB_DENSITY_DEFAULT` | `200` | Initial curvature-comb hair count per surface. |
| `COMB_SCALE_DEFAULT` | `0.02` | Initial visual length scale for curvature-comb hairs. |

#### Automatic Fitter & Complexity Settings

`auto_fit_airfoil` starts at a single-span Bézier (`AUTO_FIT_DEGREE + 1` control points per surface) and adds poles only where coherent closest-point normal error exceeds the noise-adjusted target.

| Key | Default | Description |
| --- | ---: | --- |
| `AUTO_FIT_DEGREE` | `5` | B-spline degree (`>= 3`). Degree 5 gives $C^4$ interior knot continuity and smooth curvature combs. |
| `AUTO_FIT_CONTINUITY` | `3` | Exact geometric continuity enforced across the leading edge: `3` for **G3** (shared curvature and arc-length curvature derivative) or `2` for **G2** (shared curvature only). |
| `AUTO_FIT_TARGET_MAX_PPM` | `100.0` | Target maximum normal deviation in ppm of chord (`100 ppm` = `0.01%` chord, or `0.02 mm` on a `200 mm` chord). Lower values add more poles for tighter tracking; higher values favor fewer poles. |
| `AUTO_FIT_TARGET_RMS_PPM` | `25.0` | Target RMS normal deviation in ppm of chord (`25 ppm` = `0.0025%` chord). Both max and RMS targets must pass on a surface before pole refinement stops. |
| `AUTO_FIT_MAX_POLES` | `12` | Maximum control points allowed per surface (`>= AUTO_FIT_DEGREE + 1`). |
| `AUTO_FIT_ALLOW_ASYMMETRIC` | `true` | Allow independent upper/lower pole counts and per-surface curvature-guard freezing (e.g. a cambered upper surface can refine to 9 poles while a clean or noisy lower surface stays at 6–7). |
| `AUTO_FIT_MIN_SPACING_FRACTION` | `0.4` | Minimum spacing between adjacent control-point $x$ positions as a fraction of uniform chordwise spacing (`0.05` = loose clustering; `0.35`–`0.50` = well-spread poles). |
| `AUTO_FIT_NOISE_MAX_MULTIPLIER` | `3.5` | Multiplier applied to the auto-estimated per-surface coordinate noise $\sigma$ (ppm) to relax `AUTO_FIT_TARGET_MAX_PPM` on noisy or low-precision `.dat` files (`eff_max = max(target_max_ppm, multiplier * sigma_ppm)`). |
| `AUTO_FIT_NOISE_RMS_MULTIPLIER` | `1.25` | Multiplier applied to $\sigma$ (ppm) to relax `AUTO_FIT_TARGET_RMS_PPM` (`eff_rms = max(target_rms_ppm, multiplier * sigma_ppm)`). |
| `AUTO_FIT_MIN_RELATIVE_IMPROVEMENT` | `0.12` | Minimum relative error reduction (`12%` in RMS, coherent max, or max error) required when adding a pole before stopping at the input noise floor. |

#### Curvature Guard Settings

Before accepting an added pole, `auto_fit_airfoil` checks both the leading-edge zone and the aft surface (`x >= 0.15`) so extra poles never chase coordinate jitter at the cost of curvature-comb ripples. If only one surface triggers a guard during a symmetric step and `AUTO_FIT_ALLOW_ASYMMETRIC` is `true`, that surface is frozen while the other can still refine.

| Key | Default | Description |
| --- | ---: | --- |
| `AUTO_FIT_AFT_TURN_PROMINENCE` | `0.05` | Minimum curvature reversal prominence (`1/chord`) counted as a distinct aft curvature oscillation turn. |
| `AUTO_FIT_MAX_TV_JUMP_RATIO` | `1.65` | Maximum allowed step-over-step ratio of aft curvature total variation when an extra oscillation turn appears without a large (`>= 35%`) error drop. |
| `AUTO_FIT_MAX_TV_JUMP_WITH_TURNS_RATIO` | `1.30` | Stricter aft curvature total-variation ratio limit when a surface already has `>= 2` aft turns and RMS error drops by less than `AUTO_FIT_GUARD_MIN_RMS_DROP`. |
| `AUTO_FIT_MAX_EXTRA_TURNS_TV_RATIO` | `1.25` | Aft total-variation ratio limit when a single pole bump introduces `>= 2` new oscillation turns near target accuracy. |
| `AUTO_FIT_GUARD_MIN_RMS_DROP` | `0.25` | Minimum relative RMS error drop (`25%`) required to justify mild aft curvature growth when multiple turns are present. |
| `AUTO_FIT_MAX_TE_CURVATURE_JUMP` | `3.0` | Maximum allowed step-over-step jump ratio in peak trailing-edge curvature (`x >= 0.85`, when `|kappa| > 5`) to prevent trailing-edge whip. |
| `AUTO_FIT_GUARD_MAX_REF_MULTIPLIER` | `4.0` | Caps the curvature guard's off-shape reference at `multiplier * AUTO_FIT_TARGET_MAX_PPM` (`400 ppm` by default) so inflated noise estimates on very coarse legacy `.dat` tables do not block early shape-capturing pole steps. |
| `AUTO_FIT_FWD_X_MIN` / `AUTO_FIT_FWD_X_MAX` | `0.0005` / `0.15` | Normalized chord window $[x_{\min}, x_{\max}]$ inspected by the scale-invariant leading-edge $\operatorname{asinh}(\kappa)$ monotonicity guard. |
| `AUTO_FIT_MAX_FWD_ASINH_EXCESS_TV` | `0.20` | Maximum tolerated non-monotonic excess total variation of $\operatorname{asinh}(\kappa)$ in the forward zone before flagging a leading-edge curvature dent. |
| `AUTO_FIT_FWD_ASINH_MIN_JUMP` | `0.15` | Minimum step-over-step increase in forward-zone $\operatorname{asinh}(\kappa)$ excess total variation required to trigger the leading-edge guard. |

## Background & Architecture

Airfoil coordinates from sources like the UIUC database are discrete point sets. Importing these directly into CAD software typically results in polylines or low-quality splines that introduce surface artifacts.

`airfoil-splines-core` owns coordinate parsing/normalization, automatic degree-5 exact-G3 fitting, normal-distance error metrics, fixed-x conversion, and BSP/DAT I/O. This app owns Qt controls, plotting, background jobs, import workflow, and DXF export.

`gui/fit_session.py` holds desktop fitting state; `gui/airfoil_model.py` bridges the source model to Qt signals. Workers operate on a candidate session and the GUI adopts it only after success, preserving the previous result if an operation fails.

## Tests

Run `python -m unittest discover -s tests -v` from the app folder after installing dependencies. The suite includes numerical integration and offscreen Qt tests for loading, automatic fitting, TE thickening, error comb calculation, and exports.

## License

MIT License
