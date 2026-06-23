# PyQt UI Porting Specification

Source implementation:

- Entry point: `qt_app.py`
- Main UI module: `trajectory_studio/app.py`
- Reusable UI helpers: `trajectory_studio/widgets.py`
- Visual theme: `trajectory_studio/theme.py`
- Background workers: `trajectory_studio/workers.py`
- Backend pipeline: `core/pipeline.py`
- Input loaders: `core/io_loaders.py`
- Converter backend: `hex_to_odometer.py`
- Overlay helpers: `overlay_compare.py`

This document describes the current PyQt6 UI exactly enough to port the interface and behavior into another codebase.

## Runtime Dependencies

Base UI requirements from `requirements-ui.txt`:

- `numpy>=1.23`
- `pandas>=1.5`
- `matplotlib>=3.6`
- `scipy>=1.9`: used only when the reconstruction "Refine heading with continuity smoother" option is enabled.
- `PyQt6>=6.6`
- `pyqtgraph>=0.13.4`
- `PyQt6-WebEngine>=6.6`
- `folium>=0.16`

Optional map behavior:

- The app imports `folium`, `QWebEngineSettings`, and `QWebEngineView`.
- If any import fails, `MAP_AVAILABLE = False`.
- When unavailable, the Overlay Compare Map tab remains visible but shows an install hint instead of a map.

Global app setup:

- App name: `IPIG Navigation & Trajectory Studio`
- Qt application name: same as app name.
- Qt organization name: `Trajectory Utility`
- `pyqtgraph` config: `antialias=True`, `foreground=PALETTE["ink"]`.
- Main window initial size: `1440 x 900`.
- Main window minimum size: `1100 x 720`.
- Main window stylesheet: result of `trajectory_studio.theme.stylesheet()`.
- Initial page: Reconstruction page, index 0.
- Initial status bar text: `Ready`.
- Initial page fade-in runs after 80 ms.

## Color Tokens

Use these exact tokens:

```json
{
  "canvas": "#F3F1EB",
  "surface": "#FBFAF6",
  "surface_alt": "#EEECE5",
  "ink": "#172230",
  "muted": "#66717D",
  "line": "#D8D5CC",
  "navy": "#193A55",
  "navy_hover": "#244B69",
  "amber": "#D98732",
  "amber_soft": "#F5E5D2",
  "green": "#2D765B",
  "green_soft": "#DDECE5",
  "red": "#A64B43",
  "red_soft": "#F3DEDB",
  "blue": "#477C9D"
}
```

Overlay Compare hard-coded line colors:

- Generated trajectory: `#B94842`
- Target route: `#356E9A`

Legacy standalone overlay colors in `overlay_compare.py` are different (`#c00000`, `#0050c0`), but the PyQt app uses the colors above.

## Global Stylesheet Contract

Apply these style rules, or equivalent styles, across the target UI.

Typography:

- Global font stack: `"Segoe UI Variable", "Aptos", "Segoe UI"`.
- Global font size: `10pt`.
- Global text color: `#172230`.
- Page title: object name `PageTitle`, `22pt`, weight `700`, color `ink`.
- Page subtitle: object name `PageSubtitle`, `10pt`, color `muted`.
- Section title: object name `SectionTitle`, `11pt`, weight `700`.
- Section hint and muted labels: object names `SectionHint` and `Muted`, `9pt`, color `muted`.
- Metric value: object name `MetricValue`, `18pt`, weight `700`, color `navy`.
- Metric label: object name `MetricLabel`, `8pt`, uppercase, color `muted`.
- Diagnostics/log text areas: `Cascadia Mono` or `Consolas`, `9pt`.

Main surfaces:

- `QMainWindow` and `QWidget#AppRoot`: background `canvas`.
- `QWidget#Sidebar`: background `navy`, no border.
- `QFrame#Panel`: background `surface`, 1 px solid `line`, 12 px radius.
- `QStatusBar`: background `surface`, top border 1 px `line`.
- `QToolTip`: background `ink`, white text, no border, padding 6 px.

Sidebar:

- Fixed width: 218 px.
- Brand label object name `Brand`: color `#F7F2E8`, `14pt`, weight `700`, letter spacing `0.4px`, word-wrapped.
- Nav buttons object name `NavButton`: transparent background, text `#DCE4E8`, no border, 8 px radius, padding `11px 14px`, left text alignment, weight `600`.
- Nav hover: background `rgba(255,255,255,0.08)`, text white.
- Nav active property `active="true"`: background `canvas`, text `navy`.
- Version label object name `Version`: color `#9FB0BA`, `8pt`.

Buttons:

- Default: background `surface_alt`, border 1 px `line`, radius 8 px, padding `8px 13px`, weight `600`.
- Hover: background `#E6E3DA`.
- Pressed: background `#DCD8CE`.
- Disabled: color `#9A9EA2`, background `#EDEBE5`.
- `PrimaryButton`: background `navy`, white text, border `navy`, padding `9px 16px`; hover background `navy_hover`.
- `AccentButton`: background `amber`, white text, border `amber`.
- `DangerButton`: text color `red`.

Inputs:

- `QLineEdit`, `QDoubleSpinBox`, `QSpinBox`, `QComboBox`: white background, 1 px solid `line`, 7 px radius, padding `7px 9px`, selection background `amber`, minimum height 20 px.
- Focus border: 1 px solid `blue`.
- Disabled input background: `surface_alt`, text `#92989D`.
- Combo drop-down: no border, width 24 px.

Checkboxes:

- Spacing: 8 px.
- Indicator: 17 x 17 px, 1 px solid `line`, 5 px radius, white background.
- Checked indicator: background and border `navy`.

Progress bars:

- Background `surface_alt`, no border, 4 px radius, height 8 px.
- Text invisible/transparent.
- Chunk: `amber`, 4 px radius.

Tabs:

- Pane: no border, transparent background.
- Tab: transparent background, muted text, padding `8px 13px`, bottom border 2 px transparent, weight `600`.
- Selected tab: text `navy`, bottom border `amber`.

Tables:

- `QTableWidget`: transparent background, no border, gridline `line`, alternate background `#F5F3ED`, selection background `amber_soft`.
- `QHeaderView::section`: background `surface_alt`, no border except bottom 1 px `line`, padding 8 px, weight `700`.

Text areas:

- `QPlainTextEdit`: background `#202B35`, text `#DDE5E8`, no border, 8 px radius, padding 8 px, monospace `9pt`.

Scroll areas:

- Generic `QScrollArea`: no border, transparent background.
- Wheel row scroll object name `WheelRowsScroll`: background `surface`, border 1 px `line`, 8 px radius.
- `WheelRowsScroll` viewport and `QWidget#WheelRowsHost`: background `surface`, color `ink`.
- Scrollbar vertical width and horizontal height: 11 px, transparent background, 2 px margin.
- Scrollbar handle: `#C4C0B7`, min length 28 px, 4 px radius; hover `#AAA69D`.

About panel:

- `QFrame#AboutPanel`: background `navy`, border 1 px `navy_hover`, 12 px radius.
- `AboutSectionTitle` inside AboutPanel: white, `12pt`, weight `700`.
- `AboutBody` inside AboutPanel: `#E4EBEF`, `9.5pt`, line-height approximately `1.45`.
- `AboutDivider` inside AboutPanel: `#49657A`, 1 px.

Overlay metrics banner:

- `QLabel#OverlayMetrics`: background `amber_soft`, text `#6F461E`, border 1 px `#E2C39F`, 8 px radius, padding `9px 12px`, weight `700`.

## Reusable UI Helpers

`panel(layout=None)`:

- Creates a `QFrame`.
- Object name: `Panel`.
- If no layout is supplied, creates `QVBoxLayout`.
- Layout margins: `18, 16, 18, 16`.
- Layout spacing: `12`.
- Sets layout on frame and returns frame.

`section_heading(title, hint=None)`:

- Returns a vertical layout.
- Spacing: 2.
- Adds label with text `title`, object name `SectionTitle`.
- If `hint` is provided, adds word-wrapped label with object name `SectionHint`.

`metric(label, value="-")`:

- Creates a frameless `QFrame`.
- Vertical layout margins: `0, 0, 18, 0`.
- Spacing: 1.
- First label: value text, object name `MetricValue`.
- Second label: title text, object name `MetricLabel`.
- Stores `value_label` on the returned frame for updates.
- Current code default value is an em dash; use `-` if the target codebase must stay ASCII.

`path_row(label, placeholder, browse_callback)`:

- Returns `(row_layout, edit)`.
- Row is horizontal, spacing 8.
- Left label has minimum width 120.
- Center is `QLineEdit` with placeholder.
- Right is `QPushButton("Browse")`.
- Button click calls `browse_callback(edit)`.
- Edit expands with stretch 1.

`_label(text, muted=False, wrap=False)`:

- Creates `QLabel(text)`.
- If `muted`, object name `Muted`.
- Sets word wrap according to `wrap`.

`status_dot(text, state="neutral")`:

- Returns `QLabel("dot  " + text)` where dot is a filled-circle glyph in current UI.
- Text selectable by mouse.
- Colors:
  - neutral `#87919A`
  - ok `#2D765B`
  - warn `#D98732`
  - error `#A64B43`
- Weight `600`.
- Current file contains mojibake for the dot in some text. In a port, use a real filled circle or an icon.

`fade_in(widget, duration=360, enabled=True)`:

- No-op if `enabled` is false.
- Applies `QGraphicsOpacityEffect`.
- Animates opacity from 0.0 to 1.0 over 360 ms.
- Easing: `QEasingCurve.Type.OutQuart`.
- On finish, clears graphics effect.
- Stores animation as `widget._fade_animation` to keep it alive.

## Plot Configuration Helper

`_configure_plot(plot, title="", x_label="", y_label="")`:

- Background: `surface`.
- Grid: x and y visible, alpha 0.16.
- Title: supplied title, color `ink`, size `11pt`.
- Bottom label: supplied x label, color `muted`.
- Left label: supplied y label, color `muted`.
- Bottom and left axis pen: `line`.
- Bottom and left axis text pen: `muted`.

## Main Window Layout

Class: `MainWindow(QMainWindow)`.

State:

- `motion_enabled = True`
- `nav_buttons = []`

Structure:

- Central root widget object name `AppRoot`.
- Root shell: horizontal layout, margins `0,0,0,0`, spacing `0`.
- Left child: sidebar.
- Right child: `QStackedWidget` containing these pages in order:
  1. `TrajectoryPage`
  2. `ConverterPage`
  3. `OverlayComparePage`
  4. `AboutPage`
- Status bar: `QStatusBar`, initial message `Ready`.

Sidebar:

- Widget object name `Sidebar`, fixed width 218.
- Vertical layout margins `16,24,16,18`, spacing 8.
- Brand label text:

```text
IPIG NAVIGATION
TRAJECTORY STUDIO
```

- Brand word-wrapped.
- Add spacing 24 after brand.
- Nav buttons:
  - `Reconstruction`, tooltip `Ctrl+1`, page index 0.
  - `Data preparation`, tooltip `Ctrl+2`, page index 1.
  - `Overlay compare`, tooltip `Ctrl+3`, page index 2.
  - `About`, tooltip `Ctrl+4`, page index 3.
- Each nav button:
  - `QPushButton`
  - object name `NavButton`
  - property `active=False` initially
  - click calls `_navigate(page_index)`
  - added to `nav_buttons`
- Stretch.
- Motion toggle:
  - `QCheckBox("Interface motion")`
  - checked true
  - inline stylesheet `color: #DCE4E8;`
  - toggled calls `_set_motion`
- Version label:
  - text `Desktop preview - 0.1` in this spec; source uses a middle dot.
  - object name `Version`.

Shortcuts:

- Add `QAction` for each of `Ctrl+1`, `Ctrl+2`, `Ctrl+3`, `Ctrl+4`.
- Each action navigates to corresponding page.

Navigation behavior:

- Set stacked page index.
- For every nav button, set property `active` to true only for selected page.
- Re-polish each button after property change.
- Fade in current page if motion is enabled.

Motion toggle behavior:

- Updates `motion_enabled`.
- Status bar shows `Interface motion enabled` if true, else `Reduced motion enabled`, for 3000 ms.

## Page 1: Trajectory Reconstruction

Class: `TrajectoryPage(QWidget)`.

Initial state:

- `detection = {"imu": None, "odometers": [], "markers": None}`
- `result = None`
- `thread = None`
- `worker = None`

Root layout:

- `QVBoxLayout`
- Margins `26,22,26,22`
- Spacing `16`

Header:

- Horizontal layout.
- Left title box: vertical layout, spacing 2.
- Title: `Trajectory reconstruction`, object name `PageTitle`.
- Subtitle: `Turn synchronized sensor runs into an anchored horizontal path.`, object name `PageSubtitle`.
- Stretch.
- Buttons:
  - `Reset views`: tooltip `Fit the trajectory and attitude plots to their full data extents.`, click `reset_plot_views`.
  - `Export attitude`: disabled initially, click `export_attitude`.
  - `Export trajectory`: object name `AccentButton`, disabled initially, click `export_trajectory`.

Main body:

- `QSplitter(Qt.Horizontal)`.
- Children not collapsible.
- Left: controls scroll.
- Right: workspace.
- Sizes: `[390, 850]`.

### Reconstruction Controls

Controls are inside a `QScrollArea`:

- Widget resizable true.
- Horizontal and vertical scroll policies: `ScrollBarAsNeeded`.
- Minimum width 350.
- Maximum width 470.
- Content layout margins `0,0,10,0`.
- Content spacing 12.

Panel 1: Input run

- Section heading:
  - Title: `1 - Input run` in this spec; source uses a middle-dot separator.
  - Hint: `Choose a folder containing one IMU CSV, one or more odometers, and marker fixes.`
- Folder row:
  - Read-only `QLineEdit`.
  - Placeholder: `No input folder selected`.
  - `QPushButton("Select folder")`, object name `PrimaryButton`, click `select_folder`.
- File status vertical layout spacing 5:
  - `imu_status = status_dot("IMU not detected")`
  - `odo_status = status_dot("Odometers not detected")`
  - `marker_status = status_dot("Markers not detected")`

Panel 2: Run configuration

- Section heading:
  - Title: `2 - Run configuration`
  - Hint: `Defaults suit the current processing pipeline and can be adjusted per run.`
- `QFormLayout`, spacing 9.
- Launcher latitude:
  - `QDoubleSpinBox`
  - Range `-90` to `90`
  - Decimals `7`
  - Special value text: `Auto`
  - Initial value `-90`
  - Logic: value exactly equal to minimum means `latitude_deg=None`; otherwise pass the numeric value.
- IMU forward axis:
  - `QComboBox`
  - Items: `+X`, `+Y`, `-X`, `-Y`
- Refine heading:
  - `QCheckBox("Refine heading with continuity smoother")`
  - Tooltip: `Uses SciPy for a smoother marker-to-marker heading correction.`
  - Initial unchecked.

Panel 3: Wheel calibration

- Section heading:
  - Title: `3 - Wheel calibration`
  - Hint: `Set the number of wheels, then calibrate each wheel independently.`
- Count row:
  - `QLabel("Number of wheels")`
  - `QSpinBox`
  - Range `1` to `32`
  - Initial `1`
  - Tooltip: `This must match the number of odometer files detected in the input folder.`
  - Value changed calls `_rebuild_wheel_rows`
  - Stretch after spinbox.
- Header grid:
  - Margins `4,0,15,0`.
  - Horizontal spacing 6.
  - Header columns:
    - `Wheel / odometer`: min width 112, max width 145.
    - `Diameter (mm)`: fixed width 96.
    - `Counts / rev`: fixed width 96.
  - Header stylesheet: color `ink`, transparent background, `9pt`, weight `700`.
- Wheel rows scroll:
  - `QScrollArea`, object name `WheelRowsScroll`.
  - Widget resizable true.
  - Horizontal scrollbar always off.
  - Vertical scrollbar as needed.
  - Minimum height 155.
  - Maximum height 290.
  - Host widget object name `WheelRowsHost`.
  - Host auto-fill background true.
  - Host grid layout:
    - Size constraint `SetMinAndMaxSize`
    - Margins `4,4,4,4`
    - Horizontal spacing 6
    - Vertical spacing 7
- Detection hint label:
  - Initial text `Select an input folder to detect odometers.`
  - Muted, word-wrapped.
- Dynamic wheel row behavior:
  - Preserve previous spinbox values while rebuilding.
  - Clear old widgets with `deleteLater`.
  - For each row from 0 to `wheel_count - 1`:
    - Name label text is detected odometer file basename if available, else `Wheel {row+1}`.
    - Name label tooltip equals name.
    - Name label min width 112, max width 145.
    - Name label stylesheet: color `ink`, weight `600`.
    - Diameter spin:
      - `QDoubleSpinBox`
      - Range `0.01` to `5000.0`
      - Decimals `3`
      - Fixed width 96
      - Button symbols `NoButtons`
      - Initial preserved value, else `125.0`
      - Tooltip `Wheel diameter in millimetres`
    - Counts spin:
      - `QDoubleSpinBox`
      - Range `0.001` to `1000000.0`
      - Decimals `3`
      - Fixed width 96
      - Button symbols `NoButtons`
      - Initial preserved value, else `4.0`
      - Tooltip `Odometer counts per full wheel revolution`
    - Add to grid columns 0, 1, 2.
  - Column stretches 0, 1, 2 all set to 0.
  - Row stretch at `wheel_count` set to 1.

Panel 4: Run action

- `QPushButton("Run reconstruction")`
  - Object name `PrimaryButton`
  - Click `run_reconstruction`
- `QProgressBar`
  - Range `0` to `1000`
  - Initial `0`
- Progress label:
  - Initial `Ready`
  - Muted, wrapped.

### Reconstruction Workspace

Workspace root:

- `QWidget`
- Vertical layout margins `0,0,0,0`
- Spacing 12.

Metrics panel:

- Panel containing horizontal layout.
- Four metric widgets:
  - `Path length`
  - `Markers`
  - `Method`
  - `Median scale`
- Stretch after metrics.

Chart panel:

- Panel containing vertical layout.
- `QTabWidget` with 3 tabs:

Tab 1: `Trajectory`

- `pyqtgraph.PlotWidget`
- `_configure_plot(title="Trajectory preview", x_label="East (m)", y_label="North (m)")`
- Viewbox aspect locked true.
- Menu enabled true.
- Legend offset `(14,14)`.

Tab 2: `Attitude`

- Host widget with vertical layout.
- Host layout margins `0,8,0,0`.
- `pyqtgraph.PlotWidget`
- `_configure_plot(title="Attitude profile", x_label="Time (s)", y_label="Angle (degrees)")`
- Legend offset `(14,14)`.

Tab 3: `Diagnostics`

- `QPlainTextEdit`
- Read-only true.
- Placeholder: `Alignment, origin, wheel-scale, and processing diagnostics will appear here.`

### Reconstruction Input Detection

`select_folder`:

- Opens folder dialog titled `Select trajectory input folder`.
- If cancelled, return.
- Writes path into folder edit.
- Calls `core.io_loaders.autodetect(folder)`.
- Calls `_show_detection()`.
- Calls `_populate_wheels()`.
- If markers were detected, attempts `io.load_markers_latlon(marker_path)` and sets launcher latitude to first marker latitude.
- On marker load failure, shows warning with title `Marker validation` and exception text.

`io.autodetect(folder)` rules:

- Scans `*.csv`.
- IMU path: first CSV whose basename contains `ins` or `imu`.
- Odometers: sorted CSVs whose basename contains `odom` or matches regex `odo`.
- Markers:
  1. First CSV whose basename contains both `gps` and `marker`.
  2. Else first CSV whose basename contains both `marker` and `latlon`.
  3. Else any CSV whose basename contains `marker` and whose header has latitude and longitude columns.
- Returns `dict(imu=..., odometers=[...], markers=...)`.

Detection status rendering:

- For each input group, normalize non-list path to single-item list.
- If found:
  - Text: `dot  {prefix}: {comma-separated basenames}`
  - Stylesheet: color `green`, weight `600`.
- If not found:
  - Text: `dot  {prefix}: not found`
  - Stylesheet: color `red`, weight `600`.

Wheel population:

- If no odometers:
  - Hint text `No odometers detected in the selected folder.`
  - Hint color `red`.
  - Return.
- Else:
  - Set wheel count to number of odometers.
  - Rebuild wheel rows.
  - Hint text `{N} odometer(s) detected: {basenames}`
  - Hint color `muted`.

### Reconstruction Execution

Validation before run:

- Missing inputs are collected from absent IMU, absent odometers, absent markers.
- If any missing, warning:
  - Title: `Missing input data`
  - Body: `Required files not found: {comma-separated missing}`
- Wheel count must equal detected odometer count.
- If mismatch, warning:
  - Title: `Wheel count mismatch`
  - Body: `{detected} odometer file(s) were detected, but {configured} wheel row(s) are configured. Set the wheel count to match the detected odometers.`

Config construction:

- `wheel_diameters_m`: per-row diameter spin value divided by 1000.
- `counts_per_rev`: per-row counts spin value.
- `latitude_deg`: `None` when latitude spin equals its minimum (`-90`), else spin value.
- `forward_axis`: selected combo text.
- `refine_heading`: refine checkbox checked state.
- `Config` fields:
  - `imu_path`
  - `odometer_paths`
  - `markers_path`
  - `wheel_diameters_m`
  - `counts_per_rev`
  - `latitude_deg`
  - `forward_axis`
  - `refine_heading`

Worker threading:

- Set running true.
- Progress bar to 0.
- Progress label `Preparing reconstruction...` in this spec; source uses ellipsis glyph.
- Create `QThread(self)`.
- Create `TrajectoryWorker(config)`.
- Move worker to thread.
- Connections:
  - `thread.started -> worker.run`
  - `worker.progress -> _on_progress`
  - `worker.finished -> _on_result`
  - `worker.failed -> _on_failure`
  - `worker.finished -> thread.quit`
  - `worker.failed -> thread.quit`
  - `thread.finished -> worker.deleteLater`
  - `thread.finished -> thread.deleteLater`
- Start thread.

Running state:

- Disable run button, folder edit, wheel count spinbox, wheel rows scroll.
- Button text while running: `Reconstructing...`.
- Button text when idle: `Run reconstruction`.

Progress handler:

- Progress value = `clamp(int(fraction * 1000), 0, 1000)`.
- Progress label = message.
- Status bar = message.

Success handler:

- Store result.
- Set running false.
- Progress bar to 1000.
- Progress label `Reconstruction complete`.
- Enable `Export trajectory`.
- Enable `Export attitude` only if `result.get("attitude")` is truthy.
- Render result.
- Status bar `Reconstruction complete` for 5000 ms.
- Fade in metrics panel if motion enabled.

Failure handler:

- Set running false.
- Progress bar to 0.
- Progress label `Reconstruction failed`.
- Status bar `Reconstruction failed` for 5000 ms.
- Critical dialog:
  - Title `Reconstruction failed`
  - Body full traceback/details.

### Reconstruction Result Rendering

Input result shape from `core.pipeline.run`:

```python
{
  "trajectory": {
    "t": array,
    "N": array,
    "E": array,
    "lat": array,
    "lon": array
  },
  "markers": {
    "t": array,
    "N": array,
    "E": array,
    "lat": array,
    "lon": array,
    "alt": array,
    "label": array
  },
  "attitude": {
    "t": array,
    "roll": array,
    "pitch_gyro": array,
    "pitch": array,
    "grade_survey": array,
    "yaw": array
  },
  "diagnostics": {
    "length_m": float,
    "n_markers": int,
    "method": "smoother" or other,
    "scale_med": float,
    "scale_min": float,
    "scale_max": float,
    "gyro_bias_dph": [float, float, float],
    "align_ok": bool,
    "align_window": [float, float],
    "roll_deg": float,
    "pitch_deg": float,
    "align_note": str,
    "lat0": float,
    "lon0": float
  }
}
```

Trajectory plot:

- Downsample step: `max(1, len(trajectory["N"]) // 12000)`.
- Clear plot.
- Re-add legend offset `(14,14)`.
- Plot:
  - x: `trajectory["E"][::step]`
  - y: `trajectory["N"][::step]`
  - pen: `navy`, width 2
  - name: `Reconstructed path`
- Marker scatter:
  - x: `markers["E"]`
  - y: `markers["N"]`
  - symbol `t1`
  - size 11
  - brush `amber`
  - pen `surface`, width 1
  - name `Magnetic markers`
- Enable auto range.

Attitude plot:

- Clear plot.
- Re-add legend offset `(14,14)`.
- If attitude exists:
  - Downsample step: `max(1, len(attitude["t"]) // 14000)`.
  - x: `attitude["t"][::att_step]`
  - Plot angles in degrees:
    - `roll`, color `blue`, label `Roll`, width 1.4.
    - `pitch`, color `green`, label `Pitch`, width 1.4.
    - `yaw`, color `amber`, label `Yaw`, width 1.4.

Metrics:

- Path length: `diagnostics["length_m"] / 1000` formatted `{:.2f} km`.
- Markers: `diagnostics["n_markers"]` as string.
- Method: `Smoother` if `diagnostics.get("method") == "smoother"`, else `Rigid`.
- Median scale: `diagnostics["scale_med"]` formatted `{:.4f}`.

Diagnostics text:

```text
ALIGNMENT
Status             {confirmed if align_ok else review required}
Window             {align_window[0]:.1f} - {align_window[1]:.1f} s
Roll / pitch       {roll_deg:.3f} deg / {pitch_deg:.3f} deg
Gyro bias          [{comma-separated gyro_bias_dph values with 3 decimals}] deg/hour
Note               {align_note or No alignment warnings.}

RECONSTRUCTION
Method             {method or rigid}
Path length        {length_m / 1000:.3f} km
Marker count       {n_markers}
Scale min / med / max  {scale_min:.4f} / {scale_med:.4f} / {scale_max:.4f}

ORIGIN
Latitude           {lat0:.7f}
Longitude          {lon0:.7f}
```

The source uses degree symbols and an en dash; use those if Unicode is acceptable in the target.

Reset views:

- `trajectory_plot.enableAutoRange()`.
- `attitude_plot.enableAutoRange()`.
- Status bar `Plot views reset` for 3000 ms.

### Trajectory Export

Dialog:

- `ExportDialog(QDialog)`
- Window title: `Export trajectory`
- Minimum width: 360.
- Vertical layout.
- Section heading:
  - Title `Coordinate format`
  - Hint `The exported path is sampled at approximately one point per metre.`
- Format combo items:
  - Visible `Latitude / Longitude`, data `latlong`.
  - Visible `North / East (NED)`, data `ned`.
  - Visible `Both coordinate systems`, data `both`.
- Dialog buttons: Save and Cancel.
- Save accepts; Cancel rejects.

Export flow:

- Return immediately if no result.
- Show dialog; if rejected, return.
- Save file dialog:
  - Title `Save trajectory CSV`
  - Default filename `trajectory.csv`
  - Filter `CSV files (*.csv)`
- If cancelled, return.
- Compute cumulative horizontal distance:
  - `distance = [0] + cumsum(hypot(diff(N), diff(E)))`
- Sample approximately every meter:
  - `indices = unique(searchsorted(distance, arange(0, distance[-1], 1.0)))`
  - Keep indices `< len(north)`.
  - If no indices, use all rows.
- Always include `Time_s`.
- If mode `latlong` or `both`, include `Latitude`, `Longitude`.
- If mode `ned` or `both`, include `North_m`, `East_m`.
- Write CSV with pandas, no index.
- Status bar: `Saved {row_count:,} points` for 5000 ms.

### Attitude Export

Flow:

- Return if no result or no attitude.
- Save file dialog:
  - Title `Save attitude CSV`
  - Default filename `attitude.csv`
  - Filter `CSV files (*.csv)`
- If cancelled, return.
- Sample approximately every second:
  - `indices = unique(searchsorted(t, arange(t[0], t[-1], 1.0)))`
  - Keep indices `< len(t)`.
  - If no indices, use all rows.
- Columns:
  - `Time_s`
  - `roll_deg = degrees(attitude["roll"])`
  - `pitch_gyro_deg = degrees(attitude["pitch_gyro"])`
  - `pitch_deg = degrees(attitude["pitch"])`
  - `grade_survey_deg = degrees(attitude["grade_survey"])`
  - `yaw_deg = degrees(attitude["yaw"]) % 360.0`
- Write CSV with pandas, no index.
- Status bar: `Saved {len(indices):,} attitude rows` for 5000 ms.

## Page 2: Data Preparation

Class: `ConverterPage(QWidget)`.

Initial state:

- `thread = None`
- `worker = None`
- `output_dir = None`

Root layout:

- `QVBoxLayout`
- Margins `26,22,26,22`
- Spacing `16`

Header:

- Vertical layout, spacing 2.
- Title: `Data preparation`, object name `PageTitle`.
- Subtitle: `Build trajectory-ready CSV inputs from field exports and raw files.`, object name `PageSubtitle`.

Main body:

- `QSplitter(Qt.Horizontal)`.
- Children not collapsible.
- Left: form scroll.
- Right: log panel.
- Sizes: `[590, 620]`.

### Data Preparation Form

Form scroll:

- Widget resizable true.
- Horizontal and vertical scroll policies: `ScrollBarAsNeeded`.
- Content layout margins `0,0,10,0`.
- Spacing 12.

Panel 1: Outputs to build

- Section heading:
  - Title `Outputs to build`
  - Hint `Select only the source types available for this run.`
- Three checked checkboxes by default:
  - `Odometer CSVs from ODO HEX files`
  - `Magnetic markers from an Excel workbook`
  - `INS CSV from an exported CSV or INLB HEX`
- Each toggled signal calls `_sync_enabled`.

Panel 2: Source files

- Section heading title: `Source files`.
- Four `path_row` rows:
  - Label `ODO HEX folder`, placeholder `Folder containing ODO_*.hex`, browse callback `_pick_directory`.
  - Label `Marker workbook`, placeholder `MM list workbook (.xlsx)`, browse callback `_pick_excel`.
  - Label `INS source`, placeholder `ins_data.csv or INLB .hex`, browse callback `_pick_ins`.
  - Label `Output folder`, placeholder `Folder for generated CSV files`, browse callback `_pick_directory`.

Directory picker behavior:

- Opens folder dialog titled `Select folder`.
- Writes selected path into the row edit.
- If the edited row is `odo_dir` and output folder is empty:
  - Set output folder to `{parent of ODO folder}/app_input`.
  - Find candidates in ODO folder matching `*[mM][mM]*.xls*`.
  - If any candidate and marker file field is empty, set marker file to first candidate.

Excel picker behavior:

- Opens file dialog:
  - Title `Select marker workbook`
  - Filter `Excel workbooks (*.xlsx *.xls)`

INS picker behavior:

- Opens file dialog:
  - Title `Select INS source`
  - Filter `INS source (*.csv *.hex);;All files (*)`

Panel 3: Odometer calibration

- Section heading:
  - Title `Odometer calibration`
  - Hint `Use a single diameter for all wheels or enter three comma-separated values.`
- `QFormLayout`.
- Wheel diameter:
  - `QLineEdit("126.6")`
  - Placeholder `126.6 or 126.6, 126.6, 126.6`
- Magnets per wheel:
  - `QLineEdit("8, 8, 8")`
- Sample rate:
  - `QDoubleSpinBox`
  - Range `1` to `100000`
  - Decimals `2`
  - Value `2000`
  - Suffix ` Hz`
- This whole panel is stored as `calibration_panel` and disabled when ODO checkbox is unchecked.

Panel 4: Actions

- Button row:
  - `Build input dataset`
    - Object name `PrimaryButton`
    - Click `run_conversion`
  - `Open output folder`
    - Disabled initially
    - Click `open_output`
- Status label:
  - Text `Ready`
  - Muted, wrapped.

### Data Preparation Log

Panel with vertical layout:

- Section heading:
  - Title `Processing log`
  - Hint `Conversion details and generated filenames are recorded here.`
- `QPlainTextEdit`
  - Read-only true.
  - Placeholder `The conversion log will appear here.`
  - Stretch 1.

### Data Preparation Enable/Disable Rules

`_sync_enabled`:

- `odo_dir` enabled iff ODO checkbox checked.
- `marker_file` enabled iff marker checkbox checked.
- `ins_file` enabled iff INS checkbox checked.
- `calibration_panel` enabled iff ODO checkbox checked.

Note: The Browse buttons created by `path_row` are not directly stored, so only the line edits are disabled in current code.

### Data Preparation Execution

Build validation:

- Determine steps from checked boxes:
  - ODO -> `"odo"`
  - marker -> `"mm"`
  - INS -> `"ins"`
- If no steps:
  - Warning title `Nothing selected`
  - Body `Select at least one output to build.`
- If output folder is blank:
  - Warning title `Output folder`
  - Body `Choose an output folder.`

Params passed to `ConverterWorker`:

```python
{
  "steps": steps,
  "out_dir": out_dir_text_stripped,
  "rate": sample_rate_value,
  "odo_dir": odo_dir_text_stripped,
  "mm_xlsx": marker_file_text_stripped_or_None,
  "ins_csv": None,
  "inlb_hex": None,
  "diameters_m": only_when_odo_enabled,
  "magnets": only_when_odo_enabled
}
```

Calibration parsing:

- Uses `hex_to_odometer.parse_triplet(text, label)`.
- Diameter values are parsed in millimetres, then divided by 1000 for metres.
- Magnets remain parsed numeric values.
- Parse errors show warning:
  - Title `Invalid calibration`
  - Body exception text.

INS source:

- If INS step enabled and selected path lowercases to `.hex`, set `inlb_hex`.
- Else set `ins_csv`.

Worker threading:

- `output_dir = abspath(params["out_dir"])`.
- Clear log.
- Set running true.
- Status label `Preparing conversion...`.
- Create `QThread(self)` and `ConverterWorker(params)`.
- Move worker to thread.
- Connections:
  - `thread.started -> worker.run`
  - `worker.log -> log.appendPlainText`
  - `worker.status -> _on_status`
  - `worker.finished -> _on_complete`
  - `worker.failed -> _on_failure`
  - `worker.finished -> thread.quit`
  - `worker.failed -> thread.quit`
  - `thread.finished -> worker.deleteLater`
  - `thread.finished -> thread.deleteLater`
- Start thread.

Running state:

- Disable build button.
- Button text while running: `Building dataset...`.
- Button text when idle: `Build input dataset`.

Status handler:

- Status label = message.
- Main status bar = message.

Success:

- Set running false.
- Enable open output button.
- Status label `Dataset is ready for reconstruction`.
- Main status bar `Data preparation complete` for 5000 ms.
- Fade in log if motion enabled.

Failure:

- Set running false.
- Status label `Conversion failed`.
- Append to log:

```text

ERROR
{traceback/details}
```

- Critical dialog title `Conversion failed`, body details.

Open output:

- If `output_dir` set, call `os.startfile(output_dir)`.
- On non-Windows target, replace this with platform equivalent.

### Converter Backend Contract

`ConverterWorker.run` calls `hex_to_odometer.run_pipeline(params, log=..., status=...)`.

`run_pipeline`:

- Creates output directory.
- Logs output folder and steps/rate.
- If `"odo"`:
  - `find_hex_files(odo_dir)` finds `.hex` files excluding basenames containing `merged`, sorted naturally.
  - If none, raises `FileNotFoundError("No *.hex in {odo_dir}")`.
  - Converts to exactly three CSVs: `odometer_1_data.csv`, `odometer_2_data.csv`, `odometer_3_data.csv`.
- If `"mm"`:
  - Requires existing marker workbook path.
  - Converts markers to `gps_magnetic_markers.csv`.
- If `"ins"`:
  - If `ins_csv` exists, reformats to `ins_data.csv`.
  - Else if `inlb_hex` exists, parses to `ins_data.csv`.
  - Else raises `FileNotFoundError("INS: provide an exported ins_data.csv or an INLB hex")`.
- Final status `Done.`
- Final log includes `All requested steps complete. Point app.py at: {out_dir}`.

## Page 3: Overlay Compare

Class: `OverlayComparePage(QWidget)`.

Class constants:

- `GENERATED_COLOR = "#B94842"`
- `TARGET_COLOR = "#356E9A"`

Initial state:

- `generated = None`
- `target = None`
- `load_thread = None`
- `load_worker = None`
- `plotted = False`

Root layout:

- `QVBoxLayout`
- Margins `26,22,26,22`
- Spacing `16`

Header:

- Horizontal layout.
- Left title box: vertical layout, spacing 2.
- Title: `Overlay compare`, object name `PageTitle`.
- Subtitle: `Compare a reconstructed trajectory with a reference or surveyed route.`, object name `PageSubtitle`.
- Stretch.
- Buttons:
  - `Reset view`: tooltip `Fit the active comparison to the plot area.`, click `reset_plot_view`.
  - `Save comparison`: object name `AccentButton`, disabled initially, click `save_image`.

Main body:

- `QSplitter(Qt.Horizontal)`.
- Children not collapsible.
- Left: controls scroll.
- Right: workspace tabs.
- Sizes: `[390, 850]`.

### Overlay Controls

Scroll:

- Widget resizable true.
- Horizontal and vertical scroll policies: `ScrollBarAsNeeded`.
- Minimum width 350.
- Maximum width 470.
- Content layout margins `0,0,10,0`.
- Spacing 12.

Panel 1: Comparison sources

- Section heading:
  - Title `Comparison sources`
  - Hint `Both files require latitude and longitude columns. Column names are matched flexibly.`
- Button `Select generated trajectory`
  - Object name `PrimaryButton`
  - Click `select_file("generated")`
- Generated status:
  - Text `No generated CSV selected`
  - Muted, wrapped
  - Inline color `GENERATED_COLOR`
- Button `Select target route`
  - Default button style
  - Click `select_file("target")`
- Target status:
  - Text `No target CSV selected`
  - Muted, wrapped
  - Inline color `TARGET_COLOR`
- There is 5 px spacing between generated and target controls.

Panel 2: Display configuration

- Section heading title `Display configuration`.
- Muted label `Plot mode`.
- `QButtonGroup` for mode radios:
  - `Overlay both paths`
    - property `modeValue="both"`
    - checked initially.
  - `Generated trajectory only`
    - property `modeValue="generated"`
  - `Target route only`
    - property `modeValue="target"`
  - Each toggled calls `_on_option_changed`.
- Spacing 6.
- Muted label `Coordinate view`.
- `QButtonGroup` for coordinate radios in a horizontal row:
  - `Metric`
    - checked initially.
  - `Latitude / longitude`
  - Both toggled call `_on_option_changed`.
  - Add stretch after radios.
- Checkbox:
  - `Show deviation metrics`
  - Initial unchecked.
  - Toggled calls `_on_option_changed`.
  - Enabled only in overlay-both mode.

Panel 3: Plot action

- `QPushButton("Plot comparison")`
  - Object name `PrimaryButton`
  - Disabled initially.
  - Click `plot_comparison`.
- `QProgressBar`
  - Range `0` to `1`
  - Value `0`
  - Text visible false.
  - During loading, range changes to `0,0` for indeterminate.
- Status label:
  - Initial `Load both CSV files to begin.`
  - Muted, wrapped.

Panel 4: Comparison summary

- Section heading:
  - Title `Comparison summary`
  - Hint `Path coverage, endpoints, and optional deviation statistics.`
- `QPlainTextEdit`
  - Read-only true.
  - Minimum height 240.
  - Placeholder `Load the required files and plot the comparison to view its summary.`

### Overlay Workspace

Returns a `QTabWidget` with two tabs.

Tab 1: `Chart`

- Panel with vertical layout.
- `pyqtgraph.PlotWidget`.
- `_configure_plot(title="Trajectory overlay", x_label="East (m)", y_label="North (m)")`.
- Viewbox aspect locked true.
- Menu enabled true.
- Legend offset `(14,14)`.
- Add plot with stretch 1.
- Metrics banner:
  - `QLabel`
  - Object name `OverlayMetrics`
  - Initially hidden.
  - Added below chart.

Tab 2: `Map`

- Panel with vertical layout.
- `_map_html_path = None`.
- If `MAP_AVAILABLE`:
  - `map_view = QWebEngineView()`.
  - Minimum height 360.
  - Web settings:
    - `LocalContentCanAccessRemoteUrls = True`.
    - `LocalContentCanAccessFileUrls = True`.
  - Add map view with stretch 1.
  - Show placeholder HTML.
- If unavailable:
  - `map_view = None`.
  - Center-aligned muted wrapped label with text:

```text
The interactive map needs extra packages.
Install them with:
    pip install folium PyQt6-WebEngine
then restart Trajectory Studio.
```

Map placeholder HTML:

- A minimal full-height centered page with sans-serif font, color `#888`, text:
  `Plot a comparison to see the trajectories on a map.`

### Overlay File Loading

`select_file(kind)`:

- Dialog title:
  - Generated: `Select generated trajectory CSV`.
  - Target: `Select target route CSV`.
- File dialog filter: `CSV files (*.csv);;All files (*)`.
- If cancelled, return.
- `_set_loading(True, "Reading {basename}...")`.
- Create `QThread(self)` and `OverlayLoadWorker(kind, path)`.
- Connections:
  - `load_thread.started -> load_worker.run`
  - `load_worker.progress -> _on_load_progress`
  - `load_worker.finished -> _on_loaded`
  - `load_worker.failed -> _on_load_failure`
  - `load_worker.finished -> load_thread.quit`
  - `load_worker.failed -> load_thread.quit`
  - `load_thread.finished -> load_worker.deleteLater`
  - `load_thread.finished -> load_thread.deleteLater`
- Start thread.

`OverlayLoadWorker.run` calls `overlay_compare.load_latlon(path, progress_cb=...)`.

CSV loading contract:

- Reads header from CSV.
- Column matching is flexible using normalized names.
- Latitude candidates: `Latitude_deg`, `Latitude`, `lat`.
- Longitude candidates: `Longitude_deg`, `Longitude`, `lon`, `lng`.
- If missing, raises with filename and available columns.
- Reads only lat/lon columns in chunks of 400000 rows.
- Emits progress `Reading {basename}... ({total:,} rows)`.
- Coerces to float.
- Drops rows with non-finite lat/lon.
- Requires at least 2 valid rows.
- If more than 20000 rows, subsamples to at most 20000 evenly spaced rows, keeping first and last.
- Returns:

```python
{
  "lat": np.ndarray,
  "lon": np.ndarray,
  "name": basename,
  "latcol": actual_lat_column,
  "loncol": actual_lon_column
}
```

Load progress:

- Status label and main status bar are set to message.

Loaded handler:

- Feedback text:

```text
{data["name"]}
{len(data["lat"]):,} points - {data["latcol"]} / {data["loncol"]}
```

- Source uses a middle dot between point count and columns.
- If kind generated, set `generated` and generated status.
- Else set `target` and target status.
- `_set_loading(False, "Ready to plot." if _can_plot() else "Load the required CSV.")`.
- `_sync_controls()`.

Load failure:

- `_set_loading(False, "Could not load CSV.")`.
- Critical dialog:
  - Title `Could not load CSV`
  - Body details.

Loading state:

- Disable generated button, target button.
- Disable plot button if loading or `_can_plot()` false.
- Set status label to message.
- If loading: progress range `0,0` indeterminate.
- Else:
  - progress range `0,1`
  - progress value `1` if either generated or target is loaded, else `0`.

Mode logic:

- `_mode()` returns checked radio property `modeValue`, default `both`.
- `_can_plot()`:
  - `generated` mode: generated exists.
  - `target` mode: target exists.
  - `both`: both exist.
- `_sync_controls()`:
  - Metrics checkbox enabled iff mode is `both`.
  - If not overlay mode, uncheck metrics.
  - Plot button enabled iff `_can_plot()`.
  - If cannot plot, status label `Load the CSV file(s) required by this plot mode.`
- `_on_option_changed()`:
  - Sync controls.
  - If already plotted and can plot, immediately replot.

### Overlay Plotting

Shared NED conversion:

- Origin source is generated if loaded, else target.
- Origin lat/lon = first point of source.
- Convert generated and target lat/lon independently to NED using common origin.
- Return `(generated_ne, target_ne)` where each is `(north_array, east_array)` or `None`.
- This preserves real start offset between paths.

`_draw_path(data, coordinates, color, label, degree, annotate)`:

- If degree:
  - x = longitude.
  - y = latitude.
- Else:
  - coordinates are `(north, east)`.
  - x = east.
  - y = north.
- Plot line:
  - pen color given, width 2.
  - legend name label.
- Start marker:
  - `ScatterPlotItem`
  - x/y first point.
  - symbol `o`
  - size 11
  - brush `surface`
  - pen given color, width 2.
- End marker:
  - symbol `s`
  - otherwise same.
- If annotate:
  - Add `TextItem("start", color=color, anchor=(0,1))` at first point.
  - Add `TextItem("end", color=color, anchor=(0,1))` at last point.

`plot_comparison()`:

- If cannot plot:
  - Status label `Load the CSV file(s) required by this plot mode.`
  - Return.
- Imports `_polyline_length` and `cross_track` from `overlay_compare`.
- Determine:
  - `mode`
  - `need_generated = mode in ("both", "generated")`
  - `need_target = mode in ("both", "target")`
  - `generated_ne, target_ne = _shared_ned()`
  - `degree = view_degree.isChecked()`
- Clear plot and re-add legend offset `(14,14)`.
- If degree view:
  - Concatenate displayed latitudes.
  - Mean latitude = mean of displayed lats.
  - Ratio = `1.0 / max(cos(radians(mean_latitude)), 1e-6)`.
  - `setAspectLocked(True, ratio=ratio)`.
  - Bottom label `Longitude (degrees)`.
  - Left label `Latitude (degrees)`.
- Else metric view:
  - `setAspectLocked(True, ratio=1.0)`.
  - Bottom label `East (m)`.
  - Left label `North (m)`.
- Draw generated if needed:
  - Color generated.
  - Label `Generated trajectory`.
  - Annotate true.
- Draw target if needed:
  - Color target.
  - Label `Target route`.
  - Annotate true only when generated is not also drawn.
- Plot titles:
  - `generated`: `Generated trajectory`.
  - `target`: `Target route`.
  - `both`: `Generated trajectory vs target route`.
- Enable auto range.

Deviation metrics:

- Only when mode is `both` and metrics checkbox checked.
- Distances: `cross_track(generated_ne, target_ne)`.
- Metrics:
  - mean = `mean(distances)`
  - rms = `sqrt(mean(distances ** 2))`
  - max = `max(distances)`
  - start_off = distance between first generated and first target point in NED.
  - end_off = distance between last generated and last target point in NED.
  - gen_len = `_polyline_length(generated_n, generated_e)`
  - tgt_len = `_polyline_length(target_n, target_e)`
- Metrics banner text:

```text
Mean deviation  {mean:.1f} m     RMS  {rms:.1f} m     Maximum  {max:.1f} m
```

- Show banner if metrics exist, otherwise hide it.

After plotting:

- Write description.
- `plotted = True`.
- Enable save button.
- Status label `Comparison plotted.`
- Main status bar `Overlay comparison plotted` for 5000 ms.
- Fade in plot widget if motion enabled.
- If map view exists:
  - Attempt render map.
  - On any exception, show placeholder.

### Overlay Map Rendering

`_render_map(need_generated, need_target)`:

- Build `paths` list of `(data, color, label)` for displayed paths.
- If no paths, show map placeholder and return.
- Concatenate all displayed latitudes and longitudes.
- Center = mean lat/lon.
- Create `folium.Map(location=center, zoom_start=15, tiles=None)`.
- Add tiles:
  - `OpenStreetMap`, name `Street`.
  - Esri World Imagery:
    - URL `https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}`
    - Attribution `Esri World Imagery`
    - Name `Satellite`
- For each path:
  - Convert lat/lon to float arrays.
  - If more than 5000 points, decimate for map polyline only:
    - `step = ceil(size / 5000)`
    - indices every step from 0.
    - Ensure last index included.
  - Add `folium.PolyLine(coords, color=color, weight=3, opacity=0.9, tooltip=label)`.
  - Add start `CircleMarker`:
    - radius 6
    - color path color
    - fill true
    - fill opacity 1.0
    - tooltip `{label} - start` in this spec; source uses em dash.
  - Add end `CircleMarker`:
    - radius 6
    - color path color
    - fill false
    - weight 3
    - tooltip `{label} - end`.
- Add `folium.LayerControl(collapsed=False)`.
- Fit bounds to combined min/max lat/lon.
- Create temp html file:
  - suffix `.html`
  - prefix `overlay_map_`
- Save folium map there.
- Remove previous `_map_html_path` if it exists.
- Store new path.
- Load it into web view with `QUrl.fromLocalFile(path)`.

### Overlay Description

Description text format:

```text
PATHS
Generated trajectory
  File: {generated name}
  Points: {point count:,}
  Length: {generated length km:.2f} km
  Start: {lat0:.6f}, {lon0:.6f}
  End: {latN:.6f}, {lonN:.6f}

Target route
  File: {target name}
  Points: {point count:,}
  Length: {target length km:.2f} km
  Start: {lat0:.6f}, {lon0:.6f}
  End: {latN:.6f}, {lonN:.6f}

Circle = start - Square = end

DEVIATION
  Mean: {mean:.2f} m
  RMS: {rms:.2f} m
  Maximum: {max:.2f} m
  Start offset: {start_off:.2f} m
  End offset: {end_off:.2f} m
```

- Include only displayed paths.
- Include deviation section only when metrics exist.
- Source uses a middle dot between circle and square text.

### Overlay Save

Save comparison flow:

- Return if not plotted.
- Save file dialog:
  - Title `Save overlay comparison`
  - Default `trajectory_overlay.png`
  - Filters `PNG image (*.png);;PDF document (*.pdf);;SVG image (*.svg)`
- If cancelled, return.
- If no suffix, append `.png`.
- PNG:
  - Use `plot_widget.grab().save(path, "PNG", 100)`.
  - If save returns false, raise `RuntimeError("Qt could not write the PNG file.")`.
- PDF:
  - `QPdfWriter(path)`.
  - Page size A4.
  - Resolution 150.
  - Grab plot widget pixmap.
  - Scale pixmap size to page viewport keeping aspect ratio.
  - Set painter viewport and window.
  - Draw pixmap.
- SVG:
  - `QSvgGenerator`.
  - File name path.
  - Size = plot widget size.
  - ViewBox = plot widget rect.
  - Title `Trajectory overlay comparison`.
  - Render plot widget with painter.
- Unsupported suffix:
  - Raise `ValueError("Choose PNG, PDF, or SVG output.")`.
- On success, status bar `Saved comparison to {path}` for 5000 ms.
- On failure, critical dialog:
  - Title `Save failed`
  - Body exception text.

Reset view:

- `plot_widget.enableAutoRange()`.
- Status bar `Comparison view reset` for 3000 ms.

## Importable Overlay Map Logic

Important source location note:

- The standalone `overlay_compare.py` currently provides CSV lat/lon loading plus geometry helpers: `load_latlon`, `_polyline_length`, and `cross_track`.
- The interactive map implementation is embedded in `trajectory_studio/app.py` inside `OverlayComparePage._build_map_tab`, `_show_map_placeholder`, and `_render_map`.
- For the port, extract this map behavior into an importable helper module so the new overlay compare UI can call it directly.

Recommended extracted module name: `overlay_map.py`.

Recommended public API:

```python
MAP_AVAILABLE: bool

def configure_web_view(map_view) -> None:
    """Allow a local Folium HTML file to load remote Leaflet/tile assets."""

def placeholder_html() -> str:
    """Return the empty-state HTML used before a comparison is plotted."""

def missing_map_dependency_text() -> str:
    """Return the UI text shown when folium or PyQt WebEngine is unavailable."""

def render_overlay_map(
    generated: dict | None,
    target: dict | None,
    need_generated: bool,
    need_target: bool,
    generated_color: str = "#B94842",
    target_color: str = "#356E9A",
    previous_html_path: str | None = None,
) -> str | None:
    """
    Create a temporary Folium HTML file for the active overlay paths.
    Returns the new HTML path, or None if no active paths exist.
    Deletes previous_html_path when a new map file is successfully created.
    """
```

Required imports:

```python
import os
import tempfile

import numpy as np

try:
    import folium
    from PyQt6.QtWebEngineCore import QWebEngineSettings
    MAP_AVAILABLE = True
except ImportError:
    folium = None
    QWebEngineSettings = None
    MAP_AVAILABLE = False
```

If the target app is not PyQt, keep the `folium` and `numpy` map-generation logic but replace `configure_web_view` and `QUrl.fromLocalFile` usage with the target platform's embedded-browser or local-file loading equivalent.

`configure_web_view(map_view)` exact behavior:

- Get settings from the web view.
- Set `QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls` to true.
- Set `QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls` to true.
- This is required because Folium writes a local `file://` HTML page that loads Leaflet and map tiles from remote URLs.

`placeholder_html()` exact output:

```python
def placeholder_html():
    return (
        "<html><body style='font-family:sans-serif;color:#888;"
        "display:flex;align-items:center;justify-content:center;"
        "height:100%;margin:0;text-align:center'>"
        "<p>Plot a comparison to see the trajectories on a map.</p>"
        "</body></html>"
    )
```

`missing_map_dependency_text()` exact output:

```text
The interactive map needs extra packages.
Install them with:
    pip install folium PyQt6-WebEngine
then restart Trajectory Studio.
```

`render_overlay_map(...)` exact behavior:

1. Build an active `paths` list.
   - If `need_generated` and `generated is not None`, append `(generated, generated_color, "Generated trajectory")`.
   - If `need_target` and `target is not None`, append `(target, target_color, "Target route")`.
   - Each data dict must contain float-compatible `lat` and `lon` arrays.
2. If `paths` is empty, return `None`.
3. Concatenate all active latitudes and longitudes.
4. Map center is `[mean(all_lat), mean(all_lon)]`.
5. Create `folium.Map(location=center, zoom_start=15, tiles=None)`.
6. Add `folium.TileLayer("OpenStreetMap", name="Street")`.
7. Add Esri satellite layer:
   - tiles URL: `https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}`
   - attr: `Esri World Imagery`
   - name: `Satellite`
8. For each active path:
   - Convert `lat` and `lon` to NumPy float arrays.
   - If more than 5000 points, decimate only the map polyline:
     - `step = int(np.ceil(lat.size / 5000))`
     - `idx = np.arange(0, lat.size, step)`
     - append the last index if it is not already included
     - apply `idx` to lat/lon
   - Build `coords = list(zip(lat.tolist(), lon.tolist()))`.
   - Add `folium.PolyLine(coords, color=color, weight=3, opacity=0.9, tooltip=label)`.
   - Add start marker:
     - `folium.CircleMarker(coords[0], radius=6, color=color, fill=True, fill_opacity=1.0, tooltip=f"{label} - start")`
   - Add end marker:
     - `folium.CircleMarker(coords[-1], radius=6, color=color, fill=False, weight=3, tooltip=f"{label} - end")`
   - Source code uses an em dash in marker tooltips; an ASCII hyphen is acceptable unless preserving typography exactly.
9. Add `folium.LayerControl(collapsed=False)`.
10. Fit bounds to combined min/max lat/lon:

```python
[
    [float(all_lat.min()), float(all_lon.min())],
    [float(all_lat.max()), float(all_lon.max())],
]
```

11. Create a temporary HTML file with `tempfile.mkstemp(suffix=".html", prefix="overlay_map_")`.
12. Close the returned file descriptor with `os.close(handle)`.
13. Save the Folium map to that path.
14. If `previous_html_path` exists on disk, attempt to remove it and ignore `OSError`.
15. Return the new HTML path.

Exact extracted implementation:

```python
import os
import tempfile

import numpy as np

try:
    import folium
    from PyQt6.QtWebEngineCore import QWebEngineSettings
    MAP_AVAILABLE = True
except ImportError:
    folium = None
    QWebEngineSettings = None
    MAP_AVAILABLE = False


def configure_web_view(map_view):
    settings = map_view.settings()
    settings.setAttribute(
        QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True
    )
    settings.setAttribute(
        QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True
    )


def placeholder_html():
    return (
        "<html><body style='font-family:sans-serif;color:#888;"
        "display:flex;align-items:center;justify-content:center;"
        "height:100%;margin:0;text-align:center'>"
        "<p>Plot a comparison to see the trajectories on a map.</p>"
        "</body></html>"
    )


def missing_map_dependency_text():
    return (
        "The interactive map needs extra packages.\n"
        "Install them with:\n"
        "    pip install folium PyQt6-WebEngine\n"
        "then restart Trajectory Studio."
    )


def render_overlay_map(
    generated,
    target,
    need_generated,
    need_target,
    generated_color="#B94842",
    target_color="#356E9A",
    previous_html_path=None,
):
    if not MAP_AVAILABLE:
        raise RuntimeError(missing_map_dependency_text())

    paths = []
    if need_generated and generated is not None:
        paths.append((generated, generated_color, "Generated trajectory"))
    if need_target and target is not None:
        paths.append((target, target_color, "Target route"))
    if not paths:
        return None

    all_lat = np.concatenate([p[0]["lat"] for p in paths])
    all_lon = np.concatenate([p[0]["lon"] for p in paths])
    center = [float(np.mean(all_lat)), float(np.mean(all_lon))]

    fmap = folium.Map(location=center, zoom_start=15, tiles=None)
    folium.TileLayer("OpenStreetMap", name="Street").add_to(fmap)
    folium.TileLayer(
        tiles=(
            "https://server.arcgisonline.com/ArcGIS/rest/services/"
            "World_Imagery/MapServer/tile/{z}/{y}/{x}"
        ),
        attr="Esri World Imagery",
        name="Satellite",
    ).add_to(fmap)

    for data, color, label in paths:
        lat = np.asarray(data["lat"], dtype=float)
        lon = np.asarray(data["lon"], dtype=float)
        if lat.size > 5000:
            step = int(np.ceil(lat.size / 5000))
            idx = np.arange(0, lat.size, step)
            if idx[-1] != lat.size - 1:
                idx = np.append(idx, lat.size - 1)
            lat, lon = lat[idx], lon[idx]

        coords = list(zip(lat.tolist(), lon.tolist()))
        folium.PolyLine(
            coords, color=color, weight=3, opacity=0.9, tooltip=label
        ).add_to(fmap)
        folium.CircleMarker(
            coords[0],
            radius=6,
            color=color,
            fill=True,
            fill_opacity=1.0,
            tooltip=f"{label} - start",
        ).add_to(fmap)
        folium.CircleMarker(
            coords[-1],
            radius=6,
            color=color,
            fill=False,
            weight=3,
            tooltip=f"{label} - end",
        ).add_to(fmap)

    folium.LayerControl(collapsed=False).add_to(fmap)
    fmap.fit_bounds([
        [float(all_lat.min()), float(all_lon.min())],
        [float(all_lat.max()), float(all_lon.max())],
    ])

    handle, path = tempfile.mkstemp(suffix=".html", prefix="overlay_map_")
    os.close(handle)
    fmap.save(path)

    if previous_html_path and os.path.exists(previous_html_path):
        try:
            os.remove(previous_html_path)
        except OSError:
            pass

    return path
```

How the PyQt port should use the extracted module:

```python
from PyQt6.QtCore import QUrl
from PyQt6.QtWebEngineWidgets import QWebEngineView

from overlay_map import (
    MAP_AVAILABLE,
    configure_web_view,
    missing_map_dependency_text,
    placeholder_html,
    render_overlay_map,
)
```

Map tab construction:

```python
self._map_html_path = None
if MAP_AVAILABLE:
    self.map_view = QWebEngineView()
    self.map_view.setMinimumHeight(360)
    configure_web_view(self.map_view)
    map_panel.layout().addWidget(self.map_view, 1)
    self.map_view.setHtml(placeholder_html())
else:
    self.map_view = None
    hint = _label(missing_map_dependency_text(), muted=True, wrap=True)
    hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
    map_panel.layout().addWidget(hint, 1)
```

Map refresh after plotting:

```python
if self.map_view is not None:
    try:
        path = render_overlay_map(
            self.generated,
            self.target,
            need_generated,
            need_target,
            self.GENERATED_COLOR,
            self.TARGET_COLOR,
            self._map_html_path,
        )
        if path is None:
            self.map_view.setHtml(placeholder_html())
        else:
            self._map_html_path = path
            self.map_view.load(QUrl.fromLocalFile(path))
    except Exception:
        self.map_view.setHtml(placeholder_html())
```

## Page 4: About

Class: `AboutPage(QWidget)`.

Root:

- `QVBoxLayout`
- Margins `0,0,0,0`.
- Contains a scroll area.

Scroll:

- Widget resizable true.
- Horizontal and vertical scroll policies: `ScrollBarAsNeeded`.
- Content layout margins `26,22,26,22`.
- Spacing 16.
- Title `About`, object name `PageTitle`.
- Subtitle `ILI trajectory analysis built for confident engineering review.`, object name `PageSubtitle`.

Main about panel:

- `about_layout = QVBoxLayout()`
- Spacing 20.
- Wrapped in `panel(about_layout)`.
- Result object name `AboutPanel`.
- Contains six sections. Each section:
  - Vertical layout.
  - Spacing 7.
  - Heading label object name `AboutSectionTitle`.
  - Body label from `_label(body, muted=True, wrap=True)`.
  - Body object name `AboutBody`.
  - Body text selectable by mouse.
  - Divider after each section except last:
    - `QFrame`
    - shape `HLine`
    - object name `AboutDivider`.

About sections:

1. Heading: `A Focused Workspace for ILI Navigation Analysis`

Body:

```text
IPIG Navigation & Trajectory Studio is a dedicated desktop environment for analysing the movement of an in-line inspection pig throughout a pipeline run. It brings data preparation, run configuration, trajectory review, visual interpretation, and structured export into a single professional workspace. The application is intended to help analysts move from complex field datasets to a clear and reviewable representation of the run.
```

2. Heading: `Operational Significance`

Body:

```text
Trajectory information gives inspection data the spatial context required for meaningful engineering interpretation. A coherent representation of pig movement supports the correlation of inspection observations with the pipeline route, reference locations, and available field records. This improves communication between analysis, integrity, and field teams when reviewing where notable events may have occurred during a run.
```

3. Heading: `Purpose-Built for Inspection Data`

Body:

```text
The workspace is designed around the principal information sources associated with an ILI operation, including inertial measurements, multiple odometer channels, and known reference markers. Independent wheel calibration and clear source validation help analysts configure each run appropriately. Large datasets are handled through a guided workflow that keeps attention on data quality and the resulting trajectory rather than internal processing detail.
```

4. Heading: `Clear, Evidence-Led Review`

Body:

```text
Interactive trajectory and attitude visualisations provide an immediate view of run behaviour and make it easier to examine the relationship between the reconstructed path and available reference information. Visible processing status, configuration controls, and concise diagnostics allow analysts to identify warnings, verify assumptions, and determine where additional review may be appropriate.
```

5. Heading: `Consistent Analytical Outputs`

Body:

```text
Analysis-ready exports support further engineering review, reporting, visualisation, and controlled integration with downstream workflows. By keeping preparation, reconstruction, review, and export within one environment, the software reduces avoidable handling steps and promotes a more consistent approach across separate inspection runs.
```

6. Heading: `Professional Use and Interpretation`

Body:

```text
The application is an engineering analysis aid and does not replace qualified technical judgement. Results should be considered alongside source-data quality, run documentation, field records, operational context, and established integrity procedures before supporting location-sensitive or operational decisions.
```

Credits panel:

- `panel(credits_layout)`.
- Credits layout spacing 5.
- Label `Developed by`, object name `SectionTitle`.
- Label `Kinben Electronics Team`, inline style `font-weight: 600;`.
- Label `Developers - Akash Yadav - Hardik Khatri` in this spec; source uses middle-dot separators.
- Developers label object name `Muted`.

Content layout ends with stretch.

## Worker Classes

All workers inherit `QObject` and run in `QThread`.

`TrajectoryWorker`:

- Signals:
  - `progress(float, str)`
  - `finished(object)`
  - `failed(str)`
- Constructor stores `config`.
- `run()`:
  - Imports `core.pipeline.run`.
  - Calls `run(config, progress_cb=lambda fraction, message: progress.emit(float(fraction), str(message)))`.
  - Emits result.
  - On exception, emits full traceback with `traceback.format_exc()`.

`ConverterWorker`:

- Signals:
  - `status(str)`
  - `log(str)`
  - `finished()`
  - `failed(str)`
- Constructor stores `params`.
- `run()`:
  - Imports `hex_to_odometer.run_pipeline`.
  - Calls it with:
    - `log=lambda message: self.log.emit(str(message))`
    - `status=lambda message: self.status.emit(str(message))`
  - Emits finished.
  - On exception, emits full traceback.

`OverlayLoadWorker`:

- Signals:
  - `progress(str)`
  - `finished(str, object)`
  - `failed(str)`
- Constructor stores `kind`, `path`.
- `run()`:
  - Imports `overlay_compare.load_latlon`.
  - Calls it with progress callback emitting strings.
  - Emits `(kind, data)`.
  - On exception, emits full traceback.

## Backend Pipeline Progress Messages

The reconstruction backend emits these status messages through the progress callback:

- `Loading magnetic markers...`
- `Loading odometers...`
- `Loading IMU (first run parses the full file)...`
- From `io.load_imu`: `Reading IMU header...`, `Parsing IMU... ({rows:,} rows)`, or `Loading cached IMU...`.
- `Reusing cached heading/distance...` when solution cache is valid.
- `Fusing odometer distance...`
- `Static alignment...`
- `Integrating heading (Earth-rate compensated)...`
- `Reconstructing trajectory (refined heading smoother)...` when refine is checked.
- `Reconstructing trajectory from markers...` when refine is unchecked.
- `Converting trajectory to lat/long...`
- `Done.`

Progress fractions used in `core.pipeline.run` include:

- 0.0 for loading markers.
- 0.05 for odometers.
- 0.08 for IMU.
- 0.30 for odometer fusion.
- 0.32 for static alignment or cache reuse.
- 0.35 for heading integration.
- 0.88 for reconstruction.
- 0.95 for lat/long conversion.
- 1.0 for done.

## One-Shot Codex Porting Prompt

Use this prompt when asking Codex to port the UI into a different codebase:

```text
Port the PyQt6 UI from this repository into the target application. Use UI_PORTING_SPEC.md as the authoritative specification. Preserve all pages, controls, layouts, labels, sizes, styling tokens, state transitions, worker/background behavior, plotting semantics, CSV export formats, file detection rules, validation messages, and optional map behavior. Keep the backend contracts compatible with core.pipeline.Config/run, core.io_loaders.autodetect/load_markers_latlon, hex_to_odometer.run_pipeline/parse_triplet, and overlay_compare.load_latlon/cross_track/_polyline_length. Recreate the four-page shell with sidebar navigation, Ctrl+1 through Ctrl+4 shortcuts, status bar messaging, motion toggle, and fade-in behavior. Do not simplify controls or omit diagnostics, export, map, metrics, or data-preparation behavior.
```

## Porting Checklist

- Main window title, size, minimum size, central shell, sidebar, stacked pages, status bar.
- Theme tokens and stylesheet equivalents.
- Reusable components: panel, section heading, metric, path row, muted label, status dot, fade-in.
- Reconstruction page:
  - Input detection panel.
  - Run config panel.
  - Dynamic per-wheel calibration grid.
  - Progress and threading.
  - Trajectory/attitude/diagnostics workspace.
  - Plot rendering and diagnostics formatting.
  - Trajectory and attitude export.
- Data preparation page:
  - Step checkboxes.
  - Source pickers.
  - Auto output folder and marker workbook inference.
  - Odometer calibration.
  - Worker logging and status handling.
  - Open output folder behavior.
- Overlay compare page:
  - Generated and target CSV loading.
  - Flexible lat/lon column matching.
  - Plot modes and coordinate views.
  - Deviation metrics.
  - Chart rendering.
  - Optional Folium/QWebEngine map, preferably extracted into importable `overlay_map.py`.
  - PNG/PDF/SVG export.
- About page text, panel styling, dividers, credits.
- Worker signal contracts and exception handling.
- Backend input/output data shapes and CSV column names.

## Appendix: Complete hex_to_odometer.py Implementation

This is the full current data-preparation implementation used by the PyQt Data Preparation page through ConverterWorker and un_pipeline. Include or import this module when porting that section.

`python
"""Unified converter: produce ALL app.py / trajectory-tool inputs in one run.

Three conversions, written into one output folder so app.py can be pointed at it:

  ODO   ODO_*.hex (a folder)                    -> odometer_{1,2,3}_data.csv
  MM    *MM_list*.xlsx                          -> gps_magnetic_markers.csv
  INS   INLB ins_data.csv (or INLB hex)         -> ins_data.csv  (app.py format)

Run with no arguments to open the GUI; pass flags to run headless (see --help).

ODO: each frame's `odo_byte` low 3 bits are the wheels' magnet detectors (bit0->w1,
bit1->w2, bit2->w3). A rising edge (0->1) = one magnet pass; `magnets_per_wheel`
edges = 1 revolution. So Odometer_Count = cumulative rising edges, m/count =
pi*diameter/magnets, Time_s = packet_index/rate, velocity = m_per_count/dt.

MM: the workbook's `Abs. Samples` IS the 2 kHz frame index, so marker
Time_s = Abs.Samples / rate (no odo-distance mapping). Only MGNT rows with valid
lat/lon are kept.

INS: reformat the exporter's PascalCase csv into the lowercase tokens app.py's
io_loaders matches (so it uses the pre-integrated d_ang/d_vel, not a raw-gyro
fallback). Streamed line-by-line. Falls back to parsing the INLB hex if needed.

Diameter and magnets-per-wheel vary by dataset -> always entered by the user.
"""
from __future__ import annotations

import argparse
import math
import os
import re
import struct
import sys

# ============================ ODO hex (wheels) ============================
HEADER = bytes.fromhex("F1E2D3C4B5A69788796A5B")  # 11-byte sync
HEADER_LEN = 11
SAMPLE_COUNT_SIZE = 8
FRAME_LEN = 32
ODO_BYTE_OFFSET = HEADER_LEN + SAMPLE_COUNT_SIZE + 12  # = 31 (last byte)
WHEEL_BITS = [1, 2, 4]  # bit value -> wheel 1/2/3


def _noop(*_a, **_k):
    pass


def natural_key(name: str):
    m = re.search(r"(\d+)", name)
    return (int(m.group(1)) if m else float("inf"), name.lower())


def find_hex_files(folder: str):
    files = [
        os.path.join(folder, n)
        for n in os.listdir(folder)
        if n.lower().endswith(".hex") and "merged" not in os.path.splitext(n)[0].lower()
    ]
    return sorted(files, key=lambda p: natural_key(os.path.basename(p)))


def iter_odo_bytes(files, on_file=None):
    """Yield (packet_index, odo_byte) for every 32-byte frame across all files.

    Streams one file at a time with a small carry buffer across boundaries, so peak
    RAM ~ one file (~128 MiB) regardless of total stream length.
    """
    carry = b""
    pkt = 0
    keep = len(HEADER) - 1
    for fp in files:
        with open(fp, "rb") as fh:
            data = carry + fh.read()
        n = len(data)
        idx = 0
        while True:
            hit = data.find(HEADER, idx)
            if hit == -1:
                carry = data[n - keep:] if n >= keep else data
                break
            if hit + FRAME_LEN > n:
                carry = data[hit:]
                break
            yield pkt, data[hit + ODO_BYTE_OFFSET]
            pkt += 1
            idx = hit + FRAME_LEN
        if on_file:
            on_file(os.path.basename(fp), pkt)


def convert_odo(files, out_dir, diameters_m, magnets, rate_hz, log=print, status=_noop):
    mpc = [math.pi * d / m for d, m in zip(diameters_m, magnets)]
    paths = [os.path.join(out_dir, f"odometer_{w}_data.csv") for w in (1, 2, 3)]
    handles = [open(p, "w", newline="", encoding="utf-8-sig") for p in paths]
    for h in handles:
        h.write("Time_s,Odometer_Count,velocity_mps\n")
        h.write("0.000000,0,\n")  # seed row

    count = [0, 0, 0]
    last_t = [0.0, 0.0, 0.0]
    prev_bit = [0, 0, 0]
    first = True
    total = len(files)

    def on_file(name, pkt):
        status(f"ODO: parsed {name}  ({pkt:,} frames)")

    status(f"ODO: parsing {total} hex files…")
    for pkt, odo in iter_odo_bytes(files, on_file=on_file):
        t = pkt / rate_hz
        for wi, bit in enumerate(WHEEL_BITS):
            cur = 1 if (odo & bit) else 0
            if not first and prev_bit[wi] == 0 and cur == 1:
                count[wi] += 1
                dt = t - last_t[wi]
                vel = (mpc[wi] / dt) if dt > 0 else ""
                handles[wi].write(f"{t:.6f},{count[wi]},{vel}\n")
                last_t[wi] = t
            prev_bit[wi] = cur
        first = False
    for h in handles:
        h.close()

    log("[ODO] done:")
    for w, c, d, m, mc in zip((1, 2, 3), count, diameters_m, magnets, mpc):
        log(f"   wheel{w}: {c:>9,} counts | {d*1000:.1f} mm, {int(m)} magnets | "
            f"{mc:.7f} m/count | ~{c*mc/1000:.2f} km")
    log(f"   -> in app.py: diameter={[round(d*1000,1) for d in diameters_m]} mm, "
        f"counts_per_rev={[int(m) for m in magnets]}")


# ============================ Magnetic markers ============================
def _norm(s):
    return re.sub(r"[^a-z0-9]", "", str(s).strip().lower())


def _pick(cols, *subs):
    norm = {c: _norm(c) for c in cols}
    for sub in subs:
        for c, nc in norm.items():
            if sub == nc:
                return c
    for sub in subs:
        for c, nc in norm.items():
            if sub in nc:
                return c
    return None


def convert_markers(mm_xlsx, out_dir, rate_hz, sheet=None, log=print, status=_noop):
    import pandas as pd
    status("MM: reading workbook…")
    xl = pd.ExcelFile(mm_xlsx)
    sheet = sheet or ("Pipe Tally" if "Pipe Tally" in xl.sheet_names else xl.sheet_names[0])
    df = xl.parse(sheet, header=0)
    df.columns = [str(c).strip() for c in df.columns]
    cols = list(df.columns)

    c_abs = _pick(cols, "abssamples", "abssample", "abssamp")
    c_lat = _pick(cols, "latitude", "lat")
    c_lon = _pick(cols, "logitude", "longitude", "long", "lon")  # 'Logitude' typo in source
    c_alt = _pick(cols, "altitudem", "altitude", "alt")
    c_abbr = _pick(cols, "featureabbrevation", "abbrevation", "abbreviation")
    if c_abs is None or c_lat is None or c_lon is None:
        raise ValueError(f"markers: missing Abs.Samples/Latitude/Longitude (have: {cols})")

    if c_abbr is not None:
        df = df[df[c_abbr].astype(str).str.strip().str.upper() == "MGNT"]

    abss = pd.to_numeric(df[c_abs], errors="coerce")
    lat = pd.to_numeric(df[c_lat], errors="coerce")
    lon = pd.to_numeric(df[c_lon], errors="coerce")
    alt = pd.to_numeric(df[c_alt], errors="coerce") if c_alt else pd.Series([float("nan")] * len(df))
    mask = abss.notna() & lat.notna() & lon.notna()
    dropped = int((~mask).sum())

    out = pd.DataFrame({
        "Time_s": (abss[mask] / rate_hz),
        "Latitude_deg": lat[mask],
        "Longitude_deg": lon[mask],
        "Altitude_m": alt[mask],
    }).sort_values("Time_s").reset_index(drop=True)
    out.insert(4, "Label", [f"MM-{i+1:03d}" for i in range(len(out))])

    path = os.path.join(out_dir, "gps_magnetic_markers.csv")
    out["Time_s"] = out["Time_s"].map(lambda x: f"{x:.3f}")
    out.to_csv(path, index=False, encoding="utf-8")
    t = pd.to_numeric(out["Time_s"])
    log(f"[MM] {len(out)} markers ({dropped} dropped for blank lat/lon)")
    log(f"   Time_s {t.iloc[0]:.0f}..{t.iloc[-1]:.0f} s | lat {lat[mask].min():.4f}..{lat[mask].max():.4f}"
        f" | lon {lon[mask].min():.4f}..{lon[mask].max():.4f}")


# ============================ INS (INLB) ============================
INS_TARGET = [
    ("time_s", ["times", "time"]),
    ("packet_index", ["packetindex", "packet"]),
    ("acc_x", ["accx"]), ("acc_y", ["accy"]), ("acc_z", ["accz"]),
    ("gyro_x", ["gyrox"]), ("gyro_y", ["gyroy"]), ("gyro_z", ["gyroz"]),
    ("d_ang_x", ["dangx", "deltaangx", "angx"]),
    ("d_ang_y", ["dangy", "deltaangy", "angy"]),
    ("d_ang_z", ["dangz", "deltaangz", "angz"]),
    ("d_vel_x", ["dvelx", "deltavelx", "velx"]),
    ("d_vel_y", ["dvely", "deltavely", "vely"]),
    ("d_vel_z", ["dvelz", "deltavelz", "velz"]),
]
INS_HEADER_OUT = ",".join(name for name, _ in INS_TARGET)


def convert_ins_reformat(src_csv, out_dir, log=print, status=_noop):
    out_path = os.path.join(out_dir, "ins_data.csv")
    status("INS: reformatting exported csv…")
    with open(src_csv, "r", encoding="utf-8-sig", newline="") as fi:
        header = fi.readline().rstrip("\r\n")
        src_cols = header.split(",")
        norm = [_norm(c) for c in src_cols]

        def find(subs):
            for s in subs:
                for i, nc in enumerate(norm):
                    if s == nc:
                        return i
            for s in subs:
                for i, nc in enumerate(norm):
                    if s in nc:
                        return i
            return None

        order = []
        for name, subs in INS_TARGET:
            i = find(subs)
            if i is None:
                raise ValueError(f"INS reformat: source column for '{name}' not found in {src_cols}")
            order.append(i)

        n = 0
        with open(out_path, "w", encoding="utf-8", newline="") as fo:
            fo.write(INS_HEADER_OUT + "\n")
            for line in fi:
                line = line.rstrip("\r\n")
                if not line:
                    continue
                f = line.split(",")
                fo.write(",".join(f[i] for i in order) + "\n")
                n += 1
                if n % 2_000_000 == 0:
                    status(f"INS: reformatted {n:,} rows…")
    log(f"[INS] reformatted {n:,} rows -> ins_data.csv")


INLB_FRAME = 98
INLB_SEQ = bytes([0xF1, 0xE2, 0xD3, 0xC4, 0xB5, 0xA6, 0x97, 0x88, 0x79, 0x6A])
_GYRO_W = (1.0 / 1048576.0) * 600.0
_ACC_W = (1.0 / 16384.0) * 600.0 * 0.3048


def convert_ins_from_hex(inlb_hex, out_dir, log=print, status=_noop, chunk=8 * 1024 * 1024):
    out_path = os.path.join(out_dir, "ins_data.csv")
    status("INS: parsing INLB hex…")
    seen = set()
    buf = b""
    row = 0
    with open(inlb_hex, "rb") as fi, open(out_path, "w", encoding="utf-8", newline="") as fo:
        fo.write(INS_HEADER_OUT + "\n")
        while True:
            data = fi.read(chunk)
            if not data:
                break
            buf += data
            idx = 0
            L = len(buf)
            while idx + INLB_FRAME <= L:
                fr = buf[idx:idx + INLB_FRAME]
                if fr[:10] != INLB_SEQ:
                    idx += 1
                    continue
                sc = int.from_bytes(fr[26:34], "little")
                if sc == 0 or sc in seen:
                    idx += INLB_FRAME
                    continue
                blk = fr[54:98]
                if len(blk) == 44 and blk[0:2] == b"\x0E\x02":
                    w = [int.from_bytes(blk[i:i + 2], "little") for i in range(0, 44, 2)]
                    if (sum(w[0:21]) & 0xFFFF) == (w[21] & 0xFFFF):
                        seen.add(sc)
                        gx, gy, gz = struct.unpack("<hhh", blk[2:8])
                        ax, ay, az = struct.unpack("<hhh", blk[8:14])
                        d = [int.from_bytes(blk[18 + i * 4:22 + i * 4], "little", signed=True) for i in range(6)]
                        vals = [row * 0.01, row,
                                ax * _ACC_W, ay * _ACC_W, az * _ACC_W,
                                gx * _GYRO_W, gy * _GYRO_W, gz * _GYRO_W,
                                d[0] / (1 << 33), d[1] / (1 << 33), d[2] / (1 << 33),
                                d[3] / (1 << 27) / 0.3048, d[4] / (1 << 27) / 0.3048, d[5] / (1 << 27) / 0.3048]
                        fo.write(",".join(repr(v) for v in vals) + "\n")
                        row += 1
                        if row % 2_000_000 == 0:
                            status(f"INS: parsed {row:,} rows…")
                idx += INLB_FRAME
            buf = buf[idx:]
    log(f"[INS] parsed {row:,} rows from hex -> ins_data.csv")


# ============================ orchestration ============================
def parse_triplet(raw, label, n=3):
    parts = [p.strip() for p in str(raw).replace(";", ",").split(",") if p.strip() != ""]
    if len(parts) == 1:
        parts = parts * n
    if len(parts) != n:
        raise ValueError(f"{label}: expected 1 or {n} values, got {len(parts)} ({raw!r})")
    try:
        return [float(p) for p in parts]
    except ValueError:
        raise ValueError(f"{label}: values must be numbers ({raw!r})")


def run_pipeline(p, log=print, status=_noop):
    """p: dict(steps, out_dir, rate, odo_dir, diameters_m, magnets, mm_xlsx, ins_csv, inlb_hex)."""
    out_dir = os.path.abspath(p["out_dir"])
    os.makedirs(out_dir, exist_ok=True)
    steps = p["steps"]
    rate = p["rate"]
    log(f"Output folder: {out_dir}")
    log(f"Steps: {', '.join(steps)} | rate {rate:g} Hz\n")

    if "odo" in steps:
        files = find_hex_files(p["odo_dir"])
        if not files:
            raise FileNotFoundError(f"No *.hex in {p['odo_dir']}")
        log(f"[ODO] {len(files)} hex files in {p['odo_dir']}")
        convert_odo(files, out_dir, p["diameters_m"], p["magnets"], rate, log, status)

    if "mm" in steps:
        if not p.get("mm_xlsx") or not os.path.exists(p["mm_xlsx"]):
            raise FileNotFoundError("Marker workbook (.xlsx) not found")
        convert_markers(p["mm_xlsx"], out_dir, rate, log=log, status=status)

    if "ins" in steps:
        if p.get("ins_csv") and os.path.exists(p["ins_csv"]):
            convert_ins_reformat(p["ins_csv"], out_dir, log=log, status=status)
        elif p.get("inlb_hex") and os.path.exists(p["inlb_hex"]):
            convert_ins_from_hex(p["inlb_hex"], out_dir, log=log, status=status)
        else:
            raise FileNotFoundError("INS: provide an exported ins_data.csv or an INLB hex")

    status("Done.")
    log(f"\nAll requested steps complete. Point app.py at:\n  {out_dir}")


# ============================ CLI ============================
def run_cli():
    here = os.path.dirname(os.path.abspath(__file__))
    proj = os.path.dirname(here)
    ap = argparse.ArgumentParser(description="Unified converter: ODO + MM + INS -> app.py inputs")
    ap.add_argument("--steps", default="all", help="comma list of: odo,mm,ins (default all)")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--odo-dir", default=here)
    ap.add_argument("--mm-xlsx", default=None)
    ap.add_argument("--ins-csv", default=None)
    ap.add_argument("--inlb-hex", default=None)
    ap.add_argument("--diameter", default=None, help="wheel diameter mm (one value or 3 comma-sep)")
    ap.add_argument("--magnets", default=None, help="magnets per wheel (one value or 3 comma-sep)")
    ap.add_argument("--rate", type=float, default=2000.0)
    args = ap.parse_args()

    steps = ["odo", "mm", "ins"] if args.steps.strip().lower() == "all" else \
        [s.strip().lower() for s in args.steps.split(",") if s.strip()]

    mm = args.mm_xlsx
    if mm is None and "mm" in steps:
        cands = [f for f in os.listdir(args.odo_dir) if f.lower().endswith(".xlsx") and "mm" in f.lower()]
        mm = os.path.join(args.odo_dir, cands[0]) if cands else None
    ins_csv = args.ins_csv
    if ins_csv is None and "ins" in steps:
        d = os.path.join(proj, "hanumangarh_INLB", "ins_data.csv")
        ins_csv = d if os.path.exists(d) else None

    p = dict(steps=steps, out_dir=args.out_dir, rate=args.rate, odo_dir=os.path.abspath(args.odo_dir),
             mm_xlsx=os.path.abspath(mm) if mm else None,
             ins_csv=os.path.abspath(ins_csv) if ins_csv else None,
             inlb_hex=os.path.abspath(args.inlb_hex) if args.inlb_hex else None)
    if "odo" in steps:
        dia = args.diameter or input("Wheel diameter mm (1 or 3 comma-sep): ").strip()
        mag = args.magnets or input("Magnets per wheel (1 or 3 comma-sep): ").strip()
        p["diameters_m"] = [d / 1000.0 for d in parse_triplet(dia, "diameter")]
        p["magnets"] = parse_triplet(mag, "magnets")

    def status(m):
        print("  " + m, flush=True)
    run_pipeline(p, log=print, status=status)


# ============================ GUI ============================
def run_gui():
    import threading
    import queue
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox, scrolledtext

    here = os.path.dirname(os.path.abspath(__file__))
    proj = os.path.dirname(here)

    root = tk.Tk()
    root.title("ILI Pig — Data Converter  (hex → app.py inputs)")
    root.geometry("960x760")
    root.minsize(820, 640)

    PAD = dict(padx=8, pady=4)
    q = queue.Queue()
    state = {"running": False, "out_dir": None}

    # ---------- header ----------
    hdr = ttk.Frame(root, padding=(12, 10, 12, 0))
    hdr.pack(fill=tk.X)
    ttk.Label(hdr, text="ILI Pig Data Converter", font=("Segoe UI", 15, "bold")).pack(anchor=tk.W)
    ttk.Label(hdr, foreground="#555", font=("Segoe UI", 9),
              text="Builds the three trajectory-tool inputs into one folder:  "
                   "odometer_1/2/3_data.csv · gps_magnetic_markers.csv · ins_data.csv").pack(anchor=tk.W)

    body = ttk.Frame(root, padding=12)
    body.pack(fill=tk.BOTH, expand=True)

    # ---------- 1) steps ----------
    steps_box = ttk.LabelFrame(body, text=" 1 · What to build ", padding=8)
    steps_box.pack(fill=tk.X, **PAD)
    v_odo = tk.BooleanVar(value=True)
    v_mm = tk.BooleanVar(value=True)
    v_ins = tk.BooleanVar(value=True)
    ttk.Checkbutton(steps_box, text="Odometers (ODO hex → odometer_1/2/3_data.csv)", variable=v_odo).grid(row=0, column=0, sticky=tk.W, padx=6)
    ttk.Checkbutton(steps_box, text="Markers (MM .xlsx → gps_magnetic_markers.csv)", variable=v_mm).grid(row=1, column=0, sticky=tk.W, padx=6)
    ttk.Checkbutton(steps_box, text="INS (INLB → ins_data.csv)", variable=v_ins).grid(row=2, column=0, sticky=tk.W, padx=6)

    # ---------- 2) inputs ----------
    in_box = ttk.LabelFrame(body, text=" 2 · Inputs ", padding=8)
    in_box.pack(fill=tk.X, **PAD)
    in_box.columnconfigure(1, weight=1)

    def path_row(parent, r, label, browse_fn, hint=""):
        ttk.Label(parent, text=label, width=18).grid(row=r, column=0, sticky=tk.W, padx=6, pady=3)
        var = tk.StringVar()
        ent = ttk.Entry(parent, textvariable=var)
        ent.grid(row=r, column=1, sticky=tk.EW, padx=4)
        btn = ttk.Button(parent, text="Browse…", command=lambda: browse_fn(var), width=10)
        btn.grid(row=r, column=2, padx=4)
        if hint:
            ttk.Label(parent, text=hint, foreground="#777", font=("Segoe UI", 8)).grid(row=r, column=3, sticky=tk.W, padx=4)
        return var, [ent, btn]

    def pick_dir(var):
        d = filedialog.askdirectory(title="Select folder")
        if d:
            var.set(d)
            _autofill(d)

    def pick_xlsx(var):
        f = filedialog.askopenfilename(title="Select marker workbook", filetypes=[("Excel", "*.xlsx *.xls")])
        if f:
            var.set(f)

    def pick_inscsv(var):
        f = filedialog.askopenfilename(title="Select INS source", filetypes=[("CSV/HEX", "*.csv *.hex"), ("All", "*.*")])
        if f:
            var.set(f)

    odo_var, odo_w = path_row(in_box, 0, "ODO hex folder", pick_dir, "folder with ODO_*.hex")
    mm_var, mm_w = path_row(in_box, 1, "Marker workbook", pick_xlsx, "*MM_list*.xlsx")
    ins_var, ins_w = path_row(in_box, 2, "INS source", pick_inscsv, "exported ins_data.csv (or INLB .hex)")
    out_var, out_w = path_row(in_box, 3, "Output folder", pick_dir, "all files written here (app.py input)")

    def _autofill(folder):
        # pick output suggestion + MM workbook from an ODO folder selection
        if not out_var.get():
            out_var.set(os.path.join(os.path.dirname(folder.rstrip("/\\")) or folder, "app_input"))
        if not mm_var.get():
            cands = [f for f in os.listdir(folder) if f.lower().endswith((".xlsx", ".xls")) and "mm" in f.lower()]
            if cands:
                mm_var.set(os.path.join(folder, cands[0]))
        if not ins_var.get():
            d = os.path.join(proj, "hanumangarh_INLB", "ins_data.csv")
            if os.path.exists(d):
                ins_var.set(d)

    # sensible defaults
    odo_var.set(here)
    _autofill(here)

    # ---------- 3) wheel params ----------
    wp = ttk.LabelFrame(body, text=" 3 · Wheel parameters (ODO) ", padding=8)
    wp.pack(fill=tk.X, **PAD)
    ttk.Label(wp, text="Wheel diameter (mm):").grid(row=0, column=0, sticky=tk.W, padx=6)
    dia_var = tk.StringVar(value="126.6")
    ttk.Entry(wp, textvariable=dia_var, width=10).grid(row=0, column=1, sticky=tk.W)
    ttk.Label(wp, text="Magnets per wheel:").grid(row=0, column=2, sticky=tk.W, padx=(18, 6))
    m1, m2, m3 = tk.StringVar(value="8"), tk.StringVar(value="8"), tk.StringVar(value="8")
    fmag = ttk.Frame(wp); fmag.grid(row=0, column=3, sticky=tk.W)
    for i, (lab, mv) in enumerate([("W1", m1), ("W2", m2), ("W3", m3)]):
        ttk.Label(fmag, text=lab).grid(row=0, column=2 * i, padx=(6, 1))
        ttk.Entry(fmag, textvariable=mv, width=4).grid(row=0, column=2 * i + 1)
    ttk.Label(wp, text="Sample rate (Hz):").grid(row=1, column=0, sticky=tk.W, padx=6, pady=(6, 0))
    rate_var = tk.StringVar(value="2000")
    ttk.Entry(wp, textvariable=rate_var, width=10).grid(row=1, column=1, sticky=tk.W, pady=(6, 0))
    ttk.Label(wp, text="magnets = number of surface magnets per wheel  →  becomes counts/rev in app.py",
              foreground="#777", font=("Segoe UI", 8)).grid(row=2, column=0, columnspan=4, sticky=tk.W, padx=6, pady=(4, 0))

    # ---------- 4) run ----------
    run_box = ttk.Frame(body)
    run_box.pack(fill=tk.X, **PAD)
    run_btn = ttk.Button(run_box, text="▶  Build inputs")
    run_btn.pack(side=tk.LEFT)
    open_btn = ttk.Button(run_box, text="Open output folder",
                          command=lambda: state["out_dir"] and os.startfile(state["out_dir"]), state=tk.DISABLED)
    open_btn.pack(side=tk.LEFT, padx=8)
    pb = ttk.Progressbar(run_box, mode="indeterminate", length=240)
    pb.pack(side=tk.RIGHT)
    status_var = tk.StringVar(value="Ready.")
    ttk.Label(body, textvariable=status_var, foreground="#1a5", font=("Segoe UI", 9, "bold")).pack(anchor=tk.W, padx=8)

    # ---------- 5) log ----------
    log_box = ttk.LabelFrame(body, text=" Log ", padding=4)
    log_box.pack(fill=tk.BOTH, expand=True, **PAD)
    logw = scrolledtext.ScrolledText(log_box, height=12, font=("Consolas", 9), state=tk.DISABLED, wrap=tk.WORD)
    logw.pack(fill=tk.BOTH, expand=True)

    def _append(msg):
        logw.config(state=tk.NORMAL)
        logw.insert(tk.END, msg + "\n")
        logw.see(tk.END)
        logw.config(state=tk.DISABLED)

    # enable/disable input rows by selected steps
    def _sync_enabled(*_):
        def setw(ws, on):
            for w in ws:
                w.config(state=(tk.NORMAL if on else tk.DISABLED))
        setw(odo_w, v_odo.get())
        setw(mm_w, v_mm.get())
        setw(ins_w, v_ins.get())
        for child in wp.winfo_children():
            try:
                child.config(state=(tk.NORMAL if v_odo.get() else tk.DISABLED))
            except tk.TclError:
                pass
    for v in (v_odo, v_mm, v_ins):
        v.trace_add("write", _sync_enabled)
    _sync_enabled()

    # ---------- run logic ----------
    def worker(p):
        try:
            run_pipeline(p, log=lambda m: q.put(("log", m)), status=lambda m: q.put(("status", m)))
            q.put(("done", None))
        except Exception as e:
            q.put(("error", str(e)))

    def on_run():
        if state["running"]:
            return
        steps = [s for s, v in (("odo", v_odo), ("mm", v_mm), ("ins", v_ins)) if v.get()]
        if not steps:
            messagebox.showwarning("Nothing selected", "Tick at least one of Odometers / Markers / INS.")
            return
        if not out_var.get().strip():
            messagebox.showerror("Output folder", "Choose an output folder."); return
        p = dict(steps=steps, out_dir=out_var.get().strip(), odo_dir=odo_var.get().strip(),
                 mm_xlsx=mm_var.get().strip() or None, inlb_hex=None, ins_csv=None)
        try:
            p["rate"] = float(rate_var.get())
            if "odo" in steps:
                p["diameters_m"] = [float(dia_var.get()) / 1000.0] * 3
                p["magnets"] = [float(m1.get()), float(m2.get()), float(m3.get())]
        except ValueError:
            messagebox.showerror("Bad number", "Diameter, magnets and rate must be numbers."); return
        if "ins" in steps:
            src = ins_var.get().strip()
            if src.lower().endswith(".hex"):
                p["inlb_hex"] = src
            else:
                p["ins_csv"] = src

        logw.config(state=tk.NORMAL); logw.delete("1.0", tk.END); logw.config(state=tk.DISABLED)
        state["running"] = True
        state["out_dir"] = os.path.abspath(p["out_dir"])
        run_btn.config(state=tk.DISABLED)
        open_btn.config(state=tk.DISABLED)
        pb.start(12)
        status_var.set("Working…")
        threading.Thread(target=worker, args=(p,), daemon=True).start()

    run_btn.config(command=on_run)

    def poll():
        try:
            while True:
                kind, payload = q.get_nowait()
                if kind == "log":
                    _append(payload)
                elif kind == "status":
                    status_var.set(payload)
                elif kind == "done":
                    pb.stop(); state["running"] = False
                    run_btn.config(state=tk.NORMAL); open_btn.config(state=tk.NORMAL)
                    status_var.set("✔ Done — folder is ready for app.py")
                elif kind == "error":
                    pb.stop(); state["running"] = False
                    run_btn.config(state=tk.NORMAL)
                    status_var.set("Error - see log")
                    _append("ERROR: " + payload)
                    messagebox.showerror("Conversion failed", payload)
        except queue.Empty:
            pass
        root.after(120, poll)

    poll()
    root.mainloop()


if __name__ == "__main__":
    if len(sys.argv) > 1:
        run_cli()
    else:
        run_gui()
`
