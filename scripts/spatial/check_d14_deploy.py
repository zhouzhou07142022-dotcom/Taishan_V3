#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D14-B 冻结资产 / 部署资源 / 许可署名 / NoData / 边界 检查脚本。

对应 D14 指南 §5.6：
  (1) 冻结空间表、图层清单及地形资源，保留源数据及生成脚本  → FRZ-01..06
  (2) 公开部署环境的瓦片及图层地址、许可署名、NoData 和边界  → DEP-01..05 / LIC-01..05 / ND-01..06 / BND-01..05
  (4) 独立资源包可重载（本地子路径 HTTP 模拟 + 可选 --base-url 远端复检）

设计原则：
- 只读：不修改任何交付文件，只在 evidence/ 写入检查 JSON 与终端日志；
- 独立实现：不 import 任何生成脚本或 JS 模块，自行解析 PNG / GeoTIFF / GeoJSON / 清单；
- 相对路径自包含：包内 `data/`、`assets/`、`modules/` 全部挂在模拟部署前缀
  `/public/taishan/` 下逐一请求并核对字节与 SHA-256，验证无工作区绝对路径依赖；
- 需要 GDAL + numpy 的 Python（QGIS Python 3.12 可用）。

用法：
    python scripts/spatial/check_d14_deploy.py [--base-url https://example.org/taishan/]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import http.server
import json
import math
import re
import struct
import sys
import threading
import zlib
from collections import Counter, OrderedDict
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlparse
from urllib.request import urlopen

import numpy as np
from osgeo import gdal, osr

gdal.UseExceptions()
osr.UseExceptions()

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DATE = "2026-12-20"
VERSION = "B_D14_deploy_check_v1.1"
SCRIPT_REL = "D14_B/scripts/spatial/check_d14_deploy.py"
PKG = Path(__file__).resolve().parents[2]          # .../D14_B
WS = PKG.parent
OUT_JSON = PKG / "evidence" / "B_D14_deploy_check.json"
OUT_TXT = PKG / "evidence" / "B_D14_deploy_check_terminal.txt"

STUDY = [117.06, 36.165, 117.16, 36.285]
ZOOMS = (11, 12, 13, 14)
TILE_SIZE = 256
PUBLIC_PREFIX = "/public/taishan/"

# ---- 冻结版本 / 期望常量（与 D10–D13 交付一致） --------------------------------
EXPECT_LAYERS_VERSION = "B_D12_layers_v1.1"
EXPECT_LAYERS_RELEASE = "B_D12_v1.0"
EXPECT_LAYER_RESOURCES = 23
EXPECT_TERRAIN_VERSION = "B_D10_terrain_v1.0"
EXPECT_TERRAIN_RELEASE = "B_D10_v1.0"
EXPECT_TERRAIN_RESOURCES = 4
EXPECT_TERRAIN_BYTES = 4126421
EXPECT_TERRAIN_DIGEST = "44c320208b0dd6bf8492974a53b9f8a90ac9737f9b2b0dfcd5e28ee5c870d6fc"
EXPECT_TILE_KEYS_PER_PACKAGE = 81
EXPECT_TILE_PACKAGES = 7
EXPECT_TERRAIN_TILES = 81

FROZEN_FILES = OrderedDict([
    ("data/spatial/location_links.csv", (776814, "1814bc187f60a5b33ac1cfd7e35bf66ef287e8d894bbde666a506098ca4d2723")),
    ("data/spatial/sites.csv", (29537, "20e9674394da735f86b0460f5d0bb5596a7fb8d5161a040d6a32370ad20b9b5a")),
    ("data/spatial/sites.geojson", (130201, "750d9d6866d30fa3732bb81f7ec630eaeeaa018c25ccee5f6f472575d14a5ee6")),
    ("data/spatial/location_quality.csv", (440240, "e183d4f57aebc343b8ed9e8e892dbacac323f3a3cefc4e797dedbb8b0acb212c")),
    ("data/spatial/viewshed_parameters.csv", (3407, "e73a3e610d40e214b35e293a36a730e68fe7bd900862b1c09b31d7c8e073e6ff")),
    ("data/spatial/terrain/manifest.json", (48331, "2322ff158540e6c7b0dc01aaca3c40bb126676e7b2b7878e239e467359ddfe39")),
    ("data/spatial/crossfilter/spatial_model.json", (1508178, "b6b64359e38331d6a36e1ad2bafde578a2af662a5c58e6c389f20929485bbc67")),
    ("data/spatial/crossfilter/inputs/period_dictionary.json", (972402, "d488ca9ab74e60497e75b1fb62e4a19948a81086d8a00a4c97c950892a99a5c1")),
    ("data/spatial/crossfilter/inputs/inscription_themes.csv", (443582, "e8f4d13f9fddcbfc5e41775a4f02b43c522a8c7fde98cb2d8bc4d9c907135fb4")),
    ("docs/B_D13_spatial_counts.json", (373619, "119775b0032e9656b91b2eb2767c8f5ba26a1f88ef28b8d4d81dcff723d0c750")),
    ("modules/spatial/crossfilter/index.js", (35905, "8e4d2e45b01be08d14cc3391a0df7dc54d47f9d48069967d328c46f69782cb2f")),
    ("modules/spatial/layers/index.js", (73892, "098fa64bc2df613d7191b885af6bd33b28621e3702a0f0a5b8c7f36de8d731e1")),
    ("modules/spatial/terrain/index.js", (23962, "dcfabe3efe0c502d2031986000ad132702c754ae2c1a812e22e8bab0551496d4")),
    ("modules/spatial/layers/vendor/maplibre-gl.js", (1060736, "e9981d3455ab05bc493f11b7ec16148d4445335722dc1f48effb8abccf896db9")),
    ("modules/spatial/layers/vendor/maplibre-gl.css", (70024, "ab1e70d59ec40465bae7e7030da2f3ccf28133fd502e62bd598eefbadfd7a732")),
    ("modules/spatial/layers/vendor/maplibre-gl.LICENSE.txt", (5984, "ee5fc05a0677eaf69601d2c7db0d9ecd6cc27c3abc1d0733bc9ed34707cf8ef2")),
])

EXPECT_MODULE_VERSIONS = {
    "modules/spatial/crossfilter/index.js": "1.0.0-d13",
    "modules/spatial/layers/index.js": "1.2.0-d13",
    "modules/spatial/terrain/index.js": "1.0.0-d10",
}

RETAINED_SCRIPTS = [
    "build_terrain.py",            # D10 地形生成
    "check_terrain_fit.py",        # D10 站点高程拟合
    "build_d10_spatial.py",        # D10 空间表
    "validate_d10_spatial.py",     # D10 空间表校验
    "build_layers.py",             # D11 六图层生成
    "validate_layers.py",          # D11 六图层独立校验
    "validate_d12_layers.py",      # D12 复核
    "benchmark_d12_layers.py",     # D12 性能
    "probe_d12_tile_zoom.mjs",     # D12 瓦片缩放探测
    "build_d13_model.py",          # D13 空间模型
    "gen_d13_spatial_counts.mjs",  # D13 计数快照
    "validate_d13_crossfilter.py", # D13 独立复算
    "validate_d14_final.py",       # D14 冻结输入独立复算
    "check_d14_deploy.py",         # D14 本脚本
]

EXPECT_FEATURE_COUNTS = OrderedDict([
    ("data/spatial/layers/contours.geojson", 410),
    ("data/spatial/layers/hotspots.geojson", 46),
    ("data/spatial/layers/location_reliability.geojson", 111),
    ("data/spatial/sites.geojson", 111),
])

CTYPES = {
    ".png": "image/png",
    ".json": "application/json; charset=utf-8",
    ".geojson": "application/json; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".csv": "text/csv; charset=utf-8",
    ".tif": "image/tiff",
    ".txt": "text/plain; charset=utf-8",
}

CHECKS: list[dict] = []


# ---------------------------------------------------------------------------
# 通用工具
# ---------------------------------------------------------------------------

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def read_csv(path: Path):
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def jval(x):
    if isinstance(x, Counter):
        return {str(k): int(v) for k, v in sorted(x.items(), key=lambda kv: str(kv[0]))}
    if isinstance(x, set):
        return sorted(jval(v) for v in x) if not x else sorted((jval(v) for v in x), key=lambda v: json.dumps(v, ensure_ascii=False, sort_keys=True))
    if isinstance(x, tuple):
        return [jval(v) for v in x]
    if isinstance(x, list):
        return [jval(v) for v in x]
    if isinstance(x, dict):
        return {str(k): jval(v) for k, v in x.items()}
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating,)):
        return float(x)
    if isinstance(x, (np.bool_,)):
        return bool(x)
    return x


def add(cid: str, group: str, title: str, ok: bool, expected, actual, detail: str = ""):
    row = OrderedDict([
        ("check_id", cid),
        ("group", group),
        ("title", title),
        ("status", "PASS" if ok else "FAIL"),
        ("expected", jval(expected)),
        ("actual", jval(actual)),
        ("detail", detail),
    ])
    CHECKS.append(row)
    return ok


def add_skip(cid: str, group: str, title: str, expected, actual, detail: str = ""):
    row = OrderedDict([
        ("check_id", cid),
        ("group", group),
        ("title", title),
        ("status", "SKIP"),
        ("expected", jval(expected)),
        ("actual", jval(actual)),
        ("detail", detail),
    ])
    CHECKS.append(row)
    return True


# ---------------------------------------------------------------------------
# 独立 PNG 解码与瓦片工具
# ---------------------------------------------------------------------------

def png_header(path: Path):
    data = Path(path).read_bytes()[:33]
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    ln, tag = struct.unpack(">I4s", data[8:16])
    if tag != b"IHDR" or ln != 13:
        return None
    w, h, bitdepth, colortype, comp, filt, interlace = struct.unpack(">IIBBBBB", data[16:29])
    return {"w": w, "h": h, "bitdepth": bitdepth, "colortype": colortype, "interlace": interlace}


def read_png_rgba(path: Path) -> np.ndarray:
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


def lon2x(lon: float, z: int) -> float:
    return (lon + 180.0) / 360.0 * (2 ** z)


def lat2y(lat: float, z: int) -> float:
    r = math.radians(lat)
    return (1.0 - math.log(math.tan(r) + 1.0 / math.cos(r)) / math.pi) / 2.0 * (2 ** z)


def expected_tile_keys():
    keys = set()
    for z in ZOOMS:
        x0 = math.floor(lon2x(STUDY[0], z))
        x1 = math.floor(lon2x(STUDY[2], z))
        y0 = math.floor(lat2y(STUDY[3], z))
        y1 = math.floor(lat2y(STUDY[1], z))
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                keys.add((z, x, y))
    return keys


def ctype_for(path: Path) -> str:
    return CTYPES.get(path.suffix.lower(), "application/octet-stream")


def public_base_url() -> str:
    return "http://127.0.0.1:0"  # placeholder, real base returned by server starter


# ---------------------------------------------------------------------------
# FRZ：冻结资产
# ---------------------------------------------------------------------------

def check_freeze(man: dict, ter: dict):
    # ---- FRZ-01 图层清单与 23 项资源 ----
    problems = []
    if man.get("version") != EXPECT_LAYERS_VERSION or man.get("release") != EXPECT_LAYERS_RELEASE:
        problems.append("identity %s/%s" % (man.get("version"), man.get("release")))
    resources = man.get("resources") or []
    tile_res = [r for r in resources if r.get("url") and "{z}" in r.get("url", "")]
    tile_count = 0
    for r in resources:
        p = PKG / r["relative_path"]
        if not p.exists():
            problems.append("%s missing" % r["resource_id"])
            continue
        if p.is_file():
            if p.stat().st_size != r["bytes"] or sha256_file(p) != r["sha256"]:
                problems.append("%s file bytes/sha mismatch" % r["resource_id"])
        else:
            tiles = r.get("tiles") or []
            lines = []
            total = 0
            for t in sorted(tiles, key=lambda t: (t["z"], t["x"], t["y"])):
                tp = p / ("%d/%d/%d.png" % (t["z"], t["x"], t["y"]))
                if not tp.exists():
                    problems.append("%s tile %s missing" % (r["resource_id"], t["tile_path"]))
                    continue
                if tp.stat().st_size != t["bytes"] or sha256_file(tp) != t["sha256"]:
                    problems.append("%s tile %s bytes/sha mismatch" % (r["resource_id"], t["tile_path"]))
                total += t["bytes"]
                lines.append("%d/%d/%d.png %s %d\n" % (t["z"], t["x"], t["y"], t["sha256"], t["bytes"]))
            tile_count += len(tiles)
            if len(tiles) != EXPECT_TILE_KEYS_PER_PACKAGE:
                problems.append("%s tiles=%d" % (r["resource_id"], len(tiles)))
            if total != r["bytes"]:
                problems.append("%s bytes sum=%d != %d" % (r["resource_id"], total, r["bytes"]))
            if sha256_bytes("".join(lines).encode("utf-8")) != r["sha256"]:
                problems.append("%s package digest mismatch" % r["resource_id"])
            on_disk = sorted(p.rglob("*.png"))
            if len(on_disk) != len(tiles):
                problems.append("%s on-disk png %d != tiles %d" % (r["resource_id"], len(on_disk), len(tiles)))
    actual = {
        "version": man.get("version"), "release": man.get("release"), "package": man.get("package"),
        "resources": len(resources), "tile_packages": len(tile_res), "tiles": tile_count,
        "all_resources_verified": not problems, "problems": problems,
    }
    expected = {
        "version": EXPECT_LAYERS_VERSION, "release": EXPECT_LAYERS_RELEASE, "package": "D12_B",
        "resources": EXPECT_LAYER_RESOURCES, "tile_packages": EXPECT_TILE_PACKAGES,
        "tiles": EXPECT_TILE_PACKAGES * EXPECT_TILE_KEYS_PER_PACKAGE, "all_resources_verified": True,
    }
    add("FRZ-01", "freeze", "图层清单版本与 23 项资源（567 瓦片 + 16 文件）字节/SHA-256/包摘要", not problems, expected, actual,
        "逐资源核对 manifest.resources：tile 包按 '%d/%d/%d.png <sha256> <bytes>\\n' 排序复算包摘要")

    # ---- FRZ-02 地形清单与 4 项资源 / 81 瓦片 ----
    problems = []
    tres = {r["resource_id"]: r for r in ter.get("resources") or []}
    if ter.get("version") != EXPECT_TERRAIN_VERSION or ter.get("release") != EXPECT_TERRAIN_RELEASE:
        problems.append("identity %s/%s" % (ter.get("version"), ter.get("release")))
    if len(tres) != EXPECT_TERRAIN_RESOURCES:
        problems.append("resources=%d" % len(tres))
    for rid, r in tres.items():
        p = PKG / r["relative_path"]
        if not p.exists():
            problems.append("%s missing" % rid)
            continue
        if p.is_file():
            if p.stat().st_size != r["bytes"] or sha256_file(p) != r["sha256"]:
                problems.append("%s bytes/sha mismatch" % rid)
    tiles = ter.get("tiles") or []
    lines = []
    total = 0
    tzoom = Counter()
    for t in sorted(tiles, key=lambda t: (t["z"], t["x"], t["y"])):
        tp = PKG / "assets/terrain/web_terrain_rgb" / t["tile_path"]
        if not tp.exists():
            problems.append("terrain tile %s missing" % t["tile_path"])
            continue
        if tp.stat().st_size != t["bytes"] or sha256_file(tp) != t["sha256"]:
            problems.append("terrain tile %s bytes/sha mismatch" % t["tile_path"])
        total += t["bytes"]
        tzoom[t["z"]] += 1
        lines.append("%s %s %d\n" % (t["tile_path"], t["sha256"], t["bytes"]))
    digest = sha256_bytes("".join(lines).encode("utf-8"))
    tpack = tres.get("d10b-terrain-rgb-tiles-v1", {})
    if len(tiles) != EXPECT_TERRAIN_TILES:
        problems.append("tiles=%d" % len(tiles))
    if total != EXPECT_TERRAIN_BYTES or tpack.get("bytes") != EXPECT_TERRAIN_BYTES:
        problems.append("bytes total=%d res=%s" % (total, tpack.get("bytes")))
    if digest != EXPECT_TERRAIN_DIGEST or tpack.get("sha256") != EXPECT_TERRAIN_DIGEST:
        problems.append("digest %s" % digest[:16])
    zoom_bad = []
    for z, cnt in zip(ZOOMS, (4, 9, 20, 48)):
        zs = (ter.get("zoom_summary") or {}).get(str(z), {})
        if zs.get("tile_count") != cnt or tzoom[z] != cnt:
            zoom_bad.append("z%d" % z)
        zsum = sum(t["bytes"] for t in tiles if t["z"] == z)
        if zs.get("bytes") != zsum:
            zoom_bad.append("z%d bytes" % z)
    if zoom_bad:
        problems.append("zoom_summary mismatch %s" % ",".join(zoom_bad))
    on_disk = sorted((PKG / "assets/terrain/web_terrain_rgb").rglob("*.png"))
    if len(on_disk) != len(tiles):
        problems.append("on-disk terrain png %d != tiles %d" % (len(on_disk), len(tiles)))
    actual = {
        "version": ter.get("version"), "release": ter.get("release"), "package": ter.get("package"),
        "resources": len(tres), "tiles": len(tiles), "bytes": total, "digest": digest,
        "zoom_tile_counts": {str(z): tzoom[z] for z in ZOOMS},
        "all_resources_verified": not problems, "problems": problems,
    }
    expected = {
        "version": EXPECT_TERRAIN_VERSION, "release": EXPECT_TERRAIN_RELEASE, "package": "D10_B",
        "resources": EXPECT_TERRAIN_RESOURCES, "tiles": EXPECT_TERRAIN_TILES, "bytes": EXPECT_TERRAIN_BYTES,
        "digest": EXPECT_TERRAIN_DIGEST, "zoom_tile_counts": {"11": 4, "12": 9, "13": 20, "14": 48},
        "all_resources_verified": True,
    }
    add("FRZ-02", "freeze", "地形清单与 4 项资源（DEM×2 + 81 地形瓦片 + sites.geojson）字节/SHA-256/包摘要", not problems, expected, actual,
        "D10_B 冻结地形资源随 D14 包分发：assets/terrain/**、data/spatial/sites.geojson、data/spatial/terrain/manifest.json")

    # ---- FRZ-03 冻结核心文件哈希 ----
    mismatches = []
    checked = {}
    for rel, (nbytes, digest) in FROZEN_FILES.items():
        p = PKG / rel
        if not p.exists():
            mismatches.append("%s missing" % rel)
            continue
        b = p.stat().st_size
        h = sha256_file(p)
        checked[rel] = {"bytes": b, "sha256": h}
        if b != nbytes or h != digest:
            mismatches.append("%s bytes/sha mismatch" % rel)
    expected = {"files": len(FROZEN_FILES), "matched": len(FROZEN_FILES)}
    actual = {"files": len(FROZEN_FILES), "matched": len(FROZEN_FILES) - len(mismatches), "mismatches": mismatches}
    add("FRZ-03", "freeze", "冻结核心文件哈希（D10 空间表/地形清单、D13 模型/计数、模块 1.0.0-d13/1.2.0-d13、vendor 5.24.2）",
        not mismatches, expected, actual, "sites.csv / location_links.csv / location_quality.csv / sites.geojson / spatial_model.json / B_D13_spatial_counts.json / inputs 等")

    # ---- FRZ-04 模块版本 ----
    actual_versions = {}
    for rel, exp_v in EXPECT_MODULE_VERSIONS.items():
        txt = (PKG / rel).read_text(encoding="utf-8")
        m = re.search(r"export const (?:MODULE_VERSION|CROSSFILTER_VERSION)\s*=\s*'([^']+)'", txt)
        actual_versions[rel] = m.group(1) if m else None
    ok4 = actual_versions == EXPECT_MODULE_VERSIONS
    add("FRZ-04", "freeze", "模块版本未变（crossfilter 1.0.0-d13 / layers 1.2.0-d13 / terrain 1.0.0-d10）", ok4,
        EXPECT_MODULE_VERSIONS, actual_versions, "D14 RC2 未升级模块版本：crossfilter/index.js 仅模型版本常量升级为 B_D13_spatial_model_v1.1（CROSSFILTER_VERSION 仍 1.0.0-d13）；变更清单见 FRZ-06")

    # ---- FRZ-05 生成/校验脚本保留 + 原始 DEM 不再分发 ----
    missing_scripts = []
    script_bytes = 0
    for name in RETAINED_SCRIPTS:
        p = PKG / "scripts/spatial" / name
        if not p.exists() or p.stat().st_size == 0:
            missing_scripts.append(name)
        else:
            script_bytes += p.stat().st_size
    raw_hits = [p.relative_to(PKG).as_posix() for p in PKG.rglob("*") if p.is_file() and "copernicus" in p.name.lower()]
    raw_note = (ter.get("raw_source") or {}).get("note", "")
    ok5 = (not missing_scripts) and (not raw_hits) and ("不随交付包再分发" in raw_note)
    add("FRZ-05", "freeze", "生成与校验脚本全部保留；原始 Copernicus DEM 不再分发（仅记录来源/大小/SHA-256）", ok5,
        {"scripts": len(RETAINED_SCRIPTS), "missing": [], "raw_dem_files": 0, "raw_source_note_ok": True},
        {"scripts": len(RETAINED_SCRIPTS), "missing": missing_scripts, "script_bytes": script_bytes,
         "raw_dem_files": len(raw_hits), "raw_hits": raw_hits[:5], "raw_source_note_ok": "不随交付包再分发" in raw_note},
        "scripts/spatial/ 覆盖 D10 地形/空间表、D11 六图层、D12 复核、D13 模型/计数、D14 冻结验收全部生成/校验脚本")

    # ---- FRZ-06 相对 D13_B 的变更仅限允许文件 ----
    d13 = WS / "D13_B"
    if d13.exists():
        diffs, missing = [], []
        for p in sorted(d13.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(d13).as_posix()
            q = PKG / rel
            if not q.exists():
                missing.append(rel)
            elif sha256_file(q) != sha256_file(p):
                diffs.append(rel)
        allowed = {
            # D14 v1.0 既有允许项
            "modules/spatial/layers/integration.html", "README.md", "package.json",
            # D14 RC2（v1.1）：A 端已审主题表替换后模型/计数/复算/测试/交叉筛选证据同步重生成
            "data/spatial/crossfilter/spatial_model.json",
            "docs/B_D13_spatial_counts.json",
            "modules/spatial/crossfilter/index.js",
            "scripts/spatial/build_d13_model.py",
            "scripts/spatial/gen_d13_spatial_counts.mjs",
            "scripts/spatial/validate_d13_crossfilter.py",
            "tests/B_D13_module_check.mjs",
            "tests/B_D13_crossfilter.csv",
            "evidence/B_D13_crossfilter.json",
            "evidence/B_D13_crossfilter_terminal.txt",
        }
        unexpected = [d for d in diffs if d not in allowed]
        ok6 = (not missing) and (not unexpected)
        add("FRZ-06", "freeze", "相对 D13_B：D10–D12 数据/图层/模块逐文件一致，仅 D13 模型/计数/主题输入/复算脚本与证据、integration.html、README/package.json 为 D14 允许变更",
            ok6,
            {"d13_files_compared": sum(1 for p in d13.rglob("*") if p.is_file()), "missing": [],
             "changed_allowed": sorted(allowed), "changed_unexpected": []},
            {"d13_files_compared": sum(1 for p in d13.rglob("*") if p.is_file()), "missing": missing,
             "changed": diffs, "changed_unexpected": unexpected},
            "D14 新增（assets/terrain、D10 空间表、inputs、modules/spatial/terrain、D14 文档/证据/清单）不在 D13_B 中，不参与差异比较")
    else:
        add_skip("FRZ-06", "freeze", "相对 D13_B 差异比较", "D13_B 存在", "D13_B 不存在（独立资源包场景）")

    return checked


# ---------------------------------------------------------------------------
# DEP：部署资源地址与 HTTP 可访问性
# ---------------------------------------------------------------------------

def start_http_server(root: Path, prefix: str):
    root_resolved = root.resolve()

    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def _send(self, code, body, ctype):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            try:
                self.wfile.write(body)
            except Exception:
                pass

        def do_GET(self):
            parsed = unquote(urlparse(self.path).path)
            not_found = (404, b"not found", "text/plain; charset=utf-8")
            if not parsed.startswith(prefix):
                self._send(*not_found)
                return
            rel = parsed[len(prefix):].lstrip("/")
            target = (root_resolved / rel).resolve()
            try:
                target.relative_to(root_resolved)
            except ValueError:
                self._send(*not_found)
                return
            if not target.is_file():
                self._send(*not_found)
                return
            self._send(200, target.read_bytes(), ctype_for(target))

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv, port


def check_deploy(man: dict, ter: dict, base_url: str | None):
    tile_res = [r for r in man["resources"] if r.get("url") and "{z}" in r.get("url", "")]

    # ---- DEP-01 瓦片/资源 URL 模板：相对路径、无 scheme/绝对路径/上跳 ----
    templates = [(r["resource_id"], r["url"]) for r in tile_res] + [("d10b-terrain-rgb-tiles-v1", ter["url_template"])]
    pat = re.compile(r"^(?:data|assets)/[A-Za-z0-9_./-]*\{z\}/\{x\}/\{y\}\.png$")
    bad_templates, expanded_missing = [], []
    expanded = 0
    keys = expected_tile_keys()
    for rid, u in templates:
        if (not pat.match(u)) or ".." in u or u.startswith("/") or "://" in u:
            bad_templates.append("%s=%s" % (rid, u))
            continue
        for (z, x, y) in keys:
            rel = u.replace("{z}", str(z)).replace("{x}", str(x)).replace("{y}", str(y))
            expanded += 1
            if not (PKG / rel).is_file():
                expanded_missing.append(rel)
    for r in man["resources"] + ter["resources"]:
        rp = r.get("relative_path", "")
        if rp.startswith("/") or ".." in rp or "://" in rp or not (rp.startswith("data/") or rp.startswith("assets/")):
            bad_templates.append("%s relative_path=%s" % (r.get("resource_id"), rp))
    ok = (not bad_templates) and (not expanded_missing) and len(templates) == EXPECT_TILE_PACKAGES + 1
    add("DEP-01", "deploy", "URL 模板全部为包内相对路径（data/、assets/），无 scheme/绝对路径/上跳，展开 648 瓦片均存在", ok,
        {"templates": EXPECT_TILE_PACKAGES + 1, "expanded_tiles_exist": 648, "bad": []},
        {"templates": len(templates), "expanded_tiles_exist": expanded - len(expanded_missing),
         "expanded_missing": expanded_missing[:10], "bad": bad_templates},
        "7 个图层瓦片包 + 1 个地形瓦片包；relative_path 全部以 data/ 或 assets/ 开头")

    # ---- DEP-02 集成页/模块运行时引用：相对解析存在，无工作区/本机绝对路径引用 ----
    page = PKG / "modules/spatial/layers/integration.html"
    html = page.read_text(encoding="utf-8")
    refs = set()
    for m in re.finditer(r"""(?:href|src)\s*=\s*["']([^"']+)["']""", html):
        refs.add(m.group(1))
    for m in re.finditer(r"new URL\('([^']+)',\s*import\.meta\.url\)", html):
        refs.add(m.group(1))
    resolved = []
    ref_missing = []
    for ref in sorted(refs):
        if ref.startswith(("#", "data:", "http://", "https://", "mailto:")):
            continue
        if ref.endswith("/"):
            target = (page.parent / ref).resolve()
        else:
            target = (page.parent / ref).resolve()
        exists = target.exists()
        resolved.append({"ref": ref, "exists": exists, "resolves_inside_pkg": str(target).startswith(str(PKG.resolve()))})
        if not exists or not str(target).startswith(str(PKG.resolve())):
            ref_missing.append(ref)
    scan_files = [
        "modules/spatial/layers/integration.html",
        "modules/spatial/layers/demo.html",
        "modules/spatial/layers/index.js",
        "modules/spatial/crossfilter/index.js",
        "modules/spatial/terrain/index.js",
        "modules/spatial/terrain/demo.html",
    ]
    forbid = re.compile(r"(D\d{1,2}_B|_cache_D\d|localhost|127\.0\.0\.1|file:///|[A-Za-z]:[\\/])")
    forbidden_hits = []
    for rel in scan_files:
        txt = (PKG / rel).read_text(encoding="utf-8")
        for i, line in enumerate(txt.splitlines(), 1):
            m = forbid.search(line)
            if m:
                forbidden_hits.append("%s:%d %s" % (rel, i, m.group(0)))
    ok = (not ref_missing) and (not forbidden_hits)
    add("DEP-02", "deploy", "集成页/模块引用相对解析到包内且存在；无 D1x_B / localhost / file:// / 盘符绝对路径", ok,
        {"refs_missing": [], "forbidden_hits": 0, "page_refs_checked": len(resolved)},
        {"refs_missing": ref_missing, "forbidden_hits": len(forbidden_hits), "forbidden_sample": forbidden_hits[:10],
         "page_refs_checked": len(resolved), "resolved_refs": resolved},
        "引用包括 ./vendor/*、../../../data/**、../../../assets/terrain/web_terrain_rgb/、new URL('../../../', import.meta.url)")

    # ---- DEP-03 本地子路径公开部署模拟：/public/taishan/ → D14_B 包根 ----
    srv, port = start_http_server(PKG, PUBLIC_PREFIX)
    http_summary = {}
    try:
        origin = "http://127.0.0.1:%d" % port
        base = origin + PUBLIC_PREFIX
        files = []
        for top in ("data", "assets", "modules"):
            for p in sorted((PKG / top).rglob("*")):
                if p.is_file():
                    files.append(p.relative_to(PKG).as_posix())
        by_dir = Counter()
        by_ext = Counter()
        ctype_bad = []
        sha_bad = []
        status_bad = []
        bytes_served = 0
        n200 = 0
        for rel in files:
            url = base + rel
            try:
                with urlopen(url, timeout=20) as resp:
                    code = resp.status
                    ctype = resp.headers.get("Content-Type", "")
                    data = resp.read()
            except HTTPError as e:
                code = e.code
                ctype = ""
                data = b""
            except URLError as e:
                code = -1
                ctype = ""
                data = b""
            expect_ct = ctype_for(PKG / rel)
            parts = rel.split("/")
            key = "/".join(parts[:3]) if parts[0] == "data" else "/".join(parts[:2])
            by_dir[key] += 1
            by_ext[Path(rel).suffix.lower()] += 1
            if code != 200:
                status_bad.append("%s -> %s" % (rel, code))
                continue
            n200 += 1
            bytes_served += len(data)
            if ctype.split(";")[0].strip() != expect_ct.split(";")[0].strip():
                ctype_bad.append("%s -> %s != %s" % (rel, ctype, expect_ct))
            disk = PKG / rel
            if len(data) != disk.stat().st_size or sha256_bytes(data) != sha256_file(disk):
                sha_bad.append(rel)
        # 负例：范围外瓦片 404、前缀外 404、上跳路径 404/403
        negatives = [
            ("missing_tile", base + "assets/terrain/web_terrain_rgb/14/0/0.png", (404,)),
            ("outside_prefix", origin + "/D14_B/README.md", (403, 404)),
            ("traversal", base + "%2e%2e/%2e%2e/README.md", (400, 403, 404)),
        ]
        neg_results = []
        neg_ok = True
        for name, url, allowed_codes in negatives:
            try:
                with urlopen(url, timeout=10) as resp:
                    code = resp.status
            except HTTPError as e:
                code = e.code
            except URLError:
                code = -1
            neg_results.append({"case": name, "status": code, "expected": list(allowed_codes)})
            if code not in allowed_codes:
                neg_ok = False
        # 模板展开 URL 检查（与运行时 baseUrl 拼接方式一致：baseUrl + 模板）
        tmpl_urls = []
        for rid, u in templates:
            for key in (sorted(keys)[0], sorted(keys)[-1]):
                rel = u.replace("{z}", str(key[0])).replace("{x}", str(key[1])).replace("{y}", str(key[2]))
                tmpl_urls.append((rid, base + rel, rel))
        tmpl_bad = []
        for rid, url, rel in tmpl_urls:
            try:
                with urlopen(url, timeout=10) as resp:
                    data = resp.read()
                if sha256_bytes(data) != sha256_file(PKG / rel):
                    tmpl_bad.append(rel)
            except HTTPError as e:
                tmpl_bad.append("%s -> %s" % (rel, e.code))
        http_summary = {
            "prefix": PUBLIC_PREFIX,
            "files_requested": len(files),
            "status_200": n200,
            "status_200_all": len(files) == n200,
            "bytes_served": bytes_served,
            "sha256_mismatch": sha_bad[:10],
            "content_type_mismatch": ctype_bad[:10],
            "status_bad": status_bad[:10],
            "by_dir": {k: int(v) for k, v in sorted(by_dir.items())},
            "by_ext": {k: int(v) for k, v in sorted(by_ext.items())},
            "negative_cases": neg_results,
            "negative_cases_ok": neg_ok,
            "template_expanded_urls_checked": len(tmpl_urls),
            "template_expanded_urls_bad": tmpl_bad,
        }
        ok3 = len(files) == n200 and not sha_bad and not ctype_bad and not status_bad and neg_ok and not tmpl_bad
        add("DEP-03", "deploy", "本地子路径公开部署模拟（/public/taishan/ → 包根）：data/ assets/ modules/ 全量 HTTP 200、字节/SHA-256/Content-Type 一致；越界 404",
            ok3,
            {"files_requested": len(files), "status_200": len(files), "sha256_mismatch": 0, "negative_cases_ok": True},
            {"files_requested": len(files), "status_200": n200, "bytes_served": bytes_served,
             "sha256_mismatch": len(sha_bad), "content_type_mismatch": len(ctype_bad), "negative_cases_ok": neg_ok,
             "template_expanded_urls_checked": len(tmpl_urls), "template_expanded_urls_bad": len(tmpl_bad),
             "by_dir": http_summary["by_dir"], "by_ext": http_summary["by_ext"]},
            "数据与模块全部按 manifest/页面实际使用的相对路径挂载在子路径下请求，等价于把 D14_B 内容部署到 https://host/public/taishan/")
    finally:
        srv.shutdown()
        srv.server_close()

    # ---- DEP-04 远端公开部署复检（--base-url，可选） ----
    if not base_url:
        add_skip("DEP-04", "deploy", "远端公开部署 URL 复检（--base-url）",
                 "提供公开部署 base URL 后逐项复检", "未提供公开 URL（当前交付环境离线；公开部署由 C 端上线后执行，见 docs/B_final_limitations.md）",
                 "复检方法：python scripts/spatial/check_d14_deploy.py --base-url https://<host>/<path>/；本地子路径模拟结果见 DEP-03 与浏览器重载验证 B_D14_reload_check.json")
        remote_summary = {"executed": False, "base_url": None}
    else:
        rb = base_url.rstrip("/") + "/"
        targets = ["data/spatial/layers/manifest.json", "data/spatial/terrain/manifest.json",
                   "data/spatial/crossfilter/spatial_model.json", "docs/B_D13_spatial_counts.json",
                   "modules/spatial/layers/integration.html", "modules/spatial/layers/index.js",
                   "modules/spatial/crossfilter/index.js", "modules/spatial/layers/vendor/maplibre-gl.js"]
        for r in man["resources"]:
            if not (r.get("url") and "{z}" in r.get("url", "")):
                targets.append(r["relative_path"])
        for r in ter["resources"]:
            if r.get("resource_type") != "terrain_tiles":
                targets.append(r["relative_path"])
        sampled_tiles = []
        for r in tile_res:
            ts = sorted(r.get("tiles") or [], key=lambda t: (t["z"], t["x"], t["y"]))
            if ts:
                sampled_tiles += [ts[0], ts[-1]]
        ts = sorted(ter.get("tiles") or [], key=lambda t: (t["z"], t["x"], t["y"]))
        if ts:
            sampled_tiles += [ts[0], ts[-1]]
        remote = {"executed": True, "base_url": rb, "checked": 0, "ok": 0, "bad": []}
        for rel in targets:
            url = rb + rel
            try:
                with urlopen(url, timeout=20) as resp:
                    data = resp.read()
                    code = resp.status if hasattr(resp, "status") else 200
            except (HTTPError, URLError) as e:
                remote["bad"].append("%s -> %s" % (rel, getattr(e, "code", str(e))))
                continue
            remote["checked"] += 1
            if code == 200 and sha256_bytes(data) == sha256_file(PKG / rel):
                remote["ok"] += 1
            else:
                remote["bad"].append("%s sha/status mismatch" % rel)
        # 采样瓦片
        tile_rel = []
        for r in tile_res:
            tsr = sorted(r.get("tiles") or [], key=lambda t: (t["z"], t["x"], t["y"]))
            if tsr:
                for t in (tsr[0], tsr[-1]):
                    tile_rel.append({"rel": r["url"].replace("{z}", str(t["z"])).replace("{x}", str(t["x"])).replace("{y}", str(t["y"])), "bytes": t["bytes"], "sha256": t["sha256"]})
        if ts:
            for t in (ts[0], ts[-1]):
                tile_rel.append({"rel": "assets/terrain/web_terrain_rgb/" + t["tile_path"], "bytes": t["bytes"], "sha256": t["sha256"]})
        for t in tile_rel:
            url = rb + t["rel"]
            try:
                with urlopen(url, timeout=20) as resp:
                    data = resp.read()
            except (HTTPError, URLError) as e:
                remote["bad"].append("%s -> %s" % (t["rel"], getattr(e, "code", str(e))))
                continue
            remote["checked"] += 1
            if len(data) == t["bytes"] and sha256_bytes(data) == t["sha256"]:
                remote["ok"] += 1
            else:
                remote["bad"].append("%s sha/bytes mismatch" % t["rel"])
        remote_summary = remote
        ok4r = (not remote["bad"]) and remote["checked"] > 0
        add("DEP-04", "deploy", "远端公开部署 URL 复检（manifest/模型/计数/资源文件 + 每瓦片包首末瓦片）", ok4r,
            {"checked": remote["checked"], "bad": 0}, {"base_url": rb, "checked": remote["checked"], "ok": remote["ok"], "bad": remote["bad"][:10]},
            "公开部署复检命令：python scripts/spatial/check_d14_deploy.py --base-url <公开URL>")

    # ---- DEP-05 运行时离线：无外部网络依赖（vendor 本地、无远程样式/字形/字体） ----
    app_files = scan_files
    ext_hits = []
    pat_ext = re.compile(r"(https?://|//fonts\.|@import\s+url\()")
    for rel in app_files:
        txt = (PKG / rel).read_text(encoding="utf-8")
        for i, line in enumerate(txt.splitlines(), 1):
            if re.search(r"""(?:src|href)\s*=\s*["'](?:https?:)?//""", line) or re.search(r"(glyphs|sprite)\s*:\s*['\"]https?://", line):
                ext_hits.append("%s:%d" % (rel, i))
    vendor_bad = []
    for rel, (nbytes, digest) in FROZEN_FILES.items():
        if "/vendor/" in rel:
            p = PKG / rel
            if not p.exists() or p.stat().st_size != nbytes or sha256_file(p) != digest:
                vendor_bad.append(rel)
    tv_bad = []
    for name in ("maplibre-gl.js", "maplibre-gl.css", "maplibre-gl.LICENSE.txt"):
        a = PKG / "modules/spatial/layers/vendor" / name
        b = PKG / "modules/spatial/terrain/vendor" / name
        if not a.exists() or not b.exists() or sha256_file(a) != sha256_file(b):
            tv_bad.append(name)
    html_ok = ("./vendor/maplibre-gl.js" in html) and ("./vendor/maplibre-gl.css" in html)
    ok5 = (not ext_hits) and (not vendor_bad) and (not tv_bad) and html_ok and ("attributionControl: false" in html)
    add("DEP-05", "deploy", "运行时零外部网络依赖：MapLibre 5.24.2 由 ./vendor 本地加载，无远程样式/字形/字体；页面关闭默认 attributionControl 改显式署名卡", ok5,
        {"external_refs": 0, "vendor_bad": [], "terrain_vendor_diff": [], "local_vendor_refs": True},
        {"external_refs": len(ext_hits), "external_sample": ext_hits[:5], "vendor_bad": vendor_bad,
         "terrain_vendor_diff": tv_bad, "local_vendor_refs": html_ok},
        "demo.html 同源离线；宿主 C 端样式中的远程底图由其自行提供，不属 B 端图层包")
    return http_summary, remote_summary


# ---------------------------------------------------------------------------
# LIC：许可与署名
# ---------------------------------------------------------------------------

def check_license(man: dict, ter: dict):
    # ---- LIC-01 图层清单署名与许可 ----
    att = man.get("attribution", "")
    lic = man.get("license", "")
    need_att = ["ESA / Airbus", "Copernicus DEM GLO-30", "OpenStreetMap", "ODbL"]
    att_ok = all(s in att for s in need_att)
    lic_ok = ("Copernicus DEM free licence" in lic) and ("attribution required" in lic) and ("ODbL" in lic)
    rights = Counter(r.get("rights_status") for r in man["resources"])
    r_bad = []
    for r in man["resources"]:
        for k in ("credit", "license", "rights_status", "owner", "source"):
            if not str(r.get(k) or "").strip():
                r_bad.append("%s missing %s" % (r.get("resource_id"), k))
        cr = str(r.get("credit", ""))
        if ("Copernicus" not in cr) or ("OpenStreetMap" not in cr):
            r_bad.append("%s credit incomplete" % r.get("resource_id"))
    ok = att_ok and lic_ok and not r_bad and set(rights) <= {"verified", "restricted"}
    add("LIC-01", "license", "图层清单顶层 attribution/license 与 23 项资源 credit/license/rights_status/owner/source 完整", ok,
        {"attribution_ok": True, "license_ok": True, "resource_issues": 0},
        {"attribution": att, "license": lic, "attribution_ok": att_ok, "license_ok": lic_ok,
         "rights_status": dict(rights), "resource_issues": r_bad[:10]},
        "许可：Copernicus DEM free licence (ESA/Airbus), attribution required; ODbL for OpenStreetMap-derived reference coordinates")

    # ---- LIC-02 地形清单许可与原始数据不再分发 ----
    ratt = ter.get("attribution", "")
    rlic = ter.get("license", "")
    rsrc = ter.get("source", "")
    rsurl = ter.get("source_url", "")
    need_t = ["ESA / Airbus", "Copernicus DEM GLO-30", "OpenStreetMap", "ODbL"]
    t_bad = []
    for r in ter["resources"]:
        for k in ("credit", "license", "source", "rights_status", "owner"):
            if not str(r.get(k) or "").strip():
                t_bad.append("%s missing %s" % (r.get("resource_id"), k))
    raw = ter.get("raw_source") or {}
    raw_ok = bool(raw.get("sha256")) and bool(raw.get("bytes")) and ("不随交付包再分发" in str(raw.get("note", "")))
    ok = all(s in ratt for s in need_t) and ("Copernicus DEM free licence" in rlic) and ("Copernicus DEM GLO-30" in rsrc) \
        and rsurl.startswith("https://copernicus-dem-30m.s3.amazonaws.com/") and not t_bad and raw_ok
    add("LIC-02", "license", "地形清单 attribution/license/source/source_url 完整；4 项资源署名完整；原始 DEM 记录 SHA-256 且不再分发", ok,
        {"attribution_ok": True, "license_ok": True, "resource_issues": 0, "raw_source_recorded": True},
        {"attribution": ratt, "license": rlic, "source": rsrc, "resource_issues": t_bad[:10],
         "raw_source_recorded": raw_ok, "raw_bytes": raw.get("bytes"), "raw_sha256": str(raw.get("sha256", ""))[:16]},
        "原始 Copernicus_DSM_COG_10_N36_00_E117_00_DEM.tif 46,546,418 B 仅记录来源/大小/SHA-256")

    # ---- LIC-03 集成页可见署名 + 模块写入 source attribution + vendor 许可 ----
    html = (PKG / "modules/spatial/layers/integration.html").read_text(encoding="utf-8")
    lay = (PKG / "modules/spatial/layers/index.js").read_text(encoding="utf-8")
    vjs = (PKG / "modules/spatial/layers/vendor/maplibre-gl.js").read_text(encoding="utf-8", errors="replace")[:600]
    vlic = (PKG / "modules/spatial/layers/vendor/maplibre-gl.LICENSE.txt").read_text(encoding="utf-8", errors="replace")
    parts = {
        "attribution_card": ("attribution-card" in html) and ("attribution-note" in html) and ("license-note" in html),
        "static_text": all(s in html for s in ("Copernicus DEM GLO-30", "OpenStreetMap contributors (ODbL)", "MapLibre GL JS 5.24.2", "BSD-3-Clause")),
        "dynamic_from_manifest": ("manifest.attribution" in html) and ("manifest.license" in html),
        "module_source_attribution": ("attribution: manifest.attribution || ''" in lay),
        "vendor_license": ("MapLibre" in vlic) and ("BSD" in vlic) and (len(vlic) >= 5000),
        "vendor_version": ("5.24.2" in vjs) and ("3-Clause BSD" in vjs),
    }
    ok = all(parts.values())
    add("LIC-03", "license", "集成页公开可见「许可与署名」卡片（动态取 manifest.attribution/license）；图层源 attribution 写入；vendor 许可随包", ok,
        {k: True for k in parts}, parts,
        "integration.html #attribution-card / #attribution-note / #license-note；layers/index.js buildRasterSource 写入 attribution: manifest.attribution || ''")

    # ---- LIC-04 限制与免责声明（不得把理论可视域当真实观景保证） ----
    lm = {l["layer_id"]: l.get("limitations", "") for l in man["layers"]}
    checks = {
        "viewshed_30m_dem": "30 m DEM" in lm.get("viewshed", ""),
        "viewshed_no_veg_buildings": "不含植被/建筑遮挡" in lm.get("viewshed", ""),
        "viewshed_thematic_only": "仅用于地形通视示意" in lm.get("viewshed", ""),
        "viewshed_not_replace_survey": "不替代现场勘测" in lm.get("viewshed", ""),
        "hotspots_not_actual_spacing": "不代表碑刻实际间距" in lm.get("hotspots", ""),
        "reliability_not_measured": "不代表碑刻本体实测精度" in lm.get("location_reliability", ""),
        "page_viewshed_theory": all(s in html for s in ("理论分析", "不替代现场勘测", "不构成真实观景保证")),
        "page_viewshed_legend": "仅作地形通视理论示意" in html,
        "terrain_dsm_note": "not a measured inscription elevation" in (ter["resources"][0].get("limitations", "") + ter["resources"][1].get("limitations", "")),
    }
    ok = all(checks.values())
    add("LIC-04", "license", "限制/免责文案：可视域为 30 m DEM 径向视线理论分析，不含植被/建筑遮挡，不替代现场勘测、不构成真实观景保证", ok,
        {k: True for k in checks}, checks,
        "manifest layers[viewshed].limitations + 集成页「缺值、边界与精度说明」与可视域图例；热点/可靠性/地形 DSM 限制同查")

    # ---- LIC-05 全资源权利字段覆盖 ----
    all_res = [(r.get("resource_id"), r) for r in man["resources"]] + [(r.get("resource_id"), r) for r in ter["resources"]]
    covered = 0
    for rid, r in all_res:
        if all(str(r.get(k) or "").strip() for k in ("credit", "license", "rights_status", "owner")):
            covered += 1
    ok = covered == len(all_res) == EXPECT_LAYER_RESOURCES + EXPECT_TERRAIN_RESOURCES
    add("LIC-05", "license", "图层 23 + 地形 4 = 27 项资源全部具备 credit/license/rights_status/owner", ok,
        {"resources": 27, "covered": 27}, {"resources": len(all_res), "covered": covered},
        "rights_status: thematic/derived=verified；d10b-sites-geojson=restricted（内部数据，含 OSM 派生参照坐标）")


# ---------------------------------------------------------------------------
# ND：NoData 声明、PNG 像素与地形编码
# ---------------------------------------------------------------------------

def scan_all_tiles(man: dict, ter: dict):
    pkgs = []
    for r in man["resources"]:
        if r.get("url") and "{z}" in r.get("url", ""):
            kind = "viewshed" if str(r.get("layer_id", "")).startswith("viewshed") else r.get("layer_id")
            pkgs.append({"key": r["resource_id"], "kind": kind, "root": PKG / r["relative_path"], "res": r, "tiles": r.get("tiles") or []})
    tpack = [r for r in ter["resources"] if r.get("resource_type") == "terrain_tiles"][0]
    pkgs.append({"key": tpack["resource_id"], "kind": "terrain", "root": PKG / "assets/terrain/web_terrain_rgb", "res": tpack, "tiles": ter.get("tiles") or []})
    scan = OrderedDict()
    for pk in pkgs:
        kind = pk["kind"]
        allowed = None
        if kind in ("elevation", "slope"):
            allowed = {(int(e["rgb"][0]), int(e["rgb"][1]), int(e["rgb"][2]), 255) for e in pk["res"].get("legend", []) if e.get("rgb")}
        elif kind == "viewshed":
            allowed = {tuple(int(x) for x in e["rgba"]) for e in pk["res"].get("legend", []) if e.get("rgba")}
        allowed_alpha = {0} | ({a for (_, _, _, a) in allowed} if allowed else {255})
        lookup = {(t["z"], t["x"], t["y"]): t for t in pk["tiles"]}
        st = {
            "kind": kind, "tiles": 0, "decode_errors": [],
            "header_bad": [], "alpha_values": Counter(), "alpha_other_than_expected": 0,
            "alpha0_rgb_bad": 0, "color_bad_pixels": 0, "distinct_colors": set(),
            "valid_actual": 0, "valid_manifest": 0, "valid_mismatch": [],
            "terrain_range_bad": [], "terrain_min": None, "terrain_max": None,
            "bytes_total": 0,
        }
        for (z, x, y), t in sorted(lookup.items()):
            tp = pk["root"] / ("%d/%d/%d.png" % (z, x, y))
            st["tiles"] += 1
            if not tp.exists():
                st["decode_errors"].append("%d/%d/%d missing" % (z, x, y))
                continue
            st["bytes_total"] += tp.stat().st_size
            hd = png_header(tp)
            if (not hd) or hd["w"] != TILE_SIZE or hd["h"] != TILE_SIZE or hd["bitdepth"] != 8 or hd["colortype"] != 6 or hd["interlace"] != 0:
                st["header_bad"].append("%d/%d/%d" % (z, x, y))
            try:
                arr = read_png_rgba(tp)
            except Exception as e:  # noqa: BLE001
                st["decode_errors"].append("%d/%d/%d %s" % (z, x, y, e))
                continue
            a = arr[:, :, 3]
            for val, cnt in zip(*np.unique(a, return_counts=True)):
                st["alpha_values"][int(val)] += int(cnt)
            m0 = a == 0
            if m0.any():
                st["alpha0_rgb_bad"] += int(np.count_nonzero(np.any(arr[m0][:, :3] != 0, axis=1)))
            px = arr.reshape(-1, 4)
            nz = px[px[:, 3] > 0]
            if allowed is not None and nz.size:
                uniq, counts = np.unique(nz, axis=0, return_counts=True)
                for row, cnt in zip(uniq, counts):
                    key = (int(row[0]), int(row[1]), int(row[2]), int(row[3]))
                    st["distinct_colors"].add(key)
                    if key not in allowed:
                        st["color_bad_pixels"] += int(cnt)
            if kind == "terrain":
                m1 = a == 255
                valid = int(np.count_nonzero(m1))
                if valid:
                    p = arr[m1].astype(np.uint32)
                    h = -10000.0 + (p[:, 0] * 65536.0 + p[:, 1] * 256.0 + p[:, 2]) * 0.1
                    tmin = float(h.min())
                    tmax = float(h.max())
                    st["terrain_min"] = tmin if st["terrain_min"] is None else min(st["terrain_min"], tmin)
                    st["terrain_max"] = tmax if st["terrain_max"] is None else max(st["terrain_max"], tmax)
                    if tmin < t["min_m"] - 0.1001 or tmax > t["max_m"] + 0.1001:
                        st["terrain_range_bad"].append("%d/%d/%d %.1f..%.1f vs %.1f..%.1f" % (z, x, y, tmin, tmax, t["min_m"], t["max_m"]))
            else:
                valid = int(np.count_nonzero(a > 0))
            st["valid_actual"] += valid
            st["valid_manifest"] += int(t.get("valid_pixels", 0))
            if valid != int(t.get("valid_pixels", -1)):
                st["valid_mismatch"].append("%d/%d/%d %d!=%s" % (z, x, y, valid, t.get("valid_pixels")))
        st["alpha_other_than_expected"] = int(sum(c for v, c in st["alpha_values"].items() if v not in allowed_alpha))
        scan[pk["key"]] = st
    return scan


def check_nodata(man: dict, ter: dict, scan: dict):
    layers = {l["layer_id"]: l for l in man["layers"]}

    # ---- ND-01 清单 NoData 规则声明 ----
    vs_legend = {e.get("key"): e for e in layers["viewshed"]["legend"]}
    not_an = vs_legend.get("not_analyzed", {})
    slope_p = layers["slope"]["parameters"]
    checks = {
        "elevation_nodata_255": layers["elevation"]["parameters"].get("nodata_value") == 255,
        "slope_class_nodata_255": slope_p.get("nodata_value") == 255,
        "slope_float_nodata_-9999": slope_p.get("float_nodata") == -9999.0,
        "elevation_tile_alpha0": ("alpha=0 nodata" in (man.get("tile_scheme") or {}).get("format", "")) and ("RGB=0" in (man.get("tile_scheme") or {}).get("format", "")),
        "viewshed_not_analyzed_class255_alpha0": (not_an.get("class") == 255 and not_an.get("alpha") == 0 and not_an.get("key") == "not_analyzed"),
        "manifest_nodata_rules": bool((man.get("validation") or {}).get("nodata_rules")),
        "terrain_encoding_alpha0": "alpha=0 means nodata" in ter.get("encoding", ""),
        "terrain_nodata_handling": ("alpha=0" in ter["processing"].get("nodata_handling", "")) and ("-9999" in ter["processing"].get("nodata_handling", "")),
    }
    ok = all(checks.values())
    add("ND-01", "nodata", "NoData 规则声明：图层瓦片 alpha=0/RGB=0；坡度 -9999/255；可视域未分析 cell=255→alpha=0 不计入不可见；地形 alpha=0 nodata", ok,
        {k: True for k in checks}, checks,
        "manifest.validation.nodata_rules = " + json.dumps((man.get("validation") or {}).get("nodata_rules"), ensure_ascii=False))

    # ---- ND-02 PNG 头：648 张 256×256 8-bit RGBA 非隔行 ----
    total = sum(st["tiles"] for st in scan.values())
    header_bad = []
    for key, st in scan.items():
        for b in st["header_bad"]:
            header_bad.append("%s %s" % (key, b))
    ok = (total == EXPECT_TILE_PACKAGES * 81 + EXPECT_TERRAIN_TILES) and not header_bad
    add("ND-02", "nodata", "648 张瓦片 PNG 头全部为 256×256、8-bit RGBA（color type 6）、非隔行", ok,
        {"png_tiles": 648, "header_bad": 0}, {"png_tiles": total, "header_bad": len(header_bad), "bad_sample": header_bad[:8]},
        "567 张专题图层瓦片（7 包×81）+ 81 张地形 terrain-RGB 瓦片")

    # ---- ND-03 alpha=0 ⇒ RGB=(0,0,0)；各层 alpha 取值集合受控 ----
    a0_bad = sum(st["alpha0_rgb_bad"] for st in scan.values())
    alpha_other = sum(st["alpha_other_than_expected"] for st in scan.values())
    alpha_sets = {key: sorted(st["alpha_values"].keys()) for key, st in scan.items()}
    ok = (a0_bad == 0) and (alpha_other == 0)
    add("ND-03", "nodata", "全部 648 张瓦片：alpha=0 像元 RGB 恒为 (0,0,0)；图层 alpha∈{0,255}、可视域 alpha∈{0,150,255}、地形 alpha∈{0,255}", ok,
        {"alpha0_rgb_nonzero_pixels": 0, "alpha_other_than_expected_pixels": 0},
        {"alpha0_rgb_nonzero_pixels": a0_bad, "alpha_other_than_expected_pixels": alpha_other, "alpha_sets": alpha_sets},
        "逐像素解码统计；NoData 不填 0 值、不渲染伪值")

    # ---- ND-04 调色板受控 + 每瓦片有效像元数 == manifest tiles[].valid_pixels ----
    layer_keys = [k for k, st in scan.items() if st["kind"] != "terrain"]
    color_bad = {k: scan[k]["color_bad_pixels"] for k in layer_keys}
    valid_mismatch = {k: scan[k]["valid_mismatch"][:5] for k in layer_keys}
    valid_totals = {k: [scan[k]["valid_actual"], scan[k]["valid_manifest"]] for k in layer_keys}
    palettes = {k: sorted(scan[k]["distinct_colors"]) for k in layer_keys}
    ok = all(v == 0 for v in color_bad.values()) and all(scan[k]["valid_actual"] == scan[k]["valid_manifest"] for k in layer_keys) and not any(scan[k]["decode_errors"] for k in layer_keys)
    add("ND-04", "nodata", "7 个专题瓦片包：非透明像元 RGBA 全部落在清单 legend 调色板内；逐瓦片有效像元数 == manifest tiles[].valid_pixels；合计 7 包一致", ok,
        {"color_bad_pixels": 0, "valid_pixels_mismatch": 0},
        {"color_bad_pixels": color_bad, "valid_mismatch_sample": valid_mismatch,
         "valid_actual_vs_manifest": valid_totals, "decode_errors": {k: scan[k]["decode_errors"][:3] for k in layer_keys}},
        "调色板：高程 9 级 (#3d8f63…#a64b3c)、坡度 8 级 (#d9f0c7…#6d2452)、可视域 可见 #ffd166 α255 / 不可见 #64748b α150 / 未分析 α0")

    # ---- ND-05 可视域“未分析”核算（不计入不可见） ----
    rows = read_csv(PKG / "data/spatial/viewshed_parameters.csv")
    variants = {v["viewpoint_id"]: v for v in layers["viewshed"]["variants"]}
    mvps = {v["viewpoint_id"]: v for v in (man.get("viewshed") or {}).get("viewpoints", [])}
    bad = []
    acct = {}
    for r in rows:
        vid = r["viewpoint_id"]
        total_c, an, vis, inv, na = (int(r[k]) for k in ("total_cells", "analyzed_cells", "visible_cells", "invisible_cells", "not_analyzed_cells"))
        acct[vid] = {"total": total_c, "analyzed": an, "visible": vis, "invisible": inv, "not_analyzed": na}
        if total_c != an + na or an != vis + inv:
            bad.append("%s accounting" % vid)
        if abs(float(r["visible_fraction_of_analyzed"]) - vis / an) > 5.1e-5:
            bad.append("%s fraction" % vid)
        if abs(float(r["visible_area_km2"]) - round(vis * 900.0 / 1e6, 4)) > 5.1e-5:
            bad.append("%s area" % vid)
        v = variants.get(vid, {})
        if v.get("visible_cells") != vis or v.get("analyzed_cells") != an or abs(float(v.get("visible_fraction_of_analyzed", -1)) - float(r["visible_fraction_of_analyzed"])) > 1e-9:
            bad.append("%s layer variant mismatch" % vid)
        mv = mvps.get(vid, {})
        if mv.get("visible_cells") != vis or mv.get("analyzed_cells") != an:
            bad.append("%s manifest viewshed mismatch" % vid)
        rule = r.get("not_analyzed_rule", "")
        if not ("255" in rule and "alpha=0" in rule and "not rendered" in rule):
            bad.append("%s rule text" % vid)
        if float(r.get("radius_m", 0)) != 5000.0 or float(r.get("observer_height_m", 0)) != 1.7 or float(r.get("target_height_m", 0)) != 1.7 or float(r.get("ray_step_m", 0)) != 15.0 or float(r.get("refraction_k", 0)) != 0.13:
            bad.append("%s parameters" % vid)
    vs_st = scan.get("d11b-viewshed-S001-tiles", {})
    ok = (len(rows) == 5) and not bad and (not_an.get("alpha") == 0)
    add("ND-05", "nodata", "可视域 5 视点核算：total=analyzed+not_analyzed、analyzed=visible+invisible；未分析 alpha=0 从不计为不可见；可见比例/面积与清单一致", ok,
        {"viewpoints": 5, "accounting_mismatch": 0, "not_analyzed_alpha": 0, "rule_mentions_cell255_alpha0": True},
        {"viewpoints": len(rows), "accounting_mismatch": bad, "not_analyzed_alpha": not_an.get("alpha"),
         "not_analyzed_rule": rows[0].get("not_analyzed_rule", ""), "accounting": acct},
        "not_analyzed_rule：outside 5000 m radius or DEM nodata -> cell=255; raster tile alpha=0 (not rendered, no pseudo value)")

    # ---- ND-06 地形 terrain-RGB 编码/NoData/有效像元/高程范围 ----
    st = scan["d10b-terrain-rgb-tiles-v1"]
    minv = ter["files"]["min_valid_height_m"]
    maxv = ter["files"]["max_valid_height_m"]
    ok = (st["tiles"] == 81 and not st["decode_errors"] and not st["header_bad"] and st["alpha0_rgb_bad"] == 0
          and set(st["alpha_values"].keys()) <= {0, 255}
          and st["valid_actual"] == st["valid_manifest"] and not st["valid_mismatch"]
          and not st["terrain_range_bad"]
          and st["terrain_min"] is not None and st["terrain_min"] >= minv - 0.11 and st["terrain_max"] <= maxv + 0.11)
    add("ND-06", "nodata", "地形 81 张 terrain-RGB 瓦片：alpha=0 nodata(RGB=0)；逐瓦片有效像元与 min/max 高程吻合清单；全域 121.7–1531.9 m", ok,
        {"tiles": 81, "alpha0_rgb_bad": 0, "valid_mismatch": [], "terrain_range_bad": []},
        {"tiles": st["tiles"], "alpha0_rgb_bad": st["alpha0_rgb_bad"], "alpha_values": dict(st["alpha_values"]),
         "valid_actual": st["valid_actual"], "valid_manifest": st["valid_manifest"], "valid_mismatch": st["valid_mismatch"][:5],
         "terrain_min_m": st["terrain_min"], "terrain_max_m": st["terrain_max"], "manifest_min_max": [minv, maxv],
         "terrain_range_bad": st["terrain_range_bad"][:5]},
        "height_m = -10000 + (R*65536 + G*256 + B)*0.1，EGM2008；逐瓦片解码 min/max 与清单 tiles[].min_m/max_m 容差 0.1 m（0.1 m 量化）")


# ---------------------------------------------------------------------------
# BND：边界、坐标系、GeoJSON/CSV 范围、GeoTIFF 元数据
# ---------------------------------------------------------------------------

def check_boundary(man: dict, ter: dict):
    sa = man["study_area"]
    # ---- BND-01 研究区边界一致 ----
    sets = OrderedDict([
        ("manifest.study_area", sa.get("bounds_wgs84")),
        ("terrain.bounds", ter.get("bounds")),
        ("terrain.study_area", (ter.get("study_area") or {}).get("bounds_wgs84")),
    ])
    for l in man["layers"]:
        sets["layer.%s" % l["layer_id"]] = l.get("bounds")
    set_bad = [k for k, v in sets.items() if v != STUDY]
    res_checked = 0
    res_bad = []
    utm_ref = sa.get("bounds_utm50n")
    merc_ref = sa.get("bounds_epsg3857")
    all_res = [(r.get("resource_id"), r, "layers") for r in man["resources"]] + [(r.get("resource_id"), r, "terrain") for r in ter["resources"]]
    for rid, r, src in all_res:
        b = r.get("bounds")
        if not b:
            continue
        res_checked += 1
        crs = r.get("crs", "")
        if crs == "EPSG:32650":
            if rid == "d10b-dem-utm50n-30m":
                utm_ok = all(abs(b[i] - utm_ref[i]) < 1e-6 for i in range(4))
            else:
                utm_ok = all(abs(b[i] - utm_ref[i]) < 1e-6 for i in range(4))
            if not utm_ok:
                res_bad.append("%s utm bounds" % rid)
        elif crs == "EPSG:3857":
            if abs(b[0]) <= 180 and abs(b[2]) <= 180:
                # 瓦片包 bounds 记为 WGS84 四至（crs 字段表示瓦片投影）
                if b[0] < STUDY[0] - 1e-9 or b[1] < STUDY[1] - 1e-9 or b[2] > STUDY[2] + 1e-9 or b[3] > STUDY[3] + 1e-9:
                    res_bad.append("%s bounds outside study" % rid)
            elif merc_ref and any(abs(b[i] - merc_ref[i]) > 0.01 for i in range(4)):
                res_bad.append("%s merc bounds" % rid)
        else:
            if b[0] < STUDY[0] - 1e-9 or b[1] < STUDY[1] - 1e-9 or b[2] > STUDY[2] + 1e-9 or b[3] > STUDY[3] + 1e-9:
                res_bad.append("%s bounds outside study" % rid)
    ok = (not set_bad) and (not res_bad)
    add("BND-01", "boundary", "研究区边界 [117.06, 36.165, 117.16, 36.285] 在清单/地形/6 图层/全部带 bounds 资源中一致（UTM/3857 为同范围换算）", ok,
        {"study_area_refs": len(sets), "mismatch": 0, "resource_bounds_checked": res_checked, "resource_bounds_bad": 0},
        {"study_area_refs": len(sets), "mismatch": set_bad, "resource_bounds_checked": res_checked, "resource_bounds_bad": res_bad[:10]},
        "WGS84 EPSG:4326 [lon,lat] 顺序 west,south,east,north；EGM2008 垂直基准；EPSG:3857 [13031059.592,4323348.934,13042191.541,4339908.128]；UTM50N [505380,4002240,514410,4015590]")

    # ---- BND-02 瓦片范围与边界一致 ----
    keys = expected_tile_keys()
    per_zoom = Counter(k[0] for k in keys)
    ranges = {}
    for z in ZOOMS:
        xs = sorted(set(k[1] for k in keys if k[0] == z))
        ys = sorted(set(k[2] for k in keys if k[0] == z))
        ranges[z] = {"x": [xs[0], xs[-1]], "y": [ys[0], ys[-1]], "count": len(xs) * len(ys)}
    zoom_bad = []
    for z in ZOOMS:
        zs = (ter.get("zoom_summary") or {}).get(str(z), {})
        if zs.get("x_range") != ranges[z]["x"] or zs.get("y_range") != ranges[z]["y"] or zs.get("tile_count") != ranges[z]["count"]:
            zoom_bad.append("z%d" % z)
    tile_res = [r for r in man["resources"] if r.get("url") and "{z}" in r.get("url", "")]
    pkg_bad = []
    for r in tile_res:
        ks = {(t["z"], t["x"], t["y"]) for t in (r.get("tiles") or [])}
        if ks != keys:
            pkg_bad.append("%s extra=%d missing=%d" % (r["resource_id"], len(ks - keys), len(keys - ks)))
    tks = {(t["z"], t["x"], t["y"]) for t in (ter.get("tiles") or [])}
    if tks != keys:
        pkg_bad.append("terrain extra=%d missing=%d" % (len(tks - keys), len(keys - tks)))
    ok = (len(keys) == 81) and (not zoom_bad) and (not pkg_bad) and list(per_zoom[z] for z in ZOOMS) == [4, 9, 20, 48]
    add("BND-02", "boundary", "z11–z14 XYZ 瓦片范围与边界复算一致：4/9/20/48=81 键；8 个瓦片包（7 图层 + 地形）键集合完全相同，共 648 张", ok,
        {"keys": 81, "per_zoom": {"11": 4, "12": 9, "13": 20, "14": 48}, "packages_mismatch": [], "tiles_total": 648},
        {"keys": len(keys), "per_zoom": {str(z): per_zoom[z] for z in ZOOMS}, "ranges": {str(z): ranges[z] for z in ZOOMS},
         "zoom_summary_mismatch": zoom_bad, "packages_mismatch": pkg_bad, "tiles_total": len(keys) * (len(tile_res) + 1)},
        "xyz 键由 lon2x/lat2y 按研究区四至 floor 复算；z11 x1689–1690 y802–803；z12 3379–3381/1604–1606；z13 6759–6762/3208–3212；z14 13519–13524/6417–6428")

    # ---- BND-03 GeoJSON / CSV 坐标顺序与范围 ----
    def iter_coords(geom):
        if not geom:
            return
        t = geom.get("type")
        c = geom.get("coordinates")
        if t == "Point":
            yield c
        elif t == "MultiPoint":
            for p in c:
                yield p
        elif t == "LineString":
            for p in c:
                yield p
        elif t == "MultiLineString":
            for line in c:
                for p in line:
                    yield p
        elif t == "Polygon":
            for ring in c:
                for p in ring:
                    yield p
        elif t == "MultiPolygon":
            for poly in c:
                for ring in poly:
                    for p in ring:
                        yield p

    geo_issues = []
    geo_info = OrderedDict()
    # 等高线由 DEM 整像元裁剪窗口（略大于名义研究区）派生并做 10 m 简化，允许 DEM 实际范围外扩 0.001°（约 100 m）
    dem_files = ter.get("files") or {}
    dem_ext = list((dem_files.get("dem_wgs84") or {}).get("actual_extent") or [STUDY[0], STUDY[1], STUDY[2], STUDY[3]])
    geo_window = {
        "data/spatial/layers/contours.geojson": [dem_ext[0] - 0.001, dem_ext[1] - 0.001, dem_ext[2] + 0.001, dem_ext[3] + 0.001],
    }
    for rel, exp_n in EXPECT_FEATURE_COUNTS.items():
        win = geo_window.get(rel, [STUDY[0] - 1e-6, STUDY[1] - 1e-6, STUDY[2] + 1e-6, STUDY[3] + 1e-6])
        g = load_json(PKG / rel)
        feats = g.get("features") or []
        lons, lats, npts = [], [], 0
        for f in feats:
            for pt in iter_coords(f.get("geometry")):
                npts += 1
                lons.append(pt[0])
                lats.append(pt[1])
        if len(feats) != exp_n:
            geo_issues.append("%s features %d != %d" % (rel, len(feats), exp_n))
        if npts == 0:
            geo_issues.append("%s no coordinates" % rel)
        else:
            if min(lons) < win[0] or max(lons) > win[2] or min(lats) < win[1] or max(lats) > win[3]:
                geo_issues.append("%s coords outside study" % rel)
            geo_info[rel] = {"features": len(feats), "coordinates": npts,
                             "lon_range": [round(min(lons), 7), round(max(lons), 7)],
                             "lat_range": [round(min(lats), 7), round(max(lats), 7)]}
    # 清单登记的特征数 / 符号数
    layers = {l["layer_id"]: l for l in man["layers"]}
    if layers["contours"]["parameters"].get("feature_count") != 410:
        geo_issues.append("contours params feature_count")
    if sum(e.get("feature_count", 0) for e in layers["contours"]["legend"]) != 410:
        geo_issues.append("contours legend counts")
    if (man.get("hotspots") or {}).get("totals", {}).get("hotspot_groups") != 46:
        geo_issues.append("manifest hotspots totals")
    sc = (man.get("reliability") or {}).get("symbol_counts", {})
    if sc.get("B_solid") != 68 or sc.get("C_hollow") != 43:
        geo_issues.append("manifest reliability symbol_counts")
    # CSV 坐标范围
    hs = read_csv(PKG / "data/spatial/layers/hotspot_sites.csv")
    hs_lon = [float(r["lon"]) for r in hs if r.get("lon")]
    hs_lat = [float(r["lat"]) for r in hs if r.get("lat")]
    if len(hs_lon) != len(hs) or len(hs_lat) != len(hs):
        geo_issues.append("hotspot_sites.csv empty coord")
    if min(hs_lon) < STUDY[0] - 1e-6 or max(hs_lon) > STUDY[2] + 1e-6 or min(hs_lat) < STUDY[1] - 1e-6 or max(hs_lat) > STUDY[3] + 1e-6:
        geo_issues.append("hotspot_sites.csv outside study")
    sites = read_csv(PKG / "data/spatial/sites.csv")
    s_pts = [(float(r["lon"]), float(r["lat"])) for r in sites if r.get("lon") and r.get("lat")]
    if len(s_pts) != 111:
        geo_issues.append("sites.csv positioned %d != 111" % len(s_pts))
    if any(not (STUDY[0] - 1e-6 <= lo <= STUDY[2] + 1e-6 and STUDY[1] - 1e-6 <= la <= STUDY[3] + 1e-6) for lo, la in s_pts):
        geo_issues.append("sites.csv outside study")
    model = load_json(PKG / "data/spatial/crossfilter/spatial_model.json")
    m_sites = model.get("sites") or []
    m_pts = [(s["lon"], s["lat"]) for s in m_sites if s.get("lon") is not None and s.get("lat") is not None]
    if len(m_pts) != 111 or any(not (STUDY[0] - 1e-6 <= lo <= STUDY[2] + 1e-6 and STUDY[1] - 1e-6 <= la <= STUDY[3] + 1e-6) for lo, la in m_pts):
        geo_issues.append("spatial_model sites outside study or count != 111")
    ok = not geo_issues
    add("BND-03", "boundary", "GeoJSON 与站点/热点/模型坐标均为 [经度, 纬度]（未交换）且落在研究区内；要素数 410/46/111/111 与清单一致", ok,
        {"feature_counts": {"contours": 410, "hotspots": 46, "reliability": 111, "sites": 111}, "issues": []},
        {"feature_counts": {k: v["features"] for k, v in geo_info.items()}, "issues": geo_issues,
         "csv_positioned_sites": len(s_pts), "hotspot_sites_rows": len(hs), "model_sites_positioned": len(m_pts),
         "contour_geo_window": [round(v, 6) for v in geo_window["data/spatial/layers/contours.geojson"]],
         "geo": geo_info},
        "经度范围 117.06–117.16、纬度范围 36.165–36.285；等高线覆盖 DEM 整像元裁剪窗口（117.059861–117.160139 / 36.164861–36.285139，外扩容差 0.001° 含 10 m 简化）；未落图 5 站（G013/G077/G086/G087/G096）无坐标，未填 0")

    # ---- BND-04 GeoTIFF 元数据（8 个图层栅格 + 2 个 DEM） ----
    dst4326 = osr.SpatialReference()
    dst4326.ImportFromEPSG(4326)
    dst4326.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)

    def extent_4326(epsg, gt, w, h):
        xs = [gt[0], gt[0] + w * gt[1], gt[0] + w * gt[1] + h * gt[2], gt[0] + h * gt[2]]
        ys = [gt[3], gt[3] + w * gt[4], gt[3] + w * gt[4] + h * gt[5], gt[3] + h * gt[5]]
        corners = list(zip(xs, ys))
        if epsg == "4326":
            return [min(c[0] for c in corners), min(c[1] for c in corners), max(c[0] for c in corners), max(c[1] for c in corners)]
        src = osr.SpatialReference()
        if epsg == "32650":
            src.ImportFromEPSG(32650)
        elif epsg == "3857":
            src.ImportFromEPSG(3857)
        else:
            raise ValueError("unsupported epsg %s" % epsg)
        src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        ct = osr.CoordinateTransformation(src, dst4326)
        ll = []
        for (x, y) in corners:
            lon, lat, _ = ct.TransformPoint(x, y)
            ll.append((lon, lat))
        return [min(c[0] for c in ll), min(c[1] for c in ll), max(c[0] for c in ll), max(c[1] for c in ll)]

    def in_study(ext, cov_tol=1e-3, out_tol=5e-4):
        return (ext[0] <= STUDY[0] + cov_tol and ext[1] <= STUDY[1] + cov_tol and ext[2] >= STUDY[2] - cov_tol and ext[3] >= STUDY[3] - cov_tol
                and ext[0] >= STUDY[0] - out_tol and ext[1] >= STUDY[1] - out_tol and ext[2] <= STUDY[2] + out_tol and ext[3] <= STUDY[3] + out_tol)

    rast_bad = []
    rast_info = []
    tif_res = [r for r in man["resources"] if str(r.get("relative_path", "")).endswith(".tif")]
    exp_sets = {
        "d11b-elevation-bands-raster": {1, 2, 3, 4, 5, 6, 7, 8, 9, 255},
        "d11b-slope-classes-raster": {1, 2, 3, 4, 5, 6, 7, 8, 255},
        "d11b-slope-degrees-raster": None,
    }
    for r in tif_res:
        rid = r["resource_id"]
        p = PKG / r["relative_path"]
        ds = gdal.Open(str(p))
        if ds is None:
            rast_bad.append("%s open failed" % rid)
            continue
        b = ds.GetRasterBand(1)
        arr = b.ReadAsArray()
        nd = b.GetNoDataValue()
        w, h = ds.RasterXSize, ds.RasterYSize
        gt = ds.GetGeoTransform()
        srs = osr.SpatialReference(wkt=ds.GetProjection())
        srs.AutoIdentifyEPSG()
        epsg = srs.GetAuthorityCode(None)
        dtype = gdal.GetDataTypeName(b.DataType)
        info = {"resource_id": rid, "epsg": epsg, "dtype": dtype, "size": [w, h], "nodata": nd}
        if "EPSG:" + str(epsg) != r.get("crs"):
            rast_bad.append("%s crs %s != %s" % (rid, epsg, r.get("crs")))
        if r.get("width") is not None and (w != r.get("width") or h != r.get("height")):
            rast_bad.append("%s size %dx%d != %sx%s" % (rid, w, h, r.get("width"), r.get("height")))
        if r.get("dtype") and dtype != r.get("dtype"):
            rast_bad.append("%s dtype %s != %s" % (rid, dtype, r.get("dtype")))
        exp_nd = r.get("nodata")
        if exp_nd is not None and (nd is None or abs(float(nd) - float(exp_nd)) > 1e-9):
            rast_bad.append("%s nodata %s != %s" % (rid, nd, exp_nd))
        if epsg in ("4326", "32650", "3857"):
            ext = extent_4326(str(epsg), gt, w, h)
            info["extent_4326"] = [round(v, 7) for v in ext]
            if not in_study(ext):
                rast_bad.append("%s extent outside/does not cover study %s" % (rid, [round(v, 5) for v in ext]))
        if rid in exp_sets and exp_sets[rid] is not None:
            u = set(int(v) for v in np.unique(arr))
            info["values"] = sorted(u)
            if not u <= exp_sets[rid]:
                rast_bad.append("%s values outside expected %s" % (rid, sorted(u - exp_sets[rid])))
        elif rid == "d11b-slope-degrees-raster":
            valid = arr[arr != nd]
            info["valid_range"] = [round(float(valid.min()), 4), round(float(valid.max()), 4)]
            if valid.min() < 0 or valid.max() > 90:
                rast_bad.append("%s slope range %s" % (rid, info["valid_range"]))
            smax = ((man["layers"][1].get("parameters") or {}).get("statistics_deg") or {}).get("max")
            if smax is not None and abs(float(valid.max()) - float(smax)) > 1e-3:
                rast_bad.append("%s slope max %.5f != manifest %.5f" % (rid, float(valid.max()), float(smax)))
        else:
            u = set(int(v) for v in np.unique(arr))
            info["values"] = sorted(u)
            if not u <= {0, 1, 255}:
                rast_bad.append("%s viewshed values %s" % (rid, sorted(u)))
        rast_info.append(info)

    dem_bad = []
    dem_info = []
    dem_specs = [
        ("dem_wgs84", "assets/terrain/taishan_dem_30m_wgs84.tif", "4326", 361, 433, 156313, 121.759, 1531.931),
        ("dem_utm50n", "assets/terrain/taishan_dem_30m_utm50n.tif", "32650", 301, 445, 133659, 124.382, 1529.274),
    ]
    for key, rel, epsg_exp, w_exp, h_exp, valid_exp, min_exp, max_exp in dem_specs:
        ds = gdal.Open(str(PKG / rel))
        b = ds.GetRasterBand(1)
        arr = b.ReadAsArray()
        nd = b.GetNoDataValue()
        w, h = ds.RasterXSize, ds.RasterYSize
        gt = ds.GetGeoTransform()
        srs = osr.SpatialReference(wkt=ds.GetProjection())
        srs.AutoIdentifyEPSG()
        epsg = srs.GetAuthorityCode(None)
        dtype = gdal.GetDataTypeName(b.DataType)
        valid = arr[arr != nd]
        info = {"file": key, "epsg": epsg, "dtype": dtype, "size": [w, h], "nodata": nd,
                "valid_pixels": int(valid.size), "nodata_pixels": int(arr.size - valid.size),
                "min_m": round(float(valid.min()), 3), "max_m": round(float(valid.max()), 3)}
        if epsg != epsg_exp or dtype != "Float32" or (w, h) != (w_exp, h_exp):
            dem_bad.append("%s crs/dtype/size" % key)
        if nd != -9999.0 or int(valid.size) != valid_exp:
            dem_bad.append("%s nodata/valid count %d != %d" % (key, int(valid.size), valid_exp))
        if abs(float(valid.min()) - min_exp) > 0.0011 or abs(float(valid.max()) - max_exp) > 0.0011:
            dem_bad.append("%s min/max %.3f..%.3f" % (key, float(valid.min()), float(valid.max())))
        ext = extent_4326(str(epsg), gt, w, h)
        info["extent_4326"] = [round(v, 7) for v in ext]
        if not in_study(ext):
            dem_bad.append("%s extent outside/does not cover study %s" % (key, [round(v, 5) for v in ext]))
        fstat = (ter.get("files") or {}).get(key, {})
        if fstat:
            if fstat.get("valid_pixels") is not None and int(valid.size) != int(fstat["valid_pixels"]):
                dem_bad.append("%s valid_pixels != manifest" % key)
            if fstat.get("min_m") is not None and abs(float(valid.min()) - float(fstat["min_m"])) > 0.0011:
                dem_bad.append("%s min != manifest" % key)
            if fstat.get("max_m") is not None and abs(float(valid.max()) - float(fstat["max_m"])) > 0.0011:
                dem_bad.append("%s max != manifest" % key)
        dem_info.append(info)
    ok = (not rast_bad) and (not dem_bad) and len(rast_info) == 8 and len(dem_info) == 2
    add("BND-04", "boundary", "GeoTIFF 元数据（8 图层栅格 + 2 DEM）：CRS/尺寸/类型/NoData/取值范围正确，范围覆盖研究区且不越界；DEM 有效像元与极值吻合地形清单", ok,
        {"layer_rasters": 8, "dems": 2, "issues": []},
        {"layer_rasters": len(rast_info), "dems": len(dem_info), "raster_issues": rast_bad, "dem_issues": dem_bad,
         "rasters": rast_info, "dem": dem_info},
        "elevation_bands 1..9；slope_classes 1..8+255；slope_degrees 0–57.9°；viewshed 0/1/255；DEM Float32 nodata=-9999；WGS84 裁剪窗口向外取整到整像元（117.059861–117.160139）")

    # ---- BND-05 运行时边界常量与地形源范围 ----
    html = (PKG / "modules/spatial/layers/integration.html").read_text(encoding="utf-8")
    lay = (PKG / "modules/spatial/layers/index.js").read_text(encoding="utf-8")
    m1 = re.search(r"const TERRAIN_BOUNDS = \[([^\]]+)\]", html)
    m2 = re.search(r"export const STUDY_BOUNDS = \[([^\]]+)\]", lay)
    tb = [float(x) for x in m1.group(1).split(",")] if m1 else None
    sb = [float(x) for x in m2.group(1).split(",")] if m2 else None
    checks = {
        "page_TERRAIN_BOUNDS_eq_study": tb == STUDY,
        "module_STUDY_BOUNDS_eq_study": sb == STUDY,
        "terrain_source_uses_bounds": "bounds: TERRAIN_BOUNDS.slice()" in html,
        "terrain_source_minmaxzoom": ("minzoom: 11" in html) and ("maxzoom: 14" in html),
        "module_bounds_from_manifest": "bounds: manifest.study_area?.bounds_wgs84 || STUDY_BOUNDS" in lay,
        "terrain_manifest_bounds_eq_study": ter.get("bounds") == STUDY,
    }
    ok = all(checks.values())
    add("BND-05", "boundary", "运行时边界常量一致：TERRAIN_BOUNDS / STUDY_BOUNDS = 研究区；地形源 bounds/minzoom 11/maxzoom 14；模块优先读 manifest.study_area", ok,
        {k: True for k in checks}, {**checks, "TERRAIN_BOUNDS": tb, "STUDY_BOUNDS": sb},
        "研究区 [117.06, 36.165, 117.16, 36.285] 在页面/模块/两份清单/瓦片范围/栅格范围之间闭合")


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(description="D14-B 冻结资产/部署资源/许可/NoData/边界检查")
    ap.add_argument("--base-url", default=None, help="公开部署 base URL（可选；如 https://host/taishan/）")
    args = ap.parse_args(argv)

    man = load_json(PKG / "data/spatial/layers/manifest.json")
    ter = load_json(PKG / "data/spatial/terrain/manifest.json")

    frozen_checked = check_freeze(man, ter)
    http_summary, remote_summary = check_deploy(man, ter, args.base_url)
    check_license(man, ter)
    scan = scan_all_tiles(man, ter)
    check_nodata(man, ter, scan)
    check_boundary(man, ter)

    by_group = {}
    for row in CHECKS:
        g = by_group.setdefault(row["group"], {"total": 0, "PASS": 0, "FAIL": 0, "SKIP": 0})
        g["total"] += 1
        g[row["status"]] += 1
    n_pass = sum(1 for r in CHECKS if r["status"] == "PASS")
    n_fail = sum(1 for r in CHECKS if r["status"] == "FAIL")
    n_skip = sum(1 for r in CHECKS if r["status"] == "SKIP")
    failures = [r for r in CHECKS if r["status"] == "FAIL"]

    tile_scan_summary = OrderedDict()
    for key, st in scan.items():
        tile_scan_summary[key] = {
            "kind": st["kind"], "tiles": st["tiles"], "bytes": st["bytes_total"],
            "valid_pixels_actual": st["valid_actual"], "valid_pixels_manifest": st["valid_manifest"],
            "alpha_values": dict(st["alpha_values"]), "alpha0_rgb_bad": st["alpha0_rgb_bad"],
            "color_bad_pixels": st["color_bad_pixels"],
            "distinct_colors": [list(c) for c in sorted(st["distinct_colors"])],
            "terrain_min_m": st["terrain_min"], "terrain_max_m": st["terrain_max"],
        }

    # 包内公开目录文件统计
    pub_files = []
    for top in ("data", "assets", "modules"):
        for p in sorted((PKG / top).rglob("*")):
            if p.is_file():
                pub_files.append(p)
    public_stats = {
        "dirs": ["data/", "assets/", "modules/"],
        "files": len(pub_files),
        "bytes": sum(p.stat().st_size for p in pub_files),
        "files_total_in_package": sum(1 for p in PKG.rglob("*") if p.is_file()),
        "bytes_total_in_package": sum(p.stat().st_size for p in PKG.rglob("*") if p.is_file()),
    }

    evidence = OrderedDict([
        ("version", VERSION),
        ("date", DATE),
        ("generated_at", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        ("owner", "B"),
        ("stage", "D14"),
        ("script", SCRIPT_REL),
        ("method", "独立 Python 检查：不 import 任何生成脚本/JS 模块；直接解析两份 manifest、全部 648 张 PNG 像素、10 个 GeoTIFF（GDAL）、4 个 GeoJSON、CSV/模型；以本地 HTTP 服务把包内容挂到 /public/taishan/ 子路径逐文件请求核对；可选 --base-url 复检远端公开部署"),
        ("frozen_versions", OrderedDict([
            ("layers_manifest", {"version": man.get("version"), "release": man.get("release"), "package": man.get("package"),
                                 "sha256": sha256_file(PKG / "data/spatial/layers/manifest.json"), "bytes": (PKG / "data/spatial/layers/manifest.json").stat().st_size}),
            ("terrain_manifest", {"version": ter.get("version"), "release": ter.get("release"), "package": ter.get("package"),
                                  "sha256": sha256_file(PKG / "data/spatial/terrain/manifest.json"), "bytes": (PKG / "data/spatial/terrain/manifest.json").stat().st_size}),
            ("spatial_model", {"version": "B_D13_spatial_model_v1.1", "sha256": sha256_file(PKG / "data/spatial/crossfilter/spatial_model.json"), "bytes": (PKG / "data/spatial/crossfilter/spatial_model.json").stat().st_size}),
            ("spatial_counts", {"version": "B_D13_spatial_counts_v1.1", "sha256": sha256_file(PKG / "docs/B_D13_spatial_counts.json"), "bytes": (PKG / "docs/B_D13_spatial_counts.json").stat().st_size}),
            ("crossfilter_module", {"version": "1.0.0-d13", "sha256": sha256_file(PKG / "modules/spatial/crossfilter/index.js"), "bytes": (PKG / "modules/spatial/crossfilter/index.js").stat().st_size}),
            ("layers_module", {"version": "1.2.0-d13", "sha256": sha256_file(PKG / "modules/spatial/layers/index.js"), "bytes": (PKG / "modules/spatial/layers/index.js").stat().st_size}),
            ("terrain_module", {"version": "1.0.0-d10", "sha256": sha256_file(PKG / "modules/spatial/terrain/index.js"), "bytes": (PKG / "modules/spatial/terrain/index.js").stat().st_size}),
            ("integration_page", {"version": "D14_v1.1", "sha256": sha256_file(PKG / "modules/spatial/layers/integration.html"), "bytes": (PKG / "modules/spatial/layers/integration.html").stat().st_size}),
            ("vendor_maplibre", {"version": "5.24.2", "license": "BSD-3-Clause", "sha256": sha256_file(PKG / "modules/spatial/layers/vendor/maplibre-gl.js")}),
        ])),
        ("frozen_files_checked", frozen_checked),
        ("package_public_dirs", public_stats),
        ("summary", OrderedDict([
            ("total", len(CHECKS)), ("pass", n_pass), ("fail", n_fail), ("skip", n_skip),
            ("by_group", by_group),
        ])),
        ("http_simulation", http_summary),
        ("remote_check", remote_summary),
        ("tile_scan", tile_scan_summary),
        ("checks", CHECKS),
        ("failures", [{"check_id": r["check_id"], "title": r["title"], "expected": r["expected"], "actual": r["actual"]} for r in failures]),
        ("limitations", [
            "DEP-04 远端公开部署复检在本交付环境离线，未执行（SKIP）；DEP-03 为本地 HTTP 子路径 /public/taishan/ 模拟，等价于把 D14_B 内容部署到同源子路径。C 端上线后可用 --base-url 复检；跨源加载需服务端开启 CORS 或同源部署。",
            "SVG/GeoJSON 等矢量数据未在浏览器中由本脚本渲染；浏览器重载验证见 evidence/B_D14_reload_check.json（独立浏览器 harness）。",
            "高程/坡度像素以 PNG 调色板与 alpha 校验为主，DEM 数值精度沿用 D10 站点拟合证据（111/111 站 within 3 m，见 data/spatial/terrain/manifest.json validation.site_fit）。",
            "z11–z12 首曲线隐藏（minzoom=13）与热点半径缩放为显示策略，不改变冻结数据（D12 复核结论）。",
        ]),
    ])
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = []
    lines.append("check_d14_deploy.py  " + DATE)
    lines.append("package  %s  (public dirs: %d files / %d bytes; whole package: %d files / %d bytes)" % (
        PKG.name, public_stats["files"], public_stats["bytes"], public_stats["files_total_in_package"], public_stats["bytes_total_in_package"]))
    lines.append("layers   %s / %s   resources=%d" % (man.get("version"), man.get("release"), len(man.get("resources") or [])))
    lines.append("terrain  %s / %s   resources=%d" % (ter.get("version"), ter.get("release"), len(ter.get("resources") or [])))
    lines.append("checks   total=%d PASS=%d FAIL=%d SKIP=%d" % (len(CHECKS), n_pass, n_fail, n_skip))
    for g in ("freeze", "deploy", "license", "nodata", "boundary"):
        d = by_group.get(g, {"total": 0, "PASS": 0, "FAIL": 0, "SKIP": 0})
        lines.append("  %-9s total=%-2d PASS=%-2d FAIL=%-2d SKIP=%-2d" % (g, d["total"], d["PASS"], d["FAIL"], d["SKIP"]))
    for r in CHECKS:
        lines.append("[%s] %s %s" % (r["status"], r["check_id"], r["title"]))
    if http_summary:
        lines.append("http_simulation  prefix=%s files=%d status200=%d bytes=%d sha_mismatch=%d ctype_mismatch=%d negatives_ok=%s" % (
            http_summary.get("prefix"), http_summary.get("files_requested"), http_summary.get("status_200"),
            http_summary.get("bytes_served", 0), len(http_summary.get("sha256_mismatch") or []),
            len(http_summary.get("content_type_mismatch") or []), http_summary.get("negative_cases_ok")))
    if failures:
        lines.append("FAILURES:")
        for r in failures:
            lines.append("  %s %s expected=%s actual=%s" % (r["check_id"], r["title"], json.dumps(r["expected"], ensure_ascii=False), json.dumps(r["actual"], ensure_ascii=False)))
    else:
        lines.append("FAILURES: none")
    lines.append("json  %d bytes  %s" % (OUT_JSON.stat().st_size, OUT_JSON.relative_to(WS).as_posix()))
    OUT_TXT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0 if n_fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
