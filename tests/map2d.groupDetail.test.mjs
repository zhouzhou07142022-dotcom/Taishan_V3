/**
 * D10-C Step 10.9.1
 * Coordinate group inspection and click handling.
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
  createGroupDetailModel,
  createGroupInspector,
  resolveGroupClick,
  bindGroupClicks,
  renderGroupDetail
} from '../modules/visualization/map2d/groupDetail.js';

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

function largest(data) {

  return [...data.groups].sort(

    (a, b) => b.record_count - a.record_count

  )[0];

}

function eventFor(group) {

  return {

    features: [

      {

        properties: {

          group_id: group.group_id

        }

      }

    ]

  };

}

function makeNode(tagName) {

  const listeners = new Map();

  return {

    tagName,

    className: '',

    textContent: '',

    children: [],

    attributes: {},

    hidden: false,

    append(...nodes) {

      this.children.push(...nodes);

    },

    replaceChildren(...nodes) {

      this.children = [...nodes];

    },

    setAttribute(key, value) {

      this.attributes[key] = String(value);

    },

    addEventListener(name, handler) {

      listeners.set(name, handler);

    },

    click() {

      listeners.get('click')?.();

    }

  };

}

function flatten(node) {

  return [

    node,

    ...node.children.flatMap(flatten)

  ];

}

test('Group detail 01 empty model', () => {

  assert.equal(
    createGroupDetailModel(null),
    null
  );

});

test('Group detail 02 real largest group', async () => {

  const context = await makeContext();

  const data = buildAggregatedLayerData(context);

  const model = createGroupDetailModel(
    largest(data)
  );

  assert.equal(model.records, 123);

  assert.equal(model.sites, 4);

  assert.equal(model.qualityClass, 'C');

  assert.equal(model.reviewRecords, 11);

  assert.equal(model.reliableElevation, 32);

  assert.deepEqual(

    model.coordinates,

    [117.125082, 36.194706]

  );

  assert.deepEqual(

    model.siteDetails.map(site => site.siteId),

    ['G003', 'G004', 'G006', 'S001']

  );

});

test('Group detail 03 every group preserves counts', async () => {

  const context = await makeContext();

  for (const scope of [

    'full',

    'central',

    'extant_candidates'

  ]) {

    context.dispatch({

      type: 'SET_SCOPE',

      payload: scope

    });

    const data = buildAggregatedLayerData(context);

    for (const group of data.groups) {

      const model = createGroupDetailModel(group);

      assert.equal(

        model.siteDetails.length,

        group.site_count

      );

      assert.equal(

        model.siteDetails.reduce(

          (sum, site) => sum + site.records,

          0

        ),

        group.record_count

      );

      assert.equal(

        model.reviewRecords,

        group.review_required_count

      );

      for (const site of model.siteDetails) {

        assert.ok(context.getSite(site.siteId));

        assert.ok(site.name);

      }

    }

  }

});

test('Group detail 04 model immutability', async () => {

  const context = await makeContext();

  const data = buildAggregatedLayerData(context);

  const model = createGroupDetailModel(
    largest(data)
  );

  assert.ok(Object.isFrozen(model));

  assert.ok(Object.isFrozen(model.coordinates));

  assert.ok(Object.isFrozen(model.siteDetails));

  assert.ok(Object.isFrozen(model.siteDetails[0]));

});

test('Group detail 05 initial selection is empty', () => {

  const inspector = createGroupInspector();

  assert.equal(
    inspector.getSelectedGroupId(),
    null
  );

  assert.equal(
    inspector.getModel(),
    null
  );

});

test('Group detail 06 valid group selection', async () => {

  const context = await makeContext();

  const data = buildAggregatedLayerData(context);

  const group = largest(data);

  const inspector = createGroupInspector();

  const model = inspector.select(
    group.group_id,
    data.index
  );

  assert.equal(
    model.groupId,
    group.group_id
  );

  assert.equal(
    inspector.getSelectedGroupId(),
    group.group_id
  );

});

test('Group detail 07 unknown identity rejected', async () => {

  const context = await makeContext();

  const data = buildAggregatedLayerData(context);

  const inspector = createGroupInspector();

  assert.equal(

    inspector.select(
      'UNKNOWN_GROUP',
      data.index
    ),

    null

  );

});

test('Group detail 08 explicit clear', async () => {

  const context = await makeContext();

  const data = buildAggregatedLayerData(context);

  const inspector = createGroupInspector();

  inspector.select(

    largest(data).group_id,

    data.index

  );

  inspector.clear();

  assert.equal(
    inspector.getSelectedGroupId(),
    null
  );

  assert.equal(
    inspector.getModel(),
    null
  );

});

test('Group detail 09 filter synchronization', async () => {

  const context = await makeContext();

  const original = buildAggregatedLayerData(context);

  const group = largest(original);

  const inspector = createGroupInspector();

  inspector.select(
    group.group_id,
    original.index
  );

  const member = context.getMapRecords().find(

    row => group.source_ids.includes(row.source_id)

  );

  context.dispatch({

    type: 'SET_FILTERS',

    payload: {

      search: member.source_id

    }

  });

  const filtered = buildAggregatedLayerData(context);

  const model = inspector.sync(filtered.index);

  assert.ok(model);

  assert.equal(model.groupId, group.group_id);

  assert.equal(model.records, 1);

  assert.equal(model.sites, 1);

});

test('Group detail 10 disappearing group clears selection', async () => {

  const context = await makeContext();

  const data = buildAggregatedLayerData(context);

  const inspector = createGroupInspector();

  inspector.select(

    largest(data).group_id,

    data.index

  );

  context.dispatch({

    type: 'SET_FILTERS',

    payload: {

      search: 'NO_SUCH_RECORD_999999'

    }

  });

  const filtered = buildAggregatedLayerData(context);

  assert.equal(

    inspector.sync(filtered.index),

    null

  );

  assert.equal(

    inspector.getSelectedGroupId(),

    null

  );

});

test('Group detail 11 shared selection is not modified', async () => {

  const context = await makeContext();

  const data = buildAggregatedLayerData(context);

  const record = context.getMapRecords()[0];

  context.dispatch({

    type: 'SELECT_SOURCE',

    payload: record.source_id

  });

  const before = context.getState();

  const inspector = createGroupInspector();

  inspector.select(

    largest(data).group_id,

    data.index

  );

  inspector.clear();

  assert.deepEqual(

    context.getState(),

    before

  );

});

test('Group detail 12 valid map feature click', async () => {

  const context = await makeContext();

  const data = buildAggregatedLayerData(context);

  const group = largest(data);

  assert.equal(

    resolveGroupClick(
      eventFor(group),
      data.index
    ),

    group.group_id

  );

});

test('Group detail 13 empty and stale map features', async () => {

  const context = await makeContext();

  const data = buildAggregatedLayerData(context);

  for (const event of [

    null,

    {},

    { features: [] },

    { features: [{}] },

    {

      features: [

        {

          properties: {

            group_id: 'UNKNOWN_GROUP'

          }

        }

      ]

    }

  ]) {

    assert.equal(

      resolveGroupClick(event, data.index),

      null

    );

  }

});

test('Group detail 14 delegated click registration and cleanup', async () => {

  const context = await makeContext();

  const data = buildAggregatedLayerData(context);

  const group = largest(data);

  const selected = [];

  let handler;

  let removed = 0;

  const map = {

    on(name, layer, callback) {

      assert.equal(name, 'click');

      assert.equal(layer, 'thematic-site-points');

      handler = callback;

    },

    off(name, layer, callback) {

      assert.equal(name, 'click');

      assert.equal(layer, 'thematic-site-points');

      assert.equal(callback, handler);

      removed++;

    }

  };

  const dispose = bindGroupClicks(

    map,

    () => data.index,

    id => selected.push(id)

  );

  handler(eventFor(group));

  assert.deepEqual(

    selected,

    [group.group_id]

  );

  dispose();

  dispose();

  handler(eventFor(group));

  assert.equal(removed, 1);

  assert.equal(selected.length, 1);

});

test('Group detail 15 click resolves current index', async () => {

  const context = await makeContext();

  let data = buildAggregatedLayerData(context);

  const group = largest(data);

  let handler;

  const selected = [];

  const map = {

    on(name, layer, callback) {

      handler = callback;

    },

    off() {}

  };

  const dispose = bindGroupClicks(

    map,

    () => data.index,

    id => selected.push(id)

  );

  context.dispatch({

    type: 'SET_FILTERS',

    payload: {

      search: 'NO_SUCH_RECORD_999999'

    }

  });

  data = buildAggregatedLayerData(context);

  handler(eventFor(group));

  assert.equal(selected.length, 0);

  dispose();

});

test('Group detail 16 real detail panel rendering', async () => {

  const context = await makeContext();

  const data = buildAggregatedLayerData(context);

  const model = createGroupDetailModel(

    largest(data)

  );

  const container = makeNode('section');

  renderGroupDetail(

    container,

    model,

    () => {},

    { createElement: makeNode }

  );

  assert.equal(container.hidden, false);

  const nodes = flatten(container);

  assert.ok(

    nodes.some(

      node => node.textContent === '坐标组详情'

    )

  );

  assert.equal(

    nodes.filter(

      node => node.className === 'group-detail-site'

    ).length,

    4

  );

  for (const site of model.siteDetails) {

    assert.ok(

      nodes.some(

        node => node.textContent === site.siteId

      )

    );

    assert.ok(

      nodes.some(

        node => node.textContent === site.name

      )

    );

  }

});

test('Group detail 17 close button callback', async () => {

  const context = await makeContext();

  const data = buildAggregatedLayerData(context);

  const inspector = createGroupInspector();

  const container = makeNode('section');

  inspector.select(

    largest(data).group_id,

    data.index

  );

  const doc = {

    createElement: makeNode

  };

  function close() {

    inspector.clear();

    renderGroupDetail(

      container,

      inspector.getModel(),

      close,

      doc

    );

  }

  renderGroupDetail(

    container,

    inspector.getModel(),

    close,

    doc

  );

  const button = flatten(container).find(

    node => node.className === 'group-detail-close'

  );

  assert.ok(button);

  button.click();

  assert.equal(container.hidden, true);

  assert.equal(container.children.length, 0);

  assert.equal(inspector.getModel(), null);

});

test('Group detail 18 untrusted names rendered as text', async () => {

  const context = await makeContext();

  const data = buildAggregatedLayerData(context);

  const original = largest(data);

  const specialName = '<img src=x onerror=alert(1)>';

  const group = {

    ...original,

    sites: original.sites.map(

      (site, i) => i === 0

        ? { ...site, site_name: specialName }

        : site

    )

  };

  const model = createGroupDetailModel(group);

  const container = makeNode('section');

  renderGroupDetail(

    container,

    model,

    () => {},

    { createElement: makeNode }

  );

  assert.ok(

    flatten(container).some(

      node => node.textContent === specialName

    )

  );

  assert.ok(

    !flatten(container).some(

      node => node.tagName === 'img'

    )

  );

});
