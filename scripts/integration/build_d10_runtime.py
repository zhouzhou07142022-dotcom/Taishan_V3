#!/usr/bin/env python3
"""Taishan V3 D10-C: local runtime dataset projection."""

import hashlib
import json
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCAL = ROOT / "local_resources/d10"

SOURCE = LOCAL / "normalized"
OUTPUT = LOCAL / "runtime"

VERSION = "C_D10_runtime_v1.0"

RECORD_FIELDS = (
    "source_id",
    "inscription_id",
    "name",
    "dynasty",
    "script",
    "object_type",
    "content_type",
    "study_region",
    "scenic_spot",
    "central_route_status",
    "independent_object_status",
    "extant_original_candidate",
    "in_central_candidate_set",
    "site_id",
    "coord_grade",
    "map_eligible",
    "match_status",
    "review_required",
    "review_reason",
    "date_raw",
    "has_culture",
    "themes",
)

SITE_FIELDS = (
    "site_id",
    "name",
    "standard_name",
    "aliases",
    "zone",
    "site_type",
    "parent_site_id",
    "lon",
    "lat",
    "coord_grade",
    "coord_quality",
    "coord_accuracy_m",
    "proxy_point",
    "coord_source",
    "coord_status",
    "map_eligible",
    "elevation_m",
    "reliable_for_elevation",
    "elevation_source",
    "vertical_datum",
)

CULTURE_FIELDS = (
    "source_id",
    "inscription_id",
    "original_text",
    "transcription",
    "interpretation",
    "historical_background",
    "review_status",
    "evidence_source_id",
    "date_conflict_d8",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    return json.loads(
        path.read_text(encoding="utf-8")
    )


def sha256(path):
    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def project(row, fields):
    missing = [
        field for field in fields
        if field not in row
    ]

    require(
        not missing,
        f"Missing runtime fields: {missing}"
    )

    return {
        field: row[field]
        for field in fields
    }


def build():
    manifest = read_json(
        SOURCE / "manifest.json"
    )

    audit = read_json(
        LOCAL / "audit/C_D10_normalized_audit.json"
    )

    require(
        manifest["version"] == "C_D10_dataset_v1.0",
        "Unexpected normalized dataset version"
    )

    require(
        audit["status"] == "technical_validation_passed",
        "Normalized dataset has not passed audit"
    )

    require(
        audit["dataset_manifest_sha256"]
        == sha256(SOURCE / "manifest.json"),
        "Normalized manifest changed after audit"
    )

    require(
        audit["data_policy_sha256"]
        == sha256(ROOT / "src/core/dataPolicy.js"),
        "Data policy changed after audit"
    )

    for item in manifest["files"]:
        path = SOURCE / item["path"]

        require(
            path.stat().st_size == item["bytes"],
            f"Invalid input size: {path}"
        )

        require(
            sha256(path) == item["sha256"],
            f"Invalid input hash: {path}"
        )

    print("Normalized dataset integrity: PASS")

    records = [
        project(row, RECORD_FIELDS)
        for row in read_json(
            SOURCE / "inscriptions.json"
        )
    ]

    sites = [
        project(row, SITE_FIELDS)
        for row in read_json(
            SOURCE / "sites.json"
        )
    ]

    culture = [
        project(row, CULTURE_FIELDS)
        for row in read_json(
            SOURCE / "culture.json"
        )
    ]

    candidates = read_json(
        SOURCE / "extant_candidates.json"
    )

    require(len(records) == 1214, "Record count mismatch")
    require(len(sites) == 116, "Site count mismatch")
    require(len(culture) == 913, "Culture count mismatch")
    require(len(candidates) == 859, "Candidate count mismatch")

    record_ids = {
        row["source_id"] for row in records
    }

    site_ids = {
        row["site_id"] for row in sites
    }

    central_ids = {
        row["source_id"]
        for row in records
        if row["central_route_status"] == "included"
    }

    culture_ids = {
        row["source_id"] for row in culture
    }

    require(len(record_ids) == len(records), "Duplicate record")
    require(len(site_ids) == len(sites), "Duplicate site")

    require(
        culture_ids == central_ids,
        "Culture membership mismatch"
    )

    require(
        set(candidates) == {
            row["source_id"]
            for row in records
            if row["in_central_candidate_set"]
        },
        "Candidate membership mismatch"
    )

    for row in records:
        require(
            row["site_id"] is None
            or row["site_id"] in site_ids,
            f"Unknown reference site: {row['source_id']}"
        )

        require(
            row["themes"] == [],
            "Unexpected unapproved theme export"
        )

    public_media = read_json(
        SOURCE / "public_media.json"
    )

    require(
        public_media == [],
        "Public media policy needs review"
    )

    # Rebuild map features from the approved field projection,
    # rather than exporting all original feature properties.

    features = []

    for site in sites:
        lon = site["lon"]
        lat = site["lat"]

        require(
            (lon is None) == (lat is None),
            f"Partial coordinate: {site['site_id']}"
        )

        if lon is None:
            continue

        features.append({
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [lon, lat]
            },
            "properties": {
                "site_id": site["site_id"],
                "name": site["standard_name"],
                "coord_grade": site["coord_grade"],
                "proxy_point": site["proxy_point"],
                "elevation_m": site["elevation_m"],
                "reliable_for_elevation":
                    site["reliable_for_elevation"],
            }
        })

    require(len(features) == 111, "Feature count mismatch")

    datasets = {
        "inscriptions.json": records,
        "sites.json": sites,
        "culture.json": culture,
        "extant_candidates.json": candidates,
        "sites.geojson": {
            "type": "FeatureCollection",
            "features": features
        }
    }

    runtime_manifest = {
        "version": VERSION,
        "source_version": manifest["version"],
        "source_manifest_sha256":
            sha256(SOURCE / "manifest.json"),
        "status": "local_preview_only",
        "public_release_approved": False,
        "coordinate_semantics": "reference_site",
        "elevation_semantics": "reference_DSM",
        "vertical_datum": "EGM2008",
        "counts": {
            "records": len(records),
            "central": len(central_ids),
            "candidates": len(candidates),
            "sites": len(sites),
            "culture": len(culture),
            "geographic_features": len(features),
            "public_media": 0
        },
        "files": []
    }

    def write_json(path, data):
        path.write_text(
            json.dumps(
                data,
                ensure_ascii=False,
                separators=(",", ":"),
                allow_nan=False
            ) + "\n",
            encoding="utf-8"
        )

    with tempfile.TemporaryDirectory(
        dir=LOCAL
    ) as temporary:

        staging = Path(temporary)

        for name, data in datasets.items():
            path = staging / name
            write_json(path, data)

            runtime_manifest["files"].append({
                "path": name,
                "bytes": path.stat().st_size,
                "sha256": sha256(path)
            })

        write_json(
            staging / "manifest.json",
            runtime_manifest
        )

        OUTPUT.mkdir(exist_ok=True)

        expected_names = {
            path.name for path in staging.iterdir()
        }

        unexpected = {
            path.name for path in OUTPUT.iterdir()
        } - expected_names

        require(
            not unexpected,
            f"Unexpected runtime files: {unexpected}"
        )

        for path in staging.iterdir():
            target = OUTPUT / path.name

            if target.exists():
                require(
                    target.read_bytes() == path.read_bytes(),
                    f"Existing output differs: {target}"
                )

        for path in sorted(staging.iterdir()):
            target = OUTPUT / path.name

            if not target.exists():
                with target.open("xb") as f:
                    f.write(path.read_bytes())

            print(
                "VERIFIED:",
                target.name,
                target.stat().st_size,
                "bytes"
            )

    original_bytes = sum(
        path.stat().st_size
        for path in SOURCE.iterdir()
        if path.is_file()
    )

    runtime_bytes = sum(
        path.stat().st_size
        for path in OUTPUT.iterdir()
        if path.is_file()
    )

    reduction = (
        1 - runtime_bytes / original_bytes
    ) * 100

    print("\n========== RUNTIME SUMMARY ==========")

    print(json.dumps(
        runtime_manifest["counts"],
        ensure_ascii=False,
        indent=2
    ))

    print("Normalized bytes:", original_bytes)
    print("Runtime bytes:", runtime_bytes)
    print(f"Size reduction: {reduction:.2f}%")

    print("Publication status: LOCAL PREVIEW ONLY")
    print("D10 RUNTIME BUILD: PASS")


if __name__ == "__main__":
    build()
