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
    settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
    settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)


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
        folium.PolyLine(coords, color=color, weight=3, opacity=0.9, tooltip=label).add_to(fmap)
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
    fmap.fit_bounds(
        [
            [float(all_lat.min()), float(all_lon.min())],
            [float(all_lat.max()), float(all_lon.max())],
        ]
    )

    handle, path = tempfile.mkstemp(suffix=".html", prefix="overlay_map_")
    os.close(handle)
    fmap.save(path)

    if previous_html_path and os.path.exists(previous_html_path):
        try:
            os.remove(previous_html_path)
        except OSError:
            pass
    return path
