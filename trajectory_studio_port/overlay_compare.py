import os
import re

import numpy as np
import pandas as pd

import reconstruct_trajectory as rt


def _norm(value):
    return re.sub(r"[^a-z0-9]", "", str(value).strip().lower())


def _match_latlon_columns(columns, path="<csv>"):
    names = list(columns)
    norm = {_norm(c): c for c in names}
    lat_keys = ["latitudedeg", "latitude", "lat"]
    lon_keys = ["longitudedeg", "longitude", "lon", "lng"]
    lat = next((norm[k] for k in lat_keys if k in norm), None)
    lon = next((norm[k] for k in lon_keys if k in norm), None)
    if lat is None:
        lat = next((c for c in names if "latitude" in _norm(c)), None)
    if lon is None:
        lon = next((c for c in names if "longitude" in _norm(c)), None)
    if lat is None or lon is None:
        raise ValueError(
            f"{os.path.basename(path)} is missing latitude/longitude columns. "
            f"Available columns: {', '.join(map(str, names))}"
        )
    return lat, lon


def _match_alt_column(columns):
    names = list(columns)
    norm = {_norm(c): c for c in names}
    alt_keys = ["altitudem", "altitude", "heightm", "height", "alt"]
    alt = next((norm[k] for k in alt_keys if k in norm), None)
    if alt is None:
        alt = next((c for c in names if "altitude" in _norm(c)), None)
    return alt


def load_latlon(path, progress_cb=None):
    progress = progress_cb or (lambda _m: None)
    header = pd.read_csv(path, nrows=0)
    lat_col, lon_col = _match_latlon_columns(header.columns, path)
    alt_col = _match_alt_column(header.columns)
    usecols = [lat_col, lon_col] + ([alt_col] if alt_col else [])
    chunks = []
    total = 0
    for chunk in pd.read_csv(path, usecols=usecols, chunksize=400000):
        total += len(chunk)
        progress(f"Reading {os.path.basename(path)}... ({total:,} rows)")
        lat = pd.to_numeric(chunk[lat_col], errors="coerce").to_numpy(float)
        lon = pd.to_numeric(chunk[lon_col], errors="coerce").to_numpy(float)
        alt = (
            pd.to_numeric(chunk[alt_col], errors="coerce").to_numpy(float)
            if alt_col
            else np.full(len(chunk), np.nan, dtype=float)
        )
        mask = np.isfinite(lat) & np.isfinite(lon)
        if mask.any():
            chunks.append(np.column_stack([lat[mask], lon[mask], alt[mask]]))
    if not chunks:
        raise ValueError(f"{os.path.basename(path)} has no valid latitude/longitude rows")
    arr = np.vstack(chunks)
    if len(arr) < 2:
        raise ValueError(f"{os.path.basename(path)} needs at least 2 valid points")
    if len(arr) > 20000:
        idx = np.unique(np.linspace(0, len(arr) - 1, 20000).astype(int))
        arr = arr[idx]
    return {
        "lat": arr[:, 0],
        "lon": arr[:, 1],
        "alt": arr[:, 2] if alt_col else None,
        "name": os.path.basename(path),
        "latcol": lat_col,
        "loncol": lon_col,
        "altcol": alt_col,
    }


def _polyline_length(north, east):
    north = np.asarray(north, dtype=float)
    east = np.asarray(east, dtype=float)
    if len(north) < 2:
        return 0.0
    return float(np.sum(np.hypot(np.diff(north), np.diff(east))))


def cross_track(generated_ne, target_ne):
    gn, ge = (np.asarray(generated_ne[0], float), np.asarray(generated_ne[1], float))
    tn, te = (np.asarray(target_ne[0], float), np.asarray(target_ne[1], float))
    if len(tn) < 2:
        return np.full(len(gn), np.nan)
    out = np.empty(len(gn), dtype=float)
    seg_n = tn[1:] - tn[:-1]
    seg_e = te[1:] - te[:-1]
    seg_len2 = seg_n * seg_n + seg_e * seg_e
    for i, (n, e) in enumerate(zip(gn, ge)):
        vn = n - tn[:-1]
        ve = e - te[:-1]
        u = np.clip((vn * seg_n + ve * seg_e) / np.maximum(seg_len2, 1e-12), 0.0, 1.0)
        pn = tn[:-1] + u * seg_n
        pe = te[:-1] + u * seg_e
        out[i] = float(np.min(np.hypot(n - pn, e - pe)))
    return out


def to_shared_ned(generated, target):
    source = generated if generated is not None else target
    lat0 = float(source["lat"][0])
    lon0 = float(source["lon"][0])
    h0 = 0.0

    def convert(data):
        if data is None:
            return None
        n, e, _ = rt.geodetic_to_ned(data["lat"], data["lon"], np.zeros_like(data["lat"]), lat0, lon0, h0)
        return n, e

    return convert(generated), convert(target)
