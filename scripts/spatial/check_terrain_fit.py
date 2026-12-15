# -*- coding: utf-8 -*-
"""D10-B independent terrain resource validation (QGIS Python 3.12 / GDAL / numpy).

Independently re-reads the delivered DEM GeoTIFFs, terrain-RGB PNG tiles, manifest,
site tables and browser evidence from disk; decodes the PNG tiles and re-samples
them at all 111 site coordinates to confirm the manifest numbers.

Run:
  "C:/.../QGIS .../apps/Python312/python.exe" D10_B/scripts/spatial/check_terrain_fit.py

Outputs:
  <package>/evidence/B_D10_terrain_validation.json
Exit code 0 when all checks PASS, 1 otherwise.
"""
import csv
import hashlib
import json
import math
import re
import struct
import sys
import zlib
from collections import Counter, OrderedDict
from pathlib import Path

import numpy as np
from osgeo import gdal

gdal.UseExceptions()

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass

BASE_DIR = Path(__file__).resolve().parents[2]      # D10_B
WS_DIR = BASE_DIR.parent
DATA = BASE_DIR / "data" / "spatial"
TERRAIN_DIR = BASE_DIR / "assets" / "terrain"
MANIFEST_PATH = DATA / "terrain" / "manifest.json"
EVIDENCE_CSV = BASE_DIR / "evidence" / "terrain_site_fit.csv"
BROWSER_JSON = BASE_DIR / "evidence" / "browser_prototype_check.json"
SCHEMA_PATH = WS_DIR / "Taishan_V3_D9_test" / "docs" / "contracts" / "resource_manifest.schema.json"
RAW_PATH = WS_DIR / "_cache_D8" / "terrain_raw" / "Copernicus_DSM_COG_10_N36_00_E117_00_DEM.tif"
OUT_JSON = BASE_DIR / "evidence" / "B_D10_terrain_validation.json"

BOUNDS = [117.06, 36.165, 117.16, 36.285]
TILE_SIZE = 256
MINZOOM, MAXZOOM = 11, 14
NODATA = -9999.0
TOLERANCE_SITE_M = 2.0
HEIGHT_MIN = -10000.0
HEIGHT_MAX = -10000.0 + 0xFFFFFF * 0.1


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def lon2x(lon, z):
    return (lon + 180.0) / 360.0 * (2 ** z)


def lat2y(lat, z):
    r = math.radians(lat)
    return (1.0 - math.log(math.tan(r) + 1.0 / math.cos(r)) / math.pi) / 2.0 * (2 ** z)


def decode_png_rgba(path):
    """Independent PNG reader: validates signature/chunks/CRC and returns HxWx4 uint8."""
    data = Path(path).read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("bad PNG signature: %s" % path)
    pos = 8
    idat = b""
    w = h = bd = ct = None
    seen_end = False
    while pos < len(data):
        ln = struct.unpack(">I", data[pos:pos + 4])[0]
        tag = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + ln]
        crc = struct.unpack(">I", data[pos + 8 + ln:pos + 12 + ln])[0]
        if crc != (zlib.crc32(tag + body) & 0xFFFFFFFF):
            raise ValueError("CRC mismatch in %s chunk %r" % (path, tag))
        pos += 12 + ln
        if tag == b"IHDR":
            w, h, bd, ct = struct.unpack(">IIBB", body[:10])
        elif tag == b"IDAT":
            idat += body
        elif tag == b"IEND":
            seen_end = True
            break
    if (w, h) != (TILE_SIZE, TILE_SIZE) or bd != 8 or ct != 6 or not seen_end:
        raise ValueError("unexpected PNG format %s: %sx%s bd=%s ct=%s" % (path, w, h, bd, ct))
    raw = zlib.decompress(idat)
    stride = w * 4 + 1
    if len(raw) != stride * h:
        raise ValueError("unexpected decompressed size %d" % len(raw))
    arr = np.zeros((h, w, 4), dtype=np.uint8)
    for row in range(h):
        off = row * stride
        if raw[off] != 0:
            raise ValueError("unsupported PNG filter %d at row %d in %s" % (raw[off], row, path))
        arr[row] = np.frombuffer(raw, dtype=np.uint8, count=w * 4, offset=off + 1).reshape(w, 4)
    return arr


def decode_heights(rgba):
    v = (rgba[..., 0].astype(np.float64) * 65536.0 + rgba[..., 1].astype(np.float64) * 256.0
         + rgba[..., 2].astype(np.float64))
    return HEIGHT_MIN + v * 0.1


def bilinear_dem(dem, gt, lon, lat):
    h, w = dem.shape
    fc = (lon - gt[0]) / gt[1] - 0.5
    fr = (lat - gt[3]) / gt[5] - 0.5
    c0 = int(math.floor(fc))
    r0 = int(math.floor(fr))
    if c0 < 0 or r0 < 0 or c0 + 1 >= w or r0 + 1 >= h:
        return None
    tx = fc - c0
    ty = fr - r0
    vals = [dem[r0, c0], dem[r0, c0 + 1], dem[r0 + 1, c0], dem[r0 + 1, c0 + 1]]
    if any(v == NODATA for v in vals):
        return None
    return (vals[0] * (1 - tx) * (1 - ty) + vals[1] * tx * (1 - ty)
            + vals[2] * (1 - tx) * ty + vals[3] * tx * ty)


def tile_center_bilinear(tile_cache, z, lon, lat):
    """Pixel-centre bilinear sampling (matches build_terrain.py and browser tile_fit)."""
    gx = lon2x(lon, z)
    gy = lat2y(lat, z)
    tx, ty = int(math.floor(gx)), int(math.floor(gy))
    rgba = tile_cache.get((z, tx, ty))
    if rgba is None:
        return None
    fx = (gx - tx) * TILE_SIZE
    fy = (gy - ty) * TILE_SIZE
    px = int(math.floor(fx - 0.5))
    py = int(math.floor(fy - 0.5))
    if px < 0 or py < 0 or px + 1 >= TILE_SIZE or py + 1 >= TILE_SIZE:
        return None
    if not (rgba[py, px, 3] == 255 and rgba[py, px + 1, 3] == 255
            and rgba[py + 1, px, 3] == 255 and rgba[py + 1, px + 1, 3] == 255):
        return None
    dc = fx - 0.5 - px
    dr = fy - 0.5 - py
    hv = decode_heights(rgba)
    return (hv[py, px] * (1 - dc) * (1 - dr) + hv[py, px + 1] * dc * (1 - dr)
            + hv[py + 1, px] * (1 - dc) * dr + hv[py + 1, px + 1] * dc * dr)


def validate_resource_schema(doc, schema):
    """Minimal JSON-schema validator for the project's resource_manifest.schema.json."""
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


def main():
    checks = []

    def add(cid, name, expected, actual, ok, note=""):
        checks.append(OrderedDict([
            ("id", cid), ("name", name), ("expected", expected), ("actual", actual),
            ("status", "PASS" if ok else "FAIL"), ("note", note),
        ]))
        print("%s %s | expected=%s | actual=%s%s" % (
            cid, "PASS" if ok else "FAIL", expected, actual, (" | " + note) if note else ""))

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    with open(DATA / "sites.csv", "r", encoding="utf-8-sig", newline="") as fh:
        sites = list(csv.DictReader(fh))
    sites_xy = [s for s in sites if s["lon"] != "" and s["lat"] != ""]
    gj = json.loads((DATA / "sites.geojson").read_text(encoding="utf-8"))

    # V01 manifest core + schema
    schema_errors = validate_resource_schema(manifest, schema)
    core_ok = (manifest.get("version") == "B_D10_terrain_v1.0" and manifest.get("owner") == "B"
               and manifest.get("tile_size") == TILE_SIZE and manifest.get("minzoom") == MINZOOM
               and manifest.get("maxzoom") == MAXZOOM and manifest.get("bounds") == BOUNDS
               and manifest.get("crs") == "EPSG:4326" and manifest.get("resolution") == 30
               and manifest.get("vertical_datum") == "EGM2008"
               and "terrain-rgb" in manifest.get("encoding", "")
               and "assets/terrain/web_terrain_rgb/{z}/{x}/{y}.png" == manifest.get("url_template"))
    add("V01", "manifest 核心字段与资源清单 schema",
        "version=B_D10_terrain_v1.0, tile_size 256, zoom 11–14, bounds 研究区, crs EPSG:4326, EGM2008, terrain-rgb; resources 通过 D9 resource_manifest.schema.json",
        "core_ok=%s resources=%d schema_errors=%s" % (core_ok, len(manifest.get("resources", [])), schema_errors or "none"),
        core_ok and not schema_errors)

    # V02 DEM wgs84
    mw = manifest["files"]["dem_wgs84"]
    wgs = gdal.Open(str(BASE_DIR / mw["path"]))
    wgt = wgs.GetGeoTransform()
    warr = wgs.ReadAsArray().astype(np.float64)
    wvalid = warr != NODATA
    wvals = warr[wvalid]
    wgs_ok = (wgs.RasterXSize == mw["width"] == 361 and wgs.RasterYSize == mw["height"] == 433
              and wgs.GetRasterBand(1).DataType == gdal.GDT_Float32
              and "4326" in wgs.GetProjection()
              and all(abs(a - b) < 1e-6 for a, b in zip(wgt, mw["geotransform"]))
              and int(wvalid.sum()) == mw["valid_pixels"] == 156313
              and int((~wvalid).sum()) == mw["nodata_pixels"] == 0
              and abs(float(wvals.min()) - mw["min_m"]) < 0.01
              and abs(float(wvals.max()) - mw["max_m"]) < 0.01
              and abs(float(wvals.mean()) - mw["mean_m"]) < 0.01
              and (BASE_DIR / mw["path"]).stat().st_size == mw["bytes"]
              and sha256_file(BASE_DIR / mw["path"]) == mw["sha256"]
              and wgt[0] <= BOUNDS[0] and wgt[3] >= BOUNDS[3]
              and wgt[0] + wgt[1] * wgs.RasterXSize >= BOUNDS[2]
              and wgt[3] + wgt[5] * wgs.RasterYSize <= BOUNDS[1])
    add("V02", "WGS84 裁剪 DEM：范围、字节/哈希、Float32、无 NoData",
        "361×433 Float32 EPSG:4326；423592 B 且 sha 一致；valid 156313, nodata 0；min/max/mean 与 manifest 一致；覆盖研究区",
        "size=%d×%d dtype=%s valid=%d nodata=%d min=%.3f max=%.3f mean=%.3f bytes=%d sha=%s" % (
            wgs.RasterXSize, wgs.RasterYSize, gdal.GetDataTypeName(wgs.GetRasterBand(1).DataType),
            int(wvalid.sum()), int((~wvalid).sum()), float(wvals.min()), float(wvals.max()),
            float(wvals.mean()), (BASE_DIR / mw["path"]).stat().st_size, sha256_file(BASE_DIR / mw["path"])[:12]),
        wgs_ok)

    # V03 DEM utm50n
    mu = manifest["files"]["dem_utm50n"]
    utm = gdal.Open(str(BASE_DIR / mu["path"]))
    ugt = utm.GetGeoTransform()
    uarr = utm.ReadAsArray().astype(np.float64)
    uvalid = uarr != NODATA
    uvals = uarr[uvalid]
    utm_ok = (utm.RasterXSize == mu["width"] == 301 and utm.RasterYSize == mu["height"] == 445
              and "32650" in utm.GetProjection()
              and all(abs(a - b) < 1e-6 for a, b in zip(ugt, mu["geotransform"]))
              and abs(ugt[1] - 30.0) < 1e-9 and abs(ugt[5] + 30.0) < 1e-9
              and int(uvalid.sum()) == mu["valid_pixels"] == 133659
              and int((~uvalid).sum()) == mu["nodata_pixels"] == 286
              and abs(float(uvals.min()) - mu["min_m"]) < 0.01
              and abs(float(uvals.max()) - mu["max_m"]) < 0.01
              and (BASE_DIR / mu["path"]).stat().st_size == mu["bytes"]
              and sha256_file(BASE_DIR / mu["path"]) == mu["sha256"])
    add("V03", "UTM50N 30 m DEM：分辨率、字节/哈希、有效/NoData 像素",
        "301×445 EPSG:32650 30 m；364656 B 且 sha 一致；valid 133659, nodata 286；min/max 一致",
        "size=%d×%d crs_utm=%s res=%.0f valid=%d nodata=%d min=%.3f max=%.3f bytes=%d" % (
            utm.RasterXSize, utm.RasterYSize, "32650" in utm.GetProjection(), ugt[1],
            int(uvalid.sum()), int((~uvalid).sum()), float(uvals.min()), float(uvals.max()),
            (BASE_DIR / mu["path"]).stat().st_size), utm_ok)

    # V04 tiles on disk / checksums / digest
    mtiles = manifest["tiles"]
    on_disk = sorted(p.relative_to(TERRAIN_DIR / "web_terrain_rgb").as_posix()
                     for p in (TERRAIN_DIR / "web_terrain_rgb").rglob("*.png"))
    mpaths = sorted(t["tile_path"] for t in mtiles)
    bad_tiles = []
    total_bytes = 0
    digest_lines = []
    zoom_counter = Counter()
    zoom_bytes = Counter()
    zoom_x = {}
    zoom_y = {}
    for t in mtiles:
        p = BASE_DIR / t["path"]
        if not p.exists():
            bad_tiles.append("missing " + t["path"])
            continue
        b = p.read_bytes()
        total_bytes += len(b)
        zoom_counter[t["z"]] += 1
        zoom_bytes[t["z"]] += len(b)
        zoom_x.setdefault(t["z"], []).append(t["x"])
        zoom_y.setdefault(t["z"], []).append(t["y"])
        if len(b) != t["bytes"] or hashlib.sha256(b).hexdigest() != t["sha256"]:
            bad_tiles.append("checksum " + t["path"])
        digest_lines.append("%s %s %d\n" % (t["tile_path"], t["sha256"], t["bytes"]))
    digest = hashlib.sha256("".join(sorted(digest_lines)).encode("utf-8")).hexdigest()
    zoom_ok = True
    for z, zs in manifest["zoom_summary"].items():
        zi = int(z)
        if (zs["tile_count"] != zoom_counter[zi] or zs["bytes"] != zoom_bytes[zi]
                or zs["x_range"] != [min(zoom_x[zi]), max(zoom_x[zi])]
                or zs["y_range"] != [min(zoom_y[zi]), max(zoom_y[zi])]):
            zoom_ok = False
    tiles_ok = (len(mtiles) == 81 and mpaths == on_disk and not bad_tiles and zoom_ok
                and total_bytes == manifest["files"]["total_bytes"] == 4126421
                and digest == manifest["files"]["package_sha256"]
                and digest == manifest["resources"][2]["sha256"]
                and zoom_counter == Counter({11: 4, 12: 9, 13: 20, 14: 48}))
    add("V04", "81 张瓦片磁盘清单、字节/SHA-256 与资源包摘要",
        "81 PNG=manifest 清单；总字节 4126421；package_sha256 复算一致；z11–z14=4/9/20/48",
        "tiles=%d on_disk=%d bad=%d total_bytes=%d digest=%s zoom_counts=%s summary_ok=%s" % (
            len(mtiles), len(on_disk), len(bad_tiles), total_bytes, digest[:16],
            dict(sorted(zoom_counter.items())), zoom_ok),
        tiles_ok)

    # V05 decode every tile, format + encoding stats
    tile_cache = {}
    decode_bad = []
    global_min = float("inf")
    global_max = float("-inf")
    total_valid = 0
    for t in mtiles:
        p = BASE_DIR / t["path"]
        try:
            rgba = decode_png_rgba(p)
        except Exception as exc:  # noqa: BLE001
            decode_bad.append("%s: %s" % (t["tile_path"], exc))
            continue
        tile_cache[(t["z"], t["x"], t["y"])] = rgba
        alpha = rgba[..., 3]
        nodata_mask = alpha == 0
        rgb = rgba[..., :3]
        if np.any(rgb[nodata_mask] != 0):
            decode_bad.append("%s: alpha=0 with RGB!=0" % t["tile_path"])
        if not np.all((alpha == 0) | (alpha == 255)):
            decode_bad.append("%s: alpha not binary" % t["tile_path"])
        valid = ~nodata_mask
        nvalid = int(valid.sum())
        total_valid += nvalid
        if nvalid:
            hv = decode_heights(rgba)[valid]
            tmin, tmax = float(hv.min()), float(hv.max())
            global_min = min(global_min, tmin)
            global_max = max(global_max, tmax)
            if (tmin < HEIGHT_MIN or tmax > HEIGHT_MAX):
                decode_bad.append("%s: height out of encoding range" % t["tile_path"])
            if (nvalid != t["valid_pixels"] or abs(round(nvalid / (TILE_SIZE * TILE_SIZE), 4) - t["valid_fraction"]) > 1e-9
                    or abs(round(tmin, 1) - t["min_m"]) > 0.051 or abs(round(tmax, 1) - t["max_m"]) > 0.051):
                decode_bad.append("%s: stats mismatch valid=%d/%d min=%.1f/%.1f max=%.1f/%.1f" % (
                    t["tile_path"], nvalid, t["valid_pixels"], tmin, t["min_m"], tmax, t["max_m"]))
    gmin_ok = abs(round(global_min, 2) - manifest["files"]["min_valid_height_m"]) <= 0.051
    gmax_ok = abs(round(global_max, 2) - manifest["files"]["max_valid_height_m"]) <= 0.051
    enc_ok = (len(tile_cache) == 81 and not decode_bad and gmin_ok and gmax_ok
              and HEIGHT_MIN <= global_min and global_max <= HEIGHT_MAX)
    add("V05", "逐张解码 PNG（8-bit RGBA/CRC/filter 0）与 terrain-RGB 统计",
        "81 张 256×256 RGBA；alpha=0→RGB=0 且为唯一 NoData；解码 valid/min/max 与 manifest 逐张一致；全局 122.22–1531.29 m",
        "decoded=%d bad=%d total_valid_px=%d min=%.2f max=%.2f (manifest %.2f–%.2f) encoding_range=[%.0f,%.0f]" % (
            len(tile_cache), len(decode_bad), total_valid, global_min, global_max,
            manifest["files"]["min_valid_height_m"], manifest["files"]["max_valid_height_m"],
            HEIGHT_MIN, HEIGHT_MAX),
        enc_ok, decode_bad[0] if decode_bad else "")

    # V06 raw source + processing record preserved; raw not redistributed
    rs = manifest["raw_source"]
    raw_ok = (rs["file"] == "Copernicus_DSM_COG_10_N36_00_E117_00_DEM.tif"
              and rs["bytes"] == 46546418
              and rs["sha256"] == "33bed0881c0f065a3e82c699ab72872f0a8b97cc341c055eb8e19dbb11323e31"
              and rs["size"] == [3600, 3600])
    raw_disk_ok = (RAW_PATH.exists() and RAW_PATH.stat().st_size == rs["bytes"]
                   and sha256_file(RAW_PATH) == rs["sha256"])
    big_in_pkg = []
    for p in BASE_DIR.rglob("*"):
        if p.is_file() and p.stat().st_size >= 10 * 1024 * 1024:
            big_in_pkg.append(p.relative_to(BASE_DIR).as_posix())
    raw_not_packaged = not big_in_pkg and not any(p.name == rs["file"] for p in BASE_DIR.rglob("*"))
    proc = manifest["processing"]
    proc_ok = (isinstance(proc.get("steps"), list) and len(proc["steps"]) >= 5
               and all(k in proc.get("software", {}) for k in ("gdal", "numpy", "python"))
               and bool(proc.get("nodata_handling")) and bool(proc.get("preservation")))
    add("V06", "原始 DEM 与处理记录留存（不随包再分发）",
        "raw_source 名称/字节/SHA-256 记录与缓存原件一致；processing 含软件/5 步/nodata/保留说明；包内不含原始 46 MB DEM",
        "raw_record_ok=%s raw_cache_match=%s raw_not_packaged=%s big_files_in_pkg=%s steps=%d proc_ok=%s" % (
            raw_ok, raw_disk_ok, raw_not_packaged, big_in_pkg or "none", len(proc.get("steps", [])), proc_ok),
        raw_ok and raw_disk_ok and raw_not_packaged and proc_ok)

    # V07 tile-vs-DEM fit at 111 sites, compare evidence CSV + manifest summary
    fit_rows = []
    for s in sites_xy:
        lon, lat = float(s["lon"]), float(s["lat"])
        dem_h = bilinear_dem(warr, wgt, lon, lat)
        tile_h = tile_center_bilinear(tile_cache, MAXZOOM, lon, lat)
        diff = (tile_h - dem_h) if (tile_h is not None and dem_h is not None) else None
        fit_rows.append(OrderedDict([
            ("site_id", s["site_id"]), ("name", s["name"]), ("lon", lon), ("lat", lat),
            ("dem_bilinear_m", round(dem_h, 2) if dem_h is not None else None),
            ("tile_z14_rgb_m", round(tile_h, 2) if tile_h is not None else None),
            ("diff_m", round(diff, 2) if diff is not None else None),
            ("tile", "%d/%d/%d.png" % (MAXZOOM, int(math.floor(lon2x(lon, MAXZOOM))), int(math.floor(lat2y(lat, MAXZOOM))))),
            ("tile_pixel_valid", tile_h is not None),
        ]))
    diffs = [abs(r["diff_m"]) for r in fit_rows if r["diff_m"] is not None]
    max_abs = max(diffs) if diffs else None
    mean_abs = (sum(diffs) / len(diffs)) if diffs else None
    with open(EVIDENCE_CSV, "r", encoding="utf-8-sig", newline="") as fh:
        csv_rows = list(csv.DictReader(fh))
    csv_mismatch = 0
    for r, c in zip(fit_rows, csv_rows):
        if (r["site_id"] != c["site_id"] or c["tile_pixel_valid"] != "True"
                or abs(float(c["diff_m"]) - r["diff_m"]) > 0.011
                or abs(float(c["dem_bilinear_m"]) - r["dem_bilinear_m"]) > 0.011
                or abs(float(c["tile_z14_rgb_m"]) - r["tile_z14_rgb_m"]) > 0.011
                or abs(float(c["lon"]) - r["lon"]) > 1e-9 or abs(float(c["lat"]) - r["lat"]) > 1e-9):
            csv_mismatch += 1
    sf = manifest["validation"]["site_fit"]
    sf_ok = (len(fit_rows) == 111 and len(csv_rows) == 111 and csv_mismatch == 0
             and len(diffs) == 111 and max_abs is not None and max_abs <= 2.0
             and abs(sf["max_abs_diff_m"] - round(max_abs, 2)) <= 0.011
             and abs(sf["mean_abs_diff_m"] - round(mean_abs, 3)) <= 0.0015
             and sf["sites_tested"] == 111 and sf["sites_with_diff"] == 111
             and sf["sites_invalid_or_missing"] == 0 and sf["zoom_used"] == 14
             and sf["within_2m"] == 111 and sf["within_3m"] == 111
             and sum(1 for d in diffs if d <= 2.0) == sf["within_2m"]
             and sum(1 for d in diffs if d <= 3.0) == sf["within_3m"]
             and manifest["validation"]["site_fit_samples"] == fit_rows[:10])
    add("V07", "z14 瓦片解码 vs Float32 DEM 双线性 @111 站点（复算并核对证据 CSV）",
        "111 站点全部有效；max|Δ|≤2.0 m 且与 manifest 0.4/0.046 一致；CSV 111 行逐行一致；samples=前 10 行",
        "sites=%d csv_rows=%d csv_mismatch=%d max=%.2f mean=%.3f within2=%d within3=%d report=(%.2f,%.3f)" % (
            len(fit_rows), len(csv_rows), csv_mismatch, max_abs, mean_abs,
            sum(1 for d in diffs if d <= 2.0), sum(1 for d in diffs if d <= 3.0),
            sf["max_abs_diff_m"], sf["mean_abs_diff_m"]), sf_ok)

    # V08 z14 tile vs sites.csv elevation_m (what users see on terrain)
    elev_diffs = []
    elev_missing = []
    for s in sites_xy:
        lon, lat = float(s["lon"]), float(s["lat"])
        tile_h = tile_center_bilinear(tile_cache, MAXZOOM, lon, lat)
        expected = float(s["elevation_m"])
        if tile_h is None:
            elev_missing.append(s["site_id"])
        else:
            elev_diffs.append(abs(tile_h - expected))
    vmax = max(elev_diffs) if elev_diffs else None
    vmean = (sum(elev_diffs) / len(elev_diffs)) if elev_diffs else None
    v2 = sum(1 for d in elev_diffs if d <= 2.0)
    v3 = sum(1 for d in elev_diffs if d <= 3.0)
    browser = json.loads(BROWSER_JSON.read_text(encoding="utf-8"))
    btf = browser.get("fit", {}).get("tile_fit", {})
    bmatch = (vmax is not None and abs(round(vmax, 1) - btf.get("max_abs_diff_m", -1)) <= 0.051
              and abs(round(vmean, 3) - btf.get("mean_abs_diff_m", -1)) <= 0.0015
              and v2 == btf.get("within_2m") == 111)
    add("V08", "z14 瓦片解码 vs sites.csv elevation_m @111 站点（与浏览器证据互证）",
        "111/111 有值；max|Δ|≤2.0 m（离线≈0.4–0.5 m，平均≈0.18）；≤2 m 111；与浏览器 tile_fit 数值一致",
        "sites=%d missing=%d max=%.3f mean=%.3f within2=%d within3=%d browser=(%.1f,%.3f,%d) match=%s" % (
            len(sites_xy), len(elev_missing), vmax, vmean, v2, v3,
            btf.get("max_abs_diff_m", -1), btf.get("mean_abs_diff_m", -1), btf.get("within_2m", -1), bmatch),
        len(elev_missing) == 0 and vmax is not None and vmax <= TOLERANCE_SITE_M and v2 == 111 and bmatch)

    # V09 coordinate order
    gj_ok = 0
    gj_inside = 0
    for f in gj["features"]:
        coords = f["geometry"]["coordinates"]
        lon, lat = coords[0], coords[1]
        if 117.0 < lon < 118.0 and 36.0 < lat < 37.0:
            gj_ok += 1
        if BOUNDS[0] <= lon <= BOUNDS[2] and BOUNDS[1] <= lat <= BOUNDS[3]:
            gj_inside += 1
    csv_ok = sum(1 for s in sites_xy if 117.0 < float(s["lon"]) < 118.0 and 36.0 < float(s["lat"]) < 37.0)
    coc = manifest["validation"]["coordinate_order_check"]
    order_ok = (len(gj["features"]) == 111 and gj_ok == 111 and gj_inside == 111 and csv_ok == 111
                and coc["sites_checked"] == 111 and coc["sites_with_lon_117_lat_36"] == 111
                and coc["sites_inside_study_area"] == 111 and coc["status"] == "PASS"
                and "longitude, latitude" in coc.get("rule", ""))
    add("V09", "坐标顺序 [longitude, latitude] 与统一研究区范围",
        "GeoJSON 111 条坐标均为 [lon,lat] 且在 117–118E/36–37N 与研究区内；CSV 111 条一致；manifest 标记 PASS",
        "geojson_order=%d/%d inside=%d csv_order=%d report=(%d,%d,%d,%s)" % (
            gj_ok, len(gj["features"]), gj_inside, csv_ok, coc["sites_checked"],
            coc["sites_with_lon_117_lat_36"], coc["sites_inside_study_area"], coc["status"]), order_ok)

    # V10 manifest validation blocks
    hrc = manifest["validation"]["height_range_check"]
    hrc_ok = (hrc["status"] == "PASS"
              and abs(hrc["dem_min_m"] - round(float(wvals.min()), 3)) <= 0.011
              and abs(hrc["dem_max_m"] - round(float(wvals.max()), 3)) <= 0.011
              # manifest 极值取自 0.1 m 编码前的 float 值，解码值允许 ≤0.05 m 取整差
              and abs(hrc["tiles_min_m"] - round(global_min, 2)) <= 0.06
              and abs(hrc["tiles_max_m"] - round(global_max, 2)) <= 0.06
              and hrc["encoding_range_m"] == [HEIGHT_MIN, round(HEIGHT_MAX, 1)]
              and (BASE_DIR / manifest["validation"]["site_fit_all_ref"]).exists())
    add("V10", "manifest.validation 高度范围、贴合汇总与证据引用",
        "height_range_check PASS 且 DEM/tiles 极值一致（瓦片为编码前 float 极值，容差 0.06 m）；encoding_range [-10000, 1677721.5]；site_fit_all_ref 文件存在",
        "dem=[%.3f,%.3f] tiles=[%.2f,%.2f] manifest=(%.3f,%.3f,%.2f,%.2f) status=%s all_ref=%s" % (
            float(wvals.min()), float(wvals.max()), global_min, global_max,
            hrc["dem_min_m"], hrc["dem_max_m"], hrc["tiles_min_m"], hrc["tiles_max_m"],
            hrc["status"], manifest["validation"]["site_fit_all_ref"]), hrc_ok)

    # V11 resource entries bind to real files
    res = {r["resource_id"]: r for r in manifest["resources"]}
    res_bad = []
    for rid, r in res.items():
        rp = r["relative_path"]
        target = BASE_DIR / rp
        if target.is_file():
            if target.stat().st_size != r["bytes"] or sha256_file(target) != r["sha256"]:
                res_bad.append(rid + ":file")
        elif target.is_dir():
            if rid != "d10b-terrain-rgb-tiles-v1":
                res_bad.append(rid + ":unexpected_dir")
        else:
            res_bad.append(rid + ":missing")
        if r.get("rights_status") not in ("verified", "restricted", "unknown"):
            res_bad.append(rid + ":rights")
        if r.get("owner") != "B":
            res_bad.append(rid + ":owner")
        if r["resource_type"] in ("dem", "terrain_tiles") and r.get("vertical_datum") != "EGM2008":
            res_bad.append(rid + ":datum")
    rt = res["d10b-terrain-rgb-tiles-v1"]
    sg = res["d10b-sites-geojson"]
    res_ok = (not res_bad and rt["bytes"] == total_bytes and rt["sha256"] == digest
              and rt["url"] == manifest["url_template"] and rt["minzoom"] == MINZOOM and rt["maxzoom"] == MAXZOOM
              and sg["bytes"] == (DATA / "sites.geojson").stat().st_size
              and sg["sha256"] == sha256_file(DATA / "sites.geojson")
              and sg["rights_status"] == "restricted")
    add("V11", "manifest.resources 与磁盘资产绑定（DEM/瓦片/GeoJSON）",
        "4 个资源 relative_path 存在且 bytes/sha 一致；瓦片资源 url/zoom/摘要一致；sites.geojson 一致；owner=B 且 rights 合法",
        "resources=%d bad=%s tiles_bytes=%d sites_sha=%s" % (
            len(res), res_bad or "none", rt["bytes"], sg["sha256"][:12]), res_ok)

    # V12 browser prototype evidence consistency
    b = browser
    ready = b.get("ready", {})
    fit = b.get("fit", {})
    init = b.get("initial", {})
    imap = init.get("map", {})
    tfit = fit.get("tile_fit", {})
    mq = fit.get("maplibre_query", {})
    resp = b.get("responses", {})
    con = b.get("console", {})
    shots = b.get("screenshots", [])
    shots_exist = all((BASE_DIR / s).exists() and (BASE_DIR / s).stat().st_size > 10000 for s in shots)
    console_errors = con.get("errors", []) if isinstance(con, dict) else ["bad-shape"]
    b_ok = (ready.get("ok") is True and ready.get("loaded") is True and ready.get("siteCount") == 111
            and ready.get("aggregationPoints") == 74 and ready.get("validationOk") is True
            and ready.get("error") in (None, "")
            and (ready.get("terrainSource", {}).get("encoding") == "mapbox")
            and ready.get("terrainSource", {}).get("minzoom") == MINZOOM
            and ready.get("terrainSource", {}).get("maxzoom") == MAXZOOM
            and fit.get("ok") is True and fit.get("timeout") is False
            and fit.get("sites_queried") == 111 and fit.get("sites_missing") == 0
            and tfit.get("pass") is True and tfit.get("zoom") == 14 and tfit.get("sites_checked") == 111
            and tfit.get("sites_decoded") == 111 and tfit.get("sites_missing") == 0
            and tfit.get("within_2m") == 111 and tfit.get("max_abs_diff_m", 99) <= 2.0
            and mq.get("pass") is True and mq.get("sites_queried") == 111 and mq.get("sites_total") == 111
            and mq.get("matched_within_0_2m") == 111
            and mq.get("sampled_zoom_matched") == mq.get("sampled_zoom_expected")
            and mq.get("max_abs_diff_vs_tile_m", 99) <= 0.2
            and list(console_errors) == [] and list(b.get("pageErrors", [])) == []
            and list(resp.get("non200", [])) == [] and resp.get("tiles", 0) > 0
            and len(shots) >= 4 and shots_exist
            and imap.get("loaded") is True and imap.get("styleLoaded") is True
            and imap.get("terrain", {}).get("source") == "d10bTerrain"
            and "terrain-hillshade" in imap.get("layers", [])
            and "d10bTerrainHillshade" in imap.get("sources", [])
            and init.get("summary", {}).get("site_count") == 111
            and init.get("summary", {}).get("aggregation_point_count") == 74
            and init.get("summary", {}).get("record_count") == 890
            and b.get("view2d", {}).get("pitch") == 0 and b.get("view2d", {}).get("terrain") is None
            and b.get("view3d", {}).get("pitch") == 55
            and b.get("itemClick", {}).get("selectedSiteId") == "G003")
    add("V12", "独立三维原型浏览器证据",
        "ready.ok、111 站点/74 聚合点、fit.ok（tile_fit 111/111≤2 m；MapLibre 查询 111/111 与瓦片一致）；控制台 0 报错；2D/3D/夸张/列表点击/4 张截图齐全",
        "ready=%s/%s/%s fit=%s tile_fit=%s/%s mq=%s/%s console_errors=%d pageErrors=%d non200=%d tiles=%d shots=%d(%s) layers=%s" % (
            ready.get("ok"), ready.get("siteCount"), ready.get("aggregationPoints"), fit.get("ok"),
            tfit.get("sites_decoded"), tfit.get("within_2m"), mq.get("matched_within_0_2m"),
            mq.get("sites_queried"), len(console_errors), len(b.get("pageErrors", [])),
            len(resp.get("non200", [])), resp.get("tiles", 0), len(shots), shots_exist,
            ",".join(imap.get("layers", []))), b_ok)

    summary = OrderedDict([
        ("total", len(checks)),
        ("pass", sum(1 for c in checks if c["status"] == "PASS")),
        ("fail", sum(1 for c in checks if c["status"] != "PASS")),
    ])
    result = OrderedDict([
        ("release", "B_D10_terrain_validation"),
        ("date", "2026-12-15"),
        ("package", "D10_B"),
        ("validator", "scripts/spatial/check_terrain_fit.py"),
        ("inputs", OrderedDict([
            ("data/spatial/terrain/manifest.json", sha256_file(MANIFEST_PATH)),
            ("data/spatial/sites.csv", sha256_file(DATA / "sites.csv")),
            ("data/spatial/sites.geojson", sha256_file(DATA / "sites.geojson")),
            ("evidence/terrain_site_fit.csv", sha256_file(EVIDENCE_CSV)),
            ("evidence/browser_prototype_check.json", sha256_file(BROWSER_JSON)),
        ])),
        ("summary", summary),
        ("checks", checks),
        ("headline", OrderedDict([
            ("tile_count", len(mtiles)),
            ("tile_total_bytes", total_bytes),
            ("tile_package_sha256", digest),
            ("tile_valid_pixels", total_valid),
            ("tile_height_range_m", [round(global_min, 2), round(global_max, 2)]),
            ("dem_vs_tile_max_abs_diff_m", round(max_abs, 2)),
            ("dem_vs_tile_mean_abs_diff_m", round(mean_abs, 3)),
            ("tile_vs_site_elev_max_abs_diff_m", round(vmax, 3)),
            ("tile_vs_site_elev_mean_abs_diff_m", round(vmean, 3)),
            ("sites_checked", len(fit_rows)),
        ])),
    ])
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("SUMMARY total=%d pass=%d fail=%d -> %s" % (
        summary["total"], summary["pass"], summary["fail"], OUT_JSON.relative_to(BASE_DIR).as_posix()))
    return 0 if summary["fail"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
