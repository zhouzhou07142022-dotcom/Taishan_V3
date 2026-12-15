# -*- coding: utf-8 -*-
"""D10-B independent spatial validation (stdlib only, Python 3.8+).

Re-reads the delivered CSV/GeoJSON/quality report from disk and recomputes every
headline number from the source tables instead of trusting the builder's report.

Run (from workspace root or anywhere):
  PYTHONIOENCODING=utf-8 python D10_B/scripts/spatial/validate_d10_spatial.py

Outputs:
  <package>/evidence/B_D10_spatial_validation.json
Exit code 0 when all checks PASS, 1 otherwise.
"""
import csv
import hashlib
import json
import sys
from collections import Counter, OrderedDict
from pathlib import Path

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass

BASE_DIR = Path(__file__).resolve().parents[2]      # <package> = D10_B
WS_DIR = BASE_DIR.parent                              # workspace root
DATA = BASE_DIR / "data" / "spatial"
QUALITY_JSON = BASE_DIR / "docs" / "B_D10_quality.json"
OUT_JSON = BASE_DIR / "evidence" / "B_D10_spatial_validation.json"

STUDY_BOUNDS = (117.06, 36.165, 117.16, 36.285)

SITES_HEADER = [
    "site_id", "name", "aliases", "zone", "parent_site_id", "site_type", "lon", "lat",
    "coord_grade", "coord_quality", "coord_accuracy_m", "proxy_point", "coord_source",
    "coord_status", "map_eligible", "elevation_m", "elev_3x3_min_m", "elev_3x3_max_m",
    "elev_3x3_mean_m", "relief_3x3_m", "reliable_for_elevation", "elevation_source",
    "vertical_datum", "linked_total", "linked_central", "linked_central_mapped",
    "linked_central_stone_mapped", "linked_central_reliable_elevation", "d10_note",
]
LINKS_HEADER = [
    "source_id", "inscription_id", "name", "dynasty", "object_type", "content_type", "script",
    "year", "location_raw", "current_location", "original_location", "management_unit",
    "a_study_region", "a_scenic_spot", "a_central_route_status", "extant_original_candidate",
    "d10_revision_status", "d10_revision_reason", "d10_revision_basis", "d10_revision_source",
    "d10_revision_date", "d10_note", "site_id", "site_name", "site_zone", "site_parent_id",
    "site_lon", "site_lat", "coord_quality", "coord_accuracy_m", "proxy_point", "coord_status",
    "match_status", "match_confidence", "match_basis", "matched_alias", "secondary_sites",
    "multi_candidate", "offset_present", "offset_text", "offset_value_m", "offset_direction",
    "relocation_flag", "location_status", "location_basis", "a_spot_site_id", "a_spot_differs",
    "a_spot_relation", "coord_grade", "coord_available", "map_eligible", "review_required",
    "review_reason", "review_priority", "site_elevation_m", "site_reliable_for_elevation",
    "stone_map_eligible", "reliable_elevation", "d10_scope", "d10_catalog", "d10_review_status",
    "d8_site_id", "d8_site_name", "d8_site_lon", "d8_site_lat", "d8_coord_quality",
    "d8_match_status", "d8_match_confidence", "d8_matched_alias", "d8_secondary_sites",
    "d8_multi_candidate", "d8_coord_grade", "d8_coord_available", "d8_map_eligible",
    "d8_review_required", "d8_review_reason", "d8_review_priority", "d8_reliable_elevation",
    "d10_open_issue",
]
QUALITY_HEADER = [
    "record_type", "record_id", "source_id", "inscription_id", "name", "site_id", "d10_scope",
    "coord_grade", "coord_quality", "coord_accuracy_m", "proxy_point", "map_eligible",
    "stone_map_eligible", "location_basis", "elevation_m", "site_reliable_for_elevation",
    "reliable_elevation", "review_required", "review_reason", "verification_status",
    "revision_status", "evidence_type", "evidence_source", "evidence_note", "checked_by",
    "checked_date", "open_issue",
]

REVISED_IDS = [
    "TSGW_322517_A2251", "TSGW_322517_A2254", "TSGW_322517_A1967", "TSGW_322517_A1966",
    "TSGW_322517_A1965", "TSGW_322517_A1964", "TSGW_322517_A1534", "TSGW_322517_A1303",
]
# Active snapshot fields that must be byte-identical to the d8_* snapshot unless revised.
TRACKED_ACTIVE = [
    "site_id", "site_name", "site_lon", "site_lat", "coord_quality", "match_status",
    "match_confidence", "matched_alias", "secondary_sites", "multi_candidate", "coord_grade",
    "coord_available", "map_eligible", "review_required", "review_reason", "review_priority",
    "reliable_elevation",
]


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_csv(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        return list(reader.fieldnames or []), list(reader)


def as_bool(v):
    return v == "true"


def fnum(v):
    if v is None or v == "":
        return None
    return float(v)


def counter_clean(records, key):
    return dict(sorted(Counter(r[key] for r in records if r[key] != "").items()))


def counter_flags(records, key):
    """Count pipe-separated multi-flag values (e.g. review_reason) per individual flag."""
    c = Counter()
    for r in records:
        for flag in r[key].split("|"):
            flag = flag.strip()
            if flag:
                c[flag] += 1
    return dict(sorted(c.items()))


def derived_stats(records, sites_by_id, use_d8=False):
    """Recompute headline derived metrics from link rows."""
    p = "d8_" if use_d8 else ""

    def sid(r):
        return r[p + "site_id"]

    def me(r):
        return r[p + "map_eligible"]

    mapped = [r for r in records if me(r) == "true"]
    stone = [r for r in mapped if sid(r) and r["object_type"].strip() != "非石质对象"]
    rel_all = []
    for r in mapped:
        s = sites_by_id.get(sid(r))
        if s and as_bool(s["reliable_for_elevation"]) and s["elevation_m"] != "":
            rel_all.append(r)
    rel_flag = [r for r in records if r[p + "reliable_elevation"] == "true"]
    mapped_sites = sorted({sid(r) for r in mapped if sid(r)})
    reliable_sites = sorted({sid(r) for r in rel_flag if sid(r)})
    linked_sites = sorted({sid(r) for r in records if sid(r)})
    return OrderedDict([
        ("mapped_records", len(mapped)),
        ("stone_mapped_records", len(stone)),
        ("reliable_elevation_records", len(rel_all)),
        ("stone_reliable_elevation_records", len(rel_flag)),
        ("mapped_sites", len(mapped_sites)),
        ("mapped_site_ids", mapped_sites),
        ("reliable_elevation_sites", len(reliable_sites)),
        ("reliable_elevation_site_ids", reliable_sites),
        ("linked_sites", len(linked_sites)),
        ("reliable_record_ids", sorted(r["source_id"] for r in rel_all)),
    ])


def active_stats(records, sites_by_id, use_d8=False):
    p = "d8_" if use_d8 else ""
    d = derived_stats(records, sites_by_id, use_d8=use_d8)
    return OrderedDict([
        ("coord_grade", counter_clean(records, p + "coord_grade")),
        ("map_eligible", sum(1 for r in records if r[p + "map_eligible"] == "true")),
        ("review_required", sum(1 for r in records if r[p + "review_required"] == "true")),
        ("review_reasons", counter_flags(records, p + "review_reason")),
        ("match_status", counter_clean(records, p + "match_status")),
        ("derived", d),
    ])


def main():
    checks = []

    def add(cid, name, expected, actual, ok, note=""):
        checks.append(OrderedDict([
            ("id", cid), ("name", name), ("expected", expected),
            ("actual", actual), ("status", "PASS" if ok else "FAIL"), ("note", note),
        ]))
        print("%s %s | expected=%s | actual=%s%s" % (
            cid, "PASS" if ok else "FAIL", expected, actual, (" | " + note) if note else ""))

    # ---------------------------------------------------------------- load
    raw_sites = (DATA / "sites.csv").read_bytes()
    raw_links = (DATA / "location_links.csv").read_bytes()
    raw_quality = (DATA / "location_quality.csv").read_bytes()
    raw_geojson = (DATA / "sites.geojson").read_bytes()
    raw_manifest = (DATA / "terrain" / "manifest.json").read_bytes()
    raw_report = QUALITY_JSON.read_bytes()

    sites_hdr, sites = read_csv(DATA / "sites.csv")
    links_hdr, links = read_csv(DATA / "location_links.csv")
    qual_hdr, qual = read_csv(DATA / "location_quality.csv")
    gj = json.loads(raw_geojson.decode("utf-8"))
    report = json.loads(raw_report.decode("utf-8"))
    sites_by_id = {s["site_id"]: s for s in sites}
    central = [r for r in links if r["d10_scope"] == "central"]
    outside = [r for r in links if r["d10_scope"] == "outside_central"]

    # S01 encoding
    try:
        ok_bom = (raw_sites.startswith(b"\xef\xbb\xbf") and raw_links.startswith(b"\xef\xbb\xbf")
                  and raw_quality.startswith(b"\xef\xbb\xbf"))
        for raw in (raw_sites, raw_links, raw_quality, raw_geojson, raw_manifest, raw_report):
            raw.decode("utf-8")
        ok_nobom = not (raw_geojson.startswith(b"\xef\xbb\xbf") or raw_manifest.startswith(b"\xef\xbb\xbf")
                        or raw_report.startswith(b"\xef\xbb\xbf"))
        add("S01", "CSV UTF-8 BOM / JSON UTF-8", "3 CSV with BOM; JSON UTF-8 without BOM",
            "CSV_BOM=%s; JSON_UTF8=%s" % (ok_bom, ok_nobom), ok_bom and ok_nobom)
    except UnicodeDecodeError as exc:
        add("S01", "CSV UTF-8 BOM / JSON UTF-8", "3 CSV with BOM; JSON UTF-8 without BOM",
            "UnicodeDecodeError: %s" % exc, False)

    # S02 headers & row counts
    hdr_ok = (sites_hdr == SITES_HEADER and links_hdr == LINKS_HEADER and qual_hdr == QUALITY_HEADER)
    cnt_ok = (len(sites) == 116 and len(links) == 1214 and len(qual) == 1330
              and gj.get("type") == "FeatureCollection" and len(gj.get("features", [])) == 111)
    add("S02", "表头与行数", "sites 116×29 / links 1214×79 / quality 1330×27 / geojson 111",
        "sites %d×%d / links %d×%d / quality %d×%d / geojson %d; headers=%s" % (
            len(sites), len(sites_hdr), len(links), len(links_hdr), len(qual), len(qual_hdr),
            len(gj.get("features", [])), hdr_ok), hdr_ok and cnt_ok)

    # S03 unique keys
    site_ids = [s["site_id"] for s in sites]
    source_ids = [r["source_id"] for r in links]
    qkeys = [(q["record_type"], q["record_id"]) for q in qual]
    gj_ids = [f["properties"]["site_id"] for f in gj["features"]]
    coord_site_ids = {s["site_id"] for s in sites if s["lon"] != "" and s["lat"] != ""}
    uniq_ok = (len(set(site_ids)) == 116 and len(set(source_ids)) == 1214
               and len(set(qkeys)) == 1330 and len(set(gj_ids)) == 111
               and set(gj_ids) == coord_site_ids)
    add("S03", "主键唯一", "site_id 116 / source_id 1214 / (record_type,record_id) 1330 / geojson 111 唯一且=有坐标站点集合",
        "unique site %d, source %d, quality %d, geojson %d; geojson set==coord_sites %s" % (
            len(set(site_ids)), len(set(source_ids)), len(set(qkeys)), len(set(gj_ids)),
            set(gj_ids) == coord_site_ids), uniq_ok)

    # S04 coordinate presence / bounds / geojson order
    with_coords = [s for s in sites if s["lon"] != "" and s["lat"] != ""]
    no_coords = [s for s in sites if s["lon"] == "" and s["lat"] == ""]
    partial = [s["site_id"] for s in sites if (s["lon"] == "") != (s["lat"] == "")]
    in_bounds = 0
    order_ok = 0
    gj_by_id = {f["properties"]["site_id"]: f for f in gj["features"]}
    for s in with_coords:
        lon, lat = float(s["lon"]), float(s["lat"])
        if STUDY_BOUNDS[0] <= lon <= STUDY_BOUNDS[2] and STUDY_BOUNDS[1] <= lat <= STUDY_BOUNDS[3]:
            in_bounds += 1
        if 117.0 < lon < 118.0 and 36.0 < lat < 37.0:
            order_ok += 1
    gj_match = 0
    for sid in gj_by_id:
        s = sites_by_id[sid]
        lon, lat = gj_by_id[sid]["geometry"]["coordinates"][:2]
        if s["lon"] != "" and abs(lon - float(s["lon"])) < 1e-9 and abs(lat - float(s["lat"])) < 1e-9:
            gj_match += 1
    coord_ok = (len(with_coords) == 111 and len(no_coords) == 5 and not partial
                and in_bounds == 111 and order_ok == 111 and gj_match == 111)
    add("S04", "坐标完整性、范围与 [lon,lat] 顺序",
        "111 有坐标/5 无坐标；111 在统一研究区内且 117<lon<118,36<lat<37；GeoJSON 与 CSV 一致 111",
        "with=%d without=%d partial=%d in_bounds=%d order_ok=%d geojson_match=%d" % (
            len(with_coords), len(no_coords), len(partial), in_bounds, order_ok, gj_match), coord_ok)

    # S05 blanks not zero / placeholders
    num_cols = ["lon", "lat", "elevation_m", "elev_3x3_min_m", "elev_3x3_max_m",
                "elev_3x3_mean_m", "relief_3x3_m"]
    bad_tokens = []
    for s in sites:
        for c in num_cols:
            v = s[c].strip()
            if v == "":
                continue
            low = v.lower()
            if low in ("0", "0.0", "nan", "null", "none", "-9999", "-9999.0"):
                bad_tokens.append("%s.%s=%s" % (s["site_id"], c, v))
            try:
                float(v)
            except ValueError:
                bad_tokens.append("%s.%s=%s" % (s["site_id"], c, v))
    coordless_blank = all(s[c] == "" for s in no_coords for c in num_cols)
    elev_vals = [float(s["elevation_m"]) for s in sites if s["elevation_m"] != ""]
    elev_range_ok = len(elev_vals) == 111 and min(elev_vals) > 100 and max(elev_vals) < 1600
    reliable_ok = all(
        (s["reliable_for_elevation"] == "true") == (s["coord_grade"] == "B" and s["elevation_m"] != "")
        for s in sites
    )
    add("S05", "空值不填零、数值合法",
        "无坐标站点 7 个数值列为空串；无 0/NaN/null/-9999 占位；111 个高程在 (100,1600)；可靠=68 且为 B 级",
        "coordless_blank=%s bad_tokens=%d elev_n=%d range=[%.1f,%.1f] reliable_rule=%s" % (
            coordless_blank, len(bad_tokens), len(elev_vals),
            min(elev_vals) if elev_vals else 0, max(elev_vals) if elev_vals else 0, reliable_ok),
        coordless_blank and not bad_tokens and elev_range_ok and reliable_ok)

    # S06 site statistics vs report
    st = report["site_statistics"]
    link_counts = {sid: Counter() for sid in site_ids}
    for r in links:
        if r["site_id"]:
            c = link_counts[r["site_id"]]
            c["linked_total"] += 1
            if r["d10_scope"] == "central":
                c["linked_central"] += 1
                if r["map_eligible"] == "true":
                    c["linked_central_mapped"] += 1
                if r["stone_map_eligible"] == "true":
                    c["linked_central_stone_mapped"] += 1
                if r["reliable_elevation"] == "true":
                    c["linked_central_reliable_elevation"] += 1
    lons = [float(s["lon"]) for s in with_coords]
    lats = [float(s["lat"]) for s in with_coords]
    bbox = [min(lons), min(lats), max(lons), max(lats)]
    agg = Counter(f["properties"]["aggregation_class"] for f in gj["features"])
    multi = sum(1 for f in gj["features"] if f["properties"]["coord_group_size"] > 1)
    recomputed = OrderedDict([
        ("total", len(sites)),
        ("with_coordinates", len(with_coords)),
        ("without_coordinates", len(no_coords)),
        ("coord_grade", counter_clean(sites, "coord_grade")),
        ("coord_quality", counter_clean(sites, "coord_quality")),
        ("map_eligible", sum(1 for s in sites if s["map_eligible"] == "true")),
        ("proxy_point", sum(1 for s in sites if s["proxy_point"] == "true")),
        ("reliable_for_elevation", sum(1 for s in sites if s["reliable_for_elevation"] == "true")),
        ("linked_central_sites", sum(1 for s in sites if link_counts[s["site_id"]]["linked_central"] > 0)),
        ("linked_central_mapped_sites", sum(1 for s in sites if link_counts[s["site_id"]]["linked_central_mapped"] > 0)),
        ("linked_central_stone_mapped_sites", sum(1 for s in sites if link_counts[s["site_id"]]["linked_central_stone_mapped"] > 0)),
        ("linked_central_reliable_elevation_sites", sum(1 for s in sites if link_counts[s["site_id"]]["linked_central_reliable_elevation"] > 0)),
        ("no_coordinate_sites", sorted(s["site_id"] for s in no_coords)),
        ("aggregation_clusters", agg.get("cluster", 0)),
        ("aggregation_singles", agg.get("single", 0)),
        ("coord_group_multi_sites", multi),
        ("bbox", [round(v, 7) for v in bbox]),
    ])
    mism = []
    for k, v in recomputed.items():
        rv = st.get(k)
        if k == "bbox":
            if rv is None or max(abs(a - b) for a, b in zip(v, rv)) > 1e-9:
                mism.append(k)
        elif rv != v:
            mism.append("%s(report=%r,recomputed=%r)" % (k, rv, v))
    add("S06", "站点统计复算与 quality.json 一致",
        "116/111/5, grade B68 C43 D5, map_eligible 111, proxy 43, reliable 68, linked central 65/63/63/42, clusters 50 singles 13, multi-group 54, bbox",
        "recomputed=%s; mismatches=%s" % (
            "total=%d with=%d without=%d grade=%s reliable=%d clusters=%d singles=%d multi=%d" % (
                recomputed["total"], recomputed["with_coordinates"], recomputed["without_coordinates"],
                recomputed["coord_grade"], recomputed["reliable_for_elevation"],
                recomputed["aggregation_clusters"], recomputed["aggregation_singles"],
                recomputed["coord_group_multi_sites"]), mism or "none"),
        not mism and recomputed["total"] == 116 and recomputed["with_coordinates"] == 111
        and recomputed["coord_grade"] == {"B": 68, "C": 43, "D": 5}
        and recomputed["reliable_for_elevation"] == 68
        and recomputed["linked_central_sites"] == 65
        and recomputed["aggregation_clusters"] == 50 and recomputed["aggregation_singles"] == 13)

    # S07 d8 baseline recompute
    d8_stats = active_stats(central, sites_by_id, use_d8=True)
    base = report["baseline_d8"]["central"]
    def flat_derived(d):
        return {k: v for k, v in d.items() if k not in ("reliable_record_ids",)}
    base_cmp = OrderedDict([
        ("coord_grade", base["coord_grade"]),
        ("map_eligible", base["map_eligible"]),
        ("review_required", base["review_required"]),
        ("review_reasons", base["review_reasons"]),
        ("match_status", base["match_status"]),
        ("derived", flat_derived(base["derived"])),
    ])
    d8_recomputed = OrderedDict([
        ("coord_grade", d8_stats["coord_grade"]),
        ("map_eligible", d8_stats["map_eligible"]),
        ("review_required", d8_stats["review_required"]),
        ("review_reasons", d8_stats["review_reasons"]),
        ("match_status", d8_stats["match_status"]),
        ("derived", flat_derived(d8_stats["derived"])),
    ])
    d8_ok = (d8_recomputed == base_cmp and d8_stats["derived"]["mapped_records"] == 883
             and d8_stats["derived"]["stone_mapped_records"] == 882
             and d8_stats["derived"]["reliable_elevation_records"] == 664
             and d8_stats["derived"]["stone_reliable_elevation_records"] == 663
             and d8_stats["derived"]["mapped_sites"] == 61
             and d8_stats["derived"]["reliable_elevation_sites"] == 40
             and d8_stats["derived"]["linked_sites"] == 65
             and all(r["d10_revision_status"] == "revised" or r["d8_map_eligible"] == r["d8_map_eligible"] for r in central))
    add("S07", "D8 基线（d8_* 快照列）复算",
        "C883/D30, map_eligible 883, review 153, derived 883/882/664/663, sites 61/40/65",
        "C%d/D%d map=%d review=%d derived=%d/%d/%d/%d sites=%d/%d/%d equal_report=%s" % (
            d8_stats["coord_grade"].get("C", 0), d8_stats["coord_grade"].get("D", 0),
            d8_stats["map_eligible"], d8_stats["review_required"],
            d8_stats["derived"]["mapped_records"], d8_stats["derived"]["stone_mapped_records"],
            d8_stats["derived"]["reliable_elevation_records"],
            d8_stats["derived"]["stone_reliable_elevation_records"],
            d8_stats["derived"]["mapped_sites"], d8_stats["derived"]["reliable_elevation_sites"],
            d8_stats["derived"]["linked_sites"], d8_recomputed == base_cmp), d8_ok)

    # S08 d10 active recompute
    d10_stats = active_stats(central, sites_by_id, use_d8=False)
    cur = report["d10"]["central"]
    cur_cmp = OrderedDict([
        ("coord_grade", cur["coord_grade"]),
        ("map_eligible", cur["map_eligible"]),
        ("review_required", cur["review_required"]),
        ("review_reasons", cur["review_reasons"]),
        ("match_status", cur["match_status"]),
        ("derived", flat_derived(cur["derived"])),
    ])
    d10_recomputed = OrderedDict([
        ("coord_grade", d10_stats["coord_grade"]),
        ("map_eligible", d10_stats["map_eligible"]),
        ("review_required", d10_stats["review_required"]),
        ("review_reasons", d10_stats["review_reasons"]),
        ("match_status", d10_stats["match_status"]),
        ("derived", flat_derived(d10_stats["derived"])),
    ])
    d10_ok = (d10_recomputed == cur_cmp and cur.get("total") == 913
              and d10_stats["derived"]["mapped_records"] == 891
              and d10_stats["derived"]["stone_mapped_records"] == 890
              and d10_stats["derived"]["reliable_elevation_records"] == 672
              and d10_stats["derived"]["stone_reliable_elevation_records"] == 671
              and d10_stats["derived"]["mapped_sites"] == 63
              and d10_stats["derived"]["reliable_elevation_sites"] == 42
              and d10_stats["derived"]["linked_sites"] == 65)
    add("S08", "D10 激活态复算与 quality.json 一致",
        "total 913, C891/D22, map_eligible 891, review 145, derived 891/890/672/671, sites 63/42/65",
        "total=%d C%d/D%d map=%d review=%d derived=%d/%d/%d/%d sites=%d/%d/%d equal_report=%s" % (
            len(central), d10_stats["coord_grade"].get("C", 0), d10_stats["coord_grade"].get("D", 0),
            d10_stats["map_eligible"], d10_stats["review_required"],
            d10_stats["derived"]["mapped_records"], d10_stats["derived"]["stone_mapped_records"],
            d10_stats["derived"]["reliable_elevation_records"],
            d10_stats["derived"]["stone_reliable_elevation_records"],
            d10_stats["derived"]["mapped_sites"], d10_stats["derived"]["reliable_elevation_sites"],
            d10_stats["derived"]["linked_sites"], d10_recomputed == cur_cmp), d10_ok)

    # S09 deltas
    deltas = OrderedDict([
        ("coord_grade_C", d10_stats["coord_grade"].get("C", 0) - d8_stats["coord_grade"].get("C", 0)),
        ("coord_grade_D", d10_stats["coord_grade"].get("D", 0) - d8_stats["coord_grade"].get("D", 0)),
        ("map_eligible", d10_stats["map_eligible"] - d8_stats["map_eligible"]),
        ("stone_mapped", d10_stats["derived"]["stone_mapped_records"] - d8_stats["derived"]["stone_mapped_records"]),
        ("reliable_elevation", d10_stats["derived"]["reliable_elevation_records"] - d8_stats["derived"]["reliable_elevation_records"]),
        ("stone_reliable_elevation", d10_stats["derived"]["stone_reliable_elevation_records"] - d8_stats["derived"]["stone_reliable_elevation_records"]),
        ("review_required", d10_stats["review_required"] - d8_stats["review_required"]),
        ("mapped_sites", d10_stats["derived"]["mapped_sites"] - d8_stats["derived"]["mapped_sites"]),
        ("reliable_elevation_sites", d10_stats["derived"]["reliable_elevation_sites"] - d8_stats["derived"]["reliable_elevation_sites"]),
    ])
    exp_deltas = {"coord_grade_C": 8, "coord_grade_D": -8, "map_eligible": 8, "stone_mapped": 8,
                  "reliable_elevation": 8, "stone_reliable_elevation": 8, "review_required": -8,
                  "mapped_sites": 2, "reliable_elevation_sites": 2}
    add("S09", "D10 − D8 中路口径增量",
        "C+8, D−8, map_eligible+8, stone+8, reliable+8, stone_reliable+8, review−8, sites+2/+2",
        "deltas=%s; equals_report=%s" % (json.dumps(deltas, ensure_ascii=False),
                                         dict(deltas) == report["deltas_central_d10_minus_d8"]),
        dict(deltas) == exp_deltas and dict(deltas) == report["deltas_central_d10_minus_d8"])

    # S10 revisions
    revised = [r for r in links if r["d10_revision_status"] == "revised"]
    unrevised = [r for r in links if r["d10_revision_status"] != "revised"]
    rev_ids = sorted(r["source_id"] for r in revised)
    rev_ok = sorted(REVISED_IDS) == rev_ids
    rev_detail_ok = True
    for r in revised:
        need = [r["d10_revision_reason"], r["d10_revision_basis"], r["d10_revision_source"], r["d10_revision_date"]]
        if not all(x.strip() for x in need):
            rev_detail_ok = False
        if r["d10_scope"] != "central":
            rev_detail_ok = False
        if r["coord_grade"] != "C" or r["d8_coord_grade"] != "D":
            rev_detail_ok = False
        if r["map_eligible"] != "true" or r["d8_map_eligible"] != "false":
            rev_detail_ok = False
        if r["review_required"] != "false" or r["d8_review_required"] != "true":
            rev_detail_ok = False
        if not r["d10_review_status"] == "resolved_d10":
            rev_detail_ok = False
        if not any(r[f] != r["d8_" + f] for f in TRACKED_ACTIVE):
            rev_detail_ok = False
    unchanged_ok = True
    changed_fields = Counter()
    for r in unrevised:
        for f in TRACKED_ACTIVE:
            if r[f] != r["d8_" + f]:
                unchanged_ok = False
                changed_fields[f] += 1
    qrev = report["revisions"]
    rep_rev_ok = (qrev["count"] == 8 and len(qrev["items"]) == 8
                  and sorted(i["source_id"] for i in qrev["items"]) == rev_ids
                  and all(i.get("reason") and i.get("basis") and i.get("source") for i in qrev["items"]))
    add("S10", "8 条修订记录、未修订行 d8 快照不变",
        "revised=8 指定 source_id；每条 C 替代 D、map_eligible/review 翻转、理由/依据/来源/日期齐全；1206 未修订行 17 个跟踪列 == d8_*",
        "revised=%d ids_match=%s detail_ok=%s revised_detail=%s unchanged=%d snapshot_equal=%s changed_fields=%s report_items=%s" % (
            len(revised), rev_ok, rev_detail_ok, rev_detail_ok, len(unrevised), unchanged_ok,
            dict(changed_fields) or "none", rep_rev_ok),
        rev_ok and rev_detail_ok and unchanged_ok and rep_rev_ok)

    # S11 stone policy & A2384
    non_stone_rows = [r for r in links if r["object_type"].strip() == "非石质对象"]
    policy_ok = all(
        (r["stone_map_eligible"] == "true") == (r["map_eligible"] == "true" and r["object_type"].strip() != "非石质对象")
        for r in links
    )
    a2384 = [r for r in links if "A2384" in r["source_id"]]
    qrows_cap = [q for q in qual if q["record_type"] == "inscription_link"]
    a2384_ok = (len(non_stone_rows) == 1 and len(a2384) == 1
                and a2384[0]["map_eligible"] == "true" and a2384[0]["stone_map_eligible"] == "false"
                and a2384[0]["reliable_elevation"] == "false")
    central_csv_rel_true = sum(1 for r in central if r["reliable_elevation"] == "true")
    central_stone_true = sum(1 for r in central if r["stone_map_eligible"] == "true")
    rel_derived_ids = set(d10_stats["derived"]["reliable_record_ids"])
    csv_rel_ids = {r["source_id"] for r in central if r["reliable_elevation"] == "true"}
    extra = sorted(rel_derived_ids - csv_rel_ids)
    missing = sorted(csv_rel_ids - rel_derived_ids)
    gap_ok = (d10_stats["derived"]["reliable_elevation_records"] == 672
              and central_csv_rel_true == 671
              and len(a2384) == 1
              and extra == [a2384[0]["source_id"]]
              and not missing)
    add("S11", "石质口径（仅排除非石质对象）与 671/672 口径差",
        "stone_map_eligible = map_eligible ∧ object_type≠非石质对象；非石质仅 A2384；central stone=890；CSV reliable=true 671；派生 rel_all=672 仅多 A2384",
        "policy_ok=%s non_stone=%d A2384=%s central_stone=%d csv_reliable_true=%d derived_rel_all=%d extra_vs_csv=%s missing=%s" % (
            policy_ok, len(non_stone_rows), [r["source_id"] for r in a2384], central_stone_true,
            central_csv_rel_true, d10_stats["derived"]["reliable_elevation_records"], extra, missing),
        policy_ok and a2384_ok and gap_ok and central_stone_true == 890)

    # S12 unmapped / D grade never plotted
    central_D = [r for r in central if r["coord_grade"] == "D"]
    d_not_mapped = all(r["map_eligible"] == "false" and r["stone_map_eligible"] == "false"
                       and r["reliable_elevation"] == "false" for r in central_D)
    blank_site_rows = [r for r in links if not r["site_id"]]
    blank_site_ok = (len(blank_site_rows) == 12 and all(
        r["d10_scope"] == "outside_central" and r["map_eligible"] == "false"
        and r["match_status"] == "no_match" for r in blank_site_rows))
    mapped_no_coord = 0
    mapped_site_coord_mismatch = 0
    for r in links:
        if r["map_eligible"] == "true":
            s = sites_by_id.get(r["site_id"])
            if not s or not s["lon"]:
                mapped_no_coord += 1
            elif r["site_lon"] == "" or r["site_lat"] == "":
                mapped_no_coord += 1
            elif r["site_lon"] != s["lon"] or r["site_lat"] != s["lat"]:
                mapped_site_coord_mismatch += 1
    unlocated_not_plotted = all(str(f["properties"]["map_eligible"]).lower() == "true" for f in gj["features"])
    add("S12", "未定位/ D 级记录不落点、原始坐标未被无证据覆盖",
        "central D 22 条全部 map_eligible=false；空 site_id 12 条全在区外且 no_match；map_eligible=true 的 1168 条均有站点坐标且与 sites.csv 一致；geojson 仅含可制图站点",
        "central_D=%d not_mapped=%s blank_site_id=%d outside_no_match=%s mapped_no_coord=%d mapped_site_coord_mismatch=%d geojson_all_mappable=%s" % (
            len(central_D), d_not_mapped, len(blank_site_rows), blank_site_ok,
            mapped_no_coord, mapped_site_coord_mismatch, unlocated_not_plotted),
        len(central_D) == 22 and d_not_mapped and blank_site_ok
        and mapped_no_coord == 0 and mapped_site_coord_mismatch == 0 and unlocated_not_plotted)

    # S13 FK + site counts + geojson sums
    orphans = sorted({r["site_id"] for r in links if r["site_id"] and r["site_id"] not in sites_by_id})
    count_mismatch = []
    for s in sites:
        c = link_counts[s["site_id"]]
        for col in ("linked_total", "linked_central", "linked_central_mapped",
                    "linked_central_stone_mapped", "linked_central_reliable_elevation"):
            if s[col] != str(c[col]):
                count_mismatch.append("%s.%s=%s!=%d" % (s["site_id"], col, s[col], c[col]))
    gj_sum_stone = sum(int(f["properties"]["linked_central_stone_mapped"]) for f in gj["features"])
    gj_sum_agg = sum(int(f["properties"]["aggregation_count"]) for f in gj["features"])
    gj_sum_group = sum(int(f["properties"]["coord_group_size"]) for f in gj["features"])
    gj_props_ok = True
    for f in gj["features"]:
        p = f["properties"]
        s = sites_by_id[p["site_id"]]
        if str(p["linked_central"]) != s["linked_central"] or str(p["linked_central_stone_mapped"]) != s["linked_central_stone_mapped"]:
            gj_props_ok = False
        if p["aggregation_count"] != p["linked_central_stone_mapped"]:
            gj_props_ok = False
        if p["elevation_m"] != (float(s["elevation_m"]) if s["elevation_m"] else None):
            gj_props_ok = False
    fk_ok = (not orphans and not count_mismatch and gj_sum_stone == 890 and gj_sum_agg == 890
             and gj_sum_group == 279 and gj_props_ok)
    add("S13", "空间外键、站点链接计数与 GeoJSON 属性",
        "0 孤儿 site_id；116 站点 5 个链接计数与别名表一致；geojson 111 条合计 linked_central_stone_mapped=890, aggregation_count=890, coord_group_size=279",
        "orphans=%d count_mismatch=%d geojson sums=%d/%d/%d geojson_props_ok=%s" % (
            len(orphans), len(count_mismatch), gj_sum_stone, gj_sum_agg, gj_sum_group, gj_props_ok), fk_ok)

    # S14 location_quality mirrors
    qmap = {(q["record_type"], q["record_id"]): q for q in qual}
    link_qrows = [q for q in qual if q["record_type"] == "inscription_link"]
    site_qrows = [q for q in qual if q["record_type"] == "site"]
    gj_open = {f["properties"]["site_id"]: (f["properties"].get("open_issue") or "") for f in gj["features"]}
    mirror_bad = []
    for r in links:
        q = qmap.get(("inscription_link", r["source_id"]))
        if not q:
            mirror_bad.append("missing:" + r["source_id"])
            continue
        checks_map = [
            ("source_id", q["source_id"], r["source_id"]), ("inscription_id", q["inscription_id"], r["inscription_id"]),
            ("name", q["name"], r["name"]), ("site_id", q["site_id"], r["site_id"]),
            ("d10_scope", q["d10_scope"], r["d10_scope"]), ("coord_grade", q["coord_grade"], r["coord_grade"]),
            ("coord_quality", q["coord_quality"], r["coord_quality"]),
            ("proxy_point", q["proxy_point"], r["proxy_point"]),
            ("map_eligible", q["map_eligible"], r["map_eligible"]),
            ("stone_map_eligible", q["stone_map_eligible"], r["stone_map_eligible"]),
            ("site_reliable_for_elevation", q["site_reliable_for_elevation"], r["site_reliable_for_elevation"]),
            ("reliable_elevation", q["reliable_elevation"], r["reliable_elevation"]),
            ("review_required", q["review_required"], r["review_required"]),
            ("review_reason", q["review_reason"], r["review_reason"]),
            ("revision_status", q["revision_status"], r["d10_revision_status"]),
            ("open_issue", q["open_issue"], r["d10_open_issue"]),
        ]
        for label, qv, rv in checks_map:
            if qv != rv:
                mirror_bad.append("%s.%s:%r!=%r" % (r["source_id"], label, qv, rv))
    for s in sites:
        q = qmap.get(("site", s["site_id"]))
        if not q:
            mirror_bad.append("missing_site:" + s["site_id"])
            continue
        smap = [
            ("name", q["name"], s["name"]), ("d10_scope", q["d10_scope"], "site_gazetteer"),
            ("coord_grade", q["coord_grade"], s["coord_grade"]), ("coord_quality", q["coord_quality"], s["coord_quality"]),
            ("proxy_point", q["proxy_point"], s["proxy_point"]), ("map_eligible", q["map_eligible"], s["map_eligible"]),
            ("site_reliable_for_elevation", q["site_reliable_for_elevation"], s["reliable_for_elevation"]),
            ("open_issue", q["open_issue"],
             gj_open.get(s["site_id"], "") if s["site_id"] in gj_open
             else ("I11" if "I11" in s["d10_note"] else "")),
        ]
        for label, qv, rv in smap:
            if qv != rv:
                mirror_bad.append("%s.%s:%r!=%r" % (s["site_id"], label, qv, rv))
    revised_q = sum(1 for q in qual if q["revision_status"] == "revised")
    q_ok = (len(link_qrows) == 1214 and len(site_qrows) == 116 and not mirror_bad
            and revised_q == 8 and report.get("quality_record_count") == 1330)
    add("S14", "location_quality 1330 条逐行镜像链接表/站点表",
        "1214 inscription_link + 116 site；关键字段与来源表一致；revised=8；quality_record_count=1330",
        "link_rows=%d site_rows=%d mirror_mismatch=%d revised=%d report_count=%s" % (
            len(link_qrows), len(site_qrows), len(mirror_bad), revised_q, report.get("quality_record_count")),
        q_ok)

    # S15 report checks/outputs/inputs/open issues
    chk = report["checks"]
    chk_ok = (len(chk) == 17 and all(c["status"] == "PASS" for c in chk)
              and report["checks_summary"] == {"total": 17, "pass": 17, "info": 0, "fail": 0})
    out_bad = []
    for rel, meta in report["outputs"].items():
        p = BASE_DIR / rel
        if not p.exists():
            out_bad.append("missing:" + rel)
            continue
        b = p.read_bytes()
        actual_rows = None
        if rel.endswith(".csv"):
            _, rows = read_csv(p)
            actual_rows = len(rows)
        else:
            actual_rows = len(json.loads(b.decode("utf-8")).get("features", []))
        if meta["bytes"] != len(b) or meta["sha256"] != sha256_file(p) or meta["rows"] != actual_rows:
            out_bad.append("%s(meta=%s,%s,%s; actual=%d,%s,%s)" % (
                rel, meta["bytes"], meta["sha256"][:8], meta["rows"], len(b), sha256_file(p)[:8], actual_rows))
    in_bad = []
    for key, meta in report["inputs"].items():
        p = WS_DIR / meta["path"]
        if not p.exists():
            in_bad.append("missing:" + meta["path"])
            continue
        if p.stat().st_size != meta["bytes"] or sha256_file(p) != meta["sha256"]:
            in_bad.append("hash:" + key)
        if "rows" in meta and meta["path"].endswith(".csv"):
            _, rows = read_csv(p)
            if len(rows) != meta["rows"]:
                in_bad.append("rows:" + key)
    issue_ids = [i["issue_id"] for i in report["open_issues"]]
    issues_ok = (issue_ids == ["I10", "I11", "I12", "I13", "I14", "I15"] and all(
        i.get("severity") and i.get("owner") and i.get("status") and i.get("summary")
        and i.get("evidence") and i.get("next_action") for i in report["open_issues"]))
    add("S15", "质量报告校验、输出/输入哈希与问题台账",
        "17/17 PASS；4 个输出文件 bytes/sha256/rows 与磁盘一致；6 个输入文件哈希一致；I10–I15 齐全",
        "checks_pass=%d/17 summary_ok=%s out_mismatch=%s in_mismatch=%s issues=%s" % (
            sum(1 for c in chk if c["status"] == "PASS"), report["checks_summary"] == {"total": 17, "pass": 17, "info": 0, "fail": 0},
            out_bad or "none", in_bad or "none", ",".join(issue_ids)),
        chk_ok and not out_bad and not in_bad and issues_ok)

    # S16 open issues vs unchanged_open / row flags
    unchanged_open = report["revisions"].get("unchanged_open", [])
    un_ids = sorted(x["source_id"] for x in unchanged_open)
    exp_un = ["TSGW_322517_A1459", "TSGW_322517_A1462", "TSGW_322517_A1463", "TSGW_322517_A1968"]
    exp_i10 = ["TSGW_322517_A1459", "TSGW_322517_A1462", "TSGW_322517_A1463"]
    un_rows = [r for r in links if r["source_id"] in exp_i10]
    un_ok = (un_ids == exp_un and len(un_rows) == 3 and all(
        r["coord_grade"] == "D" and r["map_eligible"] == "false" and r["review_required"] == "true"
        and r["d10_revision_status"] == "unchanged" and r["d10_open_issue"] == "I10" for r in un_rows))
    i12_rows = [r for r in links if r["d10_open_issue"] == "I12"]
    i12_ok = (len(i12_rows) == 1 and "A1968" in i12_rows[0]["source_id"]
              and i12_rows[0]["coord_grade"] == "D" and i12_rows[0]["map_eligible"] == "false"
              and i12_rows[0]["review_required"] == "true")
    g013 = sites_by_id.get("G013")
    i11_ok = (g013 is not None and g013["lon"] == "" and "I11" in g013["d10_note"]
              and g013["coord_status"] == "pending")
    add("S16", "未改判项与问题台账一致（I10/I11/I12）",
        "unchanged_open 4 条：A1459/A1462/A1463 保持 D 级不落点且 open_issue=I10，A1968 open_issue=I12；G013 无坐标 pending 且注明 I11",
        "unchanged_open=%s i12_rows=%s G013_status=%s note_has_I11=%s" % (
            ",".join(un_ids), [r["source_id"] for r in i12_rows], g013["coord_status"] if g013 else None,
            (g013 is not None and "I11" in g013["d10_note"])),
        un_ok and i12_ok and i11_ok)

    summary = OrderedDict([
        ("total", len(checks)),
        ("pass", sum(1 for c in checks if c["status"] == "PASS")),
        ("fail", sum(1 for c in checks if c["status"] != "PASS")),
    ])
    result = OrderedDict([
        ("release", "B_D10_spatial_validation"),
        ("date", "2026-12-15"),
        ("package", "D10_B"),
        ("validator", "scripts/spatial/validate_d10_spatial.py"),
        ("inputs", OrderedDict([
            ("data/spatial/sites.csv", sha256_file(DATA / "sites.csv")),
            ("data/spatial/location_links.csv", sha256_file(DATA / "location_links.csv")),
            ("data/spatial/location_quality.csv", sha256_file(DATA / "location_quality.csv")),
            ("data/spatial/sites.geojson", sha256_file(DATA / "sites.geojson")),
            ("docs/B_D10_quality.json", sha256_file(QUALITY_JSON)),
        ])),
        ("summary", summary),
        ("checks", checks),
        ("headline", OrderedDict([
            ("sites_total", len(sites)), ("sites_with_coords", len(with_coords)),
            ("central_total", len(central)), ("outside_central_total", len(outside)),
            ("d8_central_derived", flat_derived(d8_stats["derived"])),
            ("d10_central_derived", flat_derived(d10_stats["derived"])),
            ("deltas", deltas),
            ("revisions", rev_ids),
            ("quality_rows", len(qual)),
        ])),
    ])
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("SUMMARY total=%d pass=%d fail=%d -> %s" % (
        summary["total"], summary["pass"], summary["fail"], OUT_JSON.relative_to(BASE_DIR).as_posix()))
    return 0 if summary["fail"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
