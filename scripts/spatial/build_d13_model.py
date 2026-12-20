# -*- coding: utf-8 -*-
"""D13-B 空间交叉索引模型构建（build_d13_model.py）

把 B 端空间关联表（location_links.csv / sites.csv）与六图层静态数据
（hotspots.geojson / hotspot_sites.csv / location_reliability.geojson）、
A 端分期字典（D12 period_dictionary.json）和经审核的文化主题标签合并为
前端/模块可直接消费的以 source_id 为主键的交叉索引快照：

    data/spatial/crossfilter/spatial_model.json

说明：
- 本文件是“派生联调索引”，不修改任何权威源表/图层数据；输入路径、字节数与 SHA-256 全部写入模型 inputs。
- 文化主题只收录 review_status == "approved" 的标签（A 端规则：未审/驳回标签不展示）；
  D14 RC2 全量替换为 A 端 2026-12-19 人工审核版 inscription_themes.csv（1147 行：1047 approved / 98 pending / 2 rejected，
  approved 覆盖 772 个目录），pending 与 rejected 分开统计，不参与筛选。
- 分期优先使用 A 端 period_dictionary.records[source_id] 的 filter_periods / timeline_years / timeline_range；
  未映射记录回退为 [dynasty] 且不含年份区间（与 C 端 dataContext D12 补丁语义一致）。
- 输入全部取自本包内副本（data/spatial/**、data/spatial/crossfilter/inputs/**），不依赖工作区其他目录；
  该脚本不导入图层构建或验证脚本，可独立复现。
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

DATE = "2026-12-20"
CONTRACT_VERSION = "1.0.0-draft"
MODEL_VERSION = "B_D13_spatial_model_v1.1"
RELEASE = "B_D14_v1.1"

PKG = Path(__file__).resolve().parents[2]          # .../D14_B
WS = PKG.parent                                    # workspace root
OUT_PATH = PKG / "data" / "spatial" / "crossfilter" / "spatial_model.json"

INPUTS = {
    "location_links": PKG / "data" / "spatial" / "location_links.csv",
    "sites": PKG / "data" / "spatial" / "sites.csv",
    "hotspots": PKG / "data" / "spatial" / "layers" / "hotspots.geojson",
    "hotspot_sites": PKG / "data" / "spatial" / "layers" / "hotspot_sites.csv",
    "location_reliability": PKG / "data" / "spatial" / "layers" / "location_reliability.geojson",
    "period_dictionary": PKG / "data" / "spatial" / "crossfilter" / "inputs" / "period_dictionary.json",
    "themes": PKG / "data" / "spatial" / "crossfilter" / "inputs" / "inscription_themes.csv",
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def input_meta(path: Path, extra: dict | None = None) -> dict:
    rel = str(path.resolve().relative_to(WS.resolve())).replace("\\", "/")
    meta = {"path": rel, "bytes": path.stat().st_size, "sha256": sha256(path)}
    if extra:
        meta.update(extra)
    return meta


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


def read_csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def main() -> int:
    for name, p in INPUTS.items():
        if not p.exists():
            raise SystemExit(f"缺少输入 {name}: {p}")

    links = read_csv(INPUTS["location_links"])
    sites = read_csv(INPUTS["sites"])
    hotspot_sites = read_csv(INPUTS["hotspot_sites"])
    hotspots = json.loads(INPUTS["hotspots"].read_text(encoding="utf-8"))
    reliability = json.loads(INPUTS["location_reliability"].read_text(encoding="utf-8"))
    period_doc = json.loads(INPUTS["period_dictionary"].read_text(encoding="utf-8"))
    theme_rows = read_csv(INPUTS["themes"])

    period_index = {r["source_id"]: r for r in period_doc.get("records", [])}
    site_by_id = {s["site_id"]: s for s in sites}
    hotspot_by_site = {h["site_id"]: h for h in hotspot_sites}

    rel_by_site = {}
    for f in reliability.get("features", []):
        p = f.get("properties", {})
        if p.get("site_id"):
            rel_by_site[p["site_id"]] = {
                "reliability_class": p.get("reliability_class"),
                "symbol": p.get("symbol"),
                "plotted": parse_bool(p.get("plotted", True)),
            }

    # 仅收录审核通过（review_status 精确等于 approved）的主题标签；pending / rejected 分开统计，不进入模型
    def status_of(row: dict) -> str:
        return (row.get("review_status") or "").strip()

    approved = [r for r in theme_rows if status_of(r) == "approved"]
    pending_tags = [r for r in theme_rows if status_of(r) == "pending"]
    rejected_tags = [r for r in theme_rows if status_of(r) == "rejected"]
    other_status = [r for r in theme_rows if status_of(r) not in ("approved", "pending", "rejected")]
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

    # reliability_class 从站点坐标等级回退（与图层 B_solid / C_hollow 定义一致）
    def site_reliability_class(site_row: dict | None, site_id: str | None) -> str | None:
        if site_id and site_id in rel_by_site and site_id in hotspot_by_site:
            return rel_by_site[site_id]["reliability_class"]
        if site_row:
            g = (site_row.get("coord_grade") or "").strip()
            if g == "B":
                return "B_solid"
            if g == "C":
                return "C_hollow"
        return None

    # 站点表（精简字段）
    sites_out = []
    for s in sites:
        sid = s["site_id"]
        hs = hotspot_by_site.get(sid)
        rel = rel_by_site.get(sid)
        sites_out.append({
            "site_id": sid,
            "name": s.get("name", ""),
            "lon": num_or_none(s.get("lon")),
            "lat": num_or_none(s.get("lat")),
            "zone": s.get("zone") or None,
            "coord_grade": (s.get("coord_grade") or "").strip() or None,
            "coord_quality": (s.get("coord_quality") or "").strip() or None,
            "coord_accuracy_m": num_or_none(s.get("coord_accuracy_m")),
            "proxy_point": parse_bool(s.get("proxy_point")) if s.get("proxy_point") not in (None, "") else None,
            "elevation_m": num_or_none(s.get("elevation_m")),
            "reliable_for_elevation": parse_bool(s.get("reliable_for_elevation")),
            "hotspot_id": hs["hotspot_id"] if hs else None,
            "reliability_class": site_reliability_class(s, sid) if s.get("lon") and s.get("lat") else None,
            "symbol": rel["symbol"] if rel else None,
            "plotted": bool((s.get("lon") or "").strip() and (s.get("lat") or "").strip()),
        })
    site_out_by_id = {s["site_id"]: s for s in sites_out}

    # 记录（以 source_id 为主键；按 links 原始顺序）
    records_out = []
    stats = {
        "links": len(links),
        "period_mapped": 0,
        "period_unmapped": 0,
        "theme_approved_tags": len(approved),
        "theme_source_ids": len(themes_by_source),
        "theme_pending_tags": len(pending_tags),
        "theme_rejected_tags": len(rejected_tags),
        "theme_total_tags": len(theme_rows),
        "theme_other_status_tags": len(other_status),
        "records_with_hotspot": 0,
        "records_without_site": 0,
        "stone_map_eligible_without_coords": 0,
        "reliable_elevation_field_true": 0,
        "reliable_elevation_derived_true": 0,
        "reliable_elevation_mismatch": 0,
    }
    for r in links:
        sid = r["source_id"]
        site_id = (r.get("site_id") or "").strip() or None
        site_row = site_by_id.get(site_id) if site_id else None
        site_lon = num_or_none(r.get("site_lon"))
        site_lat = num_or_none(r.get("site_lat"))
        if site_lon is None and site_row:
            site_lon = num_or_none(site_row.get("lon"))
        if site_lat is None and site_row:
            site_lat = num_or_none(site_row.get("lat"))

        hs_map = hotspot_by_site.get(site_id) if site_id else None
        hotspot_id = hs_map["hotspot_id"] if hs_map else None

        stone_eligible = parse_bool(r.get("stone_map_eligible"))
        map_eligible = parse_bool(r.get("map_eligible"))
        site_rel_elev = parse_bool(site_row.get("reliable_for_elevation")) if site_row else False
        elev_m = num_or_none(site_row.get("elevation_m")) if site_row else None
        reliable_flag = parse_bool(r.get("reliable_elevation"))
        derived_reliable = bool(stone_eligible and site_rel_elev and elev_m is not None and site_lon is not None and site_lat is not None)
        if reliable_flag:
            stats["reliable_elevation_field_true"] += 1
        if derived_reliable:
            stats["reliable_elevation_derived_true"] += 1
        if reliable_flag != derived_reliable:
            stats["reliable_elevation_mismatch"] += 1

        pd = period_index.get(sid)
        if pd:
            stats["period_mapped"] += 1
            filter_periods = list(pd.get("filter_periods") or [])
            timeline_years = list(pd.get("timeline_years") or [])
            timeline_range = pd.get("timeline_range")
            if isinstance(timeline_range, list) and len(timeline_range) == 2:
                timeline_range = [num_or_none(timeline_range[0]), num_or_none(timeline_range[1])]
            else:
                timeline_range = None
            primary_period = pd.get("primary_period")
        else:
            stats["period_unmapped"] += 1
            filter_periods = [(r.get("dynasty") or "").strip()] if (r.get("dynasty") or "").strip() else []
            timeline_years = []
            timeline_range = None
            primary_period = (r.get("dynasty") or "").strip() or None

        if hotspot_id:
            stats["records_with_hotspot"] += 1
        if not site_id:
            stats["records_without_site"] += 1
        if stone_eligible and (site_lon is None or site_lat is None or not site_id):
            stats["stone_map_eligible_without_coords"] += 1

        records_out.append({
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
            "site_name": r.get("site_name") or (site_row.get("name") if site_row else "") or None,
            "site_lon": site_lon,
            "site_lat": site_lat,
            "coord_grade": (r.get("coord_grade") or "").strip() or None,
            "coord_available": parse_bool(r.get("coord_available")),
            "coord_quality": (r.get("coord_quality") or "").strip() or None,
            "coord_accuracy_m": num_or_none(r.get("coord_accuracy_m")),
            "proxy_point": parse_bool(r.get("proxy_point")) if r.get("proxy_point") not in (None, "") else None,
            "map_eligible": map_eligible,
            "stone_map_eligible": stone_eligible,
            "site_coord_grade": (site_row.get("coord_grade") or "").strip() or None if site_row else None,
            "reliability_class": (site_out_by_id.get(site_id) or {}).get("reliability_class") if site_id else None,
            "elevation_m": elev_m,
            "reliable_for_elevation": site_rel_elev,
            "reliable_elevation": derived_reliable,
            "hotspot_id": hotspot_id,
            "period_mapped": bool(pd),
            "primary_period": primary_period,
            "period_filter_periods": filter_periods,
            "timeline_years": timeline_years,
            "timeline_range": timeline_range,
            "theme_ids": themes_by_source.get(sid, []),
        })

    # 站点旁注：hotspot 组（46 组）静态参考，便于核对
    hotspot_groups = []
    for f in hotspots.get("features", []):
        p = f.get("properties", {})
        hotspot_groups.append({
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

    model = {
        "version": MODEL_VERSION,
        "release": RELEASE,
        "date": DATE,
        "owner": "B",
        "stage": "D14",
        "contract_version": CONTRACT_VERSION,
        "purpose": "D14-B 空间交叉筛选/计数/图层联动派生索引（source_id 主键）；不替代权威表，不改动任何图层数据。D14 RC2 更新：主题输入全量替换为 A 端人工审核版（1047 approved / 98 pending / 2 rejected）。",
        "inputs": {
            "location_links": input_meta(INPUTS["location_links"], {"records": len(links)}),
            "sites": input_meta(INPUTS["sites"], {"records": len(sites)}),
            "hotspots": input_meta(INPUTS["hotspots"], {"features": len(hotspots.get("features", []))}),
            "hotspot_sites": input_meta(INPUTS["hotspot_sites"], {"records": len(hotspot_sites)}),
            "location_reliability": input_meta(INPUTS["location_reliability"], {"features": len(reliability.get("features", []))}),
            "period_dictionary": input_meta(INPUTS["period_dictionary"], {"records": len(period_index), "version": period_doc.get("version")}),
            "themes": input_meta(INPUTS["themes"], {"records": len(theme_rows), "review_status_rule": "only review_status == 'approved' tags are included", "approved_tags": len(approved), "pending_tags": len(pending_tags), "rejected_tags": len(rejected_tags)}),
        },
        "rules": {
            "primary_key": "source_id",
            "scope": {
                "full": "全部 1214 条目录记录",
                "central": "central_route_status == 'included'（a_central_route_status）",
                "extant_candidates": "central_route_status == 'included' 且 extant_original_candidate == true（859 条，对应 D8 central_route_extant_candidates.csv）",
            },
            "map_display": "scope 内 stone_map_eligible == true 且站点参照坐标有效（lon/lat 为有限数值）；非石质对象不进入地图展示集",
            "reliable_elevation": "地图展示集内，站点 reliable_for_elevation == true 且 elevation_m 为有限数值；未可靠高程记录绝不混入可靠高程统计",
            "periods": "period_dictionary 已映射记录按 filter_periods 匹配；未映射记录回退为 [dynasty]；同维度多选取并集",
            "yearRange": "已映射记录按 A 端 matchesTime：timeline_years 命中任一或 timeline_range 与 [a,b] 相交（含端点）；未映射记录不落入年份区间",
            "themes": "仅 review_status == 'approved' 的标签参与（1047 条，覆盖 772 个目录）；pending 98 条与 rejected 2 条不参与；同维度 themes 多选取 OR；__unconfirmed__ 由 C 端 queryView 在进入本筛选器前处理",
            "regions": "a_study_region（runtime catalog study_region）精确匹配；多选取 OR",
            "coordGrades": "记录级 B.coord_grade（C/D）；与站点级坐标等级/可靠性符号（B_solid/C_hollow）区分，站点级可靠性另计",
            "elevationRange": "仅可靠高程记录可按 [min,max]（含端点）匹配；提供 elevationRange 时，无可靠高程的记录不满足该条件（计入 excluded_no_reliable_elevation）",
            "search": "规范化（NFKC、去首尾空白、小写）后对 source_id / inscription_id / name 做包含匹配（拟与 C 统一，见 B_D13_integration.md）",
        },
        "summary": stats,
        "theme_status": {
            "approved_count": len(approved),
            "pending_count": len(pending_tags),
            "rejected_count": len(rejected_tags),
            "total_tags": len(theme_rows),
            "source_ids_with_approved": len(themes_by_source),
            "vocabulary": sorted({(r.get("vocabulary") or "").strip() for r in theme_rows if (r.get("vocabulary") or "").strip()}),
            "note": "A 端 D14 RC2 人工审核版（2026-12-19）：仅 approved 标签进入模型（1047 条 / 772 个目录）；pending 98 条与 rejected 2 条不参与筛选，另查全表。原 612 条 pending 候选已整体替换。",
        },
        "sites": sites_out,
        "hotspot_groups": hotspot_groups,
        "records": records_out,
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(model, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT_PATH} ({OUT_PATH.stat().st_size} bytes)")
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    print("model sha256", sha256(OUT_PATH))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
