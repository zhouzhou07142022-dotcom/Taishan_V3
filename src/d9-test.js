import {
  isInScope,
  isStoneMapEligible,
  hasReliableReferenceElevation
} from './core/dataPolicy.js';

import { createStore } from './state/store.js';
import { EVENTS, createEvent } from './core/events.js';

const $ = id => document.getElementById(id);

function text(id, value) {
  $(id).textContent = String(value);
}

async function init() {
  const response = await fetch(
    './local_resources/d9-fixtures.json'
  );

  if (!response.ok) {
    throw new Error(`Fixture HTTP ${response.status}`);
  }

  const fixture = await response.json();
  const { records, sites, cases } = fixture;

  const sitesById = new Map(
    sites.map(s => [s.site_id, s])
  );

  const recordsById = new Map(
    records.map(r => [r.source_id, r])
  );

  const candidateIds = new Set(
    fixture.extantCandidateIds
  );

  const store = createStore({ records, sites });

  const dispatch = (type, payload = {}) =>
    store.dispatch(
      createEvent(type, payload, 'd9-test')
    );

  const siteOf = r => sitesById.get(r.site_id);

  function selectRecord(id) {
    dispatch(EVENTS.SELECT_RECORD, {
      source_id: id
    });
  }

  for (const dynasty of [...new Set(
    records.map(r => r.dynasty).filter(Boolean)
  )].sort()) {
    const option = document.createElement('option');
    option.value = dynasty;
    option.textContent = dynasty;
    $('period').append(option);
  }

  function filtered(state) {
    const q = state.filters.search.trim().toLowerCase();

    return records.filter(r => {
      if (!isInScope(
        r,
        state.datasetScope,
        candidateIds
      )) return false;

      if (
        state.filters.periods.length &&
        !state.filters.periods.includes(r.dynasty)
      ) return false;

      const searchable = [
        r.name,
        r.source_id,
        r.inscription_id
      ].filter(Boolean).join(' ').toLowerCase();

      return !q || searchable.includes(q);
    });
  }

  function renderDetail(record) {
    const detail = $('detail');
    detail.replaceChildren();

    if (!record) {
      detail.textContent = '请选择一条目录记录。';
      return;
    }

    const site = siteOf(record);
    const heading = document.createElement('h3');
    heading.textContent = record.name;
    detail.append(heading);

    const rows = [
      ['目录编号', record.source_id],
      ['永久编号', record.inscription_id],
      ['朝代', record.dynasty],
      ['书体', record.script],
      ['对象类型', record.object_type],
      ['内容类型', record.content_type],
      ['研究区域', record.study_region],
      ['关联景点', site?.standard_name],
      ['景点编号', record.site_id],
      ['坐标等级', record.coord_grade],
      ['原始空间资格', record.map_eligible ? '是' : '否'],
      ['石刻地图资格',
        isStoneMapEligible(record, site) ? '是' : '否'],
      ['参照经纬度',
        site?.lon != null && site?.lat != null
          ? `${site.lon}, ${site.lat}`
          : null],
      ['可靠参照高程',
        hasReliableReferenceElevation(record, site)
          ? `${site.elevation_m} m`
          : '不可用于可靠高程分析'],
      ['对象核查状态', record.independent_object_status]
    ];

    for (const [label, value] of rows) {
      const row = document.createElement('div');
      row.className = 'detail-row';

      const key = document.createElement('span');
      key.textContent = label;

      const val = document.createElement('span');
      val.textContent = value ?? '未提供';

      row.append(key, val);
      detail.append(row);
    }
  }

  function render(state) {
    const visible = filtered(state);

    const mapped = visible.filter(r =>
      isStoneMapEligible(r, siteOf(r))
    );

    const reliable = visible.filter(r =>
      hasReliableReferenceElevation(r, siteOf(r))
    );

    text('total', visible.length);
    text('mapped', mapped.length);
    text('elevation', reliable.length);

    text('sites', new Set(
      mapped.map(r => r.site_id)
    ).size);

    $('scope').value = state.datasetScope;
    $('search').value = state.filters.search;
    $('period').value = state.filters.periods[0] ?? '';

    const list = $('list');
    list.replaceChildren();

    if (!visible.length) {
      list.textContent = '没有符合条件的记录。';
    }

    for (const record of visible) {
      const button = document.createElement('button');
      button.className = 'record';

      if (record.source_id === state.selectedSourceId) {
        button.classList.add('active');
      }

      button.textContent = record.name;

      const meta = document.createElement('small');
      meta.textContent = [
        record.dynasty,
        record.object_type,
        record.coord_grade
      ].filter(Boolean).join(' · ');

      button.append(meta);
      button.onclick = () =>
        selectRecord(record.source_id);

      list.append(button);
    }

    const selected = visible.find(r =>
      r.source_id === state.selectedSourceId
    );

    renderDetail(selected);

    text('state', JSON.stringify(state, null, 2));

    $('mode2d').classList.toggle(
      'active', state.viewMode === '2d'
    );

    $('mode3d').classList.toggle(
      'active', state.viewMode === '3d'
    );
  }

  function changeFilters(patch) {
    dispatch(EVENTS.CHANGE_FILTERS, { patch });

    const state = store.getState();

    if (
      state.selectedSourceId &&
      !filtered(state).some(r =>
        r.source_id === state.selectedSourceId
      )
    ) {
      dispatch(EVENTS.CLEAR_SELECTION);
    }
  }

  $('scope').onchange = e => {
    dispatch(EVENTS.CHANGE_SCOPE, {
      scope: e.target.value
    });
  };

  $('search').oninput = e =>
    changeFilters({ search: e.target.value });

  $('period').onchange = e =>
    changeFilters({
      periods: e.target.value ? [e.target.value] : []
    });

  $('reset').onclick = () =>
    dispatch(EVENTS.RESET_FILTERS);

  $('mode2d').onclick = () =>
    dispatch(EVENTS.CHANGE_VIEW, { mode: '2d' });

  $('mode3d').onclick = () =>
    dispatch(EVENTS.CHANGE_VIEW, { mode: '3d' });

  for (const [label, id] of Object.entries(cases)) {
    if (!recordsById.has(id)) continue;

    const button = document.createElement('button');
    button.className = 'case';
    button.textContent = label;

    button.onclick = () => {
      dispatch(EVENTS.CHANGE_SCOPE, { scope: 'full' });
      dispatch(EVENTS.RESET_FILTERS);
      selectRecord(id);
    };

    $('cases').append(button);
  }

  store.subscribe(render);
  render(store.getState());

  text(
    'status',
    `真实样本加载成功：${records.length} 条目录记录，` +
    `${sites.length} 个参照景点`
  );

  console.log('D9 REAL DATA PAGE READY', fixture.expected);
}

init().catch(error => {
  text('status', `数据加载失败：${error.message}`);
  console.error(error);
});
