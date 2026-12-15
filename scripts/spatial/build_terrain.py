# -*- coding: utf-8 -*-
"""D10-B terrain builder (run with QGIS Python 3.12 / GDAL 3.13).

Inputs (workspace root):
  _cache_D8/terrain_raw/Copernicus_DSM_COG_10_N36_00_E117_00_DEM.tif
  <package>/data/spatial/sites.geojson   (111 site reference points)

Outputs (under <package>):
  assets/terrain/taishan_dem_30m_wgs84.tif     Float32 clipped DEM, EPSG:4326
  assets/terrain/taishan_dem_30m_utm50n.tif    Float32 30 m DEM, EPSG:32650
  assets/terrain/web_terrain_rgb/{z}/{x}/{y}.png  terrain-RGB RGBA tiles z11-z14
  data/spatial/terrain/manifest.json           terrain manifest (schema-compatible)

Run:
  "C:/.../QGIS .../apps/Python312/python.exe" D10_B/scripts/spatial/build_terrain.py
Options: --root <workspace> --out <package> --raw <tif>
"""
import argparse
import hashlib
import json
import math
import os
import struct
import sys
import zlib
from collections import OrderedDict
from pathlib import Path

import numpy as np
from osgeo import gdal, osr

gdal.UseExceptions()

RELEASE = "B_D10_terrain_v1.0"
RELEASE_DATE = "2026-12-15"
OWNER = "B"

# Unified study area (same as D8 terrain package)
LON0, LAT0, LON1, LAT1 = 117.06, 36.165, 117.16, 36.285
BOUNDS = [LON0, LAT0, LON1, LAT1]

RAW_NAME = "Copernicus_DSM_COG_10_N36_00_E117_00_DEM.tif"
RAW_SHA256 = "33bed0881c0f065a3e82c699ab72872f0a8b97cc341c055eb8e19dbb11323e31"
RAW_BYTES = 46546418

MINZOOM, MAXZOOM = 11, 14
TILE_SIZE = 256
WEB_MERC_MAX = 20037508.342789244
NODATA = -9999.0

SOURCE = "Copernicus DEM GLO-30 (COP30), European Space Agency / Airbus"
SOURCE_URL = "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N36_00_E117_00_DEM/"
LICENSE = "Copernicus DEM free licence (ESA/Airbus), attribution required"
CREDIT = "© ESA / Airbus — Copernicus DEM GLO-30; © OpenStreetMap contributors (ODbL) for site reference coordinates"
VERTICAL_DATUM = "EGM2008"
ENCODING = "mapbox terrain-rgb: height_m = -10000 + (R*65536 + G*256 + B) * 0.1; alpha=0 means nodata (RGB=0)"

BASE_DIR = Path(__file__).resolve().parents[2]
WS_DIR = BASE_DIR.parent


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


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
    data = b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", ihdr) + png_chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + png_chunk(b"IEND", b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data)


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


def encode_rgb(height):
    v = np.round((height + 10000.0) * 10.0).astype(np.int64)
    v = np.clip(v, 0, 0xFFFFFF)
    r = ((v >> 16) & 255).astype(np.uint8)
    g = ((v >> 8) & 255).astype(np.uint8)
    b = (v & 255).astype(np.uint8)
    return r, g, b


def decode_rgb(rgb):
    v = rgb[..., 0].astype(np.float64) * 65536.0 + rgb[..., 1].astype(np.float64) * 256.0 + rgb[..., 2].astype(np.float64)
    return -10000.0 + v * 0.1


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
    return (vals[0] * (1 - tx) * (1 - ty) + vals[1] * tx * (1 - ty) + vals[2] * (1 - tx) * ty + vals[3] * tx * ty)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(WS_DIR))
    ap.add_argument("--out", default=str(BASE_DIR))
    ap.add_argument("--raw", default="")
    args = ap.parse_args()
    root = Path(args.root)
    out = Path(args.out)
    raw = Path(args.raw) if args.raw else (root / "_cache_D8" / "terrain_raw" / RAW_NAME)
    if not raw.exists():
        raise SystemExit("missing raw DEM: %s" % raw)
    raw_sha = sha256_file(raw)
    raw_bytes = raw.stat().st_size
    if raw_sha != RAW_SHA256 or raw_bytes != RAW_BYTES:
        raise SystemExit("raw DEM checksum mismatch: %s %d" % (raw_sha, raw_bytes))

    terrain_dir = out / "assets" / "terrain"
    terrain_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # 1. Clip raw DEM (Float32 preserved, WGS84) by unified study area
    # ------------------------------------------------------------------
    src = gdal.Open(str(raw))
    sgt = src.GetGeoTransform()
    scols, srows = src.RasterXSize, src.RasterYSize
    # floor at the start pixel and ceil at the end pixel so the requested
    # bounds are fully covered without shifting the source grid.
    xoff = int(math.floor((LON0 - sgt[0]) / sgt[1]))
    xend = int(math.ceil((LON1 - sgt[0]) / sgt[1]))
    yoff = int(math.floor((LAT1 - sgt[3]) / sgt[5]))
    yend = int(math.ceil((LAT0 - sgt[3]) / sgt[5]))
    xsize = xend - xoff
    ysize = yend - yoff

    wgs_path = terrain_dir / "taishan_dem_30m_wgs84.tif"
    topts = gdal.TranslateOptions(
        format="GTiff", srcWin=[xoff, yoff, xsize, ysize], outputType=gdal.GDT_Float32,
        creationOptions=["TILED=YES", "COMPRESS=DEFLATE", "PREDICTOR=3", "ZLEVEL=9", "BIGTIFF=NO"],
    )
    clipped = gdal.Translate(str(wgs_path), src, options=topts)
    wgs_gt = clipped.GetGeoTransform()
    wgs_proj = osr.SpatialReference()
    wgs_proj.ImportFromEPSG(4326)
    wgs_proj.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    clipped.SetProjection(wgs_proj.ExportToWkt())
    band = clipped.GetRasterBand(1)
    band.SetNoDataValue(NODATA)
    clipped.SetMetadataItem("SOURCE", SOURCE)
    clipped.SetMetadataItem("SOURCE_TILE", RAW_NAME)
    clipped.SetMetadataItem("SOURCE_SHA256", raw_sha)
    clipped.SetMetadataItem("SOURCE_URL", SOURCE_URL)
    clipped.SetMetadataItem("LICENSE", LICENSE)
    clipped.SetMetadataItem("HORIZ_CRS", "WGS84 / EPSG:4326")
    clipped.SetMetadataItem("VERT_DATUM", "EGM2008 geoid (orthometric height)")
    clipped.SetMetadataItem("RESOLUTION", "1 arc-second (~30 m); grid 0.000277777... deg")
    clipped.SetMetadataItem("UNITS", "metre")
    clipped.SetMetadataItem("PROCESSING", "D10-B: clipped by unified study area [117.06,36.165,117.16,36.285] with gdal.Translate srcWin=[%d,%d,%d,%d]; Float32 precision preserved (D8 Int16 rounding not used); no resampling." % (xoff, yoff, xsize, ysize))
    clipped.FlushCache()
    dem = clipped.ReadAsArray().astype(np.float64)
    valid_mask = dem != NODATA
    dem_valid = dem[valid_mask]
    wgs_file_bytes = wgs_path.stat().st_size
    wgs_sha = sha256_file(wgs_path)
    wgs_info = OrderedDict([
        ("path", str(wgs_path.relative_to(out)).replace("\\", "/")),
        ("bytes", wgs_file_bytes), ("sha256", wgs_sha),
        ("width", clipped.RasterXSize), ("height", clipped.RasterYSize),
        ("dtype", "Float32"), ("crs", "EPSG:4326"),
        ("geotransform", [round(float(x), 12) for x in wgs_gt]),
        ("bounds", BOUNDS),
        ("actual_extent", [round(float(wgs_gt[0]), 9), round(float(wgs_gt[3] + wgs_gt[5] * clipped.RasterYSize), 9),
                           round(float(wgs_gt[0] + wgs_gt[1] * clipped.RasterXSize), 9), round(float(wgs_gt[3]), 9)]),
        ("coverage_note", "裁剪窗口向外取整到原始 DEM 整像元，实际范围略大于名义研究区，确保名义范围被完全覆盖，且未平移原始格网。"),
        ("nodata", NODATA),
        ("valid_pixels", int(valid_mask.sum())), ("nodata_pixels", int((~valid_mask).sum())),
        ("min_m", round(float(dem_valid.min()), 3)), ("max_m", round(float(dem_valid.max()), 3)),
        ("mean_m", round(float(dem_valid.mean()), 3)),
        ("pixel_size_deg", [sgt[1], abs(sgt[5])]),
        ("pixel_size_m_approx", [round(sgt[1] * 111320 * math.cos(math.radians((LAT0 + LAT1) / 2)), 1), round(abs(sgt[5]) * 110540, 1)]),
    ])

    # ------------------------------------------------------------------
    # 2. Metric copy: EPSG:32650 (WGS84 / UTM zone 50N), 30 m
    # ------------------------------------------------------------------
    utm_path = terrain_dir / "taishan_dem_30m_utm50n.tif"
    dst_srs = osr.SpatialReference()
    dst_srs.ImportFromEPSG(32650)
    dst_srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    ct = osr.CoordinateTransformation(wgs_proj, dst_srs)
    xs, ys = [], []
    for lon, lat in [(LON0, LAT0), (LON0, LAT1), (LON1, LAT0), (LON1, LAT1)]:
        x, y, _ = ct.TransformPoint(lon, lat)
        xs.append(x)
        ys.append(y)
    res_m = 30.0
    uxmin = math.floor(min(xs) / res_m) * res_m
    uxmax = math.ceil(max(xs) / res_m) * res_m
    uymin = math.floor(min(ys) / res_m) * res_m
    uymax = math.ceil(max(ys) / res_m) * res_m
    uw = int(round((uxmax - uxmin) / res_m))
    uh = int(round((uymax - uymin) / res_m))
    wopts = gdal.WarpOptions(
        format="GTiff", dstSRS="EPSG:32650", outputBounds=(uxmin, uymin, uxmax, uymax),
        width=uw, height=uh, xRes=res_m, yRes=res_m, resampleAlg="bilinear",
        srcNodata=NODATA, dstNodata=NODATA, outputType=gdal.GDT_Float32,
        creationOptions=["TILED=YES", "COMPRESS=DEFLATE", "PREDICTOR=3", "ZLEVEL=9", "BIGTIFF=NO"],
    )
    utm_ds = gdal.Warp(str(utm_path), str(wgs_path), options=wopts)
    utm_gt = utm_ds.GetGeoTransform()
    utm_proj_wkt = dst_srs.ExportToWkt()
    utm_ds.SetProjection(utm_proj_wkt)
    ub = utm_ds.GetRasterBand(1)
    ub.SetNoDataValue(NODATA)
    utm_ds.SetMetadataItem("SOURCE", SOURCE)
    utm_ds.SetMetadataItem("SOURCE_TILE", RAW_NAME)
    utm_ds.SetMetadataItem("SOURCE_SHA256", raw_sha)
    utm_ds.SetMetadataItem("LICENSE", LICENSE)
    utm_ds.SetMetadataItem("HORIZ_CRS", "WGS84 / UTM zone 50N (EPSG:32650)")
    utm_ds.SetMetadataItem("VERT_DATUM", "EGM2008 geoid (orthometric height)")
    utm_ds.SetMetadataItem("RESOLUTION", "30 m")
    utm_ds.SetMetadataItem("UNITS", "metre")
    utm_ds.SetMetadataItem("PROCESSING", "D10-B: gdal.Warp bilinear from taishan_dem_30m_wgs84.tif to EPSG:32650, 30 m grid aligned to multiples of 30 m; vertical values unchanged (EGM2008).")
    utm_ds.FlushCache()
    utm_arr = utm_ds.ReadAsArray().astype(np.float64)
    utm_valid = utm_arr[utm_arr != NODATA]
    utm_bytes = utm_path.stat().st_size
    utm_sha = sha256_file(utm_path)
    utm_info = OrderedDict([
        ("path", str(utm_path.relative_to(out)).replace("\\", "/")),
        ("bytes", utm_bytes), ("sha256", utm_sha),
        ("width", utm_ds.RasterXSize), ("height", utm_ds.RasterYSize),
        ("dtype", "Float32"), ("crs", "EPSG:32650"),
        ("geotransform", [round(float(x), 6) for x in utm_gt]),
        ("bounds_utm50n", [uxmin, uymin, uxmax, uymax]),
        ("resolution_m", res_m), ("nodata", NODATA),
        ("valid_pixels", int((utm_arr != NODATA).sum())), ("nodata_pixels", int((utm_arr == NODATA).sum())),
        ("min_m", round(float(utm_valid.min()), 3)), ("max_m", round(float(utm_valid.max()), 3)),
        ("mean_m", round(float(utm_valid.mean()), 3)),
        ("note", "UTM 50N 米制副本供后续距离/坡度/流域分析；高程值未改，垂直基准仍为 EGM2008；重采样引入的平滑与边缘 NoData 属正常。"),
    ])
    utm_ds = None

    # ------------------------------------------------------------------
    # 3. Terrain-RGB tiles z11-z14, RGBA PNG, alpha=0 nodata
    # ------------------------------------------------------------------
    tiles_root = terrain_dir / "web_terrain_rgb"
    # Remove stale tiles from a previous run (only under our own output dir)
    if tiles_root.exists():
        import shutil
        shutil.rmtree(tiles_root)
    tiles_root.mkdir(parents=True, exist_ok=True)

    tiles = []
    zoom_summary = OrderedDict()
    total_bytes = 0
    min_valid_h, max_valid_h = 1e9, -1e9

    for z in range(MINZOOM, MAXZOOM + 1):
        x0 = int(math.floor(lon2x(LON0, z)))
        x1 = int(math.floor(lon2x(LON1, z)))
        y0 = int(math.floor(lat2y(LAT1, z)))
        y1 = int(math.floor(lat2y(LAT0, z)))
        zc = 0
        zb = 0
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                xmin, ymin, xmax, ymax = tile_bounds_3857(x, y, z)
                tw = gdal.WarpOptions(
                    format="MEM", dstSRS="EPSG:3857", outputBounds=(xmin, ymin, xmax, ymax),
                    width=TILE_SIZE, height=TILE_SIZE, resampleAlg="bilinear",
                    srcNodata=NODATA, dstNodata=NODATA,
                )
                mem = gdal.Warp("", str(wgs_path), options=tw)
                a = mem.ReadAsArray().astype(np.float64)
                mem = None
                if a.shape != (TILE_SIZE, TILE_SIZE):
                    a = a.reshape(TILE_SIZE, TILE_SIZE)
                valid = a != NODATA
                rgba = np.zeros((TILE_SIZE, TILE_SIZE, 4), dtype=np.uint8)
                if valid.any():
                    hv = a[valid]
                    min_valid_h = min(min_valid_h, float(hv.min()))
                    max_valid_h = max(max_valid_h, float(hv.max()))
                    r, g, b = encode_rgb(hv)
                    rgba[valid, 0] = r
                    rgba[valid, 1] = g
                    rgba[valid, 2] = b
                    rgba[valid, 3] = 255
                    # alpha=0 pixels keep RGB=0 and do not encode elevation
                tp = tiles_root / str(z) / str(x) / ("%d.png" % y)
                write_png_rgba(tp, rgba)
                tb = tp.stat().st_size
                tsha = sha256_file(tp)
                nvalid = int(valid.sum())
                entry = OrderedDict([
                    ("z", z), ("x", x), ("y", y),
                    ("path", str(tp.relative_to(out)).replace("\\", "/")),
                    ("tile_path", "%d/%d/%d.png" % (z, x, y)),
                    ("bytes", tb), ("sha256", tsha), ("valid_pixels", nvalid),
                    ("valid_fraction", round(nvalid / float(TILE_SIZE * TILE_SIZE), 4)),
                ])
                if nvalid:
                    entry["min_m"] = round(float(hv.min()), 1)
                    entry["max_m"] = round(float(hv.max()), 1)
                tiles.append(entry)
                total_bytes += tb
                zc += 1
                zb += tb
        zoom_summary[str(z)] = OrderedDict([
            ("tile_count", zc), ("x_range", [x0, x1]), ("y_range", [y0, y1]),
            ("bytes", zb),
            ("tile_resolution_m_at_lat36_25", round(2 * math.pi * 6378137 * math.cos(math.radians(36.25)) / (2 ** z * TILE_SIZE), 2)),
        ])

    # Package digest over sorted tiles: "z/x/y.png <sha256> <bytes>\n"
    digest = hashlib.sha256()
    for t in sorted(tiles, key=lambda t: (t["z"], t["x"], t["y"])):
        digest.update(("%s %s %d\n" % (t["tile_path"], t["sha256"], t["bytes"])).encode("utf-8"))
    package_digest = digest.hexdigest()

    # ------------------------------------------------------------------
    # 4. Validation: site coordinates -> DEM vs decoded z14 tiles
    # ------------------------------------------------------------------
    gj = json.loads((out / "data" / "spatial" / "sites.geojson").read_text(encoding="utf-8"))
    tile_by_key = {(t["z"], t["x"], t["y"]): t for t in tiles}

    # PNG decoder for our filter-0 RGBA tiles
    def read_png_rgba(path):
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
        raw_bytes = zlib.decompress(idat)
        stride = w * 4 + 1
        arr = np.zeros((h, w, 4), dtype=np.uint8)
        for row in range(h):
            off = row * stride
            assert raw_bytes[off] == 0
            arr[row] = np.frombuffer(raw_bytes, dtype=np.uint8, count=w * 4, offset=off + 1).reshape(w, 4)
        return arr

    def sample_tile_bilinear(tile, lon, lat, z):
        n = 2 ** z
        fx = lon2x(lon, z)
        fy = lat2y(lat, z)
        px = int(math.floor((fx - tile["x"]) * TILE_SIZE - 0.5))
        py = int(math.floor((fy - tile["y"]) * TILE_SIZE - 0.5))
        rgba = read_png_rgba(out / tile["path"])
        w255 = rgba[..., 3] == 255
        if px < 0 or py < 0 or px + 1 >= TILE_SIZE or py + 1 >= TILE_SIZE:
            return None
        if not (w255[py, px] and w255[py, px + 1] and w255[py + 1, px] and w255[py + 1, px + 1]):
            return None
        dc = (fx - tile["x"]) * TILE_SIZE - 0.5 - px
        dr = (fy - tile["y"]) * TILE_SIZE - 0.5 - py
        hvals = decode_rgb(rgba)
        v = (hvals[py, px] * (1 - dc) * (1 - dr) + hvals[py, px + 1] * dc * (1 - dr) +
             hvals[py + 1, px] * (1 - dc) * dr + hvals[py + 1, px + 1] * dc * dr)
        return v

    fit_rows = []
    inside_bounds = 0
    coord_order_ok = 0
    for f in gj["features"]:
        lon, lat = f["geometry"]["coordinates"]
        site_id = f["properties"]["site_id"]
        if LON0 <= lon <= LON1 and LAT0 <= lat <= LAT1:
            inside_bounds += 1
        if 117 < lon < 118 and 36 < lat < 37:
            coord_order_ok += 1
        dem_h = bilinear_dem(dem, wgs_gt, lon, lat)
        z = MAXZOOM
        tx = int(math.floor(lon2x(lon, z)))
        ty = int(math.floor(lat2y(lat, z)))
        tile = tile_by_key.get((z, tx, ty))
        tile_h = sample_tile_bilinear(tile, lon, lat, z) if tile else None
        diff = (tile_h - dem_h) if (tile_h is not None and dem_h is not None) else None
        fit_rows.append(OrderedDict([
            ("site_id", site_id), ("name", f["properties"]["name"]),
            ("lon", lon), ("lat", lat),
            ("dem_bilinear_m", round(dem_h, 2) if dem_h is not None else None),
            ("tile_z14_rgb_m", round(tile_h, 2) if tile_h is not None else None),
            ("diff_m", round(diff, 2) if diff is not None else None),
            ("tile", "%d/%d/%d.png" % (z, tx, ty)),
            ("tile_pixel_valid", tile_h is not None),
        ]))
    diffs = [abs(r["diff_m"]) for r in fit_rows if r["diff_m"] is not None]
    fit_summary = OrderedDict([
        ("method", "在 z14 瓦片上按经纬度定位像素并双线性解码 Mapbox terrain-RGB，与裁剪后 Float32 DEM 双线性采样值比较"),
        ("zoom_used", 14),
        ("sites_tested", len(fit_rows)),
        ("sites_with_diff", len(diffs)),
        ("sites_invalid_or_missing", sum(1 for r in fit_rows if r["tile_pixel_valid"] is False)),
        ("max_abs_diff_m", round(max(diffs), 3) if diffs else None),
        ("mean_abs_diff_m", round(sum(diffs) / len(diffs), 3) if diffs else None),
        ("within_2m", sum(1 for d in diffs if d <= 2.0)),
        ("within_3m", sum(1 for d in diffs if d <= 3.0)),
        ("note", "差异来自 z14 瓦片像素约 8–10 m 双线性重采样与 terrain-RGB 0.1 m 编码取整；站点为参照点坐标，非碑刻单体坐标。"),
    ])

    # ------------------------------------------------------------------
    # 5. Manifest
    # ------------------------------------------------------------------
    b3857 = []
    for lon, lat in [(LON0, LAT0), (LON1, LAT1)]:
        x, y = to_3857(lon, lat)
        b3857.extend([round(x, 3), round(y, 3)])
    bounds_3857 = [min(to_3857(LON0, LAT1)[0], to_3857(LON0, LAT0)[0]),
                   min(to_3857(LON0, LAT0)[1], to_3857(LON1, LAT0)[1]),
                   max(to_3857(LON1, LAT1)[0], to_3857(LON1, LAT0)[0]),
                   max(to_3857(LON0, LAT1)[1], to_3857(LON1, LAT1)[1])]
    bounds_3857 = [round(v, 3) for v in bounds_3857]

    sites_path = out / "data" / "spatial" / "sites.geojson"
    sites_bytes = sites_path.stat().st_size
    sites_sha = sha256_file(sites_path)

    version_res = "B_D10_terrain_v1.0"
    proc_wgs = "D10-B gdal.Translate srcWin=[%d,%d,%d,%d] from %s; Float32 preserved; bounds=[117.06,36.165,117.16,36.285]; no resampling; nodata=-9999." % (xoff, yoff, xsize, ysize, RAW_NAME)
    proc_utm = "D10-B gdal.Warp bilinear to EPSG:32650, 30 m, aligned to multiples of 30 m; vertical values unchanged (EGM2008)."
    proc_tiles = "D10-B gdal.Warp bilinear per XYZ tile (EPSG:3857, 256x256, srcNodata=dstNodata=-9999), Mapbox terrain-RGB encode h=-10000+(R*65536+G*256+B)*0.1, alpha=0 for nodata; zooms %d-%d; %d tiles." % (MINZOOM, MAXZOOM, len(tiles))

    resources = [
        OrderedDict([
            ("resource_id", "d10b-dem-wgs84-30m"),
            ("resource_type", "dem"),
            ("version", version_res),
            ("relative_path", wgs_info["path"]),
            ("url", None),
            ("bytes", wgs_file_bytes),
            ("sha256", wgs_sha),
            ("source", SOURCE),
            ("license", LICENSE),
            ("rights_status", "verified"),
            ("credit", CREDIT),
            ("owner", OWNER),
            ("processing", proc_wgs),
            ("bounds", BOUNDS),
            ("crs", "EPSG:4326"),
            ("resolution", 30),
            ("resolution_unit", "m"),
            ("vertical_datum", VERTICAL_DATUM),
            ("encoding", "GeoTIFF Float32, orthometric height in metres, nodata=-9999"),
            ("minzoom", 0),
            ("maxzoom", 14),
            ("units", "m"),
            ("limitations", "1 arc-second (~30 m) DSM includes vegetation/buildings; vertical datum EGM2008; not a measured inscription elevation."),
        ]),
        OrderedDict([
            ("resource_id", "d10b-dem-utm50n-30m"),
            ("resource_type", "dem"),
            ("version", version_res),
            ("relative_path", utm_info["path"]),
            ("url", None),
            ("bytes", utm_bytes),
            ("sha256", utm_sha),
            ("source", SOURCE),
            ("license", LICENSE),
            ("rights_status", "verified"),
            ("credit", CREDIT),
            ("owner", OWNER),
            ("processing", proc_utm),
            ("bounds", [uxmin, uymin, uxmax, uymax]),
            ("crs", "EPSG:32650"),
            ("resolution", 30),
            ("resolution_unit", "m"),
            ("vertical_datum", VERTICAL_DATUM),
            ("encoding", "GeoTIFF Float32, orthometric height in metres, nodata=-9999"),
            ("minzoom", 0),
            ("maxzoom", 14),
            ("units", "m"),
            ("limitations", "Derived metric copy for distance/slope analysis; bilinear resampling; vertical datum remains EGM2008."),
        ]),
        OrderedDict([
            ("resource_id", "d10b-terrain-rgb-tiles-v1"),
            ("resource_type", "terrain_tiles"),
            ("version", version_res),
            ("relative_path", "assets/terrain/web_terrain_rgb"),
            ("url", "assets/terrain/web_terrain_rgb/{z}/{x}/{y}.png"),
            ("bytes", total_bytes),
            ("sha256", package_digest),
            ("source", SOURCE),
            ("license", LICENSE),
            ("rights_status", "verified"),
            ("credit", CREDIT),
            ("owner", OWNER),
            ("processing", proc_tiles),
            ("bounds", BOUNDS),
            ("crs", "EPSG:3857"),
            ("resolution", 30),
            ("resolution_unit", "m"),
            ("vertical_datum", VERTICAL_DATUM),
            ("encoding", ENCODING),
            ("minzoom", MINZOOM),
            ("maxzoom", MAXZOOM),
            ("units", "m"),
            ("parameters", OrderedDict([
                ("scheme", "xyz"), ("y_axis", "north-down"), ("tile_size", TILE_SIZE),
                ("format", "PNG RGBA 8-bit"), ("bounds_order", "west,south,east,north"),
                ("url_template", "assets/terrain/web_terrain_rgb/{z}/{x}/{y}.png"),
                ("package_sha256_method", "sha256 of sorted lines 'z/x/y.png <sha256> <bytes>\\n'"),
                ("tile_count", len(tiles)),
            ])),
            ("limitations", "Display/resource tiles only; z14 pixel ~8-10 m is upsampled from ~30 m source; z11-z13 further resampled; alpha=0 outside study area."),
        ]),
        OrderedDict([
            ("resource_id", "d10b-sites-geojson"),
            ("resource_type", "geojson"),
            ("version", "B_D10_v1.0"),
            ("relative_path", "data/spatial/sites.geojson"),
            ("url", None),
            ("bytes", sites_bytes),
            ("sha256", sites_sha),
            ("source", "B D10 spatial tables (D10_B/data/spatial/sites.geojson)"),
            ("license", "Project internal data; site reference coordinates include © OpenStreetMap contributors (ODbL)"),
            ("rights_status", "restricted"),
            ("credit", "© OpenStreetMap contributors (ODbL); Taishan V3 B"),
            ("owner", OWNER),
            ("processing", "Built by scripts/spatial/build_d10_spatial.py from D8 gazetteer + A D10 central 913 catalog."),
            ("bounds", BOUNDS),
            ("crs", "EPSG:4326"),
            ("units", "degree"),
            ("layer_id", "d10_sites"),
            ("type", "point"),
            ("limitations", "111 site reference points; 5 sites without coordinates excluded; reference points not measured inscription coordinates."),
        ]),
    ]

    manifest = OrderedDict([
        ("version", version_res),
        ("release", "B_D10_v1.0"),
        ("date", RELEASE_DATE),
        ("owner", OWNER),
        ("package", "D10_B"),
        ("name", "泰山中路地形资源包（D10-B）"),
        ("study_area", OrderedDict([
            ("name", "泰山中路研究区（与 D8 一致，覆盖全部有坐标站点并含缓冲）"),
            ("bounds_wgs84", BOUNDS),
            ("bounds_order", "west,south,east,north"),
            ("bounds_epsg3857", bounds_3857),
            ("bounds_utm50n", [uxmin, uymin, uxmax, uymax]),
        ])),
        ("scheme", "XYZ / Web Mercator (EPSG:3857), y north-down; standard slippy map"),
        ("url_template", "assets/terrain/web_terrain_rgb/{z}/{x}/{y}.png"),
        ("encoding", ENCODING),
        ("tile_size", TILE_SIZE),
        ("minzoom", MINZOOM),
        ("maxzoom", MAXZOOM),
        ("bounds", BOUNDS),
        ("crs", "EPSG:4326"),
        ("resolution", 30),
        ("resolution_unit", "m"),
        ("vertical_datum", VERTICAL_DATUM),
        ("source", SOURCE),
        ("source_url", SOURCE_URL),
        ("license", LICENSE),
        ("attribution", CREDIT),
        ("raw_source", OrderedDict([
            ("file", RAW_NAME),
            ("bytes", raw_bytes),
            ("sha256", raw_sha),
            ("crs", "EPSG:4326"),
            ("dtype", "Float32"),
            ("size", [scols, srows]),
            ("geotransform", [round(float(x), 12) for x in sgt]),
            ("note", "原始 Copernicus GLO-30 瓦片缓存于 _cache_D8/terrain_raw/，不随交付包再分发；仅记录来源、大小与 SHA-256。"),
        ])),
        ("processing", OrderedDict([
            ("date", RELEASE_DATE),
            ("owner", OWNER),
            ("software", OrderedDict([
                ("gdal", gdal.__version__),
                ("numpy", np.__version__),
                ("python", "%d.%d.%d" % sys.version_info[:3]),
            ])),
            ("steps", [
                "1. 校验原始 DEM SHA-256（%s）与大小（%d B）" % (raw_sha, raw_bytes),
                "2. 按统一研究区 [117.06,36.165,117.16,36.285] 裁剪：srcWin=[%d,%d,%d,%d]，输出 Float32（不做 D8 的 Int16 取整），保留原始垂直基准 EGM2008" % (xoff, yoff, xsize, ysize),
                "3. 生成 EPSG:32650 米制 30 m 副本（双线性，30 m 对齐）供后续分析",
                "4. 逐瓦片 gdal.Warp 双线性重采样到 EPSG:3857 256×256，编码为 Mapbox terrain-RGB RGBA PNG；alpha=0 表示研究区/DEM 外 NoData；z%d–z%d 共 %d 瓦片" % (MINZOOM, MAXZOOM, len(tiles)),
                "5. 校验瓦片与 DEM 在全部 111 个站点处的高程吻合（见 validation.site_fit）",
            ]),
            ("nodata_handling", "原始瓦片无 NoData 值；裁剪窗口完全位于原始瓦片内，裁剪后有效像元 %d，未产生 NoData。派生 UTM 副本与 z11–z14 瓦片在源范围外填 -9999；瓦片编码时 alpha=0、RGB=0，不作为高程读取。" % int(valid_mask.sum())),
            ("preservation", "原始瓦片不修改、不再分发；保留来源 URL、文件大小、SHA-256、裁剪窗口与处理参数；D8 的 60 m heightgrid 与 Int16 DEM 未被覆盖，本包为独立 D10 输出。"),
        ])),
        ("files", OrderedDict([
            ("dem_wgs84", wgs_info),
            ("dem_utm50n", utm_info),
            ("tiles_root", "assets/terrain/web_terrain_rgb"),
            ("tile_count", len(tiles)),
            ("total_bytes", total_bytes),
            ("package_sha256", package_digest),
            ("min_valid_height_m", round(min_valid_h, 2) if tiles and min_valid_h < 1e9 else None),
            ("max_valid_height_m", round(max_valid_h, 2) if tiles and max_valid_h > -1e9 else None),
        ])),
        ("zoom_summary", zoom_summary),
        ("tiles", tiles),
        ("validation", OrderedDict([
            ("coordinate_order_check", OrderedDict([
                ("rule", "GeoJSON coordinates must be [longitude, latitude], WGS84"),
                ("sites_checked", len(fit_rows)),
                ("sites_with_lon_117_lat_36", coord_order_ok),
                ("sites_inside_study_area", inside_bounds),
                ("status", "PASS" if (coord_order_ok == len(fit_rows) and inside_bounds == len(fit_rows)) else "FAIL"),
            ])),
            ("site_fit", fit_summary),
            ("site_fit_samples", [r for r in fit_rows if r["diff_m"] is not None][:10]),
            ("site_fit_all_ref", "evidence/terrain_site_fit.csv"),
            ("height_range_check", OrderedDict([
                ("dem_min_m", wgs_info["min_m"]), ("dem_max_m", wgs_info["max_m"]),
                ("tiles_min_m", round(min_valid_h, 2)), ("tiles_max_m", round(max_valid_h, 2)),
                ("encoding_range_m", [-10000.0, round(-10000.0 + 0xFFFFFF * 0.1, 1)]),
                ("status", "PASS" if (-10000.0 <= min_valid_h and max_valid_h <= -10000.0 + 0xFFFFFF * 0.1) else "FAIL"),
            ])),
        ])),
        ("resources", resources),
    ])

    manifest_path = out / "data" / "spatial" / "terrain" / "manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # evidence files for the package (optional when --out is a repo copy)
    if (out / "evidence").exists():
        import csv as _csv
        with open(out / "evidence" / "terrain_site_fit.csv", "w", encoding="utf-8-sig", newline="") as fh:
            w = _csv.DictWriter(fh, fieldnames=list(fit_rows[0].keys()), lineterminator="\n")
            w.writeheader()
            w.writerows(fit_rows)

    print("raw sha256 ok:", raw_sha)
    print("wgs84:", wgs_info["width"], "x", wgs_info["height"], "bytes", wgs_bytes if False else wgs_file_bytes, "range", wgs_info["min_m"], wgs_info["max_m"])
    print("utm50n:", utm_info["width"], "x", utm_info["height"], "bounds", utm_info["bounds_utm50n"], "bytes", utm_bytes, "range", utm_info["min_m"], utm_info["max_m"])
    print("tiles:", len(tiles), "zooms", {k: v["tile_count"] for k, v in zoom_summary.items()}, "bytes", total_bytes, "digest", package_digest[:16])
    print("site fit:", fit_summary)
    print("coord order:", manifest["validation"]["coordinate_order_check"]["status"], "height range:", manifest["validation"]["height_range_check"]["status"])
    print("manifest:", manifest_path, manifest_path.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
