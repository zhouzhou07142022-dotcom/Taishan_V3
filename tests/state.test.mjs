import test from 'node:test';
import assert from 'node:assert/strict';

import { createStore } from '../src/state/store.js';

const records = [
  {
    source_id: 'TEST_A',
    inscription_id: 'TEST_TS',
    site_id: 'TEST_SITE',
  },
  {
    source_id: 'TEST_B',
    inscription_id: null,
    site_id: 'TEST_SITE',
  },
  {
    source_id: 'TEST_C',
    inscription_id: null,
    site_id: null,
  },
];

const sites = [
  {
    site_id: 'TEST_SITE',
    lon: 117.1,
    lat: 36.2,
  },
];

const makeStore = () => createStore({
  records,
  sites,
});

test('01 initial state', () => {
  const s = makeStore().getState();

  assert.equal(s.datasetScope, 'central');
  assert.equal(s.viewMode, '2d');
  assert.equal(s.filters.elevationRange, null);
  assert.deepEqual(s.filters.periods, []);
});

test('02 record selection', () => {
  const s = makeStore().dispatch({
    type: 'SELECT_SOURCE',
    payload: 'TEST_A',
  });

  assert.equal(s.selectedSourceId, 'TEST_A');
  assert.equal(s.selectedInscriptionId, 'TEST_TS');
  assert.equal(s.selectedSiteId, 'TEST_SITE');
});

test('03 nullable permanent identity', () => {
  const s = makeStore().dispatch({
    type: 'SELECT_SOURCE',
    payload: 'TEST_B',
  });

  assert.equal(s.selectedSourceId, 'TEST_B');
  assert.equal(s.selectedInscriptionId, null);
});

test('04 unresolved location', () => {
  const s = makeStore().dispatch({
    type: 'SELECT_SOURCE',
    payload: 'TEST_C',
  });

  assert.equal(s.selectedSourceId, 'TEST_C');
  assert.equal(s.selectedSiteId, null);
});

test('05 unknown source rejected', () => {
  assert.throws(() => makeStore().dispatch({
    type: 'SELECT_SOURCE',
    payload: 'UNKNOWN',
  }));
});

test('06 site selection', () => {
  const store = makeStore();

  store.dispatch({
    type: 'SELECT_SOURCE',
    payload: 'TEST_A',
  });

  const s = store.dispatch({
    type: 'SELECT_SITE',
    payload: 'TEST_SITE',
  });

  assert.equal(s.selectedSourceId, null);
  assert.equal(s.selectedInscriptionId, null);
  assert.equal(s.selectedSiteId, 'TEST_SITE');
});

test('07 clear selection', () => {
  const store = makeStore();

  store.dispatch({
    type: 'SELECT_SOURCE',
    payload: 'TEST_A',
  });

  const s = store.dispatch({
    type: 'CLEAR_SELECTION',
  });

  assert.equal(s.selectedSourceId, null);
  assert.equal(s.selectedInscriptionId, null);
  assert.equal(s.selectedSiteId, null);
});

test('08 scope change clears selection', () => {
  const store = makeStore();

  store.dispatch({
    type: 'SELECT_SOURCE',
    payload: 'TEST_A',
  });

  const s = store.dispatch({
    type: 'SET_SCOPE',
    payload: 'full',
  });

  assert.equal(s.datasetScope, 'full');
  assert.equal(s.selectedSourceId, null);
});

test('09 invalid scope rejected', () => {
  assert.throws(() => makeStore().dispatch({
    type: 'SET_SCOPE',
    payload: 'invalid',
  }));
});

test('10 shared filters', () => {
  const s = makeStore().dispatch({
    type: 'SET_FILTERS',
    payload: {
      periods: ['清'],
      themes: ['culture'],
      elevationRange: [200, 1000],
    },
  });

  assert.deepEqual(s.filters.periods, ['清']);
  assert.deepEqual(
    s.filters.elevationRange,
    [200, 1000]
  );
});

test('11 legacy dynasty alias', () => {
  const s = makeStore().dispatch({
    type: 'SET_FILTERS',
    payload: {
      dynasties: ['明'],
    },
  });

  assert.deepEqual(s.filters.periods, ['明']);

  assert.equal(
    Object.hasOwn(s.filters, 'dynasties'),
    false
  );
});

test('12 conflicting aliases rejected', () => {
  assert.throws(() => makeStore().dispatch({
    type: 'SET_FILTERS',
    payload: {
      periods: ['明'],
      dynasties: ['清'],
    },
  }));
});

test('13 invalid elevation range rejected', () => {
  assert.throws(() => makeStore().dispatch({
    type: 'SET_FILTERS',
    payload: {
      elevationRange: [1000, 200],
    },
  }));
});

test('14 unknown filter rejected', () => {
  assert.throws(() => makeStore().dispatch({
    type: 'SET_FILTERS',
    payload: {
      invalidField: [],
    },
  }));
});

test('15 reset filters', () => {
  const store = makeStore();

  store.dispatch({
    type: 'SET_FILTERS',
    payload: {
      periods: ['清'],
    },
  });

  const s = store.dispatch({
    type: 'RESET_FILTERS',
  });

  assert.deepEqual(s.filters.periods, []);
});

test('16 view switch preserves selection', () => {
  const store = makeStore();

  store.dispatch({
    type: 'SELECT_SOURCE',
    payload: 'TEST_A',
  });

  store.dispatch({
    type: 'SET_FILTERS',
    payload: {
      periods: ['清'],
    },
  });

  const s = store.dispatch({
    type: 'SET_VIEW_MODE',
    payload: '3d',
  });

  assert.equal(s.viewMode, '3d');
  assert.equal(s.selectedSourceId, 'TEST_A');
  assert.deepEqual(s.filters.periods, ['清']);
});

test('17 subscribe and unsubscribe', () => {
  const store = makeStore();

  let updates = 0;

  const unsubscribe = store.subscribe(() => {
    updates++;
  });

  store.dispatch({
    type: 'SET_VIEW_MODE',
    payload: '3d',
  });

  assert.equal(updates, 1);

  unsubscribe();

  store.dispatch({
    type: 'SET_VIEW_MODE',
    payload: '2d',
  });

  assert.equal(updates, 1);
});

test('18 snapshot isolation', () => {
  const store = makeStore();

  const snapshot = store.getState();

  snapshot.filters.periods.push('清');

  assert.deepEqual(
    store.getState().filters.periods,
    []
  );
});

test('19 duplicate primary key rejected', () => {
  assert.throws(() => createStore({
    records: [records[0], records[0]],
    sites,
  }));
});

test('20 unknown action rejected', () => {
  assert.throws(() => makeStore().dispatch({
    type: 'UNKNOWN',
  }));
});

test('21 unknown site rejected', () => {
  assert.throws(() => makeStore().dispatch({
    type: 'SELECT_SITE',
    payload: 'UNKNOWN',
  }));
});

test('22 invalid view mode rejected', () => {
  assert.throws(() => makeStore().dispatch({
    type: 'SET_VIEW_MODE',
    payload: 'invalid',
  }));
});
