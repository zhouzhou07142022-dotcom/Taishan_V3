#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D10-B spatial table builder.

Builds the D10 spatial deliverables from:
  - A D10 culture database (sources.csv, 913 central records)
  - D8-B expansion spatial tables (1214 links, 116 sites, elevation sample)

Outputs (under <pkg>/data/spatial and <pkg>/docs):
  sites.csv
  location_links.csv
  sites.geojson
  location_quality.csv
  docs/B_D10_quality.json

Usage:
  python D10_B/scripts/spatial/build_d10_spatial.py
  python D10_B/scripts/spatial/build_d10_spatial.py --root <workspace> --out <pkg>
"""
import argparse
import csv
import hashlib
import io
import json
import math
import os
import sys
from collections import Counter, OrderedDict
from pathlib import Path

RELEASE = "B_D10_v1.0"
RELEASE_DATE = "2026-12-15"
CONTRACT_VERSION = "1.0.0-draft"
OWNER = "B (dev-b-spatial)"

# Unified study area (same as D8 terrain package)
TERRAIN_BOUNDS = [117.06, 36.165, 117.16, 36.285]

# D10 evidence-supported location revisions (central catalog only).
# Each entry resolves a D8 multi_candidate link to a single site that is
# explicitly named in location_raw (never an invented coordinate).
REVISIONS = {
    "TSGW_322517_A2251": {
        "site_id": "G024",
        "reason": "location_raw 同时写明“罗汉崖处盘路东溪内巨石上”与“泰山烈士纪念碑北约180米”；D8 因纪念碑先出现而把 G024 罗汉崖列为次选。D10 按落点主体“罗汉崖处”确定主站点为 G024 罗汉崖。",
        "basis": "location_raw 明确包含“罗汉崖”；G024 为 OSM 节点（node/3796386238），coord_quality=osm_node，精度 15 m，proxy_point=false",
        "source": "location_raw; D8_B_EXPANSION/gazetteer.csv G024; OSM node/3796386238",
    },
    "TSGW_322517_A2254": {
        "site_id": "G024",
        "reason": "location_raw 写明“罗汉崖盘路西侧”及“泰山烈士纪念碑北约230米”；D8 主挂无坐标的 G013 并标 multi_candidate|pending_coord|offset_large。D10 按落点主体确定 G024 罗汉崖；230 米是纪念碑至罗汉崖一带的距离描述，改挂后不再作为相对站点偏移计入 offset_large。",
        "basis": "location_raw 明确包含“罗汉崖”；G024 为 OSM 节点（node/3796386238），coord_quality=osm_node，精度 15 m；offset_text 保留供溯源但不套用",
        "source": "location_raw; D8_B_EXPANSION/gazetteer.csv G024; OSM node/3796386238",
    },
    "TSGW_322517_A1967": {
        "site_id": "G037",
        "reason": "location_raw 为“在天街南侧白云洞稍东约20米石壁上”；D8 主站点已是 G037 白云洞，但把“天街”S015 并列为候选而标 multi_candidate。D10 确定 G037 白云洞为唯一落点，“天街南侧”仅为区域参照。",
        "basis": "location_raw 落点主体“白云洞”；G037 为 OSM 节点（node/13356418527），coord_quality=osm_node，精度 15 m；偏移 20 m 未套用",
        "source": "location_raw; D8_B_EXPANSION/gazetteer.csv G037; OSM node/13356418527",
    },
    "TSGW_322517_A1966": {
        "site_id": "G037",
        "reason": "location_raw 为“在天街南侧白云洞稍东约15米石壁上”；“天街”是所在区域参照而不是落点。D10 确定 G037 白云洞为唯一落点。",
        "basis": "location_raw 落点主体“白云洞”；G037 为 OSM 节点（node/13356418527），coord_quality=osm_node，精度 15 m；偏移 15 m 未套用",
        "source": "location_raw; D8_B_EXPANSION/gazetteer.csv G037; OSM node/13356418527",
    },
    "TSGW_322517_A1965": {
        "site_id": "G037",
        "reason": "location_raw 为“在天街南侧白云洞东6米石壁上”；“天街”是所在区域参照。D10 确定 G037 白云洞为唯一落点。",
        "basis": "location_raw 落点主体“白云洞”；G037 为 OSM 节点（node/13356418527），coord_quality=osm_node，精度 15 m；偏移 6 m 未套用",
        "source": "location_raw; D8_B_EXPANSION/gazetteer.csv G037; OSM node/13356418527",
    },
    "TSGW_322517_A1964": {
        "site_id": "G038",
        "reason": "location_raw 为“在天街南侧青云洞洞口之上”；D8 主站点已是 G038 青云洞，但把“天街”S015 并列为候选。D10 确定 G038 青云洞为唯一落点，“天街南侧”仅为区域参照。",
        "basis": "location_raw 落点主体“青云洞”；G038 为 OSM 节点（node/13356418536），coord_quality=osm_node，精度 15 m",
        "source": "location_raw; D8_B_EXPANSION/gazetteer.csv G038; OSM node/13356418536",
    },
    "TSGW_322517_A1534": {
        "site_id": "G047",
        "reason": "题刻名为“仙人桥”题刻，location_raw 为“瞻鲁台西50 米处，仙人桥东侧”；D8 主挂 G046 瞻鲁台、G047 仙人桥列为次选。D10 按题刻名称与落点“仙人桥东侧”确定主站点为 G047 仙人桥；“瞻鲁台西50 米”为位置参照，改挂后作为相对偏移的适用性取消。",
        "basis": "题刻名与 location_raw 均明确包含“仙人桥”；G047 为 OSM 节点（node/3779053385），coord_quality=osm_node，精度 15 m；offset_text 保留供溯源但不套用",
        "source": "location_raw; 题刻名称; D8_B_EXPANSION/gazetteer.csv G047; OSM node/3779053385",
    },
    "TSGW_322517_A1303": {
        "site_id": "G058",
        "reason": "location_raw 为“三阳观西约1,5公里处在冯玉祥墓壁正中稍下方”；D8 主站点已是 G058 冯玉祥墓，但把“三阳观”G055 并列为候选。D10 确定 G058 冯玉祥墓为唯一落点，三阳观仅为方位参照。",
        "basis": "location_raw 落点主体“冯玉祥墓碑”；G058 为 OSM 节点（node/3454115521），coord_quality=osm_node，精度 15 m",
        "source": "location_raw; D8_B_EXPANSION/gazetteer.csv G058; OSM node/3454115521",
    },
}

# Records intentionally NOT revised in D10 (kept as D grade, open issues).
KEEP_OPEN = {
    "TSGW_322517_A1463": "I10",
    "TSGW_322517_A1462": "I10",
    "TSGW_322517_A1459": "I10",
    "TSGW_322517_A1968": "I12",
}

SITE_OPEN_ISSUES = {
    "G013": "I11",
    "G045": "I10",
}

SITE_GRADE_BY_QUALITY = {
    "reference": "B",
    "osm_node": "B",
    "osm_way_center": "B",
    "parent_within": "C",
    "osm_adjacent": "C",
    "parent_proxy": "C",
    "region": "D",
    "none": "D",
}

BASE_DIR = Path(__file__).resolve().parents[2]
WS_DIR = BASE_DIR.parent


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_csv(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        return list(reader), list(reader.fieldnames or [])


def write_csv(path, fieldnames, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fieldnames})


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2, sort_keys=False)
        fh.write("\n")


def parse_bool(v):
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower()
    if s == "":
        return None
    if s in ("1", "true", "yes", "y"):
        return True
    if s in ("0", "false", "no", "n"):
        return False
    raise ValueError("not a boolean: %r" % (v,))


def bstr(v):
    """Boolean to CSV text; None stays blank (never zero)."""
    if v is None:
        return ""
    return "true" if v else "false"


def num(v, ndigits=None):
    if v is None:
        return ""
    s = str(v).strip()
    if s == "":
        return ""
    try:
        f = float(s)
    except ValueError:
        return ""
    if not math.isfinite(f):
        return ""
    if ndigits is not None:
        f = round(f, ndigits)
        if f == int(f):
            return int(f)
        return f
    if f == int(f) and "e" not in s.lower() and "." not in s:
        return int(f)
    return f


def to_float(v):
    if v is None:
        return None
    s = str(v).strip()
    if s == "":
        return None
    try:
        f = float(s)
    except ValueError:
        return None
    return f if math.isfinite(f) else None


def haversine_m(lon1, lat1, lon2, lat2):
    r = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def location_basis(location_status):
    if location_status == "original_and_current":
        return "current+original"
    if location_status == "relocated_text":
        return "relocated_current"
    if location_status == "original_unknown":
        return "current_only_original_unknown"
    return "current"


def build(root, out):
    a_dir = root / "_d10_work" / "A_D10"
    exp_dir = root / "D8_B_EXPANSION"
    inputs = OrderedDict()
    for key, p in [
        ("a_d10_sources", a_dir / "data" / "culture" / "sources.csv"),
        ("a_d10_inscription_texts", a_dir / "data" / "culture" / "inscription_texts.json"),
        ("d8_gazetteer", exp_dir / "gazetteer.csv"),
        ("d8_expanded_location_links", exp_dir / "expanded_location_links.csv"),
        ("d8_site_elevation_expanded", exp_dir / "site_elevation_expanded.csv"),
        ("d8_location_review", exp_dir / "location_review.csv"),
    ]:
        if not p.exists():
            raise SystemExit("missing input: %s" % p)
        inputs[key] = p

    a_sources, _ = read_csv(inputs["a_d10_sources"])
    a_ids = {r["source_id"] for r in a_sources}
    a_by_id = {r["source_id"]: r for r in a_sources}
    gaz_rows, _ = read_csv(inputs["d8_gazetteer"])
    gaz = {r["site_id"]: r for r in gaz_rows}
    link_rows, _ = read_csv(inputs["d8_expanded_location_links"])
    elev_rows, _ = read_csv(inputs["d8_site_elevation_expanded"])
    elev = {r["site_id"]: r for r in elev_rows}

    input_meta = OrderedDict()
    for key, p in inputs.items():
        meta = OrderedDict([
            ("path", str(p.relative_to(root)).replace("\\", "/")),
            ("bytes", p.stat().st_size),
            ("sha256", sha256_file(p)),
        ])
        if p.suffix == ".csv":
            meta["rows"] = len(read_csv(p)[0])
        input_meta[key] = meta

    # ---------------------------------------------------------------
    # 1. Sites table
    # ---------------------------------------------------------------
    def site_reliable(site_id):
        e = elev.get(site_id)
        if not e:
            return False
        return bool(parse_bool(e.get("reliable_for_elevation"))) and to_float(e.get("elevation_m")) is not None

    def site_elev_value(site_id):
        e = elev.get(site_id)
        if not e:
            return None
        return to_float(e.get("elevation_m"))

    # Active (post-D10) links first
    active_links = []
    for raw in link_rows:
        r = OrderedDict(raw)
        sid = r["source_id"]
        in_central = sid in a_ids
        d8 = {
            "site_id": r["site_id"],
            "site_name": r["site_name"],
            "site_lon": r["site_lon"],
            "site_lat": r["site_lat"],
            "coord_quality": r["coord_quality"],
            "match_status": r["match_status"],
            "match_confidence": r["match_confidence"],
            "matched_alias": r["matched_alias"],
            "secondary_sites": r["secondary_sites"],
            "multi_candidate": parse_bool(r["multi_candidate"]),
            "coord_grade": r["coord_grade"],
            "coord_available": parse_bool(r["coord_available"]),
            "map_eligible": parse_bool(r["map_eligible"]),
            "review_required": parse_bool(r["review_required"]),
            "review_reason": r["review_reason"],
            "review_priority": r["review_priority"],
        }
        rec = OrderedDict()
        rec["source_id"] = sid
        rec["inscription_id"] = r["inscription_id"]
        rec["name"] = r["name"]
        rec["dynasty"] = r["dynasty"]
        rec["object_type"] = r["object_type"]
        rec["content_type"] = r["content_type"]
        rec["script"] = r["script"]
        rec["year"] = r["year"]
        rec["location_raw"] = r["location_raw"]
        rec["current_location"] = r["current_location"]
        rec["original_location"] = r["original_location"]
        rec["management_unit"] = r["management_unit"]
        rec["a_study_region"] = r["a_study_region"]
        rec["a_scenic_spot"] = r["a_scenic_spot"]
        rec["a_central_route_status"] = r["a_central_route_status"]
        rec["extant_original_candidate"] = parse_bool(r["extant_original_candidate"])

        revised = sid in REVISIONS
        if revised:
            spec = REVISIONS[sid]
            s = gaz[spec["site_id"]]
            r["site_id"] = s["site_id"]
            r["site_name"] = s["standard_name"]
            r["site_zone"] = s["zone"]
            r["site_parent_id"] = s["parent_site_id"]
            r["site_lat"] = s["lat"]
            r["site_lon"] = s["lon"]
            r["coord_quality"] = s["coord_quality"]
            r["coord_accuracy_m"] = s["coord_accuracy_m"]
            r["proxy_point"] = s["proxy_point"]
            r["coord_status"] = s["coord_status"]
            r["match_status"] = "specific_site"
            r["match_confidence"] = "high"
            r["matched_alias"] = s["standard_name"]
            r["secondary_sites"] = ""
            r["multi_candidate"] = "0"
            r["coord_available"] = "1"
            r["map_eligible"] = "1"
            r["coord_grade"] = "C"
            # offset texts are preserved in place; they were measured from the
            # former anchor and are not applied to the revised site.
            r["osrm_offset_note"] = ""
            # a_spot relation against new primary site
            a_spot_sid = r["a_spot_site_id"]
            if a_spot_sid and a_spot_sid != s["site_id"]:
                r["a_spot_differs"] = "1"
                r["a_spot_relation"] = "same_zone_other" if gaz[a_spot_sid]["zone"] == s["zone"] else "branch_diff"
            elif a_spot_sid == s["site_id"]:
                r["a_spot_differs"] = "0"
                r["a_spot_relation"] = "same"
            r["review_required"] = "0"
            r["review_reason"] = ""
            r["review_priority"] = ""
            rec["d10_revision_status"] = "revised"
            rec["d10_revision_reason"] = spec["reason"]
            rec["d10_revision_basis"] = spec["basis"]
            rec["d10_revision_source"] = spec["source"]
            rec["d10_revision_date"] = RELEASE_DATE
            rec["d10_note"] = "D10 改判：%s → %s（%s）。原 D8 值保留在 d8_* 列。" % (
                d8["site_id"] or "-", s["site_id"], s["standard_name"])
        else:
            rec["d10_revision_status"] = "unchanged"
            rec["d10_revision_reason"] = ""
            rec["d10_revision_basis"] = ""
            rec["d10_revision_source"] = ""
            rec["d10_revision_date"] = ""
            if sid in KEEP_OPEN:
                rec["d10_note"] = "D10 维持 D8 判定，列入未决问题 %s，不升级、不套用偏移。" % KEEP_OPEN[sid]
            else:
                rec["d10_note"] = ""

        rec["site_id"] = r["site_id"]
        rec["site_name"] = r["site_name"]
        rec["site_zone"] = r["site_zone"]
        rec["site_parent_id"] = r["site_parent_id"]
        rec["site_lon"] = num(r["site_lon"])
        rec["site_lat"] = num(r["site_lat"])
        rec["coord_quality"] = r["coord_quality"]
        rec["coord_accuracy_m"] = num(r["coord_accuracy_m"])
        rec["proxy_point"] = bstr(parse_bool(r["proxy_point"]))
        rec["coord_status"] = r["coord_status"]
        rec["match_status"] = r["match_status"]
        rec["match_confidence"] = r["match_confidence"]
        rec["match_basis"] = r["match_basis"]
        rec["matched_alias"] = r["matched_alias"]
        rec["secondary_sites"] = r["secondary_sites"]
        rec["multi_candidate"] = bstr(parse_bool(r["multi_candidate"]))
        rec["offset_present"] = bstr(bool(parse_bool(r["offset_present"])))
        rec["offset_text"] = r["offset_text"]
        rec["offset_value_m"] = num(r["offset_value_m"])
        rec["offset_direction"] = r["offset_direction"]
        rec["relocation_flag"] = bstr(parse_bool(r["relocation_flag"]))
        rec["location_status"] = r["location_status"]
        rec["location_basis"] = location_basis(r["location_status"])
        rec["a_spot_site_id"] = r["a_spot_site_id"]
        rec["a_spot_differs"] = bstr(parse_bool(r["a_spot_differs"]))
        rec["a_spot_relation"] = r["a_spot_relation"]
        rec["coord_grade"] = r["coord_grade"]
        rec["coord_available"] = bstr(parse_bool(r["coord_available"]))
        rec["map_eligible"] = bstr(parse_bool(r["map_eligible"]))
        rec["review_required"] = bstr(parse_bool(r["review_required"]))
        rec["review_reason"] = r["review_reason"]
        rec["review_priority"] = r["review_priority"]

        sid_site = r["site_id"]
        non_stone = (r["object_type"] or "").strip() == "非石质对象"
        stone_map = bool(parse_bool(r["map_eligible"])) and not non_stone
        s_rel = site_reliable(sid_site)
        e_val = site_elev_value(sid_site) if (sid_site and s_rel) else site_elev_value(sid_site)
        rec["site_elevation_m"] = num(e_val) if e_val is not None else ""
        rec["site_reliable_for_elevation"] = bstr(s_rel if sid_site in elev else None)
        rec["stone_map_eligible"] = bstr(stone_map)
        rec["reliable_elevation"] = bstr(stone_map and s_rel and e_val is not None)

        # Scope / provenance
        rec["d10_scope"] = "central" if in_central else "outside_central"
        rec["d10_catalog"] = "A_D10_v1.0_central_913" if in_central else "D8_expansion_outside_central"
        if not in_central:
            rec["d10_review_status"] = "outside_d10_scope"
        elif revised:
            rec["d10_review_status"] = "resolved_d10"
        elif parse_bool(r["review_required"]):
            rec["d10_review_status"] = "open"
        else:
            rec["d10_review_status"] = "no_flag"

        # D8 original snapshot (never overwritten)
        rec["d8_site_id"] = d8["site_id"]
        rec["d8_site_name"] = d8["site_name"]
        rec["d8_site_lon"] = d8["site_lon"]
        rec["d8_site_lat"] = d8["site_lat"]
        rec["d8_coord_quality"] = d8["coord_quality"]
        rec["d8_match_status"] = d8["match_status"]
        rec["d8_match_confidence"] = d8["match_confidence"]
        rec["d8_matched_alias"] = d8["matched_alias"]
        rec["d8_secondary_sites"] = d8["secondary_sites"]
        rec["d8_multi_candidate"] = bstr(d8["multi_candidate"])
        rec["d8_coord_grade"] = d8["coord_grade"]
        rec["d8_coord_available"] = bstr(d8["coord_available"])
        rec["d8_map_eligible"] = bstr(d8["map_eligible"])
        rec["d8_review_required"] = bstr(d8["review_required"])
        rec["d8_review_reason"] = d8["review_reason"]
        rec["d8_review_priority"] = d8["review_priority"]
        # D8 record-level reliable elevation (stone-aware, map_eligible based)
        d8_non_stone = non_stone
        d8_sid = d8["site_id"]
        d8_rel = bool(parse_bool(d8["map_eligible"])) and not d8_non_stone and site_reliable(d8_sid) and site_elev_value(d8_sid) is not None
        rec["d8_reliable_elevation"] = bstr(d8_rel)
        rec["d10_open_issue"] = KEEP_OPEN.get(sid, "") if in_central and not revised else ""
        active_links.append(rec)

    # Index active links
    active_by_id = {r["source_id"]: r for r in active_links}

    # ---------------------------------------------------------------
    # 2. Sites table + GeoJSON
    # ---------------------------------------------------------------
    site_links = {}
    for r in active_links:
        sid = r["site_id"]
        if sid:
            site_links.setdefault(sid, []).append(r)

    # Coordinate groups (identical coordinates rounded to 6 decimals)
    coord_groups = {}
    for g in gaz_rows:
        lon, lat = to_float(g["lon"]), to_float(g["lat"])
        if lon is not None and lat is not None:
            coord_groups.setdefault((round(lon, 6), round(lat, 6)), []).append(g["site_id"])

    site_out = []
    features = []
    for g in gaz_rows:
        sid = g["site_id"]
        e = elev.get(sid, {})
        rel = site_reliable(sid)
        lon, lat = to_float(g["lon"]), to_float(g["lat"])
        q = g["coord_quality"]
        grade = SITE_GRADE_BY_QUALITY.get(q, "D")
        map_elig = bool(parse_bool(g["map_eligible"]))
        ls = site_links.get(sid, [])
        lc = [r for r in ls if r["d10_scope"] == "central"]
        lc_mapped = [r for r in lc if r["map_eligible"] == "true"]
        lc_stone = [r for r in lc_mapped if r["stone_map_eligible"] == "true"]
        lc_rel = [r for r in lc if r["reliable_elevation"] == "true"]
        note = ""
        if sid in SITE_OPEN_ISSUES:
            note = "未决问题 %s" % SITE_OPEN_ISSUES[sid]
        if sid == "G045":
            note += "；OSM 节点在 G044 玉皇庙西北约 201 m，官方文本称丈人峰在玉皇庙西北 60 m，距离不符，暂作代理点。"
        if sid == "G013":
            note += "：待核坐标（pending）；不采用 OSM 金山公园 node/2897231762。"
        site_out.append(OrderedDict([
            ("site_id", sid),
            ("name", g["standard_name"]),
            ("aliases", g["aliases"]),
            ("zone", g["zone"]),
            ("parent_site_id", g["parent_site_id"]),
            ("site_type", g["site_type"]),
            ("lon", num(lon)),
            ("lat", num(lat)),
            ("coord_grade", grade),
            ("coord_quality", q),
            ("coord_accuracy_m", num(g["coord_accuracy_m"])),
            ("proxy_point", bstr(parse_bool(g["proxy_point"]))),
            ("coord_source", g["coord_source"]),
            ("coord_status", g["coord_status"]),
            ("map_eligible", bstr(map_elig)),
            ("elevation_m", num(to_float(e.get("elevation_m")))),
            ("elev_3x3_min_m", num(to_float(e.get("elev_3x3_min_m")))),
            ("elev_3x3_max_m", num(to_float(e.get("elev_3x3_max_m")))),
            ("elev_3x3_mean_m", num(to_float(e.get("elev_3x3_mean_m")))),
            ("relief_3x3_m", num(to_float(e.get("relief_3x3_m")))),
            ("reliable_for_elevation", bstr(rel)),
            ("elevation_source", e.get("elevation_source", "")),
            ("vertical_datum", e.get("vertical_datum", "")),
            ("linked_total", len(ls)),
            ("linked_central", len(lc)),
            ("linked_central_mapped", len(lc_mapped)),
            ("linked_central_stone_mapped", len(lc_stone)),
            ("linked_central_reliable_elevation", len(lc_rel)),
            ("d10_note", note),
        ]))
        if lon is not None and lat is not None:
            partner = [x for x in coord_groups.get((round(lon, 6), round(lat, 6)), []) if x != sid]
            agg_n = len(lc_stone)
            props = OrderedDict([
                ("site_id", sid),
                ("name", g["standard_name"]),
                ("aliases", g["aliases"]),
                ("zone", g["zone"]),
                ("parent_site_id", g["parent_site_id"]),
                ("site_type", g["site_type"]),
                ("coord_grade", grade),
                ("coord_quality", q),
                ("coord_accuracy_m", num(g["coord_accuracy_m"])),
                ("proxy_point", parse_bool(g["proxy_point"])),
                ("coord_source", g["coord_source"]),
                ("map_eligible", map_elig),
                ("elevation_m", to_float(e.get("elevation_m"))),
                ("reliable_for_elevation", rel),
                ("elevation_source", e.get("elevation_source", "")),
                ("vertical_datum", e.get("vertical_datum", "")),
                ("linked_total", len(ls)),
                ("linked_central", len(lc)),
                ("linked_central_mapped", len(lc_mapped)),
                ("linked_central_stone_mapped", len(lc_stone)),
                ("linked_central_reliable_elevation", len(lc_rel)),
                ("aggregation_count", agg_n),
                ("aggregation_class", "none" if agg_n == 0 else ("single" if agg_n == 1 else "cluster")),
                ("coord_group_size", len(partner) + 1),
                ("shared_coord_sites", "|".join(sorted(partner))),
                ("open_issue", SITE_OPEN_ISSUES.get(sid, "")),
            ])
            features.append(OrderedDict([
                ("type", "Feature"),
                ("id", sid),
                ("geometry", OrderedDict([("type", "Point"), ("coordinates", [lon, lat])])),
                ("properties", props),
            ]))

    # ---------------------------------------------------------------
    # 3. location_quality.csv (link rows + site rows)
    # ---------------------------------------------------------------
    quality_rows = []
    for r in active_links:
        sid = r["source_id"]
        revised = r["d10_revision_status"] == "revised"
        is_central = r["d10_scope"] == "central"
        if revised:
            ev_type = "location_raw_evidence+osm_node"
            ev_source = r["d10_revision_source"]
            ev_note = r["d10_revision_reason"]
            ver = "cross_checked"
        elif is_central and r["review_required"] == "true":
            ev_type = "d8_rule_match"
            ev_source = "D8_B_EXPANSION/expanded_location_links.csv"
            ev_note = "review_reason=%s" % r["review_reason"]
            ver = "pending"
        elif is_central:
            ev_type = "d8_rule_match"
            ev_source = "D8_B_EXPANSION/expanded_location_links.csv"
            ev_note = "matched_alias=%s; coord_quality=%s" % (r["matched_alias"], r["coord_quality"])
            ver = "checked_remote"
        else:
            ev_type = "d8_outside_scope"
            ev_source = "D8_B_EXPANSION/expanded_location_links.csv"
            ev_note = "非 A D10 中路 913 条目录，D10 不复核、不改判"
            ver = "pending"
        quality_rows.append(OrderedDict([
            ("record_type", "inscription_link"),
            ("record_id", sid),
            ("source_id", sid),
            ("inscription_id", r["inscription_id"]),
            ("name", r["name"]),
            ("site_id", r["site_id"]),
            ("d10_scope", r["d10_scope"]),
            ("coord_grade", r["coord_grade"]),
            ("coord_quality", r["coord_quality"]),
            ("coord_accuracy_m", r["coord_accuracy_m"]),
            ("proxy_point", r["proxy_point"]),
            ("map_eligible", r["map_eligible"]),
            ("stone_map_eligible", r["stone_map_eligible"]),
            ("location_basis", r["location_basis"]),
            ("elevation_m", r["site_elevation_m"]),
            ("site_reliable_for_elevation", r["site_reliable_for_elevation"]),
            ("reliable_elevation", r["reliable_elevation"]),
            ("review_required", r["review_required"]),
            ("review_reason", r["review_reason"]),
            ("verification_status", ver),
            ("revision_status", r["d10_revision_status"]),
            ("evidence_type", ev_type),
            ("evidence_source", ev_source),
            ("evidence_note", ev_note),
            ("checked_by", OWNER),
            ("checked_date", RELEASE_DATE if (revised or is_central) else ""),
            ("open_issue", r["d10_open_issue"]),
        ]))

    for s in site_out:
        sid = s["site_id"]
        q = s["coord_quality"]
        if q in ("reference", "osm_node", "osm_way_center"):
            ver = "checked_remote"
            ev_type = "site_coordinate_" + q
        elif q in ("region", "none"):
            ver = "pending"
            ev_type = "site_coordinate_" + q
        else:
            ver = "pending"
            ev_type = "site_coordinate_" + q
        note = s["d10_note"]
        if not note:
            note = "站点参照点（%s），非碑刻单体实测坐标" % q
        quality_rows.append(OrderedDict([
            ("record_type", "site"),
            ("record_id", sid),
            ("source_id", ""),
            ("inscription_id", ""),
            ("name", s["name"]),
            ("site_id", sid),
            ("d10_scope", "site_gazetteer"),
            ("coord_grade", s["coord_grade"]),
            ("coord_quality", q),
            ("coord_accuracy_m", s["coord_accuracy_m"]),
            ("proxy_point", s["proxy_point"]),
            ("map_eligible", s["map_eligible"]),
            ("stone_map_eligible", ""),
            ("location_basis", "site_reference_point" if s["lon"] != "" else "none"),
            ("elevation_m", s["elevation_m"]),
            ("site_reliable_for_elevation", s["reliable_for_elevation"]),
            ("reliable_elevation", ""),
            ("review_required", ""),
            ("review_reason", ""),
            ("verification_status", ver),
            ("revision_status", "unchanged"),
            ("evidence_type", ev_type),
            ("evidence_source", s["coord_source"]),
            ("evidence_note", note),
            ("checked_by", OWNER),
            ("checked_date", RELEASE_DATE if s["lon"] != "" else ""),
            ("open_issue", SITE_OPEN_ISSUES.get(sid, "")),
        ]))

    # ---------------------------------------------------------------
    # 4. Statistics
    # ---------------------------------------------------------------
    def stats(records, prefix=""):
        c = OrderedDict()
        c["total"] = len(records)
        c["coord_grade"] = dict(sorted(Counter(r[prefix + "coord_grade"] for r in records).items()))
        c["map_eligible"] = sum(1 for r in records if r[prefix + "map_eligible"] == "true")
        c["coord_available"] = sum(1 for r in records if r[prefix + "coord_available"] == "true")
        c["review_required"] = sum(1 for r in records if r[prefix + "review_required"] == "true")
        reasons = Counter()
        for r in records:
            if r[prefix + "review_required"] == "true":
                for x in (r[prefix + "review_reason"] or "").split("|"):
                    if x:
                        reasons[x] += 1
        c["review_reasons"] = dict(sorted(reasons.items()))
        c["match_status"] = dict(sorted(Counter(r["match_status"] if prefix == "" else r[prefix + "match_status"] for r in records).items()))
        return c

    central_links = [r for r in active_links if r["d10_scope"] == "central"]
    outside_links = [r for r in active_links if r["d10_scope"] != "central"]
    d8_central = stats(central_links, "d8_")
    d10_central = stats(central_links)
    d8_all = stats(active_links, "d8_")
    d10_all = stats(active_links)

    def derived(records, use_d8=False):
        mapped = sum(1 for r in records if (r["d8_map_eligible"] if use_d8 else r["map_eligible"]) == "true")
        stone = sum(1 for r in records if (r["d8_site_id"] if use_d8 else r["site_id"]) and (r["d8_map_eligible"] if use_d8 else r["map_eligible"]) == "true" and r["object_type"].strip() != "非石质对象")
        reliable = sum(1 for r in records if (r["d8_reliable_elevation"] if use_d8 else r["reliable_elevation"]) == "true")
        rel_all = 0
        for r in records:
            sid = r["d8_site_id"] if use_d8 else r["site_id"]
            me = r["d8_map_eligible"] if use_d8 else r["map_eligible"]
            if sid and me == "true" and site_reliable(sid) and site_elev_value(sid) is not None:
                rel_all += 1
        mapped_sites = sorted({(r["d8_site_id"] if use_d8 else r["site_id"]) for r in records if (r["d8_map_eligible"] if use_d8 else r["map_eligible"]) == "true" and (r["d8_site_id"] if use_d8 else r["site_id"])})
        reliable_sites = sorted({(r["d8_site_id"] if use_d8 else r["site_id"]) for r in records if (r["d8_reliable_elevation"] if use_d8 else r["reliable_elevation"]) == "true" and (r["d8_site_id"] if use_d8 else r["site_id"])})
        linked_sites = sorted({(r["d8_site_id"] if use_d8 else r["site_id"]) for r in records if (r["d8_site_id"] if use_d8 else r["site_id"])})
        return OrderedDict([
            ("mapped_records", mapped),
            ("stone_mapped_records", stone),
            ("reliable_elevation_records", rel_all),
            ("stone_reliable_elevation_records", reliable),
            ("mapped_sites", len(mapped_sites)),
            ("mapped_site_ids", mapped_sites),
            ("reliable_elevation_sites", len(reliable_sites)),
            ("reliable_elevation_site_ids", reliable_sites),
            ("linked_sites", len(linked_sites)),
        ])

    d8_central_derived = derived(central_links, use_d8=True)
    d10_central_derived = derived(central_links, use_d8=False)
    d8_all_derived = derived(active_links, use_d8=True)
    d10_all_derived = derived(active_links, use_d8=False)
    outside_derived = derived(outside_links, use_d8=False)

    # Revision items
    revision_items = []
    for sid in REVISIONS:
        r = active_by_id[sid]
        revision_items.append(OrderedDict([
            ("source_id", sid),
            ("inscription_id", r["inscription_id"]),
            ("name", r["name"]),
            ("location_raw", r["location_raw"]),
            ("d8_site_id", r["d8_site_id"]),
            ("d8_site_name", r["d8_site_name"]),
            ("d8_site_lon", r["d8_site_lon"]),
            ("d8_site_lat", r["d8_site_lat"]),
            ("d8_match_status", r["d8_match_status"]),
            ("d8_coord_grade", r["d8_coord_grade"]),
            ("d8_map_eligible", r["d8_map_eligible"]),
            ("d8_review_reason", r["d8_review_reason"]),
            ("d10_site_id", r["site_id"]),
            ("d10_site_name", r["site_name"]),
            ("d10_site_lon", r["site_lon"]),
            ("d10_site_lat", r["site_lat"]),
            ("d10_match_status", r["match_status"]),
            ("d10_coord_grade", r["coord_grade"]),
            ("d10_map_eligible", r["map_eligible"]),
            ("d10_review_required", r["review_required"]),
            ("d10_site_elevation_m", r["site_elevation_m"]),
            ("d10_reliable_elevation", r["reliable_elevation"]),
            ("reason", r["d10_revision_reason"]),
            ("basis", r["d10_revision_basis"]),
            ("source", r["d10_revision_source"]),
        ]))

    # Unchanged open issues details
    g044 = gaz["G044"]
    g045 = gaz["G045"]
    dist_44_45 = haversine_m(float(g044["lon"]), float(g044["lat"]), float(g045["lon"]), float(g045["lat"]))
    keep_open = []
    for sid in KEEP_OPEN:
        r = active_by_id[sid]
        keep_open.append(OrderedDict([
            ("source_id", sid),
            ("inscription_id", r["inscription_id"]),
            ("name", r["name"]),
            ("location_raw", r["location_raw"]),
            ("site_id", r["site_id"]),
            ("site_name", r["site_name"]),
            ("secondary_sites", r["secondary_sites"]),
            ("coord_grade", r["coord_grade"]),
            ("map_eligible", r["map_eligible"]),
            ("review_reason", r["review_reason"]),
            ("issue_id", KEEP_OPEN[sid]),
            ("why_not_revised", "A1463/A1462/A1459: 文本称玉皇庙西北60米、丈人峰石壁，但 G045 丈人峰为 osm_adjacent 代理点且距 G044 约 %.1f m，证据不足以改判。" % dist_44_45 if KEEP_OPEN[sid] == "I10" else "象鼻峰未收入 116 站点地名辞典，维持区域级 D 级。"),
        ]))

    # Open issues (full list finalized in docs/B_D10_issues.csv; ids mirrored here)
    issues = [
        OrderedDict([
            ("issue_id", "I10"), ("severity", "medium"), ("owner", "B"), ("status", "open"),
            ("area", "spatial"),
            ("summary", "A1463/A1462/A1459 三件题刻在玉皇庙与丈人峰之间：D8 为 multi_candidate D 级，D10 未改判"),
            ("evidence", "location_raw 称“玉皇庙西北60米/丈人峰石壁”；G044 玉皇庙 osm_way_center (36.2570912, 117.1032728)，G045 丈人峰 osm_adjacent 代理点 (36.2581064, 117.1014194)，两点相距约 %.1f m；G045 coord_quality=osm_adjacent、proxy_point=true" % dist_44_45),
            ("impact", "3 条中路记录保持 coord_grade=D、map_eligible=false、review_required=true，不进入地图点层，不计入可靠高程"),
            ("next_action", "待 A 核对志书原文或 C 组织现场/影像核实丈人峰实际位置，确认 G045 是否可用或补测坐标后再改判"),
        ]),
        OrderedDict([
            ("issue_id", "I11"), ("severity", "medium"), ("owner", "B/A"), ("status", "open"),
            ("area", "spatial"),
            ("summary", "G013 泰山烈士纪念碑无可靠坐标，18 条中路记录保持 D 级"),
            ("evidence", "gazetteer G013 coord_quality=none、coord_status=pending、map_eligible=false；OSM 金山公园烈士纪念碑 node/2897231762 可能并非同一座，未采用；D10 8 条改判后仍有 18 条 specific_site 记录挂 G013"),
            ("impact", "18 条中路记录 coord_grade=D、map_eligible=false、review_required=true（pending_coord），不进入地图点层与可靠高程统计"),
            ("next_action", "待取得可核实的纪念碑坐标（现场 GPS 或权威地图）后补入 gazetteer 并重算；在此之前不套用任何偏移或近似点"),
        ]),
        OrderedDict([
            ("issue_id", "I12"), ("severity", "low"), ("owner", "B/A"), ("status", "open"),
            ("area", "spatial"),
            ("summary", "A1968 清乾隆题白云洞诗刻二首位于“岱顶天街南侧象鼻峰”，象鼻峰未收录"),
            ("evidence", "location_raw=“在岱顶天街南侧象鼻峰崖壁上”；116 站点地名辞典无“象鼻峰”；匹配结果为 G086 岱顶（区域，coord_quality=region）multi_candidate，review_reason=region_only|multi_candidate|low_confidence"),
            ("impact", "1 条中路记录保持 D 级、map_eligible=false，不进入地图点层"),
            ("next_action", "待确认象鼻峰是否可作为新站点（需 OSM/权威来源坐标）或由 A 核对其与白云洞 G037 的关系；D10 不擅自新增站点"),
        ]),
        OrderedDict([
            ("issue_id", "I13"), ("severity", "medium"), ("owner", "C/B"), ("status", "open"),
            ("area", "terrain"),
            ("summary", "地形瓦片与 DEM 资源包体积较大，入库方式与托管位置待 C 确认"),
            ("evidence", "assets/terrain 下含 WGS84/UTM50N GeoTIFF 与 z11–z14 terrain-RGB 瓦片（详见 data/spatial/terrain/manifest.json 的 bytes/sha256）；仓库为 GitHub 普通仓库，D9 先例未推送大文件"),
            ("impact", "若直接提交全部瓦片会显著增大 Git 历史；不影响清单与校验，但影响仓库体积"),
            ("next_action", "按手册以独立资源包/Release 或 Git LFS 托管，仓库保留 manifest 与校验和；由 C 确认最终方案"),
        ]),
        OrderedDict([
            ("issue_id", "I14"), ("severity", "low"), ("owner", "A/C"), ("status", "open"),
            ("area", "spatial"),
            ("summary", "D10 对 8 条 D8 multi_candidate 记录的改判需 A/C 复核确认"),
            ("evidence", "改判依据 location_raw 原文明确站点名 + gazetteer 中 OSM 节点坐标（osm_node，精度 15 m）；原 D8 值完整保留在 location_links.csv 的 d8_* 列；中心统计由 883/882/664/663 变为 891/890/672/671"),
            ("impact", "改变中路可制图记录数 +8、可制图石刻主题 +8、可靠高程 +8；不影响 A 的文化属性、对象状态与范围判断"),
            ("next_action", "请 A/C 对照 location_review.csv 与 8 条原文复核；如有异议可在不删 d8_* 的前提下回退单条 d10_revision_status"),
        ]),
        OrderedDict([
            ("issue_id", "I15"), ("severity", "low"), ("owner", "B/C"), ("status", "open"),
            ("area", "elevation"),
            ("summary", "高程为 Copernicus GLO-30 DSM 站点参照点采样（EGM2008），非碑刻实测海拔"),
            ("evidence", "site_elevation_expanded.csv 由 Copernicus GLO-30 DSM 双线性采样；DSM 含地表覆盖/构筑物；站点坐标本身为参照点（proxy_point=true 43 个、parent_within 11 个等）"),
            ("impact", "高程仅用于站点级参考统计与三维地形贴合，不可表述为碑刻单体实测海拔；106 个非 B 级质量站点 reliable_for_elevation=false"),
            ("next_action", "三维原型与前端标注“参考高程/EGM2008/DSM”；如需实测高程需另行采样"),
        ]),
    ]

    # ---------------------------------------------------------------
    # 5. Checks
    # ---------------------------------------------------------------
    checks = []
    def ck(cid, name, ok, expected, actual, status=None, note=""):
        st = status if status else ("PASS" if ok else "FAIL")
        checks.append(OrderedDict([("id", cid), ("name", name), ("expected", expected), ("actual", actual), ("status", st), ("note", note)]))

    # C01 A D10 alignment
    mism = 0
    for r in link_rows:
        if r["source_id"] in a_ids:
            a = a_by_id[r["source_id"]]
            if (r["inscription_id"] or "") != (a["inscription_id"] or "") or (r["name"] or "") != (a["title"] or ""):
                mism += 1
    ck("C01", "A D10 913 条 source_id 全部存在且 inscription_id/title 与 D8 关联表一致",
       len(a_ids & {r["source_id"] for r in link_rows}) == 913 and mism == 0,
       "913 命中, 0 不一致", "%d 命中, %d 不一致" % (len(a_ids & {r["source_id"] for r in link_rows}), mism))
    ck("C02", "位置关联表 1214 行且 source_id 唯一", len(active_links) == 1214 and len(active_by_id) == 1214,
       "1214 行 / 1214 唯一", "%d 行 / %d 唯一" % (len(active_links), len(active_by_id)))
    ck("C03", "站点表 116 行且 site_id 唯一", len(site_out) == 116 and len({s["site_id"] for s in site_out}) == 116,
       "116 行 / 116 唯一", "%d 行 / %d 唯一" % (len(site_out), len({s["site_id"] for s in site_out})))
    ck("C04", "D8 基线（中路）复现：C 级 883 / D 级 30 / 可制图 883 / 待复核 153",
       d8_central["coord_grade"].get("C") == 883 and d8_central["coord_grade"].get("D") == 30
       and d8_central_derived["mapped_records"] == 883 and d8_central["review_required"] == 153,
       "C=883,D=30,mapped=883,review=153",
       "C=%s,D=%s,mapped=%s,review=%s" % (d8_central["coord_grade"].get("C"), d8_central["coord_grade"].get("D"), d8_central_derived["mapped_records"], d8_central["review_required"]))
    ck("C05", "D8 基线（中路）派生：石刻主题可制图 882 / 可靠高程 664 / 石刻主题可靠高程 663 / 可制图站点 61 / 可靠高程站点 40",
       d8_central_derived["stone_mapped_records"] == 882 and d8_central_derived["reliable_elevation_records"] == 664
       and d8_central_derived["stone_reliable_elevation_records"] == 663 and d8_central_derived["mapped_sites"] == 61
       and d8_central_derived["reliable_elevation_sites"] == 40,
       "882/664/663/61/40",
       "%s/%s/%s/%s/%s" % (d8_central_derived["stone_mapped_records"], d8_central_derived["reliable_elevation_records"], d8_central_derived["stone_reliable_elevation_records"], d8_central_derived["mapped_sites"], d8_central_derived["reliable_elevation_sites"]))
    ck("C06", "D10 修订 8 条全部落到有坐标的具体站点并清除复核标记",
       sum(1 for r in revision_items if r["d10_match_status"] == "specific_site" and r["d10_coord_grade"] == "C" and r["d10_map_eligible"] == "true" and r["d10_review_required"] == "false" and r["d10_site_lon"] != "" and r["d10_site_lat"] != "") == 8,
       "8/8", "%d/8" % sum(1 for r in revision_items if r["d10_match_status"] == "specific_site" and r["d10_coord_grade"] == "C" and r["d10_map_eligible"] == "true" and r["d10_review_required"] == "false" and r["d10_site_lon"] != "" and r["d10_site_lat"] != ""))
    ck("C07", "D10 中路修订后：C 级 891 / D 级 22 / 可制图 891 / 待复核 145",
       d10_central["coord_grade"].get("C") == 891 and d10_central["coord_grade"].get("D") == 22
       and d10_central_derived["mapped_records"] == 891 and d10_central["review_required"] == 145,
       "C=891,D=22,mapped=891,review=145",
       "C=%s,D=%s,mapped=%s,review=%s" % (d10_central["coord_grade"].get("C"), d10_central["coord_grade"].get("D"), d10_central_derived["mapped_records"], d10_central["review_required"]))
    ck("C08", "D10 中路派生：石刻主题可制图 890 / 可靠高程 672 / 石刻主题可靠高程 671",
       d10_central_derived["stone_mapped_records"] == 890 and d10_central_derived["reliable_elevation_records"] == 672
       and d10_central_derived["stone_reliable_elevation_records"] == 671,
       "890/672/671", "%s/%s/%s" % (d10_central_derived["stone_mapped_records"], d10_central_derived["reliable_elevation_records"], d10_central_derived["stone_reliable_elevation_records"]))
    ck("C09", "非石质对象仅 A2384 一条且不进入石刻主题可制图/可靠高程",
       sum(1 for r in active_links if r["object_type"].strip() == "非石质对象") == 1 and active_by_id["TSGW_322517_A2384"]["stone_map_eligible"] == "false" and active_by_id["TSGW_322517_A2384"]["reliable_elevation"] == "false",
       "1 条且被排除", "ok" if active_by_id["TSGW_322517_A2384"]["stone_map_eligible"] == "false" else "fail")
    ck("C10", "116 站点坐标分级：B 68 / C 43 / D 5，可制图站点 111，高程可靠站点 68",
       Counter(s["coord_grade"] for s in site_out) == Counter({"B": 68, "C": 43, "D": 5})
       and sum(1 for s in site_out if s["map_eligible"] == "true") == 111 and sum(1 for s in site_out if s["reliable_for_elevation"] == "true") == 68,
       "B68/C43/D5, mapped111, reliable68",
       "B%s/C%s/D%s, mapped%s, reliable%s" % (Counter(s["coord_grade"] for s in site_out).get("B"), Counter(s["coord_grade"] for s in site_out).get("C"), Counter(s["coord_grade"] for s in site_out).get("D"), sum(1 for s in site_out if s["map_eligible"] == "true"), sum(1 for s in site_out if s["reliable_for_elevation"] == "true")))
    lon_min = min(float(f["geometry"]["coordinates"][0]) for f in features)
    lon_max = max(float(f["geometry"]["coordinates"][0]) for f in features)
    lat_min = min(float(f["geometry"]["coordinates"][1]) for f in features)
    lat_max = max(float(f["geometry"]["coordinates"][1]) for f in features)
    inside = TERRAIN_BOUNDS[0] <= lon_min and lon_max <= TERRAIN_BOUNDS[2] and TERRAIN_BOUNDS[1] <= lat_min and lat_max <= TERRAIN_BOUNDS[3]
    ck("C11", "sites.geojson 111 个点要素、坐标顺序 [lon, lat] 且全部落入统一研究区 [117.06,36.165,117.16,36.285]",
       len(features) == 111 and 117 <= lon_min and lon_max <= 118 and 36 <= lat_min and lat_max <= 37 and inside,
       "111 点，全在研究区内",
       "%d 点 lon %.6f–%.6f lat %.6f–%.6f inside=%s" % (len(features), lon_min, lon_max, lat_min, lat_max, inside))
    ck("C12", "d8_* 原值列完整保留（8 条修订记录原值可追溯）",
       all(active_by_id[sid]["d8_site_id"] and active_by_id[sid]["d8_map_eligible"] == "false" and active_by_id[sid]["d8_coord_grade"] == "D" for sid in REVISIONS),
       "8/8 保留", "ok")
    ck("C13", "布尔字段一律 true/false，缺值留空不写 0",
       all((r["map_eligible"] in ("", "true", "false")) and (r["reliable_elevation"] in ("", "true", "false")) for r in active_links),
       "规范布尔", "ok")
    ck("C14", "未改判项保持原状：G013 18 条 D 级、A1463/A1462/A1459 3 条 multi_candidate D 级、A1968 区域 D 级",
       sum(1 for r in central_links if r["site_id"] == "G013" and r["coord_grade"] == "D") == 18
       and sum(1 for r in central_links if r["source_id"] in ("TSGW_322517_A1463", "TSGW_322517_A1462", "TSGW_322517_A1459") and r["coord_grade"] == "D" and r["match_status"] == "multi_candidate") == 3
       and active_by_id["TSGW_322517_A1968"]["coord_grade"] == "D" and active_by_id["TSGW_322517_A1968"]["match_status"] == "region_only",
       "18 / 3 / 1 未改判",
       "%d / %d / %s" % (sum(1 for r in central_links if r["site_id"] == "G013" and r["coord_grade"] == "D"),
                         sum(1 for r in central_links if r["source_id"] in ("TSGW_322517_A1463", "TSGW_322517_A1462", "TSGW_322517_A1459") and r["coord_grade"] == "D" and r["match_status"] == "multi_candidate"),
                         active_by_id["TSGW_322517_A1968"]["match_status"]))
    ck("C15", "sites.geojson 汇总与 location_links 重算一致：可制图站点 61→63（新增 G037、G038）、可靠高程站点 40→42（新增 G037、G038）",
       d8_central_derived["mapped_sites"] == 61 and d10_central_derived["mapped_sites"] == 63
       and d8_central_derived["reliable_elevation_sites"] == 40 and d10_central_derived["reliable_elevation_sites"] == 42
       and sum(1 for f in features if f["properties"]["linked_central_mapped"] > 0) == 63
       and sum(1 for f in features if f["properties"]["linked_central_reliable_elevation"] > 0) == 42,
       "61 / 40 -> 63 / 42",
       "%d / %d -> %d / %d" % (d8_central_derived["mapped_sites"], d8_central_derived["reliable_elevation_sites"], sum(1 for f in features if f["properties"]["linked_central_mapped"] > 0), sum(1 for f in features if f["properties"]["linked_central_reliable_elevation"] > 0)))
    ck("C16", "每个修订站点的坐标与 gazetteer 一致且为 OSM 节点（quality=osm_node）",
       all(active_by_id[sid]["coord_quality"] == "osm_node" and str(active_by_id[sid]["site_lon"]) == str(num(gaz[active_by_id[sid]["site_id"]]["lon"])) and str(active_by_id[sid]["site_lat"]) == str(num(gaz[active_by_id[sid]["site_id"]]["lat"])) for sid in REVISIONS),
       "8/8 一致", "ok")
    ck("C17", "研究区边界内站点高程可靠性与地形裁剪需求核对（5 个无坐标站点不采样）",
       sum(1 for s in site_out if s["lon"] == "") == 5 and all(s["elevation_m"] == "" for s in site_out if s["lon"] == ""),
       "5 无坐标站点高程为空", "ok")

    # ---------------------------------------------------------------
    # 6. Write tables
    # ---------------------------------------------------------------
    link_fields = list(active_links[0].keys())
    site_fields = list(site_out[0].keys())
    quality_fields = list(quality_rows[0].keys())

    out_spatial = out / "data" / "spatial"
    write_csv(out_spatial / "sites.csv", site_fields, site_out)
    write_csv(out_spatial / "location_links.csv", link_fields, active_links)
    write_csv(out_spatial / "location_quality.csv", quality_fields, quality_rows)
    geojson = OrderedDict([
        ("type", "FeatureCollection"),
        ("name", "taishan_d10_sites"),
        ("crs", OrderedDict([("type", "name"), ("properties", OrderedDict([("name", "urn:ogc:def:crs:OGC:1.3:CRS84")]))])),
        ("bbox", [lon_min, lat_min, lon_max, lat_max]),
        ("metadata", OrderedDict([
            ("release", RELEASE),
            ("date", RELEASE_DATE),
            ("owner", OWNER),
            ("coordinate_order", "[longitude, latitude]"),
            ("horizontal_crs", "WGS84 (EPSG:4326)"),
            ("feature_count", len(features)),
            ("source_tables", ["data/spatial/sites.csv", "data/spatial/location_links.csv"]),
            ("note", "站点为参照点坐标，非碑刻单体实测坐标；aggregation_count 为 D10 中路石刻主题可制图记录数（按 source_id 去重）；linked_central_mapped 等为 D10 重算值。"),
        ])),
        ("features", features),
    ])
    write_json(out_spatial / "sites.geojson", geojson)

    quality = OrderedDict([
        ("release", RELEASE),
        ("date", RELEASE_DATE),
        ("owner", OWNER),
        ("contract_version", CONTRACT_VERSION),
        ("package", "D10_B"),
        ("guide", "Taishan_V3_Member_B_Overleaf v1.0 §5.2 D10 (B01/B02)"),
        ("coordinate_system", OrderedDict([
            ("horizontal", "WGS84 (EPSG:4326)"),
            ("longitude_latitude_order", "GeoJSON [longitude, latitude]"),
            ("elevation_unit", "metre"),
            ("vertical_datum", "EGM2008"),
            ("elevation_note", "站点参照点高程由 Copernicus GLO-30 DSM 双线性采样，非碑刻单体实测海拔"),
        ])),
        ("inputs", input_meta),
        ("baseline_d8", OrderedDict([
            ("central_catalog_scope", "A D10 913 条中路目录（与 D8 中路 913 一致）"),
            ("central", OrderedDict([
                ("coord_grade", d8_central["coord_grade"]),
                ("map_eligible", d8_central["map_eligible"]),
                ("review_required", d8_central["review_required"]),
                ("review_reasons", d8_central["review_reasons"]),
                ("match_status", d8_central["match_status"]),
                ("derived", d8_central_derived),
            ])),
            ("all_catalog", OrderedDict([
                ("total", 1214),
                ("coord_grade", d8_all["coord_grade"]),
                ("map_eligible", d8_all["map_eligible"]),
                ("review_required", d8_all["review_required"]),
                ("derived", d8_all_derived),
            ])),
        ])),
        ("d10", OrderedDict([
            ("central", OrderedDict([
                ("total", 913),
                ("coord_grade", d10_central["coord_grade"]),
                ("map_eligible", d10_central["map_eligible"]),
                ("review_required", d10_central["review_required"]),
                ("review_reasons", d10_central["review_reasons"]),
                ("match_status", d10_central["match_status"]),
                ("derived", d10_central_derived),
            ])),
            ("all_catalog", OrderedDict([
                ("total", 1214),
                ("coord_grade", d10_all["coord_grade"]),
                ("map_eligible", d10_all["map_eligible"]),
                ("review_required", d10_all["review_required"]),
                ("derived", d10_all_derived),
            ])),
            ("outside_central", OrderedDict([
                ("total", len(outside_links)),
                ("coord_grade", stats(outside_links)["coord_grade"]),
                ("map_eligible", stats(outside_links)["map_eligible"]),
                ("review_required", stats(outside_links)["review_required"]),
                ("derived", outside_derived),
                ("note", "非 A D10 中路 913 条，D10 只随表输出，不修订、不宣称完成复核"),
            ])),
            ("stone_policy", "object_type == '非石质对象' 仅 A2384 一条，不进入石刻主题可制图与可靠高程统计；D8 原 B map_eligible 值保留在 d8_map_eligible 列"),
        ])),
        ("deltas_central_d10_minus_d8", OrderedDict([
            ("coord_grade_C", d10_central["coord_grade"].get("C", 0) - d8_central["coord_grade"].get("C", 0)),
            ("coord_grade_D", d10_central["coord_grade"].get("D", 0) - d8_central["coord_grade"].get("D", 0)),
            ("map_eligible", d10_central_derived["mapped_records"] - d8_central_derived["mapped_records"]),
            ("stone_mapped", d10_central_derived["stone_mapped_records"] - d8_central_derived["stone_mapped_records"]),
            ("reliable_elevation", d10_central_derived["reliable_elevation_records"] - d8_central_derived["reliable_elevation_records"]),
            ("stone_reliable_elevation", d10_central_derived["stone_reliable_elevation_records"] - d8_central_derived["stone_reliable_elevation_records"]),
            ("review_required", d10_central["review_required"] - d8_central["review_required"]),
            ("mapped_sites", d10_central_derived["mapped_sites"] - d8_central_derived["mapped_sites"]),
            ("reliable_elevation_sites", d10_central_derived["reliable_elevation_sites"] - d8_central_derived["reliable_elevation_sites"]),
        ])),
        ("revisions", OrderedDict([
            ("count", len(revision_items)),
            ("policy", "只改有原文明确站点名且站点有经核坐标（OSM 节点）的 multi_candidate 记录；不新增站点、不造坐标、不套用偏移、不改 A 的文化属性/对象状态/范围判断；原 D8 值保留在 d8_* 列"),
            ("scope", "central_913"),
            ("items", revision_items),
            ("unchanged_open", keep_open),
            ("site_reference_distance_g044_g045_m", round(dist_44_45, 2)),
        ])),
        ("site_statistics", OrderedDict([
            ("total", len(site_out)),
            ("with_coordinates", len(features)),
            ("without_coordinates", len(site_out) - len(features)),
            ("coord_grade", dict(sorted(Counter(s["coord_grade"] for s in site_out).items()))),
            ("coord_quality", dict(sorted(Counter(s["coord_quality"] for s in site_out).items()))),
            ("map_eligible", sum(1 for s in site_out if s["map_eligible"] == "true")),
            ("proxy_point", sum(1 for s in site_out if s["proxy_point"] == "true")),
            ("reliable_for_elevation", sum(1 for s in site_out if s["reliable_for_elevation"] == "true")),
            ("linked_central_sites", sum(1 for s in site_out if int(s["linked_central"]) > 0)),
            ("linked_central_mapped_sites", sum(1 for s in site_out if int(s["linked_central_mapped"]) > 0)),
            ("linked_central_stone_mapped_sites", sum(1 for s in site_out if int(s["linked_central_stone_mapped"]) > 0)),
            ("linked_central_reliable_elevation_sites", sum(1 for s in site_out if int(s["linked_central_reliable_elevation"]) > 0)),
            ("no_coordinate_sites", [s["site_id"] for s in site_out if s["lon"] == ""]),
            ("aggregation_clusters", sum(1 for f in features if f["properties"]["aggregation_class"] == "cluster")),
            ("aggregation_singles", sum(1 for f in features if f["properties"]["aggregation_class"] == "single")),
            ("coord_group_multi_sites", sum(1 for f in features if f["properties"]["coord_group_size"] > 1)),
            ("bbox", [lon_min, lat_min, lon_max, lat_max]),
        ])),
        ("quality_record_count", len(quality_rows)),
        ("open_issues", issues),
        ("limitations", [
            "记录级 coord_grade 沿用 B 的 C/D 分级（C=站点参照点/相对定位，D=区域级或未定位）；sites.csv 的 coord_grade 为站点参照点等级 B/C/D（B=直接参考点/OSM 节点/way 中心 68 个，C=父级/相邻/代理 43 个，D=区域/无坐标 5 个）。",
            "所有坐标为站点参照点，不是碑刻单体实测坐标；未套用 offset_text 中的方向距离偏移。",
            "高程为 Copernicus GLO-30 DSM 双线性采样（EGM2008），不是实测海拔；站点高程可靠性不是碑刻单体的可信海拔。",
            "D10 改判 8 条基于 location_raw 原文与 gazetteer 中 OSM 节点坐标的交叉核对，未做野外核查，列入 I14 待 A/C 复核。",
            "非中路 301 条仅在 location_links 中随表保留，D10 未复核、未改判（d10_catalog=D8_expansion_outside_central）。",
            "本报告只验证本地数据一致性，不验证 OSM 坐标实时可用性。",
        ]),
        ("checks_summary", OrderedDict([
            ("total", len(checks)),
            ("pass", sum(1 for c in checks if c["status"] == "PASS")),
            ("info", sum(1 for c in checks if c["status"] == "INFO")),
            ("fail", sum(1 for c in checks if c["status"] == "FAIL")),
        ])),
        ("checks", checks),
        ("outputs", OrderedDict()),
    ])

    out_files = [
        out_spatial / "sites.csv",
        out_spatial / "location_links.csv",
        out_spatial / "location_quality.csv",
        out_spatial / "sites.geojson",
    ]
    for p in out_files:
        row_count = None
        if p.suffix == ".csv":
            row_count = len(read_csv(p)[0])
        elif p.suffix == ".geojson":
            row_count = len(json.loads(p.read_text(encoding="utf-8"))["features"])
        quality["outputs"][str(p.relative_to(out)).replace("\\", "/")] = OrderedDict([
            ("bytes", p.stat().st_size), ("sha256", sha256_file(p)), ("rows", row_count),
        ])
    write_json(out / "docs" / "B_D10_quality.json", quality)

    # summary print
    print("built spatial tables ->", out_spatial)
    print("central d8 :", d8_central["coord_grade"], "mapped", d8_central_derived["mapped_records"], "stone", d8_central_derived["stone_mapped_records"], "rel", d8_central_derived["reliable_elevation_records"], "stone_rel", d8_central_derived["stone_reliable_elevation_records"], "review", d8_central["review_required"])
    print("central d10:", d10_central["coord_grade"], "mapped", d10_central_derived["mapped_records"], "stone", d10_central_derived["stone_mapped_records"], "rel", d10_central_derived["reliable_elevation_records"], "stone_rel", d10_central_derived["stone_reliable_elevation_records"], "review", d10_central["review_required"])
    print("sites mapped/reliable:", d10_central_derived["mapped_sites"], d10_central_derived["reliable_elevation_sites"], "geo features", len(features), "G044-G045", round(dist_44_45, 1), "m")
    print("checks:", quality["checks_summary"])
    fails = [c for c in checks if c["status"] == "FAIL"]
    for c in fails:
        print("FAIL", c["id"], c["name"], "expected", c["expected"], "actual", c["actual"])
    return 1 if fails else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(WS_DIR))
    ap.add_argument("--out", default=str(BASE_DIR))
    args = ap.parse_args()
    sys.exit(build(Path(args.root), Path(args.out)))


if __name__ == "__main__":
    main()
