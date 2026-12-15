import test from 'node:test';

import assert from 'node:assert/strict';

import fs from 'node:fs/promises';

import {
  createDataContext
} from '../src/data/dataContext.js';

import {
  LAYER_IDS,
  buildThematicFeatures,
  summarizeThematicFeatures,
  spatialFilterSignature,
  addThematicLayer,
  updateThematicLayer,
  setReferenceVisibility
} from '../modules/visualization/map2d/layers.js';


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


function build(context) {

  return buildThematicFeatures(

    context.getMapRecords(),

    id => context.getSite(id)

  );

}


function verifyContext(context) {

  const records = context.getMapRecords();

  const features = build(context);

  const summary = summarizeThematicFeatures(
    features
  );

  const statistics = context.getStatistics();

  assert.equal(

    summary.records,

    statistics.stone_mapped

  );

  assert.equal(

    summary.sites,

    statistics.mapped_sites

  );

  assert.equal(

    summary.coordinateGroups,

    statistics.coordinate_groups

  );

  const expected = new Map();

  for (const record of records) {

    expected.set(

      record.site_id,

      (expected.get(record.site_id) || 0) + 1

    );

  }

  assert.equal(

    new Set(
      features.features.map(f => f.id)
    ).size,

    summary.sites

  );

  for (const feature of features.features) {

    const site = context.getSite(
      feature.properties.site_id
    );

    assert.deepEqual(

      feature.geometry.coordinates,

      [site.lon, site.lat]

    );

    assert.equal(

      feature.properties.record_count,

      expected.get(site.site_id)

    );

    assert.equal(

      feature.properties.coordinate_semantics,

      'reference_site'

    );

  }

  return summary;

}


const sampleSite = {

  site_id: 'G001',

  lon: 117.1,

  lat: 36.2

};


test('Layers 01 empty thematic dataset', () => {

  const data = buildThematicFeatures([], () => null);

  assert.equal(data.type, 'FeatureCollection');

  assert.deepEqual(data.features, []);

  assert.deepEqual(

    summarizeThematicFeatures(data),

    {

      records: 0,

      sites: 0,

      coordinateGroups: 0

    }

  );

});


test('Layers 02 repeated site grouped without record loss', () => {

  const data = buildThematicFeatures(

    [

      { source_id: 'A1', site_id: 'G001' },

      { source_id: 'A2', site_id: 'G001' }

    ],

    () => sampleSite

  );

  assert.deepEqual(

    summarizeThematicFeatures(data),

    {

      records: 2,

      sites: 1,

      coordinateGroups: 1

    }

  );

});


test('Layers 03 distinct sites at identical coordinates', () => {

  const sites = {

    G001: sampleSite,

    G002: {

      ...sampleSite,

      site_id: 'G002'

    }

  };

  const data = buildThematicFeatures(

    [

      { source_id: 'A1', site_id: 'G001' },

      { source_id: 'A2', site_id: 'G002' }

    ],

    id => sites[id]

  );

  assert.deepEqual(

    summarizeThematicFeatures(data),

    {

      records: 2,

      sites: 2,

      coordinateGroups: 1

    }

  );

});


test('Layers 04 duplicate source identities rejected', () => {

  assert.throws(

    () => buildThematicFeatures(

      [

        { source_id: 'A1', site_id: 'G001' },

        { source_id: 'A1', site_id: 'G001' }

      ],

      () => sampleSite

    ),

    TypeError

  );

});


test('Layers 05 missing reference site rejected', () => {

  assert.throws(

    () => buildThematicFeatures(

      [{ source_id: 'A1', site_id: 'G001' }],

      () => null

    )

  );

});


test('Layers 06 invalid coordinates rejected', () => {

  assert.throws(

    () => buildThematicFeatures(

      [{ source_id: 'A1', site_id: 'G001' }],

      () => ({

        ...sampleSite,

        lon: null

      })

    )

  );

});


test('Layers 07 original dataset preserved', () => {

  const record = Object.freeze({

    source_id: 'A1',

    site_id: 'G001'

  });

  const rows = Object.freeze([record]);

  const site = Object.freeze({

    ...sampleSite

  });

  const data = buildThematicFeatures(
    rows,
    () => site
  );

  data.features[0].geometry.coordinates[0] = 0;

  assert.equal(site.lon, 117.1);

  assert.equal(rows[0], record);

});


test('Layers 08 no synthetic coordinate displacement', () => {

  const site = {

    ...sampleSite,

    lon: 117.123456789,

    lat: 36.123456789

  };

  const data = buildThematicFeatures(

    [{ source_id: 'A1', site_id: 'G001' }],

    () => site

  );

  assert.deepEqual(

    data.features[0].geometry.coordinates,

    [site.lon, site.lat]

  );

});


test('Layers 09 scope and filter signature', () => {

  const state = {

    datasetScope: 'central',

    filters: { search: '' },

    selectedSourceId: null,

    viewMode: '2d'

  };

  const signature = spatialFilterSignature(state);

  assert.equal(

    spatialFilterSignature({

      ...state,

      selectedSourceId: 'A1',

      viewMode: '3d'

    }),

    signature

  );

  assert.notEqual(

    spatialFilterSignature({

      ...state,

      filters: { search: '观涛' }

    }),

    signature

  );

  assert.notEqual(

    spatialFilterSignature({

      ...state,

      datasetScope: 'full'

    }),

    signature

  );

});


test('Layers 10 thematic source and layer registration', () => {

  const sources = [];

  const layers = [];

  const map = {

    addSource(id, options) {

      sources.push({ id, options });

    },

    addLayer(options) {

      layers.push(options);

    }

  };

  const data = buildThematicFeatures([], () => null);

  addThematicLayer(map, data);

  assert.equal(sources.length, 1);

  assert.equal(layers.length, 1);

  assert.equal(

    sources[0].id,

    LAYER_IDS.thematicSource

  );

  assert.equal(sources[0].options.data, data);

  assert.equal(

    layers[0].source,

    LAYER_IDS.thematicSource

  );

  assert.equal(layers[0].type, 'circle');

});


test('Layers 11 source update without recreation', () => {

  const data = buildThematicFeatures([], () => null);

  let received = null;

  const map = {

    getSource(id) {

      assert.equal(
        id,
        LAYER_IDS.thematicSource
      );

      return {

        setData(value) {

          received = value;

        }

      };

    }

  };

  updateThematicLayer(map, data);

  assert.equal(received, data);

});


test('Layers 12 base layer visibility control', () => {

  const calls = [];

  const map = {

    setLayoutProperty(...args) {

      calls.push(args);

    }

  };

  setReferenceVisibility(map, false);

  setReferenceVisibility(map, true);

  assert.deepEqual(calls, [

    [
      LAYER_IDS.referenceLayer,
      'visibility',
      'none'
    ],

    [
      LAYER_IDS.referenceLayer,
      'visibility',
      'visible'
    ]

  ]);

});


test('Layers 13 central real data baseline', async () => {

  const context = await makeContext();

  assert.deepEqual(

    verifyContext(context),

    {

      records: 890,

      sites: 63,

      coordinateGroups: 46

    }

  );

});


test('Layers 14 full real data baseline', async () => {

  const context = await makeContext();

  context.dispatch({

    type: 'SET_SCOPE',

    payload: 'full'

  });

  assert.deepEqual(

    verifyContext(context),

    {

      records: 1167,

      sites: 103,

      coordinateGroups: 70

    }

  );

});


test('Layers 15 candidate real data baseline', async () => {

  const context = await makeContext();

  context.dispatch({

    type: 'SET_SCOPE',

    payload: 'extant_candidates'

  });

  assert.deepEqual(

    verifyContext(context),

    {

      records: 838,

      sites: 62,

      coordinateGroups: 45

    }

  );

});


test('Layers 16 Qing period spatial consistency', async () => {

  const context = await makeContext();

  context.dispatch({

    type: 'SET_FILTERS',

    payload: {

      periods: ['清']

    }

  });

  assert.equal(

    context.getFilteredRecords().length,

    298

  );

  const summary = verifyContext(context);

  assert.ok(summary.records > 0);

  assert.ok(summary.records <= 298);

  console.log('Qing spatial summary:', summary);

});


test('Layers 17 Ming and Qing spatial consistency', async () => {

  const context = await makeContext();

  context.dispatch({

    type: 'SET_FILTERS',

    payload: {

      periods: ['明', '清']

    }

  });

  assert.equal(

    context.getFilteredRecords().length,

    432

  );

  const summary = verifyContext(context);

  assert.ok(summary.records <= 432);

});


test('Layers 18 elevation filter spatial consistency', async () => {

  const context = await makeContext();

  context.dispatch({

    type: 'SET_FILTERS',

    payload: {

      elevationRange: [500, 1000]

    }

  });

  assert.equal(

    context.getFilteredRecords().length,

    189

  );

  const summary = verifyContext(context);

  assert.equal(summary.records, 189);

});


test('Layers 19 empty shared filter results', async () => {

  const context = await makeContext();

  context.dispatch({

    type: 'SET_FILTERS',

    payload: {

      search: 'NO_SUCH_RECORD_999999'

    }

  });

  assert.deepEqual(

    verifyContext(context),

    {

      records: 0,

      sites: 0,

      coordinateGroups: 0

    }

  );

});


test('Layers 20 reset restores thematic layer', async () => {

  const context = await makeContext();

  const initial = build(context);

  context.dispatch({

    type: 'SET_FILTERS',

    payload: {

      periods: ['明']

    }

  });

  assert.notDeepEqual(build(context), initial);

  context.dispatch({

    type: 'RESET_FILTERS'

  });

  assert.deepEqual(build(context), initial);

});


test('Layers 21 combined filter policy equivalence', async () => {

  const context = await makeContext();

  context.dispatch({

    type: 'SET_FILTERS',

    payload: {

      periods: ['清'],

      coordGrades: ['C']

    }

  });

  verifyContext(context);

  assert.ok(

    context.getMapRecords().every(row =>

      row.dynasty === '清' &&

      row.coord_grade === 'C'

    )

  );

});


test('Layers 22 view switch preserves spatial membership', async () => {

  const context = await makeContext();

  const initial = build(context);

  context.dispatch({

    type: 'SET_VIEW_MODE',

    payload: '3d'

  });

  assert.deepEqual(build(context), initial);

  context.dispatch({

    type: 'SET_VIEW_MODE',

    payload: '2d'

  });

  assert.deepEqual(build(context), initial);

});
