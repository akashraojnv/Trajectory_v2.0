import math

import numpy as np


def cumulative_route_distance(north, east):
    north = np.asarray(north, dtype=float)
    east = np.asarray(east, dtype=float)
    if len(north) == 0 or len(east) == 0:
        return np.asarray([], dtype=float)
    count = min(len(north), len(east))
    north = north[:count]
    east = east[:count]
    if count == 1:
        return np.asarray([0.0], dtype=float)
    step = np.hypot(np.diff(north), np.diff(east))
    step = np.where(np.isfinite(step), step, 0.0)
    return np.r_[0.0, np.cumsum(step)]


def latlon_to_local_ne(lat, lon):
    lat = np.asarray(lat, dtype=float)
    lon = np.asarray(lon, dtype=float)
    if len(lat) == 0 or len(lon) == 0:
        return np.asarray([], dtype=float), np.asarray([], dtype=float)
    count = min(len(lat), len(lon))
    lat = lat[:count]
    lon = lon[:count]
    lat0 = float(np.nanmean(lat)) if np.isfinite(lat).any() else 0.0
    lon0 = float(np.nanmean(lon)) if np.isfinite(lon).any() else 0.0
    north = (lat - lat0) * 111320.0
    east = (lon - lon0) * 111320.0 * max(math.cos(math.radians(lat0)), 1e-6)
    return north, east


def cumulative_latlon_distance(lat, lon):
    north, east = latlon_to_local_ne(lat, lon)
    return cumulative_route_distance(north, east)


def nearest_route_sample(x, y, sample_x, sample_y):
    sample_x = np.asarray(sample_x, dtype=float)
    sample_y = np.asarray(sample_y, dtype=float)
    if len(sample_x) == 0 or len(sample_y) == 0:
        return None
    count = min(len(sample_x), len(sample_y))
    dx = sample_x[:count] - float(x)
    dy = sample_y[:count] - float(y)
    d2 = dx * dx + dy * dy
    finite = np.isfinite(d2)
    if not finite.any():
        return None
    masked = np.where(finite, d2, np.inf)
    return int(np.argmin(masked))


def route_segment_distance(cumulative_distance, start_index, end_index):
    cumulative_distance = np.asarray(cumulative_distance, dtype=float)
    if start_index is None or end_index is None or len(cumulative_distance) == 0:
        return None
    a = int(start_index)
    b = int(end_index)
    if a < 0 or b < 0 or a >= len(cumulative_distance) or b >= len(cumulative_distance) or a == b:
        return None
    return float(abs(cumulative_distance[b] - cumulative_distance[a]))


def chord_distance(north, east, start_index, end_index):
    north = np.asarray(north, dtype=float)
    east = np.asarray(east, dtype=float)
    if start_index is None or end_index is None:
        return None
    a = int(start_index)
    b = int(end_index)
    count = min(len(north), len(east))
    if a < 0 or b < 0 or a >= count or b >= count or a == b:
        return None
    return float(math.hypot(north[b] - north[a], east[b] - east[a]))


def selected_point_metrics(cumulative_distance, north, east, altitude, start_index, end_index):
    cumulative_distance = np.asarray(cumulative_distance, dtype=float)
    north = np.asarray(north, dtype=float)
    east = np.asarray(east, dtype=float)
    altitude = np.asarray(altitude, dtype=float)
    along = route_segment_distance(cumulative_distance, start_index, end_index)
    chord = chord_distance(north, east, start_index, end_index)
    if along is None or chord is None:
        return {"valid": False, "message": "No measurement selected."}
    a = int(start_index)
    b = int(end_index)
    count = min(len(cumulative_distance), len(north), len(east), len(altitude))
    if a >= count or b >= count or not np.isfinite(altitude[a]) or not np.isfinite(altitude[b]):
        return {"valid": False, "message": "No valid measurement selected."}
    first = min(a, b)
    last = max(a, b)
    return {
        "valid": True,
        "start_index": a,
        "end_index": b,
        "first_index": first,
        "last_index": last,
        "along_m": along,
        "chord_m": chord,
        "start_chainage_m": float(cumulative_distance[a]),
        "end_chainage_m": float(cumulative_distance[b]),
        "start_alt_m": float(altitude[a]),
        "end_alt_m": float(altitude[b]),
        "net_altitude_change_m": float(altitude[b] - altitude[a]),
    }


def format_selected_point_metrics(metrics):
    if not metrics or not metrics.get("valid"):
        return (metrics or {}).get("message", "No measurement selected.")
    return (
        f"Manual measure     Along-route {metrics['along_m']:.2f} m     "
        f"Chord {metrics['chord_m']:.2f} m     "
        f"Start {metrics['start_chainage_m'] / 1000.0:.3f} km / {metrics['start_alt_m']:.2f} m     "
        f"End {metrics['end_chainage_m'] / 1000.0:.3f} km / {metrics['end_alt_m']:.2f} m     "
        f"Net altitude {metrics['net_altitude_change_m']:+.2f} m"
    )
