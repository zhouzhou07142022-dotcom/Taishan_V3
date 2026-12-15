# -*- coding: utf-8 -*-
"""D11-B spatial thematic layers builder (run with QGIS Python 3.12 / GDAL 3.13).

Inputs (read-only, D10-B package under --d10):
  data/spatial/sites.csv
  data/spatial/location_links.csv
  data/spatial/sites.geojson
  data/spatial/terrain/manifest.json
  assets/terrain/taishan_dem_30m_wgs84.tif    (EPSG:4326, Float32, nodata -9999)
  assets/terrain/taishan_dem_30m_utm50n.tif   (EPSG:32650, 30 m, Float32)

Outputs (under <package>):
  data/spatial/layers/manifest.json
  data/spatial/layers/elevation/{z}/{x}/{y}.png + elevation_bands_4326.tif
  data/spatial/layers/slope/{z}/{x}/{y}.png + slope_degrees_utm50n.tif + slope_classes_utm50n.tif
  data/spatial/layers/contours.geojson
  data/spatial/layers/viewshed/<site_id>/{z}/{x}/{y}.png + viewshed_<site_id>_utm50n.tif
  data/spatial/layers/hotspots.geojson + hotspot_sites.csv + hotspot_summary.json
  data/spatial/layers/location_reliability.geojson
      + location_reliability_unlocated.csv + location_reliability_unmapped_records.csv
  data/spatial/viewshed_parameters.csv
  docs/B_D11_quality.json

Run:
  "C:/.../QGIS .../apps/Python312/python.exe" D11_B/scripts/spatial/build_layers.py
Options: --root <workspace> --out <package> --d10 <D10 package dir>
"""
import argparse
import csv
import hashlib
import json
import math
import re
import shutil
import struct
import sys
import time
import zlib
from collections import Counter, OrderedDict, defaultdict
from pathlib import Path

import numpy as np
from osgeo import gdal, ogr, osr
from shapely.geometry import LineString

gdal.UseExceptions()

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

RELEASE = "B_D11_layers_v1.0"
RELEASE_ID = "B_D11_v1.0"
RELEASE_DATE = "2026-12-15"
OWNER = "B"
PACKAGE = "D11_B"
CONTRACT_VERSION = "1.0.0-draft"

LON0, LAT0, LON1, LAT1 = 117.06, 36.165, 117.16, 36.285
BOUNDS = [LON0, LAT0, LON1, LAT1]
MINZOOM, MAXZOOM = 11, 14
TILE_SIZE = 256
WEB_MERC_MAX = 20037508.342789244
NODATA_TERRAIN = -9999.0
ND_CLASS = 255
UTM_RES = 30.0
CELL_AREA_M2 = UTM_RES * UTM_RES

SOURCE_DEM = "Copernicus DEM GLO-30 (COP30), European Space Agency / Airbus; D10-B taishan_dem_30m_wgs84.tif / taishan_dem_30m_utm50n.tif"
SOURCE_SITES = "D10-B sites.csv / sites.geojson (116 sites; coordinate reference points)"
SOURCE_LINKS = "D10-B location_links.csv (1214 rows; central route 913 records)"
SOURCE_DERIVED = "D11-B derived thematic layer from D10-B spatial tables and terrain rasters"
LICENSE = "Copernicus DEM free licence (ESA/Airbus), attribution required; ODbL for OpenStreetMap-derived reference coordinates"
CREDIT = "© ESA / Airbus — Copernicus DEM GLO-30; © OpenStreetMap contributors (ODbL); D10-B spatial tables (member B)"
VERTICAL_DATUM = "EGM2008"
TILE_SCHEME = "XYZ / Web Mercator (EPSG:3857), 256x256 RGBA PNG, alpha=0 nodata (RGB=0)"

# D10 inputs: relative path under --d10 -> (bytes, sha256)
EXPECTED_INPUTS = OrderedDict([
    ("data/spatial/sites.csv", (29537, "20e9674394da735f86b0460f5d0bb5596a7fb8d5161a040d6a32370ad20b9b5a")),
    ("data/spatial/location_links.csv", (776814, "1814bc187f60a5b33ac1cfd7e35bf66ef287e8d894bbde666a506098ca4d2723")),
    ("data/spatial/sites.geojson", (130201, "750d9d6866d30fa3732bb81f7ec630eaeeaa018c25ccee5f6f472575d14a5ee6")),
    ("data/spatial/terrain/manifest.json", (48331, "2322ff158540e6c7b0dc01aaca3c40bb126676e7b2b7878e239e467359ddfe39")),
    ("assets/terrain/taishan_dem_30m_wgs84.tif", (423592, "6a943f310ad9fb9a3954d8303ef8d19c6bc730453ba292c18cc89e2b04e0fc3e")),
    ("assets/terrain/taishan_dem_30m_utm50n.tif", (364656, "d5666dba935b731175b3bd693ac813e3ba0b73b073aefe34b5cf38962bc6176a")),
])

# ---------------------------------------------------------------------------
# Layer parameters
# ---------------------------------------------------------------------------
ELEV_BREAKS = [200.0, 400.0, 600.0, 800.0, 1000.0, 1200.0, 1400.0, 1500.0]
ELEV_COLORS = ["#3d8f63", "#5aa86a", "#86bf74", "#b7d67f", "#e6e08a",
               "#f2c66d", "#e39a55", "#c56d48", "#a64b3c"]
ELEV_LABELS = ["<200 m", "200–400 m", "400–600 m", "600–800 m", "800–1000 m",
               "1000–1200 m", "1200–1400 m", "1400–1500 m", "≥1500 m"]

SLOPE_BREAKS = [5.0, 10.0, 15.0, 20.0, 25.0, 30.0, 40.0]
SLOPE_COLORS = ["#d9f0c7", "#f3f0b6", "#fbd98a", "#f9b56b",
                "#f08a57", "#df5f4c", "#b43a52", "#6d2452"]
SLOPE_LABELS = ["0–5°", "5–10°", "10–15°", "15–20°", "20–25°",
                "25–30°", "30–40°", "≥40°"]

CONTOUR_INTERVAL_M = 25.0
CONTOUR_INDEX_INTERVAL_M = 100.0
CONTOUR_SIMPLIFY_M = 10.0

VIEWPOINT_IDS = ["S018", "G046", "S014", "S010", "S001"]
VIEWSHED_RADIUS_M = 5000.0
VIEWSHED_OBSERVER_H_M = 1.7
VIEWSHED_TARGET_H_M = 1.7
VIEWSHED_RAY_STEP_M = 15.0
VIEWSHED_REFRACTION_K = 0.13
VIEWSHED_EARTH_RADIUS_M = 6371000.0
VIEWSHED_VISIBLE_RGBA = (255, 209, 102, 255)      # #ffd166
VIEWSHED_INVISIBLE_RGBA = (100, 116, 139, 150)    # #64748b, semi-transparent
VIEWSHED_PALETTE = {1: (255, 209, 102, 255), 0: (100, 116, 139, 150)}
VIEWSHED_INVISIBLE_HEX = "#64748b"
VIEWSHED_VISIBLE_HEX = "#ffd166"

HOTSPOT_CLASSES = [
    # class, label, min_records (inclusive), max_records (exclusive or None), color, radius_px
    (5, "极高（≥60 条）", 60, None, "#dc2626", 18),
    (4, "高（35–59 条）", 35, 60, "#f97316", 15),
    (3, "中（20–34 条）", 20, 35, "#f59e0b", 12),
    (2, "较低（10–19 条）", 10, 20, "#fbbf24", 9),
    (1, "低（<10 条）", 1, 10, "#fde68a", 6),
]
HOTSPOT_CLASS_BY_ID = {c[0]: c for c in HOTSPOT_CLASSES}

RELIABILITY_SYMBOLS = OrderedDict([
    ("B_solid", OrderedDict([
        ("key", "B_solid"), ("coord_grade", "B"), ("label", "B 级 · 实心圆（可靠定位点）"),
        ("description", "OSM 节点/建筑中心/明确参照点等 B 级坐标，实心圆表示"),
        ("symbol", "solid_circle"), ("color", "#2dd4bf"), ("stroke_color", "#0f766e"),
        ("fill_opacity", 1.0), ("fill_rgba", [45, 212, 191, 255]),
        ("stroke_rgba", [15, 118, 110, 255]), ("radius_px", 5), ("stroke_width_px", 1.5),
    ])),
    ("C_hollow", OrderedDict([
        ("key", "C_hollow"), ("coord_grade", "C"), ("label", "C 级 · 空心圆（近似/示意定位点）"),
        ("description", "OSM 邻近点/父级代理/范围中心等 C 级坐标，空心圆环表示，中心近似透明"),
        ("symbol", "hollow_ring"), ("color", "#fbbf24"), ("stroke_color", "#fbbf24"),
        ("fill_opacity", 0.12), ("fill_rgba", [251, 191, 36, 31]),
        ("stroke_rgba", [251, 191, 36, 255]), ("radius_px", 5), ("stroke_width_px", 2),
    ])),
])

BASE_DIR = Path(__file__).resolve().parents[2]
WS_DIR = BASE_DIR.parent


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def hex_to_rgb(h):
    h = h.lstrip("#")
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


def rgba_of_hex(h, alpha=255):
    r, g, b = hex_to_rgb(h)
    return (r, g, b, alpha)


def png_chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def write_png_rgba(path, rgba):
    """Write 8-bit RGBA PNG with filter type 0 on every scanline (stdlib only)."""
    h, w, c = rgba.shape
    assert c == 4 and rgba.dtype == np.uint8
    raw = bytearray()
    zero = b"\x00"
    for row in range(h):
        raw += zero + rgba[row].tobytes()
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    data = (b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", ihdr)
            + png_chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + png_chunk(b"IEND", b""))
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data)


def read_png_rgba(path):
    """Decode our filter-0 8-bit RGBA PNG (used for in-build verification)."""
    data = Path(path).read_bytes()
    pos = 8
    idat = b""
    w = h = 0
    while pos < len(data):
        ln = struct.unpack(">I", data[pos:pos + 4])[0]
        tag = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + ln]
        pos += 12 + ln
        if tag == b"IHDR":
            w, h, bd, ct = struct.unpack(">IIBB", body[:10])
            assert bd == 8 and ct == 6
        elif tag == b"IDAT":
            idat += body
        elif tag == b"IEND":
            break
    raw = zlib.decompress(idat)
    stride = w * 4 + 1
    arr = np.zeros((h, w, 4), dtype=np.uint8)
    for row in range(h):
        off = row * stride
        assert raw[off] == 0
        arr[row] = np.frombuffer(raw, dtype=np.uint8, count=w * 4, offset=off + 1).reshape(w, 4)
    return arr


def lon2x(lon, z):
    return (lon + 180.0) / 360.0 * (2 ** z)


def lat2y(lat, z):
    r = math.radians(lat)
    return (1.0 - math.log(math.tan(r) + 1.0 / math.cos(r)) / math.pi) / 2.0 * (2 ** z)


def tile_bounds_3857(x, y, z):
    size = 2 * WEB_MERC_MAX / (2 ** z)
    xmin = -WEB_MERC_MAX + x * size
    ymax = WEB_MERC_MAX - y * size
    return xmin, ymax - size, xmin + size, ymax


def to_3857(lon, lat):
    x = lon * WEB_MERC_MAX / 180.0
    y = math.log(math.tan((90.0 + lat) * math.pi / 360.0)) / (math.pi / 180.0)
    y = y * WEB_MERC_MAX / 180.0
    return x, y


def tile_ranges():
    out = {}
    for z in range(MINZOOM, MAXZOOM + 1):
        x0 = int(math.floor(lon2x(LON0, z)))
        x1 = int(math.floor(lon2x(LON1, z)))
        y0 = int(math.floor(lat2y(LAT1, z)))
        y1 = int(math.floor(lat2y(LAT0, z)))
        out[z] = (x0, x1, y0, y1)
    return out


def make_srs(epsg):
    s = osr.SpatialReference()
    s.ImportFromEPSG(epsg)
    s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return s


SRS_4326 = make_srs(4326)
SRS_3857 = make_srs(3857)
SRS_32650 = make_srs(32650)


def write_json(path, obj, compact=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    if compact:
        text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    else:
        text = json.dumps(obj, ensure_ascii=False, indent=2)
    path.write_text(text + "\n", encoding="utf-8")


def write_csv(path, fieldnames, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames, lineterminator="\n", extrasaction="raise")
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in fieldnames})


def validate_resource_schema(doc, schema):
    """Minimal JSON-schema validator for docs/contracts/resource_manifest.schema.json."""
    errors = []
    rdef = schema["$defs"]["resource"]
    req = rdef["required"]
    types = rdef["properties"]
    if not isinstance(doc, dict):
        return ["manifest is not an object"]
    for k in schema["required"]:
        if k not in doc:
            errors.append("missing top-level %s" % k)
    if not isinstance(doc.get("version"), str) or not doc["version"]:
        errors.append("version must be non-empty string")
    res = doc.get("resources")
    if not isinstance(res, list) or not res:
        errors.append("resources must be non-empty array")
        return errors
    for i, r in enumerate(res):
        rid = r.get("resource_id", "#%d" % i)
        for k in req:
            if k not in r:
                errors.append("%s missing %s" % (rid, k))
        for k, spec in types.items():
            if k not in r:
                continue
            v = r[k]
            if "enum" in spec and v not in spec["enum"]:
                errors.append("%s.%s=%r not in enum" % (rid, k, v))
            t = spec.get("type")
            if t == "string":
                if not isinstance(v, str) or (spec.get("minLength") and len(v) < spec["minLength"]):
                    errors.append("%s.%s must be non-empty string" % (rid, k))
            elif t == "integer":
                if not isinstance(v, int) or isinstance(v, bool) or (spec.get("minimum") is not None and v < spec["minimum"]):
                    errors.append("%s.%s must be integer>=min" % (rid, k))
            elif t == "number":
                if not isinstance(v, (int, float)) or isinstance(v, bool):
                    errors.append("%s.%s must be number" % (rid, k))
                elif spec.get("exclusiveMinimum") is not None and v <= spec["exclusiveMinimum"]:
                    errors.append("%s.%s must be > exclusiveMinimum" % (rid, k))
            elif t == "array":
                if not isinstance(v, list):
                    errors.append("%s.%s must be array" % (rid, k))
                elif spec.get("minItems") is not None and not (spec["minItems"] <= len(v) <= spec.get("maxItems", 10 ** 9)):
                    errors.append("%s.%s array length out of range" % (rid, k))
            elif isinstance(t, list):
                ok_t = False
                if v is None and "null" in t:
                    ok_t = True
                if isinstance(v, str) and "string" in t:
                    ok_t = True
                if isinstance(v, int) and not isinstance(v, bool) and "integer" in t:
                    ok_t = True
                if isinstance(v, (int, float)) and not isinstance(v, bool) and "number" in t:
                    ok_t = True
                if isinstance(v, list) and "array" in t:
                    ok_t = True
                if isinstance(v, dict) and "object" in t:
                    ok_t = True
                if not ok_t:
                    errors.append("%s.%s has wrong type" % (rid, k))
        if "sha256" in r and not re.match(r"^[a-fA-F0-9]{64}$", str(r["sha256"])):
            errors.append("%s.sha256 bad pattern" % rid)
        rp = r.get("relative_path")
        url = r.get("url")
        if not ((isinstance(rp, str) and rp) or (isinstance(url, str) and url)):
            errors.append("%s needs relative_path or url" % rid)
        if r.get("resource_type") in ("dem", "terrain_tiles"):
            for k in ("bounds", "crs", "resolution", "resolution_unit", "vertical_datum", "encoding", "minzoom", "maxzoom"):
                if k not in r:
                    errors.append("%s (%s) missing %s" % (rid, r.get("resource_type"), k))
        if r.get("resource_type") == "thematic_layer":
            for k in ("layer_id", "type", "units", "legend", "parameters", "bounds", "crs", "limitations"):
                if k not in r:
                    errors.append("%s (thematic_layer) missing %s" % (rid, k))
    return errors


def find_schema_path(root):
    for name in ("Taishan_V3_D11_test", "Taishan_V3_D10_test", "Taishan_V3_D9_test"):
        p = root / name / "docs" / "contracts" / "resource_manifest.schema.json"
        if p.exists():
            return p
    raise SystemExit("resource_manifest.schema.json not found in workspace repo copies")


def make_resource(resource_id, resource_type, relative_path, url, nbytes, sha, source,
                  processing, layer_id=None, type_=None, units=None, legend=None,
                  parameters=None, bounds=None, crs=None, limitations=None, extra=None):
    r = OrderedDict()
    r["resource_id"] = resource_id
    r["resource_type"] = resource_type
    r["version"] = RELEASE
    r["relative_path"] = relative_path
    r["url"] = url
    r["bytes"] = int(nbytes)
    r["sha256"] = sha
    r["source"] = source
    r["license"] = LICENSE
    r["rights_status"] = "verified"
    r["credit"] = CREDIT
    r["owner"] = OWNER
    r["processing"] = processing
    if bounds is not None:
        r["bounds"] = bounds
    if crs is not None:
        r["crs"] = crs
    if layer_id is not None:
        r["layer_id"] = layer_id
    if type_ is not None:
        r["type"] = type_
    if units is not None:
        r["units"] = units
    if legend is not None:
        r["legend"] = legend
    if parameters is not None:
        r["parameters"] = parameters
    if limitations is not None:
        r["limitations"] = limitations
    if extra:
        r.update(extra)
    return r


def default_colortable(entries):
    """entries: dict index -> (r,g,b,a); returns 256-length list."""
    table = [(0, 0, 0, 0)] * 256
    for i, (r, g, b, a) in entries.items():
        table[i] = (r, g, b, a)
    return table


def write_byte_tif(path, arr, gt, proj_wkt, nodata, colortable, metadata=None):
    h, w = arr.shape
    drv = gdal.GetDriverByName("GTiff")
    ds = drv.Create(str(path), w, h, 1, gdal.GDT_Byte,
                    options=["TILED=YES", "COMPRESS=DEFLATE", "ZLEVEL=9", "BIGTIFF=NO"])
    ds.SetGeoTransform(gt)
    ds.SetProjection(proj_wkt)
    band = ds.GetRasterBand(1)
    band.SetNoDataValue(nodata)
    if colortable is not None:
        ct = gdal.ColorTable()
        for i, entry in enumerate(colortable):
            ct.SetColorEntry(i, tuple(entry))
        band.SetColorTable(ct)
    band.WriteArray(arr.astype(np.uint8))
    if metadata:
        for k, v in metadata.items():
            ds.SetMetadataItem(k, str(v))
    ds.FlushCache()
    band = None
    ds = None


def write_float32_tif(path, arr, gt, proj_wkt, nodata, metadata=None):
    h, w = arr.shape
    drv = gdal.GetDriverByName("GTiff")
    ds = drv.Create(str(path), w, h, 1, gdal.GDT_Float32,
                    options=["TILED=YES", "COMPRESS=DEFLATE", "PREDICTOR=3", "ZLEVEL=9", "BIGTIFF=NO"])
    ds.SetGeoTransform(gt)
    ds.SetProjection(proj_wkt)
    band = ds.GetRasterBand(1)
    band.SetNoDataValue(nodata)
    band.WriteArray(arr.astype(np.float32))
    if metadata:
        for k, v in metadata.items():
            ds.SetMetadataItem(k, str(v))
    ds.FlushCache()
    band = None
    ds = None


def render_tiles(src_path, tiles_root, palette, resample, out_root, src_nodata, label):
    """Warp a categorical GeoTIFF into XYZ 256x256 RGBA PNG tiles z11-z14.

    palette: dict class -> (r,g,b,a); any class not in palette (incl. nodata) -> transparent.
    Returns (tile_entries, total_bytes, package_digest, stats).
    """
    tiles_root.mkdir(parents=True, exist_ok=True)
    for zz in range(MINZOOM, MAXZOOM + 1):
        zd = tiles_root / str(zz)
        if zd.exists():
            shutil.rmtree(zd)
    ranges = tile_ranges()
    entries = []
    total_bytes = 0
    stats = {"valid_pixels": 0, "alpha_values": Counter(), "bad_pixels": 0, "classes_seen": Counter()}
    palette_set = set(palette.keys())

    for z in range(MINZOOM, MAXZOOM + 1):
        x0, x1, y0, y1 = ranges[z]
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                xmin, ymin, xmax, ymax = tile_bounds_3857(x, y, z)
                tw = gdal.WarpOptions(
                    format="MEM", dstSRS="EPSG:3857", outputBounds=(xmin, ymin, xmax, ymax),
                    width=TILE_SIZE, height=TILE_SIZE, resampleAlg=resample,
                    srcNodata=src_nodata, dstNodata=src_nodata, outputType=gdal.GDT_Byte,
                )
                mem = gdal.Warp("", str(src_path), options=tw)
                a = mem.ReadAsArray()
                mem = None
                a = np.asarray(a).reshape(TILE_SIZE, TILE_SIZE).astype(np.int64)
                rgba = np.zeros((TILE_SIZE, TILE_SIZE, 4), dtype=np.uint8)
                known = np.isin(a, list(palette_set) + [src_nodata])
                stats["bad_pixels"] += int((~known).sum())
                vals, counts = np.unique(a, return_counts=True)
                for v, c in zip(vals.tolist(), counts.tolist()):
                    if v == src_nodata:
                        stats["alpha_values"]["transparent"] += c
                    else:
                        stats["classes_seen"][str(v)] += c
                for cls, col in palette.items():
                    m = a == cls
                    if m.any():
                        rgba[m, 0] = col[0]
                        rgba[m, 1] = col[1]
                        rgba[m, 2] = col[2]
                        rgba[m, 3] = col[3]
                        stats["alpha_values"]["alpha_%d" % col[3]] += int(m.sum())
                        stats["valid_pixels"] += int(m.sum())
                # nodata stays RGBA=(0,0,0,0)
                tp = tiles_root / str(z) / str(x) / ("%d.png" % y)
                write_png_rgba(tp, rgba)
                tb = tp.stat().st_size
                tsha = sha256_file(tp)
                nvalid = int((rgba[..., 3] > 0).sum())
                entries.append(OrderedDict([
                    ("tile_path", "%d/%d/%d.png" % (z, x, y)),
                    ("z", z), ("x", x), ("y", y),
                    ("bytes", tb), ("sha256", tsha), ("valid_pixels", nvalid),
                ]))
                total_bytes += tb
    digest = hashlib.sha256()
    for t in sorted(entries, key=lambda t: (t["z"], t["x"], t["y"])):
        digest.update(("%s %s %d\n" % (t["tile_path"], t["sha256"], t["bytes"])).encode("utf-8"))
    print("[tiles] %-28s %3d tiles, %8d bytes, digest %s..." % (label, len(entries), total_bytes, digest.hexdigest()[:12]))
    return entries, total_bytes, digest.hexdigest(), stats


def stats_block(vals):
    vals = np.asarray(vals, dtype=np.float64)
    return OrderedDict([
        ("min", round(float(vals.min()), 4)), ("max", round(float(vals.max()), 4)),
        ("mean", round(float(vals.mean()), 4)), ("median", round(float(np.median(vals)), 4)),
        ("p90", round(float(np.percentile(vals, 90)), 4)), ("p99", round(float(np.percentile(vals, 99)), 4)),
    ])


def class_break_legend(classes, unit_suffix=""):
    """classes: list of (cls, label, lower, upper, color, count, radius_px or None)."""
    out = []
    for cls, label, lower, upper, color, count, radius in classes:
        e = OrderedDict()
        e["class"] = cls
        e["label"] = label
        e["range_min"] = lower
        e["range_max"] = upper
        e["color"] = color
        e["rgb"] = hex_to_rgb(color)
        if radius is not None:
            e["radius_px"] = radius
        if count is not None:
            e["pixel_count" if radius is None else "group_count"] = int(count)
        out.append(e)
    return out


# ---------------------------------------------------------------------------
# Main build
# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(WS_DIR))
    ap.add_argument("--out", default=str(BASE_DIR))
    ap.add_argument("--d10", default="")
    t_start = time.time()
    args = ap.parse_args()
    root = Path(args.root)
    out = Path(args.out)
    d10 = Path(args.d10) if args.d10 else (root / "D10_B")

    checks = []

    def add(cid, name, expected, actual, ok, note=""):
        checks.append(OrderedDict([
            ("id", cid), ("name", name), ("expected", expected), ("actual", actual),
            ("status", "PASS" if ok else "FAIL"), ("note", note),
        ]))
        print("%s %s | expected=%s | actual=%s%s" % (
            cid, "PASS" if ok else "FAIL", expected, actual, (" | " + note) if note else ""))

    # ------------------------------------------------------------------
    # 0. Verify D10 input hashes
    # ------------------------------------------------------------------
    input_records = []
    input_bad = []
    for rel, (exp_bytes, exp_sha) in EXPECTED_INPUTS.items():
        p = d10 / rel
        if not p.exists():
            input_bad.append("%s missing" % rel)
            continue
        b = p.stat().st_size
        s = sha256_file(p)
        ok = (b == exp_bytes and s == exp_sha)
        if not ok:
            input_bad.append("%s %d %s" % (rel, b, s))
        input_records.append(OrderedDict([
            ("input_id", "in%02d" % (len(input_records) + 1)), ("relative_path", rel),
            ("package", "D10_B"), ("bytes", b), ("sha256", s), ("expected_sha256", exp_sha),
            ("match", ok),
        ]))
    add("C01", "D10 输入文件 SHA-256 与字节数", "6/6 与 D10 交接记录一致",
        "%d/%d 一致" % (sum(1 for r in input_records if r["match"]), len(EXPECTED_INPUTS)),
        len(input_bad) == 0 and len(input_records) == 6, "; ".join(input_bad))
    if input_bad:
        raise SystemExit("input checksum mismatch: %s" % "; ".join(input_bad))

    layers_dir = out / "data" / "spatial" / "layers"
    if layers_dir.exists():
        shutil.rmtree(layers_dir)
    layers_dir.mkdir(parents=True, exist_ok=True)
    vp_csv_path = out / "data" / "spatial" / "viewshed_parameters.csv"
    if vp_csv_path.exists():
        vp_csv_path.unlink()

    d10_terrain_manifest = json.loads(
        (d10 / "data/spatial/terrain/manifest.json").read_text(encoding="utf-8"))
    terrain_study = d10_terrain_manifest.get("study_area", {})
    bounds_3857 = terrain_study.get("bounds_epsg3857")
    bounds_utm = terrain_study.get("bounds_utm50n")

    with open(d10 / "data/spatial/sites.csv", "r", encoding="utf-8-sig", newline="") as fh:
        sites_rows = list(csv.DictReader(fh))
    with open(d10 / "data/spatial/location_links.csv", "r", encoding="utf-8-sig", newline="") as fh:
        link_rows = list(csv.DictReader(fh))
    sites_by_id = {r["site_id"]: r for r in sites_rows}

    # ==================================================================
    # 1. B03 elevation bands (EPSG:4326, Byte classes 1..9, nodata 255)
    # ==================================================================
    print("\n== B03 elevation ==")
    wgs_path = d10 / "assets/terrain/taishan_dem_30m_wgs84.tif"
    ds_wgs = gdal.Open(str(wgs_path))
    wgs_gt = ds_wgs.GetGeoTransform()
    wgs_proj = ds_wgs.GetProjection()
    wgs_arr = ds_wgs.ReadAsArray().astype(np.float64)
    wgs_nodata = ds_wgs.GetRasterBand(1).GetNoDataValue()
    dem_valid_mask = wgs_arr != wgs_nodata
    h, w = wgs_arr.shape
    cls_arr = np.full((h, w), ND_CLASS, dtype=np.uint8)
    hvals = wgs_arr[dem_valid_mask]
    # class = 1 + number of breaks <= height  (breaks are exclusive upper bounds of previous class)
    cls_vals = np.searchsorted(np.asarray(ELEV_BREAKS), hvals, side="right") + 1  # 1..9
    cls_arr[dem_valid_mask] = cls_vals.astype(np.uint8)
    elev_counts = {i: int((cls_arr == i).sum()) for i in range(1, len(ELEV_BREAKS) + 2)}
    elev_min = float(hvals.min())
    elev_max = float(hvals.max())
    elev_raster_path = layers_dir / "elevation" / "elevation_bands_4326.tif"
    elev_raster_path.parent.mkdir(parents=True, exist_ok=True)
    elev_ct = default_colortable({i + 1: rgba_of_hex(ELEV_COLORS[i]) for i in range(len(ELEV_COLORS))})
    write_byte_tif(elev_raster_path, cls_arr, wgs_gt, wgs_proj, ND_CLASS, elev_ct, {
        "LAYER_ID": "elevation", "TASK_CODE": "B03", "UNITS": "m", "VERT_DATUM": VERTICAL_DATUM,
        "SOURCE": SOURCE_DEM, "BREAKS_M": ",".join("%g" % b for b in ELEV_BREAKS),
        "CLASSES": "%d; nodata=%d" % (len(ELEV_BREAKS) + 1, ND_CLASS),
        "PROCESSING": "D11-B: fixed elevation bands on D10-B Float32 DEM, class = 1 + count(breaks <= h), Byte GTiff, nodata=255.",
    })
    elev_valid_total = int(sum(elev_counts.values()))
    non_pseudo = set(np.unique(cls_arr).tolist()) <= set(range(1, len(ELEV_BREAKS) + 2)) | {ND_CLASS}
    add("C02", "高程分层栅格（B03）", "361×433, 9 类, 有效 156313, 仅类值 1–9 与 255",
        "%d×%d, %d 类, 有效 %d, 值域 %s" % (w, h, len(ELEV_BREAKS) + 1, elev_valid_total,
                                          sorted(int(x) for x in np.unique(cls_arr))),
        (w, h) == (361, 433) and elev_valid_total == 156313 and non_pseudo
        and int((cls_arr == ND_CLASS).sum()) == 0 and min(elev_counts.values()) > 0,
        "有效像元=%d；分层计数=%s" % (elev_valid_total, json.dumps(elev_counts, ensure_ascii=False)))

    elev_palette = {i + 1: rgba_of_hex(ELEV_COLORS[i]) for i in range(len(ELEV_COLORS))}
    elev_tiles, elev_tiles_bytes, elev_tiles_digest, elev_tile_stats = render_tiles(
        elev_raster_path, layers_dir / "elevation", elev_palette, "mode", out, ND_CLASS, "B03 elevation")

    elev_alpha_ok = (elev_tile_stats["bad_pixels"] == 0 and
                     set(elev_tile_stats["alpha_values"].keys()) <= {"transparent", "alpha_255"} and
                     elev_tile_stats["valid_pixels"] > 0)
    add("C03", "高程分层瓦片（z11–z14, mode 重采样）", "81 张, 调色板键合法, alpha∈{0,255}",
        "%d 张, 有效像素 %d, 坏像素 %d" % (len(elev_tiles), elev_tile_stats["valid_pixels"], elev_tile_stats["bad_pixels"]),
        len(elev_tiles) == 81 and elev_alpha_ok,
        "alpha 计数=%s" % json.dumps(elev_tile_stats["alpha_values"], ensure_ascii=False))

    elev_legend = []
    for i in range(len(ELEV_LABELS)):
        lower = None if i == 0 else ELEV_BREAKS[i - 1]
        upper = None if i == len(ELEV_LABELS) - 1 else ELEV_BREAKS[i]
        elev_legend.append(OrderedDict([
            ("class", i + 1), ("label", ELEV_LABELS[i]),
            ("range_min_m", lower), ("range_max_m", upper),
            ("color", ELEV_COLORS[i]), ("rgb", hex_to_rgb(ELEV_COLORS[i])),
            ("fill_opacity", 1.0), ("pixel_count", elev_counts[i + 1]),
            ("fraction", round(elev_counts[i + 1] / float(elev_valid_total), 4)),
        ]))

    # ==================================================================
    # 2. B04 slope (Horn 3x3 on UTM50N 30 m DEM)
    # ==================================================================
    print("\n== B04 slope ==")
    utm_path = d10 / "assets/terrain/taishan_dem_30m_utm50n.tif"
    ds_utm = gdal.Open(str(utm_path))
    utm_gt = ds_utm.GetGeoTransform()
    utm_proj = ds_utm.GetProjection()
    utm_arr = ds_utm.ReadAsArray().astype(np.float64)
    utm_nd = ds_utm.GetRasterBand(1).GetNoDataValue()
    uh, uw = utm_arr.shape
    valid_utm = utm_arr != utm_nd
    z = np.where(valid_utm, utm_arr, np.nan)
    zp = np.pad(z, 1, mode="constant", constant_values=np.nan)
    z_nw = zp[0:uh, 0:uw]
    z_n = zp[0:uh, 1:uw + 1]
    z_ne = zp[0:uh, 2:uw + 2]
    z_w = zp[1:uh + 1, 0:uw]
    z_e = zp[1:uh + 1, 2:uw + 2]
    z_sw = zp[2:uh + 2, 0:uw]
    z_s = zp[2:uh + 2, 1:uw + 1]
    z_se = zp[2:uh + 2, 2:uw + 2]
    with np.errstate(invalid="ignore"):
        dzdx = ((z_ne + 2.0 * z_e + z_se) - (z_nw + 2.0 * z_w + z_sw)) / (8.0 * UTM_RES)
        dzdy = ((z_sw + 2.0 * z_s + z_se) - (z_nw + 2.0 * z_n + z_ne)) / (8.0 * UTM_RES)
        slope_deg = np.degrees(np.arctan(np.sqrt(dzdx * dzdx + dzdy * dzdy)))
    slope_valid = np.isfinite(slope_deg)
    slope_nd = ~slope_valid
    slope_store = np.where(slope_valid, slope_deg, NODATA_TERRAIN).astype(np.float32)
    slope_f64 = slope_store.astype(np.float64)
    slope_stats = stats_block(slope_f64[slope_valid])
    slope_degrees_path = layers_dir / "slope" / "slope_degrees_utm50n.tif"
    slope_degrees_path.parent.mkdir(parents=True, exist_ok=True)
    write_float32_tif(slope_degrees_path, slope_store, utm_gt, utm_proj, NODATA_TERRAIN, {
        "LAYER_ID": "slope", "TASK_CODE": "B04", "UNITS": "degree", "VERT_DATUM": VERTICAL_DATUM,
        "SOURCE": SOURCE_DEM, "METHOD": "Horn (1981) 3x3 on 30 m UTM50N DEM, all 8 neighbours required valid",
        "RESOLUTION": "30 m", "PROCESSING": "D11-B: slope=atan(sqrt(dzdx^2+dzdy^2)) in degrees; Float32, nodata=-9999.",
    })

    slope_cls = np.full((uh, uw), ND_CLASS, dtype=np.uint8)
    sv = slope_f64[slope_valid]
    slope_cls_vals = np.searchsorted(np.asarray(SLOPE_BREAKS), sv, side="right") + 1  # 1..8
    slope_cls[slope_valid] = slope_cls_vals.astype(np.uint8)
    slope_counts = {i: int((slope_cls == i).sum()) for i in range(1, len(SLOPE_BREAKS) + 2)}
    slope_classes_path = layers_dir / "slope" / "slope_classes_utm50n.tif"
    slope_ct = default_colortable({i + 1: rgba_of_hex(SLOPE_COLORS[i]) for i in range(len(SLOPE_COLORS))})
    write_byte_tif(slope_classes_path, slope_cls, utm_gt, utm_proj, ND_CLASS, slope_ct, {
        "LAYER_ID": "slope", "TASK_CODE": "B04", "UNITS": "degree", "VERT_DATUM": VERTICAL_DATUM,
        "SOURCE": SOURCE_DEM, "BREAKS_DEG": ",".join("%g" % b for b in SLOPE_BREAKS),
        "CLASSES": "%d; nodata=%d" % (len(SLOPE_BREAKS) + 1, ND_CLASS),
        "PROCESSING": "D11-B: Horn slope classes, class = 1 + count(breaks <= slope_deg), Byte GTiff, nodata=255.",
    })

    slope_valid_total = int(sum(slope_counts.values()))
    slope_nodata_total = int(slope_nd.sum())
    slope_only_classes = set(np.unique(slope_cls).tolist()) <= set(range(1, len(SLOPE_BREAKS) + 2)) | {ND_CLASS}
    add("C04", "坡度栅格（B04, Horn 30 m）", "301×445, 有效 132171, NoData 1774, 0≤slope≤90",
        "%d×%d, 有效 %d, NoData %d, 最小 %.3f / 最大 %.3f / 均值 %.3f / 中位 %.2f / p90 %.2f" % (
            uw, uh, slope_valid_total, slope_nodata_total, slope_stats["min"], slope_stats["max"],
            slope_stats["mean"], slope_stats["median"], slope_stats["p90"]),
        (uw, uh) == (301, 445) and slope_valid_total == 132171 and slope_nodata_total == 1774
        and slope_stats["min"] >= 0.0 and slope_stats["max"] <= 90.0
        and abs(slope_stats["max"] - 57.899) < 0.01,
        "方法=Horn(1981) 3×3，8 邻域全部有效才计算；NoData 不填伪值，保留 -9999（Float32）与 255（分级）")
    add("C05", "坡度分级（8 级）", "8 类计数合计 132171, 仅类值 1–8 与 255",
        "合计 %d, 值域 %s" % (slope_valid_total, sorted(int(x) for x in np.unique(slope_cls))),
        slope_valid_total == 132171 and slope_only_classes and min(slope_counts.values()) > 0
        and int((slope_cls == ND_CLASS).sum()) == slope_nodata_total,
        "分级计数=%s" % json.dumps(slope_counts, ensure_ascii=False))

    slope_palette = {i + 1: rgba_of_hex(SLOPE_COLORS[i]) for i in range(len(SLOPE_COLORS))}
    slope_tiles, slope_tiles_bytes, slope_tiles_digest, slope_tile_stats = render_tiles(
        slope_classes_path, layers_dir / "slope", slope_palette, "mode", out, ND_CLASS, "B04 slope")
    slope_alpha_ok = (slope_tile_stats["bad_pixels"] == 0 and
                      set(slope_tile_stats["alpha_values"].keys()) <= {"transparent", "alpha_255"} and
                      slope_tile_stats["valid_pixels"] > 0)
    add("C06", "坡度瓦片（z11–z14, mode 重采样）", "81 张, 调色板键合法, alpha∈{0,255}",
        "%d 张, 有效像素 %d, 坏像素 %d" % (len(slope_tiles), slope_tile_stats["valid_pixels"], slope_tile_stats["bad_pixels"]),
        len(slope_tiles) == 81 and slope_alpha_ok,
        "alpha 计数=%s" % json.dumps(slope_tile_stats["alpha_values"], ensure_ascii=False))

    slope_legend = []
    for i in range(len(SLOPE_LABELS)):
        lower = None if i == 0 else SLOPE_BREAKS[i - 1]
        upper = None if i == len(SLOPE_LABELS) - 1 else SLOPE_BREAKS[i]
        slope_legend.append(OrderedDict([
            ("class", i + 1), ("label", SLOPE_LABELS[i]),
            ("range_min_deg", lower), ("range_max_deg", upper),
            ("color", SLOPE_COLORS[i]), ("rgb", hex_to_rgb(SLOPE_COLORS[i])),
            ("fill_opacity", 1.0), ("pixel_count", slope_counts[i + 1]),
            ("fraction", round(slope_counts[i + 1] / float(slope_valid_total), 4)),
        ]))

    # ==================================================================
    # 3. B05 contours (25 m interval, index every 100 m, simplify 10 m)
    # ==================================================================
    print("\n== B05 contours ==")
    ds_utm2 = gdal.Open(str(utm_path))
    band_utm = ds_utm2.GetRasterBand(1)
    nd_utm = band_utm.GetNoDataValue()
    mem = ogr.GetDriverByName("MEM").CreateDataSource("contours_mem")
    layer = mem.CreateLayer("contours", srs=None, geom_type=ogr.wkbLineString)
    layer.CreateField(ogr.FieldDefn("id", ogr.OFTInteger))
    layer.CreateField(ogr.FieldDefn("elev", ogr.OFTReal))
    t_c = time.time()
    cerr = gdal.ContourGenerate(band_utm, CONTOUR_INTERVAL_M, 0.0, [], True, nd_utm, layer, 0, 1, None, None)
    raw_features = layer.GetFeatureCount()
    raw_points = 0
    ct_utm_to_wgs = osr.CoordinateTransformation(SRS_32650, SRS_4326)
    kept = []
    levels = Counter()
    for f in layer:
        g = f.GetGeometryRef()
        elev = float(f.GetField("elev"))
        elev_i = int(round(elev))
        levels[elev_i] += 1
        n = g.GetPointCount()
        raw_points += n
        if n < 2:
            continue
        pts = [(g.GetX(i), g.GetY(i)) for i in range(n)]
        ls = LineString(pts).simplify(CONTOUR_SIMPLIFY_M, preserve_topology=False)
        kept.append((elev_i, ls))
    del layer
    mem = None
    contour_features = []
    total_verts = 0
    for idx, (elev_i, ls) in enumerate(sorted(kept, key=lambda kv: kv[0])):
        coords = []
        for x, y in ls.coords:
            lon, lat, _ = ct_utm_to_wgs.TransformPoint(x, y)
            p = [round(lon, 6), round(lat, 6)]
            if not coords or p != coords[-1]:
                coords.append(p)
        if len(coords) < 2:
            continue
        is_index = (elev_i % int(CONTOUR_INDEX_INTERVAL_M) == 0)
        contour_features.append(OrderedDict([
            ("type", "Feature"),
            ("properties", OrderedDict([
                ("contour_id", "C%04d" % (len(contour_features) + 1)),
                ("elevation_m", elev_i),
                ("kind", "index" if is_index else "intermediate"),
                ("is_index", is_index),
            ])),
            ("geometry", OrderedDict([("type", "LineString"), ("coordinates", coords)])),
        ]))
        total_verts += len(coords)
    contours_path = layers_dir / "contours.geojson"
    write_json(contours_path, OrderedDict([("type", "FeatureCollection"), ("features", contour_features)]), compact=True)
    n_index = sum(1 for f in contour_features if f["properties"]["is_index"])
    n_inter = len(contour_features) - n_index
    contour_levels = sorted(k for k, v in levels.items() if v > 0)
    add("C07", "等高线要素（B05）", "25 m 间隔, 每 100 m 计曲线, 高程级 125–1525",
        "要素 %d（计曲线 %d / 首曲线 %d）, 高程级 %d（%d–%d）, 顶点 %d, simplify %.0f m" % (
            len(contour_features), n_index, n_inter, len(contour_levels), contour_levels[0], contour_levels[-1],
            total_verts, CONTOUR_SIMPLIFY_M),
        cerr == 0 and len(contour_features) == 410 and n_index == 66 and n_inter == 344
        and len(contour_levels) == 57 and contour_levels[0] == 125 and contour_levels[-1] == 1525
        and total_verts == 19348 and all(lv % 25 == 0 for lv in contour_levels),
        "原始 ContourGenerate %d 线 / %d 顶点，简化 %.0f m 后 %d 线 / %d 顶点" % (
            raw_features, raw_points, CONTOUR_SIMPLIFY_M, len(contour_features), total_verts))

    contour_coords = [p for f in contour_features for p in f["geometry"]["coordinates"]]
    c_lon_ok = all(LON0 - 0.001 <= p[0] <= LON1 + 0.001 for p in contour_coords)
    c_lat_ok = all(LAT0 - 0.001 <= p[1] <= LAT1 + 0.001 for p in contour_coords)
    c_order_ok = all(117 < p[0] < 118 and 36 < p[1] < 37 for p in contour_coords)
    c_no_degenerate = all(len(f["geometry"]["coordinates"]) >= 2 for f in contour_features)
    add("C08", "等高线几何与坐标顺序", "全部顶点 [lon,lat] 位于研究区（±0.001°）, 无退化线",
        "顶点 %d, lon 范围 %.4f–%.4f, lat 范围 %.4f–%.4f" % (
            len(contour_coords), min(p[0] for p in contour_coords), max(p[0] for p in contour_coords),
            min(p[1] for p in contour_coords), max(p[1] for p in contour_coords)),
        c_lon_ok and c_lat_ok and c_order_ok and c_no_degenerate,
        "GeoJSON 坐标顺序 [longitude, latitude]，EPSG:4326，6 位小数")

    # ==================================================================
    # 4. B07 viewshed (5 viewpoints, UTM 30 m, radial LOS)
    # ==================================================================
    print("\n== B07 viewshed ==")
    xs_utm = utm_gt[0] + (np.arange(uw) + 0.5) * utm_gt[1]
    ys_utm = utm_gt[3] + (np.arange(uh) + 0.5) * utm_gt[5]
    XX, YY = np.meshgrid(xs_utm, ys_utm)
    c_curv = (1.0 - VIEWSHED_REFRACTION_K) / (2.0 * VIEWSHED_EARTH_RADIUS_M)
    ct_wgs_to_utm = osr.CoordinateTransformation(SRS_4326, SRS_32650)

    def bilinear_utm(qx, qy):
        fc = (qx - utm_gt[0]) / utm_gt[1] - 0.5
        fr = (qy - utm_gt[3]) / utm_gt[5] - 0.5
        c0 = np.floor(fc).astype(np.int32)
        r0 = np.floor(fr).astype(np.int32)
        inside = (c0 >= 0) & (r0 >= 0) & (c0 + 1 < uw) & (r0 + 1 < uh)
        c0c = np.clip(c0, 0, uw - 2)
        r0c = np.clip(r0, 0, uh - 2)
        tx = fc - c0
        ty = fr - r0
        v00 = utm_arr[r0c, c0c]
        v01 = utm_arr[r0c, c0c + 1]
        v10 = utm_arr[r0c + 1, c0c]
        v11 = utm_arr[r0c + 1, c0c + 1]
        ok = inside & (v00 != utm_nd) & (v01 != utm_nd) & (v10 != utm_nd) & (v11 != utm_nd)
        outv = (v00 * (1 - tx) * (1 - ty) + v01 * tx * (1 - ty) + v10 * (1 - tx) * ty + v11 * tx * ty)
        outv = np.where(ok, outv, np.nan)
        return outv

    flat_XX = XX.ravel()
    flat_YY = YY.ravel()
    flat_Z = utm_arr.ravel()
    flat_valid = valid_utm.ravel()

    def compute_viewshed(lon, lat, radius=VIEWSHED_RADIUS_M, obs_h=VIEWSHED_OBSERVER_H_M,
                         tgt_h=VIEWSHED_TARGET_H_M, step=VIEWSHED_RAY_STEP_M):
        t0 = time.time()
        x, y, _ = ct_wgs_to_utm.TransformPoint(lon, lat)
        z_obs_arr = bilinear_utm(np.array([x]), np.array([y]))
        z_obs = float(z_obs_arr[0])
        if not math.isfinite(z_obs):
            raise SystemExit("viewpoint (%s,%s) has no valid DEM ground" % (lon, lat))
        vx = flat_XX - x
        vy = flat_YY - y
        dist = np.sqrt(vx * vx + vy * vy)
        mask = flat_valid & (dist <= radius)
        ti = np.where(mask)[0]
        tx_all = flat_XX[ti]
        ty_all = flat_YY[ti]
        tz_all = flat_Z[ti]
        td_all = dist[ti]
        n = int(ti.size)
        vis = np.zeros(n, dtype=bool)
        eye = z_obs + obs_h
        chunk = 4000
        for s0 in range(0, n, chunk):
            sl = slice(s0, min(n, s0 + chunk))
            D = td_all[sl]
            K = np.maximum(1, np.ceil(D / step).astype(np.int32))
            kmax = int(K.max())
            if kmax <= 1:
                vis[sl] = True
                continue
            j = np.arange(1, kmax)[None, :]
            t = j / K[:, None]
            ok = t < 1.0
            sm = t * D[:, None]
            Xs = x + (tx_all[sl] - x)[:, None] * t
            Ys = y + (ty_all[sl] - y)[:, None] * t
            Zs = bilinear_utm(Xs, Ys)
            corr = np.where(np.isnan(Zs), -1e9, Zs - c_curv * (sm ** 2))
            target_abs = tz_all[sl] + tgt_h - c_curv * (D ** 2)
            line = eye + (target_abs - eye)[:, None] * t
            blocked = ((corr > line) & ok).any(axis=1)
            vis[sl] = ~blocked
        outarr = np.full(uh * uw, ND_CLASS, dtype=np.uint8)
        outarr[ti] = np.where(vis, 1, 0)
        outarr = outarr.reshape(uh, uw)
        elapsed = time.time() - t0
        return outarr, z_obs, x, y, elapsed

    viewshed_dir = layers_dir / "viewshed"
    viewshed_dir.mkdir(parents=True, exist_ok=True)
    viewshed_entries = []      # per viewpoint info for manifest
    viewshed_resources = []
    viewshed_rows = []         # CSV rows
    vs_ct = default_colortable({0: VIEWSHED_INVISIBLE_RGBA, 1: VIEWSHED_VISIBLE_RGBA})
    total_cells = uh * uw
    VS_COLUMNS = [
        "viewpoint_id", "layer_id", "site_id", "site_name", "lon", "lat",
        "utm_easting_m", "utm_northing_m", "site_elevation_m", "dem_ground_m",
        "observer_height_m", "observer_eye_elevation_m", "target_height_m", "radius_m",
        "terrain_source", "terrain_file", "terrain_crs", "grid_resolution_m", "algorithm",
        "ray_step_m", "curvature_correction", "refraction_k", "earth_radius_m",
        "total_cells", "analyzed_cells", "visible_cells", "invisible_cells", "not_analyzed_cells",
        "visible_fraction_of_analyzed", "visible_area_km2", "invisible_area_km2",
        "not_analyzed_area_km2", "not_analyzed_rule", "raster_tif", "tile_url_template",
    ]
    for vp in VIEWPOINT_IDS:
        srow = sites_by_id.get(vp)
        if srow is None or not srow["lon"]:
            raise SystemExit("viewpoint site missing or unlocated: %s" % vp)
        lon = float(srow["lon"])
        lat = float(srow["lat"])
        vs_arr, z_ground, ux, uy, elapsed = compute_viewshed(lon, lat)
        vis_cells = int((vs_arr == 1).sum())
        inv_cells = int((vs_arr == 0).sum())
        na_cells = int((vs_arr == ND_CLASS).sum())
        analyzed = vis_cells + inv_cells
        vp_dir = viewshed_dir / vp
        vp_dir.mkdir(parents=True, exist_ok=True)
        vs_tif = vp_dir / ("viewshed_%s_utm50n.tif" % vp)
        write_byte_tif(vs_tif, vs_arr, utm_gt, utm_proj, ND_CLASS, vs_ct, {
            "LAYER_ID": "viewshed_%s" % vp, "TASK_CODE": "B07", "VIEWPOINT_ID": vp,
            "SITE_ID": vp, "SITE_NAME": srow["name"], "OBSERVER_LON": srow["lon"], "OBSERVER_LAT": srow["lat"],
            "OBSERVER_GROUND_M": round(z_ground, 3), "OBSERVER_HEIGHT_M": VIEWSHED_OBSERVER_H_M,
            "TARGET_HEIGHT_M": VIEWSHED_TARGET_H_M, "RADIUS_M": VIEWSHED_RADIUS_M,
            "RAY_STEP_M": VIEWSHED_RAY_STEP_M, "REFRACTION_K": VIEWSHED_REFRACTION_K,
            "EARTH_RADIUS_M": VIEWSHED_EARTH_RADIUS_M, "UNITS": "class (1 visible, 0 invisible, 255 not analyzed)",
            "SOURCE": SOURCE_DEM, "VERT_DATUM": VERTICAL_DATUM,
            "PROCESSING": "D11-B: radial line-of-sight from viewpoint eye (ground+1.7 m) to target (ground+1.7 m), 15 m ray steps, bilinear DEM, Earth curvature k=0.13; outside radius or DEM nodata=255 (not analyzed, no pseudo value).",
        })
        layer_id = "viewshed_%s" % vp
        tiles, tbytes, tdigest, tstats = render_tiles(
            vs_tif, vp_dir, VIEWSHED_PALETTE, "near", out, ND_CLASS, layer_id)
        palette_ok = (tstats["bad_pixels"] == 0 and
                      set(tstats["alpha_values"].keys()) <= {"transparent", "alpha_255", "alpha_150"})
        vis_frac = vis_cells / float(analyzed) if analyzed else 0.0
        vis_area = vis_cells * CELL_AREA_M2 / 1e6
        inv_area = inv_cells * CELL_AREA_M2 / 1e6
        na_area = na_cells * CELL_AREA_M2 / 1e6
        print("[viewshed] %-4s %s lon=%s lat=%s ground=%.2f eye=%.2f visible=%d/%d (%.3f) %.1fs" % (
            vp, srow["name"], srow["lon"], srow["lat"], z_ground, z_ground + VIEWSHED_OBSERVER_H_M,
            vis_cells, analyzed, vis_frac, elapsed))
        row = OrderedDict([
            ("viewpoint_id", vp), ("layer_id", layer_id), ("site_id", vp), ("site_name", srow["name"]),
            ("lon", srow["lon"]), ("lat", srow["lat"]),
            ("utm_easting_m", round(ux, 2)), ("utm_northing_m", round(uy, 2)),
            ("site_elevation_m", srow["elevation_m"]), ("dem_ground_m", round(z_ground, 2)),
            ("observer_height_m", VIEWSHED_OBSERVER_H_M),
            ("observer_eye_elevation_m", round(z_ground + VIEWSHED_OBSERVER_H_M, 2)),
            ("target_height_m", VIEWSHED_TARGET_H_M), ("radius_m", VIEWSHED_RADIUS_M),
            ("terrain_source", "Copernicus GLO-30 30 m DEM (D10-B EPSG:32650 copy, EGM2008)"),
            ("terrain_file", "assets/terrain/taishan_dem_30m_utm50n.tif"), ("terrain_crs", "EPSG:32650"),
            ("grid_resolution_m", UTM_RES),
            ("algorithm", "radial_line_of_sight_bilinear_15m_earth_curvature"),
            ("ray_step_m", VIEWSHED_RAY_STEP_M), ("curvature_correction", "yes"),
            ("refraction_k", VIEWSHED_REFRACTION_K), ("earth_radius_m", VIEWSHED_EARTH_RADIUS_M),
            ("total_cells", total_cells), ("analyzed_cells", analyzed),
            ("visible_cells", vis_cells), ("invisible_cells", inv_cells), ("not_analyzed_cells", na_cells),
            ("visible_fraction_of_analyzed", round(vis_frac, 4)),
            ("visible_area_km2", round(vis_area, 4)), ("invisible_area_km2", round(inv_area, 4)),
            ("not_analyzed_area_km2", round(na_area, 4)),
            ("not_analyzed_rule", "outside 5000 m radius or DEM nodata -> cell=255; raster tile alpha=0 (not rendered, no pseudo value)"),
            ("raster_tif", "data/spatial/layers/" + str(vs_tif.relative_to(layers_dir)).replace("\\", "/")),
            ("tile_url_template", "data/spatial/layers/viewshed/%s/{z}/{x}/{y}.png" % vp),
        ])
        viewshed_rows.append(row)
        tif_bytes = vs_tif.stat().st_size
        tif_sha = sha256_file(vs_tif)
        vinfo = OrderedDict([
            ("layer_id", layer_id), ("viewpoint_id", vp), ("site_id", vp), ("site_name", srow["name"]),
            ("lon", lon), ("lat", lat), ("utm_easting_m", round(ux, 2)), ("utm_northing_m", round(uy, 2)),
            ("dem_ground_m", round(z_ground, 2)),
            ("observer_eye_elevation_m", round(z_ground + VIEWSHED_OBSERVER_H_M, 2)),
            ("total_cells", total_cells), ("analyzed_cells", analyzed),
            ("visible_cells", vis_cells), ("invisible_cells", inv_cells), ("not_analyzed_cells", na_cells),
            ("visible_fraction_of_analyzed", round(vis_frac, 4)),
            ("visible_area_km2", round(vis_area, 4)), ("invisible_area_km2", round(inv_area, 4)),
            ("not_analyzed_area_km2", round(na_area, 4)),
            ("tile_url_template", "data/spatial/layers/viewshed/%s/{z}/{x}/{y}.png" % vp),
            ("tile_count", len(tiles)), ("tiles_bytes", tbytes), ("tiles_sha256", tdigest),
            ("tiles", tiles),
            ("raster_path", row["raster_tif"]), ("raster_bytes", tif_bytes), ("raster_sha256", tif_sha),
            ("palette_ok", palette_ok), ("tile_stats", OrderedDict([
                ("valid_pixels", tstats["valid_pixels"]), ("alpha_values", dict(tstats["alpha_values"])),
                ("bad_pixels", tstats["bad_pixels"]),
            ])),
            ("elapsed_s", round(elapsed, 2)),
        ])
        viewshed_entries.append(vinfo)

        vs_legend = [
            OrderedDict([("class", 1), ("key", "visible"), ("label", "可见 (visible)"),
                         ("color", VIEWSHED_VISIBLE_HEX), ("rgba", list(VIEWSHED_VISIBLE_RGBA)),
                         ("alpha", 255), ("meaning", "视线无遮挡，目标高于观测视线")]),
            OrderedDict([("class", 0), ("key", "invisible"), ("label", "不可见 (invisible)"),
                         ("color", VIEWSHED_INVISIBLE_HEX), ("rgba", list(VIEWSHED_INVISIBLE_RGBA)),
                         ("alpha", 150), ("meaning", "被地形遮挡；半透明显示")]),
            OrderedDict([("class", 255), ("key", "not_analyzed"), ("label", "未分析 / 范围外 (nodata)"),
                         ("color", None), ("rgba", [0, 0, 0, 0]), ("alpha", 0),
                         ("meaning", "距视点 >5000 m 或 DEM 无数据；不渲染，不作为不可见统计")]),
        ]
        vs_params = OrderedDict([
            ("viewpoint_id", vp), ("site_id", vp), ("site_name", srow["name"]),
            ("lon", lon), ("lat", lat), ("utm_easting_m", round(ux, 2)), ("utm_northing_m", round(uy, 2)),
            ("observer_height_m", VIEWSHED_OBSERVER_H_M), ("target_height_m", VIEWSHED_TARGET_H_M),
            ("radius_m", VIEWSHED_RADIUS_M), ("ray_step_m", VIEWSHED_RAY_STEP_M),
            ("curvature_correction", True), ("refraction_k", VIEWSHED_REFRACTION_K),
            ("earth_radius_m", VIEWSHED_EARTH_RADIUS_M), ("dem_source", "taishan_dem_30m_utm50n.tif"),
            ("dem_crs", "EPSG:32650"), ("grid_resolution_m", UTM_RES),
            ("algorithm", "radial_line_of_sight"), ("observer_ground_m", round(z_ground, 2)),
            ("observer_eye_elevation_m", round(z_ground + VIEWSHED_OBSERVER_H_M, 2)),
            ("visible_cells", vis_cells), ("analyzed_cells", analyzed),
            ("visible_fraction_of_analyzed", round(vis_frac, 4)),
            ("parameters_csv_row", len(viewshed_rows)),
        ])
        vs_limitations = ("30 m DEM 径向视线分析，射线步长 15 m 双线性采样，地球曲率与折射 k=0.13；"
                          "不含植被/建筑遮挡，30 m 格网与双线性采样会平滑陡崖；可见比例为相对 5000 m 半径内有效像元；"
                          "仅用于地形通视示意，不替代现场勘测。")
        viewshed_resources.append(make_resource(
            "d11b-%s-tiles" % layer_id.replace("_", "-"), "thematic_layer",
            "data/spatial/layers/viewshed/%s" % vp, "data/spatial/layers/viewshed/%s/{z}/{x}/{y}.png" % vp,
            tbytes, tdigest, SOURCE_DERIVED,
            "D11-B viewshed %s: LOS result raster (Byte 0/1/255) warped near to EPSG:3857 256x256 RGBA PNG, z11-z14, %d tiles; alpha=0 for not analyzed." % (vp, len(tiles)),
            layer_id=layer_id, type_="raster_classes", units="class (visible/invisible/not_analyzed)",
            legend=vs_legend, parameters=vs_params, bounds=BOUNDS, crs="EPSG:3857", limitations=vs_limitations,
            extra=OrderedDict([("tiles", tiles), ("tiles_digest_method", "sha256 over sorted '%d/%d/%d.png <sha256> <bytes>\\n'"),
                               ("minzoom", MINZOOM), ("maxzoom", MAXZOOM), ("tile_size", TILE_SIZE),
                               ("tile_scheme", TILE_SCHEME)])))
        viewshed_resources.append(make_resource(
            "d11b-%s-raster" % layer_id.replace("_", "-"), "data", row["raster_tif"], None,
            tif_bytes, tif_sha, SOURCE_DERIVED,
            "D11-B viewshed %s full-grid Byte GeoTIFF (EPSG:32650, 30 m): 1 visible, 0 invisible, 255 not analyzed." % vp,
            layer_id=layer_id, type_="raster_classes_geotiff", units="class (1 visible, 0 invisible, 255 not analyzed)",
            legend=vs_legend, parameters=vs_params, bounds=bounds_utm, crs="EPSG:32650", limitations=vs_limitations,
            extra=OrderedDict([("width", uw), ("height", uh), ("dtype", "Byte"), ("nodata", ND_CLASS),
                               ("resolution", UTM_RES), ("resolution_unit", "m"), ("vertical_datum", VERTICAL_DATUM),
                               ("encoding", "Byte GeoTIFF: 1 visible, 0 invisible, 255 not analyzed; color table 0=#64748b, 1=#ffd166")])))

    write_csv(vp_csv_path, VS_COLUMNS, viewshed_rows)
    vs_csv_bytes = vp_csv_path.stat().st_size
    vs_csv_sha = sha256_file(vp_csv_path)
    vs_params_ok = (len(viewshed_rows) == 5 and
                    all(float(r["radius_m"]) == 5000.0 and float(r["observer_height_m"]) == 1.7
                        and float(r["target_height_m"]) == 1.7 and float(r["ray_step_m"]) == 15.0
                        and float(r["refraction_k"]) == 0.13 and float(r["earth_radius_m"]) == 6371000.0
                        for r in viewshed_rows))
    add("C09", "可视域参数表（B07）", "5 视点, 半径 5000 m, 眼高/目标高 1.7 m, 步长 15 m, k=0.13",
        "行数 %d, 视点 %s" % (len(viewshed_rows), ",".join(r["viewpoint_id"] for r in viewshed_rows)),
        vs_params_ok, "参数统一写入 data/spatial/viewshed_parameters.csv（%d B）" % vs_csv_bytes)

    vs_raster_ok = True
    vs_detail = []
    for e in viewshed_entries:
        a = gdal.Open(str(out / e["raster_path"])).ReadAsArray()
        vals = set(np.unique(a).tolist())
        vc = int((a == 1).sum())
        ic = int((a == 0).sum())
        nc = int((a == ND_CLASS).sum())
        ok_e = (a.shape == (445, 301) and vals <= {0, 1, ND_CLASS} and vc == e["visible_cells"]
                and ic == e["invisible_cells"] and nc == e["not_analyzed_cells"]
                and vc + ic + nc == total_cells)
        vs_raster_ok = vs_raster_ok and ok_e and e["palette_ok"]
        vs_detail.append("%s vis=%d inv=%d na=%d" % (e["viewpoint_id"], vc, ic, nc))
    add("C10", "可视域栅格（5 幅 Byte GeoTIFF）", "301×445, 值域 {0,1,255}, 统计与 CSV 一致, 瓦片调色板合法",
        "; ".join(vs_detail), vs_raster_ok, "未分析（范围外/DEM NoData）记 255，不计入不可见")

    vs_tile_count = sum(e["tile_count"] for e in viewshed_entries)
    vs_tile_bytes = sum(e["tiles_bytes"] for e in viewshed_entries)
    vs_bad = sum(e["tile_stats"]["bad_pixels"] for e in viewshed_entries)
    vs_alpha_sets = [set(e["tile_stats"]["alpha_values"].keys()) for e in viewshed_entries]
    vs_palette_ok = (vs_tile_count == 405 and all(a <= {"transparent", "alpha_255", "alpha_150"} for a in vs_alpha_sets))
    add("C11", "可视域瓦片（5×81）", "405 张, 三色调色板（可见/不可见/透明）",
        "%d 张, %d B, 坏像素 %d" % (vs_tile_count, vs_tile_bytes, vs_bad),
        vs_palette_ok and vs_bad == 0, "alpha 集合=%s" % [sorted(s) for s in vs_alpha_sets])

    # ==================================================================
    # 5. B06 hotspots (coordinate-group aggregation of central stone records)
    # ==================================================================
    print("\n== B06 hotspots ==")
    stone_links = [r for r in link_rows if r["a_central_route_status"] == "included" and r["stone_map_eligible"] == "true"]
    coord_sites = defaultdict(set)  # (lon,lat) -> all sites at that coordinate
    for s in sites_rows:
        if s["lon"] != "" and s["lat"] != "":
            coord_sites[(s["lon"], s["lat"])].add(s["site_id"])

    group_records = defaultdict(list)
    for r in stone_links:
        key = (r["site_lon"], r["site_lat"])
        group_records[key].append(r)

    # per-site stone record counts
    site_stone = Counter(r["site_id"] for r in stone_links)
    site_reliable = Counter(r["site_id"] for r in stone_links if r["reliable_elevation"] == "true")

    groups = []
    for key, recs in group_records.items():
        lon_s, lat_s = key
        rec_sites = sorted(set(r["site_id"] for r in recs))
        all_sites = sorted(coord_sites.get(key, set(rec_sites)) | set(rec_sites))
        # primary: prefer coord_grade B, then more stone records, then site_id
        def site_key(sid):
            s = sites_by_id.get(sid, {})
            return (0 if s.get("coord_grade") == "B" else 1, -site_stone.get(sid, 0), sid)
        rec_sites_sorted = sorted(rec_sites, key=site_key)
        primary = rec_sites_sorted[0]
        ps = sites_by_id.get(primary, {})
        inscr = [r["inscription_id"] for r in recs if r["inscription_id"]]
        n_no_inscr = sum(1 for r in recs if not r["inscription_id"])
        unique_objects = len(set(inscr)) + n_no_inscr
        reliable = sum(1 for r in recs if r["reliable_elevation"] == "true")
        groups.append({
            "key": key, "lon_s": lon_s, "lat_s": lat_s,
            "records": recs, "record_sites": rec_sites, "site_ids": all_sites,
            "primary": primary, "primary_site": ps,
            "stone_mapped_records": len(recs),
            "unique_objects": unique_objects,
            "unique_inscriptions": len(set(inscr)),
            "records_without_inscription_id": n_no_inscr,
            "reliable_elevation_records": reliable,
        })
    groups.sort(key=lambda g: (-g["stone_mapped_records"], g["primary"]))

    def hotspot_class_for(n):
        for c in HOTSPOT_CLASSES:
            lo = c[2]
            hi = c[3]
            if n >= lo and (hi is None or n < hi):
                return c
        return HOTSPOT_CLASSES[-1]

    hotspot_features = []
    hotspot_site_rows = []
    class_group_counts = Counter()
    all_sites_flat = set()
    for i, g in enumerate(groups):
        hid = "HS%02d" % (i + 1)
        c = hotspot_class_for(g["stone_mapped_records"])
        class_group_counts[c[0]] += 1
        ps = g["primary_site"]
        props = OrderedDict([
            ("hotspot_id", hid), ("rank", i + 1), ("class", c[0]), ("class_label", c[1]),
            ("lon", float(g["lon_s"])), ("lat", float(g["lat_s"])),
            ("site_count", len(g["site_ids"])), ("sites_with_records", len(g["record_sites"])),
            ("site_ids", ";".join(g["site_ids"])), ("record_site_ids", ";".join(g["record_sites"])),
            ("primary_site_id", g["primary"]),
            ("primary_site_name", ps.get("name", "")),
            ("primary_site_coord_grade", ps.get("coord_grade", "")),
            ("stone_mapped_records", g["stone_mapped_records"]),
            ("unique_objects", g["unique_objects"]),
            ("unique_inscriptions", g["unique_inscriptions"]),
            ("records_without_inscription_id", g["records_without_inscription_id"]),
            ("reliable_elevation_records", g["reliable_elevation_records"]),
            ("elevation_m", ps.get("elevation_m", "")),
        ])
        hotspot_features.append(OrderedDict([
            ("type", "Feature"),
            ("properties", props),
            ("geometry", OrderedDict([("type", "Point"), ("coordinates", [float(g["lon_s"]), float(g["lat_s"])])])),
        ]))
        for sid in g["site_ids"]:
            s = sites_by_id.get(sid, {})
            all_sites_flat.add(sid)
            hotspot_site_rows.append(OrderedDict([
                ("hotspot_id", hid), ("rank", i + 1), ("class", c[0]),
                ("site_id", sid), ("site_name", s.get("name", "")),
                ("coord_grade", s.get("coord_grade", "")), ("coord_quality", s.get("coord_quality", "")),
                ("is_primary", "true" if sid == g["primary"] else "false"),
                ("lon", s.get("lon", "")), ("lat", s.get("lat", "")),
                ("elevation_m", s.get("elevation_m", "")),
                ("stone_mapped_records", site_stone.get(sid, 0)),
                ("reliable_elevation_records", site_reliable.get(sid, 0)),
                ("linked_central_stone_mapped", s.get("linked_central_stone_mapped", "")),
                ("linked_central_reliable_elevation", s.get("linked_central_reliable_elevation", "")),
            ]))

    hs_path = layers_dir / "hotspots.geojson"
    write_json(hs_path, OrderedDict([("type", "FeatureCollection"), ("features", hotspot_features)]), compact=True)
    HS_COLUMNS = ["hotspot_id", "rank", "class", "site_id", "site_name", "coord_grade", "coord_quality",
                  "is_primary", "lon", "lat", "elevation_m", "stone_mapped_records",
                  "reliable_elevation_records", "linked_central_stone_mapped", "linked_central_reliable_elevation"]
    hs_sites_path = layers_dir / "hotspot_sites.csv"
    write_csv(hs_sites_path, HS_COLUMNS, hotspot_site_rows)

    totals = OrderedDict([
        ("hotspot_groups", len(groups)),
        ("sites_with_stone_records", len(site_stone)),
        ("sites_in_coordinate_groups", len(all_sites_flat)),
        ("stone_mapped_records", sum(g["stone_mapped_records"] for g in groups)),
        ("unique_objects", sum(g["unique_objects"] for g in groups)),
        ("unique_inscriptions", sum(g["unique_inscriptions"] for g in groups)),
        ("records_without_inscription_id", sum(g["records_without_inscription_id"] for g in groups)),
        ("reliable_elevation_records", sum(g["reliable_elevation_records"] for g in groups)),
        ("multi_site_groups", sum(1 for g in groups if len(g["site_ids"]) > 1)),
        ("class_group_counts", OrderedDict((str(k), class_group_counts.get(k, 0)) for k in (5, 4, 3, 2, 1))),
    ])
    hs_legend = []
    for c in HOTSPOT_CLASSES:
        hs_legend.append(OrderedDict([
            ("class", c[0]), ("label", c[1]), ("min_records", c[2]),
            ("max_records_inclusive", None if c[3] is None else c[3] - 1),
            ("color", c[4]), ("rgb", hex_to_rgb(c[4])), ("radius_px", c[5]),
            ("group_count", class_group_counts.get(c[0], 0)),
        ]))
    hs_limitations = ("热点为中路 913 条中石刻主题可制图记录（stone_map_eligible=true，890 条）按 sites.csv 参照坐标完全相同的站点合并计数；"
                      "坐标相同的站点共 46 组，不代表碑刻实际间距；共享参照坐标为 D10 既有口径，未做偏移校正；"
                      "热点等级仅是本项目展示分级，不是文物价值或游客热度评价。")
    hs_params = OrderedDict([
        ("aggregation_unit", "coordinate_group_exact_site_coords"),
        ("record_filter", "a_central_route_status=included AND stone_map_eligible=true"),
        ("count_field", "stone_mapped_records"),
        ("secondary_count_fields", ["unique_objects", "unique_inscriptions", "reliable_elevation_records"]),
        ("class_breaks_records", [1, 10, 20, 35, 60]),
        ("primary_site_rule", "coord_grade B first, then more stone records, then site_id ascending"),
        ("source_sites_sha256", EXPECTED_INPUTS["data/spatial/sites.csv"][1]),
        ("source_links_sha256", EXPECTED_INPUTS["data/spatial/location_links.csv"][1]),
        ("hotspot_sites_csv", "data/spatial/layers/hotspot_sites.csv"),
        ("hotspot_summary_json", "data/spatial/layers/hotspot_summary.json"),
    ])
    hs_summary = OrderedDict([
        ("version", RELEASE), ("date", RELEASE_DATE), ("owner", OWNER),
        ("method", "聚合中路石刻主题可制图记录：按站点参照坐标（经纬度字符串完全相同）分 46 组，逐组统计记录数、唯一对象数、题刻号数与可靠高程记录数；等级阈值 ≥60 / 35–59 / 20–34 / 10–19 / <10。"),
        ("record_scope", "a_central_route_status=included & stone_map_eligible=true"),
        ("totals", totals),
        ("classes", hs_legend),
        ("top_hotspots", [OrderedDict([
            ("hotspot_id", "HS%02d" % (i + 1)), ("primary_site_id", g["primary"]),
            ("primary_site_name", g["primary_site"].get("name", "")),
            ("site_ids", g["site_ids"]), ("lon", float(g["lon_s"])), ("lat", float(g["lat_s"])),
            ("stone_mapped_records", g["stone_mapped_records"]),
            ("unique_objects", g["unique_objects"]),
            ("reliable_elevation_records", g["reliable_elevation_records"]),
            ("class", hotspot_class_for(g["stone_mapped_records"])[0]),
        ]) for i, g in enumerate(groups[:10])]),
        ("reconciliation", OrderedDict([
            ("location_links_stone_central", len(stone_links)),
            ("hotspot_total_stone_mapped_records", totals["stone_mapped_records"]),
            ("all_records_are_unique_objects", totals["stone_mapped_records"] == totals["unique_objects"]),
            ("unique_inscription_ids_plus_null", totals["unique_inscriptions"] + totals["records_without_inscription_id"]),
            ("sites_csv_linked_central_stone_mapped_sum", sum(int(s["linked_central_stone_mapped"]) for s in sites_rows if s["linked_central_stone_mapped"] not in ("", None))),
            ("sites_csv_linked_central_reliable_sum", sum(int(s["linked_central_reliable_elevation"]) for s in sites_rows if s["linked_central_reliable_elevation"] not in ("", None))),
            ("agree", (len(stone_links) == totals["stone_mapped_records"] == 890
                       and totals["unique_objects"] == 890 and totals["unique_inscriptions"] == 843
                       and totals["records_without_inscription_id"] == 47
                       and totals["reliable_elevation_records"] == 671
                       and len(site_stone) == 63 and len(groups) == 46)),
        ])),
    ])
    hs_summary_path = layers_dir / "hotspot_summary.json"
    write_json(hs_summary_path, hs_summary)

    hs_ok = (len(groups) == 46 and len(site_stone) == 63 and totals["stone_mapped_records"] == 890
             and totals["unique_objects"] == 890 and totals["unique_inscriptions"] == 843
             and totals["records_without_inscription_id"] == 47 and totals["reliable_elevation_records"] == 671)
    add("C12", "碑刻热点聚合（B06）", "46 组 / 63 站 / 890 石刻记录 = 890 唯一对象（843 题刻 + 47 无号）/ 671 可靠高程",
        "组 %d, 站 %d, 记录 %d, 对象 %d, 题刻 %d + 无号 %d, 可靠高程 %d, 等级分布 %s" % (
            len(groups), len(site_stone), totals["stone_mapped_records"], totals["unique_objects"],
            totals["unique_inscriptions"], totals["records_without_inscription_id"],
            totals["reliable_elevation_records"], json.dumps(totals["class_group_counts"], ensure_ascii=False)),
        hs_ok and totals["class_group_counts"] == OrderedDict([("5", 4), ("4", 5), ("3", 6), ("2", 6), ("1", 25)]),
        "主站选择：优先 B 级坐标，其次记录多者，再按 site_id；HS01=%s(%s)" % (
            groups[0]["primary"], groups[0]["primary_site"].get("name", "")))
    site_tbl_stone_sum = sum(int(s["linked_central_stone_mapped"]) for s in sites_rows if s["linked_central_stone_mapped"] not in ("", None))
    site_tbl_reliable_sum = sum(int(s["linked_central_reliable_elevation"]) for s in sites_rows if s["linked_central_reliable_elevation"] not in ("", None))
    hs_sites_csv_stone = sum(int(r["stone_mapped_records"]) for r in hotspot_site_rows)
    hs_csv_sites_with_recs = sum(1 for r in hotspot_site_rows if int(r["stone_mapped_records"]) > 0)
    add("C13", "热点统计与主表对账", "与 location_links / sites.csv / hotspot_sites.csv 一致（890 / 671 / 63 站）",
        "links 石刻记录=%d, sites.csv 石刻合计=%d, sites.csv 可靠合计=%d, hotspot_sites.csv 合计=%d, 有记录站=%d" % (
            len(stone_links), site_tbl_stone_sum, site_tbl_reliable_sum, hs_sites_csv_stone, hs_csv_sites_with_recs),
        len(stone_links) == site_tbl_stone_sum == hs_sites_csv_stone == 890
        and site_tbl_reliable_sum == 671 and hs_csv_sites_with_recs == 63
        and all(LON0 <= f["geometry"]["coordinates"][0] <= LON1 and LAT0 <= f["geometry"]["coordinates"][1] <= LAT1 for f in hotspot_features),
        "热点点均位于研究区；hotspot_sites.csv 与 hotspot_summary.json 同步生成")

    # ==================================================================
    # 6. B08 location reliability
    # ==================================================================
    print("\n== B08 location reliability ==")
    rel_features = []
    unlocated_rows = []
    grade_counts = Counter()
    sym_counts = Counter()
    for s in sites_rows:
        if s["lon"] != "" and s["lat"] != "":
            grade = s["coord_grade"]
            key = "B_solid" if grade == "B" else "C_hollow"
            sym = RELIABILITY_SYMBOLS[key]
            grade_counts[grade] += 1
            sym_counts[key] += 1
            props = OrderedDict([
                ("site_id", s["site_id"]), ("name", s["name"]), ("site_type", s["site_type"]),
                ("zone", s["zone"]), ("coord_grade", grade), ("coord_quality", s["coord_quality"]),
                ("coord_accuracy_m", s["coord_accuracy_m"]), ("proxy_point", s["proxy_point"]),
                ("map_eligible", s["map_eligible"]),
                ("reliable_for_elevation", s["reliable_for_elevation"]),
                ("elevation_m", s["elevation_m"]),
                ("linked_central", s["linked_central"]),
                ("linked_central_stone_mapped", s["linked_central_stone_mapped"]),
                ("reliability_class", key), ("symbol", sym["symbol"]),
                ("color", sym["color"]), ("stroke_color", sym["stroke_color"]),
                ("fill_opacity", sym["fill_opacity"]), ("radius_px", sym["radius_px"]),
                ("stroke_width_px", sym["stroke_width_px"]),
                ("missing", False), ("plotted", True),
            ])
            rel_features.append(OrderedDict([
                ("type", "Feature"),
                ("properties", props),
                ("geometry", OrderedDict([("type", "Point"), ("coordinates", [float(s["lon"]), float(s["lat"])])])),
            ]))
        else:
            reason = "no coordinate: coord_quality=%s, coord_status=%s, coord_grade=%s" % (
                s["coord_quality"], s["coord_status"], s["coord_grade"])
            unlocated_rows.append(OrderedDict([
                ("site_id", s["site_id"]), ("name", s["name"]), ("site_type", s["site_type"]),
                ("zone", s["zone"]), ("coord_grade", s["coord_grade"]), ("coord_quality", s["coord_quality"]),
                ("coord_status", s["coord_status"]), ("map_eligible", s["map_eligible"]),
                ("elevation_m", s["elevation_m"]), ("linked_central", s["linked_central"]),
                ("linked_central_stone_mapped", s["linked_central_stone_mapped"]),
                ("missing_reason", reason), ("missing_rule", "no_coordinate_not_plotted"),
                ("plotted", "false"),
            ]))
    rel_path = layers_dir / "location_reliability.geojson"
    write_json(rel_path, OrderedDict([("type", "FeatureCollection"), ("features", rel_features)]), compact=True)
    UNLOC_COLUMNS = ["site_id", "name", "site_type", "zone", "coord_grade", "coord_quality", "coord_status",
                     "map_eligible", "elevation_m", "linked_central", "linked_central_stone_mapped",
                     "missing_reason", "missing_rule", "plotted"]
    unloc_path = layers_dir / "location_reliability_unlocated.csv"
    write_csv(unloc_path, UNLOC_COLUMNS, unlocated_rows)

    unmapped_links = [r for r in link_rows if r["a_central_route_status"] == "included" and r["map_eligible"] != "true"]
    unmapped_rows = []
    for r in unmapped_links:
        s = sites_by_id.get(r["site_id"], {})
        if r["site_id"] == "G013":
            why = "site G013 has no coordinate (coord_quality=none); pending_coord"
        elif r["site_id"] == "G044":
            why = "multi_candidate unresolved (G044 玉皇庙 vs G045 丈人峰); coord_grade=D"
        elif r["site_id"] == "G086":
            why = "region_only / multi_candidate / low_confidence (象鼻峰 not in gazetteer); coord_grade=D"
        else:
            why = "unmapped central record (map_eligible=false)"
        unmapped_rows.append(OrderedDict([
            ("source_id", r["source_id"]), ("inscription_id", r["inscription_id"]), ("name", r["name"]),
            ("dynasty", r["dynasty"]), ("object_type", r["object_type"]),
            ("site_id", r["site_id"]), ("site_name", r["site_name"]),
            ("coord_quality", r["coord_quality"]), ("coord_grade", r["coord_grade"]),
            ("match_status", r["match_status"]),
            ("review_required", r["review_required"]), ("review_reason", r["review_reason"]),
            ("d10_review_status", r["d10_review_status"]), ("d10_open_issue", r["d10_open_issue"]),
            ("location_raw", r["location_raw"]),
            ("not_plotted_reason", why), ("plotted", "false"),
        ]))
    UNMAP_COLUMNS = ["source_id", "inscription_id", "name", "dynasty", "object_type", "site_id", "site_name",
                     "coord_quality", "coord_grade", "match_status", "review_required", "review_reason",
                     "d10_review_status", "d10_open_issue", "location_raw", "not_plotted_reason", "plotted"]
    unmapped_path = layers_dir / "location_reliability_unmapped_records.csv"
    write_csv(unmapped_path, UNMAP_COLUMNS, unmapped_rows)

    rel_ok = (len(rel_features) == 111 and sym_counts["B_solid"] == 68 and sym_counts["C_hollow"] == 43
              and len(unlocated_rows) == 5 and len(unmapped_rows) == 22
              and 68 + 43 + 5 == 116 and len(sites_rows) == 116
              and all(len(f["properties"]) >= 10 for f in rel_features))
    add("C14", "定位可靠性图层（B08）", "111 点位 = B_solid 68 + C_hollow 43；未落图 5 站；未落图中路记录 22 条；合计 116 站",
        "点位 %d（B %d / C %d）, 未落图 %d, 未落图记录 %d" % (
            len(rel_features), sym_counts["B_solid"], sym_counts["C_hollow"], len(unlocated_rows), len(unmapped_rows)),
        rel_ok, "未落图站=%s；未落图记录分布=%s" % (
            ",".join(r["site_id"] for r in unlocated_rows),
            json.dumps(dict(Counter(r["site_id"] for r in unmapped_rows)), ensure_ascii=False)))

    rel_legend = [RELIABILITY_SYMBOLS["B_solid"], RELIABILITY_SYMBOLS["C_hollow"]]
    missing_rules = OrderedDict([
        ("unlocated_sites", OrderedDict([
            ("rule", "sites with empty lon/lat (coord_grade D) are never plotted on the map; listed in location_reliability_unlocated.csv with missing_rule=no_coordinate_not_plotted"),
            ("count", len(unlocated_rows)), ("site_ids", [r["site_id"] for r in unlocated_rows]),
            ("file", "data/spatial/layers/location_reliability_unlocated.csv"),
        ])),
        ("unmapped_records", OrderedDict([
            ("rule", "central-route records with map_eligible=false are not plotted in hotspots/points; listed in location_reliability_unmapped_records.csv (no pseudo coordinates, never 0,0)"),
            ("count", len(unmapped_rows)), ("by_site", dict(Counter(r["site_id"] for r in unmapped_rows))),
            ("file", "data/spatial/layers/location_reliability_unmapped_records.csv"),
        ])),
        ("zero_coordinate_rule", "empty coordinates stay empty; never filled with 0; unlocated sites excluded from GeoJSON"),
    ])

    # ==================================================================
    # 7. Resources & manifest
    # ==================================================================
    print("\n== manifest ==")
    version_res = RELEASE

    def res_thematic(layer_id, rid, rel_path, url, nbytes, sha, processing_, type_, units, legend,
                     parameters_, bounds_, crs_, limitations_, extra=None):
        return make_resource(rid, "thematic_layer", rel_path, url, nbytes, sha, SOURCE_DERIVED, processing_,
                             layer_id=layer_id, type_=type_, units=units, legend=legend,
                             parameters=parameters_, bounds=bounds_, crs=crs_, limitations=limitations_, extra=extra)

    def res_data(layer_id, rid, rel_path, nbytes, sha, processing_, type_, units, bounds_, crs_,
                 limitations_=None, extra=None):
        return make_resource(rid, "data", rel_path, None, nbytes, sha, SOURCE_DERIVED, processing_,
                             layer_id=layer_id, type_=type_, units=units, bounds=bounds_, crs=crs_,
                             limitations=limitations_, extra=extra)

    resources = []

    # --- elevation
    elev_tif_bytes = elev_raster_path.stat().st_size
    elev_tif_sha = sha256_file(elev_raster_path)
    elev_limitations = ("Copernicus GLO-30 DSM（含植被/建筑表面）经 D10-B 双线性重采样；垂直基准 EGM2008；"
                        "固定阈值 200/400/600/800/1000/1200/1400/1500 m 分层着色；网页瓦片 mode 重采样，边缘像元取众数；"
                        "仅用于地形展示，不代表碑刻实测海拔。")
    elev_params = OrderedDict([
        ("interval_scheme", "fixed_breaks"), ("breaks_m", ELEV_BREAKS),
        ("class_count", len(ELEV_BREAKS) + 1), ("nodata_value", ND_CLASS),
        ("resample", "mode"), ("tile_zoom_range", [MINZOOM, MAXZOOM]), ("tile_count", len(elev_tiles)),
        ("dem_source", "assets/terrain/taishan_dem_30m_wgs84.tif"), ("dem_crs", "EPSG:4326"),
        ("vertical_datum", VERTICAL_DATUM), ("actual_min_m", round(elev_min, 3)),
        ("actual_max_m", round(elev_max, 3)), ("valid_pixels", elev_valid_total),
        ("raster_path", "data/spatial/layers/elevation/elevation_bands_4326.tif"),
    ])
    resources.append(res_thematic(
        "elevation", "d11b-elevation-tiles", "data/spatial/layers/elevation",
        "data/spatial/layers/elevation/{z}/{x}/{y}.png", elev_tiles_bytes, elev_tiles_digest,
        "D11-B elevation bands (classes 1-9, nodata 255) warped mode to EPSG:3857 256x256 RGBA PNG, z11-z14, %d tiles; alpha=0 nodata." % len(elev_tiles),
        "raster_classes", "m", elev_legend, elev_params, BOUNDS, "EPSG:3857", elev_limitations,
        extra=OrderedDict([("tiles", elev_tiles),
                           ("tiles_digest_method", "sha256 over sorted '%d/%d/%d.png <sha256> <bytes>\\n'"),
                           ("minzoom", MINZOOM), ("maxzoom", MAXZOOM), ("tile_size", TILE_SIZE),
                           ("tile_scheme", TILE_SCHEME)])))
    resources.append(res_data(
        "elevation", "d11b-elevation-bands-raster", "data/spatial/layers/elevation/elevation_bands_4326.tif",
        elev_tif_bytes, elev_tif_sha,
        "D11-B fixed elevation bands on D10-B Float32 DEM: class 1..9, nodata=255, Byte GTiff, EPSG:4326 361x433, color table.",
        "raster_classes_geotiff", "m", BOUNDS, "EPSG:4326", elev_limitations,
        extra=OrderedDict([("width", w), ("height", h), ("dtype", "Byte"), ("nodata", ND_CLASS),
                           ("resolution", 30), ("resolution_unit", "m"), ("vertical_datum", VERTICAL_DATUM),
                           ("legend", elev_legend), ("parameters", elev_params),
                           ("encoding", "Byte GeoTIFF class 1..9, nodata=255; class = 1 + count(breaks <= height_m)")])))

    # --- slope
    slope_deg_bytes = slope_degrees_path.stat().st_size
    slope_deg_sha = sha256_file(slope_degrees_path)
    slope_cls_bytes = slope_classes_path.stat().st_size
    slope_cls_sha = sha256_file(slope_classes_path)
    slope_limitations = ("坡度由 30 m Copernicus GLO-30 DSM（D10-B UTM50N 副本）用 Horn(1981) 3×3 邻域计算，单位度；"
                         "8 邻域任一为 NoData 则不计算（保留 NoData，不填 0 或伪值）；DSM 含植被/建筑，坡度会偏大；"
                         "30 m 网格会平滑陡崖，局部微地形坡度需更高分辨率数据。")
    slope_params = OrderedDict([
        ("method", "Horn (1981) 3x3 finite difference"),
        ("formula", "slope = degrees(atan(sqrt(dzdx^2 + dzdy^2))); dzdx=((zNE+2zE+zSE)-(zNW+2zW+zSW))/(8*30); dzdy=((zSW+2zS+zSE)-(zNW+2zN+zNE))/(8*30)"),
        ("dem_source", "assets/terrain/taishan_dem_30m_utm50n.tif"), ("dem_crs", "EPSG:32650"),
        ("grid_resolution_m", UTM_RES), ("units", "degree"),
        ("breaks_deg", SLOPE_BREAKS), ("class_count", len(SLOPE_BREAKS) + 1), ("nodata_value", ND_CLASS),
        ("float_nodata", NODATA_TERRAIN), ("resample", "mode"),
        ("valid_pixels", slope_valid_total), ("nodata_pixels", slope_nodata_total),
        ("statistics_deg", slope_stats), ("class_pixel_counts", OrderedDict((str(k), v) for k, v in slope_counts.items())),
        ("raster_degrees_path", "data/spatial/layers/slope/slope_degrees_utm50n.tif"),
        ("raster_classes_path", "data/spatial/layers/slope/slope_classes_utm50n.tif"),
    ])
    resources.append(res_thematic(
        "slope", "d11b-slope-tiles", "data/spatial/layers/slope",
        "data/spatial/layers/slope/{z}/{x}/{y}.png", slope_tiles_bytes, slope_tiles_digest,
        "D11-B slope classes (1-8, nodata 255) warped mode to EPSG:3857 256x256 RGBA PNG, z11-z14, %d tiles; alpha=0 nodata." % len(slope_tiles),
        "raster_classes", "degree", slope_legend, slope_params, BOUNDS, "EPSG:3857", slope_limitations,
        extra=OrderedDict([("tiles", slope_tiles),
                           ("tiles_digest_method", "sha256 over sorted '%d/%d/%d.png <sha256> <bytes>\\n'"),
                           ("minzoom", MINZOOM), ("maxzoom", MAXZOOM), ("tile_size", TILE_SIZE),
                           ("tile_scheme", TILE_SCHEME)])))
    resources.append(res_data(
        "slope", "d11b-slope-degrees-raster", "data/spatial/layers/slope/slope_degrees_utm50n.tif",
        slope_deg_bytes, slope_deg_sha,
        "D11-B Horn slope in degrees (Float32, nodata -9999), 30 m, UTM50N; all 8 neighbours required valid.",
        "raster_continuous_geotiff", "degree", bounds_utm, "EPSG:32650", slope_limitations,
        extra=OrderedDict([("width", uw), ("height", uh), ("dtype", "Float32"), ("nodata", NODATA_TERRAIN),
                           ("resolution", UTM_RES), ("resolution_unit", "m"), ("vertical_datum", VERTICAL_DATUM),
                           ("parameters", slope_params), ("statistics_deg", slope_stats),
                           ("encoding", "Float32 GeoTIFF, slope in degrees [0,90], nodata=-9999")])))
    slope_cls_legend = [OrderedDict([
        ("class", i + 1), ("label", SLOPE_LABELS[i]),
        ("range_min_deg", None if i == 0 else SLOPE_BREAKS[i - 1]),
        ("range_max_deg", None if i == len(SLOPE_LABELS) - 1 else SLOPE_BREAKS[i]),
        ("color", SLOPE_COLORS[i]), ("rgb", hex_to_rgb(SLOPE_COLORS[i])),
        ("pixel_count", slope_counts[i + 1]),
        ("fraction", round(slope_counts[i + 1] / float(slope_valid_total), 4)),
    ]) for i in range(len(SLOPE_LABELS))]
    resources.append(res_data(
        "slope", "d11b-slope-classes-raster", "data/spatial/layers/slope/slope_classes_utm50n.tif",
        slope_cls_bytes, slope_cls_sha,
        "D11-B slope classes (8 classes, Byte, nodata 255), 30 m, UTM50N, color table.",
        "raster_classes_geotiff", "degree", bounds_utm, "EPSG:32650", slope_limitations,
        extra=OrderedDict([("width", uw), ("height", uh), ("dtype", "Byte"), ("nodata", ND_CLASS),
                           ("resolution", UTM_RES), ("resolution_unit", "m"), ("vertical_datum", VERTICAL_DATUM),
                           ("legend", slope_cls_legend), ("parameters", slope_params),
                           ("encoding", "Byte GeoTIFF class 1..8, nodata=255; class = 1 + count(breaks_deg <= slope_deg)")])))

    # --- contours
    contours_bytes = contours_path.stat().st_size
    contours_sha = sha256_file(contours_path)
    contours_limitations = ("等高线由 30 m DEM 经 GDAL ContourGenerate 生成并保留 10 m 容差简化（UTM50N 米制平面），"
                            "转 EPSG:4326 后坐标取 6 位小数；DEM 为 DSM 且 30 m 分辨率，等高线为地形示意，不能替代实测地形图；"
                            "NoData 区域不生成等高线。")
    contours_params = OrderedDict([
        ("interval_m", CONTOUR_INTERVAL_M), ("index_interval_m", CONTOUR_INDEX_INTERVAL_M),
        ("simplify_tolerance_m", CONTOUR_SIMPLIFY_M), ("simplify_crs", "EPSG:32650"),
        ("generator", "gdal.ContourGenerate (UTM50N 30 m DEM)"), ("dem_source", "assets/terrain/taishan_dem_30m_utm50n.tif"),
        ("elevation_min_m", contour_levels[0]), ("elevation_max_m", contour_levels[-1]),
        ("level_count", len(contour_levels)), ("feature_count", len(contour_features)),
        ("index_feature_count", n_index), ("intermediate_feature_count", n_inter),
        ("vertex_count", total_verts), ("fields", ["contour_id", "elevation_m", "kind", "is_index"]),
        ("raw_feature_count", raw_features), ("raw_vertex_count", raw_points),
        ("coordinate_order", "[longitude, latitude]"), ("coordinate_decimals", 6),
    ])
    contour_legend = [
        OrderedDict([("key", "index"), ("label", "计曲线（每 100 m）"), ("color", "#fff3dc"),
                     ("opacity", 0.95), ("line_width_px", 2.0), ("feature_count", n_index)]),
        OrderedDict([("key", "intermediate"), ("label", "首曲线（每 25 m）"), ("color", "#f1d9b5"),
                     ("opacity", 0.55), ("line_width_px", 1.0), ("feature_count", n_inter)]),
    ]
    resources.append(res_thematic(
        "contours", "d11b-contours-geojson", "data/spatial/layers/contours.geojson", None,
        contours_bytes, contours_sha,
        "D11-B contours: ContourGenerate(25 m, base 0, index every 100 m) on UTM50N 30 m DEM, shapely simplify 10 m, EPSG:32650->EPSG:4326, 6 decimals, compact GeoJSON.",
        "vector_lines", "m", contour_legend, contours_params, BOUNDS, "EPSG:4326", contours_limitations,
        extra=OrderedDict([("minzoom", MINZOOM), ("maxzoom", MAXZOOM),
                           ("geometry_type", "LineString"), ("feature_count", len(contour_features))])))

    # --- hotspots
    hs_bytes = hs_path.stat().st_size
    hs_sha = sha256_file(hs_path)
    resources.append(res_thematic(
        "hotspots", "d11b-hotspots-geojson", "data/spatial/layers/hotspots.geojson", None,
        hs_bytes, hs_sha,
        "D11-B hotspots: central stone-mapped records grouped by exact site coordinate; 46 groups, counts and class per group.",
        "vector_points_aggregated", "records", hs_legend, hs_params, BOUNDS, "EPSG:4326", hs_limitations,
        extra=OrderedDict([("geometry_type", "Point"), ("feature_count", len(hotspot_features)),
                           ("totals", totals)])))
    resources.append(res_data(
        "hotspots", "d11b-hotspot-sites-csv", "data/spatial/layers/hotspot_sites.csv",
        hs_sites_path.stat().st_size, sha256_file(hs_sites_path),
        "D11-B hotspot site detail table: 63 sites with stone records mapped to 46 hotspots, with per-site counts and primary flag.",
        "table_csv", "records", BOUNDS, "EPSG:4326", hs_limitations,
        extra=OrderedDict([("rows", len(hotspot_site_rows)), ("encoding", "UTF-8 with BOM")])))
    resources.append(res_data(
        "hotspots", "d11b-hotspot-summary-json", "data/spatial/layers/hotspot_summary.json",
        hs_summary_path.stat().st_size, sha256_file(hs_summary_path),
        "D11-B hotspot summary and reconciliation with D10-B location_links.csv and sites.csv.",
        "summary_json", "records", BOUNDS, "EPSG:4326", hs_limitations,
        extra=OrderedDict([("totals", totals)])))

    # --- viewshed
    for rsrc in viewshed_resources:
        resources.append(rsrc)
    resources.append(res_data(
        "viewshed", "d11b-viewshed-parameters-csv", "data/spatial/viewshed_parameters.csv",
        vs_csv_bytes, vs_csv_sha,
        "D11-B viewshed parameter table: 5 viewpoints, observer/target height 1.7 m, radius 5000 m, 15 m ray step, k=0.13, cell counts and areas.",
        "table_csv", "mixed (m, degree, count, km2)", BOUNDS, "EPSG:4326",
        "参数与统计逐视点记录；未分析像元（范围外/DEM NoData）单列，不计入不可见；可见比例以 analyzed_cells 为分母。",
        extra=OrderedDict([("rows", len(viewshed_rows)), ("encoding", "UTF-8 with BOM")])))

    # --- reliability
    rel_bytes = rel_path.stat().st_size
    rel_sha = sha256_file(rel_path)
    rel_params = OrderedDict([
        ("symbol_rule", "coord_grade B -> B_solid (teal solid circle); coord_grade C -> C_hollow (amber hollow ring); no other grades among positioned sites"),
        ("radius_px", 5), ("symbol_counts", OrderedDict([("B_solid", sym_counts["B_solid"]), ("C_hollow", sym_counts["C_hollow"])])),
        ("positioned_sites", len(rel_features)), ("total_sites", len(sites_rows)),
        ("unlocated_sites", len(unlocated_rows)), ("unmapped_central_records", len(unmapped_rows)),
        ("missing_rules", missing_rules), ("fields", ["site_id", "name", "coord_grade", "coord_quality",
                                                      "coord_accuracy_m", "proxy_point", "map_eligible",
                                                      "elevation_m", "reliable_for_elevation",
                                                      "reliability_class", "symbol", "color", "stroke_color",
                                                      "fill_opacity", "radius_px", "stroke_width_px"]),
    ])
    rel_limitations = ("B/C 为 D10 坐标等级：B=可靠定位点（OSM 节点/建筑中心/明确参照点），C=近似/示意定位点（邻近点、父级代理、范围中心）；"
                       "符号为站点参照点位置精度表达，不代表碑刻本体实测精度；"
                       "无坐标站点（D 级 5 站）与未落图中路记录（22 条）不落图，分别列入 CSV 清单；空坐标绝不填 0。")
    reliability_legend = OrderedDict([
        ("classes", rel_legend),
        ("missing_sites", OrderedDict([
            ("label", "无坐标 · 不落图"), ("symbol", "not_plotted"), ("color", None),
            ("count", len(unlocated_rows)), ("site_ids", [r["site_id"] for r in unlocated_rows]),
            ("rule", "sites with empty lon/lat are excluded from the map layer and listed in location_reliability_unlocated.csv"),
        ])),
        ("unmapped_records", OrderedDict([
            ("label", "未落图中路记录（map_eligible=false）"), ("symbol", "not_plotted"), ("color", None),
            ("count", len(unmapped_rows)), ("rule", "listed in location_reliability_unmapped_records.csv; never given pseudo coordinates"),
        ])),
    ])
    resources.append(res_thematic(
        "location_reliability", "d11b-reliability-geojson", "data/spatial/layers/location_reliability.geojson", None,
        rel_bytes, rel_sha,
        "D11-B location reliability points: 111 positioned sites with coord_grade B/C symbol classification (B_solid 68, C_hollow 43); no unlocated sites.",
        "vector_points_symbolized", "category", reliability_legend, rel_params, BOUNDS, "EPSG:4326", rel_limitations,
        extra=OrderedDict([("geometry_type", "Point"), ("feature_count", len(rel_features)),
                           ("symbol_counts", dict(sym_counts))])))
    resources.append(res_data(
        "location_reliability", "d11b-reliability-unlocated-csv", "data/spatial/layers/location_reliability_unlocated.csv",
        unloc_path.stat().st_size, sha256_file(unloc_path),
        "D11-B unlocated sites list: 5 sites with no coordinate (never plotted, missing_rule=no_coordinate_not_plotted).",
        "table_csv", "category", BOUNDS, "EPSG:4326", rel_limitations,
        extra=OrderedDict([("rows", len(unlocated_rows)), ("encoding", "UTF-8 with BOM")])))
    resources.append(res_data(
        "location_reliability", "d11b-reliability-unmapped-records-csv", "data/spatial/layers/location_reliability_unmapped_records.csv",
        unmapped_path.stat().st_size, sha256_file(unmapped_path),
        "D11-B unmapped central-route records list: 22 records with map_eligible=false (G013 18, G044 3, G086 1).",
        "table_csv", "records", BOUNDS, "EPSG:4326", rel_limitations,
        extra=OrderedDict([("rows", len(unmapped_rows)), ("encoding", "UTF-8 with BOM")])))

    # --- layers array (six tasks B03-B08)
    def layer_common(layer_id, task_code, title, type_, units, legend, parameters_, crs_, limitations_,
                     resource_ids, capabilities, style_hints, extra=None):
        e = OrderedDict([
            ("layer_id", layer_id), ("task_code", task_code), ("title", title), ("type", type_),
            ("units", units), ("crs", crs_), ("bounds", BOUNDS), ("legend", legend),
            ("parameters", parameters_), ("capabilities", capabilities), ("style_hints", style_hints),
            ("resource_ids", resource_ids), ("limitations", limitations_),
        ])
        if extra:
            e.update(extra)
        return e

    layer_b03 = layer_common(
        "elevation", "B03", "高程分层着色", "raster_classes", "m", elev_legend, elev_params, "EPSG:3857",
        elev_limitations, ["d11b-elevation-tiles", "d11b-elevation-bands-raster"],
        OrderedDict([("toggle", True), ("opacity", True), ("default_visible", False), ("tile_url_template", "data/spatial/layers/elevation/{z}/{x}/{y}.png"),
                     ("minzoom", MINZOOM), ("maxzoom", MAXZOOM), ("tile_size", TILE_SIZE), ("tile_count", len(elev_tiles)),
                     ("tiles_bytes", elev_tiles_bytes), ("tiles_sha256", elev_tiles_digest),
                     ("raster_url", "data/spatial/layers/elevation/elevation_bands_4326.tif")]),
        OrderedDict([("render_mode", "raster"), ("default_opacity", 0.88), ("minzoom", MINZOOM), ("maxzoom", MAXZOOM),
                     ("nodata_alpha", 0), ("resampling", "mode at build; web map nearest/linear keeps class colors")]),
        OrderedDict([("raster", OrderedDict([("path", "data/spatial/layers/elevation/elevation_bands_4326.tif"),
                                             ("width", w), ("height", h), ("dtype", "Byte"), ("nodata", ND_CLASS),
                                             ("crs", "EPSG:4326"), ("geotransform", [round(float(x), 12) for x in wgs_gt])])),
                     ("tiles", OrderedDict([("z11", 4), ("z12", 9), ("z13", 20), ("z14", 48)]))]))

    layer_b04 = layer_common(
        "slope", "B04", "地形坡度可视化", "raster_classes", "degree", slope_legend, slope_params, "EPSG:3857",
        slope_limitations, ["d11b-slope-tiles", "d11b-slope-degrees-raster", "d11b-slope-classes-raster"],
        OrderedDict([("toggle", True), ("opacity", True), ("default_visible", False), ("tile_url_template", "data/spatial/layers/slope/{z}/{x}/{y}.png"),
                     ("minzoom", MINZOOM), ("maxzoom", MAXZOOM), ("tile_size", TILE_SIZE), ("tile_count", len(slope_tiles)),
                     ("tiles_bytes", slope_tiles_bytes), ("tiles_sha256", slope_tiles_digest),
                     ("raster_url", "data/spatial/layers/slope/slope_classes_utm50n.tif"),
                     ("degrees_raster_url", "data/spatial/layers/slope/slope_degrees_utm50n.tif")]),
        OrderedDict([("render_mode", "raster"), ("default_opacity", 0.85), ("minzoom", MINZOOM), ("maxzoom", MAXZOOM),
                     ("nodata_alpha", 0), ("resampling", "mode at build")]),
        OrderedDict([("raster_degrees", OrderedDict([("path", "data/spatial/layers/slope/slope_degrees_utm50n.tif"),
                                                     ("width", uw), ("height", uh), ("dtype", "Float32"), ("nodata", NODATA_TERRAIN),
                                                     ("crs", "EPSG:32650"), ("geotransform", [round(float(x), 6) for x in utm_gt])])),
                     ("raster_classes", OrderedDict([("path", "data/spatial/layers/slope/slope_classes_utm50n.tif"),
                                                     ("width", uw), ("height", uh), ("dtype", "Byte"), ("nodata", ND_CLASS),
                                                     ("crs", "EPSG:32650")]))]))

    layer_b05 = layer_common(
        "contours", "B05", "等高线图层", "vector_lines", "m", contour_legend, contours_params, "EPSG:4326",
        contours_limitations, ["d11b-contours-geojson"],
        OrderedDict([("toggle", True), ("opacity", True), ("default_visible", False),
                     ("data_url", "data/spatial/layers/contours.geojson"), ("feature_count", len(contour_features)),
                     ("file_bytes", contours_bytes), ("file_sha256", contours_sha),
                     ("index_filter", ["==", ["get", "is_index"], True])]),
        OrderedDict([("render_mode", "line"), ("index_line_color", "#fff3dc"), ("index_line_width", 2.0), ("index_line_opacity", 0.95),
                     ("intermediate_line_color", "#f1d9b5"), ("intermediate_line_width", 1.0),
                     ("intermediate_line_opacity", 0.55), ("default_opacity", 1.0)]))

    layer_b06 = layer_common(
        "hotspots", "B06", "碑刻聚合与文化热点地图", "vector_points_aggregated", "records", hs_legend, hs_params, "EPSG:4326",
        hs_limitations, ["d11b-hotspots-geojson", "d11b-hotspot-sites-csv", "d11b-hotspot-summary-json"],
        OrderedDict([("toggle", True), ("opacity", True), ("default_visible", False),
                     ("data_url", "data/spatial/layers/hotspots.geojson"), ("summary_url", "data/spatial/layers/hotspot_summary.json"),
                     ("sites_csv_url", "data/spatial/layers/hotspot_sites.csv"),
                     ("feature_count", len(hotspot_features)), ("site_rows", len(hotspot_site_rows)),
                     ("count_field", "stone_mapped_records"), ("click_property", "hotspot_id"),
                     ("totals", totals)]),
        OrderedDict([("render_mode", "circle"), ("radius_scale", "interpolate(size by stone_mapped_records, 1->5px, 123->22px)"),
                     ("radius_min_px", 5), ("radius_max_px", 22),
                     ("color_scale", [["class 5", "#dc2626"], ["class 4", "#f97316"], ["class 3", "#f59e0b"], ["class 2", "#fbbf24"], ["class 1", "#fde68a"]]),
                     ("circle_stroke_color", "#0f172a"), ("circle_stroke_width", 1.2), ("circle_opacity", 0.9),
                     ("halo_on_select", "#ffffff"), ("default_opacity", 1.0)]))

    b07 = layer_common(
        "viewshed", "B07", "地形可视域分析", "raster_classes", "class (visible/invisible/not_analyzed)",
        [OrderedDict([("class", 1), ("key", "visible"), ("label", "可见"), ("color", VIEWSHED_VISIBLE_HEX), ("alpha", 255)]),
         OrderedDict([("class", 0), ("key", "invisible"), ("label", "不可见"), ("color", VIEWSHED_INVISIBLE_HEX), ("alpha", 150)]),
         OrderedDict([("class", 255), ("key", "not_analyzed"), ("label", "未分析/范围外"), ("color", None), ("alpha", 0)])],
        OrderedDict([("radius_m", VIEWSHED_RADIUS_M), ("observer_height_m", VIEWSHED_OBSERVER_H_M),
                     ("target_height_m", VIEWSHED_TARGET_H_M), ("ray_step_m", VIEWSHED_RAY_STEP_M),
                     ("refraction_k", VIEWSHED_REFRACTION_K), ("earth_radius_m", VIEWSHED_EARTH_RADIUS_M),
                     ("grid_resolution_m", UTM_RES), ("dem_crs", "EPSG:32650"), ("active_rule", "one viewpoint layer visible at a time (radio)"),
                     ("parameters_csv", "data/spatial/viewshed_parameters.csv"),
                     ("viewpoint_ids", [e["viewpoint_id"] for e in viewshed_entries]),
                     ("variant_layer_ids", [e["layer_id"] for e in viewshed_entries])]),
        "EPSG:3857",
        "30 m DEM 径向视线分析；不含植被/建筑遮挡；可见比例为相对 5000 m 半径内有效像元；仅用于地形通视示意，不替代现场勘测。",
        [r["resource_id"] for r in viewshed_resources] + ["d11b-viewshed-parameters-csv"],
        OrderedDict([("toggle", True), ("opacity", True), ("default_visible", False), ("radio_group", "viewshed"),
                     ("default_viewpoint", "S018"), ("parameters_csv", "data/spatial/viewshed_parameters.csv")]),
        OrderedDict([("render_mode", "raster"), ("default_opacity", 0.62), ("visible_color", VIEWSHED_VISIBLE_HEX),
                     ("invisible_color", VIEWSHED_INVISIBLE_HEX), ("invisible_alpha", 150),
                     ("not_analyzed_alpha", 0), ("minzoom", MINZOOM), ("maxzoom", MAXZOOM)]),
        OrderedDict([("variants", [OrderedDict([
            ("layer_id", e["layer_id"]), ("viewpoint_id", e["viewpoint_id"]), ("site_id", e["site_id"]),
            ("site_name", e["site_name"]), ("lon", e["lon"]), ("lat", e["lat"]),
            ("tile_url_template", e["tile_url_template"]), ("raster_path", e["raster_path"]),
            ("visible_cells", e["visible_cells"]), ("analyzed_cells", e["analyzed_cells"]),
            ("visible_fraction_of_analyzed", e["visible_fraction_of_analyzed"]),
            ("visible_area_km2", e["visible_area_km2"]),
        ]) for e in viewshed_entries])]))

    layer_b08 = layer_common(
        "location_reliability", "B08", "定位可靠性可视化", "vector_points_symbolized", "category",
        reliability_legend, rel_params, "EPSG:4326", rel_limitations,
        ["d11b-reliability-geojson", "d11b-reliability-unlocated-csv", "d11b-reliability-unmapped-records-csv"],
        OrderedDict([("toggle", True), ("opacity", True), ("default_visible", False),
                     ("data_url", "data/spatial/layers/location_reliability.geojson"),
                     ("unlocated_csv_url", "data/spatial/layers/location_reliability_unlocated.csv"),
                     ("unmapped_records_csv_url", "data/spatial/layers/location_reliability_unmapped_records.csv"),
                     ("feature_count", len(rel_features)), ("symbol_field", "reliability_class"),
                     ("symbol_counts", OrderedDict([("B_solid", sym_counts["B_solid"]), ("C_hollow", sym_counts["C_hollow"])])),
                     ("missing_count", len(unlocated_rows)), ("unmapped_record_count", len(unmapped_rows))]),
        OrderedDict([("render_mode", "circle"), ("b_solid", OrderedDict([("color", "#2dd4bf"), ("stroke_color", "#0f766e"),
                                                                           ("fill_opacity", 1.0), ("radius_px", 5), ("stroke_width_px", 1.5)])),
                     ("c_hollow", OrderedDict([("color", "#fbbf24"), ("stroke_color", "#fbbf24"),
                                               ("fill_opacity", 0.12), ("radius_px", 5), ("stroke_width_px", 2)]))]),
        OrderedDict([("symbols", reliability_legend), ("missing_rules", missing_rules)]))

    layers = [layer_b03, layer_b04, layer_b05, layer_b06, b07, layer_b08]

    # --- tile summary / file counts
    all_tile_lists = [("elevation", elev_tiles), ("slope", slope_tiles)] + \
                     [("viewshed/%s" % e["viewpoint_id"], e["tiles"]) for e in viewshed_entries]
    total_tiles = sum(len(t) for _, t in all_tile_lists)
    total_tile_bytes = sum(t["bytes"] for _, tl in all_tile_lists for t in tl)

    bounds_3857_calc = [to_3857(LON0, LAT0)[0], to_3857(LON0, LAT0)[1], to_3857(LON1, LAT1)[0], to_3857(LON1, LAT1)[1]]
    bounds_3857_calc = [round(bounds_3857_calc[0], 3), round(bounds_3857_calc[1], 3),
                        round(bounds_3857_calc[2], 3), round(bounds_3857_calc[3], 3)]

    # validation summary
    validation = OrderedDict([
        ("build_checks", OrderedDict([("total", len(checks)),
                                      ("passed", sum(1 for c in checks if c["status"] == "PASS")),
                                      ("failed", sum(1 for c in checks if c["status"] == "FAIL"))])),
        ("coordinate_order", OrderedDict([("rule", "GeoJSON coordinates are [longitude, latitude] in EPSG:4326"),
                                          ("contour_vertices_in_study_area", c_lon_ok and c_lat_ok and c_order_ok),
                                          ("hotspots_inside_study_area", all(LON0 <= f["geometry"]["coordinates"][0] <= LON1 and LAT0 <= f["geometry"]["coordinates"][1] <= LAT1 for f in hotspot_features)),
                                          ("reliability_inside_study_area", all(LON0 <= f["geometry"]["coordinates"][0] <= LON1 and LAT0 <= f["geometry"]["coordinates"][1] <= LAT1 for f in rel_features))])),
        ("nodata_rules", OrderedDict([
            ("raster_nodata_class", ND_CLASS), ("float_nodata", NODATA_TERRAIN),
            ("tile_nodata", "alpha=0, RGB=(0,0,0)"),
            ("viewshed_not_analyzed", "cell=255 in Byte raster; alpha=0 in tiles; never counted as invisible"),
            ("slope_invalid", "cells with any invalid 8-neighbour stay NoData (never 0)"),
        ])),
        ("hotspot_reconciliation", hs_summary["reconciliation"]),
        ("viewshed_site_fit", None),
    ])

    manifest = OrderedDict([
        ("version", RELEASE), ("release", RELEASE_ID), ("date", RELEASE_DATE),
        ("owner", OWNER), ("package", PACKAGE),
        ("name", "泰山中路空间专题图层包（D11-B）"),
        ("stage", "D11"), ("contract_version", CONTRACT_VERSION),
        ("study_area", OrderedDict([
            ("name", "泰山中路研究区（与 D8/D10 一致）"),
            ("bounds_wgs84", BOUNDS), ("bounds_order", "west,south,east,north"),
            ("bounds_epsg3857", bounds_3857 if bounds_3857 else bounds_3857_calc),
            ("bounds_utm50n", bounds_utm if bounds_utm else [utm_gt[0], utm_gt[3] + utm_gt[5] * uh, utm_gt[0] + utm_gt[1] * uw, utm_gt[3]]),
        ])),
        ("crs", "EPSG:4326"), ("coordinate_order", "[longitude, latitude]"),
        ("vertical_datum", VERTICAL_DATUM),
        ("tile_scheme", OrderedDict([
            ("scheme", "XYZ / Web Mercator (EPSG:3857), y north-down; standard slippy map"),
            ("tile_size", TILE_SIZE), ("minzoom", MINZOOM), ("maxzoom", MAXZOOM), ("bounds", BOUNDS),
            ("format", "RGBA PNG 8-bit, filter 0, alpha=0 nodata RGB=0"),
            ("resampling", OrderedDict([("elevation", "mode"), ("slope", "mode"), ("viewshed", "near")])),
            ("tile_count_total", total_tiles), ("tile_bytes_total", total_tile_bytes),
        ])),
        ("layer_order", [l["layer_id"] for l in layers]),
        ("default_layer_state", OrderedDict([("elevation", False), ("slope", False), ("contours", False),
                                             ("hotspots", False), ("viewshed", False), ("location_reliability", False),
                                             ("viewshed_viewpoint", "S018")])),
        ("basemap", OrderedDict([("mode", "none"), ("background_color", "#0e1621"), ("note", "图层可离线独立叠加；底图由宿主提供")])),
        ("layers", layers),
        ("resources", resources),
        ("viewshed", OrderedDict([
            ("parameters_csv", "data/spatial/viewshed_parameters.csv"),
            ("parameters_csv_sha256", vs_csv_sha), ("parameters_csv_bytes", vs_csv_bytes),
            ("viewpoints", [OrderedDict([("viewpoint_id", e["viewpoint_id"]), ("layer_id", e["layer_id"]),
                                         ("site_name", e["site_name"]), ("visible_cells", e["visible_cells"]),
                                         ("analyzed_cells", e["analyzed_cells"]),
                                         ("visible_fraction_of_analyzed", e["visible_fraction_of_analyzed"])]) for e in viewshed_entries]),
            ("tile_count", vs_tile_count), ("tiles_bytes", vs_tile_bytes),
            ("raster_count", len(viewshed_entries)),
        ])),
        ("hotspots", OrderedDict([
            ("geojson", "data/spatial/layers/hotspots.geojson"),
            ("summary_json", "data/spatial/layers/hotspot_summary.json"),
            ("sites_csv", "data/spatial/layers/hotspot_sites.csv"),
            ("totals", totals),
        ])),
        ("reliability", OrderedDict([
            ("geojson", "data/spatial/layers/location_reliability.geojson"),
            ("unlocated_csv", "data/spatial/layers/location_reliability_unlocated.csv"),
            ("unmapped_records_csv", "data/spatial/layers/location_reliability_unmapped_records.csv"),
            ("symbol_counts", OrderedDict([("B_solid", sym_counts["B_solid"]), ("C_hollow", sym_counts["C_hollow"])])),
            ("unlocated_sites", len(unlocated_rows)), ("unmapped_central_records", len(unmapped_rows)),
        ])),
        ("inputs", input_records),
        ("processing", OrderedDict([
            ("date", RELEASE_DATE), ("owner", OWNER),
            ("software", OrderedDict([("gdal", gdal.__version__), ("numpy", np.__version__), ("python", sys.version.split()[0])])),
            ("steps", [
                "1. 校验 D10 输入 SHA-256 与字节数（6 项）",
                "2. B03 高程分层：D10 WGS84 Float32 DEM 按固定阈值 200/400/.../1500 m 映射 1–9 类（Byte，nodata 255），mode 重采样输出 z11–z14 RGBA 瓦片",
                "3. B04 坡度：D10 UTM50N 30 m DEM Horn(1981) 3×3 计算坡度（度，Float32 nodata -9999）并分 8 级（0–5°…≥40°），mode 重采样输出瓦片",
                "4. B05 等高线：UTM50N DEM gdal.ContourGenerate（25 m 等高距、每 100 m 计曲线），10 m 容差简化，转 EPSG:4326 取 6 位小数输出 GeoJSON LineString",
                "5. B07 可视域：5 个视点（S018/G046/S014/S010/S001），眼高与目标高各 1.7 m，半径 5000 m，15 m 射线步长双线性采样，地球曲率+折射 k=0.13，Byte 栅格 1/0/255 + near 重采样瓦片",
                "6. B06 热点：中路 913 条中 stone_map_eligible=true 的 890 条按站点参照坐标合并为 46 组，统计记录数/唯一对象/题刻号/可靠高程，分 5 级",
                "7. B08 定位可靠性：111 个有坐标站点按 coord_grade B/C 渲染实心/空心符号；无坐标 5 站与未落图中路 22 条记录分别输出 CSV 清单",
                "8. 生成 data/spatial/layers/manifest.json 并通过 resource_manifest.schema.json 校验；写入 data/spatial/viewshed_parameters.csv 与 docs/B_D11_quality.json",
            ]),
        ])),
        ("attribution", CREDIT),
        ("license", LICENSE),
        ("validation", validation),
    ])

    schema_path = find_schema_path(root)
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    schema_errors = validate_resource_schema(manifest, schema)

    # C15 manifest structure & schema
    task_codes = [l["task_code"] for l in layers]
    layer_ids = [l["layer_id"] for l in layers]
    c15_ok = (len(layers) == 6 and task_codes == ["B03", "B04", "B05", "B06", "B07", "B08"]
              and layer_ids == ["elevation", "slope", "contours", "hotspots", "viewshed", "location_reliability"]
              and len(resources) == 23 and len(schema_errors) == 0)
    add("C15", "manifest 结构与资源清单 schema", "6 图层（B03–B08）, 23 项资源, schema 0 错误",
        "图层 %d（%s）, 资源 %d, schema 错误 %d%s" % (
            len(layers), ",".join(task_codes), len(resources), len(schema_errors),
            (": " + "; ".join(schema_errors[:3])) if schema_errors else ""),
        c15_ok, "schema=%s" % schema_path.name)

    # C16 resource files bytes/sha check
    res_bad = []
    for r in resources:
        rp = out / r["relative_path"]
        if r["resource_type"] == "thematic_layer" and r["url"] and "{z}" in r["url"]:
            tiles_in = r.get("tiles") or []
            dg = hashlib.sha256()
            tb_sum = 0
            for t in sorted(tiles_in, key=lambda t: (t["z"], t["x"], t["y"])):
                tp = out / r["relative_path"] / t["tile_path"]
                if not tp.exists():
                    res_bad.append("%s missing tile %s" % (r["resource_id"], t["tile_path"]))
                    continue
                b = tp.stat().st_size
                s = sha256_file(tp)
                if b != t["bytes"] or s != t["sha256"]:
                    res_bad.append("%s tile content mismatch %s" % (r["resource_id"], t["tile_path"]))
                tb_sum += b
                dg.update(("%s %s %d\n" % (t["tile_path"], s, b)).encode("utf-8"))
            if tb_sum != r["bytes"] or dg.hexdigest() != r["sha256"]:
                res_bad.append("%s tile package digest mismatch" % r["resource_id"])
        else:
            if not rp.exists():
                res_bad.append("%s missing %s" % (r["resource_id"], r["relative_path"]))
                continue
            b = rp.stat().st_size
            s = sha256_file(rp)
            if b != r["bytes"] or s != r["sha256"]:
                res_bad.append("%s file hash mismatch" % r["resource_id"])
    add("C16", "资源文件字节数与 SHA-256 复算", "23/23 资源一致",
        "%d/%d 一致" % (len(resources) - len(set(x.split()[0] for x in res_bad)), len(resources)),
        len(res_bad) == 0, "; ".join(res_bad[:5]))

    # C17 coordinate order & study area
    vec_ok = True
    vec_stats = []
    for f in contour_features:
        for p in f["geometry"]["coordinates"]:
            if not (LON0 - 0.001 <= p[0] <= LON1 + 0.001 and LAT0 - 0.001 <= p[1] <= LAT1 + 0.001 and 117 < p[0] < 118 and 36 < p[1] < 37):
                vec_ok = False
    for f in hotspot_features + rel_features:
        x, y = f["geometry"]["coordinates"]
        if not (LON0 <= x <= LON1 and LAT0 <= y <= LAT1 and 117 < x < 118 and 36 < y < 37):
            vec_ok = False
    vec_stats.append("contours lon %.4f–%.4f lat %.4f–%.4f" % (
        min(p[0] for p in contour_coords), max(p[0] for p in contour_coords),
        min(p[1] for p in contour_coords), max(p[1] for p in contour_coords)))
    hs_xs = [f["geometry"]["coordinates"][0] for f in hotspot_features]
    hs_ys = [f["geometry"]["coordinates"][1] for f in hotspot_features]
    rel_xs = [f["geometry"]["coordinates"][0] for f in rel_features]
    rel_ys = [f["geometry"]["coordinates"][1] for f in rel_features]
    vec_stats.append("hotspots lon %.4f–%.4f lat %.4f–%.4f" % (min(hs_xs), max(hs_xs), min(hs_ys), max(hs_ys)))
    vec_stats.append("reliability lon %.4f–%.4f lat %.4f–%.4f" % (min(rel_xs), max(rel_xs), min(rel_ys), max(rel_ys)))
    add("C17", "坐标顺序 [lon, lat] 与研究区范围", "全部矢量坐标 lon∈[117.06,117.16], lat∈[36.165,36.285]（等高线容差 0.001°）",
        "; ".join(vec_stats), vec_ok, "经度≈117、纬度≈36，未发现经纬度颠倒")

    # C18 NoData rules across outputs
    slope_cls_vals = set(np.unique(slope_cls).tolist())
    elev_cls_vals = set(np.unique(cls_arr).tolist())
    c18_ok = (elev_cls_vals <= set(range(1, 10)) | {255} and slope_cls_vals <= set(range(1, 9)) | {255}
              and slope_valid_total + slope_nodata_total == uw * uh
              and elev_valid_total + int((cls_arr == ND_CLASS).sum()) == w * h
              and all(set(np.unique(gdal.Open(str(out / e["raster_path"])).ReadAsArray()).tolist()) <= {0, 1, 255}
                      for e in viewshed_entries)
              and all(e["tile_stats"]["bad_pixels"] == 0 for e in viewshed_entries)
              and elev_tile_stats["bad_pixels"] == 0 and slope_tile_stats["bad_pixels"] == 0)
    add("C18", "NoData 规则（无伪值）", "栅格仅含定义类值与 nodata=255/-9999；瓦片 alpha=0 处 RGB=0；可视域未分析=255",
        "elevation 类值 %s；slope 类值 %s；Float32 slope NoData=%d；可视域 255 单列" % (
            sorted(elev_cls_vals), sorted(slope_cls_vals), slope_nodata_total),
        c18_ok, "坡度无效像元保留 NoData（不填 0）；可视域范围外/DEM NoData=255 且瓦片透明")

    # C19 output inventory
    out_files = [p for p in layers_dir.rglob("*") if p.is_file()]
    out_bytes = sum(p.stat().st_size for p in out_files)
    gtiff_n = sum(1 for p in out_files if p.suffix.lower() == ".tif")
    png_n = sum(1 for p in out_files if p.suffix.lower() == ".png")
    c19_ok = (png_n == total_tiles and gtiff_n == 1 + 2 + 5 and len(out_files) == total_tiles + gtiff_n + 7
              and vp_csv_path.exists())
    add("C19", "输出文件清单", "瓦片 %d + GeoTIFF 8 + 数据/矢量 7（+ viewshed_parameters.csv）" % total_tiles,
        "文件 %d（PNG %d / TIF %d / 其他 %d）, 合计 %.2f MB" % (
            len(out_files), png_n, gtiff_n, len(out_files) - png_n - gtiff_n, out_bytes / 1048576.0),
        c19_ok, "data/spatial/layers 目录内文件统计（不含 manifest.json）")

    # update validation checks in manifest and write
    manifest["validation"]["build_checks"] = OrderedDict([
        ("total", len(checks)), ("passed", sum(1 for c in checks if c["status"] == "PASS")),
        ("failed", sum(1 for c in checks if c["status"] == "FAIL")),
    ])
    manifest["validation"]["schema_errors"] = schema_errors
    manifest_path = layers_dir / "manifest.json"
    write_json(manifest_path, manifest)
    man_bytes = manifest_path.stat().st_size
    man_sha = sha256_file(manifest_path)
    print("[manifest] %s %d bytes sha256 %s schema_errors=%d" % (manifest_path.name, man_bytes, man_sha, len(schema_errors)))

    # ==================================================================
    # 8. Quality report
    # ==================================================================
    outputs = OrderedDict([
        ("manifest", OrderedDict([("path", "data/spatial/layers/manifest.json"), ("bytes", man_bytes), ("sha256", man_sha)])),
        ("elevation", OrderedDict([
            ("bands_raster", OrderedDict([("path", "data/spatial/layers/elevation/elevation_bands_4326.tif"), ("bytes", elev_tif_bytes), ("sha256", elev_tif_sha)])),
            ("tiles", OrderedDict([("count", len(elev_tiles)), ("bytes", elev_tiles_bytes), ("package_sha256", elev_tiles_digest),
                                   ("template", "data/spatial/layers/elevation/{z}/{x}/{y}.png")])),
            ("class_pixel_counts", OrderedDict((str(k), v) for k, v in elev_counts.items())),
            ("valid_pixels", elev_valid_total), ("min_m", round(elev_min, 3)), ("max_m", round(elev_max, 3)),
        ])),
        ("slope", OrderedDict([
            ("degrees_raster", OrderedDict([("path", "data/spatial/layers/slope/slope_degrees_utm50n.tif"), ("bytes", slope_deg_bytes), ("sha256", slope_deg_sha)])),
            ("classes_raster", OrderedDict([("path", "data/spatial/layers/slope/slope_classes_utm50n.tif"), ("bytes", slope_cls_bytes), ("sha256", slope_cls_sha)])),
            ("tiles", OrderedDict([("count", len(slope_tiles)), ("bytes", slope_tiles_bytes), ("package_sha256", slope_tiles_digest),
                                   ("template", "data/spatial/layers/slope/{z}/{x}/{y}.png")])),
            ("statistics_deg", slope_stats),
            ("class_pixel_counts", OrderedDict((str(k), v) for k, v in slope_counts.items())),
            ("valid_pixels", slope_valid_total), ("nodata_pixels", slope_nodata_total),
            ("method", "Horn (1981) 3x3 on 30 m UTM50N DEM"),
        ])),
        ("contours", OrderedDict([
            ("path", "data/spatial/layers/contours.geojson"), ("bytes", contours_bytes), ("sha256", contours_sha),
            ("feature_count", len(contour_features)), ("index_feature_count", n_index),
            ("intermediate_feature_count", n_inter), ("vertex_count", total_verts),
            ("interval_m", CONTOUR_INTERVAL_M), ("index_interval_m", CONTOUR_INDEX_INTERVAL_M),
            ("simplify_tolerance_m", CONTOUR_SIMPLIFY_M),
            ("elevation_min_m", contour_levels[0]), ("elevation_max_m", contour_levels[-1]),
            ("level_count", len(contour_levels)),
        ])),
        ("hotspots", OrderedDict([
            ("geojson", OrderedDict([("path", "data/spatial/layers/hotspots.geojson"), ("bytes", hs_bytes), ("sha256", hs_sha)])),
            ("sites_csv", OrderedDict([("path", "data/spatial/layers/hotspot_sites.csv"), ("bytes", hs_sites_path.stat().st_size), ("sha256", sha256_file(hs_sites_path))])),
            ("summary_json", OrderedDict([("path", "data/spatial/layers/hotspot_summary.json"), ("bytes", hs_summary_path.stat().st_size), ("sha256", sha256_file(hs_summary_path))])),
            ("totals", totals), ("reconciliation", hs_summary["reconciliation"]),
            ("top10", hs_summary["top_hotspots"]),
        ])),
        ("viewshed", OrderedDict([
            ("parameters_csv", OrderedDict([("path", "data/spatial/viewshed_parameters.csv"), ("bytes", vs_csv_bytes), ("sha256", vs_csv_sha)])),
            ("viewpoints", [OrderedDict([
                ("viewpoint_id", e["viewpoint_id"]), ("layer_id", e["layer_id"]), ("site_name", e["site_name"]),
                ("lon", e["lon"]), ("lat", e["lat"]), ("dem_ground_m", e["dem_ground_m"]),
                ("visible_cells", e["visible_cells"]), ("invisible_cells", e["invisible_cells"]),
                ("not_analyzed_cells", e["not_analyzed_cells"]), ("analyzed_cells", e["analyzed_cells"]),
                ("visible_fraction_of_analyzed", e["visible_fraction_of_analyzed"]),
                ("visible_area_km2", e["visible_area_km2"]),
                ("tiles_count", e["tile_count"]), ("tiles_bytes", e["tiles_bytes"]), ("tiles_sha256", e["tiles_sha256"]),
                ("raster", OrderedDict([("path", e["raster_path"]), ("bytes", e["raster_bytes"]), ("sha256", e["raster_sha256"])])),
            ]) for e in viewshed_entries]),
            ("total_tiles", vs_tile_count), ("total_tiles_bytes", vs_tile_bytes),
        ])),
        ("reliability", OrderedDict([
            ("geojson", OrderedDict([("path", "data/spatial/layers/location_reliability.geojson"), ("bytes", rel_bytes), ("sha256", rel_sha)])),
            ("unlocated_csv", OrderedDict([("path", "data/spatial/layers/location_reliability_unlocated.csv"), ("bytes", unloc_path.stat().st_size), ("sha256", sha256_file(unloc_path))])),
            ("unmapped_records_csv", OrderedDict([("path", "data/spatial/layers/location_reliability_unmapped_records.csv"), ("bytes", unmapped_path.stat().st_size), ("sha256", sha256_file(unmapped_path))])),
            ("symbol_counts", OrderedDict([("B_solid", sym_counts["B_solid"]), ("C_hollow", sym_counts["C_hollow"])])),
            ("unlocated_sites", [r["site_id"] for r in unlocated_rows]),
            ("unmapped_central_records", len(unmapped_rows)),
            ("unmapped_by_site", dict(Counter(r["site_id"] for r in unmapped_rows))),
            ("input_site_count", len(sites_rows)),
        ])),
        ("totals", OrderedDict([
            ("tile_count", total_tiles), ("tile_bytes", total_tile_bytes),
            ("layer_files", len(out_files)), ("layer_dir_bytes", out_bytes),
            ("resource_count", len(resources)),
        ])),
    ])
    quality = OrderedDict([
        ("version", RELEASE), ("release", RELEASE_ID), ("date", RELEASE_DATE),
        ("owner", OWNER), ("package", PACKAGE), ("contract_version", CONTRACT_VERSION),
        ("inputs", input_records),
        ("outputs", outputs),
        ("checks", checks),
        ("viewshed_parameters", OrderedDict([
            ("radius_m", VIEWSHED_RADIUS_M), ("observer_height_m", VIEWSHED_OBSERVER_H_M),
            ("target_height_m", VIEWSHED_TARGET_H_M), ("ray_step_m", VIEWSHED_RAY_STEP_M),
            ("curvature_correction", "earth curvature + atmospheric refraction"),
            ("refraction_k", VIEWSHED_REFRACTION_K), ("earth_radius_m", VIEWSHED_EARTH_RADIUS_M),
            ("dem_crs", "EPSG:32650"), ("grid_resolution_m", UTM_RES), ("cell_area_m2", CELL_AREA_M2),
            ("not_analyzed_rule", "outside radius or DEM nodata -> 255"),
        ])),
        ("limitations", [
            "DEM 为 Copernicus GLO-30 DSM（30 m，EGM2008），含植被/建筑面积，不是碑刻实测海拔或地形测图。",
            "站点坐标为参照点（D10 口径），不是碑刻单体实测坐标；未套用 offset_text 偏移。",
            "热点按参照坐标完全相同的站点合并（46 组），不代表碑刻实际间距；等级为展示分级。",
            "可视域为 30 m DEM 径向视线模型（15 m 步长、双线性、k=0.13），不含植被/建筑遮挡，仅作地形通视示意。",
            "等高线由 30 m DEM 生成并简化 10 m，仅作地形示意，不能替代实测地形图。",
            "无坐标站点 5 个与未落图中路记录 22 条不落图，分别列入 CSV 清单；空坐标绝不填 0。",
        ]),
        ("build_seconds", round(time.time() - t_start, 2)),
    ])
    quality_path = out / "docs" / "B_D11_quality.json"
    write_json(quality_path, quality)
    print("[quality] %s %d bytes" % (quality_path.name, quality_path.stat().st_size))

    n_fail = sum(1 for c in checks if c["status"] != "PASS")
    print("\nSUMMARY: %d/%d build checks PASS, %d FAIL | total %.1f s | tiles %d | layers_dir %.2f MB" % (
        len(checks) - n_fail, len(checks), n_fail, time.time() - t_start,
        total_tiles, out_bytes / 1048576.0))
    if n_fail:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
