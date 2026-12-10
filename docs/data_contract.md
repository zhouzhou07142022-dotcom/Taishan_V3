# 石刻千年·泰山印记 V3
# 统一数据接口契约

- Contract version: 1.0.0-draft
- Project: Taishan_V3
- Stage: D9
- Owner: C
- Status: Pending ABC review
- Source baseline: D8 A/B delivery packages

## 1. Purpose

本契约统一文化数据、空间数据、前端可视化及跨模块
交互的数据结构和业务口径。

原始D8文件不得被前端模块直接改写。
生产数据通过统一适配层转换为V3运行时数据。

## 2. Dataset baseline

| Dataset | Count |
|---|---:|
| Full official catalog | 1214 |
| Central route catalog | 913 |
| Central extant original candidates | 859 |
| Permanent TS identities | 1115 |
| Full catalog without TS identity | 99 |
| Central catalog without TS identity | 49 |
| A/B spatial links | 1214 |
| Gazetteer sites | 116 |
| Original GeoJSON features | 105 |
| Central spatially eligible records | 883 |
| Central spatially reliable elevation records | 664 |
| Proposed stone-themed mapped records | 882 |
| Proposed stone-themed reliable elevation records | 663 |
| Central mapped sites before non-stone exclusion | 61 |
| Central coordinate groups before exclusion | 44 |
| Central reliable elevation sites before exclusion | 40 |

The stone-themed policy excludes the non-stone object
TSGW_322517_A2384 from map and elevation display.

This policy reproduces the historical 882/663 counts.
Its historical provenance and final adoption require ABC review.

These counts describe catalog records, not independently
verified surviving physical inscriptions.

## 3. Identity model

### 3.1 source_id

- Type: string
- Required: yes
- Unique: yes
- Primary key for catalog records
- Cross-table key between A catalog and B location links
- Used by catalog selection, filtering and record details
- Never regenerate or modify the original value

### 3.2 inscription_id

- Type: string or null
- Required field: yes
- Nullable: yes
- Represents permanent TS object identity
- Empty source values become null at runtime
- Do not generate fake TS identifiers
- Not a universal catalog primary key

### 3.3 site_id

- Type: string or null
- Foreign key to the site gazetteer
- Nullable when the location is unresolved
- Multiple catalog records may reference one site
- Site coordinates are reference locations,
  not measured coordinates of individual inscriptions

## 4. Source tables

### A: Cultural catalog

| Source file | Role |
|---|---|
| official_inscriptions_clean.csv | Authoritative catalog |
| central_route_inscriptions.csv | Central scope reference |
| central_route_extant_candidates.csv | Provisional original candidates |
| permanent_id_registry.csv | Permanent object identities |
| aliases.csv | Alias lookup |
| data_dictionary.csv | Field definitions |
| source_inventory.csv | Source inventory |
| field_evidence_D8.csv | Field evidence |
| date_conflicts.csv | Date conflicts |
| object_relations.csv | Object relations |

### B: Spatial data

| Source file | Role |
|---|---|
| expanded_location_links.csv | Catalog-location relation |
| gazetteer.csv | Site reference coordinates |
| site_elevation_expanded.csv | Reference elevation |
| expanded_map_data.geojson | Existing site aggregation |
| site_summary.csv | Existing site summary |
| location_review.csv | Location review evidence |
| spatial_quality_report.json | Quality metadata |

## 5. Runtime catalog record

| Field | Type | Source |
|---|---|---|
| source_id | string | A.source_id |
| inscription_id | string/null | A.inscription_id |
| name | string | A.name |
| dynasty | string | A.dynasty |
| year | integer/null | A.year |
| creation_year | integer/null | A.creation_year |
| carving_year | integer/null | A.carving_year |
| year_status | string/null | A.year_status |
| object_type | string | A.object_type |
| script | string | A.script |
| content_type | string | A.content_type |
| study_region | string/null | A.study_region |
| central_route_status | string | A.central_route_status |
| independent_object_status | string | A.independent_object_status |
| extant_original_candidate | boolean/null | A.extant_original_candidate |
| source_url | string/null | A.source_url |
| description | string/null | A.description |
| verification_status | string/null | A.verification_status |
| duplicate_status | string/null | A.duplicate_status |
| site_id | string/null | B.site_id |
| coord_grade | string/null | B.coord_grade |
| coord_available | boolean | B.coord_available |
| map_eligible | boolean | B.map_eligible |
| match_status | string/null | B.match_status |
| match_basis | string/null | B.match_basis |
| review_required | boolean/null | B.review_required |
| review_reason | string/null | B.review_reason |

The original 60-field catalog remains available for
provenance and detailed record inspection.

A fields are authoritative for cultural attributes.
B fields are authoritative for spatial attributes.

## 6. Runtime site record

| Field | Type | Source |
|---|---|---|
| site_id | string | gazetteer.site_id |
| standard_name | string | gazetteer.standard_name |
| zone | string/null | gazetteer.zone |
| parent_site_id | string/null | gazetteer.parent_site_id |
| lon | number/null | gazetteer.lon |
| lat | number/null | gazetteer.lat |
| coord_quality | string/null | gazetteer.coord_quality |
| coord_accuracy_m | number/null | gazetteer.coord_accuracy_m |
| proxy_point | boolean/null | gazetteer.proxy_point |
| coord_source | string/null | gazetteer.coord_source |
| elevation_m | number/null | elevation.elevation_m |
| reliable_for_elevation | boolean | elevation.reliable_for_elevation |
| elevation_source | string/null | elevation.elevation_source |
| vertical_datum | string/null | elevation.vertical_datum |

Coordinates use WGS84 longitude/latitude in degrees.
GeoJSON coordinate order: [longitude, latitude].
Elevation unit: metre.

Do not assume an unknown vertical datum.
Preserve the actual source datum.

## 7. Missing values and normalization

- CSV source encoding: UTF-8 BOM.
- Runtime JSON encoding: UTF-8.
- Missing optional identifiers and numbers: null.
- Unknown categorical values such as 未详 remain 未详.
- Do not convert blank values into numeric zero.
- Invalid numbers are rejected or logged.
- Preserve date conflicts and year_status.
- Do not infer years from titles or invent missing evidence.
- Normalize only documented boolean representations.
- Missing map eligibility must not imply eligibility.

## 8. Dataset scopes

### full

All 1214 catalog records.

### central

central_route_status equals included.

Expected historical baseline: 913 catalog records.

### extant_candidates

Membership in central_route_extant_candidates.csv.

Expected historical baseline: 859 records.

Candidate status is provisional, not final physical verification.

## 9. Map eligibility

Spatially eligible:

1. B.map_eligible is true.
2. A valid B.site_id exists in the gazetteer.
3. Referenced site coordinates are finite and valid.
4. Do not bypass the original spatial quality decision.

Proposed stone-themed map eligibility:

1. Record belongs to the selected scope.
2. Record is spatially eligible.
3. object_type is not 非石质对象.
4. Other object identity states remain visible with
   explicit status labels rather than silently removed.

Default central scope is expected to reproduce 882.

Do not interpret this filter as proof that all displayed
objects are verified original stone inscriptions.

The original B map_eligible value must not be overwritten.

## 10. Reference elevation

A record qualifies for the proposed stone-themed
reference elevation statistics only when:

- It qualifies for stone-themed map display.
- Its referenced site has reliable_for_elevation = true.
- Its referenced elevation_m is a finite number.

Expected central reference count: 663.

Elevation is assigned at the site reference level.
It is not measured object height, rock-face elevation
or the precise elevation of each individual inscription.

## 11. GeoJSON and aggregation

The original D8 GeoJSON contains site-level associations.

There are 892 central records in its linked_source_ids,
including 9 non-map-eligible multi-candidate records.

Therefore:

- Do not use linked_source_ids count as display count.
- Do not use linked_included as the current filtered count.
- Recalculate displayed record lists from runtime eligibility.
- Preserve original aggregation as provenance metadata.
- Cluster identical reference coordinates without claiming
  independent object coordinates.
- Group counts use unique source_id values.

The C and D grade distinction must remain visible in
quality-aware interactions.

## 12. Cultural module contract

A owns cultural data and evidence.

Proposed supplemental outputs:

- Cultural archive records.
- Theme and interest tags.
- Timeline data.
- Comparison records.
- Supporting texts and evidence references.

All catalog-level supplemental records must provide source_id.

inscription_id may also be provided for verified
permanent-object-level content.

Every editorial or interpreted attribute should preserve
its evidence source and verification status.

No invented transcription, attribution or historical fact.

Supplemental schemas and tag vocabularies require A review.

## 13. Spatial module contract

B owns geographic data, elevation and terrain evidence.

Spatial components consume:

- source_id
- site_id
- longitude and latitude
- coordinate quality and accuracy
- spatial eligibility
- reference elevation and reliability
- source and processing metadata

Terrain resources must be registered through a resource
manifest before integration.

2D and 3D views consume the same catalog selection state.

B must confirm coordinate systems, vertical datum,
terrain source and the limits of each derived analysis.

## 14. Shared interaction state

C owns global shared state.

Proposed shared fields:

- datasetScope
- selectedSourceId
- selectedInscriptionId
- selectedSiteId
- filters
- viewMode

selectedSourceId is the primary catalog selection key.

selectedInscriptionId is nullable and must be derived
from the selected catalog record when available.

selectedSiteId may represent a site-level selection
without a selected individual catalog record.

Modules must not maintain conflicting global selection states.

A/B modules emit intent; C coordinates state updates.

The detailed event and component contract is defined
separately in docs/component_contract.md.

## 15. Data ownership

A: catalog, cultural content and historical evidence.
B: spatial association, geographic resources and quality.
C: adapters, shared state, filtering and integration.

No member independently changes cross-module keys
or shared business rules without review.

## 16. Acceptance checks

- Catalog source_id is unique and nonempty.
- Spatial source_id is unique and nonempty.
- A and B source_id sets are identical.
- Nonempty TS identities resolve to the registry.
- Nullable TS identities remain valid.
- All nonempty site foreign keys resolve.
- Central scope reproduces 913.
- Original spatial eligibility reproduces 883.
- Original reliable elevation association reproduces 664.
- Proposed stone-themed eligibility reproduces 882.
- Proposed stone-themed reliable elevation reproduces 663.
- Historical site and coordinate counts are rechecked
  after applying the proposed stone-themed filter.
- Original delivery packages remain unmodified.

## 17. Review status

This is a proposed D9 interface baseline.

A review: pending.
B review: pending.
C integration review: pending.

The contract is frozen only after ABC confirmation
and reviewed integration into main.

## D9 shared-state clarification

Canonical dynasty filter: periods.
Legacy input alias: dynasties.
elevationRange is null or [min,max] in metres.

Implementation:
- src/state/store.js
- src/core/events.js
- docs/component_contract.md

Status: Pending ABC review.
