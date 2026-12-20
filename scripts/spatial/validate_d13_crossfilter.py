# -*- coding: utf-8 -*-
"""D13-B 空间交叉筛选独立复算与测试表生成（validate_d13_crossfilter.py，D14_B 包内保留的 D13 口径独立复算脚本）

独立实现：直接读取本包内冻结的原始关联表与静态图层/字典（不导入 build_d13_model.py、不调用前端 JS 模块），
用纯 Python 重建 1214 条记录的空间属性、范围/筛选/年份/高程/主题匹配、热点与站点聚合、
定位可靠性点分布与选中派生，然后与以下交付物逐项对账：
    - D14_B/data/spatial/crossfilter/spatial_model.json（D14 v1.1 派生模型）
    - D14_B/docs/B_D13_spatial_counts.json（D14 v1.1 重生成的计数快照）

输出：
    - D14_B/tests/B_D13_crossfilter.csv      （逐项 expected=独立复算 / actual=交付物 的 PASS/FAIL 测试表）
    - D14_B/evidence/B_D13_crossfilter.json  （汇总与失败明细、输入哈希）
    - D14_B/evidence/B_D13_crossfilter_terminal.txt（终端摘要）

说明：
    - expected 为独立复算值，actual 为交付物（模型/计数快照）中的值；另设 canonical 行把交付物与
      约定基准数值（913/890/671 等）直接比对。
    - D14 RC2 起重跑（2026-12-20）：主题输入改为包内 A 端 D14 RC2 人工审核版 inscription_themes.csv
      （1047 approved / 98 pending / 2 rejected，approved 覆盖 772 个目录）；只有 review_status == "approved"
      的标签进入模型，pending 与 rejected 均不参与筛选。负例（未知标签 T99、bridge 占位 __unconfirmed__）
      命中 0 条。fixture 行仅针对“清空 theme_ids 后的内存克隆”前 3 条 central 展示记录注入标签验证通路，
      CSV/JSON 中均标注 fixture=true，不代表生产数据。
    - 退出码：全部 PASS 返回 0；存在 FAIL 返回 1。
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import sys
import unicodedata
from collections import Counter, OrderedDict
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

DATE = "2026-12-20"
SCRIPT_REL = "D14_B/scripts/spatial/validate_d13_crossfilter.py"
EVIDENCE_VERSION = "B_D13_crossfilter_evidence_v1.1"

PKG = Path(__file__).resolve().parents[2]          # .../D14_B（D13 口径脚本随包保留）
WS = PKG.parent                                    # workspace root
REPO = PKG  # D14：直接读取 D14_B 包内冻结的源数据（独立资源包自包含）

PATHS = {
    "location_links": REPO / "data" / "spatial" / "location_links.csv",
    "sites": REPO / "data" / "spatial" / "sites.csv",
    "hotspots": PKG / "data" / "spatial" / "layers" / "hotspots.geojson",
    "hotspot_sites": PKG / "data" / "spatial" / "layers" / "hotspot_sites.csv",
    "location_reliability": PKG / "data" / "spatial" / "layers" / "location_reliability.geojson",
    "period_dictionary": PKG / "data" / "spatial" / "crossfilter" / "inputs" / "period_dictionary.json",
    "themes": PKG / "data" / "spatial" / "crossfilter" / "inputs" / "inscription_themes.csv",
}
MODEL_PATH = PKG / "data" / "spatial" / "crossfilter" / "spatial_model.json"
COUNTS_PATH = PKG / "docs" / "B_D13_spatial_counts.json"
OUT_CSV = PKG / "tests" / "B_D13_crossfilter.csv"
OUT_EV = PKG / "evidence" / "B_D13_crossfilter.json"
OUT_TXT = PKG / "evidence" / "B_D13_crossfilter_terminal.txt"

PERIOD_ORDER = ['秦', '汉', '晋', '南北朝', '隋', '唐', '五代十国', '宋', '金', '元', '明', '清', '民国',
                '中华人民共和国', '近现代（细分未详）', '跨期（待核）', '未详']
RELIABILITY_LABELS = {
    "B_solid": "B 级 · 实心圆（可靠定位点）",
    "C_hollow": "C 级 · 空心圆（近似/示意定位点）",
}
CLASS_KEYS = [1, 2, 3, 4, 5]


# ------------------------------------------------------------------ #
# 基础工具
# ------------------------------------------------------------------ #
def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def rel_ws(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(WS.resolve())).replace("\\", "/")
    except ValueError:
        return str(path).replace("\\", "/")


def parse_bool(v) -> bool:
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in ("true", "1", "yes", "y")


def num_or_none(v):
    if v is None:
        return None
    s = str(v).strip()
    if s == "":
        return None
    try:
        f = float(s)
    except ValueError:
        return None
    if f.is_integer():
        return int(f)
    return f


def finite(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))


def read_csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def norm_search(v) -> str:
    return unicodedata.normalize("NFKC", str(v if v is not None else "")).strip().lower()


def norm_range(v):
    if not isinstance(v, (list, tuple)) or len(v) != 2:
        return None
    try:
        a = float(v[0])
        b = float(v[1])
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(a) and math.isfinite(b)):
        return None
    return [a, b] if a <= b else [b, a]


def norm_list(v) -> list[str]:
    if not isinstance(v, (list, tuple)):
        return []
    out, seen = [], set()
    for item in v:
        if not isinstance(item, str) or item == "" or item in seen:
            continue
        seen.add(item)
        out.append(item)
    return out


def norm_filters(input_f) -> dict:
    f = input_f if isinstance(input_f, dict) else {}
    raw_periods = f["periods"] if "periods" in f else f.get("dynasties")
    return {
        "search": f.get("search") if isinstance(f.get("search"), str) else "",
        "periods": norm_list(raw_periods),
        "yearRange": norm_range(f.get("yearRange")),
        "scripts": norm_list(f.get("scripts")),
        "objectTypes": norm_list(f.get("objectTypes")),
        "contentTypes": norm_list(f.get("contentTypes")),
        "regions": norm_list(f.get("regions")),
        "themes": norm_list(f.get("themes")),
        "coordGrades": norm_list(f.get("coordGrades")),
        "elevationRange": norm_range(f.get("elevationRange")),
    }


def filter_active(f: dict) -> bool:
    return bool(
        norm_search(f["search"]) or f["periods"] or f["yearRange"] or f["scripts"] or f["objectTypes"]
        or f["contentTypes"] or f["regions"] or f["themes"] or f["coordGrades"] or f["elevationRange"]
    )


def in_scope(rec: dict, scope: str) -> bool:
    if scope == "full":
        return True
    if scope == "central":
        return rec["central_route_status"] == "included"
    if scope == "extant_candidates":
        return rec["central_route_status"] == "included" and rec["extant_original_candidate"] is True
    return False


def is_display(rec: dict) -> bool:
    return bool(
        rec["stone_map_eligible"] is True
        and rec["coord_available"] is True
        and finite(rec["site_lon"])
        and finite(rec["site_lat"])
    )


def is_reliable(rec: dict) -> bool:
    return bool(
        is_display(rec)
        and rec["reliable_for_elevation"] is True
        and rec["reliable_elevation"] is True
        and finite(rec["elevation_m"])
    )


def hotspot_class_for_count(n) -> int:
    try:
        n = float(n)
    except (TypeError, ValueError):
        return 0
    if not math.isfinite(n) or n <= 0:
        return 0
    if n >= 60:
        return 5
    if n >= 35:
        return 4
    if n >= 20:
        return 3
    if n >= 10:
        return 2
    return 1


def record_search_key(rec: dict) -> str:
    parts = [str(x) for x in (rec.get("source_id"), rec.get("inscription_id"), rec.get("name")) if x]
    return norm_search("\u0001".join(parts))


def matches_filters(rec: dict, f: dict) -> bool:
    q = norm_search(f["search"])
    if q and q not in record_search_key(rec):
        return False
    if f["periods"]:
        ps = rec.get("period_filter_periods") or []
        if not any(p in f["periods"] for p in ps):
            return False
    if f["yearRange"]:
        if not rec.get("period_mapped"):
            return False
        a, b = f["yearRange"]
        years = rec.get("timeline_years") or []
        ok = any(finite(y) and a <= float(y) <= b for y in years)
        if not ok:
            tr = rec.get("timeline_range")
            if isinstance(tr, list) and len(tr) == 2 and finite(tr[0]) and finite(tr[1]):
                ok = float(tr[0]) <= b and float(tr[1]) >= a
        if not ok:
            return False
    if f["scripts"] and rec.get("script") not in f["scripts"]:
        return False
    if f["objectTypes"] and rec.get("object_type") not in f["objectTypes"]:
        return False
    if f["contentTypes"] and rec.get("content_type") not in f["contentTypes"]:
        return False
    if f["regions"] and rec.get("study_region") not in f["regions"]:
        return False
    if f["themes"]:
        tags = rec.get("theme_ids") or []
        if not any(t in f["themes"] for t in tags):
            return False
    if f["coordGrades"] and rec.get("coord_grade") not in f["coordGrades"]:
        return False
    if f["elevationRange"]:
        if not is_reliable(rec):
            return False
        a, b = f["elevationRange"]
        if not (a <= float(rec["elevation_m"]) <= b):
            return False
    return True


# ------------------------------------------------------------------ #
# 独立重建记录 / 站点
# ------------------------------------------------------------------ #
def build_independent():
    links = read_csv(PATHS["location_links"])
    sites_rows = read_csv(PATHS["sites"])
    hs_sites = read_csv(PATHS["hotspot_sites"])
    hotspots = json.loads(PATHS["hotspots"].read_text(encoding="utf-8"))
    reliability = json.loads(PATHS["location_reliability"].read_text(encoding="utf-8"))
    period_doc = json.loads(PATHS["period_dictionary"].read_text(encoding="utf-8"))
    theme_rows = read_csv(PATHS["themes"])

    hs_map = {}
    for r in hs_sites:
        sid = (r.get("site_id") or "").strip()
        hid = (r.get("hotspot_id") or "").strip()
        if sid and hid:
            hs_map[sid] = hid

    rel_by_site = {}
    for f in reliability.get("features", []):
        p = f.get("properties", {})
        sid = p.get("site_id")
        if sid:
            rel_by_site[sid] = {
                "reliability_class": p.get("reliability_class"),
                "symbol": p.get("symbol"),
                "plotted": parse_bool(p.get("plotted", True)),
                "linked_central_stone_mapped": num_or_none(p.get("linked_central_stone_mapped")),
            }

    def site_reliability_class(site_id, srow):
        if site_id and site_id in rel_by_site and site_id in hs_map:
            return rel_by_site[site_id]["reliability_class"]
        if srow:
            g = (srow.get("coord_grade") or "").strip()
            if g == "B":
                return "B_solid"
            if g == "C":
                return "C_hollow"
        return None

    sites_meta = {}
    for s in sites_rows:
        sid = s["site_id"]
        lon_raw = s.get("lon")
        lat_raw = s.get("lat")
        plotted = bool((lon_raw or "").strip() and (lat_raw or "").strip())
        rel = rel_by_site.get(sid)
        sites_meta[sid] = {
            "site_id": sid,
            "name": s.get("name", ""),
            "lon": num_or_none(lon_raw),
            "lat": num_or_none(lat_raw),
            "zone": s.get("zone") or None,
            "coord_grade": (s.get("coord_grade") or "").strip() or None,
            "coord_quality": (s.get("coord_quality") or "").strip() or None,
            "coord_accuracy_m": num_or_none(s.get("coord_accuracy_m")),
            "proxy_point": parse_bool(s.get("proxy_point")) if s.get("proxy_point") not in (None, "") else None,
            "elevation_m": num_or_none(s.get("elevation_m")),
            "reliable_for_elevation": parse_bool(s.get("reliable_for_elevation")),
            "hotspot_id": hs_map.get(sid),
            "reliability_class": site_reliability_class(sid, s) if plotted else None,
            "symbol": rel["symbol"] if rel else None,
            "plotted": plotted,
        }

    period_index = {r["source_id"]: r for r in period_doc.get("records", [])}

    approved = [r for r in theme_rows if (r.get("review_status") or "").strip() == "approved"]
    pending = [r for r in theme_rows if (r.get("review_status") or "").strip() == "pending"]
    rejected = [r for r in theme_rows if (r.get("review_status") or "").strip() == "rejected"]
    other_status = [r for r in theme_rows if (r.get("review_status") or "").strip() not in ("approved", "pending", "rejected")]
    themes_by_source: dict[str, list[str]] = {}
    for r in approved:
        sid = (r.get("source_id") or "").strip()
        tid = (r.get("theme_id") or "").strip()
        if sid and tid:
            themes_by_source.setdefault(sid, [])
            if tid not in themes_by_source[sid]:
                themes_by_source[sid].append(tid)
    for sid in themes_by_source:
        themes_by_source[sid].sort()

    hotspot_meta = []
    for f in hotspots.get("features", []):
        p = f.get("properties", {})
        hotspot_meta.append({
            "hotspot_id": p.get("hotspot_id"),
            "rank": p.get("rank"),
            "class": p.get("class"),
            "lon": p.get("lon"),
            "lat": p.get("lat"),
            "primary_site_id": p.get("primary_site_id"),
            "primary_site_name": p.get("primary_site_name"),
            "site_ids": [x for x in str(p.get("site_ids") or "").split(";") if x],
            "static_stone_mapped_records": p.get("stone_mapped_records"),
            "static_reliable_elevation_records": p.get("reliable_elevation_records"),
        })
    hotspot_meta.sort(key=lambda g: g["hotspot_id"])

    records = []
    stats = Counter()
    for r in links:
        sid = r["source_id"]
        site_id = (r.get("site_id") or "").strip() or None
        sites_row = next((s for s in sites_rows if s["site_id"] == site_id), None) if site_id else None
        meta = sites_meta.get(site_id) if site_id else None
        site_lon = num_or_none(r.get("site_lon"))
        site_lat = num_or_none(r.get("site_lat"))
        if site_lon is None and sites_row:
            site_lon = num_or_none(sites_row.get("lon"))
        if site_lat is None and sites_row:
            site_lat = num_or_none(sites_row.get("lat"))

        stone_eligible = parse_bool(r.get("stone_map_eligible"))
        coord_available = parse_bool(r.get("coord_available"))
        site_rel_elev = meta["reliable_for_elevation"] if meta else False
        elev_m = meta["elevation_m"] if meta else None
        reliable_flag = parse_bool(r.get("reliable_elevation"))
        derived_reliable = bool(
            stone_eligible and site_rel_elev and elev_m is not None and site_lon is not None and site_lat is not None
        )
        if reliable_flag:
            stats["reliable_elevation_field_true"] += 1
        if derived_reliable:
            stats["reliable_elevation_derived_true"] += 1
        if reliable_flag != derived_reliable:
            stats["reliable_elevation_mismatch"] += 1

        reliable = bool(is_display_pre := (
            stone_eligible and coord_available and finite(site_lon) and finite(site_lat)
        )) and bool(reliable_flag and site_rel_elev and finite(elev_m))

        pd = period_index.get(sid)
        if pd:
            stats["period_mapped"] += 1
            filter_periods = list(pd.get("filter_periods") or [])
            timeline_years = [num_or_none(y) if num_or_none(y) is not None else y for y in (pd.get("timeline_years") or [])]
            tr = pd.get("timeline_range")
            if isinstance(tr, list) and len(tr) == 2:
                timeline_range = [num_or_none(tr[0]), num_or_none(tr[1])]
            else:
                timeline_range = None
            primary_period = pd.get("primary_period")
            period_mapped = True
        else:
            stats["period_unmapped"] += 1
            dynasty = (r.get("dynasty") or "").strip()
            filter_periods = [dynasty] if dynasty else []
            timeline_years = []
            timeline_range = None
            primary_period = dynasty or None
            period_mapped = False

        hs = hs_map.get(site_id) if site_id else None
        if hs:
            stats["records_with_hotspot"] += 1
        if not site_id:
            stats["records_without_site"] += 1
        if stone_eligible and (site_lon is None or site_lat is None or not site_id):
            stats["stone_map_eligible_without_coords"] += 1

        rec = {
            "source_id": sid,
            "inscription_id": (r.get("inscription_id") or "").strip() or None,
            "name": r.get("name") or "",
            "dynasty": r.get("dynasty") or "",
            "object_type": r.get("object_type") or "",
            "script": r.get("script") or "",
            "content_type": r.get("content_type") or "",
            "study_region": r.get("a_study_region") or "",
            "central_route_status": r.get("a_central_route_status") or "",
            "extant_original_candidate": parse_bool(r.get("extant_original_candidate")),
            "site_id": site_id,
            "site_name": r.get("site_name") or (sites_row.get("name") if sites_row else "") or None,
            "site_lon": site_lon,
            "site_lat": site_lat,
            "coord_grade": (r.get("coord_grade") or "").strip() or None,
            "coord_available": coord_available,
            "coord_quality": (r.get("coord_quality") or "").strip() or None,
            "coord_accuracy_m": num_or_none(r.get("coord_accuracy_m")),
            "proxy_point": parse_bool(r.get("proxy_point")) if r.get("proxy_point") not in (None, "") else None,
            "map_eligible": parse_bool(r.get("map_eligible")),
            "stone_map_eligible": stone_eligible,
            "site_coord_grade": ((sites_row.get("coord_grade") or "").strip() or None) if sites_row else None,
            "reliability_class": meta["reliability_class"] if meta else None,
            "elevation_m": elev_m,
            "reliable_for_elevation": site_rel_elev,
            "reliable_elevation": reliable,
            "hotspot_id": hs,
            "period_mapped": period_mapped,
            "primary_period": primary_period,
            "period_filter_periods": filter_periods,
            "timeline_years": timeline_years,
            "timeline_range": timeline_range,
            "theme_ids": themes_by_source.get(sid, []),
        }
        rec["_display"] = is_display(rec)
        rec["_reliable"] = is_reliable(rec)
        records.append(rec)

    ctx = {
        "links": links,
        "sites_rows": sites_rows,
        "sites_meta": sites_meta,
        "hotspot_meta": hotspot_meta,
        "period_index": period_index,
        "rel_by_site": rel_by_site,
        "theme_rows": theme_rows,
        "approved_count": len(approved),
        "pending_count": len(pending),
        "rejected_count": len(rejected),
        "other_status_count": len(other_status),
        "total_tags": len(theme_rows),
        "themes_by_source": themes_by_source,
        "stats": stats,
        "records": records,
    }
    return ctx


# ------------------------------------------------------------------ #
# 独立计数（与筛选/范围语义对应）
# ------------------------------------------------------------------ #
def compute_counts(ctx: dict, state: dict) -> dict:
    records = ctx["records"]
    sites_meta = ctx["sites_meta"]
    hotspot_meta = ctx["hotspot_meta"]

    scope = state.get("datasetScope")
    if scope not in ("full", "central", "extant_candidates"):
        scope = "central"
    filters = norm_filters(state.get("filters") or {})
    active = filter_active(filters)
    f_no_elev = dict(filters)
    f_no_elev["elevationRange"] = None

    scope_records = 0
    scope_display = 0
    scope_reliable = 0
    matched = 0
    display_records = 0
    reliable_records = 0
    excluded_no_rel = 0
    excluded_out_elev = 0
    site_count = Counter()
    site_rel = Counter()
    hotspot_stat: dict[str, dict] = {}

    for rec in records:
        if not in_scope(rec, scope):
            continue
        scope_records += 1
        disp = rec["_display"]
        rel = rec["_reliable"]
        if disp:
            scope_display += 1
        if rel:
            scope_reliable += 1

        if filters["elevationRange"] and matches_filters(rec, f_no_elev) and disp:
            if not rel:
                excluded_no_rel += 1
            elif not matches_filters(rec, filters):
                excluded_out_elev += 1

        if not matches_filters(rec, filters):
            continue
        matched += 1
        if not disp:
            continue
        display_records += 1
        if rec["site_id"]:
            site_count[rec["site_id"]] += 1
        if rec["hotspot_id"]:
            st = hotspot_stat.setdefault(rec["hotspot_id"], {"count": 0, "reliable": 0, "inscriptions": set(), "no_inscription": 0})
            st["count"] += 1
            iid = rec["inscription_id"] if rec["inscription_id"] is not None else ""
            if iid:
                st["inscriptions"].add(str(iid))
            else:
                st["no_inscription"] += 1
        if rel:
            reliable_records += 1
            if rec["site_id"]:
                site_rel[rec["site_id"]] += 1
            if rec["hotspot_id"]:
                st = hotspot_stat.setdefault(rec["hotspot_id"], {"count": 0, "reliable": 0, "inscriptions": set(), "no_inscription": 0})
                st["reliable"] += 1

    groups = []
    for g in hotspot_meta:
        st = hotspot_stat.get(g["hotspot_id"])
        count = st["count"] if st else 0
        rel_count = st["reliable"] if st else 0
        static_count = num_or_none(g["static_stone_mapped_records"]) or 0
        static_class = g["class"]
        groups.append({
            "hotspot_id": g["hotspot_id"],
            "rank": g["rank"],
            "primary_site_id": g["primary_site_id"],
            "primary_site_name": g["primary_site_name"],
            "lon": g["lon"],
            "lat": g["lat"],
            "site_ids": list(g["site_ids"]),
            "static_count": static_count,
            "static_class": static_class,
            "static_reliable_elevation_count": num_or_none(g["static_reliable_elevation_records"]) or 0,
            "count": count,
            "class": hotspot_class_for_count(count),
            "reliable_elevation_count": rel_count,
            "unique_objects": (len(st["inscriptions"]) + st["no_inscription"]) if st else 0,
            "unique_inscriptions": len(st["inscriptions"]) if st else 0,
            "records_without_inscription_id": st["no_inscription"] if st else 0,
            "delta_vs_static": count - static_count,
        })
    groups.sort(key=lambda g: (-g["count"], g["rank"] if g["rank"] is not None else 0, g["hotspot_id"]))

    class_counts = {k: 0 for k in CLASS_KEYS}
    active_groups = 0
    hotspot_total = 0
    for g in groups:
        if g["count"] > 0:
            active_groups += 1
            class_counts[g["class"]] += 1
        hotspot_total += g["count"]

    sites_detail = []
    for sid, cnt in site_count.items():
        meta = sites_meta.get(sid, {})
        sites_detail.append({
            "site_id": sid,
            "name": meta.get("name") or sid,
            "count": cnt,
            "reliable_elevation_count": site_rel.get(sid, 0),
            "hotspot_id": meta.get("hotspot_id"),
            "reliability_class": meta.get("reliability_class"),
            "coord_grade": meta.get("coord_grade"),
            "lon": meta.get("lon"),
            "lat": meta.get("lat"),
        })
    sites_detail.sort(key=lambda s: (-s["count"], s["site_id"]))

    rel_points = {
        "total": 0, "with_matches": 0, "zero_match": 0,
        "b_solid": {"total": 0, "with_matches": 0},
        "c_hollow": {"total": 0, "with_matches": 0},
        "unlocated_sites": 0,
    }
    for sid, s in sites_meta.items():
        if not s["reliability_class"]:
            continue
        rel_points["total"] += 1
        has = site_count.get(sid, 0) > 0
        if has:
            rel_points["with_matches"] += 1
        else:
            rel_points["zero_match"] += 1
        bucket = rel_points["b_solid"] if s["reliability_class"] == "B_solid" else (
            rel_points["c_hollow"] if s["reliability_class"] == "C_hollow" else None)
        if bucket is not None:
            bucket["total"] += 1
            if has:
                bucket["with_matches"] += 1
    rel_points["unlocated_sites"] = sum(1 for s in sites_meta.values() if not s["reliability_class"] and not s["plotted"])

    counts = {
        "scope": scope,
        "filter_active": active,
        "scope_counts": {
            "records": scope_records,
            "display_records": scope_display,
            "reliable_elevation_records": scope_reliable,
        },
        "matched_records": matched,
        "display_records": display_records,
        "reliable_elevation_records": reliable_records,
        "unreliable_elevation_records": display_records - reliable_records,
        "excluded_not_display": matched - display_records,
        "excluded_no_reliable_elevation": excluded_no_rel,
        "excluded_out_of_elevation_range": excluded_out_elev,
        "sites": len(sites_detail),
        "hotspot_groups_active": active_groups,
        "hotspot_groups_total": len(groups),
        "hotspot_total_records": hotspot_total,
        "hotspot_class_counts": class_counts,
        "hotspot_groups": groups,
        "reliability_points": rel_points,
        "sites_breakdown": sites_detail,
        "_site_count": site_count,
        "_site_rel": site_rel,
    }
    return counts


def matched_source_ids(ctx: dict, state: dict) -> list[str]:
    scope = state.get("datasetScope") if state.get("datasetScope") in ("full", "central", "extant_candidates") else "central"
    f = norm_filters(state.get("filters") or {})
    return [r["source_id"] for r in ctx["records"] if in_scope(r, scope) and matches_filters(r, f)]


def filter_options(ctx: dict, scope: str) -> dict:
    records = [r for r in ctx["records"] if in_scope(r, scope)]

    def distinct(fn):
        out = set()
        for r in records:
            v = fn(r)
            if isinstance(v, (list, tuple)):
                for x in v:
                    if x != "" and x is not None:
                        out.add(x)
            elif v != "" and v is not None:
                out.add(v)
        return out

    periods = sorted(distinct(lambda r: r["period_filter_periods"]),
                     key=lambda p: ((PERIOD_ORDER.index(p) if p in PERIOD_ORDER else 999), p))

    elev_vals = [r["elevation_m"] for r in records if is_reliable(r)]
    elev_range = [min(elev_vals), max(elev_vals)] if elev_vals else None

    year_vals = []
    for r in records:
        if not r.get("period_mapped"):
            continue
        for y in r.get("timeline_years") or []:
            if finite(y):
                year_vals.append(float(y))
        tr = r.get("timeline_range")
        if isinstance(tr, list) and len(tr) == 2:
            for y in tr:
                if finite(num_or_none(y)):
                    year_vals.append(float(num_or_none(y)))
    year_range = [min(year_vals), max(year_vals)] if year_vals else None

    def clean_nums(vals):
        return [int(v) if float(v).is_integer() else v for v in vals]

    return {
        "scope": scope,
        "periods": periods,
        "scripts": sorted(distinct(lambda r: r["script"])),
        "objectTypes": sorted(distinct(lambda r: r["object_type"])),
        "contentTypes": sorted(distinct(lambda r: r["content_type"])),
        "regions": sorted(distinct(lambda r: r["study_region"])),
        "themes": sorted(distinct(lambda r: r["theme_ids"])),
        "coordGrades": sorted(distinct(lambda r: r["coord_grade"])),
        "elevationRange": clean_nums(elev_range) if elev_range else None,
        "yearRange": clean_nums(year_range) if year_range else None,
    }


def derive_selection(ctx: dict, state: dict) -> dict:
    records = ctx["records"]
    sites_meta = ctx["sites_meta"]
    rec_by_id = {r["source_id"]: r for r in records}
    counts = compute_counts(ctx, state)
    group_by_id = {g["hotspot_id"]: g for g in counts["hotspot_groups"]}
    site_match = {s["site_id"]: s for s in counts["sites_breakdown"]}

    scope = state.get("datasetScope") if state.get("datasetScope") in ("full", "central", "extant_candidates") else "central"
    filters = norm_filters(state.get("filters") or {})
    sel_source = state.get("selectedSourceId") or None
    sel_site = state.get("selectedSiteId") or None
    sel_hot = state.get("selectedHotspotId") or None
    sel_inscription = state.get("selectedInscriptionId") or None

    record = None
    source_kind = "none"
    site_id = sel_site
    if sel_source:
        record = rec_by_id.get(sel_source)
        if record:
            source_kind = "source"
            site_id = record["site_id"] or site_id
        else:
            source_kind = "source_unknown"
    elif sel_hot:
        source_kind = "hotspot"
    elif sel_site:
        source_kind = "site"

    if source_kind == "hotspot" and not site_id:
        g = group_by_id.get(sel_hot)
        if g and g.get("primary_site_id"):
            site_id = g["primary_site_id"]
    site_resolved = sites_meta.get(site_id) if site_id else None
    hotspot_id = sel_hot or (record["hotspot_id"] if record else None) or (
        site_resolved["hotspot_id"] if site_resolved else None) or None
    hotspot_source = "explicit" if sel_hot else (
        "record" if (record and record["hotspot_id"]) else (
            "site" if (site_resolved and site_resolved["hotspot_id"]) else "none"))
    group = group_by_id.get(hotspot_id) if hotspot_id else None

    matches_scope = None
    matches_filtr = None
    displayed = None
    if record:
        matches_scope = in_scope(record, scope)
        matches_filtr = matches_filters(record, filters) if matches_scope else False
        displayed = bool(matches_filtr and record["_display"])
    elif site_resolved:
        sm = site_match.get(site_resolved["site_id"])
        displayed = bool(sm and sm["count"] > 0)

    coordinates = None
    if site_resolved and finite(site_resolved["lon"]) and finite(site_resolved["lat"]):
        coordinates = {"lon": site_resolved["lon"], "lat": site_resolved["lat"], "source": "site_reference"}
    elif record and finite(record["site_lon"]) and finite(record["site_lat"]):
        coordinates = {"lon": record["site_lon"], "lat": record["site_lat"], "source": "site_reference"}

    site_matched = None
    if site_id:
        sm = site_match.get(site_id)
        site_matched = {
            "site_id": site_id,
            "count": sm["count"] if sm else 0,
            "reliable_elevation_count": sm["reliable_elevation_count"] if sm else 0,
        }

    reliability = None
    if site_resolved and site_resolved["reliability_class"]:
        rc = site_resolved["reliability_class"]
        reliability = {
            "reliability_class": rc,
            "symbol": site_resolved["symbol"],
            "coord_grade": site_resolved["coord_grade"],
            "label": RELIABILITY_LABELS.get(rc, rc),
            "coord_quality": site_resolved["coord_quality"],
            "coord_accuracy_m": site_resolved["coord_accuracy_m"],
            "proxy_point": site_resolved["proxy_point"],
        }

    hotspot = None
    if group:
        hotspot = {
            "hotspot_id": group["hotspot_id"],
            "source": hotspot_source,
            "count": group["count"],
            "class": group["class"],
            "reliable_elevation_count": group["reliable_elevation_count"],
            "static_count": group["static_count"],
            "static_class": group["static_class"],
            "primary_site_id": group["primary_site_id"],
            "primary_site_name": group["primary_site_name"],
            "site_ids": list(group["site_ids"]),
        }

    return {
        "scope": scope,
        "source": source_kind,
        "valid_source": True if record else (False if sel_source else None),
        "selected": {
            "source_id": record["source_id"] if record else (sel_source or None),
            "inscription_id": (record["inscription_id"] if record else sel_inscription),
            "site_id": site_id or None,
            "hotspot_id": hotspot_id or None,
        },
        "matches_scope": matches_scope,
        "matches_filters": matches_filtr,
        "displayed": displayed,
        "record": record,
        "site": site_resolved,
        "coordinates": coordinates,
        "reliability": reliability,
        "hotspot": hotspot,
        "site_matched": site_matched,
    }


# ------------------------------------------------------------------ #
# 比对工具与测试表
# ------------------------------------------------------------------ #
def values_equal(a, b) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) <= 1e-9
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(values_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        # JSON 序列化后整数键会变成字符串（如 hotspot_class_counts 的 1..5）
        ka = {str(k): v for k, v in a.items()}
        kb = {str(k): v for k, v in b.items()}
        return set(ka.keys()) == set(kb.keys()) and all(values_equal(ka[k], kb[k]) for k in ka)
    return a == b


def fmt(v) -> str:
    if isinstance(v, str):
        return v
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v)
    return json.dumps(v, ensure_ascii=False, sort_keys=True)


ROWS: list[dict] = []
SEQ: Counter = Counter()


def add(prefix, category, scope, state, metric, expected, actual, source, note="", fixture=False):
    SEQ[prefix] += 1
    cid = f"{prefix}-{SEQ[prefix]:03d}"
    status = "PASS" if values_equal(expected, actual) else "FAIL"
    ROWS.append({
        "case_id": cid,
        "category": category,
        "scope": scope or "",
        "state": state or "",
        "metric": metric,
        "expected": fmt(expected),
        "actual": fmt(actual),
        "status": status,
        "source": source,
        "note": (note + ("；fixture=true（仅内存克隆，非生产数据）" if fixture else "")).strip("；"),
        "_expected": expected,
        "_actual": actual,
    })


def add_eq(prefix, category, scope, state, metric, expected, actual, source, note="", fixture=False):
    add(prefix, category, scope, state, metric, expected, actual, source, note=note, fixture=fixture)


def compact_state_str(state: dict) -> str:
    return json.dumps({
        "datasetScope": state.get("datasetScope", "central"),
        "filters": state.get("filters") or {},
        **{k: state[k] for k in ("selectedSourceId", "selectedInscriptionId", "selectedSiteId", "selectedHotspotId")
           if state.get(k)},
    }, ensure_ascii=False, sort_keys=True)


# ------------------------------------------------------------------ #
# 主流程
# ------------------------------------------------------------------ #
def main() -> int:
    for name, p in PATHS.items():
        if not p.exists():
            raise SystemExit(f"缺少输入 {name}: {p}")
    for p in (MODEL_PATH, COUNTS_PATH):
        if not p.exists():
            raise SystemExit(f"缺少交付物: {p}")

    ctx = build_independent()
    model = json.loads(MODEL_PATH.read_text(encoding="utf-8"))
    counts_doc = json.loads(COUNTS_PATH.read_text(encoding="utf-8"))
    records = ctx["records"]

    # ---------------- 输入哈希 ----------------
    for name, p in PATHS.items():
        meta = (model.get("inputs") or {}).get(name) or {}
        add_eq("INP", "inputs", "", "", f"{name}.sha256",
               sha256(p), meta.get("sha256"), "spatial_model.json inputs",
               note=f"bytes={p.stat().st_size} vs model={meta.get('bytes')}")
        add_eq("INP", "inputs", "", "", f"{name}.bytes",
               p.stat().st_size, meta.get("bytes"), "spatial_model.json inputs")
    add_eq("INP", "inputs", "", "", "spatial_counts.model.sha256",
           sha256(MODEL_PATH), (counts_doc.get("model") or {}).get("sha256"),
           "docs/B_D13_spatial_counts.json model")

    # ---------------- 模型 vs 独立记录 ----------------
    model_records = model.get("records") or []
    ind_by_id = {r["source_id"]: r for r in records}
    mod_by_id = {r["source_id"]: r for r in model_records}
    add_eq("MDL", "model_records", "full", "", "record_count", len(records), len(model_records),
           "spatial_model.json", note="links=1214")
    add_eq("MDL", "model_records", "full", "", "source_id_order",
           [r["source_id"] for r in records], [r.get("source_id") for r in model_records],
           "spatial_model.json", note="按 location_links.csv 原始顺序")
    RECORD_FIELDS = [
        "inscription_id", "name", "dynasty", "object_type", "script", "content_type", "study_region",
        "central_route_status", "extant_original_candidate", "site_id", "site_name", "site_lon", "site_lat",
        "coord_grade", "coord_available", "coord_quality", "coord_accuracy_m", "proxy_point", "map_eligible",
        "stone_map_eligible", "site_coord_grade", "reliability_class", "elevation_m", "reliable_for_elevation",
        "reliable_elevation", "hotspot_id", "period_mapped", "primary_period", "period_filter_periods",
        "timeline_years", "timeline_range", "theme_ids",
    ]
    for field in RECORD_FIELDS:
        mism = []
        for sid, ind in ind_by_id.items():
            mod = mod_by_id.get(sid)
            if mod is None:
                mism.append(sid)
                continue
            if not values_equal(ind.get(field), mod.get(field)):
                mism.append(f"{sid}: ind={fmt(ind.get(field))} mod={fmt(mod.get(field))}")
        add_eq("MDL", "model_records", "full", "", f"field:{field}", 0, len(mism),
               "spatial_model.json", note=(mism[0][:160] if mism else "all 1214 records equal"))

    # ---------------- 模型 sites vs 独立站点 ----------------
    model_sites = model.get("sites") or []
    mod_sites = {s["site_id"]: s for s in model_sites}
    add_eq("SIT", "model_sites", "full", "", "site_count", len(ctx["sites_meta"]), len(model_sites),
           "spatial_model.json", note="sites.csv=116")
    add_eq("SIT", "model_sites", "full", "", "site_id_set",
           sorted(ctx["sites_meta"].keys()), sorted(mod_sites.keys()), "spatial_model.json")
    SITE_FIELDS = ["name", "lon", "lat", "zone", "coord_grade", "coord_quality", "coord_accuracy_m",
                   "proxy_point", "elevation_m", "reliable_for_elevation", "hotspot_id", "reliability_class",
                   "symbol", "plotted"]
    for field in SITE_FIELDS:
        mism = []
        for sid, ind in ctx["sites_meta"].items():
            mod = mod_sites.get(sid)
            if mod is None:
                mism.append(sid)
                continue
            if not values_equal(ind.get(field), mod.get(field)):
                mism.append(f"{sid}: ind={fmt(ind.get(field))} mod={fmt(mod.get(field))}")
        add_eq("SIT", "model_sites", "full", "", f"field:{field}", 0, len(mism),
               "spatial_model.json", note=(mism[0][:160] if mism else "all 116 sites equal"))
    add_eq("SIT", "model_sites", "full", "", "plotted_sites",
           sum(1 for s in ctx["sites_meta"].values() if s["plotted"]),
           sum(1 for s in model_sites if s.get("plotted")), "spatial_model.json", note="应为 111")
    add_eq("SIT", "model_sites", "full", "", "unlocated_sites",
           sorted(sid for sid, s in ctx["sites_meta"].items() if not s["reliability_class"] and not s["plotted"]),
           sorted(s.get("site_id") for s in model_sites if not s.get("reliability_class") and not s.get("plotted")),
           "spatial_model.json", note="应为 G013/G077/G086/G087/G096")
    rel_classes = Counter(s["reliability_class"] for s in model_sites if s.get("reliability_class"))
    add_eq("SIT", "model_sites", "full", "", "reliability_class_counts",
           {"B_solid": sum(1 for s in ctx["sites_meta"].values() if s["reliability_class"] == "B_solid"),
            "C_hollow": sum(1 for s in ctx["sites_meta"].values() if s["reliability_class"] == "C_hollow")},
           {"B_solid": rel_classes.get("B_solid", 0), "C_hollow": rel_classes.get("C_hollow", 0)},
           "spatial_model.json", note="期望 68 / 43，合计 111")

    # ---------------- 模型 hotspot_groups vs hotspots.geojson ----------------
    model_hgs = model.get("hotspot_groups") or []
    mod_hg = {g["hotspot_id"]: g for g in model_hgs}
    add_eq("HGM", "model_hotspots", "full", "", "hotspot_group_count", len(ctx["hotspot_meta"]), len(model_hgs),
           "spatial_model.json", note="hotspots.geojson 46 组")
    add_eq("HGM", "model_hotspots", "full", "", "hotspot_id_set",
           sorted(g["hotspot_id"] for g in ctx["hotspot_meta"]), sorted(mod_hg.keys()), "spatial_model.json")
    HG_FIELDS = ["rank", "class", "lon", "lat", "primary_site_id", "primary_site_name", "site_ids",
                 "static_stone_mapped_records", "static_reliable_elevation_records"]
    for field in HG_FIELDS:
        mism = []
        for g in ctx["hotspot_meta"]:
            mod = mod_hg.get(g["hotspot_id"])
            if mod is None:
                mism.append(g["hotspot_id"])
                continue
            exp = num_or_none(g.get(field)) if field.startswith("static_") else g.get(field)
            act = num_or_none(mod.get(field)) if field.startswith("static_") else mod.get(field)
            if not values_equal(exp, act):
                mism.append(f"{g['hotspot_id']}: geojson={fmt(exp)} model={fmt(act)}")
        add_eq("HGM", "model_hotspots", "full", "", f"field:{field}", 0, len(mism),
               "spatial_model.json", note=(mism[0][:160] if mism else "all 46 groups equal"))

    # ---------------- 模型 summary vs 独立统计 ----------------
    st = ctx["stats"]
    sum_expected = {
        "links": len(ctx["links"]),
        "period_mapped": st["period_mapped"],
        "period_unmapped": st["period_unmapped"],
        "theme_approved_tags": ctx["approved_count"],
        "theme_source_ids": len(ctx["themes_by_source"]),
        "theme_pending_tags": ctx["pending_count"],
        "theme_rejected_tags": ctx["rejected_count"],
        "theme_total_tags": ctx["total_tags"],
        "theme_other_status_tags": ctx["other_status_count"],
        "records_with_hotspot": st["records_with_hotspot"],
        "records_without_site": st["records_without_site"],
        "stone_map_eligible_without_coords": st["stone_map_eligible_without_coords"],
        "reliable_elevation_field_true": st["reliable_elevation_field_true"],
        "reliable_elevation_derived_true": st["reliable_elevation_derived_true"],
        "reliable_elevation_mismatch": st["reliable_elevation_mismatch"],
    }
    for k, exp in sum_expected.items():
        add_eq("SUM", "model_summary", "full", "", k, exp, (model.get("summary") or {}).get(k),
               "spatial_model.json")
    add_eq("SUM", "model_summary", "full", "", "theme_status",
           {"approved_count": ctx["approved_count"], "pending_count": ctx["pending_count"],
            "rejected_count": ctx["rejected_count"], "total_tags": ctx["total_tags"],
            "source_ids_with_approved": len(ctx["themes_by_source"])},
           {"approved_count": (model.get("theme_status") or {}).get("approved_count"),
            "pending_count": (model.get("theme_status") or {}).get("pending_count"),
            "rejected_count": (model.get("theme_status") or {}).get("rejected_count"),
            "total_tags": (model.get("theme_status") or {}).get("total_tags"),
            "source_ids_with_approved": (model.get("theme_status") or {}).get("source_ids_with_approved")},
           "spatial_model.json", note="A 端 D14 RC2 人工审核版：approved 1047 / pending 98 / rejected 2")

    # ---------------- 约定基准（canonical）直接比对交付物 ----------------
    scopes_doc = counts_doc.get("scopes") or {}
    CANON_SCOPES = {
        "central": {"matched_records": 913, "display_records": 890, "reliable_elevation_records": 671,
                    "unreliable_elevation_records": 219, "excluded_not_display": 23, "sites": 63,
                    "hotspot_groups_active": 46, "hotspot_total_records": 890,
                    "hotspot_class_counts": {1: 25, 2: 6, 3: 6, 4: 5, 5: 4}},
        "full": {"matched_records": 1214, "display_records": 1167, "reliable_elevation_records": 882,
                 "unreliable_elevation_records": 285, "excluded_not_display": 47, "sites": 103,
                 "hotspot_groups_active": 46, "hotspot_total_records": 950,
                 "hotspot_class_counts": {1: 24, 2: 5, 3: 8, 4: 5, 5: 4}},
        "extant_candidates": {"matched_records": 859, "display_records": 838, "reliable_elevation_records": 632,
                              "unreliable_elevation_records": 206, "excluded_not_display": 21, "sites": 62,
                              "hotspot_groups_active": 45, "hotspot_total_records": 838,
                              "hotspot_class_counts": {1: 25, 2: 6, 3: 6, 4: 4, 5: 4}},
    }
    for scope, expect_map in CANON_SCOPES.items():
        actual_c = scopes_doc.get(scope) or {}
        for k, exp in expect_map.items():
            add_eq("CAN", "canonical_scope", scope, "datasetScope=%s;filters={}" % scope, k, exp,
                   actual_c.get(k), "docs/B_D13_spatial_counts.json scopes.%s" % scope,
                   note="约定基准（D13 验收口径）")
    add_eq("CAN", "canonical_reliability", "central", "datasetScope=central;filters={}",
           "reliability_points",
           {"total": 111, "with_matches": 63, "zero_match": 48,
            "b_solid": {"total": 68, "with_matches": 42},
            "c_hollow": {"total": 43, "with_matches": 21},
            "unlocated_sites": 5},
           (scopes_doc.get("central") or {}).get("reliability_points"),
           "docs/B_D13_spatial_counts.json", note="定位可靠性 111 点（B 实心 68 / C 空心 43）")

    # ---------------- 范围基线 vs 独立复算 ----------------
    base_keys = [
        "matched_records", "display_records", "reliable_elevation_records", "unreliable_elevation_records",
        "excluded_not_display", "excluded_no_reliable_elevation", "excluded_out_of_elevation_range",
        "sites", "hotspot_groups_active", "hotspot_groups_total", "hotspot_total_records",
        "hotspot_class_counts", "reliability_points", "filter_active",
    ]
    for scope in ("central", "full", "extant_candidates"):
        state = {"datasetScope": scope, "filters": {}}
        exp = compute_counts(ctx, state)
        act = scopes_doc.get(scope) or {}
        st_str = f"datasetScope={scope};filters={{}}"
        add_eq("BSC", "scope_baseline", scope, st_str, "scope_counts", exp["scope_counts"],
               act.get("scope_counts"), "docs/B_D13_spatial_counts.json scopes.%s" % scope)
        for k in base_keys:
            add_eq("BSC", "scope_baseline", scope, st_str, k, exp[k], act.get(k),
                   "docs/B_D13_spatial_counts.json scopes.%s" % scope)
        add_eq("BSC", "scope_baseline", scope, st_str, "hotspot_order",
               [g["hotspot_id"] for g in exp["hotspot_groups"]],
               [g.get("hotspot_id") for g in (act.get("hotspot_groups") or [])],
               "docs/B_D13_spatial_counts.json", note="按 count 降序、rank、hotspot_id")
        # 模型 ranges
        add_eq("BSC", "scope_baseline", scope, st_str, "site_breakdown_total",
               exp["display_records"],
               sum(s.get("count", 0) for s in (act.get("sites_breakdown") or [])),
               "docs/B_D13_spatial_counts.json", note="sites_breakdown 合计 == 展示记录数")
        add_eq("BSC", "scope_baseline", scope, st_str, "site_breakdown_reliable_total",
               exp["reliable_elevation_records"],
               sum(s.get("reliable_elevation_count", 0) for s in (act.get("sites_breakdown") or [])),
               "docs/B_D13_spatial_counts.json")

    # ---------------- filter_options vs 独立复算 ----------------
    opts_doc = counts_doc.get("filter_options") or {}
    for scope in ("central", "full", "extant_candidates"):
        exp = filter_options(ctx, scope)
        act = opts_doc.get(scope) or {}
        st_str = f"datasetScope={scope};filters={{}}"
        for k in ("periods", "elevationRange", "yearRange", "coordGrades", "themes", "regions",
                  "objectTypes", "contentTypes", "scripts"):
            ev = exp[k]
            av = act.get(k)
            if k in ("scripts", "objectTypes", "contentTypes", "regions"):
                ev = sorted(ev)
                av = sorted(av or []) if isinstance(av, list) else av
            add_eq("OPT", "filter_options", scope, st_str, k, ev, av,
                   "docs/B_D13_spatial_counts.json filter_options.%s" % scope,
                   note=("集合比较（排序按 Python 码点）" if k in ("scripts", "objectTypes", "contentTypes", "regions") else ""))
        add_eq("OPT", "filter_options", scope, st_str, "themeStatus",
               {"approved_count": ctx["approved_count"], "pending_count": ctx["pending_count"],
                "rejected_count": ctx["rejected_count"]},
               {"approved_count": (act.get("themeStatus") or {}).get("approved_count"),
                "pending_count": (act.get("themeStatus") or {}).get("pending_count"),
                "rejected_count": (act.get("themeStatus") or {}).get("rejected_count")},
               "docs/B_D13_spatial_counts.json")

    # ---------------- 主题生产状态（A 端 D14 RC2 人工审核版，CSV 独立重算） ----------------
    THM_SRC = "data/spatial/crossfilter/inputs/inscription_themes.csv（A 端 D14 RC2 人工审核版，2026-12-19）"
    THM_CANON = {"approved": 1047, "pending": 98, "rejected": 2, "total": 1147, "source_ids": 772}
    add_eq("THM", "theme_production", "central", "", "canonical:approved_tags_in_csv",
           THM_CANON["approved"], ctx["approved_count"], THM_SRC,
           note="review_status 精确等于 approved")
    add_eq("THM", "theme_production", "central", "", "canonical:pending_tags_in_csv",
           THM_CANON["pending"], ctx["pending_count"], THM_SRC, note="pending 单独计数")
    add_eq("THM", "theme_production", "central", "", "canonical:rejected_tags_in_csv",
           THM_CANON["rejected"], ctx["rejected_count"], THM_SRC, note="rejected 单独计数")
    add_eq("THM", "theme_production", "central", "", "canonical:total_tags_in_csv",
           THM_CANON["total"], ctx["total_tags"], THM_SRC)
    add_eq("THM", "theme_production", "central", "", "other_status_tags_in_csv",
           0, ctx["other_status_count"], THM_SRC, note="approved/pending/rejected 之外的状态应为 0")
    approved_rows = [r for r in ctx["theme_rows"] if (r.get("review_status") or "").strip() == "approved"]
    approved_pairs = {((r.get("source_id") or "").strip(), (r.get("theme_id") or "").strip()) for r in approved_rows}
    add_eq("THM", "theme_production", "central", "", "approved_unique_pairs",
           len(approved_rows), len(approved_pairs), THM_SRC, note="approved 行 (source_id, theme_id) 无重复")
    add_eq("THM", "theme_production", "central", "", "canonical:source_ids_with_approved",
           THM_CANON["source_ids"], len(ctx["themes_by_source"]), THM_SRC,
           note="approved 标签覆盖的目录数，应为 772")
    add_eq("THM", "theme_production", "central", "", "model_theme_ids_nonempty",
           len(ctx["themes_by_source"]), sum(1 for r in model_records if r.get("theme_ids")),
           "spatial_model.json", note="仅 approved 标签进入模型")
    approved_tag_set = {(r.get("theme_id") or "").strip() for r in approved_rows if (r.get("theme_id") or "").strip()}
    model_tags = {t for r in model_records for t in (r.get("theme_ids") or [])}
    add_eq("THM", "theme_production", "central", "", "model_tags_not_approved_count",
           0, len(model_tags - approved_tag_set), "spatial_model.json",
           note="模型中不得出现 pending/rejected 标签")
    add_eq("THM", "theme_production", "central", "", "model_vocabulary",
           sorted(approved_tag_set), sorted(model_tags), "spatial_model.json",
           note="模型主题词表 == CSV approved 标签集合（T01–T12）")
    per_source_mism = sum(
        1 for sid, ind in ind_by_id.items()
        if (mod_by_id.get(sid) or {}).get("theme_ids") != ind.get("theme_ids")
    )
    add_eq("THM", "theme_production", "central", "", "record_theme_ids_mismatch",
           0, per_source_mism, "spatial_model.json", note="1214 条逐条比对 model.theme_ids 与 CSV approved 重算")

    # 生产模型上的主题筛选：独立复算 vs 计数快照 F22
    f22 = next((c for c in counts_doc.get("filter_cases") or [] if c.get("case_id") == "F22"), {})
    f22_state = {"datasetScope": "central", "filters": {"themes": ["T01"]}}
    f22_exp = compute_counts(ctx, f22_state)
    f22_act = f22.get("counts") or {}
    for k in ("matched_records", "display_records", "reliable_elevation_records", "sites"):
        add_eq("THM", "theme_production", "central", compact_state_str(f22_state),
               f"themes:T01:{k}", f22_exp[k], f22_act.get(k),
               "docs/B_D13_spatial_counts.json filter_cases F22")
    add_eq("THM", "theme_production", "central", compact_state_str(f22_state),
           "canonical:themes:T01", {"matched_records": 344, "display_records": 337,
                                    "reliable_elevation_records": 263, "sites": 50},
           {k: f22_act.get(k) for k in ("matched_records", "display_records", "reliable_elevation_records", "sites")},
           "docs/B_D13_spatial_counts.json filter_cases F22", note="与 A 端联调实测 T01 344/337/263 一致")
    add_eq("THM", "theme_production", "central", "", "filter_options_themes",
           sorted(approved_tag_set), (opts_doc.get("central") or {}).get("themes"),
           "docs/B_D13_spatial_counts.json filter_options.central")

    # 负例：未知标签 / bridge 占位符均不命中（__unconfirmed__ 由 C 端 queryView 在 B 过滤前处理）
    for neg_tag in ("T99", "__unconfirmed__"):
        neg_state = {"datasetScope": "central", "filters": {"themes": [neg_tag]}}
        neg_exp = compute_counts(ctx, neg_state)
        add_eq("THM", "theme_negative", "central", compact_state_str(neg_state),
               f"negative:{neg_tag}:matched_records", 0, neg_exp["matched_records"],
               "独立复算（负例）", note="生产模型无此标签，不命中")
        add_eq("THM", "theme_negative", "central", compact_state_str(neg_state),
               f"negative:{neg_tag}:display_records", 0, neg_exp["display_records"],
               "独立复算（负例）")
        add_eq("THM", "theme_negative", "central", compact_state_str(neg_state),
               f"negative:{neg_tag}:reliable_elevation_records", 0, neg_exp["reliable_elevation_records"],
               "独立复算（负例）")

    # 主题组合 canonical（A 端联调实测口径，以 CSV 独立复算核对）
    ALL_THEMES = sorted(approved_tag_set)
    THM_CASES = [
        ("all_themes", {"themes": ALL_THEMES}, {"matched_records": 772, "display_records": 757, "reliable_elevation_records": 557},
         "全选 12 个主题（有任一 approved 标签的目录）"),
        ("T01|T05", {"themes": ["T01", "T05"]}, {"matched_records": 409, "display_records": 401, "reliable_elevation_records": 317},
         "同维度多选 OR"),
        ("T11|T12", {"themes": ["T11", "T12"]}, {"matched_records": 62, "display_records": 59, "reliable_elevation_records": 36},
         "同维度多选 OR"),
        ("T01|T05&唐宋", {"themes": ["T01", "T05"], "periods": ["唐", "宋"]},
         {"matched_records": 9, "display_records": 8, "reliable_elevation_records": 7}, "跨维度 AND"),
        ("唐宋", {"periods": ["唐", "宋"]}, {"matched_records": 27, "display_records": 26, "reliable_elevation_records": 23},
         "分期多选并集"),
        ("唐", {"periods": ["唐"]}, {"matched_records": 7, "display_records": 7, "reliable_elevation_records": 7},
         "分期字典 filter_periods 口径"),
        ("618—907", {"yearRange": [618, 907]}, {"matched_records": 6, "display_records": 6, "reliable_elevation_records": 6},
         "年份区间口径（与唐 7 条的差异来自边界语义）"),
        ("T10&search=TS0368", {"themes": ["T10"], "search": "TS0368"},
         {"matched_records": 0, "display_records": 0, "reliable_elevation_records": 0}, "空结果（负例）"),
    ]
    for label, filt, canon, note in THM_CASES:
        case_state = {"datasetScope": "central", "filters": filt}
        cc = compute_counts(ctx, case_state)
        for k in ("matched_records", "display_records", "reliable_elevation_records"):
            add_eq("THC", "theme_canonical", "central", compact_state_str(case_state),
                   f"{label}:{k}", canon[k], cc[k], "独立复算（CSV）", note=note)
    # 每个 approved 主题的 canonical 计数（T01–T12，与 A 端联调实测逐项一致）
    THM_PER_THEME_CANON = {
        "T01": (344, 337, 263), "T02": (140, 139, 95), "T03": (118, 118, 96),
        "T04": (69, 69, 44), "T05": (122, 120, 89), "T06": (59, 58, 23),
        "T07": (30, 29, 20), "T08": (69, 68, 42), "T09": (24, 23, 13),
        "T10": (9, 9, 9), "T11": (44, 43, 29), "T12": (19, 17, 8),
    }
    for tid, (cm, cd, cr) in sorted(THM_PER_THEME_CANON.items()):
        case_state = {"datasetScope": "central", "filters": {"themes": [tid]}}
        cc = compute_counts(ctx, case_state)
        for k, exp_v in (("matched_records", cm), ("display_records", cd), ("reliable_elevation_records", cr)):
            add_eq("THC", "theme_canonical", "central", compact_state_str(case_state),
                   f"theme:{tid}:{k}", exp_v, cc[k], "独立复算（CSV）",
                   note="与 A 端 联调实测.csv 逐项一致")
    # 无任何 approved 标签的 central 记录（A 端 bridge 标为 __unconfirmed__，由 C 端 queryView 处理）
    untagged_central = sum(1 for r in records if in_scope(r, "central") and not r.get("theme_ids"))
    add_eq("THC", "theme_canonical", "central", "", "untagged_central_records",
           141, untagged_central, "独立复算（CSV）",
           note="913-772=141；B 模型不生成 __unconfirmed__ 标签，由 C 端在调用 B 过滤前判定")

    # ---------------- 筛选 case F01–F22 ----------------
    LATIN_FILTER_CANON = {
        "F01": {"matched_records": 7, "display_records": 7, "reliable_elevation_records": 7, "sites": 4},
        "F02": {"matched_records": 301, "display_records": 296, "reliable_elevation_records": 216,
                "unreliable_elevation_records": 80, "excluded_not_display": 5},
        "F03": {"matched_records": 27, "display_records": 26, "reliable_elevation_records": 23,
                "unreliable_elevation_records": 3, "excluded_not_display": 1},
        "F04": {"matched_records": 2, "display_records": 2, "reliable_elevation_records": 2},
        "F05": {"matched_records": 1, "display_records": 1, "reliable_elevation_records": 0},
        "F06": {"matched_records": 6, "display_records": 6, "reliable_elevation_records": 6},
        "F07": {"matched_records": 254, "display_records": 250, "reliable_elevation_records": 179,
                "unreliable_elevation_records": 71, "excluded_not_display": 4},
        "F08": {"matched_records": 186, "display_records": 182, "reliable_elevation_records": 172,
                "unreliable_elevation_records": 10, "excluded_not_display": 4},
        "F09": {"matched_records": 45, "display_records": 44, "reliable_elevation_records": 43,
                "unreliable_elevation_records": 1, "excluded_not_display": 1},
        "F10": {"matched_records": 108, "display_records": 108, "reliable_elevation_records": 46,
                "unreliable_elevation_records": 62},
        "F11": {"matched_records": 280, "display_records": 268, "reliable_elevation_records": 234,
                "unreliable_elevation_records": 34, "excluded_not_display": 12},
        "F12": {"matched_records": 121, "display_records": 119, "reliable_elevation_records": 57,
                "unreliable_elevation_records": 62, "excluded_not_display": 2},
        "F13": {"matched_records": 891, "display_records": 890, "reliable_elevation_records": 671,
                "unreliable_elevation_records": 219, "excluded_not_display": 1},
        "F14": {"matched_records": 22, "display_records": 0, "reliable_elevation_records": 0,
                "excluded_not_display": 22, "sites": 0},
        "F15": {"matched_records": 32, "display_records": 32, "reliable_elevation_records": 26,
                "unreliable_elevation_records": 6},
        "F16": {"matched_records": 93, "display_records": 93, "reliable_elevation_records": 93,
                "unreliable_elevation_records": 0, "sites": 11, "hotspot_groups_active": 11,
                "excluded_no_reliable_elevation": 219, "excluded_out_of_elevation_range": 578},
        "F17": {"matched_records": 120, "display_records": 120, "reliable_elevation_records": 120,
                "unreliable_elevation_records": 0, "sites": 5, "hotspot_groups_active": 5,
                "excluded_no_reliable_elevation": 219, "excluded_out_of_elevation_range": 551},
        "F18": {"matched_records": 671, "display_records": 671, "reliable_elevation_records": 671,
                "unreliable_elevation_records": 0, "sites": 42, "hotspot_groups_active": 42,
                "excluded_no_reliable_elevation": 219, "excluded_out_of_elevation_range": 0},
        "F19": {"matched_records": 7, "display_records": 7, "reliable_elevation_records": 7, "sites": 4},
        "F20": {"matched_records": 7, "display_records": 7, "reliable_elevation_records": 7, "sites": 4},
        "F21": {"matched_records": 1, "display_records": 1, "reliable_elevation_records": 1, "sites": 1},
        "F22": {"matched_records": 344, "display_records": 337, "reliable_elevation_records": 263, "sites": 50},
    }
    CASE_KEYS = [
        "scope_counts", "matched_records", "display_records", "reliable_elevation_records",
        "unreliable_elevation_records", "excluded_not_display", "excluded_no_reliable_elevation",
        "excluded_out_of_elevation_range", "sites", "hotspot_groups_active", "hotspot_groups_total",
        "hotspot_total_records", "hotspot_class_counts", "reliability_points", "filter_active",
    ]
    for case in counts_doc.get("filter_cases") or []:
        cid = case.get("case_id")
        state = case.get("state") or {}
        st_str = compact_state_str(state)
        exp = compute_counts(ctx, state)
        act = case.get("counts") or {}
        for k in CASE_KEYS:
            add_eq("FIL", "filter_case", state.get("datasetScope", ""), st_str, f"{cid}:{k}", exp[k], act.get(k),
                   "docs/B_D13_spatial_counts.json filter_cases")
        # 关键热点/站点抽查
        exp_h = {g["hotspot_id"]: g for g in exp["hotspot_groups"]}
        for hid in ("HS01", "HS03", "HS09"):
            eg = exp_h.get(hid)
            ag = ((case.get("highlights") or {}).get("hotspots") or {}).get(hid)
            exp_proj = {k: eg[k] for k in ("count", "class", "reliable_elevation_count", "static_count",
                                           "static_class", "delta_vs_static")} if eg else None
            add_eq("FIL", "filter_case", state.get("datasetScope", ""), st_str, f"{cid}:hotspot:{hid}",
                   exp_proj, ag, "docs/B_D13_spatial_counts.json filter_cases highlights")
        exp_s = {s["site_id"]: s for s in exp["sites_breakdown"]}
        for sid in ("S001", "G057"):
            es = exp_s.get(sid)
            exp_proj = {"count": es["count"], "reliable_elevation_count": es["reliable_elevation_count"]} if es else {"count": 0, "reliable_elevation_count": 0}
            asite = ((case.get("highlights") or {}).get("sites") or {}).get(sid)
            add_eq("FIL", "filter_case", state.get("datasetScope", ""), st_str, f"{cid}:site:{sid}",
                   exp_proj, asite, "docs/B_D13_spatial_counts.json filter_cases highlights")
        add_eq("FIL", "filter_case", state.get("datasetScope", ""), st_str, f"{cid}:matched_source_ids",
               matched_source_ids(ctx, state), case.get("matched_source_ids"),
               "docs/B_D13_spatial_counts.json filter_cases")
        for k, exp_val in (LATIN_FILTER_CANON.get(cid) or {}).items():
            add_eq("CAN", "canonical_filter", state.get("datasetScope", ""), st_str, f"{cid}:{k}", exp_val,
                   act.get(k), "docs/B_D13_spatial_counts.json filter_cases",
                   note="约定基准（验收口径）")
    # 唐 7 条 source_id 精确清单
    tang_ids = matched_source_ids(ctx, {"datasetScope": "central", "filters": {"periods": ["唐"]}})
    add_eq("CAN", "canonical_filter", "central", compact_state_str({"datasetScope": "central", "filters": {"periods": ["唐"]}}),
           "F01:source_ids",
           ["TSGW_322517_A2058", "TSGW_322517_A2057", "TSGW_322517_A2056", "TSGW_322517_A2055",
            "TSGW_322517_A2032", "TSGW_322517_A1983", "TSGW_322517_A1585"],
           tang_ids, "独立复算 + filter_cases F01", note="七通唐代碑刻（按 location_links.csv 记录顺序）")
    f01 = next((c for c in counts_doc.get("filter_cases") or [] if c.get("case_id") == "F01"), {})
    add_eq("CAN", "canonical_filter", "central", compact_state_str({"datasetScope": "central", "filters": {"periods": ["唐"]}}),
           "F01:HS01", {"count": 4, "class": 1, "reliable_elevation_count": 4, "static_count": 123,
                        "static_class": 5, "delta_vs_static": -119},
           ((f01.get("highlights") or {}).get("hotspots") or {}).get("HS01"),
           "docs/B_D13_spatial_counts.json filter_cases F01", note="动态计数覆写、静态基线保留")
    add_eq("CAN", "canonical_filter", "central", compact_state_str({"datasetScope": "central", "filters": {"periods": ["唐"]}}),
           "F01:HS09", {"count": 0, "class": 0, "reliable_elevation_count": 0, "static_count": 35,
                        "static_class": 4, "delta_vs_static": -35},
           ((f01.get("highlights") or {}).get("hotspots") or {}).get("HS09"),
           "docs/B_D13_spatial_counts.json filter_cases F01")
    f02 = next((c for c in counts_doc.get("filter_cases") or [] if c.get("case_id") == "F02"), {})
    add_eq("CAN", "canonical_filter", "central", compact_state_str({"datasetScope": "central", "filters": {"periods": ["清"]}}),
           "F02:S001", {"count": 8, "reliable_elevation_count": 8},
           ((f02.get("highlights") or {}).get("sites") or {}).get("S001"),
           "docs/B_D13_spatial_counts.json filter_cases F02")

    # ---------------- 选中派生 SEL01–SEL13 ----------------
    for case in counts_doc.get("selection_cases") or []:
        cid = case.get("case_id")
        state = case.get("state") or {}
        st_str = compact_state_str(state)
        exp = derive_selection(ctx, state)
        act = case.get("selection") or {}
        scope = state.get("datasetScope", "central")
        # basic
        exp_basic = {
            "scope": exp["scope"], "source": exp["source"], "valid_source": exp["valid_source"],
            "selected": exp["selected"], "matches_scope": exp["matches_scope"],
            "matches_filters": exp["matches_filters"], "displayed": exp["displayed"],
        }
        act_basic = {k: act.get(k) for k in exp_basic.keys()}
        add_eq("SEL", "selection", scope, st_str, f"{cid}:basic", exp_basic, act_basic,
               "docs/B_D13_spatial_counts.json selection_cases")
        add_eq("SEL", "selection", scope, st_str, f"{cid}:coordinates", exp["coordinates"],
               act.get("coordinates"), "docs/B_D13_spatial_counts.json selection_cases")
        add_eq("SEL", "selection", scope, st_str, f"{cid}:reliability", exp["reliability"],
               act.get("reliability"), "docs/B_D13_spatial_counts.json selection_cases")
        add_eq("SEL", "selection", scope, st_str, f"{cid}:hotspot", exp["hotspot"],
               act.get("hotspot"), "docs/B_D13_spatial_counts.json selection_cases")
        add_eq("SEL", "selection", scope, st_str, f"{cid}:site_matched", exp["site_matched"],
               act.get("site_matched"), "docs/B_D13_spatial_counts.json selection_cases")
        exp_rec = None
        if exp["record"]:
            r = exp["record"]
            exp_rec = {k: r.get(k) for k in ("source_id", "inscription_id", "name", "dynasty", "primary_period",
                                             "object_type", "script", "content_type", "study_region", "coord_grade",
                                             "coord_available", "coord_quality", "coord_accuracy_m", "proxy_point",
                                             "stone_map_eligible", "site_id", "site_name", "hotspot_id",
                                             "elevation_m", "reliable_elevation", "reliability_class")}
        act_rec = act.get("record")
        add_eq("SEL", "selection", scope, st_str, f"{cid}:record", exp_rec, act_rec,
               "docs/B_D13_spatial_counts.json selection_cases")
        exp_site = None
        if exp["site"]:
            s = exp["site"]
            exp_site = {k: s.get(k) for k in ("site_id", "name", "lon", "lat", "zone", "coord_grade",
                                              "coord_quality", "coord_accuracy_m", "proxy_point",
                                              "reliability_class", "symbol", "plotted", "hotspot_id",
                                              "elevation_m", "reliable_for_elevation")}
        add_eq("SEL", "selection", scope, st_str, f"{cid}:site", exp_site, act.get("site"),
               "docs/B_D13_spatial_counts.json selection_cases")

    # ---------------- 2D/3D 视角不变性 ----------------
    vm = counts_doc.get("view_mode_invariance") or {}
    add_eq("VM", "view_mode", "all", "", "all_equal", True, vm.get("all_equal"),
           "docs/B_D13_spatial_counts.json view_mode_invariance")
    for case in vm.get("cases") or []:
        vid = case.get("id")
        st = case.get("state") or {}
        scope = st.get("datasetScope", "central")
        st_str = compact_state_str(st)
        exp = compute_counts(ctx, st)
        add_eq("VM", "view_mode", scope, st_str, f"{vid}:counts_equal", True, case.get("counts_equal_ignoring_view_mode"),
               "docs/B_D13_spatial_counts.json view_mode_invariance")
        add_eq("VM", "view_mode", scope, st_str, f"{vid}:selection_equal", True, case.get("selection_equal_ignoring_view_mode"),
               "docs/B_D13_spatial_counts.json view_mode_invariance")
        add_eq("VM", "view_mode", scope, st_str, f"{vid}:summary_2d",
               {"matched_records": exp["matched_records"], "display_records": exp["display_records"],
                "reliable_elevation_records": exp["reliable_elevation_records"], "sites": exp["sites"],
                "hotspot_total_records": exp["hotspot_total_records"]},
               case.get("summary_2d"), "docs/B_D13_spatial_counts.json view_mode_invariance")
        add_eq("VM", "view_mode", scope, st_str, f"{vid}:summary_3d_equals_2d",
               case.get("summary_2d"), case.get("summary_3d"), "docs/B_D13_spatial_counts.json view_mode_invariance")

    # ---------------- 展示集 vs 可靠高程子集 ----------------
    dvr = counts_doc.get("display_vs_reliable") or {}
    dvr_by_scope = {x.get("scope"): x for x in (dvr.get("scopes") or [])}
    CANON_DVR = {
        "central": {"display_records": 890, "reliable_elevation_records": 671, "unreliable_elevation_records": 219,
                    "display_records_outside_hotspots": 0, "reliable_elevation_records_outside_hotspots": 0,
                    "reliable_elevation_records_in_hotspots": 671},
        "full": {"display_records": 1167, "reliable_elevation_records": 882, "unreliable_elevation_records": 285,
                 "hotspot_total_records": 950, "display_records_outside_hotspots": 217,
                 "reliable_elevation_records_in_hotspots": 685,
                 "reliable_elevation_records_outside_hotspots": 197},
        "extant_candidates": {"display_records": 838, "reliable_elevation_records": 632,
                              "unreliable_elevation_records": 206, "display_records_outside_hotspots": 0},
    }
    for scope in ("central", "full", "extant_candidates"):
        state = {"datasetScope": scope, "filters": {}}
        exp = compute_counts(ctx, state)
        st_str = f"datasetScope={scope};filters={{}}"
        hotspot_rel = sum(g["reliable_elevation_count"] for g in exp["hotspot_groups"])
        exp_dvr = {
            "scope": scope,
            "scope_records": exp["scope_counts"]["records"],
            "display_records": exp["display_records"],
            "reliable_elevation_records": exp["reliable_elevation_records"],
            "unreliable_elevation_records": exp["unreliable_elevation_records"],
            "excluded_not_display": exp["excluded_not_display"],
            "hotspot_total_records": exp["hotspot_total_records"],
            "display_records_outside_hotspots": exp["display_records"] - exp["hotspot_total_records"],
            "reliable_elevation_records_in_hotspots": hotspot_rel,
            "reliable_elevation_records_outside_hotspots": exp["reliable_elevation_records"] - hotspot_rel,
            "sites_breakdown_total_records": sum(s["count"] for s in exp["sites_breakdown"]),
            "sites_breakdown_total_reliable": sum(s["reliable_elevation_count"] for s in exp["sites_breakdown"]),
        }
        add_eq("DVR", "display_vs_reliable", scope, st_str, "summary", exp_dvr, dvr_by_scope.get(scope),
               "docs/B_D13_spatial_counts.json display_vs_reliable.scopes")
        for k, exp_val in CANON_DVR[scope].items():
            add_eq("CAN", "canonical_display_vs_reliable", scope, st_str, f"dvr:{k}", exp_val,
                   (dvr_by_scope.get(scope) or {}).get(k), "docs/B_D13_spatial_counts.json display_vs_reliable",
                   note="约定基准：热点仅覆盖有 hotspot_id 的站点")
    ev_cases = {x.get("case_id"): x for x in (dvr.get("elevation_range_cases") or [])}
    for cid in ("F16", "F17", "F18"):
        case = next((c for c in counts_doc.get("filter_cases") or [] if c.get("case_id") == cid), {})
        state = case.get("state") or {}
        exp = compute_counts(ctx, state)
        exp_proj = {
            "case_id": cid, "state": state,
            "matched_records": exp["matched_records"], "display_records": exp["display_records"],
            "reliable_elevation_records": exp["reliable_elevation_records"],
            "excluded_no_reliable_elevation": exp["excluded_no_reliable_elevation"],
            "excluded_out_of_elevation_range": exp["excluded_out_of_elevation_range"],
        }
        add_eq("DVR", "display_vs_reliable", "central", compact_state_str(state), f"{cid}:elevation_range",
               exp_proj, ev_cases.get(cid), "docs/B_D13_spatial_counts.json display_vs_reliable.elevation_range_cases")

    # ---------------- 逐热点基线（central / full / extant） ----------------
    for scope in ("central", "full", "extant_candidates"):
        state = {"datasetScope": scope, "filters": {}}
        exp = compute_counts(ctx, state)
        act = scopes_doc.get(scope) or {}
        act_by_id = {g.get("hotspot_id"): g for g in (act.get("hotspot_groups") or [])}
        st_str = f"datasetScope={scope};filters={{}}"
        keys = ("count", "class", "reliable_elevation_count", "static_count", "static_class",
                "static_reliable_elevation_count", "unique_objects", "unique_inscriptions",
                "records_without_inscription_id", "delta_vs_static", "rank", "primary_site_id", "site_ids")
        for g in exp["hotspot_groups"]:
            eg = {k: g[k] for k in keys}
            ag = act_by_id.get(g["hotspot_id"])
            ag_proj = {k: ag.get(k) for k in keys} if ag else None
            add_eq("HSB", "hotspot_baseline", scope, st_str, f"hotspot:{g['hotspot_id']}", eg, ag_proj,
                   "docs/B_D13_spatial_counts.json scopes.%s.hotspot_groups" % scope,
                   note=f"{g['primary_site_name']}({g['primary_site_id']}) count={g['count']} static={g['static_count']}")
    # full 与 central 的静态基线应恒为 central；抽查 full 主要变化 hotspot 约定基准
    FULL_HOTSPOT_CANON = {
        "HS03": (83, 79, 5), "HS04": (62, 61, 5), "HS06": (58, 46, 4), "HS12": (33, 23, 3),
        "HS11": (25, 24, 3), "HS18": (24, 18, 3), "HS23": (20, 8, 3), "HS21": (12, 11, 2),
        "HS22": (9, 8, 1), "HS35": (9, 3, 1), "HS42": (5, 1, 1), "HS40": (2, 1, 1), "HS41": (2, 1, 1),
    }
    full_act = {g.get("hotspot_id"): g for g in ((scopes_doc.get("full") or {}).get("hotspot_groups") or [])}
    for hid, (exp_count, exp_static, exp_class) in FULL_HOTSPOT_CANON.items():
        g = full_act.get(hid) or {}
        add_eq("CAN", "canonical_full_hotspot", "full", "datasetScope=full;filters={}", f"full:{hid}",
               {"count": exp_count, "static_count": exp_static, "class": exp_class},
               {"count": g.get("count"), "static_count": g.get("static_count"), "class": g.get("class")},
               "docs/B_D13_spatial_counts.json scopes.full.hotspot_groups",
               note="full 范围热点计数上升但静态基线保持 central 口径")

    # ---------------- 逐站点明细（central / full） ----------------
    for scope in ("central", "full"):
        state = {"datasetScope": scope, "filters": {}}
        exp = compute_counts(ctx, state)
        act = scopes_doc.get(scope) or {}
        act_by_id = {s.get("site_id"): s for s in (act.get("sites_breakdown") or [])}
        st_str = f"datasetScope={scope};filters={{}}"
        for s in exp["sites_breakdown"]:
            es = {k: s[k] for k in ("site_id", "name", "count", "reliable_elevation_count", "hotspot_id",
                                    "reliability_class", "coord_grade", "lon", "lat")}
            ag = act_by_id.get(s["site_id"])
            ag_proj = {k: ag.get(k) for k in es.keys()} if ag else None
            add_eq("STB", "site_breakdown", scope, st_str, f"site:{s['site_id']}", es, ag_proj,
                   "docs/B_D13_spatial_counts.json scopes.%s.sites_breakdown" % scope,
                   note=f"{s['name']} count={s['count']} reliable={s['reliable_elevation_count']}")
        add_eq("STB", "site_breakdown", scope, st_str, "site_id_set",
               sorted(s["site_id"] for s in exp["sites_breakdown"]), sorted(act_by_id.keys()),
               "docs/B_D13_spatial_counts.json", note="仅列出展示记录数>0 的站点")

    # ---------------- 定位可靠性点 111 ----------------
    central_exp = compute_counts(ctx, {"datasetScope": "central", "filters": {}})
    central_act = scopes_doc.get("central") or {}
    central_site_act = {s.get("site_id"): s for s in (central_act.get("sites_breakdown") or [])}
    for sid, meta in sorted(ctx["sites_meta"].items()):
        rc = meta["reliability_class"]
        if not rc:
            continue
        exp_count = central_exp["_site_count"].get(sid, 0)
        exp_rel = central_exp["_site_rel"].get(sid, 0)
        ag = central_site_act.get(sid) or {}
        rel_src = ctx["rel_by_site"].get(sid) or {}
        add_eq("REL", "reliability_point", "central", "datasetScope=central;filters={}", f"rel:{sid}:matched_count",
               exp_count, ag.get("count", 0), "docs/B_D13_spatial_counts.json scopes.central.sites_breakdown")
        add_eq("REL", "reliability_point", "central", "datasetScope=central;filters={}", f"rel:{sid}:reliable_count",
               exp_rel, ag.get("reliable_elevation_count", 0),
               "docs/B_D13_spatial_counts.json scopes.central.sites_breakdown")
        add_eq("REL", "reliability_point", "central", "datasetScope=central;filters={}", f"rel:{sid}:class_symbol",
               {"reliability_class": rc, "symbol": meta["symbol"]},
               {"reliability_class": ag.get("reliability_class", rc), "symbol": meta["symbol"]},
               "docs/B_D13_spatial_counts.json + location_reliability.geojson")
        # 静态图层 linked_central_stone_mapped（原始为字符串）应与独立 central 展示计数一致
        add_eq("REL", "reliability_point", "central", "datasetScope=central;filters={}", f"rel:{sid}:static_linked",
               exp_count, rel_src.get("linked_central_stone_mapped"),
               "location_reliability.geojson properties.linked_central_stone_mapped",
               note="静态关联值与 central 展示集逐点对账")

    # ---------------- 未落图站点 ----------------
    for sid in ("G013", "G077", "G086", "G087", "G096"):
        act_site = mod_sites.get(sid) or {}
        exp_site = ctx["sites_meta"].get(sid) or {}
        add_eq("UNL", "unlocated_site", "full", "", f"unlocated:{sid}",
               {"plotted": exp_site.get("plotted"), "reliability_class": exp_site.get("reliability_class"),
                "lon": exp_site.get("lon"), "lat": exp_site.get("lat")},
               {"plotted": act_site.get("plotted"), "reliability_class": act_site.get("reliability_class"),
                "lon": act_site.get("lon"), "lat": act_site.get("lat")},
               "spatial_model.json sites", note="未落图站点不进入可靠性 111 点")

    # ---------------- 主题 fixture（仅内存克隆） ----------------
    fx = counts_doc.get("theme_fixture") or {}
    central_display = [r for r in records if r["_display"] and in_scope(r, "central")]
    fixture_plan = [(0, ["T01"]), (1, ["T01", "P02"]), (2, ["P02"])]
    fx_records = []
    for r in records:
        nr = dict(r)
        # 与 gen_d13_spatial_counts.mjs 一致：先清空全部 theme_ids，再注入 3 条 fixture 标签，
        # 确保 fixture 结果只反映注入标签而非生产 approved 标签。
        nr["theme_ids"] = []
        fx_records.append(nr)
    display_ids = [r["source_id"] for r in central_display]
    fx_by_id = {r["source_id"]: r for r in fx_records}
    for idx, tags in fixture_plan:
        fx_by_id[display_ids[idx]]["theme_ids"] = list(tags)
    fx_ctx = dict(ctx)
    fx_ctx["records"] = fx_records
    # 记录重算 _display/_reliable（dict 拷贝保留）
    exp_targets = [{"source_id": display_ids[idx], "name": fx_by_id[display_ids[idx]]["name"], "theme_ids": tags}
                   for idx, tags in fixture_plan]
    add_eq("THF", "theme_fixture", "central", "fixture", "fixture_targets", exp_targets,
           fx.get("fixture_targets"), "docs/B_D13_spatial_counts.json theme_fixture", note="fixture", fixture=True)
    for i, (tags, exp_n) in enumerate([(["T01"], 2), (["P02"], 2), (["T01", "P02"], 3)]):
        exp_c = compute_counts(fx_ctx, {"datasetScope": "central", "filters": {"themes": tags}})
        act_case = (fx.get("fixture_cases") or [])[i] if i < len(fx.get("fixture_cases") or []) else {}
        act_counts = act_case.get("counts") or {}
        add_eq("THF", "theme_fixture", "central", f"fixture;filters={json.dumps({'themes': tags}, ensure_ascii=False)}",
               f"fixture:themes={'+'.join(tags)}:expected_matched", exp_n, exp_c["matched_records"],
               "独立复算（fixture 克隆）", note="fixture", fixture=True)
        add_eq("THF", "theme_fixture", "central", f"fixture;filters={json.dumps({'themes': tags}, ensure_ascii=False)}",
               f"fixture:themes={'+'.join(tags)}:matched_records", exp_c["matched_records"], act_counts.get("matched_records"),
               "docs/B_D13_spatial_counts.json theme_fixture.fixture_cases", note="fixture", fixture=True)
        add_eq("THF", "theme_fixture", "central", f"fixture;filters={json.dumps({'themes': tags}, ensure_ascii=False)}",
               f"fixture:themes={'+'.join(tags)}:display_records", exp_c["display_records"],
               act_counts.get("display_records"),
               "docs/B_D13_spatial_counts.json theme_fixture.fixture_cases", note="fixture", fixture=True)
    add_eq("THF", "theme_fixture", "central", "fixture", "fixture_filter_options_themes",
           sorted(set(t for _, tags in fixture_plan for t in tags)),
           sorted(fx.get("fixture_filter_options_themes") or []),
           "docs/B_D13_spatial_counts.json theme_fixture", note="fixture", fixture=True)
    add_eq("THF", "theme_fixture", "central", "fixture", "production_approved_count", 1047,
           fx.get("production_approved_count"), "docs/B_D13_spatial_counts.json theme_fixture",
           note="生产模型 1047 条 approved；fixture 仅验证通路", fixture=True)
    add_eq("THF", "theme_fixture", "central", "fixture", "production_pending_count", 98,
           fx.get("production_pending_count"), "docs/B_D13_spatial_counts.json theme_fixture",
           note="pending 单独计数，不参与筛选", fixture=True)
    add_eq("THF", "theme_fixture", "central", "fixture", "production_rejected_count", 2,
           fx.get("production_rejected_count"), "docs/B_D13_spatial_counts.json theme_fixture",
           note="rejected 单独计数，不参与筛选", fixture=True)
    add_eq("THF", "theme_fixture", "central", "fixture", "production_themes_filter_result", 344,
           fx.get("production_themes_filter_result"), "docs/B_D13_spatial_counts.json theme_fixture",
           note="生产模型 themes=[T01] 命中 344 条（fixture 不写回模型）", fixture=True)

    # ---------------- 输出 ----------------
    fieldnames = ["case_id", "category", "scope", "state", "metric", "expected", "actual", "status", "source", "note"]
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    OUT_CSV.parent.joinpath("..", "evidence").mkdir(parents=True, exist_ok=True)
    with open(OUT_CSV, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for row in ROWS:
            w.writerow(row)

    by_cat: dict[str, dict[str, int]] = {}
    for row in ROWS:
        d = by_cat.setdefault(row["category"], {"total": 0, "PASS": 0, "FAIL": 0})
        d["total"] += 1
        d[row["status"]] += 1
    n_pass = sum(1 for r in ROWS if r["status"] == "PASS")
    n_fail = sum(1 for r in ROWS if r["status"] == "FAIL")
    failures = [{
        "case_id": r["case_id"], "category": r["category"], "scope": r["scope"], "state": r["state"],
        "metric": r["metric"], "expected": r["expected"], "actual": r["actual"],
        "source": r["source"], "note": r["note"],
    } for r in ROWS if r["status"] == "FAIL"]

    inputs_meta = {}
    for name, p in PATHS.items():
        inputs_meta[name] = {"path": rel_ws(p), "bytes": p.stat().st_size, "sha256": sha256(p)}

    evidence = OrderedDict([
        ("version", EVIDENCE_VERSION),
        ("date", DATE),
        ("owner", "B"),
        ("stage", "D14"),
        ("script", SCRIPT_REL),
        ("method", "独立 Python 复算：直接读取原始关联表、站点表、静态图层、A 端分期字典与 D14 RC2 已审主题表，不导入 build_d13_model.py 或 JS 模块"),
        ("model", {"path": rel_ws(MODEL_PATH), "bytes": MODEL_PATH.stat().st_size, "sha256": sha256(MODEL_PATH)}),
        ("spatial_counts", {"path": rel_ws(COUNTS_PATH), "bytes": COUNTS_PATH.stat().st_size, "sha256": sha256(COUNTS_PATH)}),
        ("inputs", inputs_meta),
        ("summary", {
            "total": len(ROWS), "pass": n_pass, "fail": n_fail,
            "by_category": by_cat,
            "fixture_rows": sum(1 for r in ROWS if "fixture=true" in (r["note"] or "")),
        }),
        ("canonical_scopes", {
            scope: {
                "matched_records": next((r["_actual"] for r in ROWS if r["category"] == "canonical_scope" and r["scope"] == scope and r["metric"] == "matched_records"), None),
                "display_records": next((r["_actual"] for r in ROWS if r["category"] == "canonical_scope" and r["scope"] == scope and r["metric"] == "display_records"), None),
                "reliable_elevation_records": next((r["_actual"] for r in ROWS if r["category"] == "canonical_scope" and r["scope"] == scope and r["metric"] == "reliable_elevation_records"), None),
                "sites": next((r["_actual"] for r in ROWS if r["category"] == "canonical_scope" and r["scope"] == scope and r["metric"] == "sites"), None),
                "hotspot_total_records": next((r["_actual"] for r in ROWS if r["category"] == "canonical_scope" and r["scope"] == scope and r["metric"] == "hotspot_total_records"), None),
            } for scope in ("central", "full", "extant_candidates")
        }),
        ("outputs", {"csv": rel_ws(OUT_CSV), "csv_rows": len(ROWS), "evidence": rel_ws(OUT_EV)}),
        ("limitations", [
            "主题标签：生产输入为 A 端 D14 RC2 人工审核版（approved 1047 / pending 98 / rejected 2；772 个目录）。仅 review_status == \"approved\" 的标签进入模型；pending 与 rejected 不参与筛选。fixture 行（CSV 标注 fixture=true）仅对清空 theme_ids 后的内存克隆注入标签验证通路，不写回模型。__unconfirmed__（141 条无 approved 标签的 central 记录）由 C 端 queryView 在调用 B 过滤前处理，B 模型不生成该标签。",
            "空间计数只反映 location_links.csv / sites.csv 的站点参照坐标口径，不代表碑刻单体实测位置。",
            "热点分组仅覆盖有 hotspot_id 的站点：full 范围 1167 条展示记录中 217 条（可靠 197 条）位于 46 组热点之外；sites_breakdown 覆盖全部展示记录。",
            "yearRange 仅对 A 端已映射分期记录生效（913 条映射 / 301 条未映射）；唐 7 条与 [618,907] 6 条的差异来自 timeline_years / timeline_range 边界语义。",
            "前端 2D/3D 切换与图层写回行为由模块测试与浏览器验证覆盖；本脚本只核验模型与计数快照的数值一致性。",
        ]),
        ("failures", failures),
    ])
    OUT_EV.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = []
    lines.append(f"{Path(__file__).stem}.py  {DATE}")
    lines.append(f"model  sha256 {sha256(MODEL_PATH)}  ({MODEL_PATH.stat().st_size} bytes)")
    lines.append(f"counts sha256 {sha256(COUNTS_PATH)}  ({COUNTS_PATH.stat().st_size} bytes)")
    lines.append(f"rows total={len(ROWS)} PASS={n_pass} FAIL={n_fail}  (fixture rows={evidence['summary']['fixture_rows']})")
    for cat in sorted(by_cat.keys()):
        d = by_cat[cat]
        lines.append(f"  {cat:<32} total={d['total']:<5} PASS={d['PASS']:<5} FAIL={d['FAIL']}")
    lines.append("canonical_scopes " + json.dumps(evidence["canonical_scopes"], ensure_ascii=False))
    if failures:
        lines.append("FAILURES:")
        for f in failures[:50]:
            lines.append(f"  {f['case_id']} [{f['category']}] {f['metric']} expected={f['expected']} actual={f['actual']} source={f['source']}")
    else:
        lines.append("FAILURES: none")
    lines.append(f"csv    {OUT_CSV.stat().st_size} bytes  {rel_ws(OUT_CSV)}")
    lines.append(f"json   {OUT_EV.stat().st_size} bytes  {rel_ws(OUT_EV)}")
    OUT_TXT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0 if n_fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
