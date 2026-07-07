import json
import os
import tempfile

import numpy as np

from trajectory_studio_port.measurement import cumulative_latlon_distance


CESIUM_BASE_URL = "https://cesium.com/downloads/cesiumjs/releases/1.142/Build/Cesium/"
CESIUM_CDN_JS = CESIUM_BASE_URL + "Cesium.js"
CESIUM_CDN_CSS = CESIUM_BASE_URL + "Widgets/widgets.css"


def placeholder_3d_html():
    return (
        "<html><body style='font-family:sans-serif;color:#888;"
        "display:flex;align-items:center;justify-content:center;"
        "height:100%;margin:0;text-align:center'>"
        "<p>Plot a comparison to see the altitude-aware 3D trajectory.</p>"
        "</body></html>"
    )


def _path_payload(data, color, label):
    lat = np.asarray(data["lat"], dtype=float)
    lon = np.asarray(data["lon"], dtype=float)
    alt = data.get("alt")
    if alt is None:
        alt = np.zeros_like(lat)
    else:
        alt = np.asarray(alt, dtype=float)
        finite_alt = np.isfinite(alt)
        fill = float(np.nanmedian(alt[finite_alt])) if finite_alt.any() else 0.0
        alt = np.where(finite_alt, alt, fill)
    finite = np.isfinite(lat) & np.isfinite(lon) & np.isfinite(alt)
    lat_f = lat[finite]
    lon_f = lon[finite]
    alt_f = alt[finite]
    distance_m = cumulative_latlon_distance(lat_f, lon_f)
    coordinates = [
        [float(lo), float(la), float(h)]
        for la, lo, h in zip(lat_f.tolist(), lon_f.tolist(), alt_f.tolist())
    ]
    mm_mask = np.asarray(data.get("mm_mask", np.zeros(len(lat), dtype=bool)), dtype=bool)
    mm_labels = np.asarray(data.get("mm_label", np.full(len(lat), "", dtype=object)), dtype=object)
    if len(mm_mask) != len(lat):
        mm_mask = np.zeros(len(lat), dtype=bool)
    if len(mm_labels) != len(lat):
        mm_labels = np.full(len(lat), "", dtype=object)
    marker_mask = finite & mm_mask
    markers = [
        {"label": str(marker_label), "coordinate": [float(lo), float(la), float(h)]}
        for la, lo, h, marker_label in zip(
            lat[marker_mask].tolist(),
            lon[marker_mask].tolist(),
            alt[marker_mask].tolist(),
            mm_labels[marker_mask].tolist(),
        )
    ]
    return {"label": label, "color": color, "coordinates": coordinates, "distance_m": [float(v) for v in distance_m.tolist()], "markers": markers}


def render_3d_overlay_map(
    generated,
    target,
    need_generated,
    need_target,
    generated_color="#B94842",
    target_color="#356E9A",
    previous_html_path=None,
    altitude_exaggeration=1.0,
):
    paths = []
    if need_generated and generated is not None:
        paths.append(_path_payload(generated, generated_color, "Generated trajectory"))
    if need_target and target is not None:
        paths.append(_path_payload(target, target_color, "Target route"))
    paths = [p for p in paths if len(p["coordinates"]) >= 2]
    if not paths:
        return None

    all_coords = np.asarray([pt for path in paths for pt in path["coordinates"]], dtype=float)
    center_lon = float(np.mean(all_coords[:, 0]))
    center_lat = float(np.mean(all_coords[:, 1]))
    lon_span = float(np.ptp(all_coords[:, 0]))
    lat_span = float(np.ptp(all_coords[:, 1]))
    visual_heights = []
    for path in paths:
        coords = path["coordinates"]
        min_altitude = min(c[2] for c in coords)
        visual_heights.extend(5.0 + (c[2] - min_altitude) * altitude_exaggeration for c in coords)
    vertical_span = float(np.ptp(visual_heights)) if visual_heights else 0.0
    height = max(800.0, max(lon_span, lat_span) * 111320.0 * 2.5, vertical_span * 10.0)
    token = os.environ.get("CESIUM_ION_TOKEN", "").strip()
    html = _build_html(
        paths,
        center_lon,
        center_lat,
        height,
        token,
        altitude_exaggeration,
    )
    handle, path = tempfile.mkstemp(suffix=".html", prefix="overlay_3d_map_")
    os.close(handle)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html)
    if previous_html_path and os.path.exists(previous_html_path):
        try:
            os.remove(previous_html_path)
        except OSError:
            pass
    return path


def _build_html(paths, center_lon, center_lat, camera_height, token, altitude_exaggeration):
    payload = json.dumps(paths)
    token_js = json.dumps(token)
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <script>window.CESIUM_BASE_URL = "{CESIUM_BASE_URL}";</script>
  <script src="{CESIUM_CDN_JS}"></script>
  <script src="qrc:///qtwebchannel/qwebchannel.js"></script>
  <link href="{CESIUM_CDN_CSS}" rel="stylesheet">
  <style>
    html, body, #cesiumContainer {{ width:100%; height:100%; margin:0; padding:0; overflow:hidden; background:#172230; }}
    .cesium-viewer-bottom {{ display:none; }}
    #legend {{
      position:absolute; left:14px; top:14px; z-index:2; background:rgba(251,250,246,.92);
      color:#172230; border:1px solid #D8D5CC; border-radius:8px; padding:10px 12px;
      font:13px "Segoe UI", sans-serif; line-height:1.45;
    }}
    #controls {{
      position:absolute; right:14px; top:14px; z-index:2; background:rgba(251,250,246,.94);
      color:#172230; border:1px solid #D8D5CC; border-radius:8px; padding:10px;
      font:12px "Segoe UI", sans-serif; min-width:245px;
    }}
    #controls .group {{ margin-bottom:8px; }}
    #controls .group:last-child {{ margin-bottom:0; }}
    #controls .label {{ color:#66717D; font-weight:700; margin-bottom:5px; }}
    #controls button {{
      background:#EEECE5; color:#172230; border:1px solid #D8D5CC; border-radius:6px;
      padding:5px 7px; margin:2px 2px 2px 0; font-weight:600; cursor:pointer;
    }}
    #controls button.active {{ background:#193A55; color:white; border-color:#193A55; }}
    #mapTools {{
      position:absolute; right:14px; bottom:14px; z-index:3; background:rgba(251,250,246,.94);
      color:#172230; border:1px solid #D8D5CC; border-radius:8px; padding:8px;
      font:12px "Segoe UI", sans-serif;
    }}
    #mapTools button {{
      background:#EEECE5; color:#172230; border:1px solid #D8D5CC; border-radius:6px;
      padding:5px 7px; margin:2px; font-weight:600; cursor:pointer;
    }}
    #mapTools button.active {{ background:#193A55; color:white; border-color:#193A55; }}
    #mapTools select {{ display:block; width:100%; margin:4px 2px; font:12px "Segoe UI", sans-serif; }}
    #measureResult3d {{ max-width:230px; margin:4px 2px 0; line-height:1.35; color:#34404A; }}
    #selectBox {{
      position:absolute; z-index:4; border:2px solid #20A464; background:rgba(32,164,100,.15);
      pointer-events:none; display:none;
    }}
    #selectHint {{
      position:absolute; left:14px; bottom:14px; z-index:3; background:rgba(25,58,85,.92);
      color:white; border-radius:8px; padding:8px 10px; font:12px "Segoe UI", sans-serif; display:none;
    }}
    .hiddenPanel {{ display:none; }}
    .swatch {{ display:inline-block; width:11px; height:11px; border-radius:50%; margin-right:7px; vertical-align:-1px; }}
  </style>
</head>
<body>
  <div id="cesiumContainer"></div>
  <div id="legend"></div>
  <div id="mapTools">
    <button id="toggleLegend">Hide legend</button>
    <button id="toggleSettings">Hide settings</button>
    <button id="boxSelect">Box select</button>
    <button id="measure3d">Measure</button>
    <button id="clearMeasure3d">Clear measure</button>
    <select id="measurePath3d"></select>
    <div id="measureResult3d">Click two route points.</div>
  </div>
  <div id="selectBox"></div>
  <div id="selectHint"></div>
  <div id="controls">
    <div class="group">
      <div class="label">Base map</div>
      <button id="modeSatellite" class="active">Satellite</button>
      <button id="modeHybrid">Hybrid</button>
      <button id="modeStreet">Street</button>
      <button id="modeTopo">Topo</button>
      <button id="modeRelief">Relief</button>
    </div>
    <div class="group">
      <div class="label">View angle</div>
      <button id="viewOblique" class="active">Oblique</button>
      <button id="viewTop">Top</button>
      <button id="viewLow">Low</button>
      <button id="viewSide">Side</button>
      <button id="viewPath">Path</button>
    </div>
    <div class="group">
      <div class="label">Trajectory</div>
      <button id="toggleCurtain" class="active">Curtain</button>
      <button id="toggleLighting" class="active">Lighting</button>
      <button id="toggleDepth" class="active">Depth</button>
    </div>
  </div>
  <script>
    let viewer = null;
    const ionToken = {token_js};
    function showFailure(error) {{
      document.body.innerHTML = "<div style='font:14px Segoe UI,sans-serif;color:#DDE5E8;background:#172230;height:100%;display:flex;align-items:center;justify-content:center;text-align:center;padding:24px'>Cesium 3D map could not initialize.<br>" + error + "</div>";
      console.error(error);
    }}
    if (typeof Cesium === "undefined") {{
      showFailure("Cesium JavaScript did not load. Check internet access or allow the embedded web view to load cesium.com assets.");
    }} else {{
    try {{
      if (ionToken) Cesium.Ion.defaultAccessToken = ionToken;
      viewer = new Cesium.Viewer("cesiumContainer", {{
        animation: false,
        timeline: false,
        geocoder: false,
        homeButton: true,
        sceneModePicker: true,
        navigationHelpButton: true,
        baseLayerPicker: false,
        fullscreenButton: true,
        vrButton: false,
        infoBox: true,
        selectionIndicator: true,
        shouldAnimate: false,
        baseLayer: new Cesium.ImageryLayer(new Cesium.UrlTemplateImageryProvider({{
          url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{{z}}/{{y}}/{{x}}",
          credit: "Esri World Imagery"
        }})),
        terrainProvider: new Cesium.EllipsoidTerrainProvider(),
        useBrowserRecommendedResolution: true,
        targetFrameRate: 45
      }});
      viewer.scene.globe.depthTestAgainstTerrain = true;
      viewer.scene.globe.enableLighting = true;
      viewer.scene.skyAtmosphere.show = true;
      viewer.scene.renderError.addEventListener((_scene, error) => showFailure(error));

      function imagery(url, credit) {{
        return new Cesium.UrlTemplateImageryProvider({{ url, credit }});
      }}
      const layers = viewer.imageryLayers;
      const satelliteLayer = layers.get(0);
      const labelsLayer = layers.addImageryProvider(imagery(
        "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{{z}}/{{y}}/{{x}}",
        "Esri Boundaries and Places"
      ));
      const streetLayer = layers.addImageryProvider(imagery(
        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{{z}}/{{y}}/{{x}}",
        "Esri World Street Map"
      ));
      const topoLayer = layers.addImageryProvider(imagery(
        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{{z}}/{{y}}/{{x}}",
        "Esri World Topographic Map"
      ));
      const reliefLayer = layers.addImageryProvider(imagery(
        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Shaded_Relief/MapServer/tile/{{z}}/{{y}}/{{x}}",
        "Esri World Shaded Relief"
      ));
      labelsLayer.show = false;
      streetLayer.show = false;
      topoLayer.show = false;
      reliefLayer.show = false;

      const paths = {payload};
      const mmTriangleSvg = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='32' height='32' viewBox='0 0 32 32'%3E%3Cpath d='M16 3 L30 28 L2 28 Z' fill='%23D98732' stroke='%23FBFAF6' stroke-width='3'/%3E%3C/svg%3E";
      const altitudeExaggeration = {float(altitude_exaggeration)!r};
      const heightLabel = altitudeExaggeration === 1
        ? "Height: 5 m + relative Altitude_m"
        : `Height: 5 m + relative Altitude_m x ${{altitudeExaggeration}}`;
      const legend = document.getElementById("legend");
      const markerCount = paths.reduce((total, p) => total + ((p.markers || []).length), 0);
      legend.innerHTML = "<b>Cesium 3D trajectory</b><br>" + paths.map(p =>
        `<span class="swatch" style="background:${{p.color}}"></span>${{p.label}}`
      ).join("<br>") + "<br><span class='swatch' style='background:#1E88E5'></span>Dips / falling slopes"
        + "<br><span class='swatch' style='background:#20A464'></span>Rises / climbing slopes"
        + (markerCount ? "<br><span class='swatch' style='background:#D98732'></span>MM markers" : "")
        + `<br><span style='color:#66717D'>${{heightLabel}}</span>`;

      function color(hex, alpha=1.0) {{
        return Cesium.Color.fromCssColorString(hex).withAlpha(alpha);
      }}
      function displayHeight(path, coordinate) {{
        if (path.minAltitude === undefined) {{
          path.minAltitude = Math.min(...path.coordinates.map(c => c[2]));
        }}
        return 5 + (coordinate[2] - path.minAltitude) * altitudeExaggeration;
      }}
      function slopeColor(deltaAltitude, fallbackColor) {{
        if (deltaAltitude > 0.02) return color("#20A464", 1.0);
        if (deltaAltitude < -0.02) return color("#1E88E5", 1.0);
        return color(fallbackColor, 1.0);
      }}
      function slopeKind(deltaAltitude) {{
        if (deltaAltitude > 0.02) return "rise";
        if (deltaAltitude < -0.02) return "dip";
        return "flat";
      }}
      let selectionBridge = null;
      if (typeof QWebChannel !== "undefined" && typeof qt !== "undefined" && qt.webChannelTransport) {{
        new QWebChannel(qt.webChannelTransport, channel => {{
          selectionBridge = channel.objects.selectionBridge || null;
        }});
      }}
      const selectBox = document.getElementById("selectBox");
      const selectHint = document.getElementById("selectHint");
      let boxSelectEnabled = false;
      let dragStart = null;
      let selectionPreview = [];
      let measureEnabled = false;
      let measurePicks = [];
      let measureEntities = [];
      let activeMeasureIndex = 0;
      const measureSelect = document.getElementById("measurePath3d");
      const measureButton = document.getElementById("measure3d");
      const clearMeasureButton = document.getElementById("clearMeasure3d");
      const measureResult = document.getElementById("measureResult3d");
      paths.forEach((path, index) => {{
        const option = document.createElement("option");
        option.value = String(index);
        option.textContent = path.label;
        measureSelect.appendChild(option);
      }});
      function activeMeasurePath() {{
        return paths[activeMeasureIndex] || paths[0];
      }}
      function haversineMeters(a, b) {{
        const r = 6371008.8;
        const p1 = a[1] * Math.PI / 180, p2 = b[1] * Math.PI / 180;
        const dp = (b[1] - a[1]) * Math.PI / 180;
        const dl = (b[0] - a[0]) * Math.PI / 180;
        const h = Math.sin(dp / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2;
        return 2 * r * Math.asin(Math.sqrt(h));
      }}
      function clearMeasure() {{
        for (const entity of measureEntities) viewer.entities.remove(entity);
        measureEntities = [];
        measurePicks = [];
        measureResult.textContent = "Click two route points.";
      }}
      function nearestMeasurePick(position) {{
        const path = activeMeasurePath();
        let best = null;
        for (let i = 0; i < path.coordinates.length; i++) {{
          const c = path.coordinates[i];
          const cartesian = Cesium.Cartesian3.fromDegrees(c[0], c[1], displayHeight(path, c));
          const screen = Cesium.SceneTransforms.worldToWindowCoordinates
            ? Cesium.SceneTransforms.worldToWindowCoordinates(viewer.scene, cartesian)
            : viewer.scene.cartesianToCanvasCoordinates(cartesian);
          if (!screen) continue;
          const dx = screen.x - position.x;
          const dy = screen.y - position.y;
          const d2 = dx * dx + dy * dy;
          if (!best || d2 < best.d2) best = {{ index: i, coordinate: c, d2 }};
        }}
        return best;
      }}
      function drawMeasure() {{
        if (measurePicks.length !== 2) return;
        const path = activeMeasurePath();
        const a = measurePicks[0];
        const b = measurePicks[1];
        const lo = Math.min(a.index, b.index);
        const hi = Math.max(a.index, b.index);
        const flat = [];
        for (const c of path.coordinates.slice(lo, hi + 1)) {{
          flat.push(c[0], c[1], displayHeight(path, c) + 2.0);
        }}
        measureEntities.push(viewer.entities.add({{
          name: "Measured route segment",
          polyline: {{
            positions: Cesium.Cartesian3.fromDegreesArrayHeights(flat),
            width: 12,
            material: Cesium.Color.YELLOW.withAlpha(0.94),
            depthFailMaterial: Cesium.Color.YELLOW.withAlpha(0.55),
            clampToGround: false
          }}
        }}));
        const along = Math.abs(path.distance_m[b.index] - path.distance_m[a.index]);
        const chord = haversineMeters(a.coordinate, b.coordinate);
        measureResult.innerHTML = `<b>${{path.label}}</b><br>Along-route: ${{along.toFixed(2)}} m<br>Horizontal chord: ${{chord.toFixed(2)}} m`;
      }}
      function addMeasurePick(pick) {{
        const path = activeMeasurePath();
        if (measurePicks.length === 2) clearMeasure();
        measurePicks.push(pick);
        measureEntities.push(viewer.entities.add({{
          name: "Measured route point",
          position: Cesium.Cartesian3.fromDegrees(pick.coordinate[0], pick.coordinate[1], displayHeight(path, pick.coordinate) + 3.0),
          point: {{ pixelSize: 14, color: color(path.color), outlineColor: Cesium.Color.WHITE, outlineWidth: 2, disableDepthTestDistance: Number.POSITIVE_INFINITY }}
        }}));
        measureResult.textContent = measurePicks.length === 1 ? "Click second route point." : "";
        drawMeasure();
      }}
      function setMeasureEnabled(enabled) {{
        measureEnabled = enabled;
        measureButton.classList.toggle("active", measureEnabled);
        if (measureEnabled) {{
          setBoxSelectEnabled(false);
          measureResult.textContent = "Click first route point.";
        }} else {{
          measureResult.textContent = "Measure mode off.";
        }}
      }}
      measureSelect.onchange = () => {{ activeMeasureIndex = Number(measureSelect.value) || 0; clearMeasure(); }};
      measureButton.onclick = () => setMeasureEnabled(!measureEnabled);
      clearMeasureButton.onclick = clearMeasure;

      function setSelectionHint(text, visible=true) {{
        selectHint.textContent = text;
        selectHint.style.display = visible ? "block" : "none";
      }}
      function clearSelectionPreview() {{
        for (const entity of selectionPreview) viewer.entities.remove(entity);
        selectionPreview = [];
      }}
      function setBoxSelectEnabled(enabled) {{
        if (enabled && measureEnabled) setMeasureEnabled(false);
        boxSelectEnabled = enabled;
        document.getElementById("boxSelect").classList.toggle("active", boxSelectEnabled);
        if (boxSelectEnabled) {{
          setSelectionHint("Drag a box on the map to select trajectory points.");
          viewer.scene.screenSpaceCameraController.enableRotate = false;
          viewer.scene.screenSpaceCameraController.enableTranslate = false;
        }} else {{
          dragStart = null;
          selectBox.style.display = "none";
          setSelectionHint("", false);
          viewer.scene.screenSpaceCameraController.enableRotate = true;
          viewer.scene.screenSpaceCameraController.enableTranslate = true;
        }}
      }}
      function canvasRectFromPoints(a, b) {{
        return {{
          left: Math.min(a.x, b.x),
          top: Math.min(a.y, b.y),
          right: Math.max(a.x, b.x),
          bottom: Math.max(a.y, b.y)
        }};
      }}
      function updateSelectBox(a, b) {{
        const r = canvasRectFromPoints(a, b);
        selectBox.style.left = `${{r.left}}px`;
        selectBox.style.top = `${{r.top}}px`;
        selectBox.style.width = `${{Math.max(1, r.right - r.left)}}px`;
        selectBox.style.height = `${{Math.max(1, r.bottom - r.top)}}px`;
        selectBox.style.display = "block";
      }}
      function canvasPositionFromMouseEvent(event) {{
        const rect = viewer.canvas.getBoundingClientRect();
        return {{
          x: event.clientX - rect.left,
          y: event.clientY - rect.top
        }};
      }}
      function collectBoxSelection(a, b) {{
        const r = canvasRectFromPoints(a, b);
        let best = null;
        for (const path of paths) {{
          const selected = [];
          for (const c of path.coordinates) {{
            const h = displayHeight(path, c);
            const cartesian = Cesium.Cartesian3.fromDegrees(c[0], c[1], h);
            const screen = Cesium.SceneTransforms.worldToWindowCoordinates
              ? Cesium.SceneTransforms.worldToWindowCoordinates(viewer.scene, cartesian)
              : viewer.scene.cartesianToCanvasCoordinates(cartesian);
            if (!screen) continue;
            if (screen.x >= r.left && screen.x <= r.right && screen.y >= r.top && screen.y <= r.bottom) {{
              selected.push(c);
            }}
          }}
          if (selected.length >= 2 && (!best || selected.length > best.coordinates.length)) {{
            best = {{ label: path.label, color: path.color, coordinates: selected }};
          }}
        }}
        return best;
      }}
      function showSelectionOnMap(selection) {{
        clearSelectionPreview();
        if (!selection) return;
        const path = paths.find(p => p.label === selection.label) || paths[0];
        const flat = [];
        for (const c of selection.coordinates) {{
          flat.push(c[0], c[1], displayHeight(path, c) + 1.5);
        }}
        selectionPreview.push(viewer.entities.add({{
          name: "Selected altitude range",
          polyline: {{
            positions: Cesium.Cartesian3.fromDegreesArrayHeights(flat),
            width: 12,
            material: Cesium.Color.YELLOW.withAlpha(0.92),
            depthFailMaterial: Cesium.Color.YELLOW.withAlpha(0.55),
            clampToGround: false
          }}
        }}));
      }}
      function finishBoxSelection(endPosition) {{
        selectBox.style.display = "none";
        if (!dragStart) return;
        const startPosition = dragStart;
        dragStart = null;
        setBoxSelectEnabled(false);
        let selection = null;
        try {{
          selection = collectBoxSelection(startPosition, endPosition);
        }} catch (error) {{
          setSelectionHint("Could not complete box selection.");
          console.error(error);
          setTimeout(() => setSelectionHint("", false), 2200);
          return;
        }}
        if (!selection) {{
          setSelectionHint("No trajectory points found in selected box.");
          setTimeout(() => setSelectionHint("", false), 2200);
          return;
        }}
        showSelectionOnMap(selection);
        setSelectionHint(`Selected ${{selection.coordinates.length}} points. Opening altitude analysis...`);
        setTimeout(() => setSelectionHint("", false), 2400);
        if (selectionBridge && selectionBridge.selectAltitudeRange) {{
          selectionBridge.selectAltitudeRange(JSON.stringify(selection));
        }}
      }}
      function setActive(ids, activeId) {{
        for (const id of ids) document.getElementById(id).classList.toggle("active", id === activeId);
      }}
      function setBaseMap(mode) {{
        satelliteLayer.show = mode === "satellite" || mode === "hybrid";
        labelsLayer.show = mode === "hybrid";
        streetLayer.show = mode === "street";
        topoLayer.show = mode === "topo";
        reliefLayer.show = mode === "relief";
        setActive(["modeSatellite", "modeHybrid", "modeStreet", "modeTopo", "modeRelief"],
          mode === "hybrid" ? "modeHybrid" :
          mode === "street" ? "modeStreet" :
          mode === "topo" ? "modeTopo" :
          mode === "relief" ? "modeRelief" : "modeSatellite");
      }}
      function flyView(name) {{
        const presets = {{
          oblique: {{ heading: 0, pitch: -50, height: {camera_height:.2f} }},
          top: {{ heading: 0, pitch: -89, height: {max(camera_height * 1.35, 1000.0):.2f} }},
          low: {{ heading: 35, pitch: -18, height: {max(camera_height * 0.38, 250.0):.2f} }},
          side: {{ heading: 90, pitch: -32, height: {max(camera_height * 0.75, 450.0):.2f} }},
          path: {{ heading: 35, pitch: -38, height: {max(camera_height * 0.55, 350.0):.2f} }}
        }};
        const p = presets[name] || presets.oblique;
        viewer.camera.flyTo({{
          destination: Cesium.Cartesian3.fromDegrees({center_lon:.10f}, {center_lat:.10f}, p.height),
          orientation: {{
            heading: Cesium.Math.toRadians(p.heading),
            pitch: Cesium.Math.toRadians(p.pitch),
            roll: 0
          }},
          duration: 0.65
        }});
        setActive(["viewOblique", "viewTop", "viewLow", "viewSide", "viewPath"],
          name === "top" ? "viewTop" :
          name === "low" ? "viewLow" :
          name === "side" ? "viewSide" :
          name === "path" ? "viewPath" : "viewOblique");
      }}
      document.getElementById("modeSatellite").onclick = () => setBaseMap("satellite");
      document.getElementById("modeHybrid").onclick = () => setBaseMap("hybrid");
      document.getElementById("modeStreet").onclick = () => setBaseMap("street");
      document.getElementById("modeTopo").onclick = () => setBaseMap("topo");
      document.getElementById("modeRelief").onclick = () => setBaseMap("relief");
      document.getElementById("viewOblique").onclick = () => flyView("oblique");
      document.getElementById("viewTop").onclick = () => flyView("top");
      document.getElementById("viewLow").onclick = () => flyView("low");
      document.getElementById("viewSide").onclick = () => flyView("side");
      document.getElementById("viewPath").onclick = () => flyView("path");
      document.getElementById("toggleLegend").onclick = () => {{
        const hidden = legend.classList.toggle("hiddenPanel");
        document.getElementById("toggleLegend").textContent = hidden ? "Show legend" : "Hide legend";
      }};
      document.getElementById("toggleSettings").onclick = () => {{
        const controls = document.getElementById("controls");
        const hidden = controls.classList.toggle("hiddenPanel");
        document.getElementById("toggleSettings").textContent = hidden ? "Show settings" : "Hide settings";
      }};
      document.getElementById("boxSelect").onclick = () => {{
        setBoxSelectEnabled(!boxSelectEnabled);
      }};

      const boxHandler = new Cesium.ScreenSpaceEventHandler(viewer.canvas);
      boxHandler.setInputAction(movement => {{
        if (!measureEnabled || boxSelectEnabled) return;
        const pick = nearestMeasurePick(movement.position);
        if (pick) addMeasurePick(pick);
      }}, Cesium.ScreenSpaceEventType.LEFT_CLICK);
      boxHandler.setInputAction(movement => {{
        if (!boxSelectEnabled) return;
        dragStart = movement.position;
        updateSelectBox(dragStart, dragStart);
      }}, Cesium.ScreenSpaceEventType.LEFT_DOWN);
      boxHandler.setInputAction(movement => {{
        if (!boxSelectEnabled || !dragStart) return;
        updateSelectBox(dragStart, movement.endPosition);
      }}, Cesium.ScreenSpaceEventType.MOUSE_MOVE);
      boxHandler.setInputAction(movement => {{
        if (!boxSelectEnabled || !dragStart) return;
        finishBoxSelection(movement.position);
      }}, Cesium.ScreenSpaceEventType.LEFT_UP);
      viewer.canvas.addEventListener("mousedown", event => {{
        if (!boxSelectEnabled || event.button !== 0) return;
        event.preventDefault();
        dragStart = canvasPositionFromMouseEvent(event);
        updateSelectBox(dragStart, dragStart);
      }}, true);
      window.addEventListener("mousemove", event => {{
        if (!boxSelectEnabled || !dragStart) return;
        event.preventDefault();
        updateSelectBox(dragStart, canvasPositionFromMouseEvent(event));
      }}, true);
      window.addEventListener("mouseup", event => {{
        if (!boxSelectEnabled || !dragStart || event.button !== 0) return;
        event.preventDefault();
        finishBoxSelection(canvasPositionFromMouseEvent(event));
      }}, true);

      const curtainEntities = [];
      for (const path of paths) {{
        const flat = [];
        const wallPositions = [];
        const maximumHeights = [];
        const minimumHeights = [];
        for (const c of path.coordinates) {{
          const h = displayHeight(path, c);
          flat.push(c[0], c[1], h);
          wallPositions.push(Cesium.Cartesian3.fromDegrees(c[0], c[1]));
          maximumHeights.push(h);
          minimumHeights.push(0);
        }}
        const positions = Cesium.Cartesian3.fromDegreesArrayHeights(flat);
        const curtain = viewer.entities.add({{
          name: path.label + " altitude curtain",
          wall: {{
            positions: wallPositions,
            maximumHeights,
            minimumHeights,
            material: color(path.color, 0.20),
            outline: true,
            outlineColor: color(path.color, 0.60)
          }}
        }});
        curtainEntities.push(curtain);
        viewer.entities.add({{
          name: path.label,
          polyline: {{
            positions,
            width: 3,
            material: color(path.color, 0.35),
            depthFailMaterial: color(path.color, 0.25),
            clampToGround: false
          }}
        }});
        let runKind = null;
        let runFlat = [];
        function flushRun() {{
          if (!runKind || runFlat.length < 6) return;
          const delta = runKind === "rise" ? 1 : runKind === "dip" ? -1 : 0;
          viewer.entities.add({{
            name: path.label + " " + runKind,
            polyline: {{
              positions: Cesium.Cartesian3.fromDegreesArrayHeights(runFlat),
              width: 8,
              material: slopeColor(delta, path.color),
              depthFailMaterial: slopeColor(delta, path.color).withAlpha(0.45),
              clampToGround: false
            }}
          }});
        }}
        for (let i = 1; i < path.coordinates.length; i++) {{
          const prev = path.coordinates[i - 1];
          const curr = path.coordinates[i];
          const kind = slopeKind(curr[2] - prev[2]);
          if (kind !== runKind) {{
            flushRun();
            runKind = kind;
            runFlat = [prev[0], prev[1], displayHeight(path, prev)];
          }}
          runFlat.push(curr[0], curr[1], displayHeight(path, curr));
        }}
        flushRun();
        const start = path.coordinates[0];
        const end = path.coordinates[path.coordinates.length - 1];
        const startHeight = displayHeight(path, start);
        const endHeight = displayHeight(path, end);
        viewer.entities.add({{
          name: path.label + " start",
          position: Cesium.Cartesian3.fromDegrees(start[0], start[1], startHeight),
          point: {{ pixelSize: 13, color: Cesium.Color.WHITE, outlineColor: color(path.color), outlineWidth: 3, disableDepthTestDistance: Number.POSITIVE_INFINITY }}
        }});
        viewer.entities.add({{
          name: path.label + " end",
          position: Cesium.Cartesian3.fromDegrees(end[0], end[1], endHeight),
          point: {{ pixelSize: 13, color: color(path.color), outlineColor: Cesium.Color.WHITE, outlineWidth: 2, disableDepthTestDistance: Number.POSITIVE_INFINITY }}
        }});
        for (const marker of (path.markers || [])) {{
          const c = marker.coordinate;
          const markerHeight = displayHeight(path, c) + 2.0;
          viewer.entities.add({{
            name: `${{path.label}} ${{marker.label}}`,
            position: Cesium.Cartesian3.fromDegrees(c[0], c[1], markerHeight),
            billboard: {{
              image: mmTriangleSvg,
              width: 18,
              height: 18,
              verticalOrigin: Cesium.VerticalOrigin.CENTER,
              disableDepthTestDistance: Number.POSITIVE_INFINITY
            }},
            label: {{
              text: marker.label,
              font: "12px Segoe UI, sans-serif",
              fillColor: Cesium.Color.WHITE,
              outlineColor: Cesium.Color.BLACK,
              outlineWidth: 3,
              style: Cesium.LabelStyle.FILL_AND_OUTLINE,
              pixelOffset: new Cesium.Cartesian2(0, -20),
              disableDepthTestDistance: Number.POSITIVE_INFINITY
            }}
          }});
        }}
      }}
      let curtainsVisible = true;
      let lightingEnabled = true;
      let depthEnabled = true;
      document.getElementById("toggleCurtain").onclick = () => {{
        curtainsVisible = !curtainsVisible;
        for (const entity of curtainEntities) entity.show = curtainsVisible;
        document.getElementById("toggleCurtain").classList.toggle("active", curtainsVisible);
      }};
      document.getElementById("toggleLighting").onclick = () => {{
        lightingEnabled = !lightingEnabled;
        viewer.scene.globe.enableLighting = lightingEnabled;
        document.getElementById("toggleLighting").classList.toggle("active", lightingEnabled);
      }};
      document.getElementById("toggleDepth").onclick = () => {{
        depthEnabled = !depthEnabled;
        viewer.scene.globe.depthTestAgainstTerrain = depthEnabled;
        document.getElementById("toggleDepth").classList.toggle("active", depthEnabled);
      }};
      viewer.camera.flyTo({{
        destination: Cesium.Cartesian3.fromDegrees({center_lon:.10f}, {center_lat:.10f}, {camera_height:.2f}),
        orientation: {{
          heading: Cesium.Math.toRadians(0),
          pitch: Cesium.Math.toRadians(-50),
          roll: 0
        }},
        duration: 1.0
      }});
    }} catch (error) {{
      showFailure(error);
    }}
    }}
  </script>
</body>
</html>"""

