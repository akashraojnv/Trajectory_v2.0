import json
import os
import tempfile

import numpy as np

try:
    import folium
    from branca.element import Element

    FOLIUM_AVAILABLE = True
except ImportError:
    folium = None
    Element = None
    FOLIUM_AVAILABLE = False

try:
    from PyQt6.QtWebEngineCore import QWebEngineSettings
except ImportError:
    QWebEngineSettings = None

MAP_AVAILABLE = FOLIUM_AVAILABLE and QWebEngineSettings is not None

from trajectory_studio_port.measurement import cumulative_latlon_distance


def configure_web_view(map_view):
    if QWebEngineSettings is None:
        return
    settings = map_view.settings()
    attributes = QWebEngineSettings.WebAttribute
    for name in (
        "JavascriptEnabled",
        "LocalContentCanAccessRemoteUrls",
        "LocalContentCanAccessFileUrls",
        "WebGLEnabled",
        "Accelerated2dCanvasEnabled",
    ):
        attribute = getattr(attributes, name, None)
        if attribute is not None:
            settings.setAttribute(attribute, True)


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


def _path_payload(data, color, label, key):
    lat = np.asarray(data["lat"], dtype=float)
    lon = np.asarray(data["lon"], dtype=float)
    finite = np.isfinite(lat) & np.isfinite(lon)
    lat = lat[finite]
    lon = lon[finite]
    distance = cumulative_latlon_distance(lat, lon)
    return {
        "key": key,
        "label": label,
        "color": color,
        "coordinates": [[float(la), float(lo)] for la, lo in zip(lat.tolist(), lon.tolist())],
        "distance_m": [float(v) for v in distance.tolist()],
    }


def _measurement_css():
    return """
<style>
.measure-control {
  background: rgba(251,250,246,.94); color: #172230; border: 1px solid #D8D5CC;
  border-radius: 8px; padding: 9px; min-width: 210px; font: 12px "Segoe UI", sans-serif;
  box-shadow: 0 1px 5px rgba(0,0,0,.22);
}
.measure-title { font-weight: 700; margin-bottom: 6px; }
.measure-control select { width: 100%; margin-bottom: 6px; }
.measure-row { display: flex; gap: 5px; margin-bottom: 6px; }
.measure-control button {
  background: #EEECE5; color: #172230; border: 1px solid #D8D5CC; border-radius: 6px;
  padding: 4px 7px; font-weight: 600; cursor: pointer;
}
.measure-control button.active { background: #193A55; color: white; border-color: #193A55; }
#measureResult { line-height: 1.35; color: #34404A; }
</style>
"""


def _measurement_js(paths):
    payload = json.dumps(paths)
    return f"""
<script>
(function() {{
  const paths = {payload};
  if (!paths.length) return;
  const map = Object.values(window).find(v => v instanceof L.Map);
  if (!map) return;
  const state = {{ activeKey: paths[0].key, enabled: false, picks: [], markers: [], segment: null }};
  const control = L.control({{ position: "topright" }});
  control.onAdd = function() {{
    const div = L.DomUtil.create("div", "measure-control");
    div.innerHTML = `
      <div class="measure-title">Route measurement</div>
      <select id="measurePath"></select>
      <div class="measure-row">
        <button id="measureToggle">Measure</button>
        <button id="measureClear">Clear</button>
      </div>
      <div id="measureResult">Click two route points.</div>`;
    L.DomEvent.disableClickPropagation(div);
    L.DomEvent.disableScrollPropagation(div);
    return div;
  }};
  control.addTo(map);
  const select = document.getElementById("measurePath");
  const toggle = document.getElementById("measureToggle");
  const clear = document.getElementById("measureClear");
  const result = document.getElementById("measureResult");
  for (const path of paths) {{
    const option = document.createElement("option");
    option.value = path.key;
    option.textContent = path.label;
    select.appendChild(option);
  }}
  function activePath() {{
    return paths.find(p => p.key === state.activeKey) || paths[0];
  }}
  function haversineMeters(a, b) {{
    const r = 6371008.8;
    const p1 = a[0] * Math.PI / 180, p2 = b[0] * Math.PI / 180;
    const dp = (b[0] - a[0]) * Math.PI / 180;
    const dl = (b[1] - a[1]) * Math.PI / 180;
    const h = Math.sin(dp / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2;
    return 2 * r * Math.asin(Math.sqrt(h));
  }}
  function nearest(path, latlng) {{
    let best = null;
    for (let i = 0; i < path.coordinates.length; i++) {{
      const c = path.coordinates[i];
      const d = latlng.distanceTo(L.latLng(c[0], c[1]));
      if (!best || d < best.distance) best = {{ index: i, distance: d, coordinate: c }};
    }}
    return best;
  }}
  function removeMeasurement() {{
    for (const marker of state.markers) map.removeLayer(marker);
    state.markers = [];
    if (state.segment) map.removeLayer(state.segment);
    state.segment = null;
    state.picks = [];
    result.textContent = "Click two route points.";
  }}
  function drawMeasurement() {{
    if (state.picks.length !== 2) return;
    const path = activePath();
    const a = state.picks[0], b = state.picks[1];
    const lo = Math.min(a.index, b.index);
    const hi = Math.max(a.index, b.index);
    const segment = path.coordinates.slice(lo, hi + 1);
    if (state.segment) map.removeLayer(state.segment);
    state.segment = L.polyline(segment, {{ color: "#F2C94C", weight: 8, opacity: 0.92 }}).addTo(map);
    const along = Math.abs(path.distance_m[b.index] - path.distance_m[a.index]);
    const chord = haversineMeters(a.coordinate, b.coordinate);
    result.innerHTML = `<b>${{path.label}}</b><br>Along-route: ${{along.toFixed(2)}} m<br>Horizontal chord: ${{chord.toFixed(2)}} m`;
  }}
  select.onchange = () => {{ state.activeKey = select.value; removeMeasurement(); }};
  toggle.onclick = () => {{
    state.enabled = !state.enabled;
    toggle.classList.toggle("active", state.enabled);
    result.textContent = state.enabled ? "Click first route point." : "Measure mode off.";
  }};
  clear.onclick = removeMeasurement;
  map.on("click", event => {{
    if (!state.enabled) return;
    const path = activePath();
    const pick = nearest(path, event.latlng);
    if (!pick) return;
    if (state.picks.length === 2) removeMeasurement();
    state.picks.push(pick);
    const marker = L.circleMarker(pick.coordinate, {{
      radius: state.picks.length === 1 ? 7 : 8,
      color: "#172230",
      weight: 2,
      fillColor: path.color,
      fillOpacity: 1
    }}).addTo(map);
    state.markers.push(marker);
    result.textContent = state.picks.length === 1 ? "Click second route point." : "";
    drawMeasurement();
  }});
}})();
</script>
"""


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
    measure_paths = []
    if need_generated and generated is not None:
        paths.append((generated, generated_color, "Generated trajectory"))
        measure_paths.append(_path_payload(generated, generated_color, "Generated trajectory", "generated"))
    if need_target and target is not None:
        paths.append((target, target_color, "Target route"))
        measure_paths.append(_path_payload(target, target_color, "Target route", "target"))
    if not paths:
        return None

    all_lat = np.concatenate([p[0]["lat"] for p in paths])
    all_lon = np.concatenate([p[0]["lon"] for p in paths])
    center = [float(np.mean(all_lat)), float(np.mean(all_lon))]

    fmap = folium.Map(location=center, zoom_start=15, tiles=None)
    fmap.get_root().header.add_child(Element(_measurement_css()))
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
        mm_mask = np.asarray(data.get("mm_mask", np.zeros(len(lat), dtype=bool)), dtype=bool)
        mm_labels = np.asarray(data.get("mm_label", np.full(len(lat), "", dtype=object)), dtype=object)
        if len(mm_mask) != len(lat):
            mm_mask = np.zeros(len(lat), dtype=bool)
        if len(mm_labels) != len(lat):
            mm_labels = np.full(len(lat), "", dtype=object)
        for marker_coord, marker_label in zip(np.column_stack([lat[mm_mask], lon[mm_mask]]).tolist(), mm_labels[mm_mask].tolist()):
            folium.RegularPolygonMarker(
                location=marker_coord,
                number_of_sides=3,
                radius=8,
                rotation=0,
                color="#FBFAF6",
                weight=1,
                fill=True,
                fill_color="#D98732",
                fill_opacity=1.0,
                tooltip=f"{label} {marker_label}",
            ).add_to(fmap)

    folium.LayerControl(collapsed=False).add_to(fmap)
    fmap.get_root().html.add_child(Element(_measurement_js(measure_paths)))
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
