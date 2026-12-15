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
  createGroupSelection,
  getSiteMembers,
  paginateMembers
} from '../modules/visualization/map2d/groupSelection.js';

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

  const largest = [...data.groups].sort(
    (a, b) => b.record_count - a.record_count
  )[0];

  let selectedId = largest.group_id;

  const controller = createGroupSelection(
    context,
    () => data.index.getGroup(selectedId)
  );

  return {

    context,
    largest,
    controller,

    clearGroup() {
      selectedId = null;
    },

    refresh() {
      data = buildAggregatedLayerData(context);
    }

  };
}

test('Group selection 01 real site membership', async () => {

  const { largest } = await setup();

  assert.equal(getSiteMembers(largest, 'G003').length, 84);
  assert.equal(getSiteMembers(largest, 'G004').length, 3);
  assert.equal(getSiteMembers(largest, 'G006').length, 4);
  assert.equal(getSiteMembers(largest, 'S001').length, 32);

});

test('Group selection 02 unknown site has no members', async () => {

  const { largest } = await setup();

  assert.deepEqual(getSiteMembers(largest, 'UNKNOWN'), []);

});

test('Group selection 03 Hanbaiyuan pagination', async () => {

  const { largest } = await setup();

  const records = getSiteMembers(largest, 'G003');

  const pages = [];

  for (let page = 1; page <= 6; page++) {

    const result = paginateMembers(records, page);

    assert.equal(result.pages, 6);

    pages.push(...result.items);

  }

  assert.deepEqual(pages, records);

  assert.equal(
    paginateMembers(records, 6).items.length,
    9
  );

});

test('Group selection 04 Dai Temple pagination', async () => {

  const { largest } = await setup();

  const records = getSiteMembers(largest, 'S001');

  assert.equal(paginateMembers(records, 1).pages, 3);
  assert.equal(paginateMembers(records, 3).items.length, 2);

});

test('Group selection 05 pagination boundaries', () => {

  const records = Array.from({ length: 32 }, (_, i) => i);

  assert.equal(paginateMembers(records, 0).page, 1);
  assert.equal(paginateMembers(records, 999).page, 3);

});

test('Group selection 06 empty pagination', () => {

  const result = paginateMembers([], 10);

  assert.equal(result.page, 1);
  assert.equal(result.pages, 1);
  assert.equal(result.total, 0);
  assert.deepEqual(result.items, []);

});

test('Group selection 07 invalid pagination rejected', () => {

  assert.throws(
    () => paginateMembers([], 1, 0),
    TypeError
  );

  assert.throws(
    () => paginateMembers([], 1.5),
    TypeError
  );

});

test('Group selection 08 immutable membership', async () => {

  const { largest } = await setup();

  const records = getSiteMembers(largest, 'G003');

  assert.ok(Object.isFrozen(records));

  const page = paginateMembers(records);

  assert.ok(Object.isFrozen(page));
  assert.ok(Object.isFrozen(page.items));
  assert.equal(records.length, 84);

});

test('Group selection 09 site dispatch', async () => {

  const { context, controller } = await setup();

  assert.equal(controller.selectSite('G003'), true);

  assert.equal(
    context.getState().selectedSiteId,
    'G003'
  );

  assert.equal(
    context.getState().selectedSourceId,
    null
  );

});

test('Group selection 10 source dispatch', async () => {

  const { context, controller, largest } = await setup();

  const record = getSiteMembers(largest, 'G003')[0];

  assert.equal(
    controller.selectSource(record.source_id),
    true
  );

  assert.equal(
    context.getState().selectedSourceId,
    record.source_id
  );

  assert.equal(
    context.getState().selectedSiteId,
    'G003'
  );

});

test('Group selection 11 invalid site preserves state', async () => {

  const { context, controller } = await setup();

  const before = context.getState();

  assert.equal(controller.selectSite('UNKNOWN'), false);
  assert.deepEqual(context.getState(), before);

});

test('Group selection 12 outside-group source rejected', async () => {

  const { context, controller, largest } = await setup();

  const outside = context.getMapRecords().find(
    record => !largest.source_ids.includes(record.source_id)
  );

  assert.ok(outside);

  const before = context.getState();

  assert.equal(
    controller.selectSource(outside.source_id),
    false
  );

  assert.deepEqual(context.getState(), before);

});

test('Group selection 13 cleared group rejects selection', async () => {

  const env = await setup();

  env.clearGroup();

  assert.equal(env.controller.selectSite('G003'), false);

  assert.equal(
    env.controller.selectSource(env.largest.source_ids[0]),
    false
  );

});

test('Group selection 14 stale members rejected after filter', async () => {

  const env = await setup();

  env.context.dispatch({
    type: 'SET_FILTERS',
    payload: {
      search: 'NO_SUCH_RECORD_999999'
    }
  });

  env.refresh();

  assert.equal(env.controller.selectSite('G003'), false);

  assert.equal(
    env.controller.selectSource(env.largest.source_ids[0]),
    false
  );

});

test('Group selection 15 selected source retains nullable identity', async () => {

  const { context } = await setup();

  context.dispatch({
    type: 'SET_SCOPE',
    payload: 'full'
  });

  const data = buildAggregatedLayerData(context);

  const record = context.getMapRecords().find(
    row => row.inscription_id === null
  );

  assert.ok(record);

  const group = data.index.getGroupBySource(record.source_id);

  const controller = createGroupSelection(
    context,
    () => group
  );

  assert.equal(controller.selectSource(record.source_id), true);

  assert.equal(
    context.getState().selectedSourceId,
    record.source_id
  );

  assert.equal(
    context.getState().selectedInscriptionId,
    null
  );

});

test('Group selection 16 shared selection preserves filters', async () => {

  const { context, controller, largest } = await setup();

  const before = context.getState();

  controller.selectSite('G003');

  controller.selectSource(largest.source_ids[0]);

  const after = context.getState();

  assert.deepEqual(after.filters, before.filters);
  assert.equal(after.datasetScope, before.datasetScope);
  assert.equal(after.viewMode, before.viewMode);

});

test('Group selection 17 all groups conserve membership', async () => {

  const { context } = await setup();

  const data = buildAggregatedLayerData(context);

  let total = 0;

  for (const group of data.groups) {

    const ids = [];

    for (const siteId of group.site_ids) {

      const members = getSiteMembers(group, siteId);

      ids.push(...members.map(row => row.source_id));

    }

    assert.deepEqual(
      ids.sort(),
      [...group.source_ids].sort()
    );

    total += ids.length;

  }

  assert.equal(total, 890);

});

test('Group selection 18 actual culture archive association', async () => {

  const { context, controller, largest } = await setup();

  const record = getSiteMembers(largest, 'S001')[0];

  assert.equal(controller.selectSource(record.source_id), true);

  assert.equal(
    context.getState().selectedSourceId,
    record.source_id
  );

  assert.equal(
    context.getState().selectedSiteId,
    'S001'
  );

  assert.equal(
    context.getState().datasetScope,
    'central'
  );

});
