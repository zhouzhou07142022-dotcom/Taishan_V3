/**
 * Taishan Cultural Explorer V3
 * D10-C Step 10.8.1
 *
 * Exact-coordinate aggregation.
 *
 * Coordinate groups represent reference positions,
 * not surveyed individual inscription locations.
 *
 * No coordinate rounding, displacement or proximity merging.
 */

import {
  isValidPosition
} from './geometry.js';

import {
  isStoneMapEligible,
  hasReliableReferenceElevation
} from '../../../src/core/dataPolicy.js';


function compareText(a, b) {

  return a < b ? -1 : a > b ? 1 : 0;

}


function increment(counter, key) {

  counter.set(
    key,
    (counter.get(key) || 0) + 1
  );

}


function sortedCounts(counter) {

  return Object.fromEntries(

    [...counter.entries()].sort(

      ([a], [b]) => compareText(a, b)

    )

  );

}


function deepFreeze(value) {

  if (
    value &&
    typeof value === 'object' &&
    !Object.isFrozen(value)
  ) {

    for (const item of Object.values(value)) {

      deepFreeze(item);

    }

    Object.freeze(value);

  }

  return value;

}


export function coordinateGroupId(position) {

  if (!isValidPosition(position)) {

    throw new TypeError(
      'Invalid coordinate group position'
    );

  }

  const [lon, lat] = position;

  return `coord:${JSON.stringify([lon, lat])}`;

}


export function buildCoordinateGroups(records, getSite) {

  if (
    !Array.isArray(records) ||
    typeof getSite !== 'function'
  ) {

    throw new TypeError(
      'Invalid coordinate aggregation inputs'
    );

  }

  const seen = new Set();

  const grouped = new Map();

  for (const record of records) {

    const sourceId = record.source_id;

    if (
      typeof sourceId !== 'string' ||
      sourceId.trim() === '' ||
      seen.has(sourceId)
    ) {

      throw new TypeError(
        `Invalid or duplicate source identity: ${sourceId}`
      );

    }

    seen.add(sourceId);

    const site = getSite(record.site_id);

    if (
      !site ||
      site.site_id !== record.site_id ||
      !isValidPosition([site.lon, site.lat])
    ) {

      throw new Error(
        `Invalid reference site: ${sourceId}`
      );

    }

    if (!isStoneMapEligible(record, site)) {

      throw new Error(
        `Record is not map eligible: ${sourceId}`
      );

    }

    const coordinates = [
      site.lon,
      site.lat
    ];

    const groupId =
      coordinateGroupId(coordinates);

    if (!grouped.has(groupId)) {

      grouped.set(groupId, {

        group_id: groupId,

        coordinates,

        sites: new Map(),

        records: []

      });

    }

    const group = grouped.get(groupId);

    if (!group.sites.has(site.site_id)) {

      group.sites.set(site.site_id, {

        site_id: site.site_id,

        site_name:
          site.standard_name ||
          site.name ||
          site.site_id,

        site_coord_grade:
          site.coord_grade ?? null,

        records: []

      });

    }

    const recordSummary = {

      source_id: sourceId,

      inscription_id:
        record.inscription_id ?? null,

      site_id: site.site_id,

      coord_grade:
        record.coord_grade ?? null,

      reliable_elevation:
        hasReliableReferenceElevation(
          record,
          site
        ),

      review_required:
        record.review_required === true

    };

    group.records.push(recordSummary);

    group.sites.get(site.site_id)
      .records.push(recordSummary);

  }

  const result = [];

  for (const group of grouped.values()) {

    const records = [...group.records].sort(

      (a, b) => compareText(
        a.source_id,
        b.source_id
      )

    );

    const sites = [...group.sites.values()]
      .sort(

        (a, b) => compareText(
          a.site_id,
          b.site_id
        )

      )
      .map(site => ({

        site_id: site.site_id,

        site_name: site.site_name,

        site_coord_grade:
          site.site_coord_grade,

        record_count: site.records.length,

        records: [...site.records].sort(

          (a, b) => compareText(
            a.source_id,
            b.source_id
          )

        )

      }));

    const gradeCounts = new Map();

    for (const record of records) {

      increment(

        gradeCounts,

        record.coord_grade === null
          ? 'UNKNOWN'
          : String(record.coord_grade)

      );

    }

    result.push({

      group_id: group.group_id,

      coordinates: [...group.coordinates],

      coordinate_semantics: 'reference_site',

      site_count: sites.length,

      record_count: records.length,

      site_ids: sites.map(
        site => site.site_id
      ),

      source_ids: records.map(
        record => record.source_id
      ),

      sites,

      grade_counts:
        sortedCounts(gradeCounts),

      reliable_elevation_count:
        records.filter(
          record => record.reliable_elevation
        ).length,

      review_required_count:
        records.filter(
          record => record.review_required
        ).length

    });

  }

  result.sort(

    (a, b) => compareText(
      a.group_id,
      b.group_id
    )

  );

  return deepFreeze(result);

}


export function summarizeCoordinateGroups(groups) {

  return Object.freeze({

    records: groups.reduce(

      (sum, group) =>
        sum + group.record_count,

      0

    ),

    sites: groups.reduce(

      (sum, group) =>
        sum + group.site_count,

      0

    ),

    coordinateGroups: groups.length,

    reliableElevation: groups.reduce(

      (sum, group) =>
        sum + group.reliable_elevation_count,

      0

    ),

    reviewRequired: groups.reduce(

      (sum, group) =>
        sum + group.review_required_count,

      0

    )

  });

}


export function createCoordinateGroupIndex(groups) {

  const byGroup = new Map();

  const bySite = new Map();

  const bySource = new Map();

  for (const group of groups) {

    if (byGroup.has(group.group_id)) {

      throw new Error(
        `Duplicate coordinate group: ${group.group_id}`
      );

    }

    byGroup.set(
      group.group_id,
      group
    );

    for (const siteId of group.site_ids) {

      if (bySite.has(siteId)) {

        throw new Error(
          `Duplicate grouped site: ${siteId}`
        );

      }

      bySite.set(siteId, group);

    }

    for (const sourceId of group.source_ids) {

      if (bySource.has(sourceId)) {

        throw new Error(
          `Duplicate grouped record: ${sourceId}`
        );

      }

      bySource.set(sourceId, group);

    }

  }

  return Object.freeze({

    getGroup(id) {

      return byGroup.get(id) ?? null;

    },

    getGroupBySite(id) {

      return bySite.get(id) ?? null;

    },

    getGroupBySource(id) {

      return bySource.get(id) ?? null;

    }

  });

}


export function createAggregatedGeoJSON(groups) {

  return {

    type: 'FeatureCollection',

    features: groups.map(group => ({

      type: 'Feature',

      id: group.group_id,

      geometry: {

        type: 'Point',

        coordinates: [...group.coordinates]

      },

      properties: {

        group_id: group.group_id,

        site_count: group.site_count,

        record_count: group.record_count,

        reliable_elevation_count:
          group.reliable_elevation_count,

        review_required_count:
          group.review_required_count,

        coordinate_semantics:
          'reference_site'

      }

    }))

  };

}
