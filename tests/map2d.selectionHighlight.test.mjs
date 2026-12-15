/**
 * D10-C Step 10.9.3
 * Reverse selection and camera/highlight logic.
 */

import test from 'node:test';

import assert from 'node:assert/strict';

import fs from 'node:fs/promises';

import {
  createDataContext
} from '../src/data/dataContext.js';

import {
  buildAggregatedLayerData,
  createRadiusExpression
} from '../modules/visualization/map2d/aggregationLayer.js';

import {
  HIGHLIGHT_LAYER_ID,
  createHighlightFilter,
  createHighlightLayer,
  resolveSelectionGroup,
  createSelectionHighlighter,
  selectionNotice
} from '../modules/visualization/map2d/selectionHighlight.js';

async function setup() {

  const context = await createDataContext({

    baseUrl: 'https://local.test/runtime/',

    fetchImpl: async url => new Response(

      await fs.readFile(new URL(

        '../local_resources/d10/runtime/' +
        url.split('/').at(-1),

        import.meta.url

      )),

      {
        headers: {
          'content-type': 'application/json'
        }
      }

    )

  });

  let data = buildAggregatedLayerData(context);

  const layers = [];

  const filters = [];

  const movements = [];

  const map = {

    addLayer(layer) {

      layers.push(layer);

    },

    setFilter(id, filter) {

      filters.push({ id, filter });

    },

    jumpTo(options) {

      movements.push(options);

    }

  };

  const controller = createSelectionHighlighter(map);

  return {

    context,

    layers,

    filters,

    movements,

    controller,

    get data() {

      return data;

    },

    refresh() {

      data = buildAggregatedLayerData(context);

    },

    sync() {

      return controller.sync(

        context.getState(),

        data.index

      );

    },

    selectSource(id) {

      context.dispatch({

        type: 'SELECT_SOURCE',

        payload: id

      });

      return this.sync();

    },

    selectSite(id) {

      context.dispatch({

        type: 'SELECT_SITE',

        payload: id

      });

      return this.sync();

    }

  };

}

test('Highlight 01 dedicated layer identity', () => {

  const layer = createHighlightLayer();

  assert.equal(
    layer.id,
    'selected-coordinate-group'
  );

  assert.equal(
    layer.source,
    'thematic-sites'
  );

  assert.equal(layer.type, 'circle');

});

test('Highlight 02 empty filter matches no group', () => {

  assert.deepEqual(

    createHighlightFilter(),

    ['==', ['get', 'group_id'], '']

  );

});

test('Highlight 03 exact group identity filter', () => {

  const id = 'coord:[117.125082,36.194706]';

  assert.deepEqual(

    createHighlightFilter(id),

    ['==', ['get', 'group_id'], id]

  );

});

test('Highlight 04 independent outer ring encoding', () => {

  const layer = createHighlightLayer();

  assert.deepEqual(

    layer.paint['circle-radius'],

    ['+', createRadiusExpression(), 6]

  );

  assert.equal(layer.paint['circle-opacity'], 0);

  assert.equal(
    layer.paint['circle-stroke-color'],
    '#315746'
  );

  assert.equal(
    layer.paint['circle-stroke-width'],
    2.5
  );

  assert.equal(

    layer.paint['circle-stroke-opacity'],

    1

  );

});

test('Highlight 05 invalid map adapter rejected', () => {

  assert.throws(

    () => createSelectionHighlighter({}),

    TypeError

  );

});

test('Highlight 06 initial empty selection', async () => {

  const env = await setup();

  assert.equal(env.layers.length, 1);

  assert.equal(env.sync(), null);

  assert.equal(env.movements.length, 0);

  assert.equal(

    env.controller.getSelectedGroupId(),

    null

  );

});

test('Highlight 07 real record reverse lookup', async () => {

  const env = await setup();

  const record = env.context.getMapRecords()[0];

  const expected = env.data.index.getGroupBySource(
    record.source_id
  );

  const actual = env.selectSource(record.source_id);

  assert.equal(actual, expected);

  assert.equal(

    env.controller.getSelectedGroupId(),

    expected.group_id

  );

});

test('Highlight 08 real site reverse lookup', async () => {

  const env = await setup();

  const actual = env.selectSite('G003');

  assert.deepEqual(

    actual.coordinates,

    [117.125082, 36.194706]

  );

  assert.equal(actual.record_count, 123);

});

test('Highlight 09 largest group from all four sites', async () => {

  const env = await setup();

  for (const id of [

    'G003', 'G004', 'G006', 'S001'

  ]) {

    const group = env.selectSite(id);

    assert.equal(group.record_count, 123);

    assert.equal(

      group.group_id,

      'coord:[117.125082,36.194706]'

    );

  }

  assert.equal(env.movements.length, 1);

});

test('Highlight 10 camera preserves zoom and orientation', async () => {

  const env = await setup();

  env.selectSite('G003');

  assert.deepEqual(

    env.movements,

    [{

      center: [117.125082, 36.194706]

    }]

  );

});

test('Highlight 11 same-group record switches do not move camera', async () => {

  const env = await setup();

  const group = env.data.index.getGroupBySite('G003');

  const records = group.source_ids.slice(0, 3);

  for (const id of records) {

    env.selectSource(id);

  }

  assert.equal(env.movements.length, 1);

  assert.equal(env.filters.length, 1);

});

test('Highlight 12 distinct group moves camera once', async () => {

  const env = await setup();

  const first = env.data.groups[0];

  const second = env.data.groups[1];

  env.selectSource(first.source_ids[0]);

  env.selectSource(second.source_ids[0]);

  assert.equal(env.movements.length, 2);

  assert.deepEqual(

    env.movements[1].center,

    second.coordinates

  );

});

test('Highlight 13 unmapped record cannot fall back to site', async () => {

  const env = await setup();

  const mapped = new Set(

    env.context.getMapRecords().map(
      row => row.source_id
    )

  );

  const record = env.context.getScopeRecords().find(

    row => !mapped.has(row.source_id)

  );

  assert.ok(record);

  assert.equal(

    env.selectSource(record.source_id),

    null

  );

  assert.equal(env.movements.length, 0);

  assert.equal(

    env.context.getState().selectedSourceId,

    record.source_id

  );

});

test('Highlight 14 source identity takes priority', async () => {

  const env = await setup();

  const result = resolveSelectionGroup({

    selectedSourceId: 'UNKNOWN',

    selectedSiteId: 'G003'

  }, env.data.index);

  assert.equal(result, null);

});

test('Highlight 15 filtered-out selection clears highlight', async () => {

  const env = await setup();

  const record = env.context.getMapRecords()[0];

  env.selectSource(record.source_id);

  env.context.dispatch({

    type: 'SET_FILTERS',

    payload: {

      search: 'NO_SUCH_RECORD_999999'

    }

  });

  env.refresh();

  assert.equal(env.sync(), null);

  assert.equal(

    env.controller.getSelectedGroupId(),

    null

  );

  assert.deepEqual(

    env.filters.at(-1).filter,

    createHighlightFilter()

  );

  assert.equal(

    env.context.getState().selectedSourceId,

    record.source_id

  );

});

test('Highlight 16 filter reset restores valid selection', async () => {

  const env = await setup();

  const record = env.context.getMapRecords()[0];

  const original = env.selectSource(record.source_id);

  env.context.dispatch({

    type: 'SET_FILTERS',

    payload: {

      search: 'NO_SUCH_RECORD_999999'

    }

  });

  env.refresh();

  env.sync();

  env.context.dispatch({

    type: 'RESET_FILTERS'

  });

  env.refresh();

  const restored = env.sync();

  assert.equal(

    restored.group_id,

    original.group_id

  );

});

test('Highlight 17 null permanent identity remains selectable', async () => {

  const env = await setup();

  env.context.dispatch({

    type: 'SET_SCOPE',

    payload: 'full'

  });

  env.refresh();

  const record = env.context.getMapRecords().find(

    row => row.inscription_id === null

  );

  assert.ok(record);

  const group = env.selectSource(record.source_id);

  assert.ok(group);

  assert.equal(

    env.context.getState().selectedInscriptionId,

    null

  );

});

test('Highlight 18 explicit clear removes highlight', async () => {

  const env = await setup();

  env.selectSite('G003');

  env.controller.clear();

  assert.equal(

    env.controller.getSelectedGroupId(),

    null

  );

  assert.deepEqual(

    env.filters.at(-1).filter,

    createHighlightFilter()

  );

});

test('Highlight 19 scope change clears shared selection', async () => {

  const env = await setup();

  env.selectSite('G003');

  env.context.dispatch({

    type: 'SET_SCOPE',

    payload: 'full'

  });

  env.refresh();

  assert.equal(env.sync(), null);

  assert.equal(

    env.controller.getSelectedGroupId(),

    null

  );

});

test('Highlight 20 3D mode defers camera movement', async () => {

  const env = await setup();

  env.context.dispatch({

    type: 'SET_VIEW_MODE',

    payload: '3d'

  });

  env.selectSite('G003');

  assert.equal(env.movements.length, 0);

  env.context.dispatch({

    type: 'SET_VIEW_MODE',

    payload: '2d'

  });

  env.sync();

  assert.equal(env.movements.length, 1);

});

test('Highlight 21 mode switching preserves selected viewport', async () => {

  const env = await setup();

  env.selectSite('G003');

  env.context.dispatch({

    type: 'SET_VIEW_MODE',

    payload: '3d'

  });

  env.sync();

  env.context.dispatch({

    type: 'SET_VIEW_MODE',

    payload: '2d'

  });

  env.sync();

  assert.equal(env.movements.length, 1);

});

test('Highlight 22 disposal prevents subsequent map operations', async () => {

  const env = await setup();

  env.selectSite('G003');

  env.controller.dispose();

  env.controller.dispose();

  const before = env.movements.length;

  env.selectSource(

    env.data.groups[0].source_ids[0]

  );

  assert.equal(env.movements.length, before);

  assert.equal(

    env.controller.getSelectedGroupId(),

    null

  );

});

test('Highlight 23 no mutation of data or shared filters', async () => {

  const env = await setup();

  const before = JSON.stringify(env.data.geojson);

  const state = env.context.getState();

  env.selectSite('G003');

  assert.equal(

    JSON.stringify(env.data.geojson),

    before

  );

  assert.deepEqual(

    env.context.getState().filters,

    state.filters

  );

  assert.equal(

    env.context.getState().datasetScope,

    state.datasetScope

  );

});

test('Highlight 24 meaningful selection notice', () => {

  assert.equal(selectionNotice({}, null), '');

  assert.ok(

    selectionNotice({

      selectedSourceId: 'source-id'

    }, null).includes('文化档案仍然保留')

  );

  assert.ok(

    selectionNotice({

      selectedSiteId: 'G003'

    }, {}).includes('非碑刻单体实测位置')

  );

});
