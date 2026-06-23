import json
import os
import tempfile

import numpy as np


CESIUM_CDN_JS = "https://cesium.com/downloads/cesiumjs/releases/1.142/Build/Cesium/Cesium.js"
CESIUM_CDN_CSS = "https://cesium.com/downloads/cesiumjs/releases/1.142/Build/Cesium/Widgets/widgets.css"


def placeholder_3d_html():
    return (
        "<html><body style='font-family:sans-serif;color:#888;"
        "display:flex;align-items:center;justify-content:center;"
        "height:100%;margin:0;text-align:center'>"
        "<p>Plot a comparison to see the altitude-aware 3D trajectory.</p>"
        "</body></html>"
    )


def missing_google_3d_key_html():
    return (
        "<html><body style='font-family:Segoe UI,sans-serif;color:#DDE5E8;"
        "background:#172230;display:flex;align-items:center;justify-content:center;"
        "height:100%;margin:0;text-align:center;padding:28px;box-sizing:border-box'>"
        "<div style='max-width:720px;line-height:1.55'>"
        "<h2 style='margin:0 0 10px;color:#FBFAF6'>Google Photorealistic 3D Tiles required</h2>"
        "<p style='margin:0 0 12px'>This view is intended to use Google-Earth-style 3D terrain/building tiles. "
        "Set a Google Maps Platform API key with Map Tiles API enabled:</p>"
        "<pre style='display:inline-block;text-align:left;background:#202B35;color:#F5E5D2;"
        "padding:12px 14px;border-radius:8px'>set GOOGLE_MAPS_API_KEY=your_key_here</pre>"
        "<p style='margin:12px 0 0;color:#AEBBC3'>Then restart Trajectory Studio and plot the overlay again.</p>"
        "</div></body></html>"
    )


def _path_payload(data, color, label, max_points=5000):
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
    if lat.size > max_points:
        step = int(np.ceil(lat.size / max_points))
        idx = np.arange(0, lat.size, step)
        if idx[-1] != lat.size - 1:
            idx = np.append(idx, lat.size - 1)
        lat, lon, alt = lat[idx], lon[idx], alt[idx]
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
    reference_alt = float(paths[0]["coordinates"][0][2])
    relative_alt = all_coords[:, 2] - reference_alt
    vertical_span = float(np.ptp(relative_alt)) if len(relative_alt) else 0.0
    height = max(800.0, max(lon_span, lat_span) * 111320.0 * 2.5, vertical_span * 10.0)
    token = os.environ.get("CESIUM_ION_TOKEN", "").strip()
    google_key = os.environ.get("GOOGLE_MAPS_API_KEY", "").strip()
    html = _build_html(
        paths,
        center_lon,
        center_lat,
        height,
        token,
        google_key,
        altitude_exaggeration,
        reference_alt,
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


def _build_html(paths, center_lon, center_lat, camera_height, token, google_key, altitude_exaggeration, reference_alt):
    payload = json.dumps(paths)
    token_js = json.dumps(token)
    google_key_js = json.dumps(google_key)
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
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
    .swatch {{ display:inline-block; width:11px; height:11px; border-radius:50%; margin-right:7px; vertical-align:-1px; }}
  </style>
</head>
<body>
  <div id="cesiumContainer"></div>
  <div id="legend"></div>
  <script>
    let viewer = null;
    const googleMapsApiKey = {google_key_js};
    const ionToken = {token_js};
    async function start() {{
      if (!googleMapsApiKey) {{
        document.body.innerHTML = {json.dumps(missing_google_3d_key_html())};
        return;
      }}
      if (ionToken) Cesium.Ion.defaultAccessToken = ionToken;
      viewer = new Cesium.Viewer("cesiumContainer", {{
        animation: false,
        timeline: false,
        geocoder: false,
        homeButton: true,
        sceneModePicker: false,
        navigationHelpButton: false,
        baseLayerPicker: false,
        fullscreenButton: false,
        vrButton: false,
        infoBox: false,
        selectionIndicator: false,
        shouldAnimate: false,
        imageryProvider: false,
        terrainProvider: new Cesium.EllipsoidTerrainProvider(),
        requestRenderMode: true,
        maximumRenderTimeChange: Infinity
      }});
      viewer.scene.globe.depthTestAgainstTerrain = false;
      viewer.scene.globe.show = false;
      viewer.scene.skyAtmosphere.show = false;

      const tilesUrl = `https://tile.googleapis.com/v1/3dtiles/root.json?key=${{encodeURIComponent(googleMapsApiKey)}}`;
      let tileset;
      if (Cesium.Cesium3DTileset.fromUrl) {{
        tileset = await Cesium.Cesium3DTileset.fromUrl(tilesUrl, {{
          showCreditsOnScreen: true,
          maximumScreenSpaceError: 8,
          dynamicScreenSpaceError: true,
          skipLevelOfDetail: true,
          preferLeaves: true
        }});
      }} else {{
        tileset = new Cesium.Cesium3DTileset({{
          url: tilesUrl,
          showCreditsOnScreen: true,
          maximumScreenSpaceError: 8,
          dynamicScreenSpaceError: true,
          skipLevelOfDetail: true,
          preferLeaves: true
        }});
      }}
      viewer.scene.primitives.add(tileset);

      const paths = {payload};
      const altitudeExaggeration = {float(altitude_exaggeration)!r};
      const referenceAltitude = {float(reference_alt)!r};
      const pathClearanceMeters = 8.0;
      const legend = document.getElementById("legend");
      legend.innerHTML = "<b>Google 3D terrain</b><br>" + paths.map(p =>
        `<span class="swatch" style="background:${{p.color}}"></span>${{p.label}}`
      ).join("<br>") + "<br><span style='color:#66717D'>Path height: Altitude_m + 8 m clearance</span>";

      function color(hex, alpha=1.0) {{
        return Cesium.Color.fromCssColorString(hex).withAlpha(alpha);
      }}
      for (const path of paths) {{
        const flat = [];
        for (const c of path.coordinates) {{
          const h = (c[2] * altitudeExaggeration) + pathClearanceMeters;
          flat.push(c[0], c[1], h);
        }}
        const positions = Cesium.Cartesian3.fromDegreesArrayHeights(flat);
        viewer.entities.add({{
          name: path.label,
          polyline: {{
            positions,
            width: 6,
            material: color(path.color, 1.0),
            depthFailMaterial: color(path.color, 0.35),
            clampToGround: false
          }}
        }});
        const start = path.coordinates[0];
        const end = path.coordinates[path.coordinates.length - 1];
        const startHeight = (start[2] * altitudeExaggeration) + pathClearanceMeters;
        const endHeight = (end[2] * altitudeExaggeration) + pathClearanceMeters;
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
      viewer.camera.flyTo({{
        destination: Cesium.Cartesian3.fromDegrees({center_lon:.10f}, {center_lat:.10f}, {camera_height:.2f}),
        orientation: {{
          heading: Cesium.Math.toRadians(0),
          pitch: Cesium.Math.toRadians(-50),
          roll: 0
        }},
        duration: 1.0
      }});
      viewer.scene.requestRender();
    }}
    start().catch(error => {{
      document.body.innerHTML = "<div style='font:14px Segoe UI,sans-serif;color:#DDE5E8;background:#172230;height:100%;display:flex;align-items:center;justify-content:center;text-align:center;padding:24px'>Google 3D map could not initialize.<br>" + error + "</div>";
      console.error(error);
    }});
  </script>
</body>
</html>"""
