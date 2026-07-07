# IPIG Navigation & Trajectory Studio

Reconstruct the trajectory of an inline-inspection pig (IPIG) from raw survey data.
The tool fuses **IMU** measurements, **3-wheel odometer** counts, and surveyed **GPS
markers** to produce a precise horizontal trajectory and altitude profile, exported in
both local **NED** and **WGS84 latitude/longitude/altitude** coordinates.

It ships two interfaces:

- a self-contained **command-line** engine (`reconstruct_trajectory.py`), and
- a **PyQt6 desktop app** (`trajectory_studio_port/`) with data preparation, overlay
  comparison, and 2D/3D map visualization.

## Features

- **Static alignment** — accelerometer leveling and gyro-bias estimation during the
  pre-launch stationary period.
- **Strapdown attitude** — quaternion integration of body rates, with re-leveling driven
  by a horizontal-travel prior.
- **Heading** — yaw extracted about gravity with Earth-rate compensation.
- **Odometer fusion** — robust along-track distance from up to three wheel encoders.
  Wheels of differing encoder resolution (e.g. mixed 4-count and 8-count) are normalised
  to a common scale before the robust median, so they combine correctly.
- **Marker anchoring** — per-segment similarity fit of the integrated path onto surveyed
  GPS fixes.
- **Altitude** — marker-constrained, shape-preserving PCHIP vertical profile (default).
  Two experimental opt-in modes exist:
  - `--altitude-mode pitch-fused` integrates INS pitch between markers; on current hardware
    the real pipe grade falls below the INS pitch noise floor, so it regresses vs PCHIP.
  - `--altitude-mode odo-fused` caps the gyro-pitch shape by the per-segment odometer-vs-GPS
    length excess (a ceiling that suppresses pitch noise) and blends to PCHIP by confidence.
    It is **no-regression by construction** — where the odometer signal is below the heading
    noise floor (all currently available datasets) it reduces exactly to PCHIP, and only
    activates on a genuinely steep, short, heading-quiet, gyro-corroborated feature.
  PCHIP remains the default.
- **Output** — resampled to ~1 m spacing; NED + geodetic CSVs.
- **GUI extras** — HEX→CSV odometer conversion, trajectory overlay/cross-track metrics,
  and interactive 2D (folium) / 3D (Cesium) maps.

## Project structure

| Path | Role |
|------|------|
| `reconstruct_trajectory.py` | Core CLI reconstruction engine (geodesy, IMU/odometer fusion, alignment, heading, attitude). |
| `trajectory_studio_port/qt_app.py` | PyQt6 GUI entry point. |
| `trajectory_studio_port/core/pipeline.py` | Config → reconstruction orchestration; calls the engine and altitude fusion. |
| `trajectory_studio_port/core/io_loaders.py` | Auto-detect IMU/odometer/marker CSVs in a folder. |
| `trajectory_studio_port/altitude_fusion.py` | Marker-constrained altitude/Down integration. |
| `trajectory_studio_port/hex_to_odometer.py` | ODO HEX binary parser → CSV. |
| `trajectory_studio_port/overlay_compare.py` | Cross-track metrics and NED conversion. |
| `trajectory_studio_port/overlay_map.py`, `overlay_3d_map.py` | 2D (folium) and 3D (Cesium) map rendering. |
| `trajectory_studio_port/trajectory_studio/` | UI layer (`app.py`, `theme.py`, `widgets.py`, `workers.py`). |
| `trajectory_gui.py` | Legacy matplotlib GUI, kept for reference. |
| `UNIVERSAL_USAGE.md` | Input-format details and quick-start usage. |
| `UI_PORTING_SPEC.md` | Full PyQt6 UI design specification. |

## Requirements

Python 3.10+ and:

```powershell
pip install numpy pandas scipy matplotlib PyQt6 PyQt6-WebEngine pyqtgraph folium
```

`scipy` is optional (used for heading refinement). `folium` and `PyQt6-WebEngine` are
optional too — the map features degrade gracefully when they are absent.

## Usage

### CLI

Validate an input folder without running:

```powershell
python reconstruct_trajectory.py --input PATH --inspect
```

Run a reconstruction with automatic encoder selection and plots:

```powershell
python reconstruct_trajectory.py --input PATH --outdir OUTPUT --plot
```

Common options: `--target REF.csv` (scoring/plot overlay), `--wheel-diameter`,
`--counts-per-rev` (`auto` or explicit), `--step-m` (output spacing), `--leveling-tau`,
`--heading-refinement {none,marker-smooth}`. See `--help` for the full list.

See [`UNIVERSAL_USAGE.md`](UNIVERSAL_USAGE.md) for the exact input-folder requirements.

### GUI

```powershell
python trajectory_studio_port/qt_app.py
```

See [`UI_PORTING_SPEC.md`](UI_PORTING_SPEC.md) for the UI design reference.

## Output

Written to the output directory:

- `trajectory_ned.csv` — `Time_s, Latitude, Longitude, Altitude_m, North_m, East_m, Down_m`
- `trajectory_latlon.csv` — `Time_s, Latitude, Longitude, Altitude_m`
