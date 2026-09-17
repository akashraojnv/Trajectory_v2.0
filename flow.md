# Code flow

This guide follows a run from input files to trajectory CSVs. Start with the
[desktop path](#desktop-reconstruction-path) if you use the PyQt app, or the
[CLI path](#cli-path) if you call the engine directly. Both reach
`reconstruct_trajectory.reconstruct()`.

## Entry points

| Entry point | What it starts |
| --- | --- |
| `python trajectory_studio_port/qt_app.py` | Current PyQt6 desktop app. Creates `QApplication` and `MainWindow`. |
| `python reconstruct_trajectory.py --input <folder>` | Reconstruction CLI. Calls `reconstruct()` directly. |
| `python trajectory_studio_port/hex_to_odometer.py --out-dir <folder>` | Data preparation CLI. Converts raw inputs to CSVs for reconstruction. |
| `python trajectory_gui.py` | Older, separate Qt/matplotlib interface kept for reference. It is not the current desktop entry point. |

`README.md` covers installation and basic commands; `UNIVERSAL_USAGE.md`
describes accepted input files. `UI_PORTING_SPEC.md` is a UI design reference.

## At a glance

```mermaid
flowchart TD
    Raw["Raw ODO HEX / marker workbook / INS source"] --> Prep["hex_to_odometer.py: optional data preparation"]
    Prep --> CSV["IMU, odometer, and marker CSVs"]
    CSV --> GUI["qt_app.py -> TrajectoryPage"]
    CSV --> CLI["reconstruct_trajectory.py: CLI"]
    GUI --> Detect["io_loaders.autodetect()"]
    Detect --> Config["Config -> TrajectoryWorker -> pipeline.run()"]
    Config --> Engine["reconstruct_trajectory.reconstruct()"]
    CLI --> Engine
    Engine --> Vertical["pcto.optimize_grade() -> vertical.reconstruct()"]
    Vertical --> Result["NED and latitude/longitude CSVs"]
    Result --> Overlay["OverlayComparePage: optional comparison and maps"]
```

## Desktop reconstruction path

1. `trajectory_studio_port/qt_app.py:main()` configures Qt styling and opens
   `MainWindow` from `trajectory_studio_port/trajectory_studio/app.py`.
   `MainWindow` contains Reconstruction, Data preparation, Overlay compare,
   and About pages.
2. `TrajectoryPage.select_folder()` calls
   `trajectory_studio_port/core/io_loaders.py:autodetect()`. This UI scan uses
   filenames to locate the IMU, odometer, and marker CSVs. It fills wheel rows
   and reads the first marker latitude into the latitude control.
3. `TrajectoryPage.run_reconstruction()` checks required files and wheel count,
   then creates `trajectory_studio_port/core/pipeline.py:Config`. The user
   controls include wheel diameter/counts per revolution, launcher latitude,
   IMU forward axis, leveling time constant, heading plan, and output spacing.
4. `TrajectoryWorker` in `trajectory_studio_port/trajectory_studio/workers.py`
   runs `pipeline.run(config)` on a `QThread`. Progress, result, and error
   signals return to the UI thread.
5. `pipeline.run()` prepares file locations and per-wheel calibrations, calls
   `reconstruct_trajectory.reconstruct()`, writes CSVs, runs structural checks,
   and builds trajectory, marker, attitude, and diagnostic arrays for the UI.
   If `target_path` is supplied, it also scores and plots the result.
6. `TrajectoryPage._on_result()` stores the result. `_render_result()` fills
   NED, geodetic, altitude, attitude, and diagnostics views. Export buttons use
   the result held in memory.

The pipeline's `_make_input_folder()` uses the selected folder directly when
all files share a directory. Otherwise it copies the selected files into a
temporary directory because the core engine discovers files from one folder.
The temporary directory is removed after the run.

## CLI path

`reconstruct_trajectory.py:main()` parses arguments and calls
`reconstruct()` without the desktop pipeline. With `--inspect`, it calls
`inspect_input()` and prints a JSON summary without reconstructing. For a
normal run, it writes the two CSVs, calls `structural_checks()`, and
optionally calls `score()` for `--target` and `make_plots()` for `--plot`.
The CLI uses a common wheel calibration; the desktop pipeline passes a
separate calibration for each detected wheel.

## Core reconstruction path

The implementation is in `reconstruct_trajectory.py`. Its main function is
`reconstruct(input_dir, wheel_diam, counts_per_rev, tau, step_m, log, ...)`.

| Stage | Main functions | Data transformation |
| --- | --- | --- |
| Discover and load | `discover_input_files()`, `load_ins()`, `load_markers()` | Detect CSVs by columns; read IMU time, acceleration, and gyro increments/rates; consolidate same-time markers. |
| Set local frame | `geodetic_to_ned()` | Use the first marker as the NED origin; convert surveyed markers to North/East/Down. |
| Align attitude | `build_attitude()` | Select a quiet static window, estimate accelerometer leveling and gyro bias, integrate quaternion attitude. |
| Select travel axis | `_travel_axis()` | Use the chosen body axis, or infer one from IMU increments in Auto mode. |
| Re-level | `relevel()` | Apply the horizontal-travel prior using the configured time constant. |
| Build heading | `_heading_sign()`, `_marker_smooth_heading()` | Remove spin about the travel axis, choose turn handedness from marker chords, apply Earth-rate correction at the configured latitude, and optionally smooth marker-derived heading corrections. |
| Build distance | `load_odometer_distance()`, `select_counts_per_rev()` | Interpolate wheel counts onto time bins, clip negative increments, scale each wheel, and take the median wheel distance increment. |
| Integrate and anchor horizontal path | Inside `reconstruct()` | Integrate distance along heading to raw N/E, then rotate and scale each marker-to-marker segment to its surveyed endpoints. |
| Build altitude | `vertical.smooth_grade()`, `pcto.optimize_grade()`, `vertical.reconstruct()` | Derive grade from the travel axis, smooth/optimize it against marker elevations, and integrate altitude between exact marker anchors. |
| Emit coordinates | `local_to_geodetic()` | Resample by distance (or keep INS rows), convert N/E/Down to latitude/longitude/altitude, and return a DataFrame plus metadata. |

The NED origin remains the first marker even when launcher latitude is manually
set. That latitude changes **Earth-rate compensation**; it does not move the
coordinate origin. `Down_m = -(Altitude_m - first_marker_altitude)` in the
output convention.

`pcto.py` also contains a full N/E/Down/grade optimizer, but the current
reconstruction calls only `optimize_grade()`. Horizontal N/E stays with the
segment-anchored solution. `vertical.py` then integrates the optimized grade.

## Outputs and validation

`pipeline.run()` writes these files to `output_dir` (normally
`<input folder>/trajectory_output`):

- `trajectory_ned.csv`: time, latitude, longitude, altitude, North, East, Down.
- `trajectory_latlon.csv`: time, latitude, longitude, altitude, plus an `MM`
  label on rows nearest marker times in the desktop pipeline.

The CLI writes the same two coordinate files to `--outdir` (default: input
folder), but its latitude/longitude CSV has no `MM` column. The engine's
`structural_checks()` reports marker hit, coordinate round-trip, and path
length diagnostics. `--target` is read by `score()` and `make_plots()` only
**after** reconstruction, for evaluation; it is not an input to the trajectory
calculation.

## Other desktop branches

- **Data preparation:** `ConverterPage` -> `ConverterWorker` ?
  `hex_to_odometer.run_pipeline()`. Depending on selected steps, it converts
  ODO HEX files, a marker workbook, and an INS CSV or INLB HEX source into the
  input CSVs. This branch prepares data; it does not reconstruct a trajectory.
- **Overlay comparison:** `OverlayComparePage.select_file()` ?
  `OverlayLoadWorker` -> `overlay_compare.load_latlon()`. The page samples
  large paths for display, converts generated and target paths to a shared NED
  frame with `to_shared_ned()`, and optionally computes cross-track metrics
  with `cross_track()`. It renders 2D plots, altitude views, and optional
  `overlay_map.py` / `overlay_3d_map.py` web maps. `measurement.py`
  supplies distance and selected-point measurements.
- **Presentation helpers:** `trajectory_studio_port/trajectory_studio/theme.py` and `widgets.py`
  define the desktop palette, styling, and reusable UI widgets.

## Where to change behavior

| Goal | Start here |
| --- | --- |
| Add a run setting | `TrajectoryPage._build_controls()` and `run_reconstruction()` -> `Config` -> `pipeline.run()` -> `reconstruct()` |
| Change input CSV detection | `trajectory_studio_port/core/io_loaders.py` for the UI scan; `reconstruct_trajectory.py:discover_input_files()` for the engine scan |
| Change IMU, heading, or odometer math | `reconstruct_trajectory.py` |
| Change vertical profile math | `pcto.py:optimize_grade()` and `vertical.py` |
| Change output columns or diagnostics | `reconstruct_trajectory.py` and `trajectory_studio_port/core/pipeline.py` |
| Change UI plots or export actions | `trajectory_studio_port/trajectory_studio/app.py` |
| Change comparison metrics or maps | `overlay_compare.py`, `overlay_map.py`, `overlay_3d_map.py` |
