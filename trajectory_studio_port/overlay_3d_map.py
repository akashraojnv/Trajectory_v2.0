import json
import os
import tempfile

import numpy as np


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
        finite = np.isfinite(alt)
        fill = float(np.nanmedian(alt[finite])) if finite.any() else 0.0
        alt = np.where(finite, alt, fill)
    coordinates = [
        [float(lo), float(la), float(h)]
        for la, lo, h in zip(lat.tolist(), lon.tolist(), alt.tolist())
        if np.isfinite(la) and np.isfinite(lo) and np.isfinite(h)
    ]
    return {"label": label, "color": color, "coordinates": coordinates}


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
    vertical_span = float(np.ptp(all_coords[:, 2])) if len(all_coords) else 0.0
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
    .swatch {{ display:inline-block; width:11px; height:11px; border-radius:50%; margin-right:7px; vertical-align:-1px; }}
  </style>
</head>
<body>
  <div id="cesiumContainer"></div>
  <div id="legend"></div>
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
      const altitudeExaggeration = {float(altitude_exaggeration)!r};
      const heightLabel = altitudeExaggeration === 1 ? "Height: raw Altitude_m" : `Height: Altitude_m x ${{altitudeExaggeration}}`;
      const legend = document.getElementById("legend");
      legend.innerHTML = "<b>Cesium 3D trajectory</b><br>" + paths.map(p =>
        `<span class="swatch" style="background:${{p.color}}"></span>${{p.label}}`
      ).join("<br>") + `<br><span style='color:#66717D'>${{heightLabel}}</span>`;

      function color(hex, alpha=1.0) {{
        return Cesium.Color.fromCssColorString(hex).withAlpha(alpha);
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

      const curtainEntities = [];
      for (const path of paths) {{
        const flat = [];
        const wallPositions = [];
        const maximumHeights = [];
        const minimumHeights = [];
        for (const c of path.coordinates) {{
          const h = c[2] * altitudeExaggeration;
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
            width: 7,
            material: color(path.color, 1.0),
            depthFailMaterial: color(path.color, 0.45),
            clampToGround: false
          }}
        }});
        const start = path.coordinates[0];
        const end = path.coordinates[path.coordinates.length - 1];
        const startHeight = start[2] * altitudeExaggeration;
        const endHeight = end[2] * altitudeExaggeration;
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
  </script>
</body>
</html>"""
