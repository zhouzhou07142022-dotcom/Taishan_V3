/**
 * D10-C Step 10.9.4
 * Shared selection conflict resolution.
 */

import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';

import {
  createDataContext
} from '../src/data/dataContext.js';

import {
  buildAggregatedLayerData
} from '../modules/visualization/map2d/aggregationLayer.js';

import {
  selectionSnapshot,
  sameSelection,
  createRenderGuard,
  memberPageForSource,
  clampMemberPage,
  reconcileInspection
} from '../modules/visualization/map2d/selectionSync.js';

function state(overrides = {}) {

  return {

    datasetScope: 'central',

    selectedSourceId: null,

    selectedSiteId: null,

    viewMode: '2d',

    ...overrides

  };

}

function sample() {

  const records = Array.from(

    { length: 84 },

    (_, i) => ({

      source_id: `record-${i + 1}`

    })

  );

  const group = {

    group_id: 'group-1',

    source_ids: records.map(
      record => record.source_id
    ),

    site_ids: ['G003'],

    sites: [{

      site_id: 'G003',

      records

    }]

  };

  const index = {

    getGroup(id) {

      return id === group.group_id
        ? group
        : null;

    },

    getGroupBySource(id) {

      return group.source_ids.includes(id)
        ? group
        : null;

    },

    getGroupBySite(id) {

      return group.site_ids.includes(id)
        ? group
        : null;

    }

  };

  return { records, group, index };

}

function decide(
  before,
  after,
  index,
  inspectedGroupId = 'group-1'
) {

  return reconcileInspection({

    previous: selectionSnapshot(before),

    state: after,

    index,

    inspectedGroupId

  });

}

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

  return {

    context,

    data: buildAggregatedLayerData(context)

  };

}

test('Selection sync 01 immutable identity snapshot', () => {

  const value = selectionSnapshot(state());

  assert.ok(Object.isFrozen(value));

  assert.deepEqual(value, {

    scope: 'central',

    sourceId: null,

    siteId: null

  });

});

test('Selection sync 02 view and filters are not identity changes', () => {

  const a = selectionSnapshot(state());

  const b = selectionSnapshot(state({

    viewMode: '3d',

    filters: { periods: ['清'] }

  }));

  assert.equal(sameSelection(a, b), true);

});

test('Selection sync 03 stale render guard rejected', () => {

  const guard = createRenderGuard();

  const first = guard.begin();

  assert.equal(first(), true);

  const second = guard.begin();

  assert.equal(first(), false);

  assert.equal(second(), true);

});

test('Selection sync 04 destruction invalidates current callback', () => {

  const guard = createRenderGuard();

  const current = guard.begin();

  guard.invalidate();

  assert.equal(current(), false);

  guard.invalidate();

  assert.equal(current(), false);

});

test('Selection sync 05 closed inspection stays closed', () => {

  const { index } = sample();

  const result = decide(

    state(),

    state({

      selectedSourceId: 'record-1',

      selectedSiteId: 'G003'

    }),

    index,

    null

  );

  assert.equal(result.action, 'keep');

});

test('Selection sync 06 explicit source selects correct member page', () => {

  const { index } = sample();

  const result = decide(

    state(),

    state({

      selectedSourceId: 'record-84',

      selectedSiteId: 'G003'

    }),

    index

  );

  assert.equal(result.action, 'follow');

  assert.equal(result.groupId, 'group-1');

  assert.equal(result.siteId, 'G003');

  assert.equal(result.page, 6);

});

test('Selection sync 07 site-only selection starts on first page', () => {

  const { index } = sample();

  const result = decide(

    state(),

    state({ selectedSiteId: 'G003' }),

    index

  );

  assert.equal(result.action, 'follow');

  assert.equal(result.page, 1);

});

test('Selection sync 08 unchanged selection preserves manual browsing', () => {

  const { index } = sample();

  const current = state({

    selectedSourceId: 'record-1',

    selectedSiteId: 'G003'

  });

  const result = decide(

    current,

    current,

    index

  );

  assert.equal(result.action, 'keep');

});

test('Selection sync 09 unknown source cannot use site fallback', () => {

  const { index } = sample();

  const result = decide(

    state(),

    state({

      selectedSourceId: 'UNKNOWN',

      selectedSiteId: 'G003'

    }),

    index

  );

  assert.equal(result.action, 'clear');

});

test('Selection sync 10 explicit shared clear closes inspection', () => {

  const { index } = sample();

  const result = decide(

    state({

      selectedSourceId: 'record-1',

      selectedSiteId: 'G003'

    }),

    state(),

    index

  );

  assert.equal(result.action, 'clear');

});

test('Selection sync 11 scope change invalidates inspection in either mode', () => {

  const { index } = sample();

  for (const viewMode of ['2d', '3d']) {

    const result = decide(

      state(),

      state({

        datasetScope: 'full',

        viewMode

      }),

      index

    );

    assert.equal(result.action, 'clear');

  }

});

test('Selection sync 12 3D mode defers local synchronization', () => {

  const { index } = sample();

  const result = decide(

    state(),

    state({

      viewMode: '3d',

      selectedSiteId: 'G003'

    }),

    index

  );

  assert.equal(result.action, 'defer');

});

test('Selection sync 13 disappearing group invalidates local inspection', () => {

  const result = decide(

    state(),

    state(),

    {

      getGroup: () => null

    }

  );

  assert.equal(result.action, 'clear');

});

test('Selection sync 14 page boundaries and filtered member count', () => {

  const { group } = sample();

  assert.equal(

    memberPageForSource(
      group, 'G003', 'record-15'
    ),

    1

  );

  assert.equal(

    memberPageForSource(
      group, 'G003', 'record-16'
    ),

    2

  );

  assert.equal(

    memberPageForSource(
      group, 'G003', 'UNKNOWN'
    ),

    1

  );

  assert.equal(

    clampMemberPage(group, 'G003', 100),

    6

  );

  assert.equal(

    clampMemberPage(group, 'G003', 0),

    1

  );

  const filtered = {

    ...group,

    sites: [{

      ...group.sites[0],

      records: group.sites[0].records.slice(0, 3)

    }]

  };

  assert.equal(

    clampMemberPage(filtered, 'G003', 6),

    1

  );

});

test('Selection sync 15 real cross-group directory selection', async () => {

  const { context, data } = await setup();

  const first = data.groups[0];

  const second = data.groups[1];

  const before = context.getState();

  context.dispatch({

    type: 'SELECT_SOURCE',

    payload: second.source_ids[0]

  });

  const after = context.getState();

  const result = decide(

    before,

    after,

    data.index,

    first.group_id

  );

  assert.equal(result.action, 'follow');

  assert.equal(

    result.groupId,

    second.group_id

  );

  assert.equal(

    result.siteId,

    after.selectedSiteId

  );

  assert.deepEqual(

    context.getState(),

    after

  );

});

test('Selection sync 16 real last-page source remains visible', async () => {

  const { context, data } = await setup();

  const group = data.index.getGroupBySite('G003');

  const site = group.sites.find(

    item => item.site_id === 'G003'

  );

  assert.equal(site.records.length, 84);

  const source = site.records.at(-1);

  const before = context.getState();

  context.dispatch({

    type: 'SELECT_SOURCE',

    payload: source.source_id

  });

  const result = decide(

    before,

    context.getState(),

    data.index,

    group.group_id

  );

  assert.equal(result.action, 'follow');

  assert.equal(result.siteId, 'G003');

  assert.equal(result.page, 6);

});

test('Selection sync 17 real filtered-out identity remains in shared state', async () => {

  const { context, data } = await setup();

  const record = context.getMapRecords()[0];

  const group = data.index.getGroupBySource(

    record.source_id

  );

  context.dispatch({

    type: 'SELECT_SOURCE',

    payload: record.source_id

  });

  const before = context.getState();

  context.dispatch({

    type: 'SET_FILTERS',

    payload: {

      search: 'NO_SUCH_RECORD_999999'

    }

  });

  const filtered = buildAggregatedLayerData(
    context
  );

  const after = context.getState();

  const result = decide(

    before,

    after,

    filtered.index,

    group.group_id

  );

  assert.equal(result.action, 'clear');

  assert.equal(

    context.getState().selectedSourceId,

    record.source_id

  );

  assert.deepEqual(

    context.getState(),

    after

  );

});

test('Selection sync 18 real unmapped record closes unrelated inspection', async () => {

  const { context, data } = await setup();

  const eligible = new Set(

    context.getMapRecords().map(
      record => record.source_id
    )

  );

  const record = context.getScopeRecords().find(

    row => !eligible.has(row.source_id)

  );

  assert.ok(record);

  const before = context.getState();

  context.dispatch({

    type: 'SELECT_SOURCE',

    payload: record.source_id

  });

  const after = context.getState();

  const result = decide(

    before,

    after,

    data.index,

    data.groups[0].group_id

  );

  assert.equal(result.action, 'clear');

  assert.equal(

    context.getState().selectedSourceId,

    record.source_id

  );

});

test('Selection sync 19 real deferred selection restored in 2D', async () => {

  const { context, data } = await setup();

  const initial = context.getState();

  const record = context.getMapRecords()[0];

  context.dispatch({

    type: 'SET_VIEW_MODE',

    payload: '3d'

  });

  context.dispatch({

    type: 'SELECT_SOURCE',

    payload: record.source_id

  });

  const inspection = data.groups[0].group_id;

  assert.equal(

    decide(

      initial,

      context.getState(),

      data.index,

      inspection

    ).action,

    'defer'

  );

  context.dispatch({

    type: 'SET_VIEW_MODE',

    payload: '2d'

  });

  const result = decide(

    initial,

    context.getState(),

    data.index,

    inspection

  );

  assert.equal(result.action, 'follow');

  assert.equal(

    result.groupId,

    data.index.getGroupBySource(
      record.source_id
    ).group_id

  );

});

test('Selection sync 20 real scope change preserves data and clears local state', async () => {

  const { context, data } = await setup();

  const record = context.getMapRecords()[0];

  context.dispatch({

    type: 'SELECT_SOURCE',

    payload: record.source_id

  });

  const before = context.getState();

  const original = JSON.stringify(data.geojson);

  context.dispatch({

    type: 'SET_SCOPE',

    payload: 'full'

  });

  const full = buildAggregatedLayerData(
    context
  );

  const after = context.getState();

  const result = decide(

    before,

    after,

    full.index,

    data.groups[0].group_id

  );

  assert.equal(result.action, 'clear');

  assert.equal(after.selectedSourceId, null);

  assert.equal(after.selectedSiteId, null);

  assert.equal(

    JSON.stringify(data.geojson),

    original

  );

  assert.deepEqual(

    context.getState(),

    after

  );

});
