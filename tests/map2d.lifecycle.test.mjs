/**
 * D10-C Step 10.7.4
 * Real data + simulated DOM + injected map engine.
 * Does not claim browser WebGL rendering validation.
 */

import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';

import {
  createDataContext
} from '../src/data/dataContext.js';

import {
  mountMapLifecycle
} from '../modules/visualization/map2d/lifecycle.js';

const ROOT = new URL(
  '../local_resources/d10/runtime/',
  import.meta.url
);

function deferred() {

  let resolve;
  let reject;

  const promise = new Promise((a, b) => {
    resolve = a;
    reject = b;
  });

  return { promise, resolve, reject };

}

function makeNode(tagName) {

  const classes = new Set();
  const listeners = new Map();

  return {

    tagName,
    children: [],
    attributes: {},
    hidden: false,
    disabled: false,
    className: '',
    textContent: '',

    classList: {

      add(name) {
        classes.add(name);
      },

      remove(name) {
        classes.delete(name);
      },

      toggle(name, force) {

        const next = force === undefined
          ? !classes.has(name)
          : Boolean(force);

        if (next) {
          classes.add(name);
        } else {
          classes.delete(name);
        }

        return next;

      }

    },

    append(...nodes) {

      this.children.push(...nodes);

    },

    replaceChildren(...nodes) {

      this.children = [...nodes];

    },

    setAttribute(name, value) {

      this.attributes[name] = String(value);

    },

    addEventListener(name, handler) {

      listeners.set(name, handler);

    },

    click() {

      if (!this.disabled) {

        listeners.get('click')?.();

      }

    }

  };

}

function flatten(node) {

  return [
    node,
    ...node.children.flatMap(flatten)
  ];

}

function find(root, predicate) {

  const node = flatten(root).find(predicate);

  assert.ok(node, 'Expected DOM node missing');

  return node;

}

function button(root, text) {

  return find(root, node =>

    node.tagName === 'button' &&
    node.textContent === text

  );

}

function tick() {

  return new Promise(resolve =>

    setImmediate(resolve)

  );

}

async function until(predicate, timeout = 3000) {

  const deadline = Date.now() + timeout;

  while (!predicate()) {

    assert.ok(

      Date.now() < deadline,

      'Timed out waiting for lifecycle condition'

    );

    await new Promise(resolve =>
      setTimeout(resolve, 5)
    );

  }

}

class FakeMap {

  constructor(container, options) {

    this.container = container;
    this.options = options;

    this.sources = new Map();
    this.layers = new Map();
    this.events = new Map();

    this.fitCalls = [];
    this.cameraCalls = [];
    this.filterCalls = [];
    this.layoutCalls = [];
    this.resizeCalls = 0;
    this.removeCalls = 0;
    this.controlCalls = 0;

  }

  on(name, layer, handler) {
    const key = typeof layer === 'string' ? `${name}:${layer}` : name;
    const callback = typeof layer === 'string' ? handler : layer;
    assert.equal(typeof callback, 'function');
    if (!this.events.has(key)) this.events.set(key, new Set());
    this.events.get(key).add(callback);
  }

  off(name, layer, handler) {
    const key = typeof layer === 'string' ? `${name}:${layer}` : name;
    this.events.get(key)?.delete(
      typeof layer === 'string' ? handler : layer
    );
  }

  setFilter(id, filter) {
    assert.ok(this.layers.has(id));
    this.layers.get(id).filter = structuredClone(filter);
    this.filterCalls.push({ id, filter });
  }

  jumpTo(options) {
    this.cameraCalls.push({ type: 'jump', options });
  }

  emit(name, event = {}) {

    for (const handler of [
      ...(this.events.get(name) || [])
    ]) {

      handler(event);

    }

  }

  addSource(id, options) {

    assert.ok(!this.sources.has(id));

    const source = {

      data: options.data,

      updates: 0,

      setData(value) {

        this.data = value;

        this.updates++;

      }

    };

    this.sources.set(id, source);

  }

  getSource(id) {

    return this.sources.get(id);

  }

  addLayer(options) {

    assert.ok(!this.layers.has(options.id));

    assert.ok(this.sources.has(options.source));

    this.layers.set(options.id, options);

  }

  setLayoutProperty(...args) {

    this.layoutCalls.push(args);

  }

  fitBounds(bounds, options) {

    this.fitCalls.push({ bounds, options });
    this.cameraCalls.push({ type: 'fit', bounds, options });

  }

  resize() {

    this.resizeCalls++;

  }

  remove() {

    this.removeCalls++;

    this.events.clear();

  }

}

async function setup(t, options = {}) {

  const originalDocument = globalThis.document;

  globalThis.document = {

    createElement: makeNode

  };

  const requests = [];

  const context = await createDataContext({

    baseUrl: 'https://local.test/runtime/',

    fetchImpl: async url => {

      const name = url.split('/').at(-1);

      requests.push(name);

      return new Response(

        await fs.readFile(new URL(name, ROOT)),

        {

          headers: {
            'content-type': 'application/json'
          }

        }

      );

    }

  });

  const instances = [];

  const root = makeNode('div');

  const errors = [];

  const originalError = console.error;

  console.error = (...args) => {

    errors.push(args);

  };

  let component;
  let unsubscribe;

  t.after(() => {

    unsubscribe?.();

    component?.destroy();

    console.error = originalError;

    if (originalDocument === undefined) {

      delete globalThis.document;

    } else {

      globalThis.document = originalDocument;

    }

  });

  const proxy = {

    ...context,

    loadGeoJSON: options.loadGeoJSON ||
      (() => context.loadGeoJSON())

  };

  const api = {

    createMapEngine(container, mapOptions) {

      const map = new FakeMap(
        container,
        mapOptions
      );

      instances.push(map);

      if (options.autoLoad !== false) {

        queueMicrotask(() => {

          map.emit('load');

        });

      }

      return map;

    },

    addMapControls(map) {

      map.controlCalls++;

    }

  };

  component = mountMapLifecycle(

    root,

    proxy,

    api,

    {

      requestAnimationFrame: callback => callback(),

      loadTimeout: options.loadTimeout ?? 1000

    }

  );

  unsubscribe = context.subscribe(() => {

    component.render();

  });

  const ready = async () => {

    await until(() => component.getMapState().ready);

  };

  if (options.wait !== false) {

    await ready();

  }

  return {

    root,

    context,

    component,

    instances,

    requests,

    errors,

    ready,

    map: () => instances.at(-1),

    source: () => instances.at(-1)
      .getSource('thematic-sites'),

    state: () => component.getMapState()

  };

}

function filter(env, payload) {

  env.context.dispatch({

    type: 'SET_FILTERS',

    payload

  });

}

function scope(env, value) {

  env.context.dispatch({

    type: 'SET_SCOPE',

    payload: value

  });

}

function mode(env, value) {

  env.context.dispatch({

    type: 'SET_VIEW_MODE',

    payload: value

  });

}

function verifySummary(env, records, sites, groups) {

  assert.equal(
    env.state().aggregatedFeatures,
    groups
  );

  assert.equal(
    env.source().data.features.length,
    groups
  );

  assert.equal(

    env.source().data.features.reduce(

      (sum, feature) =>
        sum + feature.properties.record_count,

      0

    ),

    records

  );

  assert.equal(

    env.source().data.features.reduce(

      (sum, feature) =>
        sum + feature.properties.site_count,

      0

    ),

    sites

  );

  assert.deepEqual(

    env.state().thematicSummary,

    {

      records,

      sites,

      coordinateGroups: groups

    }

  );

}

test('Lifecycle 01 initial real reference map', async t => {

  const env = await setup(t);

  assert.equal(env.instances.length, 1);

  assert.equal(env.state().referenceFeatures, 111);

  assert.equal(env.state().uniquePositions, 74);

  assert.equal(env.map().sources.size, 2);

  assert.equal(env.map().layers.size, 3);
  assert.ok(env.map().layers.has('selected-coordinate-group'));

  assert.equal(env.map().controlCalls, 1);

  assert.equal(env.map().fitCalls.length, 1);

  assert.deepEqual(

    env.map().fitCalls[0].bounds,

    [
      [117.073533, 36.1826051],
      [117.1275933, 36.275453]
    ]

  );

  verifySummary(env, 890, 63, 46);

});

test('Lifecycle 02 thematic source updates without recreation', async t => {

  const env = await setup(t);

  const originalMap = env.map();

  const originalSource = env.source();

  filter(env, { periods: ['清'] });

  verifySummary(env, 293, 38, 29);

  assert.equal(env.instances.length, 1);

  assert.equal(env.map(), originalMap);

  assert.equal(env.source(), originalSource);

  assert.equal(originalSource.updates, 1);

  assert.equal(env.map().fitCalls.length, 1);

});

test('Lifecycle 03 full scope map consistency', async t => {

  const env = await setup(t);

  scope(env, 'full');

  verifySummary(env, 1167, 103, 70);

  assert.equal(env.instances.length, 1);

});

test('Lifecycle 04 candidate scope map consistency', async t => {

  const env = await setup(t);

  scope(env, 'extant_candidates');

  verifySummary(env, 838, 62, 45);

  assert.equal(env.instances.length, 1);

});

test('Lifecycle 05 empty filter preserves base source', async t => {

  const env = await setup(t);

  filter(env, {

    search: 'NO_SUCH_RECORD_999999'

  });

  verifySummary(env, 0, 0, 0);

  assert.deepEqual(
    env.source().data.features,
    []
  );

  assert.equal(

    env.map()
      .getSource('reference-sites')
      .data.features.length,

    111

  );

});

test('Lifecycle 06 reset restores thematic source', async t => {

  const env = await setup(t);

  filter(env, { periods: ['清'] });

  env.context.dispatch({

    type: 'RESET_FILTERS'

  });

  verifySummary(env, 890, 63, 46);

  assert.equal(env.source().updates, 2);

});

test('Lifecycle 07 repeated state avoids source update', async t => {

  const env = await setup(t);

  env.component.render();

  env.component.render();

  assert.equal(env.source().updates, 0);

  assert.equal(env.instances.length, 1);

});

test('Lifecycle 08 record selection does not rebuild source', async t => {

  const env = await setup(t);

  const record = env.context.getMapRecords()[0];

  env.context.dispatch({

    type: 'SELECT_SOURCE',

    payload: record.source_id

  });

  assert.equal(env.source().updates, 0);

  assert.equal(

    env.context.getState().selectedSourceId,

    record.source_id

  );

});

test('Lifecycle 09 base reference visibility toggle', async t => {

  const env = await setup(t);

  button(
    env.root,
    '隐藏基础参照层'
  ).click();

  assert.equal(
    env.state().referenceVisible,
    false
  );

  assert.deepEqual(

    env.map().layoutCalls.at(-1),

    [
      'reference-site-points',
      'visibility',
      'none'
    ]

  );

  button(
    env.root,
    '显示基础参照层'
  ).click();

  assert.equal(
    env.state().referenceVisible,
    true
  );

  assert.equal(env.source().updates, 0);

});

test('Lifecycle 10 manual extent reset', async t => {

  const env = await setup(t);

  button(
    env.root,
    '复位地图范围'
  ).click();

  assert.equal(env.map().fitCalls.length, 2);

  assert.equal(

    env.map().fitCalls.at(-1).options.duration,

    0

  );

});

test('Lifecycle 11 three-dimensional workspace visibility', async t => {

  const env = await setup(t);

  mode(env, '3d');

  assert.equal(env.state().mode, '3d');

  const canvas = find(env.root, node =>

    node.className === 'map-canvas'

  );

  const terrain = find(env.root, node =>

    node.className === 'terrain-pending'

  );

  assert.equal(canvas.hidden, true);
  assert.equal(terrain.hidden, false);

  assert.equal(env.map().removeCalls, 0);

});

test('Lifecycle 12 returning to 2D preserves viewport', async t => {

  const env = await setup(t);

  mode(env, '3d');

  mode(env, '2d');

  assert.equal(env.instances.length, 1);

  assert.equal(env.map().resizeCalls, 1);

  assert.equal(env.map().fitCalls.length, 1);

});

test('Lifecycle 13 deferred filtering during 3D mode', async t => {

  const env = await setup(t);

  mode(env, '3d');

  filter(env, { periods: ['清'] });

  assert.equal(env.source().updates, 0);

  mode(env, '2d');

  verifySummary(env, 293, 38, 29);

  assert.equal(env.source().updates, 1);

});

test('Lifecycle 14 filter change during map initialization', async t => {

  const env = await setup(t, {

    autoLoad: false,

    wait: false

  });

  await until(() => env.instances.length === 1);

  filter(env, { periods: ['清'] });

  env.map().emit('load');

  await env.ready();

  verifySummary(env, 293, 38, 29);

});

test('Lifecycle 15 initialization failure and retry', async t => {

  const env = await setup(t, {

    autoLoad: false,

    wait: false

  });

  await until(() => env.instances.length === 1);

  const first = env.map();

  first.emit('error', {

    error: new Error('SIMULATED_MAP_ERROR')

  });

  await until(() => !env.state().initializing);

  assert.equal(env.state().ready, false);

  assert.equal(first.removeCalls, 1);

  const retry = button(env.root, '重试地图');

  assert.equal(retry.hidden, false);

  retry.click();

  await until(() => env.instances.length === 2);

  env.map().emit('load');

  await env.ready();

  assert.equal(retry.hidden, true);

  verifySummary(env, 890, 63, 46);

});

test('Lifecycle 16 resource failure and retry', async t => {

  const gate = deferred();

  let requests = 0;

  const env = await setup(t, {

    wait: false,

    loadGeoJSON: async () => {

      requests++;

      if (requests === 1) {

        return gate.promise;

      }

      return JSON.parse(

        await fs.readFile(

          new URL('sites.geojson', ROOT),

          'utf8'

        )

      );

    }

  });

  gate.reject(new Error('SIMULATED_FETCH_ERROR'));

  await until(() => !env.state().initializing);

  assert.equal(env.instances.length, 0);

  button(env.root, '重试地图').click();

  await env.ready();

  assert.equal(requests, 2);

  verifySummary(env, 890, 63, 46);

});

test('Lifecycle 17 destruction is idempotent', async t => {

  const env = await setup(t);

  const map = env.map();

  env.component.destroy();

  env.component.destroy();

  assert.equal(env.state().destroyed, true);

  assert.equal(env.state().ready, false);

  assert.equal(map.removeCalls, 1);

  assert.equal(env.root.children.length, 0);

  env.component.render();

  assert.equal(env.instances.length, 1);

});

test('Lifecycle 18 destroy during resource request', async t => {

  const gate = deferred();

  const env = await setup(t, {

    wait: false,

    loadGeoJSON: () => gate.promise

  });

  env.component.destroy();

  gate.resolve(JSON.parse(

    await fs.readFile(

      new URL('sites.geojson', ROOT),

      'utf8'

    )

  ));

  await tick();

  await tick();

  assert.equal(env.instances.length, 0);

  assert.equal(env.state().destroyed, true);

  assert.equal(env.state().initializing, false);

});

test('Lifecycle 19 cancel pending map load on destruction', async t => {

  const env = await setup(t, {

    wait: false,

    autoLoad: false

  });

  await until(() => env.instances.length === 1);

  const map = env.map();

  env.component.destroy();

  await tick();

  map.emit('load');

  assert.equal(map.removeCalls, 1);

  assert.equal(map.sources.size, 0);

  assert.equal(env.state().ready, false);

  assert.equal(env.state().initializing, false);

});

test('Lifecycle 20 resource isolation and shared selection', async t => {

  const env = await setup(t);

  const record = env.context.getMapRecords()[0];

  env.context.dispatch({

    type: 'SELECT_SOURCE',

    payload: record.source_id

  });

  mode(env, '3d');

  mode(env, '2d');

  assert.equal(

    env.context.getState().selectedSourceId,

    record.source_id

  );

  assert.deepEqual(

    new Set(env.requests),

    new Set([

      'manifest.json',

      'inscriptions.json',

      'sites.json',

      'extant_candidates.json',

      'sites.geojson'

    ])

  );

  assert.equal(env.instances.length, 1);

  assert.equal(env.errors.length, 0);

  verifySummary(env, 890, 63, 46);

});
