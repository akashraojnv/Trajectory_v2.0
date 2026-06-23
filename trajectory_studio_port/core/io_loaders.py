import glob
import os
import re

import pandas as pd


def _norm(value):
    return re.sub(r"[^a-z0-9]", "", str(value).strip().lower())


def _has_latlon(path):
    try:
        cols = [_norm(c) for c in pd.read_csv(path, nrows=0).columns]
    except Exception:
        return False
    has_lat = any(c in ("lat", "latitude", "latitudedeg") or "latitude" in c for c in cols)
    has_lon = any(c in ("lon", "lng", "long", "longitude", "longitudedeg") or "longitude" in c for c in cols)
    return has_lat and has_lon


def autodetect(folder):
    csvs = sorted(glob.glob(os.path.join(folder, "*.csv")))
    imu = None
    odometers = []
    markers = None
    for path in csvs:
        base = os.path.basename(path).lower()
        if imu is None and ("ins" in base or "imu" in base):
            imu = path
        if "odom" in base or re.search(r"odo", base):
            odometers.append(path)
    for path in csvs:
        base = os.path.basename(path).lower()
        if "gps" in base and "marker" in base:
            markers = path
            break
    if markers is None:
        for path in csvs:
            base = os.path.basename(path).lower()
            if "marker" in base and "latlon" in base:
                markers = path
                break
    if markers is None:
        for path in csvs:
            if "marker" in os.path.basename(path).lower() and _has_latlon(path):
                markers = path
                break
    return {"imu": imu, "odometers": sorted(odometers), "markers": markers}


def load_markers_latlon(path):
    from trajectory_studio_port.overlay_compare import _match_latlon_columns

    df = pd.read_csv(path)
    lat_col, lon_col = _match_latlon_columns(df.columns, path)
    out = pd.DataFrame()
    out["lat"] = pd.to_numeric(df[lat_col], errors="coerce")
    out["lon"] = pd.to_numeric(df[lon_col], errors="coerce")
    alt_col = next((c for c in df.columns if _norm(c) in ("alt", "altitude", "altitudem")), None)
    out["alt"] = pd.to_numeric(df[alt_col], errors="coerce") if alt_col else 0.0
    t_col = next((c for c in df.columns if _norm(c) in ("time", "times")), None)
    out["t"] = pd.to_numeric(df[t_col], errors="coerce") if t_col else range(len(out))
    out = out.dropna(subset=["lat", "lon"]).reset_index(drop=True)
    if len(out) < 1:
        raise ValueError("marker file has no valid latitude/longitude rows")
    return out
