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
    output_spacing_m: float | None = 1.0
    heading_refinement: str = "marker-smooth"
    output_dir: str | None = None
    target_path: str | None = None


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


def _common_wheel_diameter(values):
    vals = [float(v) for v in (values or []) if v is not None]
    if not vals:
        return 0.1266
    if len(vals) > 1 and not np.allclose(vals, vals[0], rtol=0.0, atol=1e-9):
        return float(np.median(vals))
    return float(vals[0])


def _common_counts_per_rev(values):
    vals = [float(v) for v in (values or []) if v is not None]
    positives = [v for v in vals if v > 0]
    if not positives:
        return "auto"
    if len(positives) > 1 and not np.allclose(positives, positives[0], rtol=0.0, atol=1e-9):
        return float(np.median(positives))
    return float(positives[0])


def _latlon_with_mm_column(out, markers):
    latlon = out[["Time_s", "Latitude", "Longitude", "Altitude_m"]].copy()
    labels = np.full(len(latlon), "", dtype=object)
    if len(latlon) == 0:
        latlon["MM"] = labels
        return latlon

    times = latlon["Time_s"].to_numpy(float)
    marker_times = markers.t.to_numpy(float)
    if len(marker_times) == 0:
        latlon["MM"] = labels
        return latlon
    for marker_index, marker_time in enumerate(marker_times):
        if not np.isfinite(marker_time):
            continue
        row_index = int(np.nanargmin(np.abs(times - marker_time)))
        label = f"MM-{marker_index + 1:03d}"
        labels[row_index] = label if labels[row_index] == "" else f"{labels[row_index]},{label}"
    latlon["MM"] = labels
    return latlon


def run(config, progress_cb=None):
    progress = progress_cb or (lambda _f, _m: None)
    progress(0.0, "Loading magnetic markers...")
    input_dir, tmp = _make_input_folder(config)
    wheel_diams = list(_config_value(config, "wheel_diameters_m") or [0.1266])
    counts = list(_config_value(config, "counts_per_rev") or [0.0])
    wheel_diam = _common_wheel_diameter(wheel_diams)
    counts_per_rev = _common_counts_per_rev(counts)
    heading = _config_value(config, "heading_refinement", None)
    if heading is None:
        heading = "marker-smooth" if _config_value(config, "refine_heading", False) else "none"
    tau = float(_config_value(config, "leveling_tau", 600.0))
    configured_step = _config_value(config, "output_spacing_m", 1.0)
    step_m = None if configured_step is None else float(configured_step)
    base_output_parent = os.path.dirname(os.path.abspath(_config_value(config, "markers_path"))) or input_dir
    output_dir = _config_value(config, "output_dir", None) or os.path.join(base_output_parent, "trajectory_output")
    target_path = _config_value(config, "target_path", None)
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
        if len(wheel_diams) > 1 and not np.allclose(wheel_diams, wheel_diams[0], rtol=0.0, atol=1e-9):
            log(
                "  wheel diameter rows differ; reconstruct_trajectory.py accepts one common diameter, "
                f"using median {wheel_diam:.4f} m"
            )
        positive_counts = [float(v) for v in counts if float(v) > 0]
        if len(positive_counts) > 1 and not np.allclose(positive_counts, positive_counts[0], rtol=0.0, atol=1e-9):
            log(
                "  counts/rev rows differ; reconstruct_trajectory.py accepts one common CPR, "
                f"using median {counts_per_rev:.4g}"
            )
        out, meta = rt.reconstruct(input_dir, wheel_diam, counts_per_rev, tau, step_m, log, heading)
        markers = rt.load_markers(_config_value(config, "markers_path"))
        progress(0.93, "Writing trajectory CSV outputs...")
        os.makedirs(output_dir, exist_ok=True)
        ned_path = os.path.join(output_dir, "trajectory_ned.csv")
        latlon_path = os.path.join(output_dir, "trajectory_latlon.csv")
        out.to_csv(ned_path, index=False)
        _latlon_with_mm_column(out, markers).to_csv(latlon_path, index=False)
        log(f"wrote {ned_path}")
        log(f"wrote {latlon_path}")
        rt.structural_checks(out, meta, log)
        metrics = None
        if target_path:
            dist = rt.score(out, meta, target_path, log)
            metrics = {
                "mean": float(dist.mean()),
                "median": float(np.median(dist)),
                "rms": float(np.sqrt(np.mean(dist**2))),
                "p95": float(np.percentile(dist, 95)),
                "maximum": float(dist.max()),
            }
            rt.make_plots(out, meta, target_path, output_dir, log)
    finally:
        if tmp is not None:
            tmp.cleanup()

    progress(0.95, "Converting trajectory to lat/long...")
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
        "h0": float(meta.get("h0", markers.alt.iloc[0])),
        "wheel_diameter_m": wheel_diam,
        "counts_per_rev": counts_per_rev,
        "output_dir": output_dir,
        "trajectory_ned_path": ned_path,
        "trajectory_latlon_path": latlon_path,
        "output_rows": int(len(out)),
        "output_spacing_m": step_m,
        "log": log_lines,
    }
    result = {
        "trajectory": trajectory,
        "markers": marker_data,
        "attitude": _attitude_placeholder(trajectory["t"], out),
        "diagnostics": diagnostics,
        "metrics": metrics,
        "out": out,
        "meta": meta,
        "path": ned_path,
    }
    progress(1.0, "Done.")
    return result
