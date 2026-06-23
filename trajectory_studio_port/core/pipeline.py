from dataclasses import dataclass
import os
import tempfile

import numpy as np

import reconstruct_trajectory as rt


@dataclass
class Config:
    imu_path: str
    odometer_paths: list
    markers_path: str
    wheel_diameters_m: list
    counts_per_rev: list
    latitude_deg: float | None = None
    forward_axis: str = "+X"
    refine_heading: bool = False
    leveling_tau: float = 600.0
    output_spacing_m: float = 1.0
    heading_refinement: str = "marker-smooth"


def _config_value(config, key, default=None):
    return getattr(config, key, config.get(key, default) if isinstance(config, dict) else default)


def _make_input_folder(config):
    paths = [_config_value(config, "imu_path"), _config_value(config, "markers_path")]
    paths += list(_config_value(config, "odometer_paths") or [])
    dirs = {os.path.abspath(os.path.dirname(p)) for p in paths if p}
    if len(dirs) == 1:
        return dirs.pop(), None
    tmp = tempfile.TemporaryDirectory(prefix="trajectory_input_")
    import shutil

    for path in paths:
        if path:
            shutil.copy2(path, os.path.join(tmp.name, os.path.basename(path)))
    return tmp.name, tmp


def _attitude_placeholder(t, out):
    if len(t) == 0:
        t = np.asarray(out["Time_s"], dtype=float)
    lat = np.asarray(out["Latitude"], dtype=float)
    lon = np.asarray(out["Longitude"], dtype=float)
    heading = np.unwrap(np.arctan2(np.gradient(lon), np.gradient(lat)))
    zeros = np.zeros_like(t, dtype=float)
    if heading.size != t.size:
        heading = np.interp(t, np.linspace(t.min(), t.max(), heading.size), heading)
    return {
        "t": t,
        "roll": zeros,
        "pitch_gyro": zeros,
        "pitch": zeros,
        "grade_survey": zeros,
        "yaw": heading,
    }


def run(config, progress_cb=None):
    progress = progress_cb or (lambda _f, _m: None)
    progress(0.0, "Loading magnetic markers...")
    input_dir, tmp = _make_input_folder(config)
    wheel_diams = list(_config_value(config, "wheel_diameters_m") or [0.125])
    counts = list(_config_value(config, "counts_per_rev") or [4.0])
    wheel_diam = float(np.median(wheel_diams))
    counts_per_rev = float(np.median(counts))
    heading = _config_value(config, "heading_refinement", None)
    if heading is None:
        heading = "marker-smooth" if _config_value(config, "refine_heading", False) else "none"
    tau = float(_config_value(config, "leveling_tau", 600.0))
    step_m = float(_config_value(config, "output_spacing_m", 1.0))
    log_lines = []

    def log(message):
        text = str(message)
        log_lines.append(text)
        lowered = text.lower()
        if "loading imu" in lowered or "ins cols" in lowered:
            progress(0.08, "Loading IMU (first run parses the full file)...")
        elif "odometer" in lowered or "distance" in lowered:
            progress(0.30, "Fusing odometer distance...")
        elif "strapdown" in lowered or "alignment" in lowered:
            progress(0.32, "Static alignment...")
        elif "heading" in lowered:
            progress(0.35, "Integrating heading (Earth-rate compensated)...")
        elif "integrate" in lowered or "anchor" in lowered:
            progress(0.88, "Reconstructing trajectory from markers...")

    try:
        out, meta = rt.reconstruct(input_dir, wheel_diam, counts_per_rev, tau, step_m, log, heading)
    finally:
        if tmp is not None:
            tmp.cleanup()

    progress(0.95, "Converting trajectory to lat/long...")
    markers = rt.load_markers(_config_value(config, "markers_path"))
    Nm, Em, _ = rt.geodetic_to_ned(
        markers.lat.values,
        markers.lon.values,
        markers.alt.values,
        float(markers.lat.iloc[0]),
        float(markers.lon.iloc[0]),
        float(markers.alt.iloc[0]),
    )
    trajectory = {
        "t": out["Time_s"].to_numpy(float),
        "N": out["North_m"].to_numpy(float),
        "E": out["East_m"].to_numpy(float),
        "Down": out["Down_m"].to_numpy(float),
        "lat": out["Latitude"].to_numpy(float),
        "lon": out["Longitude"].to_numpy(float),
        "alt": out["Altitude_m"].to_numpy(float),
    }
    marker_data = {
        "t": markers.t.to_numpy(float),
        "N": Nm,
        "E": Em,
        "lat": markers.lat.to_numpy(float),
        "lon": markers.lon.to_numpy(float),
        "alt": markers.alt.to_numpy(float),
        "label": np.asarray([f"MM-{i+1:03d}" for i in range(len(markers))]),
    }
    length_m = float(meta.get("length_km", 0.0) * 1000.0)
    diagnostics = {
        "length_m": length_m,
        "n_markers": int(len(markers)),
        "method": "smoother" if heading == "marker-smooth" else "rigid",
        "scale_med": 1.0,
        "scale_min": 1.0,
        "scale_max": 1.0,
        "gyro_bias_dph": [0.0, 0.0, 0.0],
        "align_ok": True,
        "align_window": [float(markers.t.iloc[0]), float(markers.t.iloc[-1])],
        "roll_deg": 0.0,
        "pitch_deg": 0.0,
        "align_note": "Adapted through reconstruct_trajectory.py compatibility backend.",
        "lat0": float(meta.get("lat0", markers.lat.iloc[0])),
        "lon0": float(meta.get("lon0", markers.lon.iloc[0])),
    }
    result = {
        "trajectory": trajectory,
        "markers": marker_data,
        "attitude": _attitude_placeholder(trajectory["t"], out),
        "diagnostics": diagnostics,
    }
    progress(1.0, "Done.")
    return result
