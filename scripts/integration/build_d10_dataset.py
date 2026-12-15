#!/usr/bin/env python3
"""
Taishan Cultural Explorer V3
D10-C: Full Dataset Integration

Version: C_D10_dataset_v1.0

Data sources:
    D8-A: Frozen base catalog
    D10-A: Cultural enrichment
    D10-B: Spatial enrichment

Original resources are read-only.
Generated datasets remain in local_resources.
"""

import csv
import hashlib
import json
import math
import tempfile

from collections import Counter
from pathlib import Path


# ============================================================
# 01. PROJECT CONFIGURATION
# ============================================================

ROOT = Path(__file__).resolve().parents[2]

LOCAL = ROOT / "local_resources" / "d10"
INCOMING = LOCAL / "incoming"
OUTPUT = LOCAL / "normalized"

VERSION = "C_D10_dataset_v1.0"
CONTRACT_VERSION = "1.0.0-draft"

A8 = INCOMING / "A/D8_BASE/D8_A_EXPANSION"
A10 = INCOMING / "A/A_D10_v1.0"
B10 = INCOMING / "B/B_D10_v1.0/D10_B"

INPUTS = {
    "base": A8 / "official_inscriptions_clean.csv",
    "central": A8 / "central_route_inscriptions.csv",
    "candidates": A8 / "central_route_extant_candidates.csv",

    "culture": A10 / "data/culture/inscription_texts.json",
    "themes": A10 / "data/culture/inscription_themes.csv",
    "media": A10 / "data/culture/media_manifest.csv",
    "sources": A10 / "data/culture/sources.csv",

    "links": B10 / "data/spatial/location_links.csv",
    "sites": B10 / "data/spatial/sites.csv",
    "quality": B10 / "data/spatial/location_quality.csv",
    "geojson": B10 / "data/spatial/sites.geojson",
}


# ============================================================
# 02. BASIC UTILITIES
# ============================================================

def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def read_csv(path):
    require(path.is_file(), f"Missing input: {path}")

    with path.open(
        encoding="utf-8-sig",
        newline=""
    ) as f:

        reader = csv.DictReader(f)
        fields = reader.fieldnames or []

        require(
            bool(fields),
            f"Missing CSV header: {path}"
        )

        require(
            len(fields) == len(set(fields)),
            f"Duplicate CSV columns: {path}"
        )

        rows = list(reader)

        for row in rows:
            require(
                None not in row
                and all(
                    v is not None
                    for v in row.values()
                ),
                f"Invalid CSV row: {path}"
            )

        return rows


def read_json(path):
    require(path.is_file(), f"Missing JSON: {path}")

    return json.loads(
        path.read_text(encoding="utf-8-sig")
    )


def nullable(value):
    if value is None:
        return None

    text = str(value).strip()

    return text if text else None


def boolean(value):
    if isinstance(value, bool):
        return value

    text = str(value).strip().lower()

    if text in ("true", "1"):
        return True

    if text in ("false", "0"):
        return False

    raise ValueError(
        f"Invalid boolean value: {value!r}"
    )


def number(value):
    if nullable(value) is None:
        return None

    result = float(value)

    require(
        math.isfinite(result),
        f"Invalid number: {value!r}"
    )

    return result


def index(rows, field):
    result = {}

    for row in rows:
        key = row[field]

        require(
            isinstance(key, str)
            and bool(key.strip()),
            f"Missing primary key: {field}"
        )

        require(
            key not in result,
            f"Duplicate {field}: {key}"
        )

        result[key] = row

    return result


def write_json(path, data):
    path.write_text(
        json.dumps(
            data,
            ensure_ascii=False,
            indent=2,
            allow_nan=False
        ) + "\n",
        encoding="utf-8"
    )


# ============================================================
# 03. VERIFY INPUT PROVENANCE
# ============================================================

def verify_inputs():

    inventory = read_json(
        LOCAL / "audit/D10_delivery_inventory.json"
    )

    verified = {}

    for package in inventory["packages"]:

        base = ROOT / package["target"]

        for relative, expected in package["files"].items():

            path = base / relative

            if path not in INPUTS.values():
                continue

            require(
                path.is_file(),
                f"Missing verified input: {path}"
            )

            require(
                sha256(path) == expected,
                f"Input SHA256 mismatch: {path}"
            )

            verified[path] = expected

    require(
        set(verified) == set(INPUTS.values()),
        "Some inputs lack verified delivery provenance"
    )

    print("Input provenance: PASS")
    print("Verified source files:", len(verified))

    return {
        key: {
            "path": path.relative_to(ROOT).as_posix(),
            "bytes": path.stat().st_size,
            "sha256": verified[path]
        }
        for key, path in INPUTS.items()
    }


# ============================================================
# 04. BUILD UNIFIED DATASET
# ============================================================

def build():

    print("=" * 60)
    print("TAISHAN V3 D10-C DATASET BUILDER")
    print(VERSION)
    print("=" * 60)

    provenance = verify_inputs()

    base = index(
        read_csv(INPUTS["base"]),
        "source_id"
    )

    central = index(
        read_csv(INPUTS["central"]),
        "source_id"
    )

    candidates = index(
        read_csv(INPUTS["candidates"]),
        "source_id"
    )

    culture = index(
        read_json(INPUTS["culture"]),
        "source_id"
    )

    links = index(
        read_csv(INPUTS["links"]),
        "source_id"
    )

    raw_sites = index(
        read_csv(INPUTS["sites"]),
        "site_id"
    )

    sources = index(
        read_csv(INPUTS["sources"]),
        "source_id"
    )

    themes = read_csv(INPUTS["themes"])
    media = read_csv(INPUTS["media"])
    quality = read_csv(INPUTS["quality"])
    geojson = read_json(INPUTS["geojson"])

    print("\n[01] Source datasets loaded")

    print("Base records:", len(base))
    print("Central records:", len(central))
    print("Candidate records:", len(candidates))
    print("Culture records:", len(culture))
    print("Spatial links:", len(links))
    print("Sites:", len(raw_sites))


    # --------------------------------------------------------
    # 04.1 Catalog membership
    # --------------------------------------------------------

    require(
        set(base) == set(links),
        "Base catalog and spatial links differ"
    )

    require(
        set(central) == set(culture) == set(sources),
        "Central, culture and source memberships differ"
    )

    require(
        set(central) == {
            key
            for key, row in base.items()
            if row["central_route_status"] == "included"
        },
        "D8 central membership mismatch"
    )

    require(
        set(central) == {
            key
            for key, row in links.items()
            if row["a_central_route_status"] == "included"
        },
        "D10-B central membership mismatch"
    )

    require(
        set(candidates) <= set(central),
        "Candidate records outside central catalog"
    )

    require(
        set(candidates) == {
            key
            for key, row in culture.items()
            if row["extant_original_candidate"] is True
        },
        "D10-A candidate membership mismatch"
    )

    require(
        set(candidates) == {
            key
            for key in central
            if boolean(
                links[key]["extant_original_candidate"]
            )
        },
        "D10-B candidate membership mismatch"
    )

    print("\n[02] Catalog membership: PASS")


    # --------------------------------------------------------
    # 04.2 Normalize reference sites
    # --------------------------------------------------------

    sites = []

    for key, row in raw_sites.items():

        site = {
            "site_id": key,

            "name": row["name"],
            "standard_name": row["name"],

            "aliases": [
                value
                for value in row["aliases"].split("|")
                if value
            ],

            "zone": row["zone"],

            "parent_site_id": nullable(
                row["parent_site_id"]
            ),

            "site_type": row["site_type"],

            "lon": number(row["lon"]),
            "lat": number(row["lat"]),

            "coord_grade": row["coord_grade"],
            "coord_quality": row["coord_quality"],

            "coord_accuracy_m": number(
                row["coord_accuracy_m"]
            ),

            "proxy_point": boolean(
                row["proxy_point"]
            ),

            "coord_source": row["coord_source"],
            "coord_status": row["coord_status"],

            "map_eligible": boolean(
                row["map_eligible"]
            ),

            "elevation_m": number(
                row["elevation_m"]
            ),

            "reliable_for_elevation": boolean(
                row["reliable_for_elevation"]
            ),

            "elevation_source": row["elevation_source"],
            "vertical_datum": row["vertical_datum"],

            "raw_spatial": row,
        }

        lon = site["lon"]
        lat = site["lat"]

        require(
            (lon is None) == (lat is None),
            f"Partial coordinate: {key}"
        )

        if lon is not None:

            require(
                -180 <= lon <= 180
                and -90 <= lat <= 90,
                f"Invalid coordinate: {key}"
            )

        if site["reliable_for_elevation"]:

            require(
                site["elevation_m"] is not None,
                f"Missing reliable elevation: {key}"
            )

        sites.append(site)

    site_index = index(sites, "site_id")

    print("\n[03] Site normalization: PASS")
    print("Normalized sites:", len(sites))


    # --------------------------------------------------------
    # 04.3 Validate cultural themes
    # --------------------------------------------------------

    theme_keys = set()
    approved_themes = {}

    for row in themes:

        key = row["source_id"]

        require(
            key in central,
            f"Unknown theme source: {key}"
        )

        pair = (
            key,
            row["theme_id"]
        )

        require(
            pair not in theme_keys,
            f"Duplicate theme relation: {pair}"
        )

        theme_keys.add(pair)

        require(
            row["evidence_source_id"]
            == sources[key]["evidence_source_id"],
            f"Theme evidence mismatch: {key}"
        )

        require(
            nullable(row["inscription_id"])
            == nullable(base[key]["inscription_id"]),
            f"Theme identity mismatch: {key}"
        )

        if row["review_status"] == "approved":

            approved_themes.setdefault(
                key, []
            ).append(
                row["theme_id"]
            )

    print("\n[04] Theme relations: PASS")
    print("Theme relations:", len(themes))


    # --------------------------------------------------------
    # 04.4 Validate media registry
    # --------------------------------------------------------

    index(media, "media_id")

    normalized_media = []

    for row in media:

        key = row["source_id"]

        require(
            key in central,
            f"Unknown media source: {key}"
        )

        require(
            row["evidence_source_id"]
            == sources[key]["evidence_source_id"],
            f"Media evidence mismatch: {key}"
        )

        require(
            nullable(row["inscription_id"])
            == nullable(base[key]["inscription_id"]),
            f"Media identity mismatch: {key}"
        )

        normalized_media.append({
            **row,

            "inscription_id": nullable(
                row["inscription_id"]
            ),

            "path": nullable(
                row["path"]
            ),

            "public_allowed": boolean(
                row["public_allowed"]
            )
        })

    # D10 media references are internal.
    # Publication requires a separate rights audit.

    public_media = []

    print("\n[05] Media registry: PASS")
    print("Media references:", len(normalized_media))
    print("Public media:", len(public_media))


    # --------------------------------------------------------
    # 04.5 Merge cultural and spatial records
    # --------------------------------------------------------

    records = []
    date_changes = []

    for key, row in base.items():

        link = links[key]
        detail = culture.get(key)

        for field in (
            "inscription_id",
            "name",
            "dynasty",
            "object_type",
            "script",
            "content_type"
        ):

            require(
                nullable(row[field])
                == nullable(link[field]),
                f"A/B field mismatch: {key} {field}"
            )

        if detail is not None:

            for field in (
                "inscription_id",
                "name",
                "dynasty",
                "content_type"
            ):

                require(
                    nullable(row[field])
                    == nullable(detail[field]),
                    f"Culture field mismatch: {key} {field}"
                )

            require(
                detail["evidence_source_id"]
                == sources[key]["evidence_source_id"],
                f"Culture evidence mismatch: {key}"
            )

        site_id = nullable(
            link["site_id"]
        )

        require(
            site_id is None
            or site_id in site_index,
            f"Unknown site: {key} {site_id}"
        )

        date_d8 = row["date_raw"]

        date_current = (
            detail["date_raw"]
            if detail is not None
            else date_d8
        )

        if date_current != date_d8:

            date_changes.append({
                "source_id": key,
                "d8": date_d8,
                "d10": date_current
            })

        record = {

            # Identity

            "source_id": key,

            "inscription_id": nullable(
                row["inscription_id"]
            ),

            "name": row["name"],

            # Cultural attributes

            "dynasty": row["dynasty"],
            "script": row["script"],
            "object_type": row["object_type"],
            "content_type": row["content_type"],

            "study_region": row["study_region"],
            "scenic_spot": row["scenic_spot"],

            # Research scope

            "central_route_status":
                row["central_route_status"],

            "independent_object_status":
                row["independent_object_status"],

            "extant_original_candidate": boolean(
                row["extant_original_candidate"]
            ),

            "in_central_candidate_set":
                key in candidates,

            # Original evidence

            "source_url": row["source_url"],
            "raw_location": row["raw_location"],

            "original_location":
                row["original_location"],

            "current_location":
                row["current_location"],

            # Historical date

            "date_raw": date_current,
            "date_raw_d8": date_d8,

            "year_raw_d8": nullable(
                row["year"]
            ),

            "creation_year_raw_d8": nullable(
                row["creation_year"]
            ),

            "carving_year_raw_d8": nullable(
                row["carving_year"]
            ),

            "year_status_d8":
                row["year_status"],

            # Spatial association

            "site_id": site_id,

            "coord_grade":
                link["coord_grade"],

            "map_eligible": boolean(
                link["map_eligible"]
            ),

            "match_status":
                link["match_status"],

            "match_confidence":
                link["match_confidence"],

            "review_required": boolean(
                link["review_required"]
            ),

            "review_reason":
                link["review_reason"],

            # Cultural enrichment

            "has_culture":
                detail is not None,

            "themes": sorted(
                approved_themes.get(key, [])
            ),

            # B-side audit flags

            "b_stone_map_eligible": boolean(
                link["stone_map_eligible"]
            ),

            "b_reliable_elevation": boolean(
                link["reliable_elevation"]
            ),

            "spatial_revision_status":
                link["d10_revision_status"],

            "spatial_revision_reason":
                link["d10_revision_reason"],

            # Preserve original records

            "raw_catalog": row,
            "raw_spatial": link,
        }

        records.append(record)

    print("\n[06] Full dataset join: PASS")
    print("Unified records:", len(records))
    print("Date revisions:", len(date_changes))


    # --------------------------------------------------------
    # 04.6 Verify site GeoJSON
    # --------------------------------------------------------

    require(
        geojson["type"] == "FeatureCollection",
        "Invalid GeoJSON collection"
    )

    coordinate_features = index(
        [
            {
                "site_id": feature["properties"]["site_id"],
                "feature": feature
            }
            for feature in geojson["features"]
        ],
        "site_id"
    )

    require(
        set(coordinate_features) == {
            site["site_id"]
            for site in sites
            if site["lon"] is not None
            and site["lat"] is not None
        },
        "GeoJSON and site memberships differ"
    )

    for key, item in coordinate_features.items():

        geometry = item["feature"]["geometry"]
        site = site_index[key]

        require(
            geometry["type"] == "Point",
            f"Invalid geometry: {key}"
        )

        require(
            geometry["coordinates"]
            == [site["lon"], site["lat"]],
            f"GeoJSON coordinate mismatch: {key}"
        )

    print("\n[07] GeoJSON alignment: PASS")


    # --------------------------------------------------------
    # 04.7 Dynamic statistics
    # --------------------------------------------------------

    summary = {

        "full_records":
            len(records),

        "central_records":
            len(central),

        "extant_candidates":
            len(candidates),

        "sites":
            len(sites),

        "geographic_features":
            len(geojson["features"]),

        "culture_records":
            len(culture),

        "theme_relations":
            len(themes),

        "approved_theme_relations":
            sum(
                row["review_status"] == "approved"
                for row in themes
            ),

        "media_references":
            len(normalized_media),

        "public_media":
            len(public_media),

        "source_records":
            len(sources),

        "quality_records":
            len(quality),

        "nullable_permanent_ids":
            sum(
                row["inscription_id"] is None
                for row in records
            ),

        "scope_counts":
            dict(
                Counter(
                    row["central_route_status"]
                    for row in records
                )
            ),

        "date_changes":
            date_changes,
    }

    # Expected acceptance values for this frozen input version.
    # These are validation assertions, not business statistics.

    expected = {

        "full_records": 1214,
        "central_records": 913,
        "extant_candidates": 859,

        "sites": 116,
        "geographic_features": 111,

        "culture_records": 913,

        "theme_relations": 612,
        "approved_theme_relations": 0,

        "media_references": 1050,
        "public_media": 0,

        "source_records": 913,
        "quality_records": 1330,

        "nullable_permanent_ids": 99,
    }

    for key, value in expected.items():

        require(
            summary[key] == value,
            f"Unexpected {key}: "
            f"{summary[key]} != {value}"
        )

    require(
        len(date_changes) == 2,
        "Unexpected date revision count"
    )

    print("\n[08] Acceptance statistics: PASS")


    # --------------------------------------------------------
    # 04.8 Prepare output datasets
    # --------------------------------------------------------

    datasets = {

        "inscriptions.json":
            records,

        "sites.json":
            sites,

        "culture.json":
            list(culture.values()),

        "themes.json":
            themes,

        "media_manifest.json":
            normalized_media,

        "public_media.json":
            public_media,

        "sources.json":
            list(sources.values()),

        "extant_candidates.json":
            sorted(candidates),

        "location_quality.json":
            quality,

        "sites.geojson":
            geojson,

        "summary.json":
            summary,
    }

    manifest = {

        "version": VERSION,

        "contract_version":
            CONTRACT_VERSION,

        "status":
            "internal_pending_integration",

        "inputs":
            provenance,

        "files": [],
    }


    # --------------------------------------------------------
    # 04.9 Reproducible local output
    # --------------------------------------------------------

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with tempfile.TemporaryDirectory(
        dir=OUTPUT.parent
    ) as temporary:

        staging = Path(temporary)

        for name, data in datasets.items():

            path = staging / name

            write_json(
                path,
                data
            )

            manifest["files"].append({

                "path": name,

                "bytes":
                    path.stat().st_size,

                "sha256":
                    sha256(path)
            })

        write_json(
            staging / "manifest.json",
            manifest
        )

        OUTPUT.mkdir(
            exist_ok=True
        )

        # Refuse to overwrite a different existing dataset.

        for path in staging.iterdir():

            target = OUTPUT / path.name

            if target.exists():

                require(
                    target.read_bytes()
                    == path.read_bytes(),
                    f"Existing output differs: {target}"
                )

        for path in sorted(staging.iterdir()):

            target = OUTPUT / path.name

            if not target.exists():

                with target.open("xb") as f:

                    f.write(
                        path.read_bytes()
                    )

            print(
                "VERIFIED:",
                target.name,
                f"({target.stat().st_size:,} bytes)"
            )

    print("\n[09] Dataset output: PASS")

    print("\n========== DATASET SUMMARY ==========")

    print(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2
        )
    )

    print("\nOutput directory:", OUTPUT)

    print("\nD10 DATASET BUILD: PASS")


# ============================================================
# 05. PROGRAM ENTRY
# ============================================================

if __name__ == "__main__":

    build()