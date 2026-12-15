/**
 * D10-C 10.9.5B: actual Explorer components + actual map lifecycle.
 * Injected DOM and MapLibre API adapter; not browser/WebGL UAT.
 */
import { mountMapLifecycle } from '../modules/visualization/map2d/lifecycle.js';
/**
 * Taishan Cultural Explorer V3
 * D10-C Step 10.5.5
 *
 * Persistent integration tests for:
 * statistics, filters, catalog and archive.
 *
 * Real runtime data with simulated DOM and HTTP.
 * No external network requests.
 */

import test from 'node:test';

import assert from 'node:assert/strict';

import fs from 'node:fs/promises';

import {
  createDataContext
} from '../src/data/dataContext.js';

import {
  renderStatistics
} from '../src/explorer/components/statistics.js';

import {
  mountFilters
} from '../src/explorer/components/filters.js';

import {
  mountCatalog
} from '../src/explorer/components/catalog.js';

import {
  mountDetail
} from '../src/explorer/components/detail.js';


const ROOT = new URL(
  '../local_resources/d10/runtime/',
  import.meta.url
);

const AUDIT = new URL(
  '../local_resources/d10/audit/C_D10_normalized_audit.json',
  import.meta.url
);


// ------------------------------------------------------------
// Minimal DOM environment
// ------------------------------------------------------------

function makeNode(tagName) {

  const classes = new Set();

  const listeners = new Map();

  let content = '';

  const node = {

    tagName,

    children: [],

    dataset: {},

    attributes: {},

    hidden: false,

    disabled: false,

    value: '',

    className: '',

    id: '',

    get textContent() {

      return content + this.children
        .map(child => child.textContent ?? '')
        .join('');

    },

    set textContent(value) {

      content = String(value);

      this.children = [];

    },

    classList: {

      add(...names) {

        names.forEach(
          name => classes.add(name)
        );

      },

      remove(...names) {

        names.forEach(
          name => classes.delete(name)
        );

      },

      contains(name) {

        return classes.has(name);

      },

      toggle(name, force) {

        const enabled = force === undefined
          ? !classes.has(name)
          : Boolean(force);

        if (enabled) {

          classes.add(name);

        } else {

          classes.delete(name);

        }

        return enabled;

      }

    },

    append(...nodes) {

      this.children.push(...nodes);

    },

    replaceChildren(...nodes) {

      content = '';

      this.children = [...nodes];

    },

    setAttribute(name, value) {

      this.attributes[name] = String(value);

    },

    getAttribute(name) {

      return this.attributes[name] ?? null;

    },

    addEventListener(name, handler) {

      if (!listeners.has(name)) {

        listeners.set(name, []);

      }

      listeners.get(name).push(handler);

    },

    emit(name) {

      const event = {

        type: name,

        target: this,

        currentTarget: this,

        preventDefault() {}

      };

      for (const handler of
        listeners.get(name) ?? []) {

        handler(event);

      }

    },

    click() {

      if (!this.disabled) {

        this.emit('click');

      }

    }

  };

  return node;

}


function descendants(node) {

  return [

    node,

    ...node.children.flatMap(descendants)

  ];

}


function findNode(root, predicate) {

  const result = descendants(root)
    .find(predicate);

  assert.ok(result, 'Expected DOM node not found');

  return result;

}


function findById(root, id) {

  return findNode(
    root,
    node => node.id === id
  );

}


function hasClass(node, name) {

  return node.classList.contains(name) ||

    node.className
      .split(/\s+/)
      .includes(name);

}


function findByClass(root, name) {

  return findNode(
    root,
    node => hasClass(node, name)
  );

}


function findButton(root, text) {

  return findNode(

    root,

    node =>

      node.tagName === 'button' &&

      node.textContent === text

  );

}


function clickPeriod(root, value) {

  const group = descendants(root)
    .find(node =>

      node.tagName === 'details' &&

      node.children.some(child =>

        child.tagName === 'summary' &&

        child.textContent.startsWith('朝代')

      )

    );

  assert.ok(group, 'Period filter group missing');

  findButton(group, value).click();

}


function readMetric(root, key) {

  const node = findNode(

    root,

    element => element.dataset.metric === key

  );

  const text = node.children[1]
    .textContent
    .replace(/,/g, '');

  return Number(text);

}


function visibleCatalogRows(root) {

  return descendants(root).filter(

    node => hasClass(node, 'catalog-record')

  );

}


function activeCatalogRows(root) {

  return visibleCatalogRows(root).filter(

    node => node.getAttribute('aria-pressed') === 'true'

  );

}


function tick() {

  return new Promise(resolve =>
    setImmediate(resolve)
  );

}


async function waitForArchive(component) {

  for (let i = 0; i < 500; i++) {

    const status = component
      .getRenderState()
      .cultureStatus;

    if (status !== 'loading') {

      return status;

    }

    await new Promise(resolve =>
      setTimeout(resolve, 10)
    );

  }

  throw new Error('Archive loading timeout');

}


// ------------------------------------------------------------
// Test environment
// ------------------------------------------------------------

async function setup(t, options = {}) {

  const originalDocument = globalThis.document;

  globalThis.document = {

    createElement: makeNode

  };

  t.after(() => {

    if (originalDocument === undefined) {

      delete globalThis.document;

    } else {

      globalThis.document = originalDocument;

    }

  });

  const requests = [];

  const context = await createDataContext({

    baseUrl: 'https://local.test/runtime/',

    fetchImpl: async url => {

      const name = url.split('/').at(-1);

      requests.push(name);

      const bytes = await fs.readFile(
        new URL(name, ROOT)
      );

      return new Response(bytes, {

        headers: {
          'content-type': 'application/json'
        }

      });

    }

  });

  const roots = {

    statistics: makeNode('section'),

    filters: makeNode('div'),

    catalog: makeNode('div'),

    detail: makeNode('div'),
    map: makeNode('div')

  };

  const filters = mountFilters(
    roots.filters,
    context
  );

  const catalog = mountCatalog(
    roots.catalog,
    context
  );

  const detail = mountDetail(
    roots.detail,
    context
  );

  let mapComponent;
  let currentMap;
  const errors = [];
  const originalError = console.error;
  console.error = (...args) => errors.push(args);
  t.after(() => { console.error = originalError; });

  function render() {

    filters.render();

    catalog.render();

    detail.render();
    mapComponent?.render();

    renderStatistics(

      roots.statistics,

      context.getStatistics()

    );

  }

  render();

  const unsubscribe = context.subscribe(render);

  t.after(unsubscribe);

  mapComponent = mountMapLifecycle(roots.map, context, {
    createMapEngine(container, mapOptions) {
      currentMap = new FakeMap(container, mapOptions);
      if (!options.manualLoad) {
        const instance = currentMap;
        queueMicrotask(() => instance.emit('load'));
      }
      return currentMap;
    },
    addMapControls(map) { map.controlCalls++; }
  }, { loadTimeout: 3000 });

  t.after(() => {
    mapComponent.destroy();
    assert.deepEqual(errors, [], 'Unexpected component/subscriber errors');
  });

  async function until(predicate) {
    const deadline = Date.now() + 2500;
    while (!predicate()) {
      assert.ok(Date.now() < deadline, 'Integration readiness timeout');
      await new Promise(resolve => setTimeout(resolve, 5));
    }
  }

  await until(() => !!currentMap);
  if (!options.manualLoad) {
    await until(() => mapComponent.getMapState().ready);
  }

  return {
    mapComponent,
    map: () => currentMap,
    until,
    state: () => mapComponent.getMapState(),

    context,

    roots,

    filters,

    catalog,

    detail,

    requests

  };

}


// ------------------------------------------------------------
// Integration tests
// ------------------------------------------------------------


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


function dispatch(env, type, payload) {
  env.context.dispatch({ type, payload });
}
function groupClick(env, group) {
  env.map().emit('click:thematic-site-points', {
    features: [{ properties: { group_id: group.group_id } }]
  });
}
function findClass(root, name) {
  return descendants(root).find(n => n.className === name);
}
function groupFor(env, id = 'G003') {
  return env.mapComponent.getCoordinateGroupBySite(id);
}
function selected(env, record) {
  const group = env.mapComponent.getCoordinateGroupBySource(record.source_id);
  assert.ok(group);
  assert.equal(env.state().highlightedGroupId, group.group_id);
  assert.equal(env.detail.getRenderState().renderedSourceId, record.source_id);
  assert.deepEqual(env.map().layers.get('selected-coordinate-group').filter,
    ['==', ['get', 'group_id'], group.group_id]);
}
test('Chain 01 delegated click opens inspection without shared selection', async t => {
  const e = await setup(t);
  const g = groupFor(e);
  const before = e.context.getState();
  groupClick(e, g);
  assert.equal(e.state().selectedGroupId, g.group_id);
  assert.equal(e.state().groupDetail.records, 123);
  assert.deepEqual(e.context.getState(), before);
  assert.equal(e.state().highlightedGroupId, null);
});
test('Chain 02 site and record DOM buttons update shared archive and highlight', async t => {
  const e = await setup(t);
  const g = groupFor(e);
  groupClick(e, g);
  const siteButton = descendants(e.roots.map).find(n =>
    n.getAttribute('aria-label') === '选择景点：汉柏院');
  assert.ok(siteButton);
  siteButton.click();
  assert.equal(e.context.getState().selectedSiteId, 'G003');
  assert.equal(e.context.getState().selectedSourceId, null);
  assert.equal(e.state().highlightedGroupId, g.group_id);
  const row = findClass(e.roots.map, 'group-member-record-button');
  assert.ok(row);
  row.click();
  const record = e.context.getSelectedRecord();
  assert.equal(record.site_id, 'G003');
  selected(e, record);
  assert.equal(await waitForArchive(e.detail), 'loaded');
});
test('Chain 03 real catalog button locates its group and archive', async t => {
  const e = await setup(t);
  const row = visibleCatalogRows(e.roots.catalog).find(n =>
    e.mapComponent.getCoordinateGroupBySource(n.dataset.sourceId));
  assert.ok(row);
  row.click();
  selected(e, e.context.getSelectedRecord());
  assert.equal(e.state().selectedGroupId, null);
  assert.equal(await waitForArchive(e.detail), 'loaded');
});
test('Chain 04 same-group source switch has no extra camera movement', async t => {
  const e = await setup(t);
  const g = groupFor(e);
  groupClick(e, g);
  dispatch(e, 'SELECT_SOURCE', g.source_ids[0]);
  const count = e.map().cameraCalls.length;
  dispatch(e, 'SELECT_SOURCE', g.source_ids[1]);
  assert.equal(e.map().cameraCalls.length, count);
  selected(e, e.context.getSelectedRecord());
});
test('Chain 05 cross-group selection follows open panel', async t => {
  const e = await setup(t);
  const first = groupFor(e);
  groupClick(e, first);
  const record = e.context.getMapRecords().find(r =>
    !first.source_ids.includes(r.source_id));
  dispatch(e, 'SELECT_SOURCE', record.source_id);
  selected(e, record);
  assert.equal(e.state().selectedGroupId, e.state().highlightedGroupId);
});
test('Chain 06 selected last-page member is rendered', async t => {
  const e = await setup(t);
  const g = groupFor(e);
  groupClick(e, g);
  const last = g.sites.find(s => s.site_id === 'G003').records.at(-1);
  dispatch(e, 'SELECT_SOURCE', last.source_id);
  const rows = descendants(e.roots.map).filter(n =>
    n.className === 'group-member-record-button');
  assert.equal(rows.length, 9);
  assert.ok(rows.some(n => n.getAttribute('aria-pressed') === 'true' &&
    n.textContent.includes(last.source_id)));
});
test('Chain 07 filtered member disappears while its group survives', async t => {
  const e = await setup(t);
  const g = groupFor(e);
  groupClick(e, g);
  dispatch(e, 'SELECT_SOURCE', g.source_ids[0]);
  dispatch(e, 'SET_FILTERS', { search: g.source_ids[1] });
  assert.ok(e.mapComponent.getCoordinateGroup(g.group_id));
  assert.equal(e.state().highlightedGroupId, null);
  assert.equal(e.state().selectedGroupId, null);
  assert.equal(e.context.getState().selectedSourceId, g.source_ids[0]);
  assert.equal(e.detail.getRenderState().renderedSourceId, g.source_ids[0]);
  dispatch(e, 'RESET_FILTERS');
  assert.equal(e.state().highlightedGroupId, g.group_id);
  assert.equal(e.state().selectedGroupId, null);
});
test('Chain 08 unmapped source does not fall back to associated site', async t => {
  const e = await setup(t);
  const record = e.context.getScopeRecords().find(r =>
    !e.mapComponent.getCoordinateGroupBySource(r.source_id));
  assert.ok(record);
  const g = groupFor(e);
  groupClick(e, g);
  dispatch(e, 'SELECT_SOURCE', record.source_id);
  assert.equal(e.state().highlightedGroupId, null);
  assert.equal(e.state().selectedGroupId, null);
  assert.equal(e.detail.getRenderState().renderedSourceId, record.source_id);
});
test('Chain 09 clear and scope change clear map selection', async t => {
  const e = await setup(t);
  const g = groupFor(e);
  groupClick(e, g);
  dispatch(e, 'SELECT_SOURCE', g.source_ids[0]);
  dispatch(e, 'CLEAR_SELECTION');
  assert.equal(e.state().highlightedGroupId, null);
  assert.equal(e.state().selectedGroupId, null);
  groupClick(e, g);
  dispatch(e, 'SET_SCOPE', 'full');
  assert.equal(e.state().selectedGroupId, null);
  assert.equal(e.context.getState().selectedSourceId, null);
  assert.equal(e.state().aggregatedFeatures, 70);
});
test('Chain 10 deferred 3D selection follows latest filtered dataset', async t => {
  const e = await setup(t);
  const r = e.context.getMapRecords()[0];
  const before = e.map().cameraCalls.length;
  dispatch(e, 'SET_VIEW_MODE', '3d');
  dispatch(e, 'SELECT_SOURCE', r.source_id);
  dispatch(e, 'SET_FILTERS', { search: r.source_id });
  assert.equal(e.map().cameraCalls.length, before);
  dispatch(e, 'SET_VIEW_MODE', '2d');
  assert.equal(e.state().thematicSummary.records, 1);
  selected(e, r);
  assert.equal(e.map().cameraCalls.length, before + 1);
});
test('Chain 11 selection during initial load is applied after fit', async t => {
  const e = await setup(t, { manualLoad: true });
  const r = e.context.getMapRecords()[0];
  dispatch(e, 'SELECT_SOURCE', r.source_id);
  e.map().emit('load');
  await e.until(() => e.state().ready);
  selected(e, r);
  assert.deepEqual(e.map().cameraCalls.map(c => c.type), ['fit', 'jump']);
});
test('Chain 12 initial load completes while hidden then fits before locating', async t => {
  const e = await setup(t, { manualLoad: true });
  const r = e.context.getMapRecords()[0];
  dispatch(e, 'SET_VIEW_MODE', '3d');
  dispatch(e, 'SELECT_SOURCE', r.source_id);
  e.map().emit('load');
  await e.until(() => e.state().ready);
  assert.equal(e.map().cameraCalls.length, 0);
  dispatch(e, 'SET_VIEW_MODE', '2d');
  selected(e, r);
  assert.deepEqual(e.map().cameraCalls.map(c => c.type), ['fit', 'jump']);
});
test('Chain 13 stale site button is rejected after panel re-render', async t => {
  const e = await setup(t);
  const g = groupFor(e);
  groupClick(e, g);
  const stale = findClass(e.roots.map, 'group-member-site-button');
  groupClick(e, e.mapComponent.getCoordinateGroupBySource(
    e.context.getMapRecords().find(r => !g.source_ids.includes(r.source_id)).source_id));
  const before = e.context.getState();
  stale.click();
  assert.deepEqual(e.context.getState(), before);
});
test('Chain 14 teardown detaches delegated click and blocks stale controls', async t => {
  const e = await setup(t);
  groupClick(e, groupFor(e));
  const stale = findClass(e.roots.map, 'group-member-site-button');
  const before = e.context.getState();
  const map = e.map();
  e.mapComponent.destroy();
  e.mapComponent.destroy();
  stale.click();
  assert.deepEqual(e.context.getState(), before);
  assert.equal(map.removeCalls, 1);
  assert.equal(map.events.size, 0);
  assert.equal(e.state().destroyed, true);
});
test('Chain 15 rapid selections leave only latest archive identity', async t => {
  const e = await setup(t);
  const records = e.context.getMapRecords().slice(0, 3);
  for (const record of records) dispatch(e, 'SELECT_SOURCE', record.source_id);
  const last = records.at(-1);
  assert.equal(await waitForArchive(e.detail), 'loaded');
  selected(e, last);
  assert.ok(e.roots.detail.textContent.includes(last.source_id));
});
test('Chain 16 nullable permanent identity still drives the actual map', async t => {
  const e = await setup(t);
  const r = e.context.getMapRecords().find(row => row.inscription_id === null);
  assert.ok(r);
  dispatch(e, 'SELECT_SOURCE', r.source_id);
  selected(e, r);
  assert.equal(e.context.getState().selectedInscriptionId, null);
  assert.equal(await waitForArchive(e.detail), 'loaded');
});
