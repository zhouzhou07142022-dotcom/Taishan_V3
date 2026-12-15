/**
 * Taishan Cultural Explorer V3
 * D10-C Step 10.8.4
 *
 * Independent cross-validation of exact-coordinate
 * aggregation, spatial quality and visual encoding.
 */

import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';

import {
  createDataContext
} from '../src/data/dataContext.js';

import {
  hasReliableReferenceElevation
} from '../src/core/dataPolicy.js';

import {
  buildAggregatedLayerData,
  calculateSymbolRadius,
  createSymbolLegend,
  addAggregatedLayer
} from '../modules/visualization/map2d/aggregationLayer.js';

import {
  QUALITY_COLORS,
  REVIEW_STYLE
} from '../modules/visualization/map2d/quality.js';

const ROOT = new URL(
  '../local_resources/d10/runtime/',
  import.meta.url
);

async function makeContext() {

  return createDataContext({

    baseUrl: 'https://local.test/runtime/',

    fetchImpl: async url => {

      const name = url.split('/').at(-1);

      return new Response(

        await fs.readFile(
          new URL(name, ROOT)
        ),

        {

          headers: {
            'content-type': 'application/json'
          }

        }

      );

    }

  });

}

function changeScope(context, scope) {

  context.dispatch({

    type: 'SET_SCOPE',

    payload: scope

  });

}

function changeFilters(context, filters) {

  context.dispatch({

    type: 'SET_FILTERS',

    payload: filters

  });

}

/**
 * Independent grouping oracle.
 *
 * Uses actual eligible records and site coordinates,
 * without calling the aggregation module.
 */
function independentOracle(context) {

  const groups = new Map();

  const records = context.getMapRecords();

  for (const record of records) {

    const site = context.getSite(record.site_id);

    assert.ok(site);

    assert.ok(Number.isFinite(site.lon));
    assert.ok(Number.isFinite(site.lat));

    const key = JSON.stringify([
      site.lon,
      site.lat
    ]);

    if (!groups.has(key)) {

      groups.set(key, {

        sources: new Set(),

        sites: new Set(),

        grades: new Map(),

        review: 0,

        elevation: 0

      });

    }

    const group = groups.get(key);

    assert.ok(
      !group.sources.has(record.source_id)
    );

    group.sources.add(record.source_id);

    group.sites.add(record.site_id);

    const grade = record.coord_grade ?? 'UNKNOWN';

    group.grades.set(

      grade,

      (group.grades.get(grade) || 0) + 1

    );

    group.review += Number(
      record.review_required === true
    );

    group.elevation += Number(
      hasReliableReferenceElevation(record, site)
    );

  }

  return groups;

}

function verify(context) {

  const expected = independentOracle(context);

  const actual = buildAggregatedLayerData(context);

  const stats = context.getStatistics();

  assert.equal(

    actual.groups.length,

    expected.size

  );

  assert.equal(

    actual.geojson.features.length,

    expected.size

  );

  assert.equal(

    actual.summary.records,

    stats.stone_mapped

  );

  assert.equal(

    actual.summary.sites,

    stats.mapped_sites

  );

  assert.equal(

    actual.summary.coordinateGroups,

    stats.coordinate_groups

  );

  const allSources = new Set();

  const allSites = new Set();

  let reviewRecords = 0;
  let reviewGroups = 0;
  let reliableElevation = 0;

  for (const feature of actual.geojson.features) {

    const key = JSON.stringify(
      feature.geometry.coordinates
    );

    const oracle = expected.get(key);

    assert.ok(oracle);

    const group = actual.index.getGroup(
      feature.properties.group_id
    );

    assert.ok(group);

    assert.equal(feature.id, group.group_id);

    assert.equal(

      group.group_id,

      `coord:${key}`

    );

    assert.deepEqual(

      [...oracle.sources].sort(),

      [...group.source_ids].sort()

    );

    assert.deepEqual(

      [...oracle.sites].sort(),

      [...group.site_ids].sort()

    );

    assert.equal(

      feature.properties.record_count,

      oracle.sources.size

    );

    assert.equal(

      feature.properties.site_count,

      oracle.sites.size

    );

    assert.equal(

      group.review_required_count,

      oracle.review

    );

    assert.equal(

      group.reliable_elevation_count,

      oracle.elevation

    );

    assert.deepEqual(

      group.grade_counts,

      Object.fromEntries(oracle.grades)

    );

    assert.equal(

      feature.properties.has_review,

      oracle.review > 0

    );

    assert.equal(

      feature.properties.review_ratio,

      oracle.review / oracle.sources.size

    );

    assert.equal(

      feature.properties.reliable_elevation_ratio,

      oracle.elevation / oracle.sources.size

    );

    const normalizedGrades = new Set(

      [...oracle.grades.keys()].map(

        grade => ['A', 'B', 'C', 'D'].includes(grade)
          ? grade
          : 'UNKNOWN'

      )

    );

    const gradeClass = normalizedGrades.size > 1
      ? 'MIXED'
      : [...normalizedGrades][0] ?? 'UNKNOWN';

    assert.equal(

      feature.properties.quality_class,

      gradeClass

    );

    assert.ok(

      Object.hasOwn(
        QUALITY_COLORS,
        gradeClass
      )

    );

    assert.equal(

      feature.properties.coordinate_semantics,

      'reference_site'

    );

    for (const sourceId of group.source_ids) {

      assert.ok(!allSources.has(sourceId));

      allSources.add(sourceId);

      assert.equal(

        actual.index.getGroupBySource(sourceId),

        group

      );

    }

    for (const siteId of group.site_ids) {

      assert.ok(!allSites.has(siteId));

      allSites.add(siteId);

      assert.equal(

        actual.index.getGroupBySite(siteId),

        group

      );

    }

    reviewRecords += oracle.review;

    reviewGroups += Number(oracle.review > 0);

    reliableElevation += oracle.elevation;

  }

  assert.equal(allSources.size, stats.stone_mapped);

  assert.equal(allSites.size, stats.mapped_sites);

  assert.equal(

    actual.qualitySummary.reviewRecords,

    reviewRecords

  );

  assert.equal(

    actual.qualitySummary.reviewGroups,

    reviewGroups

  );

  assert.equal(

    actual.qualitySummary.reliableElevation,

    reliableElevation

  );

  assert.equal(

    reliableElevation,

    stats.reliable_elevation

  );

  return actual;

}

test('Quality integration 01 central independent oracle', async () => {

  const context = await makeContext();

  const result = verify(context);

  assert.equal(result.summary.records, 890);
  assert.equal(result.summary.sites, 63);
  assert.equal(result.groups.length, 46);

});

test('Quality integration 02 full independent oracle', async () => {

  const context = await makeContext();

  changeScope(context, 'full');

  const result = verify(context);

  assert.equal(result.summary.records, 1167);
  assert.equal(result.summary.sites, 103);
  assert.equal(result.groups.length, 70);

});

test('Quality integration 03 candidate independent oracle', async () => {

  const context = await makeContext();

  changeScope(context, 'extant_candidates');

  const result = verify(context);

  assert.equal(result.summary.records, 838);
  assert.equal(result.summary.sites, 62);
  assert.equal(result.groups.length, 45);

});

test('Quality integration 04 Qing independent oracle', async () => {

  const context = await makeContext();

  changeFilters(context, {

    periods: ['清']

  });

  const result = verify(context);

  assert.equal(result.summary.records, 293);
  assert.equal(result.summary.sites, 38);
  assert.equal(result.groups.length, 29);

});

test('Quality integration 05 reliable elevation subset', async () => {

  const context = await makeContext();

  changeFilters(context, {

    elevationRange: [500, 1000]

  });

  const result = verify(context);

  assert.equal(result.summary.records, 189);

  assert.equal(

    result.qualitySummary.reliableElevation,

    189

  );

});

test('Quality integration 06 actual Grade C coverage', async () => {

  const context = await makeContext();

  for (const scope of [

    'full',

    'central',

    'extant_candidates'

  ]) {

    changeScope(context, scope);

    const result = verify(context);

    assert.equal(

      result.qualitySummary.recordGrades.C,

      result.summary.records

    );

    assert.equal(

      result.qualitySummary.groupClasses.C,

      result.groups.length

    );

    assert.ok(

      result.geojson.features.every(

        feature =>
          feature.properties.quality_class === 'C'

      )

    );

  }

});

test('Quality integration 07 ineligible Grade D records stay off map', async () => {

  const context = await makeContext();

  changeScope(context, 'full');

  changeFilters(context, {

    coordGrades: ['D']

  });

  const result = verify(context);

  assert.ok(context.getFilteredRecords().length > 0);

  assert.equal(result.summary.records, 0);

  assert.equal(result.geojson.features.length, 0);

});

test('Quality integration 08 three-scope review conservation', async () => {

  const context = await makeContext();

  for (const [scope, groups, records, elevation] of [

    ['full', 22, 176, 882],

    ['central', 13, 123, 671],

    ['extant_candidates', 13, 117, 632]

  ]) {

    changeScope(context, scope);

    const result = verify(context);

    assert.equal(

      result.qualitySummary.reviewGroups,

      groups

    );

    assert.equal(

      result.qualitySummary.reviewRecords,

      records

    );

    assert.equal(

      result.qualitySummary.reliableElevation,

      elevation

    );

  }

});

test('Quality integration 09 actual top five quality details', async () => {

  const context = await makeContext();

  const result = verify(context);

  const top = [...result.groups]

    .sort((a, b) => b.record_count - a.record_count)

    .slice(0, 5)

    .map(group => [

      group.record_count,

      group.review_required_count,

      group.reliable_elevation_count

    ]);

  assert.deepEqual(top, [

    [123, 11, 32],

    [90, 8, 84],

    [79, 30, 52],

    [61, 0, 61],

    [51, 2, 51]

  ]);

});

test('Quality integration 10 independent radius and legend consistency', async () => {

  const context = await makeContext();

  const result = verify(context);

  for (const group of result.groups) {

    const expected = Math.min(

      26,

      Math.max(

        5,

        2.3 * Math.sqrt(group.record_count)

      )

    );

    assert.equal(

      calculateSymbolRadius(group.record_count),

      expected

    );

  }

  const css = await fs.readFile(

    new URL(
      '../src/explorer/explorer.css',
      import.meta.url
    ),

    'utf8'

  );

  for (const entry of createSymbolLegend()) {

    const pattern = new RegExp(

      '\\.map-size-symbol\\.symbol-' +

      entry.count +

      '\\s*\\{([^}]+)\\}'

    );

    const match = css.match(pattern);

    assert.ok(match);

    const width = match[1].match(

      /width:\s*([\d.]+)px/

    );

    const height = match[1].match(

      /height:\s*([\d.]+)px/

    );

    assert.ok(width);
    assert.ok(height);

    assert.ok(

      Math.abs(
        Number(width[1]) - entry.radius * 2
      ) < 0.0001

    );

    assert.ok(

      Math.abs(
        Number(height[1]) - entry.radius * 2
      ) < 0.0001

    );

  }

  for (const [grade, color] of Object.entries(QUALITY_COLORS)) {

    const pattern = new RegExp(

      '\\.map-quality-symbol\\.quality-' +

      grade +

      '\\s*\\{([^}]+)\\}'

    );

    const match = css.match(pattern);

    assert.ok(match);

    assert.ok(match[1].includes(color));

  }

});

test('Quality integration 11 layer visual channels are independent', async () => {

  const context = await makeContext();

  const result = verify(context);

  let layer = null;

  addAggregatedLayer({

    addSource() {},

    addLayer(value) {

      layer = value;

    }

  }, result.geojson);

  assert.ok(layer);

  assert.deepEqual(

    layer.paint['circle-radius'],

    [

      'min', 26,

      [

        'max', 5,

        [

          '*', 2.3,

          ['^', ['get', 'record_count'], 0.5]

        ]

      ]

    ]

  );

  assert.deepEqual(

    layer.paint['circle-color'],

    [

      'match',

      ['get', 'quality_class'],

      'A', QUALITY_COLORS.A,

      'B', QUALITY_COLORS.B,

      'C', QUALITY_COLORS.C,

      'D', QUALITY_COLORS.D,

      'MIXED', QUALITY_COLORS.MIXED,

      QUALITY_COLORS.UNKNOWN

    ]

  );

  assert.deepEqual(

    layer.paint['circle-stroke-color'],

    [

      'case',

      ['==', ['get', 'has_review'], true],

      REVIEW_STYLE.reviewColor,

      REVIEW_STYLE.normalColor

    ]

  );

  assert.deepEqual(

    layer.paint['circle-stroke-width'],

    [

      'case',

      ['==', ['get', 'has_review'], true],

      REVIEW_STYLE.reviewWidth,

      REVIEW_STYLE.normalWidth

    ]

  );

});

test('Quality integration 12 filter restoration and state isolation', async () => {

  const context = await makeContext();

  const original = verify(context);

  const before = JSON.stringify(

    context.getScopeRecords()

  );

  changeFilters(context, {

    periods: ['清']

  });

  verify(context);

  changeFilters(context, {

    search: 'NO_SUCH_RECORD_999999'

  });

  assert.equal(

    verify(context).groups.length,

    0

  );

  context.dispatch({

    type: 'RESET_FILTERS'

  });

  const restored = verify(context);

  assert.deepEqual(

    restored.geojson,

    original.geojson

  );

  assert.deepEqual(

    restored.qualitySummary,

    original.qualitySummary

  );

  assert.equal(

    JSON.stringify(context.getScopeRecords()),

    before

  );

  const record = context.getMapRecords()[0];

  context.dispatch({

    type: 'SELECT_SOURCE',

    payload: record.source_id

  });

  context.dispatch({

    type: 'SET_VIEW_MODE',

    payload: '3d'

  });

  assert.deepEqual(

    verify(context).geojson,

    original.geojson

  );

  assert.equal(

    context.getState().selectedSourceId,

    record.source_id

  );

});
