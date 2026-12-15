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

async function setup(t) {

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

    detail: makeNode('div')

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

  function render() {

    filters.render();

    catalog.render();

    detail.render();

    renderStatistics(

      roots.statistics,

      context.getStatistics()

    );

  }

  render();

  const unsubscribe = context.subscribe(render);

  t.after(unsubscribe);

  return {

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

test('01 initial four-component rendering', async t => {

  const env = await setup(t);

  assert.equal(
    env.context.getState().datasetScope,
    'central'
  );

  assert.equal(
    readMetric(env.roots.statistics, 'catalog_records'),
    913
  );

  assert.equal(
    readMetric(env.roots.statistics, 'stone_mapped'),
    890
  );

  assert.equal(
    visibleCatalogRows(env.roots.catalog).length,
    20
  );

  assert.equal(
    env.catalog.getPageState().page,
    1
  );

  assert.ok(
    env.roots.detail.textContent.includes('一石一故事')
  );

  assert.equal(
    env.requests.length,
    4
  );

  assert.ok(!env.requests.includes('culture.json'));

  assert.ok(!env.requests.includes('sites.geojson'));

});


test('02 period button updates all shared results', async t => {

  const env = await setup(t);

  clickPeriod(env.roots.filters, '清');

  assert.deepEqual(
    env.context.getState().filters.periods,
    ['清']
  );

  assert.equal(
    readMetric(env.roots.statistics, 'catalog_records'),
    298
  );

  assert.ok(

    env.catalog.getPageState().visibleIds.every(

      id => env.context.getRecord(id).dynasty === '清'

    )

  );

  assert.ok(

    env.roots.filters.textContent.includes(
      '当前筛选结果：298 条'
    )

  );

});


test('03 multiple periods use OR semantics', async t => {

  const env = await setup(t);

  clickPeriod(env.roots.filters, '清');

  clickPeriod(env.roots.filters, '明');

  assert.equal(
    readMetric(env.roots.statistics, 'catalog_records'),
    432
  );

  assert.ok(

    env.context.getFilteredRecords().every(

      record => ['明', '清'].includes(record.dynasty)

    )

  );

});


test('04 active filter removal updates catalog', async t => {

  const env = await setup(t);

  clickPeriod(env.roots.filters, '清');

  clickPeriod(env.roots.filters, '明');

  findButton(
    env.roots.filters,
    '朝代：清 ×'
  ).click();

  assert.deepEqual(

    env.context.getState().filters.periods,

    ['明']

  );

  assert.equal(
    readMetric(env.roots.statistics, 'catalog_records'),
    134
  );

});


test('05 cross-dimension AND filtering', async t => {

  const env = await setup(t);

  clickPeriod(env.roots.filters, '清');

  env.context.dispatch({

    type: 'SET_FILTERS',

    payload: {
      coordGrades: ['C']
    }

  });

  const expected = env.context.getScopeRecords()
    .filter(record =>

      record.dynasty === '清' &&

      record.coord_grade === 'C'

    );

  assert.equal(

    readMetric(
      env.roots.statistics,
      'catalog_records'
    ),

    expected.length

  );

  assert.deepEqual(

    env.context.getFilteredRecords()
      .map(record => record.source_id),

    expected.map(record => record.source_id)

  );

});


test('06 elevation controls update statistics', async t => {

  const env = await setup(t);

  findById(
    env.roots.filters,
    'explorer-elevation-min'
  ).value = '500';

  findById(
    env.roots.filters,
    'explorer-elevation-max'
  ).value = '1000';

  findButton(
    env.roots.filters,
    '应用高程筛选'
  ).click();

  assert.deepEqual(

    env.context.getState().filters.elevationRange,

    [500, 1000]

  );

  assert.equal(
    readMetric(env.roots.statistics, 'catalog_records'),
    189
  );

});


test('07 invalid elevation does not change shared state', async t => {

  const env = await setup(t);

  const before = env.context.getState();

  findById(
    env.roots.filters,
    'explorer-elevation-min'
  ).value = '1000';

  findById(
    env.roots.filters,
    'explorer-elevation-max'
  ).value = '500';

  findButton(
    env.roots.filters,
    '应用高程筛选'
  ).click();

  assert.deepEqual(
    env.context.getState(),
    before
  );

  assert.equal(

    findByClass(
      env.roots.filters,
      'filter-error'
    ).hidden,

    false

  );

});


test('08 search and zero-result rendering', async t => {

  const env = await setup(t);

  const search = findById(
    env.roots.filters,
    'explorer-search'
  );

  search.value = 'NO_SUCH_RECORD_999999';

  search.emit('input');

  assert.equal(
    readMetric(env.roots.statistics, 'catalog_records'),
    0
  );

  assert.equal(
    readMetric(env.roots.statistics, 'stone_mapped'),
    0
  );

  assert.equal(
    visibleCatalogRows(env.roots.catalog).length,
    0
  );

  assert.ok(

    env.roots.catalog.textContent.includes(
      '未找到符合条件的碑刻'
    )

  );

});


test('09 reset button restores all central records', async t => {

  const env = await setup(t);

  clickPeriod(env.roots.filters, '清');

  findButton(
    env.roots.filters,
    '重置'
  ).click();

  assert.equal(
    readMetric(env.roots.statistics, 'catalog_records'),
    913
  );

  assert.deepEqual(
    env.context.getState().filters.periods,
    []
  );

  assert.equal(
    env.catalog.getPageState().page,
    1
  );

});


test('10 pagination and filter reset interaction', async t => {

  const env = await setup(t);

  const next = findNode(

    env.roots.catalog,

    node => node.getAttribute('aria-label') === '下一页'

  );

  next.click();

  assert.equal(
    env.catalog.getPageState().page,
    2
  );

  clickPeriod(env.roots.filters, '清');

  assert.equal(
    env.catalog.getPageState().page,
    1
  );

  assert.equal(
    readMetric(env.roots.statistics, 'catalog_records'),
    298
  );

});


test('11 page size control', async t => {

  const env = await setup(t);

  const select = findNode(

    env.roots.catalog,

    node => node.getAttribute('aria-label') === '每页记录数量'

  );

  select.value = '50';

  select.emit('change');

  assert.equal(
    env.catalog.getPageState().pageSize,
    50
  );

  assert.equal(
    visibleCatalogRows(env.roots.catalog).length,
    50
  );

});


test('12 catalog selection loads corresponding archive', async t => {

  const env = await setup(t);

  const item = visibleCatalogRows(
    env.roots.catalog
  )[0];

  const id = item.dataset.sourceId;

  item.click();

  assert.equal(
    env.context.getState().selectedSourceId,
    id
  );

  assert.equal(
    activeCatalogRows(env.roots.catalog).length,
    1
  );

  assert.equal(
    await waitForArchive(env.detail),
    'loaded'
  );

  assert.equal(
    env.detail.getRenderState().renderedSourceId,
    id
  );

  assert.ok(

    env.roots.detail.textContent.includes(
      env.context.getRecord(id).name
    )

  );

  assert.equal(

    env.requests.filter(
      name => name === 'culture.json'
    ).length,

    1

  );

});


test('13 culture cache across record selections', async t => {

  const env = await setup(t);

  visibleCatalogRows(
    env.roots.catalog
  )[0].click();

  assert.equal(
    await waitForArchive(env.detail),
    'loaded'
  );

  visibleCatalogRows(
    env.roots.catalog
  )[1].click();

  assert.equal(
    await waitForArchive(env.detail),
    'loaded'
  );

  assert.equal(

    env.requests.filter(
      name => name === 'culture.json'
    ).length,

    1

  );

});


test('14 reference site reverse selection', async t => {

  const env = await setup(t);

  const record = env.context
    .getScopeRecords()
    .find(row =>

      row.site_id &&

      env.context.getSiteRecords(
        row.site_id
      ).length > 1

    );

  assert.ok(record);

  env.context.dispatch({

    type: 'SELECT_SOURCE',

    payload: record.source_id

  });

  assert.equal(
    await waitForArchive(env.detail),
    'loaded'
  );

  const related = descendants(env.roots.detail)
    .filter(node =>

      hasClass(node, 'archive-related-record') &&

      node.dataset.sourceId !== record.source_id

    );

  assert.ok(related.length > 0);

  const nextId = related[0].dataset.sourceId;

  related[0].click();

  assert.equal(

    env.context.getState().selectedSourceId,

    nextId

  );

  assert.equal(
    await waitForArchive(env.detail),
    'loaded'
  );

  assert.equal(

    activeCatalogRows(
      env.roots.catalog
    )[0].dataset.sourceId,

    nextId

  );

});


test('15 filtered-out selection notice', async t => {

  const env = await setup(t);

  const record = env.context.getScopeRecords()[0];

  env.context.dispatch({

    type: 'SELECT_SOURCE',

    payload: record.source_id

  });

  assert.equal(
    await waitForArchive(env.detail),
    'loaded'
  );

  env.context.dispatch({

    type: 'SET_FILTERS',

    payload: {
      search: 'NO_SUCH_RECORD_999999'
    }

  });

  assert.equal(

    env.context.getState().selectedSourceId,

    record.source_id

  );

  assert.equal(

    findByClass(
      env.roots.catalog,
      'catalog-notice'
    ).hidden,

    false

  );

  assert.equal(

    findByClass(
      env.roots.detail,
      'archive-notice'
    ).hidden,

    false

  );

});


test('16 three-scope dynamic statistics equivalence', async t => {

  const env = await setup(t);

  const audit = JSON.parse(

    await fs.readFile(AUDIT, 'utf8')

  );

  const keys = [

    'catalog_records',

    'stone_mapped',

    'reliable_elevation',

    'mapped_sites',

    'coordinate_groups',

    'review_required'

  ];

  for (const scope of [

    'full',

    'central',

    'extant_candidates'

  ]) {

    env.context.dispatch({

      type: 'SET_SCOPE',

      payload: scope

    });

    for (const key of keys) {

      assert.equal(

        readMetric(env.roots.statistics, key),

        audit.statistics[scope][key],

        `${scope}.${key}`

      );

    }

  }

});


test('17 scope change clears catalog and archive selection', async t => {

  const env = await setup(t);

  visibleCatalogRows(
    env.roots.catalog
  )[0].click();

  assert.equal(
    await waitForArchive(env.detail),
    'loaded'
  );

  env.context.dispatch({

    type: 'SET_SCOPE',

    payload: 'full'

  });

  assert.equal(
    env.context.getState().selectedSourceId,
    null
  );

  assert.equal(
    env.context.getState().selectedSiteId,
    null
  );

  assert.equal(
    activeCatalogRows(env.roots.catalog).length,
    0
  );

  assert.equal(
    env.detail.getRenderState().renderedSourceId,
    null
  );

  assert.equal(
    readMetric(env.roots.statistics, 'catalog_records'),
    1214
  );

});


test('18 view mode change preserves archive selection', async t => {

  const env = await setup(t);

  visibleCatalogRows(
    env.roots.catalog
  )[0].click();

  assert.equal(
    await waitForArchive(env.detail),
    'loaded'
  );

  const before = env.detail.getRenderState();

  const pageBefore = env.catalog.getPageState();

  env.context.dispatch({

    type: 'SET_VIEW_MODE',

    payload: '3d'

  });

  assert.equal(
    env.context.getState().viewMode,
    '3d'
  );

  assert.equal(

    env.detail.getRenderState().renderedSourceId,

    before.renderedSourceId

  );

  assert.equal(

    env.detail.getRenderState().recordRenderCount,

    before.recordRenderCount

  );

  assert.deepEqual(
    env.catalog.getPageState(),
    pageBefore
  );

});


test('19 Chinese IME composition handling', async t => {

  const env = await setup(t);

  const input = findById(
    env.roots.filters,
    'explorer-search'
  );

  input.emit('compositionstart');

  input.value = 'guan';

  input.emit('input');

  assert.equal(
    env.context.getState().filters.search,
    ''
  );

  input.value = '观涛';

  input.emit('compositionend');

  assert.equal(
    env.context.getState().filters.search,
    '观涛'
  );

  assert.equal(

    readMetric(
      env.roots.statistics,
      'catalog_records'
    ),

    env.context.getFilteredRecords().length

  );

});


test('20 publication policy and lazy resource isolation', async t => {

  const env = await setup(t);

  assert.equal(

    env.context.manifest.public_release_approved,

    false

  );

  assert.deepEqual(

    env.context.getFilterOptions().themes,

    []

  );

  assert.deepEqual(

    new Set(env.requests),

    new Set([

      'manifest.json',

      'inscriptions.json',

      'sites.json',

      'extant_candidates.json'

    ])

  );

  assert.ok(
    !env.requests.includes('media_manifest.json')
  );

  assert.ok(
    !env.requests.includes('themes.json')
  );

  await tick();

});
