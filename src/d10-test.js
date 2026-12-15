import './d10-test.css';

import {
  createDataContext
} from './data/dataContext.js';

const $ = id => document.getElementById(id);

const PAGE_SIZE = 20;

const requests = [];

let context;

let page = 0;

let detailToken = 0;

let renderedSourceId = undefined;


function element(tag, text, className) {

  const node = document.createElement(tag);

  if (text !== undefined) {
    node.textContent = String(text);
  }

  if (className) {
    node.className = className;
  }

  return node;

}


function showStatus(message, error = false) {

  $('status').textContent = message;

  $('status').classList.toggle(
    'error',
    error
  );

}


async function monitoredFetch(url, options) {

  const entry = {
    resource: url,
    status: 'loading'
  };

  requests.push(entry);

  renderRequests();

  try {

    const response = await fetch(url, options);

    entry.status = response.status;

    return response;

  } catch (error) {

    entry.status = 'network_error';

    throw error;

  } finally {

    renderRequests();

  }

}


function renderRequests() {

  $('requests').textContent = JSON.stringify(
    requests,
    null,
    2
  );

}


function dispatch(type, payload) {

  context.dispatch({
    type,
    payload
  });

}


function updateFilters(patch) {

  page = 0;

  dispatch('SET_FILTERS', patch);

}


function renderStats() {

  const values = context.getStatistics();

  const metrics = [

    ['目录记录', values.catalog_records],

    ['石刻地图资格', values.stone_mapped],

    ['可靠参照高程', values.reliable_elevation],

    ['关联景点', values.mapped_sites],

    ['唯一坐标组', values.coordinate_groups],

    ['待复核记录', values.review_required]

  ];

  const nodes = metrics.map(([label, value]) => {

    const card = element('div', undefined, 'metric');

    card.append(

      element('span', label, 'muted'),

      element('strong', value.toLocaleString())

    );

    return card;

  });

  $('stats').replaceChildren(...nodes);

}


const FILTERS = [

  ['periods', '朝代'],

  ['scripts', '书体'],

  ['objectTypes', '对象类型'],

  ['contentTypes', '内容类别'],

  ['regions', '研究区域'],

  ['coordGrades', '坐标等级']

];


function renderFilterOptions() {

  const options = context.getFilterOptions();

  const state = context.getState();

  const wrapper = $('filter-options');

  wrapper.replaceChildren();

  for (const [key, label] of FILTERS) {

    const title = element('label', label);

    title.htmlFor = `filter-${key}`;

    const select = element('select');

    select.id = `filter-${key}`;

    select.append(
      new Option('全部' + label, '')
    );

    for (const value of options[key]) {

      select.append(
        new Option(value, value)
      );

    }

    select.value = state.filters[key][0] ?? '';

    select.addEventListener('change', () => {

      updateFilters({

        [key]: select.value ? [select.value] : []

      });

    });

    wrapper.append(title, select);

  }

}


function syncControls() {

  const state = context.getState();

  $('scope').value = state.datasetScope;

  $('search').value = state.filters.search;

  const range = state.filters.elevationRange;

  $('elevation-min').value = range?.[0] ?? '';

  $('elevation-max').value = range?.[1] ?? '';

  $('view-2d').classList.toggle(
    'active',
    state.viewMode === '2d'
  );

  $('view-3d').classList.toggle(
    'active',
    state.viewMode === '3d'
  );

}


function renderRecords() {

  const rows = context.getFilteredRecords();

  const totalPages = Math.max(

    1,

    Math.ceil(rows.length / PAGE_SIZE)

  );

  page = Math.min(page, totalPages - 1);

  const current = rows.slice(

    page * PAGE_SIZE,

    (page + 1) * PAGE_SIZE

  );

  const selected =
    context.getState().selectedSourceId;

  $('result-count').textContent =
    `当前筛选结果：${rows.length} 条`;

  const items = current.map(record => {

    const button = element(
      'button',
      undefined,
      'record'
    );

    button.classList.toggle(

      'active',

      record.source_id === selected

    );

    button.append(

      element('strong', record.name),

      element(
        'span',
        [
          record.dynasty,
          record.object_type,
          record.coord_grade
        ].join(' · ')
      )

    );

    button.addEventListener('click', () => {

      dispatch(
        'SELECT_SOURCE',
        record.source_id
      );

    });

    return button;

  });

  if (!items.length) {

    items.push(
      element('p', '没有符合条件的记录。', 'muted')
    );

  }

  $('records').replaceChildren(...items);

  $('page-info').textContent =
    `${page + 1} / ${totalPages}`;

  $('prev').disabled = page === 0;

  $('next').disabled = page >= totalPages - 1;

}


function fieldTable(fields) {

  const table = element('dl', undefined, 'fields');

  for (const [label, value] of fields) {

    table.append(

      element('dt', label),

      element(
        'dd',
        value === null ||
        value === undefined ||
        value === ''
          ? '未详'
          : value
      )

    );

  }

  return table;

}


function textSection(title, text) {

  const section = element(
    'section',
    undefined,
    'text-section'
  );

  section.append(

    element('h3', title),

    element('p', text || '暂无相关资料。')

  );

  return section;

}


async function renderDetail(force = false) {

  const record = context.getSelectedRecord();

  const id = record?.source_id ?? null;

  if (!force && renderedSourceId === id) {
    return;
  }

  renderedSourceId = id;

  const token = ++detailToken;

  const target = $('detail');

  if (!record) {

    target.textContent = '请选择一条目录记录。';

    return;

  }

  target.replaceChildren(

    element('h2', record.name, 'record-title'),

    fieldTable([

      ['来源编号', record.source_id],

      ['永久碑刻编号', record.inscription_id],

      ['朝代', record.dynasty],

      ['书体', record.script],

      ['对象类型', record.object_type],

      ['内容类别', record.content_type],

      ['原始纪年', record.date_raw],

      ['研究区域', record.study_region],

      ['坐标等级', record.coord_grade],

      ['原刻候选',
        context.isExtantCandidate(id) ? '是' : '否'],

      ['空间复核',
        record.review_required ? '待复核' : '未标记待复核']

    ])

  );

  const cultureBox = element(
    'div',
    '正在加载文化档案……'
  );

  target.append(cultureBox);

  try {

    const culture = await context.getCulture(id);

    if (token !== detailToken) {
      return;
    }

    if (!culture) {

      cultureBox.textContent =
        '当前记录暂无 D10 文化增补资料。';

      return;

    }

    cultureBox.replaceChildren(

      textSection(
        '经校勘原文',
        culture.original_text
      ),

      textSection(
        '官网录文',
        culture.transcription
      ),

      textSection(
        '整理者现代释读',
        culture.interpretation
      ),

      textSection(
        '历史背景',
        culture.historical_background
      ),

      fieldTable([

        ['文字审核状态', culture.review_status],

        ['来源证据编号', culture.evidence_source_id]

      ]),

      element(
        'p',
        '本地研究资料，尚未获得公开发布确认。',
        'muted'
      )

    );

  } catch (error) {

    if (token !== detailToken) {
      return;
    }

    const retry = element('button', '重试文化档案');

    retry.addEventListener('click', () => {

      renderDetail(true);

    });

    cultureBox.replaceChildren(

      element(
        'p',
        `文化档案加载失败：${error.message}`,
        'muted'
      ),

      retry

    );

  }

}


function renderSite() {

  const site = context.getSelectedSite();

  const target = $('site-detail');

  if (!site) {

    target.textContent = '尚未选择景点。';

    return;

  }

  const related = context.getSiteRecords(
    site.site_id
  );

  const reliable =
    site.reliable_for_elevation === true;

  const hasCoordinates =
    Number.isFinite(site.lon) &&
    Number.isFinite(site.lat);

  target.replaceChildren(

    element('h3', site.standard_name || site.name),

    fieldTable([

      ['景点编号', site.site_id],

      ['坐标等级', site.coord_grade],

      ['参照坐标',

        hasCoordinates

          ? `${site.lon}, ${site.lat}`

          : '无有效坐标'

      ],

      ['参照高程',

        reliable

          ? `${site.elevation_m} m`

          : '不可用于可靠高程分析'

      ],

      ['高程基准', site.vertical_datum],

      ['当前筛选范围关联记录', related.length]

    ]),

    element(
      'p',
      '以上数据描述参照景点，不代表碑刻单体精确位置。',
      'muted'
    )

  );

}


function render() {

  renderStats();

  syncControls();

  renderFilterOptions();

  renderRecords();

  renderDetail();

  renderSite();

  $('state').textContent = JSON.stringify(

    context.getState(),

    null,

    2

  );

}


function bindEvents() {

  $('scope').addEventListener('change', event => {

    page = 0;

    dispatch('SET_SCOPE', event.target.value);

  });

  $('search').addEventListener('input', event => {

    updateFilters({
      search: event.target.value
    });

  });

  $('reset').addEventListener('click', () => {

    page = 0;

    dispatch('RESET_FILTERS');

  });

  $('prev').addEventListener('click', () => {

    page--;

    renderRecords();

  });

  $('next').addEventListener('click', () => {

    page++;

    renderRecords();

  });

  $('apply-elevation').addEventListener('click', () => {

    const min = $('elevation-min').value;

    const max = $('elevation-max').value;

    if (min === '' && max === '') {

      updateFilters({
        elevationRange: null
      });

      return;

    }

    if (
      min === '' ||
      max === '' ||
      !Number.isFinite(Number(min)) ||
      !Number.isFinite(Number(max)) ||
      Number(min) > Number(max)
    ) {

      showStatus('请输入有效的最低及最高高程。', true);

      return;

    }

    updateFilters({

      elevationRange: [
        Number(min),
        Number(max)
      ]

    });

    showStatus('可靠参照高程筛选已应用。');

  });

  for (const mode of ['2d', '3d']) {

    $(`view-${mode}`).addEventListener('click', () => {

      dispatch('SET_VIEW_MODE', mode);

    });

  }

  $('load-geojson').addEventListener(
    'click',
    async () => {

      $('load-geojson').disabled = true;

      $('geojson-status').textContent =
        '正在校验 GeoJSON……';

      try {

        const data = await context.loadGeoJSON();

        $('geojson-status').textContent =
          `加载成功：${data.features.length} 个参照景点要素。`;

      } catch (error) {

        $('geojson-status').textContent =
          `加载失败：${error.message}`;

      } finally {

        $('load-geojson').disabled = false;

      }

    }
  );

}


async function main() {

  try {

    context = await createDataContext({

      baseUrl: '/__d10_runtime/',

      fetchImpl: monitoredFetch

    });

    bindEvents();

    context.subscribe(render);

    $('workspace').hidden = false;

    render();

    showStatus(

      `真实数据加载成功：` +

      `${context.manifest.counts.records} 条目录，` +

      `${context.manifest.counts.sites} 个参照景点。` +

      ` · ${context.manifest.version}`

    );

  } catch (error) {

    showStatus(

      `数据加载失败：${error.code || ''} ${error.message}`,

      true

    );

    console.error(error);

  }

}

main();
