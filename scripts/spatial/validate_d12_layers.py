#!/usr/bin/env python3
"""D12-B 空间图层复核：代表点（高程/坡度/等高线一致性）+ 可视域（观察位置/计数/独立视线复算）+ 资源与清单校验。

输出：
  docs/B_D12_layer_validation.csv     长表，一行一项核查
  evidence/B_D12_layer_validation.json 结构化结果（含汇总）
运行（QGIS Python 3.12 + GDAL ≥ 3.8）：
  PYTHONIOENCODING=utf-8 python scripts/spatial/validate_d12_layers.py
只读依赖：
  ../D10_B/data/spatial/sites.csv
  ../D10_B/assets/terrain/taishan_dem_30m_wgs84.tif
  ../D10_B/assets/terrain/taishan_dem_30m_utm50n.tif
  ../D11_B/data/spatial/layers/manifest.json （仅用于核对“资源未变”，缺失时跳过）
"""
import argparse
import csv
import hashlib
import json
import math
import os
import struct
import sys
import time
import zlib
from pathlib import Path

import numpy as np
from osgeo import gdal, osr

gdal.UseExceptions()
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

PKG = Path(__file__).resolve().parents[2]
WS = PKG.parent
LAYERS = PKG / "data" / "spatial" / "layers"

TILE_SIZE = 256
ND_CLASS = 255
STUDY_BOUNDS = [117.06, 36.165, 117.16, 36.285]
ELEV_BREAKS = [200.0, 400.0, 600.0, 800.0, 1000.0, 1200.0, 1400.0, 1500.0]
ELEV_LABELS = ["<200 m", "200–400 m", "400–600 m", "600–800 m", "800–1000 m", "1000–1200 m", "1200–1400 m", "1400–1500 m", "≥1500 m"]
SLOPE_BREAKS = [5.0, 10.0, 15.0, 20.0, 25.0, 30.0, 40.0]
SLOPE_LABELS = ["0–5°", "5–10°", "10–15°", "15–20°", "20–25°", "25–30°", "30–40°", "≥40°"]
VIEWPOINTS = ["S018", "G046", "2026"]  # placeholder replaced below from CSV
VIEW_RADIUS = 5000.0
VIEW_OBS_H = 1.7
VIEW_TGT_H = 1.7
VIEW_STEP = 15.0
VIEW_K = 0.13
VIEW_EARTH_R = 6371000.0
CONTOUR_INTERVAL = 25.0
LOS_AGREE_MIN = 1.0
LOS_SAMPLES_PER_CLASS = 25
NA_SAMPLES_PER_VP = 10
SEED_BASE = 20261217


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def dir_digest(path):
    """与 D11 交付清单一致：按相对路径排序，逐文件 'rel sha256 bytes\\n' 汇总。"""
    path = Path(path)
    lines = []
    total = 0
    for p in sorted(path.rglob("*.png")):
        b = p.read_bytes()
        rel = p.relative_to(path).as_posix()
        lines.append(("%s %s %d\n" % (rel, hashlib.sha256(b).hexdigest(), len(b))).encode("utf-8"))
        total += len(b)
    return hashlib.sha256(b"".join(lines)).hexdigest(), len(lines), total


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def read_csv(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def find_input_root():
    env = os.environ.get("D12_D10_ROOT")
    for c in ([Path(env)] if env else []) + [WS / "D10_B", PKG / "D10_B"]:
        if (c / "data/spatial/sites.csv").exists() and (c / "assets/terrain/taishan_dem_30m_wgs84.tif").exists():
            return c
    raise SystemExit("找不到 D10 只读输入（data/spatial/sites.csv 与 assets/terrain/*.tif）；可用 D12_D10_ROOT 指定 D10_B 目录")


def open_raster(path):
    ds = gdal.Open(str(path))
    if ds is None:
        raise RuntimeError("cannot open raster %s" % path)
    arr = ds.ReadAsArray()
    gt = ds.GetGeoTransform()
    nd = ds.GetRasterBand(1).GetNoDataValue()
    return arr, gt, nd, ds


def bilinear_scalar(arr, gt, nd, qx, qy):
    h, w = arr.shape
    fc = (qx - gt[0]) / gt[1] - 0.5
    fr = (qy - gt[3]) / gt[5] - 0.5
    c0 = int(math.floor(fc))
    r0 = int(math.floor(fr))
    if c0 < 0 or r0 < 0 or c0 + 1 >= w or r0 + 1 >= h:
        return None
    v00 = arr[r0, c0]; v01 = arr[r0, c0 + 1]; v10 = arr[r0 + 1, c0]; v11 = arr[r0 + 1, c0 + 1]
    if v00 == nd or v01 == nd or v10 == nd or v11 == nd:
        return None
    tx = fc - c0
    ty = fr - r0
    return float(v00 * (1 - tx) * (1 - ty) + v01 * tx * (1 - ty) + v10 * (1 - tx) * ty + v11 * tx * ty)


def elev_class(v):
    for i, t in enumerate(ELEV_BREAKS):
        if v < t:
            return i + 1
    return 9


def slope_class(v):
    for i, t in enumerate(SLOPE_BREAKS):
        if v < t:
            return i + 1
    return 8


def lon2x(lon, z):
    return (lon + 180.0) / 360.0 * (2 ** z)


def lat2y(lat, z):
    r = math.radians(lat)
    return (1.0 - math.log(math.tan(r) + 1.0 / math.cos(r)) / math.pi) / 2.0 * (2 ** z)


def tile_pixel(lon, lat, z):
    fx = lon2x(lon, z)
    fy = lat2y(lat, z)
    x = int(math.floor(fx))
    y = int(math.floor(fy))
    px = min(TILE_SIZE - 1, max(0, int((fx - x) * TILE_SIZE)))
    py = min(TILE_SIZE - 1, max(0, int((fy - y) * TILE_SIZE)))
    return z, x, y, px, py


def read_png_rgba(path):
    data = Path(path).read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not PNG: %s" % path)
    pos = 8
    idat = []
    w = h = bitdepth = colortype = interlace = None
    while pos < len(data):
        ln = struct.unpack(">I", data[pos:pos + 4])[0]
        tag = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + ln]
        pos += 12 + ln
        if tag == b"IHDR":
            w, h, bitdepth, colortype, comp, filt, interlace = struct.unpack(">IIBBBBB", body)
        elif tag == b"IDAT":
            idat.append(body)
        elif tag == b"IEND":
            break
    if bitdepth != 8 or colortype != 6 or interlace != 0:
        raise ValueError("expect 8-bit RGBA non-interlaced: %s" % path)
    raw = zlib.decompress(b"".join(idat))
    stride = w * 4
    if len(raw) != h * (stride + 1):
        raise ValueError("unexpected decompressed size: %s" % path)
    filters = np.frombuffer(raw, dtype=np.uint8, count=h * (stride + 1))[::(stride + 1)]
    if (filters == 0).all():
        body = np.frombuffer(raw, dtype=np.uint8).reshape(h, stride + 1)[:, 1:]
        return body.reshape(h, w, 4).copy()
    out = np.zeros((h, stride), dtype=np.int32)
    prev = np.zeros(stride, dtype=np.int32)
    posr = 0
    for row in range(h):
        ft = raw[posr]
        line = np.frombuffer(raw, dtype=np.uint8, count=stride, offset=posr + 1).astype(np.int32)
        posr += stride + 1
        cur = line.copy()
        if ft == 1:
            for i in range(4, stride):
                cur[i] = (cur[i] + cur[i - 4]) & 255
        elif ft == 2:
            cur = (cur + prev) & 255
        elif ft == 3:
            for i in range(stride):
                a = cur[i - 4] if i >= 4 else 0
                cur[i] = (cur[i] + ((a + prev[i]) >> 1)) & 255
        elif ft == 4:
            for i in range(stride):
                a = cur[i - 4] if i >= 4 else 0
                b = prev[i]
                c = prev[i - 4] if i >= 4 else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                cur[i] = (cur[i] + pr) & 255
        elif ft != 0:
            raise ValueError("bad PNG filter %d" % ft)
        out[row] = cur
        prev = out[row]
    return out.astype(np.uint8).reshape(h, w, 4)


def palette_from_layer(layer):
    pal = []
    for e in layer.get("legend", []):
        if not e.get("color"):
            continue
        rgb = tuple(e["rgb"]) if e.get("rgb") else tuple(int(e["color"].lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
        a = int(e["alpha"]) if "alpha" in e else int(round(float(e.get("fill_opacity", 1.0)) * 255))
        pal.append((int(e["class"]), (int(rgb[0]), int(rgb[1]), int(rgb[2]), a)))
    return pal


def decode_pixel(rgba, palette, px, py):
    r, g, b, a = [int(v) for v in rgba[py, px]]
    if a == 0 and r == 0 and g == 0 and b == 0:
        return ND_CLASS
    for cls, c in palette:
        if (r, g, b, a) == c:
            return cls
    return -1


def rewarp_tile(src_tif, z, x, y, resample):
    origin = 20037508.342789244
    n = 2 ** z
    size = 2 * origin / n
    xmin = -origin + x * size
    xmax = xmin + size
    ymax = origin - y * size
    ymin = ymax - size
    ds = gdal.Open(str(src_tif))
    nd = ds.GetRasterBand(1).GetNoDataValue()
    opts = gdal.WarpOptions(
        format="MEM", dstSRS="EPSG:3857", outputBounds=(xmin, ymin, xmax, ymax),
        width=TILE_SIZE, height=TILE_SIZE, resampleAlg=resample,
        srcNodata=nd, dstNodata=nd, outputType=gdal.GDT_Byte,
    )
    mem = gdal.Warp("", str(src_tif), options=opts)
    arr = mem.ReadAsArray().reshape(TILE_SIZE, TILE_SIZE).astype(np.int16)
    mem = None
    return arr


class Results:
    def __init__(self):
        self.rows = []

    def add(self, group, target_id, target_name, lon, lat, metric, expected, actual, tolerance, ok, note="", info=False):
        rid = "PV-%03d" % (len(self.rows) + 1)
        status = "INFO" if info else ("PASS" if ok else "FAIL")
        self.rows.append({
            "record_id": rid, "check_group": group, "target_id": target_id, "target_name": target_name,
            "lon": "" if lon is None else ("%.6f" % lon), "lat": "" if lat is None else ("%.6f" % lat),
            "metric": metric, "expected": expected, "actual": actual, "tolerance": tolerance,
            "status": status, "note": note,
        })
        return ok if not info else True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(PKG / "evidence" / "B_D12_layer_validation.json"))
    ap.add_argument("--csv", default=str(PKG / "docs" / "B_D12_layer_validation.csv"))
    args = ap.parse_args()
    t0 = time.time()
    res = Results()

    manifest = load_json(LAYERS / "manifest.json")
    layers_by_id = {l["layer_id"]: l for l in manifest["layers"]}
    resources = manifest["resources"]

    src4326 = osr.SpatialReference(); src4326.ImportFromEPSG(4326); src4326.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    dst32650 = osr.SpatialReference(); dst32650.ImportFromEPSG(32650); dst32650.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    fwd = osr.CoordinateTransformation(src4326, dst32650)
    inv = osr.CoordinateTransformation(dst32650, src4326)

    def to_utm(lon, lat):
        x, y, _ = fwd.TransformPoint(lon, lat)
        return x, y

    def from_utm(x, y):
        lon, lat, _ = inv.TransformPoint(x, y)
        return lon, lat

    d10 = find_input_root()
    sites = {r["site_id"]: r for r in read_csv(d10 / "data/spatial/sites.csv")}

    dem, dem_gt, dem_nd, _ = open_raster(d10 / "assets/terrain/taishan_dem_30m_wgs84.tif")
    utm, utm_gt, utm_nd, _ = open_raster(d10 / "assets/terrain/taishan_dem_30m_utm50n.tif")
    eb, eb_gt, eb_nd, _ = open_raster(LAYERS / "elevation/elevation_bands_4326.tif")
    sd, sd_gt, sd_nd, _ = open_raster(LAYERS / "slope/slope_degrees_utm50n.tif")
    sc, sc_gt, sc_nd, _ = open_raster(LAYERS / "slope/slope_classes_utm50n.tif")
    demf = dem.astype("float64")
    utmf = utm.astype("float64")
    sdf = sd.astype("float64")
    uh, uw = utmf.shape

    pal_elev = palette_from_layer(layers_by_id["elevation"])
    pal_slope = palette_from_layer(layers_by_id["slope"])
    rewarp_cache = {}

    def expected_tile_class(kind, z, x, y):
        key = (kind, z, x, y)
        if key not in rewarp_cache:
            src_tif = LAYERS / ("elevation/elevation_bands_4326.tif" if kind == "elevation" else "slope/slope_classes_utm50n.tif")
            rewarp_cache[key] = rewarp_tile(src_tif, z, x, y, "mode")
        return rewarp_cache[key]

    def tile_class_at(kind, lon, lat, z):
        z, x, y, px, py = tile_pixel(lon, lat, z)
        path = LAYERS / kind / ("%d/%d/%d.png" % (z, x, y))
        rgba = read_png_rgba(path)
        got = decode_pixel(rgba, pal_elev if kind == "elevation" else pal_slope, px, py)
        exp_arr = expected_tile_class(kind, z, x, y)
        exp = int(exp_arr[py, px])
        return got, exp, "%d/%d/%d px(%d,%d)" % (z, x, y, px, py)

    # ---------------- contours ----------------
    cdoc = load_json(LAYERS / "contours.geojson")
    cfeats = cdoc["features"]
    segs = []
    verts = 0
    idx_flags_bad = []
    level_bad = []
    c_elevs = set()
    for f in cfeats:
        p = f["properties"]
        el = float(p["elevation_m"])
        c_elevs.add(el)
        if abs(el / CONTOUR_INTERVAL - round(el / CONTOUR_INTERVAL)) > 1e-9:
            level_bad.append(p.get("contour_id"))
        if bool(p.get("is_index")) != (abs(el / 100.0 - round(el / 100.0)) < 1e-9):
            idx_flags_bad.append(p.get("contour_id"))
        if bool(p.get("is_index")) != (p.get("kind") == "index"):
            idx_flags_bad.append(p.get("contour_id"))
        geom = f["geometry"]
        parts = [geom["coordinates"]] if geom["type"] == "LineString" else geom["coordinates"]
        for part in parts:
            verts += len(part)
            for i in range(len(part) - 1):
                segs.append((el, p.get("contour_id"), part[i][0], part[i][1], part[i + 1][0], part[i + 1][1]))
    n_index = sum(1 for f in cfeats if f["properties"].get("is_index"))
    n_inter = len(cfeats) - n_index

    def nearest_contour(lon, lat):
        best = None
        cosl = math.cos(math.radians(lat))
        for el, cid, x1, y1, x2, y2 in segs:
            ax = (x1 - lon) * cosl * 111320.0
            ay = (y1 - lat) * 111320.0
            bx = (x2 - lon) * cosl * 111320.0
            by = (y2 - lat) * 111320.0
            dx = bx - ax
            dy = by - ay
            l2 = dx * dx + dy * dy
            t = 0.0 if l2 == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / l2))
            d = math.hypot(ax + t * dx, ay + t * dy)
            if best is None or d < best[0]:
                best = (d, el, cid)
        return best

    # ---------------- representative points ----------------
    points = []

    def dem_cell_lonlat(r, c):
        return dem_gt[0] + (c + 0.5) * dem_gt[1], dem_gt[3] + (r + 0.5) * dem_gt[5]

    r_lo, c_lo = [int(v) for v in np.unravel_index(np.argmin(demf), demf.shape)]
    r_hi, c_hi = [int(v) for v in np.unravel_index(np.argmax(demf), demf.shape)]
    lon, lat = dem_cell_lonlat(r_lo, c_lo)
    points.append(("P01", "低海拔最低像元", lon, lat, "DEM 最低像元 (%d,%d)，位于研究区南缘附近" % (r_lo, c_lo)))
    lon, lat = dem_cell_lonlat(r_hi, c_hi)
    points.append(("P02", "高海拔最高像元", lon, lat, "DEM 最高像元 (%d,%d)，玉皇顶附近" % (r_hi, c_hi)))
    r_m, c_m = [int(v) for v in np.unravel_index(np.argmin(np.abs(demf - 800.5)), demf.shape)]
    lon, lat = dem_cell_lonlat(r_m, c_m)
    points.append(("P03", "中海拔分层边界（800 m 阈值上侧）", lon, lat, "DEM 像元 (%d,%d)=%.2f m，紧邻 800 m 分层阈值" % (r_m, c_m, demf[r_m, c_m])))
    for pid, nm, (rr, cc), note in [
        ("P04", "北边界（顶行）", (0, 90), "DEM 第 0 行，UTM 栅格第 0 行坡度 NoData（8 邻域越界）"),
        ("P05", "南边界（底行）", (432, 180), "DEM 最后一行，UTM 栅格最后一行坡度 NoData"),
        ("P06", "西边界（首列）", (216, 0), "DEM 首列，双线性插值需越界列 → 采用最近像元值；UTM 首列坡度 NoData"),
        ("P07", "东边界（末列）", (216, 360), "DEM 末列，双线性插值越界 → 采用最近像元值；UTM 末列附近坡度 NoData"),
    ]:
        lon, lat = dem_cell_lonlat(rr, cc)
        points.append((pid, nm, lon, lat, note))
    # slope nodata cell inside UTM grid (near east edge)
    sdn = np.argwhere(sd == sd_nd)
    r_na, c_na = [int(v) for v in sdn[len(sdn) // 2]]
    lon, lat = from_utm(sd_gt[0] + (c_na + 0.5) * sd_gt[1], sd_gt[3] + (r_na + 0.5) * sd_gt[5])
    points.append(("P08", "坡度缺值（UTM 栅格 NoData 像元）", lon, lat, "坡度度数栅格 (%d,%d) NoData；类别栅格 255；验证瓦片概括与缺值规则" % (r_na, c_na)))
    # slope nearest 15 deg threshold & steepest
    valid = sd != sd_nd
    tmp = np.where(valid, np.abs(sdf - 15.0), 1e9)
    r_15, c_15 = [int(v) for v in np.unravel_index(np.argmin(tmp), tmp.shape)]
    lon, lat = from_utm(sd_gt[0] + (c_15 + 0.5) * sd_gt[1], sd_gt[3] + (r_15 + 0.5) * sd_gt[5])
    points.append(("P09", "坡度分级边界（15° 阈值附近）", lon, lat, "UTM (%d,%d) 坡度 %.3f°" % (r_15, c_15, sdf[r_15, c_15])))
    r_st, c_st = [int(v) for v in np.unravel_index(np.argmax(np.where(valid, sdf, -1)), sdf.shape)]
    lon, lat = from_utm(sd_gt[0] + (c_st + 0.5) * sd_gt[1], sd_gt[3] + (r_st + 0.5) * sd_gt[5])
    points.append(("P10", "最陡坡像元", lon, lat, "UTM (%d,%d) 坡度 %.3f°，分级 8（≥40°）" % (r_st, c_st, sdf[r_st, c_st])))
    for sid in ["S001", "S010", "S014", "S018", "G046"]:
        s = sites[sid]
        points.append(("P" + sid, "站点 %s %s" % (sid, s["name"]), float(s["lon"]), float(s["lat"]), "可视域观察位置；站点参照坐标（D10 sites.csv）"))

    point_summary = []
    for pid, name, lon, lat, note in points:
        dcell_r = int(math.floor((lat - dem_gt[3]) / dem_gt[5]))
        dcell_c = int(math.floor((lon - dem_gt[0]) / dem_gt[1]))
        in_dem = 0 <= dcell_r < demf.shape[0] and 0 <= dcell_c < demf.shape[1]
        dem_cell_val = float(demf[dcell_r, dcell_c]) if in_dem else None
        dem_bilin = bilinear_scalar(demf, dem_gt, dem_nd, lon, lat)
        use_val = dem_bilin if dem_bilin is not None else dem_cell_val
        use_basis = "bilinear" if dem_bilin is not None else "nearest_cell"
        eb_r = int(math.floor((lat - eb_gt[3]) / eb_gt[5]))
        eb_c = int(math.floor((lon - eb_gt[0]) / eb_gt[1]))
        eb_cls = int(eb[eb_r, eb_c]) if (0 <= eb_r < eb.shape[0] and 0 <= eb_c < eb.shape[1]) else None
        exp_cls = elev_class(use_val) if use_val is not None else None
        prefix = "%s %s" % (pid, name)

        # 1) elevation band: DEM -> class vs class raster
        res.add("point", pid, name, lon, lat, "elev_band",
                "class %s（%s，DEM %s=%.2f m）" % (exp_cls, ELEV_LABELS[exp_cls - 1], use_basis, use_val),
                "elevation raster class %s" % ("-" if eb_cls is None else eb_cls),
                "阈值 200/400/600/800/1000/1200/1400/1500 m",
                eb_cls == exp_cls,
                "DEM 像元 (%d,%d)=%.2f m；双线性=%s；%s" % (dcell_r, dcell_c, dem_cell_val if dem_cell_val is not None else float("nan"),
                                                       "%.2f" % dem_bilin if dem_bilin is not None else "不可用（栅格边缘）", note))

        # 2) elevation tiles z11..z14
        tile_ok_all = True
        tile_desc = []
        for z in (11, 12, 13, 14):
            got, exp, where = tile_class_at("elevation", lon, lat, z)
            ok = got == exp and exp != -1
            tile_ok_all &= ok
            tile_desc.append("z%d=%s" % (z, got))
            res.add("point", pid, name, lon, lat, "elev_tile_z%d" % z,
                    "class %s（源栅格 mode 重采样）" % exp,
                    "class %s（%s）" % (got, where),
                    "瓦片像元 == 源栅格 mode 重采样；与点所在分层核对",
                    ok,
                    ("与点分层 class %s 一致" % exp_cls) if got == exp_cls else
                    "低缩放像元覆盖范围跨分层阈值，mode 概括为 class %s（点分层 class %s），与源栅格重采样一致" % (got, exp_cls))

        # 3) slope (Horn UTM DEM)
        utmx, utmy = to_utm(lon, lat)
        ur = int(math.floor((utmy - utm_gt[3]) / utm_gt[5]))
        uc = int(math.floor((utmx - utm_gt[0]) / utm_gt[1]))
        inside = 0 <= ur < uh and 0 <= uc < uw
        horn = None
        if 1 <= ur < uh - 1 and 1 <= uc < uw - 1:
            z3 = utmf[ur - 1:ur + 2, uc - 1:uc + 2]
            if not (z3 == utm_nd).any():
                a, b, c = z3[0]
                d, e, f = z3[1]
                g, h, i = z3[2]
                dzdx = ((c + 2 * f + i) - (a + 2 * d + g)) / (8 * 30.0)
                dzdy = ((g + 2 * h + i) - (a + 2 * b + c)) / (8 * 30.0)
                horn = math.degrees(math.atan(math.hypot(dzdx, dzdy)))
        s_ras = float(sdf[ur, uc]) if inside else float("nan")
        s_cls = int(sc[ur, uc]) if inside else None
        if horn is None:
            ok_s = inside and s_ras == sd_nd and s_cls == 255
            res.add("point", pid, name, lon, lat, "slope_deg",
                    "NoData（-9999，UTM 8 邻域含 NoData/越界）",
                    "slope raster = %s（UTM 像元 (%d,%d)）" % (("NoData(-9999)" if (inside and s_ras == sd_nd) else ("越界" if not inside else "%.4f°" % s_ras)), ur, uc),
                    "坡度缺值保持 NoData，不填 0",
                    ok_s,
                    "UTM 坐标 (%.2f, %.2f)；%s" % (utmx, utmy, note))
            res.add("point", pid, name, lon, lat, "slope_class",
                    "class 255（NoData）",
                    "slope class raster = %s" % s_cls,
                    "缺值类别 255，不填 class 1",
                    s_cls == 255,
                    note)
        else:
            h_cls = slope_class(horn)
            res.add("point", pid, name, lon, lat, "slope_deg",
                    "Horn 3×3 复算 %.4f°（UTM 像元 (%d,%d)）" % (horn, ur, uc),
                    "slope raster = %.4f°" % s_ras,
                    "|Δ| ≤ 0.01°",
                    abs(horn - s_ras) <= 0.01,
                    "D10 UTM50N 30 m DEM 独立 Horn(1981) 复算；%s" % note)
            res.add("point", pid, name, lon, lat, "slope_class",
                    "class %s（%s）" % (h_cls, SLOPE_LABELS[h_cls - 1]),
                    "slope class raster = %s" % s_cls,
                    "阈值 5/10/15/20/25/30/40°",
                    h_cls == s_cls,
                    "复算坡度 %.4f°；%s" % (horn, note))
        # 4) slope tiles z11..z14
        for z in (11, 12, 13, 14):
            got, exp, where = tile_class_at("slope", lon, lat, z)
            ok = got == exp and exp != -1
            note_t = ("瓦片像元 == 源栅格 mode 重采样；%s" % where)
            if (horn is None) and got != ND_CLASS:
                note_t += "；点所在 UTM 像元为 NoData，但该瓦片像元覆盖范围含相邻有效坡度像元，mode 概括为 class %s（缺值不以 0° 填充）" % got
            elif got == ND_CLASS:
                note_t += "；覆盖范围无有效坡度 → 透明（alpha=0）"
            res.add("point", pid, name, lon, lat, "slope_tile_z%d" % z,
                    "class %s（源栅格 mode 重采样）" % exp,
                    "class %s（%s）" % (got, where),
                    "瓦片像元 == 源栅格 mode 重采样",
                    ok, note_t)

        # 5) contour consistency
        if use_val is not None:
            dist_c, el_c, cid_c = nearest_contour(lon, lat)
            delta = abs(use_val - el_c)
            lo_lev = math.floor(use_val / CONTOUR_INTERVAL) * CONTOUR_INTERVAL
            hi_lev = math.ceil(use_val / CONTOUR_INTERVAL) * CONTOUR_INTERVAL
            bracket_ok = True
            if min(c_elevs) <= use_val <= max(c_elevs):
                bracket_ok = (lo_lev in c_elevs or lo_lev == use_val) and (hi_lev in c_elevs or hi_lev == use_val)
            ok_c = delta <= CONTOUR_INTERVAL and bracket_ok
            res.add("point", pid, name, lon, lat, "contour_consistency",
                    "|DEM − 最近等高线高程| ≤ 25 m（一个等高距）",
                    "DEM %.2f m；最近 %s = %.1f m；Δ=%.2f m；水平距离 %.1f m；包夹等高线 %s/%s m %s" % (
                        use_val, cid_c, el_c, delta, dist_c, ("%.0f" % lo_lev), ("%.0f" % hi_lev), "存在" if bracket_ok else "缺失"),
                    "25 m（含 30 m DEM 与 10 m 简化）",
                    ok_c,
                    "DEM 取 %s；等高距 25 m、计曲线每 100 m；数据范围 %.0f–%.0f m" % (use_basis, min(c_elevs), max(c_elevs)))
            point_summary.append({
                "point_id": pid, "name": name, "lon": round(lon, 6), "lat": round(lat, 6),
                "dem_m": round(use_val, 2), "elev_class": exp_cls, "elev_tiles": tile_desc,
                "slope_deg": None if horn is None else round(horn, 3),
                "slope_class": s_cls,
                "nearest_contour": {"id": cid_c, "elevation_m": el_c, "distance_m": round(dist_c, 1), "delta_m": round(delta, 2)},
                "note": note,
            })
        else:
            res.add("point", pid, name, lon, lat, "contour_consistency", "无法计算（DEM 越界）", "-", "-", False, note)

    # ---------------- viewshed ----------------
    vp_csv = {r["viewpoint_id"]: r for r in read_csv(PKG / "data" / "spatial" / "viewshed_parameters.csv")}
    mvps = {v["viewpoint_id"]: v for v in manifest["viewshed"]["viewpoints"]}
    vs_detail = []
    ccurv = (1.0 - VIEW_K) / (2.0 * VIEW_EARTH_R)
    xs = utm_gt[0] + (np.arange(uw) + 0.5) * utm_gt[1]
    ys = utm_gt[3] + (np.arange(uh) + 0.5) * utm_gt[5]
    XX, YY = np.meshgrid(xs, ys)
    dem_ok = utm != utm_nd

    for vi, vp in enumerate(list(vp_csv.keys())):
        row = vp_csv[vp]
        mvp = mvps.get(vp, {})
        site = sites.get(row["site_id"], {})
        lon = float(row["lon"]); lat = float(row["lat"])
        ex, ey = to_utm(lon, lat)
        name = "%s %s" % (vp, row["site_name"])
        # observer position vs D10 sites
        d_lon = abs(float(site.get("lon", "nan")) - lon)
        d_lat = abs(float(site.get("lat", "nan")) - lat)
        res.add("viewshed", vp, name, lon, lat, "observer_position",
                "sites.csv %s %s（%.6f, %.6f）" % (row["site_id"], site.get("name", ""), float(site.get("lon", "nan")), float(site.get("lat", "nan"))),
                "params %.6f, %.6f；%s" % (lon, lat, row["site_name"]),
                "经纬度一致（6 位小数）",
                d_lon <= 1e-6 and d_lat <= 1e-6 and site.get("name") == row["site_name"],
                "观察位置取自 D10 站点参照坐标，不是碑刻单体位置")
        res.add("viewshed", vp, name, lon, lat, "observer_utm",
                "OSR EPSG:4326→32650：E %.2f, N %.2f" % (ex, ey),
                "CSV：E %.2f, N %.2f" % (float(row["utm_easting_m"]), float(row["utm_northing_m"])),
                "≤ 0.01 m",
                abs(ex - float(row["utm_easting_m"])) <= 0.01 and abs(ey - float(row["utm_northing_m"])) <= 0.01,
                "投影 EPSG:32650（UTM 50N）")
        vx, vy = float(row["utm_easting_m"]), float(row["utm_northing_m"])
        z_obs = bilinear_scalar(utmf, utm_gt, utm_nd, vx, vy)
        ground_csv = float(row["dem_ground_m"])
        eye_csv = float(row["observer_eye_elevation_m"])
        res.add("viewshed", vp, name, lon, lat, "dem_ground",
                "UTM DEM 双线性 %.2f m" % z_obs,
                "CSV dem_ground_m = %.2f m" % ground_csv,
                "≤ 0.01 m",
                abs(z_obs - ground_csv) <= 0.01,
                "30 m DSM 地表值（EGM2008）；terrain_source=%s" % row["terrain_source"])
        res.add("viewshed", vp, name, lon, lat, "observer_eye",
                "dem_ground + %.1f m = %.2f m" % (VIEW_OBS_H, ground_csv + VIEW_OBS_H),
                "CSV observer_eye_elevation_m = %.2f m" % eye_csv,
                "≤ 0.01 m",
                abs(ground_csv + VIEW_OBS_H - eye_csv) <= 0.01,
                "观察者眼高 1.7 m")
        site_elev = float(row["site_elevation_m"])
        res.add("viewshed", vp, name, lon, lat, "site_elevation_vs_dsm",
                "D10 站点参考高程 %.2f m" % site_elev,
                "DSM 地表 %.2f m；Δ=%.2f m" % (ground_csv, ground_csv - site_elev),
                "记录差异（不参与判定）",
                True,
                "站点参考高程与 30 m DSM 地表值口径不同（DSM 含植被/建筑表面），仅记录",
                info=True)

        arr, vgt, vnd_, _ = open_raster(LAYERS / "viewshed" / vp / ("viewshed_%s_utm50n.tif" % vp))
        assert (vgt[1], vgt[5]) == (30.0, -30.0) and abs(vgt[0] - utm_gt[0]) < 1e-6 and abs(vgt[3] - utm_gt[3]) < 1e-6, "viewshed grid mismatch"
        n_total = int(arr.size)
        n_vis = int((arr == 1).sum())
        n_inv = int((arr == 0).sum())
        n_na = int((arr == ND_CLASS).sum())
        n_an = n_vis + n_inv
        frac = round(n_vis / n_an, 4)
        res.add("viewshed", vp, name, lon, lat, "visible_count",
                "栅格像元=1 计数 %d" % n_vis,
                "CSV %s；manifest %s" % (row["visible_cells"], mvp.get("visible_cells")),
                "完全一致",
                int(row["visible_cells"]) == n_vis and int(mvp.get("visible_cells", -1)) == n_vis,
                "Byte 栅格 301×445，可见=1")
        res.add("viewshed", vp, name, lon, lat, "analyzed_count",
                "栅格已分析（0/1）计数 %d" % n_an,
                "CSV %s；invisible %s；not_analyzed %s" % (row["analyzed_cells"], row["invisible_cells"], row["not_analyzed_cells"]),
                "完全一致",
                int(row["analyzed_cells"]) == n_an and int(row["invisible_cells"]) == n_inv
                and int(row["not_analyzed_cells"]) == n_na and int(row["total_cells"]) == n_total
                and int(mvp.get("analyzed_cells", -1)) == n_an,
                "total=%d = visible+invisible+not_analyzed" % n_total)
        res.add("viewshed", vp, name, lon, lat, "visible_fraction",
                "round(visible/analyzed, 4) = %.4f（%.2f%%）" % (frac, frac * 100),
                "CSV %s；manifest %s" % (row["visible_fraction_of_analyzed"], mvp.get("visible_fraction_of_analyzed")),
                "≤ 0.0001",
                abs(frac - float(row["visible_fraction_of_analyzed"])) <= 1e-4 and abs(frac - float(mvp.get("visible_fraction_of_analyzed", -1))) <= 1e-4,
                "未分析像元不计入不可见")
        # observer cell
        orow = int(math.floor((vy - vgt[3]) / vgt[5]))
        ocol = int(math.floor((vx - vgt[0]) / vgt[1]))
        ocell = int(arr[orow, ocol])
        res.add("viewshed", vp, name, lon, lat, "observer_cell",
                "观察位置所在像元 (%d,%d) 已分析且可见（值 1）" % (orow, ocol),
                "栅格值 %d" % ocell,
                "= 1",
                ocell == 1,
                "视线起点位于观察者眼高 +1.7 m")

        # NA rule on full grid
        dist = np.sqrt((XX - vx) ** 2 + (YY - vy) ** 2)
        eligible = dem_ok & (dist <= VIEW_RADIUS)
        viol = int(np.count_nonzero((arr == ND_CLASS) == eligible))
        res.add("viewshed", vp, name, lon, lat, "not_analyzed_rule",
                "全域 133945 像元：255 ⇔ 距离>5000 m 或 DEM NoData（违例 0）",
                "违例 %d；未分析 %d 像元" % (viol, n_na),
                "逐像元规则，0 违例",
                viol == 0,
                "未分析（255）在瓦片中 alpha=0，不渲染、不计入不可见")

        # independent LOS recompute on sampled cells
        rng = np.random.default_rng(SEED_BASE + vi * 97)
        vis_idx = np.flatnonzero((arr == 1).ravel())
        inv_idx = np.flatnonzero((arr == 0).ravel())
        na_idx = np.flatnonzero((arr == ND_CLASS).ravel())
        picks = []
        if len(vis_idx):
            picks += [(int(i), 1) for i in rng.choice(vis_idx, size=min(LOS_SAMPLES_PER_CLASS, len(vis_idx)), replace=False)]
        if len(inv_idx):
            picks += [(int(i), 0) for i in rng.choice(inv_idx, size=min(LOS_SAMPLES_PER_CLASS, len(inv_idx)), replace=False)]
        agree_vis = cnt_vis = agree_inv = cnt_inv = 0
        mism = []
        for flat, expect in picks:
            rr, cc = divmod(int(flat), uw)
            tx = utm_gt[0] + (cc + 0.5) * utm_gt[1]
            ty = utm_gt[3] + (rr + 0.5) * utm_gt[5]
            tz = float(utmf[rr, cc])
            D = math.hypot(tx - vx, ty - vy)
            K = max(1, int(math.ceil(D / VIEW_STEP)))
            visible = True
            if K > 1:
                target_abs = tz + VIEW_TGT_H - ccurv * D * D
                for j in range(1, K):
                    t = j / K
                    sm = t * D
                    zs = bilinear_scalar(utmf, utm_gt, utm_nd, vx + (tx - vx) * t, vy + (ty - vy) * t)
                    corr = -1e9 if zs is None else zs - ccurv * sm * sm
                    line = eye_csv + (target_abs - eye_csv) * t
                    if corr > line:
                        visible = False
                        break
            if expect == 1:
                cnt_vis += 1
                agree_vis += int(visible)
            else:
                cnt_inv += 1
                agree_inv += int(not visible)
            if int(visible) != int(expect):
                mism.append([rr, cc, expect, int(visible)])
        total_s = cnt_vis + cnt_inv
        res.add("viewshed", vp, name, lon, lat, "los_sample",
                "独立径向视线复算与栅格一致（可见 %d + 不可见 %d）" % (cnt_vis, cnt_inv),
                "一致 可见 %d/%d，不可见 %d/%d" % (agree_vis, cnt_vis, agree_inv, cnt_inv),
                "一致率 100%%（固定随机种子 %d 起）" % SEED_BASE,
                agree_vis == cnt_vis and agree_inv == cnt_inv and total_s > 0,
                "样本不一致 %d 个；15 m 步长双线性、k=0.13、眼高/目标高 1.7 m、半径 5000 m" % len(mism))
        # NA samples rule
        na_ok = 0
        na_checked = 0
        na_picks = rng.choice(na_idx, size=min(NA_SAMPLES_PER_VP, len(na_idx)), replace=False) if len(na_idx) else []
        for flat in na_picks:
            rr, cc = divmod(int(flat), uw)
            tx = utm_gt[0] + (cc + 0.5) * utm_gt[1]
            ty = utm_gt[3] + (rr + 0.5) * utm_gt[5]
            D = math.hypot(tx - vx, ty - vy)
            na_checked += 1
            na_ok += int((D > VIEW_RADIUS) or (not dem_ok[rr, cc]))
        res.add("viewshed", vp, name, lon, lat, "not_analyzed_sample",
                "抽样 %d 个 255 像元均满足 距离>5000 m 或 DEM NoData" % na_checked,
                "符合 %d/%d" % (na_ok, na_checked),
                "全部符合",
                na_ok == na_checked,
                "未分析规则抽样核对")
        vs_detail.append({
            "viewpoint_id": vp, "site_name": row["site_name"], "lon": lon, "lat": lat,
            "utm_easting_m": vx, "utm_northing_m": vy,
            "dem_ground_m": round(ground_csv, 2), "observer_eye_elevation_m": round(eye_csv, 2),
            "visible_cells": n_vis, "invisible_cells": n_inv, "analyzed_cells": n_an, "not_analyzed_cells": n_na,
            "visible_fraction": frac,
            "los_sample": {"visible_agree": agree_vis, "visible_total": cnt_vis, "invisible_agree": agree_inv, "invisible_total": cnt_inv},
            "na_rule_violations": viol,
            "limitations": "30 m DSM（含植被/建筑表面）；只按 DSM 地表计算地形遮挡，木/石构筑物与植被冠层内部遮挡未单独建模；15 m 射线步长；眼高/目标高 1.7 m；半径 5000 m；k=0.13 大气折光",
        })

    # ---------------- resource integrity ----------------
    res_ok = 0
    for r in resources:
        p = PKG / r["relative_path"]
        if p.is_dir():
            dg, n, sz = dir_digest(p)
            ok = dg == r["sha256"] and sz == r["bytes"]
            actual = "目录 %d 张瓦片，%d B，digest %s" % (n, sz, dg[:16])
        else:
            h = sha256_file(p)
            sz = p.stat().st_size
            ok = h == r["sha256"] and sz == r["bytes"]
            actual = "%d B，sha256 %s" % (sz, h[:16])
        res.add("resource", r["resource_id"], r["resource_type"], None, None, "sha256_bytes",
                "%d B，sha256 %s" % (r["bytes"], r["sha256"][:16]),
                actual, "完全一致", ok, r["relative_path"])
        res_ok += int(ok)

    # ---------------- manifest / zoom behavior / unchanged data ----------------
    zc = layers_by_id["contours"].get("zoom_behavior", {})
    zh = layers_by_id["hotspots"].get("zoom_behavior", {})
    zt = manifest.get("zoom_behavior", {})
    res.add("manifest", "contours", "等高线分级", None, None, "contours.zoom_behavior",
            "index minzoom 11/maxzoom 14；intermediate minzoom 13/maxzoom 14",
            "index %s–%s；intermediate %s–%s" % (zc.get("index", {}).get("minzoom"), zc.get("index", {}).get("maxzoom"),
                                                zc.get("intermediate", {}).get("minzoom"), zc.get("intermediate", {}).get("maxzoom")),
            "与模块常量 CONTOUR_INTERMEDIATE_MINZOOM=13 一致（模块测试 T15）",
            zc.get("index", {}).get("minzoom") == 11 and zc.get("index", {}).get("maxzoom") == 14
            and zc.get("intermediate", {}).get("minzoom") == 13 and zc.get("intermediate", {}).get("maxzoom") == 14,
            "z11–z12 隐藏 25 m 首曲线，仅显示 100 m 计曲线；数据文件未改动")
    rs = zh.get("radius_scale", {})
    res.add("manifest", "hotspots", "热点缩放半径", None, None, "hotspots.zoom_behavior.radius_scale",
            "z11 0.5，z12 0.65，z13 1.0（z≥13 为 1.0）",
            "z11 %s，z12 %s，z13 %s" % (rs.get("11"), rs.get("12"), rs.get("13")),
            "与模块常量 HOTSPOT_RADIUS_SCALE 一致（模块测试 T16）",
            rs.get("11") == 0.5 and rs.get("12") == 0.65 and rs.get("13") == 1.0 and rs.get("14", 1.0) == 1.0,
            "只缩放 circle-radius，不聚合并保留全部 46 组热点")
    res.add("manifest", "global", "zoom_behavior 顶层说明", None, None, "zoom_behavior",
            "raster_layers / contours / hotspots / viewshed / basemap",
            "、".join(zt.keys()),
            "五类说明齐全",
            all(k in zt for k in ("raster_layers", "contours", "hotspots", "viewshed", "basemap")),
            "viewshed loaded_variants=%s" % zt.get("viewshed", {}).get("loaded_variants"))
    d11_manifest_path = WS / "D11_B" / "data/spatial/layers/manifest.json"
    if d11_manifest_path.exists():
        m11 = load_json(d11_manifest_path)
        r11 = {r["resource_id"]: r for r in m11["resources"]}
        same = sum(1 for r in resources if r["resource_id"] in r11 and r11[r["resource_id"]]["sha256"] == r["sha256"]
                   and r11[r["resource_id"]]["bytes"] == r["bytes"])
        res.add("manifest", "data", "数据与 D11 一致", None, None, "resources_unchanged_vs_D11",
                "23/23 资源 sha256 与 bytes 与 D11 清单一致",
                "%d/%d 一致" % (same, len(resources)),
                "完全一致",
                same == len(resources) and len(resources) == 23,
                "D12 只改清单说明与模块显示层，不改瓦片/矢量/栅格数据（精度未变）")
    else:
        res.add("manifest", "data", "数据与 D11 一致", None, None, "resources_unchanged_vs_D11", "23/23", "D11 清单不可用，跳过", "-", False, "未找到 ../D11_B 清单")

    res.add("manifest", "contours", "等高线要素", None, None, "contour_inventory",
            "410 条（66 计 + 344 首）、19348 顶点、25 m 间距、仅 25 的倍数",
            "%d 条（%d 计 + %d 首）、%d 顶点、非 25 倍数 %d 条" % (len(cfeats), n_index, n_inter, verts, len(level_bad)),
            "完全一致",
            len(cfeats) == 410 and n_index == 66 and n_inter == 344 and verts == 19348 and not level_bad,
            "Legend 计数与要素一致")
    res.add("manifest", "contours", "计曲线标记", None, None, "contour_index_rule",
            "is_index ⇔ 高程为 100 的倍数 ⇔ kind=index",
            "不符合 %d 条" % len(idx_flags_bad),
            "逐要素 0 例外",
            not idx_flags_bad,
            "每 100 m 计曲线、每 25 m 首曲线")

    vp_rows = list(vp_csv.values())
    params_ok = all(
        abs(float(r["radius_m"]) - VIEW_RADIUS) < 1e-6 and abs(float(r["ray_step_m"]) - VIEW_STEP) < 1e-6
        and abs(float(r["observer_height_m"]) - VIEW_OBS_H) < 1e-6 and abs(float(r["target_height_m"]) - VIEW_TGT_H) < 1e-6
        and abs(float(r["refraction_k"]) - VIEW_K) < 1e-9 and abs(float(r["earth_radius_m"]) - VIEW_EARTH_R) < 1e-6
        and abs(float(r["grid_resolution_m"]) - 30.0) < 1e-9
        for r in vp_rows
    )
    res.add("precision", "viewshed", "视点参数一致性", None, None, "viewshed_parameters",
            "5 行参数一致：半径 5000 m、步长 15 m、眼高/目标高 1.7 m、k=0.13、R=6371000 m、格网 30 m",
            "%d 行，%s" % (len(vp_rows), "一致" if params_ok else "不一致"),
            "逐行一致",
            params_ok and len(vp_rows) == 5,
            "方法：radial_line_of_sight_bilinear_15m_earth_curvature")
    res.add("precision", "terrain", "DSM 分辨率与限制说明", None, None, "dsm_resolution",
            "Copernicus GLO-30 30 m DSM，EGM2008，含植被/建筑表面",
            "contours 由 UTM50N 30 m DEM 生成（25 m 等高距、10 m 简化）；elevation/slope/viewshed 均由同一 30 m DSM 派生",
            "参数与 manifest/参数表一致",
            "30 m" in vp_rows[0]["terrain_source"] and abs(float(vp_rows[0]["grid_resolution_m"]) - 30.0) < 1e-9,
            "植被/建筑仅体现为 DSM 表面高程，未单独建模；地形遮挡结论受 30 m 分辨率与 15 m 射线步长限制")

    # ---------------- write outputs ----------------
    total = len(res.rows)
    n_pass = sum(1 for r in res.rows if r["status"] == "PASS")
    n_fail = sum(1 for r in res.rows if r["status"] == "FAIL")
    n_info = sum(1 for r in res.rows if r["status"] == "INFO")
    groups = {}
    for r in res.rows:
        g = groups.setdefault(r["check_group"], {"total": 0, "pass": 0, "fail": 0, "info": 0})
        g["total"] += 1
        g[r["status"].lower()] += 1
    doc = {
        "version": "B_D12_layer_validation",
        "date": "2026-12-17",
        "owner": "B",
        "package": "D12_B",
        "manifest_version": manifest.get("version"),
        "script": "scripts/spatial/validate_d12_layers.py",
        "summary": {"total": total, "pass": n_pass, "fail": n_fail, "info": n_info, "ok": n_fail == 0, "by_group": groups, "seconds": round(time.time() - t0, 2)},
        "representative_points": point_summary,
        "viewsheds": vs_detail,
        "resources": {"checked": len(resources), "matched": res_ok},
        "limitations": [
            "地形数据为 Copernicus GLO-30 30 m DSM（垂直基准 EGM2008），像元值包含植被冠层与建筑屋顶表面，不是裸地 DTM。",
            "可视域仅按 30 m DSM 地表做径向视线判断（15 m 步长双线性、眼高/目标高各 1.7 m、k=0.13、半径 5000 m）；小于 30 m 的碑刻、石坊、院墙、树木等遮挡体未单独建模，实际站在地面时可能被更近的物体遮挡。",
            "可视域栅格为 30 m 分辨率，观察点位于站点参照坐标；未分析像元=255 仅表示超出 5000 m 半径或 DEM 缺值，在瓦片中透明，不计入不可见。",
            "坡度由 30 m DEM Horn(1981) 3×3 差分计算；UTM 栅格边缘/NoData 的 8 邻域像元保持 NoData(-9999)/类别 255，不填 0。",
            "等高线由 30 m DEM 以 25 m 等高距生成并 10 m 简化，高程为 EGM2008 米制；D12 的低缩放分级（z11–z12 仅计曲线）只改变显示，不改变要素几何与高程。",
            "高程/坡度/可视域瓦片为原生 z11–z14 256×256 RGBA，不降采样；z11–z12 每像元覆盖约 120 m，分层为覆盖范围众数概括，边界附近可能与单点像元类别不同。",
        ],
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    csv_path = Path(args.csv)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    cols = ["record_id", "check_group", "target_id", "target_name", "lon", "lat", "metric", "expected", "actual", "tolerance", "status", "note"]
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in res.rows:
            w.writerow(r)

    print("D12 layer validation: %d checks, pass=%d fail=%d info=%d (%.1fs)" % (total, n_pass, n_fail, n_info, time.time() - t0))
    for g, v in groups.items():
        print("  [%s] total=%d pass=%d fail=%d info=%d" % (g, v["total"], v["pass"], v["fail"], v["info"]))
    print("  resources matched: %d/%d" % (res_ok, len(resources)))
    for r in res.rows:
        if r["status"] == "FAIL":
            print("  FAIL %s %s %s: expected=%s actual=%s" % (r["record_id"], r["target_id"], r["metric"], r["expected"], r["actual"]))
    print("  csv: %s" % csv_path)
    print("  json: %s" % out_path)
    return 0 if n_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
