/**
 * D10-C Step 10.8.3
 * Quality data conservation and visual encoding.
 */

import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';

import {
  createDataContext
} from '../src/data/dataContext.js';

import {
  QUALITY_COLORS,
  normalizeQualityGrade,
  classifyCoordinateQuality,
  describeGroupQuality,
  enrichQualityGeoJSON,
  summarizeSpatialQuality,
  createQualityColorExpression,
  createReviewColorExpression,
  createReviewWidthExpression,
  createQualityLegend
} from '../modules/visualization/map2d/quality.js';

import {
  buildAggregatedLayerData,
  addAggregatedLayer,
  createRadiusExpression
} from '../modules/visualization/map2d/aggregationLayer.js';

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

function sample(overrides = {}) {

  return {

    record_count: 10,

    grade_counts: { C: 10 },

    review_required_count: 2,

    reliable_elevation_count: 8,

    ...overrides

  };

}

function sum(values) {

  return Object.values(values).reduce(

    (total, n) => total + n,

    0

  );

}

function verify(context) {

  const data = buildAggregatedLayerData(context);

  const q = data.qualitySummary;

  assert.equal(q.records, data.summary.records);

  assert.equal(q.groups, data.groups.length);

  assert.equal(sum(q.recordGrades), q.records);

  assert.equal(sum(q.groupClasses), q.groups);

  assert.equal(

    q.reviewRecords,

    data.summary.reviewRequired

  );

  assert.equal(

    q.reliableElevation,

    data.summary.reliableElevation

  );

  assert.equal(

    q.reviewGroups,

    data.groups.filter(

      group => group.review_required_count > 0

    ).length

  );

  for (const feature of data.geojson.features) {

    const group = data.index.getGroup(

      feature.properties.group_id

    );

    const properties = feature.properties;

    const quality = describeGroupQuality(group);

    assert.deepEqual(

      feature.geometry.coordinates,

      group.coordinates

    );

    assert.equal(

      properties.record_count,

      group.record_count

    );

    assert.equal(

      properties.quality_class,

      quality.quality_class

    );

    assert.equal(

      properties.has_review,

      group.review_required_count > 0

    );

    assert.equal(

      properties.review_ratio,

      group.review_required_count /
        group.record_count

    );

    assert.ok(

      Object.hasOwn(

        QUALITY_COLORS,

        properties.quality_class

      )

    );

  }

  return data;

}

test('Quality 01 supported grade preservation', () => {

  for (const grade of ['A', 'B', 'C', 'D']) {

    assert.equal(
      normalizeQualityGrade(grade),
      grade
    );

  }

});

test('Quality 02 unknown grade handling', () => {

  for (const grade of [null, undefined, '', 'X', 3]) {

    assert.equal(
      normalizeQualityGrade(grade),
      'UNKNOWN'
    );

  }

});

test('Quality 03 homogeneous coordinate group', () => {

  for (const grade of ['A', 'B', 'C', 'D']) {

    assert.equal(

      classifyCoordinateQuality({ [grade]: 12 }),

      grade

    );

  }

});

test('Quality 04 mixed grade is not averaged', () => {

  assert.equal(

    classifyCoordinateQuality({ A: 1, C: 99 }),

    'MIXED'

  );

});

test('Quality 05 known and unknown mixed group', () => {

  assert.equal(

    classifyCoordinateQuality({ C: 9, UNKNOWN: 1 }),

    'MIXED'

  );

});

test('Quality 06 empty and unknown composition', () => {

  assert.equal(

    classifyCoordinateQuality({}),

    'UNKNOWN'

  );

  assert.equal(

    classifyCoordinateQuality({ X: 3, UNKNOWN: 2 }),

    'UNKNOWN'

  );

});

test('Quality 07 zero-count grade excluded', () => {

  assert.equal(

    classifyCoordinateQuality({ A: 0, C: 10 }),

    'C'

  );

});

test('Quality 08 invalid grade counts rejected', () => {

  for (const value of [-1, 1.5, NaN, Infinity, '10']) {

    assert.throws(

      () => classifyCoordinateQuality({ C: value }),

      TypeError

    );

  }

});

test('Quality 09 review presence and ratios', () => {

  const quality = describeGroupQuality(sample());

  assert.equal(quality.quality_class, 'C');

  assert.equal(quality.has_review, true);

  assert.equal(quality.review_ratio, 0.2);

  assert.equal(quality.reliable_elevation_ratio, 0.8);

});

test('Quality 10 zero review members', () => {

  const quality = describeGroupQuality(

    sample({ review_required_count: 0 })

  );

  assert.equal(quality.has_review, false);

  assert.equal(quality.review_ratio, 0);

});

test('Quality 11 invalid group totals rejected', () => {

  assert.throws(

    () => describeGroupQuality(

      sample({ review_required_count: 11 })

    ),

    TypeError

  );

  assert.throws(

    () => describeGroupQuality(

      sample({ grade_counts: { C: 9 } })

    ),

    /conservation/

  );

});

test('Quality 12 empty quality summary', () => {

  const result = summarizeSpatialQuality([]);

  assert.equal(result.groups, 0);

  assert.equal(result.records, 0);

  assert.equal(result.reviewGroups, 0);

  assert.equal(result.reviewRecords, 0);

  assert.equal(sum(result.recordGrades), 0);

  assert.equal(sum(result.groupClasses), 0);

});

test('Quality 13 distinct map quality expressions', () => {

  assert.equal(

    createQualityColorExpression()[0],

    'match'

  );

  assert.deepEqual(

    createReviewColorExpression(),

    [

      'case',

      ['==', ['get', 'has_review'], true],

      '#a34e38',

      '#fffdf7'

    ]

  );

  assert.deepEqual(

    createReviewWidthExpression(),

    [

      'case',

      ['==', ['get', 'has_review'], true],

      3,

      1.6

    ]

  );

});

test('Quality 14 legend color consistency', () => {

  const legend = createQualityLegend();

  assert.equal(legend.length, 6);

  for (const item of legend) {

    assert.equal(

      item.color,

      QUALITY_COLORS[item.key]

    );

  }

});

test('Quality 15 layer encoding preserves symbol radius', () => {

  let layer;

  const map = {

    addSource() {},

    addLayer(value) {

      layer = value;

    }

  };

  addAggregatedLayer(map, {

    type: 'FeatureCollection',

    features: []

  });

  assert.deepEqual(

    layer.paint['circle-radius'],

    createRadiusExpression()

  );

  assert.deepEqual(

    layer.paint['circle-color'],

    createQualityColorExpression()

  );

  assert.deepEqual(

    layer.paint['circle-stroke-color'],

    createReviewColorExpression()

  );

  assert.deepEqual(

    layer.paint['circle-stroke-width'],

    createReviewWidthExpression()

  );

});

test('Quality 16 central real data conservation', async () => {

  const context = await makeContext();

  const data = verify(context);

  assert.equal(data.qualitySummary.records, 890);

  assert.equal(data.qualitySummary.groups, 46);

  assert.equal(data.qualitySummary.reviewRecords, 123);

  assert.equal(data.qualitySummary.reliableElevation, 671);

});

test('Quality 17 full real data conservation', async () => {

  const context = await makeContext();

  context.dispatch({

    type: 'SET_SCOPE',

    payload: 'full'

  });

  const data = verify(context);

  assert.equal(data.qualitySummary.records, 1167);

  assert.equal(data.qualitySummary.groups, 70);

  assert.equal(data.qualitySummary.reviewRecords, 176);

  assert.equal(data.qualitySummary.reliableElevation, 882);

});

test('Quality 18 candidate real data conservation', async () => {

  const context = await makeContext();

  context.dispatch({

    type: 'SET_SCOPE',

    payload: 'extant_candidates'

  });

  const data = verify(context);

  assert.equal(data.qualitySummary.records, 838);

  assert.equal(data.qualitySummary.groups, 45);

  assert.equal(data.qualitySummary.reviewRecords, 117);

  assert.equal(data.qualitySummary.reliableElevation, 632);

});

test('Quality 19 Qing shared filter', async () => {

  const context = await makeContext();

  context.dispatch({

    type: 'SET_FILTERS',

    payload: {

      periods: ['清']

    }

  });

  const data = verify(context);

  assert.equal(data.qualitySummary.records, 293);

  assert.equal(data.qualitySummary.groups, 29);

});

test('Quality 20 empty shared filter', async () => {

  const context = await makeContext();

  context.dispatch({

    type: 'SET_FILTERS',

    payload: {

      search: 'NO_SUCH_RECORD_999999'

    }

  });

  const data = verify(context);

  assert.equal(data.qualitySummary.records, 0);

  assert.equal(data.geojson.features.length, 0);

});

test('Quality 21 top five groups preserve Grade C', async () => {

  const context = await makeContext();

  const data = verify(context);

  const groups = [...data.groups].sort(

    (a, b) => b.record_count - a.record_count

  ).slice(0, 5);

  assert.deepEqual(

    groups.map(group => group.record_count),

    [123, 90, 79, 61, 51]

  );

  for (const group of groups) {

    assert.equal(

      describeGroupQuality(group).quality_class,

      'C'

    );

  }

});

test('Quality 22 projection preserves input geometry', async () => {

  const context = await makeContext();

  const data = verify(context);

  const original = JSON.stringify(data.geojson);

  const projected = enrichQualityGeoJSON(

    data.geojson,

    data.index

  );

  projected.features[0].geometry.coordinates[0] = 0;

  assert.equal(

    JSON.stringify(data.geojson),

    original

  );

  assert.throws(

    () => enrichQualityGeoJSON(

      data.geojson,

      { getGroup: () => null }

    ),

    /Missing coordinate group/

  );

});

test('Quality 23 filter reset restores quality composition', async () => {

  const context = await makeContext();

  const original = verify(context);

  context.dispatch({

    type: 'SET_FILTERS',

    payload: {

      periods: ['清']

    }

  });

  verify(context);

  context.dispatch({

    type: 'RESET_FILTERS'

  });

  assert.deepEqual(

    verify(context).qualitySummary,

    original.qualitySummary

  );

});

test('Quality 24 immutable quality statistics', async () => {

  const context = await makeContext();

  const data = verify(context);

  assert.ok(Object.isFrozen(QUALITY_COLORS));

  assert.ok(Object.isFrozen(data.qualitySummary));

  assert.ok(

    Object.isFrozen(data.qualitySummary.groupClasses)

  );

  assert.ok(

    Object.isFrozen(data.qualitySummary.recordGrades)

  );

});
