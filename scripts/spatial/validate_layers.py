#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D11-B 空间专题图层独立校验脚本（V01–V16）。

设计原则：
- 只读：不修改任何交付文件，只读取 D11 输出与 D10 只读输入复核；
- 独立实现：不 import build_layers.py，自行解码 PNG / 读取 GeoTIFF / 复算坡度 /
  复算热点聚合 / 重采样瓦片比对 / 重新实现视域射线，逐项核对 manifest 与图表；
- 需要 GDAL + numpy + shapely 的 Python（QGIS Python 3.12 可用）。

用法：
    python scripts/spatial/validate_layers.py [--out evidence/B_D11_layers_validation.json]
"""
import argparse
import csv
import hashlib
import json
import math
import os
import re
import struct
import sys
import time
import zlib
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from urllib.parse import urljoin

import numpy as np
from osgeo import gdal, ogr, osr

gdal.UseExceptions()
ogr.UseExceptions()
osr.UseExceptions()

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PKG = Path(__file__).resolve().parents[2]
WS = PKG.parent
TODAY = "2026-12-15"
ND_CLASS = 255
NODATA_TERRAIN = -9999.0
TILE_SIZE = 256
ZOOMS = (11, 12, 13, 14)
STUDY_BOUNDS = [117.06, 36.165, 117.16, 36.285]
EXPECTED_LAYERS = ["elevation", "slope", "contours", "hotspots", "viewshed", "location_reliability"]
EXPECTED_TASK_CODES = {"elevation": "B03", "slope": "B04", "contours": "B05", "hotspots": "B06", "viewshed": "B07", "location_reliability": "B08"}
ELEV_BREAKS = [200.0, 400.0, 600.0, 800.0, 1000.0, 1200.0, 1400.0, 1500.0]
ELEV_COLORS = ["#3d8f63", "#5aa86a", "#86bf74", "#b7d67f", "#e6e08a", "#f2c66d", "#e39a55", "#c56d48", "#a64b3c"]
SLOPE_BREAKS = [5.0, 10.0, 15.0, 20.0, 25.0, 30.0, 40.0]
SLOPE_COLORS = ["#d9f0c7", "#f3f0b6", "#fbd98a", "#f9b56b", "#f08a57", "#df5f4c", "#b43a52", "#6d2452"]
VIEWPOINTS = ["S018", "G046", "S014", "S010", "S001"]
VIEW_RADIUS = 5000.0
VIEW_OBS_H = 1.7
VIEW_TGT_H = 1.7
VIEW_STEP = 15.0
VIEW_K = 0.13
VIEW_EARTH_R = 6371000.0
CELL_AREA_M2 = 900.0

EXPECTED_INPUTS = [
    ("data/spatial/sites.csv", 29537, "20e9674394da735f86b0460f5d0bb5596a7fb8d5161a040d6a32370ad20b9b5a"),
    ("data/spatial/location_links.csv", 776814, "1814bc187f60a5b33ac1cfd7e35bf66ef287e8d894bbde666a506098ca4d2723"),
    ("data/spatial/sites.geojson", 130201, "750d9d6866d30fa3732bb81f7ec630eaeeaa018c25ccee5f6f472575d14a5ee6"),
    ("data/spatial/terrain/manifest.json", 48331, "2322ff158540e6c7b0dc01aaca3c40bb126676e7b2b7878e239e467359ddfe39"),
    ("assets/terrain/taishan_dem_30m_wgs84.tif", 423592, "6a943f310ad9fb9a3954d8303ef8d19c6bc730453ba292c18cc89e2b04e0fc3e"),
    ("assets/terrain/taishan_dem_30m_utm50n.tif", 364656, "d5666dba935b731175b3bd693ac813e3ba0b73b073aefe34b5cf38962bc6176a"),
]
def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def hex_to_rgb(s):
    s = s.lstrip("#")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def read_csv(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def find_schema():
    cands = [
        WS / "Taishan_V3_D11_test" / "docs" / "contracts" / "resource_manifest.schema.json",
        WS / "Taishan_V3_D10_test" / "docs" / "contracts" / "resource_manifest.schema.json",
        WS / "Taishan_V3_D9_test" / "docs" / "contracts" / "resource_manifest.schema.json",
        PKG / "docs" / "contracts" / "resource_manifest.schema.json",
        PKG / "docs" / "resource_manifest.schema.json",
    ]
    for c in cands:
        if c.exists():
            return c
    return None


def find_input_root():
    env = os.environ.get("D11_D10_ROOT")
    cands = ([Path(env)] if env else []) + [WS / "D10_B", PKG]
    for c in cands:
        if (c / "data/spatial/sites.csv").exists() and (c / "assets/terrain/taishan_dem_30m_wgs84.tif").exists():
            return c
    raise SystemExit("找不到 D10 只读输入（data/spatial/sites.csv 与 assets/terrain/*.tif）；可用 D11_D10_ROOT 指定 D10_B 目录")


# ---------------------------------------------------------------------------
# 独立 PNG 解码与瓦片工具
# ---------------------------------------------------------------------------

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
    # 通用滤波回退（交付瓦片均为 filter 0，此分支仅作稳健性保障）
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


def lon2x(lon, z):
    return (lon + 180.0) / 360.0 * (2 ** z)


def lat2y(lat, z):
    r = math.radians(lat)
    return (1.0 - math.log(math.tan(r) + 1.0 / math.cos(r)) / math.pi) / 2.0 * (2 ** z)


def lonlat_to_3857(lon, lat):
    x = lon * 20037508.342789244 / 180.0
    y = math.log(math.tan((90.0 + lat) * math.pi / 360.0)) / (math.pi / 180.0) * 20037508.342789244 / 180.0
    return x, y


def tile_bounds_3857(x, y, z):
    n = 2 ** z
    origin = 20037508.342789244
    size = 2 * origin / n
    xmin = -origin + x * size
    xmax = xmin + size
    ymax = origin - y * size
    ymin = ymax - size
    return xmin, ymin, xmax, ymax


def expected_tile_keys(bounds=STUDY_BOUNDS, zooms=ZOOMS):
    w, s, e, n = bounds
    keys = {}
    for z in zooms:
        x0 = int(math.floor(lon2x(w, z)))
        x1 = int(math.floor(lon2x(e, z)))
        y0 = int(math.floor(lat2y(n, z)))
        y1 = int(math.floor(lat2y(s, z)))
        keys[z] = [(z, x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]
    return keys


def palette_from_layer(layer):
    pal = []
    for e in layer.get("legend", []):
        if not e.get("color"):
            continue
        rgb = tuple(e["rgb"]) if e.get("rgb") else hex_to_rgb(e["color"])
        if "alpha" in e:
            a = int(e["alpha"])
        else:
            a = int(round(float(e.get("fill_opacity", 1.0)) * 255))
        pal.append((int(e["class"]), (int(rgb[0]), int(rgb[1]), int(rgb[2]), a)))
    return pal


def decode_tile_classes(rgba, palette):
    h, w, _ = rgba.shape
    out = np.full((h, w), ND_CLASS, dtype=np.int16)
    known = np.zeros((h, w), dtype=bool)
    r = rgba[..., 0]
    g = rgba[..., 1]
    b = rgba[..., 2]
    a = rgba[..., 3]
    for cls, (pr, pg, pb, pa) in palette:
        m = (r == pr) & (g == pg) & (b == pb) & (a == pa)
        out[m] = cls
        known |= m
    trans = (a == 0) & (r == 0) & (g == 0) & (b == 0)
    known |= trans
    bad = int((~known).sum())
    valid = int((out != ND_CLASS).sum())
    return out, bad, valid


def scan_tile_dir(dirpath, palette, keys_expected, label):
    """校验目录内全部瓦片：尺寸、调色板像素、透明规则、瓦片键集合、包摘要。"""
    keys_expected = set(keys_expected)
    files = sorted(dirpath.rglob("*.png"))
    keys = set()
    bad = 0
    valid = 0
    class_counts = Counter()
    alpha_counts = Counter()
    wrong_size = 0
    unexpected = 0
    digest = hashlib.sha256()
    total_bytes = 0
    entries = []
    for p in files:
        rel = p.relative_to(dirpath).as_posix()
        try:
            z, x, y = [int(v) for v in rel[:-4].split("/")]
            key = (z, x, y)
        except Exception:
            unexpected += 1
            continue
        if key not in keys_expected:
            unexpected += 1
            continue
        keys.add(key)
        rgba = read_png_rgba(p)
        if rgba.shape != (TILE_SIZE, TILE_SIZE, 4):
            wrong_size += 1
            continue
        arr, b, v = decode_tile_classes(rgba, palette)
        bad += b
        valid += v
        for vv, cc in zip(*np.unique(arr, return_counts=True)):
            if int(vv) == ND_CLASS:
                alpha_counts["transparent"] += int(cc)
            else:
                class_counts[int(vv)] += int(cc)
                alpha_counts["class_%d" % int(vv)] += int(cc)
        bts = p.read_bytes()
        hsh = hashlib.sha256(bts).hexdigest()
        total_bytes += len(bts)
        digest.update(("%s %s %d\n" % (rel, hsh, len(bts))).encode("utf-8"))
        entries.append((key, len(bts), hsh, int((rgba[..., 3] > 0).sum())))
    missing = sorted(keys_expected - keys)
    return {
        "label": label, "files": len(files), "keys": keys, "missing": missing, "unexpected": unexpected,
        "wrong_size": wrong_size, "bad_pixels": bad, "valid_pixels": valid,
        "class_counts": dict(sorted(class_counts.items())), "alpha_counts": dict(alpha_counts),
        "total_bytes": total_bytes, "digest": digest.hexdigest(), "entries": entries,
    }


def compare_tiles_rewarp(src_tif, dirpath, palette, resample, sample_keys):
    ds = gdal.Open(str(src_tif))
    nd = ds.GetRasterBand(1).GetNoDataValue()
    mism = 0
    bad = 0
    tested = 0
    for (z, x, y) in sample_keys:
        xmin, ymin, xmax, ymax = tile_bounds_3857(x, y, z)
        opts = gdal.WarpOptions(
            format="MEM", dstSRS="EPSG:3857", outputBounds=(xmin, ymin, xmax, ymax),
            width=TILE_SIZE, height=TILE_SIZE, resampleAlg=resample,
            srcNodata=nd, dstNodata=nd, outputType=gdal.GDT_Byte,
        )
        mem = gdal.Warp("", str(src_tif), options=opts)
        exp = mem.ReadAsArray().reshape(TILE_SIZE, TILE_SIZE).astype(np.int16)
        mem = None
        rgba = read_png_rgba(dirpath / ("%d/%d/%d.png" % (z, x, y)))
        got, b, _ = decode_tile_classes(rgba, palette)
        mism += int((got != exp).sum())
        bad += b
        tested += 1
    return tested, mism, bad


def sample_keys_spread(keylist, per_zoom):
    out = []
    for z in ZOOMS:
        ks = sorted(k for k in keylist if k[0] == z)
        if not ks:
            continue
        if len(ks) <= per_zoom:
            out.extend(ks)
        else:
            idx = sorted(set(int(round(i * (len(ks) - 1) / (per_zoom - 1))) for i in range(per_zoom)))
            out.extend(ks[i] for i in idx)
    return out


# ---------------------------------------------------------------------------
# 独立 schema 校验（resource_manifest.schema.json 子集，支持类型联合）
# ---------------------------------------------------------------------------

def validate_resource_schema(doc, schema):
    errors = []
    rdef = schema["$defs"]["resource"]
    req = rdef["required"]
    props = rdef["properties"]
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
        for k, spec in props.items():
            if k not in r:
                continue
            v = r[k]
            if "enum" in spec and v not in spec["enum"]:
                errors.append("%s.%s=%r not in enum" % (rid, k, v))
            t = spec.get("type")
            if isinstance(t, str):
                types = [t]
            elif isinstance(t, list):
                types = t
            else:
                continue
            ok_t = False
            for tt in types:
                if tt == "null" and v is None:
                    ok_t = True
                elif tt == "string" and isinstance(v, str) and (not spec.get("minLength") or len(v) >= spec["minLength"]):
                    ok_t = True
                elif tt == "integer" and isinstance(v, int) and not isinstance(v, bool) and (spec.get("minimum") is None or v >= spec["minimum"]):
                    ok_t = True
                elif tt == "number" and isinstance(v, (int, float)) and not isinstance(v, bool) and (spec.get("exclusiveMinimum") is None or v > spec["exclusiveMinimum"]):
                    ok_t = True
                elif tt == "boolean" and isinstance(v, bool):
                    ok_t = True
                elif tt == "array" and isinstance(v, list) and (spec.get("minItems") is None or spec["minItems"] <= len(v) <= spec.get("maxItems", 10 ** 9)):
                    ok_t = True
                elif tt == "object" and isinstance(v, dict):
                    ok_t = True
            if not ok_t:
                errors.append("%s.%s has wrong type" % (rid, k))
        if "sha256" in r and not re.match(r"^[a-fA-F0-9]{64}$", str(r["sha256"])):
            errors.append("%s.sha256 bad pattern" % rid)
        rp, url = r.get("relative_path"), r.get("url")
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


# ---------------------------------------------------------------------------
# GDAL 辅助
# ---------------------------------------------------------------------------

def open_raster(path):
    ds = gdal.Open(str(path))
    if ds is None:
        raise RuntimeError("cannot open raster %s" % path)
    arr = ds.ReadAsArray()
    gt = ds.GetGeoTransform()
    proj = ds.GetProjection()
    band = ds.GetRasterBand(1)
    nd = band.GetNoDataValue()
    return arr, gt, proj, nd, ds


def bilinear_scalar(arr, gt, nd, qx, qy):
    h, w = arr.shape
    fc = (qx - gt[0]) / gt[1] - 0.5
    fr = (qy - gt[3]) / gt[5] - 0.5
    c0 = int(math.floor(fc))
    r0 = int(math.floor(fr))
    if c0 < 0 or r0 < 0 or c0 + 1 >= w or r0 + 1 >= h:
        return None
    v00 = arr[r0, c0]
    v01 = arr[r0, c0 + 1]
    v10 = arr[r0 + 1, c0]
    v11 = arr[r0 + 1, c0 + 1]
    if v00 == nd or v01 == nd or v10 == nd or v11 == nd:
        return None
    tx = fc - c0
    ty = fr - r0
    return float(v00 * (1 - tx) * (1 - ty) + v01 * tx * (1 - ty) + v10 * (1 - tx) * ty + v11 * tx * ty)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(PKG / "evidence" / "B_D11_layers_validation.json"))
    args = ap.parse_args()
    t_start = time.time()
    layers_dir = PKG / "data" / "spatial" / "layers"
    manifest_path = layers_dir / "manifest.json"
    manifest = load_json(manifest_path)
    manifest_sha = sha256_file(manifest_path)
    manifest_bytes = manifest_path.stat().st_size
    input_root = find_input_root()
    d10 = input_root if (input_root / "data/spatial/sites.csv").exists() else input_root

    checks = []

    def add(cid, name, expected, actual, ok, note=""):
        checks.append({
            "id": cid, "name": name, "expected": expected, "actual": actual,
            "status": "PASS" if ok else "FAIL", "note": note,
        })
        print("%s %s | expected=%s | actual=%s%s" % (cid, "PASS" if ok else "FAIL", expected, actual, (" | " + note) if note else ""))
        return ok

    layers_by_id = {l["layer_id"]: l for l in manifest.get("layers", [])}
    resources_by_id = {r["resource_id"]: r for r in manifest.get("resources", [])}

    # ==================================================================
    # V01 inputs
    # ==================================================================
    input_info = {}
    input_ok = 0
    for rel, exp_bytes, exp_sha in EXPECTED_INPUTS:
        p = input_root / rel
        if p.exists():
            b = p.stat().st_size
            h = sha256_file(p)
            ok = (b == exp_bytes and h == exp_sha)
            input_info[rel] = {"bytes": b, "sha256": h}
        else:
            ok = False
            input_info[rel] = None
        if ok:
            input_ok += 1
    man_inputs = {x["relative_path"]: x for x in manifest.get("inputs", [])}
    man_inputs_ok = all(
        k in man_inputs and man_inputs[k].get("match") is True
        and input_info.get(k) and man_inputs[k]["sha256"] == input_info[k]["sha256"] and man_inputs[k]["bytes"] == input_info[k]["bytes"]
        for k in input_info if input_info[k]
    )
    add("V01", "D10 只读输入 SHA-256 与字节数复算",
        "6/6 与 D10 交接记录一致，且与 manifest.inputs 一致",
        "%d/6 一致, manifest.inputs 一致=%s, 输入根=%s" % (input_ok, man_inputs_ok, input_root.name),
        input_ok == 6 and man_inputs_ok and len(man_inputs) == 6)

    sites_rows = read_csv(d10 / "data/spatial/sites.csv")
    link_rows = read_csv(d10 / "data/spatial/location_links.csv")
    sites_by_id = {r["site_id"]: r for r in sites_rows}
    sites_geo = load_json(d10 / "data/spatial/sites.geojson")

    # ==================================================================
    # V02 manifest structure + schema
    # ==================================================================
    schema_path = find_schema()
    schema_errors = []
    schema_note = ""
    if schema_path:
        schema = load_json(schema_path)
        schema_errors = validate_resource_schema(manifest, schema)
        schema_note = "schema=%s (%s)" % (schema_path.name, sha256_file(schema_path)[:12])
    else:
        schema_errors = ["schema not found"]
    core = (
        manifest.get("version") == "B_D11_layers_v1.0"
        and manifest.get("owner") == "B" and manifest.get("package") == "D11_B" and manifest.get("stage") == "D11"
        and manifest.get("study_area", {}).get("bounds_wgs84") == STUDY_BOUNDS
        and manifest.get("crs") == "EPSG:4326" and manifest.get("coordinate_order") == "[longitude, latitude]"
        and manifest.get("vertical_datum") == "EGM2008"
        and manifest.get("tile_scheme", {}).get("tile_size") == TILE_SIZE
        and manifest.get("tile_scheme", {}).get("minzoom") == 11 and manifest.get("tile_scheme", {}).get("maxzoom") == 14
        and manifest.get("layer_order") == EXPECTED_LAYERS
        and [l["layer_id"] for l in manifest.get("layers", [])] == EXPECTED_LAYERS
        and all(l.get("task_code") == EXPECTED_TASK_CODES[l["layer_id"]] for l in manifest.get("layers", []))
        and len(manifest.get("resources", [])) == 23
        and len(set(r["resource_id"] for r in manifest.get("resources", []))) == 23
        and sorted(l.get("layer_id") for l in manifest.get("layers", [])) == sorted(EXPECTED_LAYERS)
        and manifest.get("attribution") and manifest.get("license")
    )
    layer_fields_ok = all(
        all(k in l and l[k] not in (None, "", []) for k in ("layer_id", "task_code", "title", "type", "units", "legend", "parameters", "bounds", "crs", "limitations", "resource_ids"))
        and l["bounds"] == STUDY_BOUNDS
        for l in manifest.get("layers", [])
    )
    # 每个图层 resource_ids 都能在 resources 中找到，且资源声明的 layer_id 对应图层
    refs_ok = True
    for l in manifest.get("layers", []):
        for rid in l.get("resource_ids", []):
            res = resources_by_id.get(rid)
            if res is None:
                refs_ok = False
            else:
                lid = res.get("layer_id")
                if lid and lid not in (l["layer_id"], "viewshed_%s" % lid, "viewshed"):
                    if l["layer_id"] == "viewshed":
                        if not str(lid).startswith("viewshed"):
                            refs_ok = False
                    else:
                        refs_ok = False
    add("V02", "manifest 结构与资源清单 schema",
        "6 图层 B03–B08 / 23 资源 / schema 0 错误 / 核心字段一致",
        "layers=%d, resources=%d, schema_errors=%d, core_ok=%s, layer_fields_ok=%s, refs_ok=%s" % (
            len(manifest.get("layers", [])), len(manifest.get("resources", [])), len(schema_errors), core, layer_fields_ok, refs_ok),
        core and layer_fields_ok and refs_ok and not schema_errors,
        schema_note + ("" if not schema_errors else "; " + "; ".join(schema_errors[:5])))

    # ==================================================================
    # V03 resource files bytes + sha256 (independent recompute; tile dirs use digest)
    # ==================================================================
    res_ok = 0
    res_bad = []
    tile_resource_stats = {}
    for r in manifest.get("resources", []):
        rid = r["resource_id"]
        rp = PKG / r["relative_path"]
        if not rp.exists():
            res_bad.append("%s missing path" % rid)
            continue
        if rp.is_dir():
            files = sorted(rp.rglob("*.png"), key=lambda p: tuple(int(v) for v in p.relative_to(rp).with_suffix("").parts))
            digest = hashlib.sha256()
            total = 0
            entry_map = {}
            for p in files:
                rel = p.relative_to(rp).as_posix()
                b = p.read_bytes()
                hs = hashlib.sha256(b).hexdigest()
                total += len(b)
                digest.update(("%s %s %d\n" % (rel, hs, len(b))).encode("utf-8"))
                entry_map[rel] = (len(b), hs)
            ok = (total == r["bytes"] and digest.hexdigest() == r["sha256"])
            # manifest tiles[] 逐项核对
            tiles_list = r.get("tiles") or []
            list_ok = (len(tiles_list) == len(files))
            for t in tiles_list:
                k = t.get("tile_path")
                if k not in entry_map or entry_map[k][0] != t.get("bytes") or entry_map[k][1] != t.get("sha256"):
                    list_ok = False
                    break
            tile_resource_stats[rid] = {"files": len(files), "bytes": total, "digest": digest.hexdigest(), "list_ok": list_ok}
            if ok and list_ok:
                res_ok += 1
            else:
                res_bad.append("%s dir bytes/sha/list mismatch (total=%d, ok=%s, list_ok=%s)" % (rid, total, ok, list_ok))
        elif rp.is_file():
            b = rp.stat().st_size
            hs = sha256_file(rp)
            if b == r["bytes"] and hs == r["sha256"]:
                res_ok += 1
            else:
                res_bad.append("%s file bytes/sha mismatch" % rid)
        else:
            res_bad.append("%s unsupported path" % rid)
    add("V03", "资源文件字节数与 SHA-256 复算（含瓦片目录包摘要与 tiles[] 列表）",
        "23/23 资源一致",
        "%d/23 一致%s" % (res_ok, "" if not res_bad else "; " + "; ".join(res_bad[:3])),
        res_ok == len(manifest.get("resources", [])) == 23,
        "瓦片资源目录=%d（elevation/slope/viewshed×5），摘要规则: 按 z/x/y 排序 'z/x/y.png <sha256> <bytes>\\n'" % len(tile_resource_stats))

    tkeys = expected_tile_keys()
    all_keys = [k for z in ZOOMS for k in tkeys[z]]
    per_zoom_counts = {str(z): len(tkeys[z]) for z in ZOOMS}

    # ==================================================================
    # V04 elevation raster recompute from D10 WGS84 DEM
    # ==================================================================
    wgs_arr, wgs_gt, wgs_proj, wgs_nd, _ = open_raster(d10 / "assets/terrain/taishan_dem_30m_wgs84.tif")
    valid_mask = wgs_arr != wgs_nd
    hvals = wgs_arr[valid_mask].astype(np.float64)
    exp_cls = np.full(wgs_arr.shape, ND_CLASS, dtype=np.uint8)
    exp_cls[valid_mask] = (np.searchsorted(np.asarray(ELEV_BREAKS), hvals, side="right") + 1).astype(np.uint8)
    elev_bands_path = layers_dir / "elevation" / "elevation_bands_4326.tif"
    eb, eb_gt, eb_proj, eb_nd, eb_ds = open_raster(elev_bands_path)
    elev_diff = int((eb.astype(np.int16) != exp_cls.astype(np.int16)).sum())
    elev_vals = set(int(v) for v in np.unique(eb))
    elev_counts = {i: int((eb == i).sum()) for i in range(1, 10)}
    legend_counts = {int(e["class"]): int(e["pixel_count"]) for e in layers_by_id["elevation"]["legend"]}
    legend_colors_ok = [e["color"] for e in sorted(layers_by_id["elevation"]["legend"], key=lambda x: int(x["class"]))] == ELEV_COLORS
    add("V04", "B03 高程分层栅格独立复算（D10 WGS84 DEM → 9 级）",
        "361×433, 每像元分类与独立复算一致, 值域 1–9 与 255, 计数与图例一致",
        "shape=%dx%d, mismatch=%d, 值域=%s, 有效=%d, 图例计数一致=%s, 颜色=%s" % (
            eb.shape[1], eb.shape[0], elev_diff, sorted(elev_vals), sum(elev_counts.values()),
            elev_counts == legend_counts, "ok" if legend_colors_ok else "bad"),
        eb.shape == (433, 361) and elev_diff == 0 and elev_vals <= set(range(1, 10)) | {ND_CLASS}
        and elev_counts == legend_counts and sum(elev_counts.values()) == 156313 and legend_colors_ok
        and eb_nd == ND_CLASS and np.allclose(eb_gt, wgs_gt) and eb_ds.GetProjection() == wgs_proj,
        "独立公式: class = 1 + searchsorted(breaks, h, side='right'); 分层计数=%s" % json.dumps(elev_counts, ensure_ascii=False))

    # ==================================================================
    # V05 elevation tiles
    # ==================================================================
    elev_layer = layers_by_id["elevation"]
    elev_palette = palette_from_layer(elev_layer)
    elev_scan = scan_tile_dir(layers_dir / "elevation", elev_palette, all_keys, "elevation")
    exp_elev_palette_ok = sorted(elev_palette) == sorted([(i + 1, hex_to_rgb(c) + (255,)) for i, c in enumerate(ELEV_COLORS)])
    elev_sample = sample_keys_spread(all_keys, 3)
    ev_t, ev_mism, ev_bad = compare_tiles_rewarp(elev_bands_path, layers_dir / "elevation", elev_palette, "mode", elev_sample)
    ev_res = resources_by_id.get("d11b-elevation-tiles", {})
    add("V05", "B03 高程分层瓦片（z11–z14, mode 重采样）",
        "81 张, 256×256 RGBA, 调色板键合法, alpha=0 仅 RGB=0, 抽样重采样一致, 包摘要=manifest",
        "81 张=%d, 键齐全=%s, 调色板=%s, 坏像素=%d, 有效像素=%d, 重采样比对 %d 张 mismatch=%d, digest一致=%s" % (
            elev_scan["files"], not elev_scan["missing"] and elev_scan["unexpected"] == 0, exp_elev_palette_ok,
            elev_scan["bad_pixels"] + ev_bad, elev_scan["valid_pixels"], ev_t, ev_mism,
            elev_scan["digest"] == ev_res.get("sha256") and elev_scan["total_bytes"] == ev_res.get("bytes")),
        elev_scan["files"] == 81 and not elev_scan["missing"] and elev_scan["unexpected"] == 0 and elev_scan["wrong_size"] == 0
        and exp_elev_palette_ok and elev_scan["bad_pixels"] == 0 and ev_bad == 0 and ev_mism == 0
        and elev_scan["digest"] == ev_res.get("sha256") and elev_scan["total_bytes"] == ev_res.get("bytes")
        and not (set(elev_scan["alpha_counts"].keys()) - set("class_%d" % i for i in range(1, 10)) - {"transparent"}),
        "抽样瓦片=%s" % ",".join("%d/%d/%d" % k for k in elev_sample))

    # ==================================================================
    # V06 slope raster independent recompute (Horn 1981)
    # ==================================================================
    utm_arr, utm_gt, utm_proj, utm_nd, utm_ds = open_raster(d10 / "assets/terrain/taishan_dem_30m_utm50n.tif")
    uh, uw = utm_arr.shape
    z = np.where(utm_arr != utm_nd, utm_arr.astype(np.float64), np.nan)
    zp = np.pad(z, 1, mode="constant", constant_values=np.nan)
    nw = zp[0:uh, 0:uw]
    nn = zp[0:uh, 1:uw + 1]
    ne = zp[0:uh, 2:uw + 2]
    ww = zp[1:uh + 1, 0:uw]
    ee = zp[1:uh + 1, 2:uw + 2]
    sw = zp[2:uh + 2, 0:uw]
    ss = zp[2:uh + 2, 1:uw + 1]
    se = zp[2:uh + 2, 2:uw + 2]
    res_m = abs(utm_gt[1])
    with np.errstate(invalid="ignore"):
        dzdx = ((ne + 2.0 * ee + se) - (nw + 2.0 * ww + sw)) / (8.0 * res_m)
        dzdy = ((sw + 2.0 * ss + se) - (nw + 2.0 * nn + ne)) / (8.0 * res_m)
        slope_re = np.degrees(np.arctan(np.sqrt(dzdx * dzdx + dzdy * dzdy)))
    slope_valid_re = np.isfinite(slope_re)
    slope_store_f32 = np.where(slope_valid_re, slope_re, NODATA_TERRAIN).astype(np.float32)

    slope_deg_path = layers_dir / "slope" / "slope_degrees_utm50n.tif"
    sd, sd_gt, sd_proj, sd_nd, _ = open_raster(slope_deg_path)
    slope_valid_tif = sd != sd_nd
    mask_same = bool(np.array_equal(slope_valid_tif, slope_valid_re))
    max_abs_diff = float(np.max(np.abs(sd[slope_valid_tif].astype(np.float64) - slope_store_f32[slope_valid_re].astype(np.float64)))) if mask_same else float("nan")
    slope_stats = {
        "min": round(float(sd[slope_valid_tif].min()), 4),
        "max": round(float(sd[slope_valid_tif].max()), 4),
        "mean": round(float(sd[slope_valid_tif].astype(np.float64).mean()), 4),
        "median": round(float(np.median(sd[slope_valid_tif].astype(np.float64))), 4),
        "p90": round(float(np.percentile(sd[slope_valid_tif].astype(np.float64), 90)), 4),
        "p99": round(float(np.percentile(sd[slope_valid_tif].astype(np.float64), 99)), 4),
    }
    slope_cls_path = layers_dir / "slope" / "slope_classes_utm50n.tif"
    sc, sc_gt, sc_proj, sc_nd, _ = open_raster(slope_cls_path)
    exp_scls = np.full((uh, uw), ND_CLASS, dtype=np.uint8)
    sv = sd[slope_valid_tif].astype(np.float64)
    exp_scls[slope_valid_tif] = (np.searchsorted(np.asarray(SLOPE_BREAKS), sv, side="right") + 1).astype(np.uint8)
    scls_diff = int((sc.astype(np.int16) != exp_scls.astype(np.int16)).sum())
    slope_counts = {i: int((sc == i).sum()) for i in range(1, 9)}
    slope_legend = sorted(layers_by_id["slope"]["legend"], key=lambda x: int(x["class"]))
    slope_legend_counts = {int(e["class"]): int(e["pixel_count"]) for e in slope_legend}
    slope_colors_ok = [e["color"] for e in slope_legend] == SLOPE_COLORS
    slope_breaks_ok = layers_by_id["slope"]["parameters"].get("breaks_deg") == SLOPE_BREAKS and layers_by_id["slope"]["parameters"].get("units") == "degree"
    man_stats = layers_by_id["slope"]["parameters"].get("statistics_deg") or {}
    stats_match = all(abs(float(man_stats.get(k, -1e9)) - v) <= 0.001 for k, v in slope_stats.items() if k in man_stats) if man_stats else True
    add("V06", "B04 坡度栅格与分级独立复算（Horn 1981, UTM 30 m）",
        "301×445, 有效 132171, NoData 1774, 坡度逐像元一致(≤1e-3°), 8 级逐像元一致, 统计与 params 一致",
        "shape=%dx%d, valid=%d, nodata=%d, max|diff|=%.6f, mask_same=%s, 分级 mismatch=%d, counts=%s, stats=%s, params_stats_match=%s" % (
            uw, uh, int(slope_valid_tif.sum()), int((~slope_valid_tif).sum()), max_abs_diff, mask_same, scls_diff,
            json.dumps(slope_counts), json.dumps(slope_stats), stats_match),
        (uw, uh) == (301, 445) and mask_same and max_abs_diff <= 1e-3 and int(slope_valid_tif.sum()) == 132171
        and int((~slope_valid_tif).sum()) == 1774 and scls_diff == 0 and slope_counts == slope_legend_counts
        and slope_colors_ok and slope_breaks_ok and stats_match and slope_stats["min"] >= 0 and slope_stats["max"] <= 90
        and sd_nd == NODATA_TERRAIN and sc_nd == ND_CLASS and np.allclose(sd_gt, utm_gt) and np.allclose(sc_gt, utm_gt)
        and int((sc == ND_CLASS).sum()) == int((~slope_valid_tif).sum())
        and not (np.abs(sd[~slope_valid_tif] - NODATA_TERRAIN) > 1e-6).any(),
        "独立 Horn 公式: dzdx=((NE+2E+SE)-(NW+2W+SW))/(8*30), dzdy=((SW+2S+SE)-(NW+2N+NE))/(8*30); 8 邻域全部有效才计算")

    # ==================================================================
    # V07 slope tiles
    # ==================================================================
    slope_layer = layers_by_id["slope"]
    slope_palette = palette_from_layer(slope_layer)
    exp_slope_palette_ok = sorted(slope_palette) == sorted([(i + 1, hex_to_rgb(c) + (255,)) for i, c in enumerate(SLOPE_COLORS)])
    slope_scan = scan_tile_dir(layers_dir / "slope", slope_palette, all_keys, "slope")
    sl_sample = sample_keys_spread(all_keys, 3)
    sl_t, sl_mism, sl_bad = compare_tiles_rewarp(slope_cls_path, layers_dir / "slope", slope_palette, "mode", sl_sample)
    sl_res = resources_by_id.get("d11b-slope-tiles", {})
    add("V07", "B04 坡度瓦片（z11–z14, mode 重采样）",
        "81 张, 256×256 RGBA, 8 级调色板合法, alpha=0 仅 RGB=0, 抽样重采样一致, 包摘要=manifest",
        "81 张=%d, 键齐全=%s, 调色板=%s, 坏像素=%d, 有效像素=%d, 重采样比对 %d 张 mismatch=%d, digest一致=%s" % (
            slope_scan["files"], not slope_scan["missing"] and slope_scan["unexpected"] == 0, exp_slope_palette_ok,
            slope_scan["bad_pixels"] + sl_bad, slope_scan["valid_pixels"], sl_t, sl_mism,
            slope_scan["digest"] == sl_res.get("sha256") and slope_scan["total_bytes"] == sl_res.get("bytes")),
        slope_scan["files"] == 81 and not slope_scan["missing"] and slope_scan["unexpected"] == 0 and slope_scan["wrong_size"] == 0
        and exp_slope_palette_ok and slope_scan["bad_pixels"] == 0 and sl_bad == 0 and sl_mism == 0
        and slope_scan["digest"] == sl_res.get("sha256") and slope_scan["total_bytes"] == sl_res.get("bytes")
        and not (set(slope_scan["alpha_counts"].keys()) - set("class_%d" % i for i in range(1, 9)) - {"transparent"}),
        "抽样瓦片=%s" % ",".join("%d/%d/%d" % k for k in sl_sample))

    # ==================================================================
    # V08 contours
    # ==================================================================
    contours = load_json(layers_dir / "contours.geojson")
    c_feats = contours.get("features", [])
    c_errors = []
    levels = Counter()
    vcount = 0
    n_index = 0
    seen_ids = set()
    srs4326 = osr.SpatialReference()
    srs4326.ImportFromEPSG(4326)
    srs4326.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    srs32650 = osr.SpatialReference()
    srs32650.ImportFromEPSG(32650)
    srs32650.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    ct_ll_utm = osr.CoordinateTransformation(srs4326, srs32650)
    dem_diffs = []
    dem_checked = 0
    lon_min, lon_max, lat_min, lat_max = 999, -999, 999, -999
    max_seg_len = 0.0
    total_len_km = 0.0
    for f in c_feats:
        p = f.get("properties", {})
        g = f.get("geometry", {})
        cid = p.get("contour_id")
        if not cid or cid in seen_ids:
            c_errors.append("bad/duplicate contour_id %s" % cid)
        seen_ids.add(cid)
        if g.get("type") != "LineString":
            c_errors.append("%s not LineString" % cid)
            continue
        cs = g.get("coordinates", [])
        if len(cs) < 2:
            c_errors.append("%s degenerate" % cid)
            continue
        try:
            elev = float(p.get("elevation_m"))
        except Exception:
            c_errors.append("%s bad elevation_m" % cid)
            continue
        if elev <= 0 or abs(elev / 25.0 - round(elev / 25.0)) > 1e-9:
            c_errors.append("%s elev %s not multiple of 25" % (cid, elev))
        should_index = int(round(elev)) % 100 == 0
        if bool(p.get("is_index")) != should_index or (p.get("kind") == "index") != should_index:
            c_errors.append("%s index/kind mismatch" % cid)
        if should_index:
            n_index += 1
        levels[int(round(elev))] += 1
        vcount += len(cs)
        prev_xy = None
        for pt in cs:
            if not (isinstance(pt, list) and len(pt) == 2):
                c_errors.append("%s bad coord" % cid)
                break
            lon, lat = float(pt[0]), float(pt[1])
            if not (117 < lon < 118 and 36 < lat < 37):
                c_errors.append("%s coord order not [lon,lat]" % cid)
                break
            if not (STUDY_BOUNDS[0] - 0.001 <= lon <= STUDY_BOUNDS[2] + 0.001 and STUDY_BOUNDS[1] - 0.001 <= lat <= STUDY_BOUNDS[3] + 0.001):
                c_errors.append("%s outside study bounds" % cid)
                break
            lon_min, lon_max = min(lon_min, lon), max(lon_max, lon)
            lat_min, lat_max = min(lat_min, lat), max(lat_max, lat)
            # DEM check at vertex (UTM bilinear)
            x, y, _ = ct_ll_utm.TransformPoint(lon, lat)
            zv = bilinear_scalar(utm_arr, utm_gt, utm_nd, x, y)
            if zv is not None:
                dem_checked += 1
                dem_diffs.append(abs(zv - elev))
            if prev_xy is not None:
                seg = math.hypot(x - prev_xy[0], y - prev_xy[1])
                max_seg_len = max(max_seg_len, seg)
                total_len_km += seg / 1000.0
            prev_xy = (x, y)
    dem_diffs = np.asarray(dem_diffs, dtype=np.float64) if dem_diffs else np.zeros(1)
    c_params = layers_by_id["contours"]["parameters"]
    add("V08", "B05 等高线几何、高程属性与 DEM 贴合独立校验",
        "410 条(计 66/首 344), 57 级 125–1525 m, 19348 顶点, 全部为 25 m 整倍数且计曲线每 100 m, 顶点 DEM 贴合 ≤0.5 m",
        "要素=%d, 计=%d, 首=%d, 级=%d(%d–%d), 顶点=%d, 错误=%d, DEM 抽样=%d max=%.3f mean=%.4f m, 最大顶点间距=%.1f m, 总长=%.1f km" % (
            len(c_feats), n_index, len(c_feats) - n_index, len(levels), min(levels) if levels else -1, max(levels) if levels else -1,
            vcount, len(c_errors), dem_checked, float(dem_diffs.max()), float(dem_diffs.mean()), max_seg_len, total_len_km),
        not c_errors and len(c_feats) == 410 and n_index == 66 and len(levels) == 57
        and min(levels) == 125 and max(levels) == 1525 and vcount == 19348
        and dem_checked >= 19000 and float(dem_diffs.max()) <= 0.5
        and c_params.get("interval_m") == 25.0 and c_params.get("index_interval_m") == 100.0
        and c_params.get("simplify_tolerance_m") == 10.0 and layers_by_id["contours"]["units"] == "m"
        and layers_by_id["contours"]["legend"][0]["feature_count"] == 66 and layers_by_id["contours"]["legend"][1]["feature_count"] == 344,
        "顶点经 EPSG:4326→32650 转回 UTM 后在 D10 30 m DEM 上双线性采样；计数: %s" % (c_errors[:3] if c_errors else "ok"))

    # ==================================================================
    # V09 hotspots recompute from location_links + sites.csv
    # ==================================================================
    stone_links = [r for r in link_rows if r["a_central_route_status"] == "included" and r["stone_map_eligible"] == "true"]
    coord_sites = defaultdict(set)
    for s in sites_rows:
        if s["lon"] != "" and s["lat"] != "":
            coord_sites[(s["lon"], s["lat"])].add(s["site_id"])
    grp = defaultdict(list)
    for r in stone_links:
        grp[(r["site_lon"], r["site_lat"])].append(r)
    site_stone = Counter(r["site_id"] for r in stone_links)
    site_rel = Counter(r["site_id"] for r in stone_links if r["reliable_elevation"] == "true")

    def primary_key(sid):
        s = sites_by_id.get(sid, {})
        return (0 if s.get("coord_grade") == "B" else 1, -site_stone.get(sid, 0), sid)

    comp_groups = {}
    for key, recs in grp.items():
        rec_sites = sorted(set(r["site_id"] for r in recs))
        all_sites = sorted(coord_sites.get(key, set(rec_sites)) | set(rec_sites))
        primary = sorted(rec_sites, key=primary_key)[0]
        inscr = [r["inscription_id"] for r in recs if r["inscription_id"]]
        n_no = sum(1 for r in recs if not r["inscription_id"])
        n = len(recs)
        cls = 5 if n >= 60 else 4 if n >= 35 else 3 if n >= 20 else 2 if n >= 10 else 1
        comp_groups[(round(float(key[0]), 6), round(float(key[1]), 6))] = {
            "lon_s": key[0], "lat_s": key[1], "records": n,
            "unique_objects": len(set(inscr)) + n_no, "unique_inscriptions": len(set(inscr)),
            "records_without_inscription_id": n_no, "reliable": sum(1 for r in recs if r["reliable_elevation"] == "true"),
            "site_ids": all_sites, "record_sites": rec_sites, "primary": primary, "class": cls,
        }
    comp_sorted = sorted(comp_groups.values(), key=lambda g: (-g["records"], g["primary"]))
    hot_geo = load_json(layers_dir / "hotspots.geojson")
    h_feats = hot_geo.get("features", [])
    h_errors = []
    if len(h_feats) != len(comp_groups):
        h_errors.append("feature count %d != groups %d" % (len(h_feats), len(comp_groups)))
    prev_n = 10 ** 9
    seen_h = set()
    for i, f in enumerate(h_feats):
        p = f["properties"]
        c = f["geometry"]["coordinates"]
        hid = p["hotspot_id"]
        if hid in seen_h:
            h_errors.append("dup %s" % hid)
        seen_h.add(hid)
        key = (round(float(c[0]), 6), round(float(c[1]), 6))
        g = comp_groups.get(key)
        if g is None:
            h_errors.append("%s no matching group" % hid)
            continue
        if p["stone_mapped_records"] != g["records"]:
            h_errors.append("%s records %s!=%s" % (hid, p["stone_mapped_records"], g["records"]))
        if p["unique_objects"] != g["unique_objects"] or p["unique_inscriptions"] != g["unique_inscriptions"] or p["records_without_inscription_id"] != g["records_without_inscription_id"]:
            h_errors.append("%s object stats mismatch" % hid)
        if p["reliable_elevation_records"] != g["reliable"]:
            h_errors.append("%s reliable %s!=%s" % (hid, p["reliable_elevation_records"], g["reliable"]))
        if p["primary_site_id"] != g["primary"]:
            h_errors.append("%s primary %s!=%s" % (hid, p["primary_site_id"], g["primary"]))
        if sorted(str(p["site_ids"]).split(";")) != g["site_ids"]:
            h_errors.append("%s site_ids mismatch" % hid)
        if int(p["class"]) != g["class"]:
            h_errors.append("%s class mismatch" % hid)
        if p["stone_mapped_records"] > prev_n:
            h_errors.append("rank order broken at %s" % hid)
        prev_n = p["stone_mapped_records"]
        if int(p["rank"]) != i + 1:
            h_errors.append("%s rank %s!=%d" % (hid, p["rank"], i + 1))
        # primary must be in record sites and primary rule consistent
        if p["primary_site_id"] not in g["record_sites"]:
            h_errors.append("%s primary not in record sites" % hid)
        if round(float(p["lon"]), 6) != key[0] or round(float(p["lat"]), 6) != key[1]:
            h_errors.append("%s lon/lat props mismatch" % hid)
    if comp_sorted:
        top0 = h_feats[0]["properties"] if h_feats else {}
        if top0.get("hotspot_id") != "HS01" or top0.get("primary_site_id") != comp_sorted[0]["primary"] or top0.get("stone_mapped_records") != comp_sorted[0]["records"]:
            h_errors.append("top hotspot mismatch")

    # hotspot_sites.csv (74 rows = all co-located sites including 0-record co-located ones)
    hs_rows = read_csv(layers_dir / "hotspot_sites.csv")
    hs_errors = []
    hs_by_id = defaultdict(list)
    for r in hs_rows:
        hs_by_id[r["hotspot_id"]].append(r)
    for f in h_feats:
        p = f["properties"]
        hid = p["hotspot_id"]
        key = (round(float(p["lon"]), 6), round(float(p["lat"]), 6))
        g = comp_groups.get(key)
        rows = hs_by_id.get(hid, [])
        if g is None or sorted(r["site_id"] for r in rows) != g["site_ids"]:
            hs_errors.append("%s rows site set mismatch" % hid)
            continue
        prims = [r for r in rows if r["is_primary"] == "true"]
        if len(prims) != 1 or prims[0]["site_id"] != g["primary"]:
            hs_errors.append("%s primary flag mismatch" % hid)
        for r in rows:
            sid = r["site_id"]
            if int(r["stone_mapped_records"]) != site_stone.get(sid, 0):
                hs_errors.append("%s/%s stone mismatch" % (hid, sid))
            if int(r["reliable_elevation_records"]) != site_rel.get(sid, 0):
                hs_errors.append("%s/%s reliable mismatch" % (hid, sid))
            if r["hotspot_id"] != hid or r["class"] != str(p["class"]) or r["rank"] != str(p["rank"]):
                hs_errors.append("%s/%s class/rank mismatch" % (hid, sid))
            if r["lon"] != g["lon_s"] or r["lat"] != g["lat_s"]:
                hs_errors.append("%s/%s coord mismatch" % (hid, sid))
    if len(hs_rows) != sum(len(g["site_ids"]) for g in comp_sorted):
        hs_errors.append("row count %d" % len(hs_rows))

    # summary json
    hsum = load_json(layers_dir / "hotspot_summary.json")
    comp_totals = {
        "hotspot_groups": len(comp_groups),
        "sites_with_stone_records": len(set(r["site_id"] for r in stone_links)),
        "sites_in_coordinate_groups": sum(len(g["site_ids"]) for g in comp_sorted),
        "stone_mapped_records": sum(g["records"] for g in comp_sorted),
        "unique_objects": sum(g["unique_objects"] for g in comp_sorted),
        "unique_inscriptions": sum(g["unique_inscriptions"] for g in comp_sorted),
        "records_without_inscription_id": sum(g["records_without_inscription_id"] for g in comp_sorted),
        "reliable_elevation_records": sum(g["reliable"] for g in comp_sorted),
        "multi_site_groups": sum(1 for g in comp_sorted if len(g["site_ids"]) > 1),
        "class_group_counts": {str(k): sum(1 for g in comp_sorted if g["class"] == k) for k in (5, 4, 3, 2, 1)},
    }
    summ_errors = []
    for k, v in comp_totals.items():
        if hsum.get("totals", {}).get(k) != v:
            summ_errors.append("summary.totals.%s %s!=%s" % (k, hsum.get("totals", {}).get(k), v))
        if manifest.get("hotspots", {}).get("totals", {}).get(k) != v:
            summ_errors.append("manifest.hotspots.totals.%s mismatch" % k)
    top_sum = hsum.get("top_hotspots", [])
    if len(top_sum) != 10:
        summ_errors.append("top_hotspots len %d" % len(top_sum))
    else:
        for i, t in enumerate(top_sum):
            if i >= len(h_feats):
                break
            p = h_feats[i]["properties"]
            for k, hk in (("hotspot_id", "hotspot_id"), ("primary_site_id", "primary_site_id"), ("primary_site_name", "primary_site_name"), ("stone_mapped_records", "stone_mapped_records"), ("class", "class")):
                if t.get(k) != p.get(hk):
                    summ_errors.append("top_hotspots[%d].%s" % (i, k))
    # sites.csv reconciliation
    sites_stone_sum = sum(int(s["linked_central_stone_mapped"] or 0) for s in sites_rows)
    sites_rel_sum = sum(int(s["linked_central_reliable_elevation"] or 0) for s in sites_rows)
    sites_stone_pos = sum(1 for s in sites_rows if int(s["linked_central_stone_mapped"] or 0) > 0)
    links_stone_n = len(stone_links)
    links_rel_n = sum(1 for r in stone_links if r["reliable_elevation"] == "true")
    links_inscr_null = sum(1 for r in stone_links if not r["inscription_id"])
    unique_inscr_all = len(set(r["inscription_id"] for r in stone_links if r["inscription_id"]))
    reconcile_ok = (
        links_stone_n == 890 and sites_stone_sum == 890 and links_rel_n == 671 and sites_rel_sum == 671
        and sites_stone_pos == 63 and links_inscr_null == 47 and unique_inscr_all == 843
        and comp_totals["stone_mapped_records"] == 890 and comp_totals["unique_objects"] == 890
        and comp_totals["records_without_inscription_id"] == 47 and comp_totals["unique_inscriptions"] == 843
        and comp_totals["reliable_elevation_records"] == 671 and comp_totals["sites_with_stone_records"] == 63
        and comp_totals["hotspot_groups"] == 46 and comp_totals["sites_in_coordinate_groups"] == 74
    )
    add("V09", "B06 碑刻热点聚合与主表对账（location_links → hotspots.geojson / hotspot_sites.csv / summary）",
        "46 组 / 63 站有记录（74 站同坐标）/ 890 记录 = 890 唯一对象（843 题刻 + 47 无号）/ 671 可靠高程，逐组与主表一致",
        "组=%d, 有记录站=%d, 同坐标站=%d, 记录=%d(links=%d, sites.csv=%d), 对象=%d, 题刻=%d+无号=%d, 可靠=%d(links=%d, sites.csv=%d), 等级=%s, 错误=%d/%d/%d" % (
            comp_totals["hotspot_groups"], comp_totals["sites_with_stone_records"], comp_totals["sites_in_coordinate_groups"],
            comp_totals["stone_mapped_records"], links_stone_n, sites_stone_sum, comp_totals["unique_objects"],
            comp_totals["unique_inscriptions"], comp_totals["records_without_inscription_id"], comp_totals["reliable_elevation_records"],
            links_rel_n, sites_rel_sum, json.dumps(comp_totals["class_group_counts"]), len(h_errors), len(hs_errors), len(summ_errors)),
        not h_errors and not hs_errors and not summ_errors and reconcile_ok and len(hs_rows) == 74,
        "; ".join((h_errors + hs_errors + summ_errors)[:4]) or "热点特征逐组、hotspot_sites.csv 逐行、summary JSON 全部一致")

    # ==================================================================
    # V10 reliability
    # ==================================================================
    rel_geo = load_json(layers_dir / "location_reliability.geojson")
    r_feats = rel_geo.get("features", [])
    positioned = [s for s in sites_rows if s["lon"] != "" and s["lat"] != ""]
    unlocated = [s for s in sites_rows if s["lon"] == "" or s["lat"] == ""]
    rel_errors = []
    if len(r_feats) != len(positioned) or len(positioned) != 111:
        rel_errors.append("feature count %d != positioned %d" % (len(r_feats), len(positioned)))
    if len(sites_rows) != 116 or len(unlocated) != 5:
        rel_errors.append("sites/unlocated counts %d/%d" % (len(sites_rows), len(unlocated)))
    if sorted(s["site_id"] for s in unlocated) != sorted(["G013", "G077", "G086", "G087", "G096"]):
        rel_errors.append("unlocated site set mismatch")
    rel_legend = {c["key"]: c for c in layers_by_id["location_reliability"]["legend"]["classes"]}
    sym_counts = Counter()
    seen_r = set()
    pos_by_id = {s["site_id"]: s for s in positioned}
    for f in r_feats:
        p = f["properties"]
        sid = p.get("site_id")
        c = f["geometry"]["coordinates"]
        if sid in seen_r:
            rel_errors.append("dup site %s" % sid)
            continue
        seen_r.add(sid)
        s = pos_by_id.get(sid)
        if s is None:
            rel_errors.append("unknown site %s" % sid)
            continue
        if abs(float(c[0]) - float(s["lon"])) > 1e-6 or abs(float(c[1]) - float(s["lat"])) > 1e-6:
            rel_errors.append("%s coord differs from sites.csv" % sid)
        if not (STUDY_BOUNDS[0] <= c[0] <= STUDY_BOUNDS[2] and STUDY_BOUNDS[1] <= c[1] <= STUDY_BOUNDS[3]):
            rel_errors.append("%s outside bounds" % sid)
        if c[0] == 0 or c[1] == 0:
            rel_errors.append("%s zero coordinate" % sid)
        grade = s["coord_grade"]
        want_class = "B_solid" if grade == "B" else "C_hollow"
        if p.get("coord_grade") != grade or p.get("reliability_class") != want_class:
            rel_errors.append("%s class/grade mismatch" % sid)
        if grade == "B" and (p.get("symbol") != "solid_circle"):
            rel_errors.append("%s symbol mismatch" % sid)
        if grade == "C" and (p.get("symbol") != "hollow_ring"):
            rel_errors.append("%s symbol mismatch" % sid)
        lg = rel_legend.get(want_class, {})
        if p.get("color") != lg.get("color") or p.get("stroke_color") != lg.get("stroke_color") or float(p.get("fill_opacity", -1)) != float(lg.get("fill_opacity", -2)) or int(p.get("radius_px", -1)) != int(lg.get("radius_px", -2)) or float(p.get("stroke_width_px", -1)) != float(lg.get("stroke_width_px", -2)):
            rel_errors.append("%s symbol style mismatch legend" % sid)
        if p.get("plotted") is not True or p.get("missing") is not False:
            rel_errors.append("%s plotted/missing flags" % sid)
        if p.get("name") != s["name"] or p.get("zone") != s["zone"] or p.get("site_type") != s["site_type"]:
            rel_errors.append("%s attrs differ from sites.csv" % sid)
        if str(p.get("linked_central_stone_mapped")) != str(s["linked_central_stone_mapped"]):
            rel_errors.append("%s linked stone mismatch" % sid)
        sym_counts[want_class] += 1
    if seen_r != set(pos_by_id):
        rel_errors.append("site id set mismatch")
    if dict(sym_counts) != {"B_solid": 68, "C_hollow": 43}:
        rel_errors.append("symbol counts %s" % dict(sym_counts))

    unloc_rows = read_csv(layers_dir / "location_reliability_unlocated.csv")
    unloc_errors = []
    if sorted(r["site_id"] for r in unloc_rows) != sorted(s["site_id"] for s in unlocated):
        unloc_errors.append("unlocated csv set mismatch")
    unloc_by_id = {r["site_id"]: r for r in unloc_rows}
    for s in unlocated:
        r = unloc_by_id.get(s["site_id"])
        if not r:
            continue
        if r.get("plotted") != "false" or r.get("missing_rule") != "no_coordinate_not_plotted":
            unloc_errors.append("%s flags" % s["site_id"])
        if "no coordinate" not in r.get("missing_reason", ""):
            unloc_errors.append("%s missing_reason" % s["site_id"])
        if any(str(v).strip() in ("0", "0.0", "0,0") for k, v in r.items() if k in ("lon", "lat", "site_lon", "site_lat")):
            unloc_errors.append("%s pseudo zero coordinate" % s["site_id"])
        for col in ("coord_grade", "coord_quality", "map_eligible"):
            if r.get(col) != s.get(col):
                unloc_errors.append("%s %s mismatch" % (s["site_id"], col))
        if r.get("elevation_m", "") != "":
            unloc_errors.append("%s elevation not empty" % s["site_id"])

    unmapped_links = [r for r in link_rows if r["a_central_route_status"] == "included" and r["map_eligible"] != "true"]
    unm_rows = read_csv(layers_dir / "location_reliability_unmapped_records.csv")
    unm_errors = []
    if len(unm_rows) != 22 or len(unmapped_links) != 22:
        unm_errors.append("unmapped count %d/%d" % (len(unm_rows), len(unmapped_links)))
    if sorted(r["source_id"] for r in unm_rows) != sorted(r["source_id"] for r in unmapped_links):
        unm_errors.append("unmapped source_id set mismatch")
    unm_by_site = Counter(r["site_id"] for r in unm_rows)
    if dict(unm_by_site) != {"G013": 18, "G044": 3, "G086": 1}:
        unm_errors.append("unmapped by site %s" % dict(unm_by_site))
    for r in unm_rows:
        if r.get("plotted") != "false" or not r.get("not_plotted_reason"):
            unm_errors.append("%s flags/reason" % r.get("source_id"))
        if any(str(v).strip() in ("0", "0.0", "0,0") for k, v in r.items() if k in ("lon", "lat", "site_lon", "site_lat")):
            unm_errors.append("%s pseudo zero coordinate" % r.get("source_id"))
    # manifest / summary consistency
    if manifest.get("reliability", {}).get("symbol_counts") != {"B_solid": 68, "C_hollow": 43}:
        rel_errors.append("manifest symbol_counts")
    if manifest.get("reliability", {}).get("unlocated_sites") != 5 or manifest.get("reliability", {}).get("unmapped_central_records") != 22:
        rel_errors.append("manifest missing counts")
    add("V10", "B08 定位可靠性图层与缺失规则（sites.csv → reliability.geojson / unlocated / unmapped）",
        "111 点位 = B_solid 68 + C_hollow 43（符号/色值/透明度与图例一致，坐标与 sites.csv 一致）；未落图 5 站（G013/G077/G086/G087/G096）；未落图中路记录 22 条（G013 18/G044 3/G086 1）；空坐标不填 0",
        "点位=%d（B=%d / C=%d）, 未落图=%d, 未落图记录=%d (G013=%d,G044=%d,G086=%d), 错误=%d/%d/%d" % (
            len(r_feats), sym_counts.get("B_solid", 0), sym_counts.get("C_hollow", 0), len(unloc_rows), len(unm_rows),
            unm_by_site.get("G013", 0), unm_by_site.get("G044", 0), unm_by_site.get("G086", 0),
            len(rel_errors), len(unloc_errors), len(unm_errors)),
        not rel_errors and not unloc_errors and not unm_errors and len(r_feats) == 111 and len(unloc_rows) == 5 and len(unm_rows) == 22,
        "; ".join((rel_errors + unloc_errors + unm_errors)[:4]) or "B_solid 实心 #2dd4bf/#0f766e r5 stroke1.5；C_hollow 空心 #fbbf24 fill_opacity0.12 stroke2；缺失规则写入 manifest.reliability.missing_rules")

    # ==================================================================
    # V11 viewshed parameters CSV + consistency with rasters/sites
    # ==================================================================
    vp_csv_path = PKG / "data" / "spatial" / "viewshed_parameters.csv"
    vp_rows = read_csv(vp_csv_path)
    vp_by_id = {r["viewpoint_id"]: r for r in vp_rows}
    vs_layer = layers_by_id["viewshed"]
    vs_params = vs_layer["parameters"]
    vp_errors = []
    if sorted(vp_by_id) != sorted(VIEWPOINTS) or len(vp_rows) != 5:
        vp_errors.append("viewpoint set %s" % sorted(vp_by_id))
    if sorted(v["viewpoint_id"] for v in vs_layer.get("variants", [])) != sorted(VIEWPOINTS):
        vp_errors.append("layer variants mismatch")
    vs_manifest_vp = {v["viewpoint_id"]: v for v in manifest.get("viewshed", {}).get("viewpoints", [])}
    csv_sha = sha256_file(vp_csv_path)
    if manifest.get("viewshed", {}).get("parameters_csv_sha256") != csv_sha or manifest.get("viewshed", {}).get("parameters_csv_bytes") != vp_csv_path.stat().st_size:
        vp_errors.append("manifest parameters_csv sha/bytes mismatch")
    vs_res_csv = resources_by_id.get("d11b-viewshed-parameters-csv", {})
    if vs_res_csv.get("sha256") != csv_sha or vs_res_csv.get("bytes") != vp_csv_path.stat().st_size:
        vp_errors.append("resource viewshed-parameters-csv sha mismatch")
    vs_rasters = {}
    vp_detail = []
    for vp in VIEWPOINTS:
        r = vp_by_id.get(vp)
        if not r:
            continue
        s = sites_by_id.get(vp)
        if not s:
            vp_errors.append("%s not in sites.csv" % vp)
            continue
        try:
            if float(r["radius_m"]) != VIEW_RADIUS:
                vp_errors.append("%s radius" % vp)
            if float(r["observer_height_m"]) != VIEW_OBS_H or float(r["target_height_m"]) != VIEW_TGT_H:
                vp_errors.append("%s heights" % vp)
            if float(r["ray_step_m"]) != VIEW_STEP or float(r["refraction_k"]) != VIEW_K or float(r["earth_radius_m"]) != VIEW_EARTH_R:
                vp_errors.append("%s step/k/R" % vp)
            if float(r["grid_resolution_m"]) != 30.0 or r["terrain_crs"] != "EPSG:32650" or r["curvature_correction"] != "yes":
                vp_errors.append("%s grid/crs/curvature" % vp)
            if float(r["lon"]) != float(s["lon"]) or float(r["lat"]) != float(s["lat"]):
                vp_errors.append("%s lon/lat != sites.csv" % vp)
            if float(r["site_elevation_m"]) != float(s["elevation_m"]):
                vp_errors.append("%s site elevation != sites.csv" % vp)
            if r["site_name"] != s["name"] or r["layer_id"] != "viewshed_%s" % vp or r["site_id"] != vp:
                vp_errors.append("%s name/layer/site mismatch" % vp)
        except Exception as exc:
            vp_errors.append("%s parse error %s" % (vp, exc))
        # UTM coordinate + ground elevation from DEM
        x, y, _ = ct_ll_utm.TransformPoint(float(s["lon"]), float(s["lat"]))
        if abs(x - float(r["utm_easting_m"])) > 0.05 or abs(y - float(r["utm_northing_m"])) > 0.05:
            vp_errors.append("%s UTM coord mismatch" % vp)
        zg = bilinear_scalar(utm_arr, utm_gt, utm_nd, x, y)
        if zg is None or abs(zg - float(r["dem_ground_m"])) > 0.01 or abs(zg + VIEW_OBS_H - float(r["observer_eye_elevation_m"])) > 0.011:
            vp_errors.append("%s ground/eye elevation mismatch (dem=%s csv=%s)" % (vp, zg, r["dem_ground_m"]))
        # raster stats vs CSV
        rp = layers_dir / "viewshed" / vp / ("viewshed_%s_utm50n.tif" % vp)
        arr, gt, proj, nd, ds = open_raster(rp)
        vs_rasters[vp] = arr
        vals = set(int(v) for v in np.unique(arr))
        vc = int((arr == 1).sum())
        ic = int((arr == 0).sum())
        nc = int((arr == ND_CLASS).sum())
        total = arr.size
        ana = vc + ic
        if arr.shape != (445, 301) or not vals <= {0, 1, ND_CLASS} or nd != ND_CLASS:
            vp_errors.append("%s raster shape/values/nodata" % vp)
        try:
            if int(r["total_cells"]) != total or int(r["visible_cells"]) != vc or int(r["invisible_cells"]) != ic or int(r["not_analyzed_cells"]) != nc:
                vp_errors.append("%s csv counts != raster" % vp)
            if int(r["analyzed_cells"]) != ana or ana + nc != total:
                vp_errors.append("%s csv analyzed mismatch" % vp)
            if abs(float(r["visible_fraction_of_analyzed"]) - round(vc / float(ana), 4)) > 1e-9:
                vp_errors.append("%s fraction mismatch" % vp)
            if abs(float(r["visible_area_km2"]) - round(vc * CELL_AREA_M2 / 1e6, 4)) > 1e-9 or abs(float(r["invisible_area_km2"]) - round(ic * CELL_AREA_M2 / 1e6, 4)) > 1e-9 or abs(float(r["not_analyzed_area_km2"]) - round(nc * CELL_AREA_M2 / 1e6, 4)) > 1e-4:
                vp_errors.append("%s area mismatch" % vp)
            if "255" not in r["not_analyzed_rule"] or "alpha=0" not in r["not_analyzed_rule"]:
                vp_errors.append("%s not_analyzed_rule text" % vp)
            if r["raster_tif"] != "data/spatial/layers/viewshed/%s/viewshed_%s_utm50n.tif" % (vp, vp) or r["tile_url_template"] != "data/spatial/layers/viewshed/%s/{z}/{x}/{y}.png" % vp:
                vp_errors.append("%s paths mismatch" % vp)
        except Exception as exc:
            vp_errors.append("%s csv numeric error %s" % (vp, exc))
        mv = vs_manifest_vp.get(vp)
        if not mv or mv.get("visible_cells") != vc or mv.get("analyzed_cells") != ana or abs(mv.get("visible_fraction_of_analyzed", -1) - round(vc / float(ana), 4)) > 1e-9:
            vp_errors.append("%s manifest.viewshed.viewpoints mismatch" % vp)
        var = next((v for v in vs_layer.get("variants", []) if v["viewpoint_id"] == vp), None)
        if not var or var.get("visible_cells") != vc or var.get("analyzed_cells") != ana or var.get("tile_url_template") != r["tile_url_template"]:
            vp_errors.append("%s layer variant mismatch" % vp)
        if var and abs(var.get("visible_fraction_of_analyzed", -1) - round(vc / float(ana), 4)) > 1e-9:
            vp_errors.append("%s layer variant fraction mismatch" % vp)
        # tile palette count consistency: raster counts vs tile counts at z14? report only
        vp_detail.append("%s vis=%d ana=%d (%.1f%%)" % (vp, vc, ana, 100.0 * vc / ana))
    params_ok = (
        vs_params.get("radius_m") == VIEW_RADIUS and vs_params.get("observer_height_m") == VIEW_OBS_H
        and vs_params.get("target_height_m") == VIEW_TGT_H and vs_params.get("ray_step_m") == VIEW_STEP
        and vs_params.get("refraction_k") == VIEW_K and vs_params.get("earth_radius_m") == VIEW_EARTH_R
        and vs_params.get("grid_resolution_m") == 30.0 and vs_params.get("viewpoint_ids") == VIEWPOINTS
    )
    add("V11", "B07 可视域参数表与 5 视点栅格统计一致性",
        "5 视点 S018/G046/S014/S010/S001；半径 5000 m、视点高/目标高 1.7 m、步长 15 m、k=0.13、R=6371000 m；CSV 统计=栅格=manifest=图层 variants",
        "; ".join(vp_detail) + "；错误=%d, params_ok=%s" % (len(vp_errors), params_ok),
        not vp_errors and params_ok and len(vp_rows) == 5,
        "; ".join(vp_errors[:4]) or "参数同时写入 manifest 图层 parameters 与 data/spatial/viewshed_parameters.csv（35 列，%d B）" % vp_csv_path.stat().st_size)

    # ==================================================================
    # V12 viewshed tiles + raster subset rewarp
    # ==================================================================
    vs_palette = palette_from_layer(vs_layer)
    exp_vs_palette_ok = sorted(vs_palette) == sorted([(1, (255, 209, 102, 255)), (0, (100, 116, 139, 150))])
    vs_scan_total_files = 0
    vs_bad_total = 0
    vs_valid_total = 0
    vs_unexpected = 0
    vs_missing = 0
    vs_size_bad = 0
    vs_digest_ok = True
    vs_rewarp_tested = 0
    vs_rewarp_mism = 0
    vs_rewarp_bad = 0
    vs_alpha_classes = set()
    for vp in VIEWPOINTS:
        sub = layers_dir / "viewshed" / vp
        scan = scan_tile_dir(sub, vs_palette, all_keys, "viewshed_%s" % vp)
        vs_scan_total_files += scan["files"]
        vs_bad_total += scan["bad_pixels"]
        vs_valid_total += scan["valid_pixels"]
        vs_unexpected += scan["unexpected"]
        vs_missing += len(scan["missing"])
        vs_size_bad += scan["wrong_size"]
        vs_alpha_classes |= set(scan["alpha_counts"].keys())
        res = resources_by_id.get("d11b-viewshed-%s-tiles" % vp, {})
        if scan["digest"] != res.get("sha256") or scan["total_bytes"] != res.get("bytes"):
            vs_digest_ok = False
        rp = layers_dir / "viewshed" / vp / ("viewshed_%s_utm50n.tif" % vp)
        sample = sample_keys_spread(all_keys, 2)
        t, mism, bad = compare_tiles_rewarp(rp, sub, vs_palette, "near", sample)
        vs_rewarp_tested += t
        vs_rewarp_mism += mism
        vs_rewarp_bad += bad
    add("V12", "B07 可视域瓦片（5×81）与 near 重采样抽样比对",
        "405 张, 256×256 RGBA, 三色调色板（可见 #ffd166 α255 / 不可见 #64748b α150 / 未分析 α0 RGB0）, 抽样 40 张逐像元一致, 包摘要=manifest",
        "张数=%d, 键缺失=%d, 异常=%d, 调色板=%s, 坏像素=%d, 有效像素=%d, alpha类别=%s, 重采样比对 %d 张 mismatch=%d, digest一致=%s" % (
            vs_scan_total_files, vs_missing, vs_unexpected + vs_size_bad, exp_vs_palette_ok, vs_bad_total, vs_valid_total,
            sorted(vs_alpha_classes), vs_rewarp_tested, vs_rewarp_mism, vs_digest_ok),
        vs_scan_total_files == 405 and vs_missing == 0 and vs_unexpected == 0 and vs_size_bad == 0 and exp_vs_palette_ok
        and vs_bad_total == 0 and vs_rewarp_bad == 0 and vs_rewarp_mism == 0 and vs_digest_ok
        and vs_alpha_classes <= {"class_1", "class_0", "transparent"},
        "调色板来自图层 legend；未分析（255）在瓦片中 alpha=0，不渲染、不计入不可见")

    # ==================================================================
    # V13 independent LOS recomputation on sampled cells
    # ==================================================================
    ccurv = (1.0 - VIEW_K) / (2.0 * VIEW_EARTH_R)
    los_errors = []
    los_total = 0
    los_agree = 0
    los_na_checked = 0
    los_na_ok = 0
    los_detail = []
    seed_base = 20261215
    for vi, vp in enumerate(VIEWPOINTS):
        r = vp_by_id[vp]
        arr = vs_rasters[vp]
        vx, vy = float(r["utm_easting_m"]), float(r["utm_northing_m"])
        z_obs = bilinear_scalar(utm_arr, utm_gt, utm_nd, vx, vy)
        eye = z_obs + VIEW_OBS_H
        rng = np.random.default_rng(seed_base + vi * 97)
        vis_idx = np.flatnonzero((arr == 1).ravel())
        inv_idx = np.flatnonzero((arr == 0).ravel())
        na_idx = np.flatnonzero((arr == ND_CLASS).ravel())
        picks = []
        if len(vis_idx):
            picks += [(int(i), 1) for i in rng.choice(vis_idx, size=min(40, len(vis_idx)), replace=False)]
        if len(inv_idx):
            picks += [(int(i), 0) for i in rng.choice(inv_idx, size=min(40, len(inv_idx)), replace=False)]
        na_picks = rng.choice(na_idx, size=min(12, len(na_idx)), replace=False) if len(na_idx) else []
        agree_vp = 0
        for flat, expect in picks:
            rr, cc = divmod(int(flat), uw)
            tx = utm_gt[0] + (cc + 0.5) * utm_gt[1]
            ty = utm_gt[3] + (rr + 0.5) * utm_gt[5]
            tz = float(utm_arr[rr, cc])
            D = math.hypot(tx - vx, ty - vy)
            K = max(1, int(math.ceil(D / VIEW_STEP)))
            visible = True
            if K > 1:
                target_abs = tz + VIEW_TGT_H - ccurv * D * D
                for j in range(1, K):
                    t = j / K
                    sm = t * D
                    zs = bilinear_scalar(utm_arr, utm_gt, utm_nd, vx + (tx - vx) * t, vy + (ty - vy) * t)
                    corr = -1e9 if zs is None else zs - ccurv * sm * sm
                    line = eye + (target_abs - eye) * t
                    if corr > line:
                        visible = False
                        break
            los_total += 1
            if int(visible) == int(expect):
                los_agree += 1
                agree_vp += 1
        for flat in na_picks:
            rr, cc = divmod(int(flat), uw)
            tx = utm_gt[0] + (cc + 0.5) * utm_gt[1]
            ty = utm_gt[3] + (rr + 0.5) * utm_gt[5]
            D = math.hypot(tx - vx, ty - vy)
            dem_valid = utm_arr[rr, cc] != utm_nd
            should_na = (D > VIEW_RADIUS) or (not dem_valid)
            los_na_checked += 1
            if should_na:
                los_na_ok += 1
            else:
                los_errors.append("%s cell(%d,%d) marked 255 but inside radius & valid DEM" % (vp, rr, cc))
        los_detail.append("%s %d/%d" % (vp, agree_vp, len(picks)))
    # also verify converse rule on all cells: 255 iff outside radius or DEM nodata (vectorized)
    rule_viol = 0
    xs_utm = utm_gt[0] + (np.arange(uw) + 0.5) * utm_gt[1]
    ys_utm = utm_gt[3] + (np.arange(uh) + 0.5) * utm_gt[5]
    XX, YY = np.meshgrid(xs_utm, ys_utm)
    dem_ok_arr = utm_arr != utm_nd
    for vp in VIEWPOINTS:
        r = vp_by_id[vp]
        dist = np.sqrt((XX - float(r["utm_easting_m"])) ** 2 + (YY - float(r["utm_northing_m"])) ** 2)
        eligible = dem_ok_arr & (dist <= VIEW_RADIUS)
        arr = vs_rasters[vp]
        rule_viol += int(((arr == ND_CLASS) == eligible).sum())
    add("V13", "B07 可视域独立视线复算（抽样 400 单元格 + 全域未分析规则）",
        "逐单元格按参数重新计算径向视线（15 m 步长、双线性、k=0.13、1.7 m/1.7 m）与栅格一致率 100%；未分析=255 当且仅当 距离>5000 m 或 DEM NoData",
        "抽样一致 %d/%d（%s）, 未分析抽样 %d/%d 符合规则, 全域 255 规则违例=%d, 错误=%d" % (
            los_agree, los_total, ", ".join(los_detail), los_na_ok, los_na_checked, rule_viol, len(los_errors)),
        los_total == 400 and los_agree == los_total and los_na_ok == los_na_checked and rule_viol == 0 and not los_errors,
        "每个视点随机抽取 40 可见 + 40 不可见单元格（固定随机种子 %d 起）独立复算，另抽 12 个 255 单元格核对规则" % seed_base)

    # ==================================================================
    # V14 global NoData / pseudo-value rules
    # ==================================================================
    nd_issues = []
    if not (set(int(v) for v in np.unique(eb)) <= set(range(1, 10)) | {ND_CLASS}):
        nd_issues.append("elevation raster unexpected values")
    if int((eb == ND_CLASS).sum()) != 0:
        nd_issues.append("elevation raster unexpected nodata")
    if not (set(int(v) for v in np.unique(sc)) <= set(range(1, 9)) | {ND_CLASS}):
        nd_issues.append("slope classes unexpected values")
    if not (np.abs(sd[~slope_valid_tif] - NODATA_TERRAIN) < 1e-6).all():
        nd_issues.append("slope float nodata not -9999")
    if (sd[slope_valid_tif] < 0).any() or (sd[slope_valid_tif] > 90).any():
        nd_issues.append("slope out of range")
    for vp in VIEWPOINTS:
        arr = vs_rasters[vp]
        if not (set(int(v) for v in np.unique(arr)) <= {0, 1, ND_CLASS}):
            nd_issues.append("%s unexpected class" % vp)
    # tiles: all scans bad pixels 0 (all 7 tile sets)
    if elev_scan["bad_pixels"] or slope_scan["bad_pixels"] or vs_bad_total:
        nd_issues.append("tile bad pixels")
    # transparent rule: enforced inside decode (alpha=0 requires RGB=0); count transparent pixels checked
    transparent_px = sum(s["alpha_counts"].get("transparent", 0) for s in (elev_scan, slope_scan))
    # no pseudo coordinates anywhere
    for f in r_feats:
        c = f["geometry"]["coordinates"]
        if c[0] == 0 and c[1] == 0:
            nd_issues.append("zero coordinate in reliability")
    for r in unloc_rows:
        if any(str(v).strip() in ("0", "0.0") for k, v in r.items() if k in ("lon", "lat")):
            nd_issues.append("zero coordinate in unlocated csv")
    if "0,0" in (layers_dir / "location_reliability_unregistered.csv").read_text(encoding="utf-8") if (layers_dir / "location_reliability_unregistered.csv").exists() else "":
        nd_issues.append("unexpected file")
    for f in h_feats:
        if int(f["properties"]["stone_mapped_records"]) <= 0:
            nd_issues.append("hotspot with zero records")
    add("V14", "NoData / 伪值全局规则",
        "高程类仅 1–9/255；坡度 Float32 NoData=-9999(1774) 且不填 0；分级 255=1774；瓦片 alpha=0 仅 RGB=0（透明像素 %d+%d 个）且坏像素 0；可视域 255 仅表示未分析；空坐标不填 0；热点记录数>0" % (
            elev_scan["alpha_counts"].get("transparent", 0), slope_scan["alpha_counts"].get("transparent", 0)),
        "违例=%d（%s）；可视域未分析不渲染（alpha=0），不计入不可见" % (len(nd_issues), "; ".join(nd_issues[:3]) or "无"),
        not nd_issues,
        "透明规则在 V05/V07/V12 逐像素执行（alpha=0 必须 RGB=0，否则计为坏像素）；可视域未分析像素透明度已在 V12 统计")

    # ==================================================================
    # V15 cross-layer consistency
    # ==================================================================
    cl_errors = []
    if manifest.get("layer_order") != EXPECTED_LAYERS:
        cl_errors.append("layer_order")
    if manifest.get("default_layer_state") != {"elevation": False, "slope": False, "contours": False, "hotspots": False, "viewshed": False, "location_reliability": False, "viewshed_viewpoint": "S018"}:
        cl_errors.append("default_layer_state")
    # tile grids identical across 7 tile layers
    grid_sets = {
        "elevation": elev_scan["keys"], "slope": slope_scan["keys"],
    }
    # use keys already computed: recompute lightweight
    for vp in VIEWPOINTS:
        ks = set()
        for p in (layers_dir / "viewshed" / vp).rglob("*.png"):
            parts = p.relative_to(layers_dir / "viewshed" / vp).with_suffix("").parts
            ks.add(tuple(int(v) for v in parts))
        grid_sets["viewshed_%s" % vp] = ks
    ref_keys = set(all_keys)
    if any(ks != ref_keys for ks in grid_sets.values()):
        cl_errors.append("tile key grid mismatch")
    # explicit parameters per layer
    ep = layers_by_id["elevation"]["parameters"]
    sp = layers_by_id["slope"]["parameters"]
    cp = layers_by_id["contours"]["parameters"]
    hp = layers_by_id["hotspots"]["parameters"]
    rp_ = layers_by_id["location_reliability"]["parameters"]
    if not (ep.get("breaks_m") == ELEV_BREAKS and ep.get("class_count") == 9 and ep.get("nodata_value") == 255 and ep.get("resample") == "mode"):
        cl_errors.append("elevation parameters")
    if not (sp.get("breaks_deg") == SLOPE_BREAKS and sp.get("class_count") == 8 and sp.get("units") == "degree" and "Horn" in sp.get("method", "") and sp.get("grid_resolution_m") == 30.0 and sp.get("resample") == "mode"):
        cl_errors.append("slope parameters")
    if not (cp.get("interval_m") == 25.0 and cp.get("index_interval_m") == 100.0 and cp.get("simplify_tolerance_m") == 10.0 and cp.get("feature_count") == 410):
        cl_errors.append("contour parameters")
    if not ("a_central_route_status=included" in hp.get("record_filter", "") and "stone_map_eligible=true" in hp.get("record_filter", "") and hp.get("count_field") == "stone_mapped_records" and [c["min_records"] for c in layers_by_id["hotspots"]["legend"]] == [60, 35, 20, 10, 1] and [c["color"] for c in layers_by_id["hotspots"]["legend"]] == ["#dc2626", "#f97316", "#f59e0b", "#fbbf24", "#fde68a"]):
        cl_errors.append("hotspot parameters/legend")
    if not (rp_.get("symbol_counts") == {"B_solid": 68, "C_hollow": 43} and rp_.get("positioned_sites") == 111 and rp_.get("total_sites") == 116 and rp_.get("unlocated_sites") == 5 and rp_.get("unmapped_central_records") == 22):
        cl_errors.append("reliability parameters")
    # contours GeoJSON URL exists, hotspots GeoJSON etc
    for lid, capkey in (("contours", "data_url"), ("hotspots", "data_url"), ("hotspots", "summary_url"), ("hotspots", "sites_csv_url"), ("location_reliability", "data_url"), ("location_reliability", "unlocated_csv_url"), ("location_reliability", "unmapped_records_csv_url")):
        rel = layers_by_id[lid].get("capabilities", {}).get(capkey)
        if not rel or not (PKG / rel).exists():
            cl_errors.append("%s.%s missing" % (lid, capkey))
    # viewshed tile template files exist
    for vp in VIEWPOINTS:
        tpl = next(v["tile_url_template"] for v in vs_layer["variants"] if v["viewpoint_id"] == vp)
        p = PKG / tpl.replace("{z}", "11").replace("{x}", str(int(math.floor(lon2x(STUDY_BOUNDS[0], 11))))) 
        # just check directory exists
        if not (layers_dir / "viewshed" / vp).is_dir():
            cl_errors.append("viewshed dir %s" % vp)
    # bounds/common crs/vertical datum in every layer and resource
    if any(l["bounds"] != STUDY_BOUNDS for l in manifest["layers"]):
        cl_errors.append("layer bounds")
    if any(r.get("vertical_datum") not in (None, "EGM2008") for r in manifest["resources"]):
        cl_errors.append("resource vertical datum")
    add("V15", "跨图层一致性（瓦片网格 / 参数显式 / 图例 / 默认状态 / 路径）",
        "6 图层顺序 B03–B08；7 套瓦片键集合完全相同（z11 4 / z12 9 / z13 20 / z14 48 = 81）；坡度单位 degree、等高距 25 m/计曲线 100 m、视域参数、热点阈值与可靠性符号均显式且与图例一致；default_layer_state 全 false",
        "瓦片网格 z11=%d,z12=%d,z13=%d,z14=%d；grid_layers=%d；违例=%d（%s）" % (
            per_zoom_counts["11"], per_zoom_counts["12"], per_zoom_counts["13"], per_zoom_counts["14"],
            len(grid_sets), len(cl_errors), "; ".join(cl_errors[:4]) or "无"),
        not cl_errors and per_zoom_counts == {"11": 4, "12": 9, "13": 20, "14": 48},
        "网格键集合：%s" % ", ".join("%s=%d" % (k, len(v)) for k, v in grid_sets.items()))

    # ==================================================================
    # V16 outputs inventory + hashes + quality.json
    # ==================================================================
    all_files = sorted(p for p in layers_dir.rglob("*") if p.is_file())
    ext_counts = Counter(p.suffix.lower() for p in all_files)
    total_layer_bytes = sum(p.stat().st_size for p in all_files)
    non_manifest = [p for p in all_files if p.name != "manifest.json"]
    non_manifest_bytes = sum(p.stat().st_size for p in non_manifest)
    vp_csv_stat = {"bytes": vp_csv_path.stat().st_size, "sha256": csv_sha}
    quality = load_json(PKG / "docs" / "B_D11_quality.json")
    q_errors = []
    q_man = quality.get("outputs", {}).get("manifest", {})
    if q_man.get("sha256") != manifest_sha or q_man.get("bytes") != manifest_bytes:
        q_errors.append("quality manifest sha/bytes stale")
    q_tot = quality.get("outputs", {}).get("totals", {})
    if q_tot.get("tile_count") != 567 or q_tot.get("layer_files") != 582 or q_tot.get("layer_dir_bytes") != non_manifest_bytes or q_tot.get("resource_count") != 23:
        q_errors.append("quality totals mismatch: %s vs files=%d bytes=%d" % (q_tot, len(non_manifest), non_manifest_bytes))
    # check each resource file listed bytes/sha match quality outputs? verify quality.checks all pass
    q_checks = quality.get("checks", [])
    if len(q_checks) != 19 or any(c.get("status") != "PASS" for c in q_checks):
        q_errors.append("quality checks not 19 PASS")
    # verify every manifest resource appears in quality.outputs somewhere as {path, bytes, sha256}
    q_flat = []
    def walk(o):
        if isinstance(o, dict):
            if "path" in o and "sha256" in o and "bytes" in o:
                q_flat.append((o["path"], o["bytes"], o["sha256"]))
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(quality.get("outputs", {}))
    q_flat.append((str(layers_dir.relative_to(PKG)).replace("\\", "/") + "/manifest.json", manifest_bytes, manifest_sha))
    q_flat.append(("data/spatial/viewshed_parameters.csv", vp_csv_stat["bytes"], vp_csv_stat["sha256"]))
    q_map = {p: (b, h) for p, b, h in q_flat}
    for r in manifest["resources"]:
        rel = r["relative_path"]
        if (PKG / rel).is_file():
            if rel not in q_map or q_map[rel] != (r["bytes"], r["sha256"]):
                q_errors.append("quality outputs missing/stale %s" % rel)
    add("V16", "输出文件清单、字节汇总与质量报告哈希",
        "layers 目录 583 文件 = 567 PNG + 8 TIF + 8 其他（含 manifest.json）；quality.json 19/19 PASS 且 manifest/资源哈希与磁盘一致",
        "文件=%d（PNG %d / TIF %d / CSV %d / GeoJSON %d / JSON %d）, 总字节=%d, 非 manifest 文件=%d/%d B, quality checks=%d/%d, 问题=%d" % (
            len(all_files), ext_counts.get(".png", 0), ext_counts.get(".tif", 0), ext_counts.get(".csv", 0),
            ext_counts.get(".geojson", 0), ext_counts.get(".json", 0), total_layer_bytes,
            len(non_manifest), non_manifest_bytes, sum(1 for c in q_checks if c.get("status") == "PASS"), len(q_checks), len(q_errors)),
        len(all_files) == 583 and ext_counts.get(".png") == 567 and ext_counts.get(".tif") == 8
        and len(non_manifest) == 582 and not q_errors,
        "; ".join(q_errors[:4]) or "manifest.json %d B sha256=%s；viewshed_parameters.csv %d B" % (manifest_bytes, manifest_sha, vp_csv_stat["bytes"]))

    total = len(checks)
    passed = sum(1 for c in checks if c["status"] == "PASS")
    failed = total - passed
    out = {
        "release": "B_D11_layers_validation",
        "date": TODAY,
        "package": "D11_B",
        "validator": "scripts/spatial/validate_layers.py",
        "environment": {
            "python": sys.version.split()[0],
            "gdal": gdal.__version__,
            "numpy": np.__version__,
            "input_root": str(input_root.name),
            "schema": str(schema_path.relative_to(WS)) if schema_path and str(schema_path).startswith(str(WS)) else (schema_path.name if schema_path else None),
            "schema_sha256": sha256_file(schema_path) if schema_path else None,
        },
        "inputs": input_info,
        "outputs": {
            "manifest": {"path": "data/spatial/layers/manifest.json", "bytes": manifest_bytes, "sha256": manifest_sha},
            "viewshed_parameters_csv": {"path": "data/spatial/viewshed_parameters.csv", **vp_csv_stat},
            "layer_files": len(all_files),
            "layer_dir_bytes": total_layer_bytes,
            "ext_counts": dict(ext_counts),
        },
        "summary": {"total": total, "pass": passed, "fail": failed},
        "checks": checks,
        "headline": {
            "layers": 6,
            "resources": 23,
            "tiles_total": 567,
            "tile_bytes_total": elev_scan["total_bytes"] + slope_scan["total_bytes"] + sum(
                resources_by_id["d11b-viewshed-%s-tiles" % vp]["bytes"] for vp in VIEWPOINTS),
            "elevation_valid_pixels": sum(elev_counts.values()),
            "slope_valid_pixels": int(slope_valid_tif.sum()),
            "slope_mean_deg": slope_stats["mean"],
            "contour_features": len(c_feats),
            "contour_vertices": vcount,
            "hotspot_groups": comp_totals["hotspot_groups"],
            "hotspot_records": comp_totals["stone_mapped_records"],
            "hotspot_unique_objects": comp_totals["unique_objects"],
            "reliability_points": len(r_feats),
            "reliability_B_solid": sym_counts.get("B_solid", 0),
            "reliability_C_hollow": sym_counts.get("C_hollow", 0),
            "viewshed": {vp: {"visible_cells": int((vs_rasters[vp] == 1).sum()), "analyzed_cells": int((vs_rasters[vp] != ND_CLASS).sum())} for vp in VIEWPOINTS},
            "los_sampled": {"total": los_total, "agree": los_agree},
            "tile_rewarp_sampled": {"elevation": ev_t, "slope": sl_t, "viewshed": vs_rewarp_tested, "mismatch_pixels": ev_mism + sl_mism + vs_rewarp_mism},
        },
        "elapsed_seconds": round(time.time() - t_start, 2),
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("\nSUMMARY: %d/%d PASS, %d FAIL (%.1fs) -> %s" % (passed, total, failed, out["elapsed_seconds"], out_path))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
