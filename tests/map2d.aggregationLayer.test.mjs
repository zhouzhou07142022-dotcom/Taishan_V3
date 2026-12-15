/**
 * D10-C Step 10.8.2
 * Aggregate layer data and visual encoding.
 */

import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';

import {
  createDataContext
} from '../src/data/dataContext.js';

import {
  SYMBOL_ENCODING,
  calculateSymbolRadius,
  createRadiusExpression,
  buildAggregatedLayerData,
  addAggregatedLayer,
  updateAggregatedLayer,
  createSymbolLegend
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

function verify(context, records, sites, groups) {

  const data =
    buildAggregatedLayerData(context);

  assert.equal(
    data.summary.records,
    records
  );

  assert.equal(
    data.summary.sites,
    sites
  );

  assert.equal(
    data.summary.coordinateGroups,
    groups
  );

  assert.equal(
    data.geojson.features.length,
    groups
  );

  assert.equal(

    data.geojson.features.reduce(

      (sum, feature) =>
        sum + feature.properties.record_count,

      0

    ),

    records

  );

  assert.equal(

    data.geojson.features.reduce(

      (sum, feature) =>
        sum + feature.properties.site_count,

      0

    ),

    sites

  );

  return data;

}

test('Aggregate layer 01 immutable encoding metadata', () => {

  assert.ok(Object.isFrozen(SYMBOL_ENCODING));

});

test('Aggregate layer 02 minimum symbol radius', () => {

  assert.equal(calculateSymbolRadius(1), 5);

});

test('Aggregate layer 03 square root scaling', () => {

  assert.equal(

    calculateSymbolRadius(100),

    23

  );

  assert.ok(

    Math.abs(

      calculateSymbolRadius(30) -
      2.3 * Math.sqrt(30)

    ) < 1e-9

  );

});

test('Aggregate layer 04 maximum radius cap', () => {

  assert.equal(
    calculateSymbolRadius(10000),
    26
  );

});

test('Aggregate layer 05 monotonic symbol encoding', () => {

  let previous = 0;

  for (let n = 1; n <= 123; n++) {

    const current = calculateSymbolRadius(n);

    assert.ok(current >= previous);

    previous = current;

  }

});

test('Aggregate layer 06 invalid record counts', () => {

  for (const n of [

    0, -1, 1.5, NaN, Infinity, '10', null

  ]) {

    assert.throws(

      () => calculateSymbolRadius(n),

      TypeError

    );

  }

});

test('Aggregate layer 07 MapLibre expression structure', () => {

  assert.deepEqual(

    createRadiusExpression(),

    [

      'min', 26,

      [

        'max', 5,

        ['*', 2.3, ['^', ['get', 'record_count'], 0.5]]

      ]

    ]

  );

});

test('Aggregate layer 08 symbol legend consistency', () => {

  const legend = createSymbolLegend();

  assert.deepEqual(

    legend.map(item => item.count),

    [1, 10, 30, 60, 123]

  );

  for (const item of legend) {

    assert.equal(

      item.radius,

      calculateSymbolRadius(item.count)

    );

  }

});

test('Aggregate layer 09 source and layer registration', () => {

  const calls = [];

  const map = {

    addSource(id, source) {

      calls.push({ id, source });

    },

    addLayer(layer) {

      calls.push({ layer });

    }

  };

  const geojson = {

    type: 'FeatureCollection',

    features: []

  };

  addAggregatedLayer(map, geojson);

  assert.equal(calls.length, 2);

  assert.equal(
    calls[0].id,
    'thematic-sites'
  );

  assert.equal(
    calls[0].source.data,
    geojson
  );

  assert.equal(

    calls[1].layer.id,

    'thematic-site-points'

  );

  assert.equal(

    calls[1].layer.source,

    'thematic-sites'

  );

  assert.deepEqual(

    calls[1].layer.paint['circle-radius'],

    createRadiusExpression()

  );

  assert.deepEqual(

    calls[1].layer.layout['circle-sort-key'],

    ['*', -1, ['get', 'record_count']]

  );

});

test('Aggregate layer 10 updates existing GeoJSON source', () => {

  let received;

  const geojson = {

    type: 'FeatureCollection',

    features: []

  };

  const map = {

    getSource(id) {

      assert.equal(id, 'thematic-sites');

      return {

        setData(data) {

          received = data;

        }

      };

    }

  };

  updateAggregatedLayer(map, geojson);

  assert.equal(received, geojson);

});

test('Aggregate layer 11 missing source rejected', () => {

  assert.throws(

    () => updateAggregatedLayer(

      { getSource: () => null },

      {}

    ),

    /not initialized/

  );

});

test('Aggregate layer 12 central 46 features', async () => {

  const context = await makeContext();

  verify(context, 890, 63, 46);

});

test('Aggregate layer 13 full 70 features', async () => {

  const context = await makeContext();

  context.dispatch({

    type: 'SET_SCOPE',

    payload: 'full'

  });

  verify(context, 1167, 103, 70);

});

test('Aggregate layer 14 candidate 45 features', async () => {

  const context = await makeContext();

  context.dispatch({

    type: 'SET_SCOPE',

    payload: 'extant_candidates'

  });

  verify(context, 838, 62, 45);

});

test('Aggregate layer 15 Qing 29 features', async () => {

  const context = await makeContext();

  context.dispatch({

    type: 'SET_FILTERS',

    payload: {

      periods: ['清']

    }

  });

  verify(context, 293, 38, 29);

});

test('Aggregate layer 16 empty shared filter', async () => {

  const context = await makeContext();

  context.dispatch({

    type: 'SET_FILTERS',

    payload: {

      search: 'NO_SUCH_RECORD_999999'

    }

  });

  verify(context, 0, 0, 0);

});

test('Aggregate layer 17 true largest coordinate group', async () => {

  const context = await makeContext();

  const data =
    buildAggregatedLayerData(context);

  const largest = [...data.groups].sort(

    (a, b) =>
      b.record_count - a.record_count

  )[0];

  assert.equal(largest.record_count, 123);

  assert.equal(largest.site_count, 4);

  assert.deepEqual(

    largest.coordinates,

    [117.125082, 36.194706]

  );

  assert.deepEqual(

    largest.site_ids,

    ['G003', 'G004', 'G006', 'S001']

  );

  assert.equal(

    data.index.getGroup(largest.group_id),

    largest

  );

});

test('Aggregate layer 18 unique feature positions', async () => {

  const context = await makeContext();

  const data =
    buildAggregatedLayerData(context);

  const coordinates = data.geojson.features.map(

    feature => JSON.stringify(

      feature.geometry.coordinates

    )

  );

  assert.equal(

    new Set(coordinates).size,

    coordinates.length

  );

  assert.equal(coordinates.length, 46);

});

test('Aggregate layer 19 reverse index and geometry identity', async () => {

  const context = await makeContext();

  const data =
    buildAggregatedLayerData(context);

  for (const feature of data.geojson.features) {

    const group = data.index.getGroup(

      feature.properties.group_id

    );

    assert.ok(group);

    assert.deepEqual(

      feature.geometry.coordinates,

      group.coordinates

    );

    for (const siteId of group.site_ids) {

      assert.equal(

        data.index.getGroupBySite(siteId),

        group

      );

    }

    for (const sourceId of group.source_ids) {

      assert.equal(

        data.index.getGroupBySource(sourceId),

        group

      );

    }

    assert.equal(

      feature.properties.coordinate_semantics,

      'reference_site'

    );

  }

});

test('Aggregate layer 20 filter reset restores group identities', async () => {

  const context = await makeContext();

  const original =
    buildAggregatedLayerData(context);

  context.dispatch({

    type: 'SET_FILTERS',

    payload: {

      periods: ['清']

    }

  });

  const filtered =
    buildAggregatedLayerData(context);

  for (const group of filtered.groups) {

    assert.ok(

      original.index.getGroup(group.group_id)

    );

  }

  context.dispatch({

    type: 'RESET_FILTERS'

  });

  assert.deepEqual(

    buildAggregatedLayerData(context).geojson,

    original.geojson

  );

});
