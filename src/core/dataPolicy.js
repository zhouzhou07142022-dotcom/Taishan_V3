// Taishan V3 — proposed D9 data policy.
// Status: pending ABC review.

export const DATA_CONTRACT_VERSION = '1.0.0-draft';

export const DATASET_SCOPES = Object.freeze({
  FULL: 'full',
  CENTRAL: 'central',
  EXTANT_CANDIDATES: 'extant_candidates',
});

export function isInScope(
  record,
  scope = DATASET_SCOPES.CENTRAL,
  candidateIds = new Set()
) {
  if (!record?.source_id) return false;

  switch (scope) {
    case DATASET_SCOPES.FULL:
      return true;

    case DATASET_SCOPES.CENTRAL:
      return record.central_route_status === 'included';

    case DATASET_SCOPES.EXTANT_CANDIDATES:
      return candidateIds.has(record.source_id);

    default:
      return false;
  }
}

export function hasValidCoordinates(site) {
  return (
    Number.isFinite(site?.lon) &&
    Number.isFinite(site?.lat) &&
    site.lon >= -180 &&
    site.lon <= 180 &&
    site.lat >= -90 &&
    site.lat <= 90
  );
}

export function isSpatiallyEligible(record, site) {
  return (
    record?.map_eligible === true &&
    Boolean(record?.site_id) &&
    record.site_id === site?.site_id &&
    hasValidCoordinates(site)
  );
}

export function isStoneMapEligible(record, site) {
  return (
    isSpatiallyEligible(record, site) &&
    record.object_type !== '非石质对象'
  );
}

export function hasReliableReferenceElevation(
  record,
  site
) {
  return (
    isStoneMapEligible(record, site) &&
    site.reliable_for_elevation === true &&
    Number.isFinite(site.elevation_m)
  );
}
