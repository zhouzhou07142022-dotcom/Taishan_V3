#!/usr/bin/env python3
"""D12-B 静态性能对比：缩放级别下的清单瓦片、等高线密度（视口 1280×800）与热点重叠（基线半径 vs D12 缩放半径）。

只读：data/spatial/layers/manifest.json、contours.geojson、hotspots.geojson
输出：evidence/B_D12_perf_static.json
"""
import argparse
import json
import math
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
PKG = Path(__file__).resolve().parents[2]
LAYERS = PKG / "data" / "spatial" / "layers"
CENTER = (117.105, 36.234)
VIEW_W, VIEW_H = 1280, 800
ZOOMS = (11, 12, 13, 14)
WORLD = 256.0
RADIUS_STOPS = [(1, 5.0), (10, 8.0), (20, 12.0), (35, 15.0), (60, 18.0), (123, 22.0)]
HALO_OFFSET = 4.0


def lon2x(lon, z):
    return (lon + 180.0) / 360.0 * (2 ** z) * WORLD


def lat2y(lat, z):
    r = math.radians(lat)
    return (1.0 - math.log(math.tan(r) + 1.0 / math.cos(r)) / math.pi) / 2.0 * (2 ** z) * WORLD


def x2lon(px, z):
    return px / (2 ** z * WORLD) * 360.0 - 180.0


def y2lat(py, z):
    n = math.pi * (1 - 2 * py / (2 ** z * WORLD))
    return math.degrees(math.atan(math.sinh(n)))


def base_radius(records):
    v = float(records)
    if v <= RADIUS_STOPS[0][0]:
        return RADIUS_STOPS[0][1]
    for (x0, y0), (x1, y1) in zip(RADIUS_STOPS, RADIUS_STOPS[1:]):
        if v <= x1:
            return y0 + (y1 - y0) * (v - x0) / (x1 - x0)
    return RADIUS_STOPS[-1][1]


def radius_scale(manifest, z):
    zb = next(l for l in manifest["layers"] if l["layer_id"] == "hotspots").get("zoom_behavior", {})
    rs = zb.get("radius_scale", {"11": 0.5, "12": 0.65, "13": 1.0})
    keys = sorted(int(k) for k in rs)
    if z <= keys[0]:
        return float(rs[str(keys[0])])
    for k0, k1 in zip(keys, keys[1:]):
        if z <= k1:
            t = (z - k0) / (k1 - k0)
            return float(rs[str(k0)]) * (1 - t) + float(rs[str(k1)]) * t
    return float(rs[str(keys[-1])])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(PKG / "evidence" / "B_D12_perf_static.json"))
    args = ap.parse_args()
    manifest = json.loads((LAYERS / "manifest.json").read_text(encoding="utf-8"))
    contours = json.loads((LAYERS / "contours.geojson").read_text(encoding="utf-8"))["features"]
    hotspots = json.loads((LAYERS / "hotspots.geojson").read_text(encoding="utf-8"))["features"]

    # ---- baseline: D11 manifest radii = 1.0 at all zooms ----
    cx, cy = lon2x(CENTER[0], 13), lat2y(CENTER[1], 13)

    out = {
        "version": "B_D12_perf_static",
        "date": "2026-12-17",
        "viewport": {"width": VIEW_W, "height": VIEW_H, "center": list(CENTER)},
        "zooms": {},
        "contours": {"features": len(contours), "vertices": sum(len(f["geometry"]["coordinates"]) for f in contours),
                     "index": sum(1 for f in contours if f["properties"].get("is_index")),
                     "intermediate": sum(1 for f in contours if not f["properties"].get("is_index"))},
        "hotspots": {"groups": len(hotspots), "records_total": sum(int(f["properties"]["stone_mapped_records"]) for f in hotspots)},
    }

    # tile inventory per layer & zoom from manifest resources / disk
    layer_dirs = {
        "elevation": LAYERS / "elevation",
        "slope": LAYERS / "slope",
        **{("viewshed_" + vp): LAYERS / "viewshed" / vp for vp in ("S018", "G046", "S014", "S010", "S001")},
    }
    tile_inventory = {}
    for name, d in layer_dirs.items():
        per_zoom = {}
        for z in ZOOMS:
            files = sorted((d / str(z)).rglob("*.png")) if (d / str(z)).exists() else []
            per_zoom[str(z)] = {"tiles": len(files), "bytes": sum(p.stat().st_size for p in files)}
        tile_inventory[name] = per_zoom
    out["tile_inventory"] = tile_inventory

    # contour density in viewport
    cstat = {}
    for z in ZOOMS:
        half_w, half_h = VIEW_W / 2.0, VIEW_H / 2.0
        wx, wy = lon2x(CENTER[0], z), lat2y(CENTER[1], z)
        lon_min, lon_max = x2lon(wx - half_w, z), x2lon(wx + half_w, z)
        lat_max, lat_min = y2lat(wy - half_h, z), y2lat(wy + half_h, z)
        vis_all = {"index": [0, 0], "intermediate": [0, 0]}
        for f in contours:
            kind = "index" if f["properties"].get("is_index") else "intermediate"
            n_in = sum(1 for x, y in f["geometry"]["coordinates"] if lon_min <= x <= lon_max and lat_min <= y <= lat_max)
            if n_in > 0:
                vis_all[kind][0] += 1
                vis_all[kind][1] += n_in
        lod = manifest["layers"][2].get("zoom_behavior", {}).get("intermediate", {})
        inter_minzoom = lod.get("minzoom", 13) if contours and manifest["layers"][2]["layer_id"] == "contours" else 13
        # safer lookup by id
        for l in manifest["layers"]:
            if l["layer_id"] == "contours":
                inter_minzoom = l.get("zoom_behavior", {}).get("intermediate", {}).get("minzoom", 13)
        show_inter = z >= inter_minzoom
        base_f = vis_all["index"][0] + vis_all["intermediate"][0]
        base_v = vis_all["index"][1] + vis_all["intermediate"][1]
        d12_f = vis_all["index"][0] + (vis_all["intermediate"][0] if show_inter else 0)
        d12_v = vis_all["index"][1] + (vis_all["intermediate"][1] if show_inter else 0)
        cstat[str(z)] = {
            "viewport_lon": [round(lon_min, 6), round(lon_max, 6)],
            "viewport_lat": [round(lat_min, 6), round(lat_max, 6)],
            "features_index": vis_all["index"][0], "vertices_index": vis_all["index"][1],
            "features_intermediate": vis_all["intermediate"][0], "vertices_intermediate": vis_all["intermediate"][1],
            "intermediate_shown": show_inter,
            "baseline": {"features": base_f, "vertices": base_v},
            "d12": {"features": d12_f, "vertices": d12_v,
                    "vertex_reduction_pct": round(100.0 * (1 - d12_v / base_v), 1) if base_v else 0.0},
        }
    out["contour_density"] = cstat

    # hotspot overlap
    hstat = {}
    for z in ZOOMS:
        scl = radius_scale(manifest, z)
        pts = []
        for f in hotspots:
            p = f["properties"]
            lon = float(f["geometry"]["coordinates"][0]); lat = float(f["geometry"]["coordinates"][1])
            pts.append((lon2x(lon, z), lat2y(lat, z), base_radius(p["stone_mapped_records"]), p["hotspot_id"]))
        def count_pairs(scale, halo=False):
            n = 0
            ids = []
            for i in range(len(pts)):
                for j in range(i + 1, len(pts)):
                    r1 = pts[i][2] * scale + (HALO_OFFSET if halo else 0)
                    r2 = pts[j][2] * scale + (HALO_OFFSET if halo else 0)
                    d = math.hypot(pts[i][0] - pts[j][0], pts[i][1] - pts[j][1])
                    if d < r1 + r2:
                        n += 1
                        if len(ids) < 5:
                            ids.append(pts[i][3] + "-" + pts[j][3])
            return n, ids
        base_pairs, _ = count_pairs(1.0)
        d12_pairs, sample_ids = count_pairs(scl)
        base_halo, _ = count_pairs(1.0, True)
        d12_halo, _ = count_pairs(scl, True)
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        hstat[str(z)] = {
            "groups": len(pts),
            "radius_scale_baseline": 1.0, "radius_scale_d12": scl,
            "center_bbox_px": [round(max(xs) - min(xs), 1), round(max(ys) - min(ys), 1)],
            "overlap_pairs_core_baseline": base_pairs, "overlap_pairs_core_d12": d12_pairs,
            "overlap_pairs_with_halo_baseline": base_halo, "overlap_pairs_with_halo_d12": d12_halo,
            "sample_overlap_pairs_d12": sample_ids,
        }
    out["hotspot_overlap"] = hstat

    # zoom behavior from manifest
    out["zoom_behavior"] = manifest.get("zoom_behavior")
    out["module_constants"] = {"CONTOUR_INTERMEDIATE_MINZOOM": 13, "HOTSPOT_RADIUS_SCALE": {"11": 0.5, "12": 0.65, "13": 1.0}}

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("contours:", out["contours"], "hotspots:", out["hotspots"])
    for z in ZOOMS:
        c = cstat[str(z)]
        h = hstat[str(z)]
        print("z%d contours: baseline %d f/%d v -> d12 %d f/%d v (-%.1f%%); hotspot overlap core %d->%d, halo %d->%d (scale %.2f)" % (
            z, c["baseline"]["features"], c["baseline"]["vertices"], c["d12"]["features"], c["d12"]["vertices"],
            c["d12"]["vertex_reduction_pct"], h["overlap_pairs_core_baseline"], h["overlap_pairs_core_d12"],
            h["overlap_pairs_with_halo_baseline"], h["overlap_pairs_with_halo_d12"], h["radius_scale_d12"]))
    for name, pz in tile_inventory.items():
        print("tiles", name, {k: v["tiles"] for k, v in pz.items()}, "bytes", sum(v["bytes"] for v in pz.values()))
    print("json:", args.out)


if __name__ == "__main__":
    main()
