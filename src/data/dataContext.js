/**
 * Taishan Cultural Explorer V3
 * D10-C Shared Data Context
 *
 * Connects the validated runtime dataset
 * to the existing D9 shared state store.
 */

import {
  createDatasetLoader
} from './datasetLoader.js';

import {
  createStore
} from '../state/store.js';

import {
  isInScope,
  isSpatiallyEligible,
  isStoneMapEligible,
  hasReliableReferenceElevation
} from '../core/dataPolicy.js';


function normalizeSearch(value) {

  return String(value ?? '')
    .normalize('NFKC')
    .trim()
    .toLowerCase();

}


function matchesChoice(value, choices) {

  return choices.length === 0 ||
    choices.includes(value);

}


function matchesFilters(record, site, filters) {

  const query = normalizeSearch(filters.search);

  if (query) {

    const searchable = [
      record.source_id,
      record.inscription_id,
      record.name,
      record.scenic_spot,
      site?.name,
      site?.standard_name,
      ...(site?.aliases ?? [])
    ]
      .map(normalizeSearch)
      .join(' ');

    if (!searchable.includes(query)) {

      return false;

    }

  }

  const dimensions = [
    [record.dynasty, filters.periods],
    [record.script, filters.scripts],
    [record.object_type, filters.objectTypes],
    [record.content_type, filters.contentTypes],
    [record.study_region, filters.regions],
    [record.coord_grade, filters.coordGrades]
  ];

  for (const [value, choices] of dimensions) {

    if (!matchesChoice(value, choices)) {

      return false;

    }

  }

  if (
    filters.themes.length > 0 &&
    !filters.themes.some(
      theme => record.themes.includes(theme)
    )
  ) {

    return false;

  }

  if (filters.elevationRange !== null) {

    if (!hasReliableReferenceElevation(record, site)) {

      return false;

    }

    const [min, max] = filters.elevationRange;

    if (
      site.elevation_m < min ||
      site.elevation_m > max
    ) {

      return false;

    }

  }

  return true;

}


function distinctValues(rows, field) {

  return [...new Set(
    rows.map(row => row[field]).filter(
      value =>
        typeof value === 'string' &&
        value.trim().length > 0
    )
  )].sort((a, b) => a.localeCompare(b, 'zh-CN'));

}


export async function createDataContext(options = {}) {

  const loader = createDatasetLoader(options);

  // State is created only after successful validation.

  const core = await loader.loadCore();

  const candidateIds = new Set(
    core.extantCandidateIds
  );

  const store = createStore({

    records: core.records,

    sites: core.sites

  });


  function getScopeRecords(
    scope = store.getState().datasetScope
  ) {

    return core.records.filter(record =>
      isInScope(record, scope, candidateIds)
    );

  }


  function getFilteredRecords() {

    const state = store.getState();

    return getScopeRecords(
      state.datasetScope
    ).filter(record =>

      matchesFilters(
        record,
        core.getSite(record.site_id),
        state.filters
      )

    );

  }


  function getMapRecords() {

    return getFilteredRecords().filter(record =>

      isStoneMapEligible(
        record,
        core.getSite(record.site_id)
      )

    );

  }


  function getReliableElevationRecords() {

    return getFilteredRecords().filter(record =>

      hasReliableReferenceElevation(
        record,
        core.getSite(record.site_id)
      )

    );

  }


  function getStatistics(
    rows = getFilteredRecords()
  ) {

    const spatial = rows.filter(record =>

      isSpatiallyEligible(
        record,
        core.getSite(record.site_id)
      )

    );

    const mapped = rows.filter(record =>

      isStoneMapEligible(
        record,
        core.getSite(record.site_id)
      )

    );

    const reliable = rows.filter(record =>

      hasReliableReferenceElevation(
        record,
        core.getSite(record.site_id)
      )

    );

    function countSites(items) {

      return new Set(
        items.map(record => record.site_id)
      ).size;

    }

    function countCoordinates(items) {

      return new Set(

        items.map(record => {

          const site = core.getSite(record.site_id);

          return JSON.stringify([
            site.lon,
            site.lat
          ]);

        })

      ).size;

    }

    return Object.freeze({

      catalog_records: rows.length,

      spatial_eligible: spatial.length,

      stone_mapped: mapped.length,

      stone_unmapped: rows.length - mapped.length,

      reliable_elevation: reliable.length,

      mapped_sites: countSites(mapped),

      coordinate_groups: countCoordinates(mapped),

      reliable_sites: countSites(reliable),

      reliable_coordinate_groups:
        countCoordinates(reliable),

      review_required: rows.filter(
        record => record.review_required === true
      ).length

    });

  }


  function getFilterOptions() {

    const rows = getScopeRecords();

    return {

      periods: distinctValues(rows, 'dynasty'),

      scripts: distinctValues(rows, 'script'),

      objectTypes: distinctValues(rows, 'object_type'),

      contentTypes: distinctValues(rows, 'content_type'),

      regions: distinctValues(rows, 'study_region'),

      coordGrades: distinctValues(rows, 'coord_grade'),

      themes: [...new Set(
        rows.flatMap(record => record.themes)
      )].sort()

    };

  }


  function getSelectedRecord() {

    return core.getRecord(
      store.getState().selectedSourceId
    );

  }


  function getSelectedSite() {

    return core.getSite(
      store.getState().selectedSiteId
    );

  }


  function getSiteRecords(siteId) {

    if (!core.getSite(siteId)) {

      return [];

    }

    return getFilteredRecords().filter(
      record => record.site_id === siteId
    );

  }


  async function getCulture(sourceId) {

    const record = core.getRecord(sourceId);

    if (!record?.has_culture) {

      return null;

    }

    const culture = await loader.loadCulture();

    return culture.getCulture(sourceId);

  }


  function getSnapshot() {

    return {

      state: store.getState(),

      statistics: getStatistics(),

      selectedRecord: getSelectedRecord(),

      selectedSite: getSelectedSite()

    };

  }


  function subscribe(listener) {

    if (typeof listener !== 'function') {

      throw new TypeError('Invalid context listener');

    }

    return store.subscribe(() => {

      listener(getSnapshot());

    });

  }


  return Object.freeze({

    manifest: core.manifest,

    getState: store.getState,

    dispatch: store.dispatch,

    subscribe,

    getSnapshot,

    getRecord: core.getRecord,

    getSite: core.getSite,

    isExtantCandidate: core.isExtantCandidate,

    getScopeRecords,

    getFilteredRecords,

    getMapRecords,

    getReliableElevationRecords,

    getStatistics,

    getFilterOptions,

    getSelectedRecord,

    getSelectedSite,

    getSiteRecords,

    getCulture,

    loadGeoJSON: loader.loadGeoJSON

  });

}
