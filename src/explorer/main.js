import './explorer.css';

/* D10-C STEP 10.7.2 MAP INTEGRATION */
import {
  mountReferenceMap
} from '../../modules/visualization/map2d/map.js';

/* D10-C STEP 10.5.4 DETAIL INTEGRATION */
import {
  mountDetail
} from './components/detail.js';

/* D10-C STEP 10.5.3 CATALOG INTEGRATION */
import {
  mountCatalog
} from './components/catalog.js';

/* D10-C STEP 10.5.2 FILTER INTEGRATION */
import {
  mountFilters
} from './components/filters.js';

import {
  createDataContext
} from '../data/dataContext.js';

import {
  renderStatistics
} from './components/statistics.js';


const $ = id => document.getElementById(id);

let context = null;
let filterComponent = null;
let catalogComponent = null;
let detailComponent = null;
let mapComponent = null;

let unsubscribe = null;

let initialized = false;


function showStatus(message, error = false) {

  const target = $('app-status');

  target.textContent = message;

  target.classList.toggle('error', error);

}


function render() {

  filterComponent?.render();
  catalogComponent?.render();
  detailComponent?.render();
  mapComponent?.render();

  const state = context.getState();

  const statistics = context.getStatistics();

  renderStatistics(
    $('statistics'),
    statistics
  );

  $('dataset-scope').value = state.datasetScope;

  $('map-summary').textContent =
    `${statistics.stone_mapped} 条当前筛选范围石刻地图资格记录` +
    ` · ${statistics.coordinate_groups} 个唯一坐标组`;

  for (const mode of ['2d', '3d']) {

    const active = state.viewMode === mode;

    const button = $(`mode-${mode}`);

    button.classList.toggle('active', active);

    button.setAttribute(
      'aria-pressed',
      String(active)
    );

  }



}


function safeDispatch(type, payload) {

  try {

    context.dispatch({
      type,
      payload
    });

  } catch (error) {

    showStatus(
      `操作失败：${error.message}`,
      true
    );

  }

}


function bindEvents() {

  $('dataset-scope').addEventListener(
    'change',
    event => {

      safeDispatch(
        'SET_SCOPE',
        event.target.value
      );

    }
  );

  for (const mode of ['2d', '3d']) {

    $(`mode-${mode}`).addEventListener(
      'click',
      () => {

        safeDispatch(
          'SET_VIEW_MODE',
          mode
        );

      }
    );

  }

}


function showRetry(error) {

  showStatus(
    `数据库加载失败：${error.code || ''} ${error.message}`,
    true
  );

  const retry = document.createElement('button');

  retry.type = 'button';

  retry.className = 'retry-button';

  retry.textContent = '重新加载数据库';

  retry.addEventListener(
    'click',
    () => window.location.reload(),
    { once: true }
  );

  $('app-status').append(retry);

}


async function initialize() {

  if (initialized) {
    return;
  }

  try {

    context = await createDataContext({

      baseUrl: '/__d10_runtime/'

    });

    filterComponent = mountFilters(
      $('filters-panel'),
      context
    );

    catalogComponent = mountCatalog(
      $('catalog-panel'),
      context
    );

    detailComponent = mountDetail(
      $('detail-panel'),
      context
    );

    render();

    bindEvents();

    unsubscribe = context.subscribe(render);

    initialized = true;

    $('application').hidden = false;

    mapComponent = mountReferenceMap(
      $('map-container'),
      context
    );

    showStatus(

      `真实数据库已就绪 · ` +

      `${context.manifest.counts.records} 条全域目录 · ` +

      `${context.manifest.counts.sites} 个参照景点 · ` +

      context.manifest.version

    );

  } catch (error) {

    if (unsubscribe) {
      unsubscribe();
      unsubscribe = null;
    }

    $('application').hidden = true;

    showRetry(error);

    console.error(error);

  }

}

initialize();
