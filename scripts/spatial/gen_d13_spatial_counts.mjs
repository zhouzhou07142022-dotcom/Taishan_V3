/**
 * D13-B 空间计数快照生成器（gen_d13_spatial_counts.mjs，D14 RC2 主题数据更新版）
 *
 * 读取 D14_B/data/spatial/crossfilter/spatial_model.json，调用 modules/spatial/crossfilter/index.js
 * 的纯函数生成 docs/B_D13_spatial_counts.json：
 *   - 三种 datasetScope 基线计数（含逐热点 46 组、逐站点明细、可靠性点分布）
 *   - 规范化筛选 case（单维/复合/年份/高程区间/主题 F22 T01）与关键热点/站点抽查
 *   - 选中对象派生样例（source / site / hotspot / 未知 / 未落图 / 无选择）
 *   - 2D/3D 视角不变性（counts 与 selection 去掉 view_mode 后深度相等）
 *   - 地图展示集 vs 可靠高程子集的口径与差值（含 full 范围热点覆盖缺口）
 *   - 主题标签 fixture（内存克隆中先清空生产标签再注入 3 条，仅验证 OR/fixture 通路，不写回模型文件）
 * 输出为确定性 JSON（固定日期，无随机/时间戳），不修改任何输入文件。
 */
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import * as cf from '../../modules/spatial/crossfilter/index.js';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const PKG = path.resolve(__dirname, '../..');
const MODEL_PATH = path.join(PKG, 'data', 'spatial', 'crossfilter', 'spatial_model.json');
const OUT_PATH = path.join(PKG, 'docs', 'B_D13_spatial_counts.json');

const DATE = '2026-12-20';
const COUNTS_VERSION = 'B_D13_spatial_counts_v1.1';
const RELEASE = 'B_D14_v1.1';

const sha256 = (buf) => crypto.createHash('sha256').update(buf).digest('hex');
const clone = (v) => JSON.parse(JSON.stringify(v));
const sortKeys = (v) => {
  if (Array.isArray(v)) return v.map(sortKeys);
  if (v && typeof v === 'object') {
    const o = {};
    for (const k of Object.keys(v).sort()) o[k] = sortKeys(v[k]);
    return o;
  }
  return v;
};
const canonical = (v) => JSON.stringify(sortKeys(v));

function stripViewMode(sel) {
  return JSON.parse(JSON.stringify(sel));
}

const modelBuf = fs.readFileSync(MODEL_PATH);
const modelSha = sha256(modelBuf);
const model = JSON.parse(modelBuf.toString('utf8'));
const validation = cf.validateSpatialModel(model);
if (!validation.ok) {
  throw new Error(`spatial_model 校验失败: ${validation.errors.slice(0, 5).join('; ')}`);
}

const SCOPES = ['central', 'full', 'extant_candidates'];

/* ------------------------------------------------------------------ */
/* 1. 范围基线（完整 counts）                                           */
/* ------------------------------------------------------------------ */
const scopeBaselines = {};
for (const scope of SCOPES) {
  scopeBaselines[scope] = cf.computeSpatialCounts(model, { datasetScope: scope, viewMode: '2d' });
}

/* ------------------------------------------------------------------ */
/* 2. 筛选 case                                                         */
/* ------------------------------------------------------------------ */
const FILTER_CASES = [
  { case_id: 'F01', title: 'central · periods=["唐"]', datasetScope: 'central', filters: { periods: ['唐'] } },
  { case_id: 'F02', title: 'central · periods=["清"]', datasetScope: 'central', filters: { periods: ['清'] } },
  { case_id: 'F03', title: 'central · periods=["唐","宋"]（同维并集）', datasetScope: 'central', filters: { periods: ['唐', '宋'] } },
  { case_id: 'F04', title: 'central · search="岱庙"（景点名）', datasetScope: 'central', filters: { search: '岱庙' } },
  { case_id: 'F05', title: 'central · search="  TSGW_322517_A2429 "（规范化含首尾空白）', datasetScope: 'central', filters: { search: '  TSGW_322517_A2429 ' } },
  { case_id: 'F06', title: 'central · yearRange=[618,907]（唐纪年区间）', datasetScope: 'central', filters: { yearRange: [618, 907] } },
  { case_id: 'F07', title: 'central · yearRange=[1900,2000]', datasetScope: 'central', filters: { yearRange: [1900, 2000] } },
  { case_id: 'F08', title: 'central · regions=["岱顶及南天门"]', datasetScope: 'central', filters: { regions: ['岱顶及南天门'] } },
  { case_id: 'F09', title: 'central · regions=["岱顶及南天门"] + periods=["清"]（跨维 AND）', datasetScope: 'central', filters: { regions: ['岱顶及南天门'], periods: ['清'] } },
  { case_id: 'F10', title: 'central · regions=["岱庙"] + periods=["明","清"] + objectTypes=["碑碣"]', datasetScope: 'central', filters: { regions: ['岱庙'], periods: ['明', '清'], objectTypes: ['碑碣'] } },
  { case_id: 'F11', title: 'central · objectTypes=["摩崖题刻"] + scripts=["楷书"]', datasetScope: 'central', filters: { objectTypes: ['摩崖题刻'], scripts: ['楷书'] } },
  { case_id: 'F12', title: 'central · contentTypes=["诗文"]', datasetScope: 'central', filters: { contentTypes: ['诗文'] } },
  { case_id: 'F13', title: 'central · coordGrades=["C"]（记录级坐标等级）', datasetScope: 'central', filters: { coordGrades: ['C'] } },
  { case_id: 'F14', title: 'central · coordGrades=["D"]（无有效坐标，展示集为 0）', datasetScope: 'central', filters: { coordGrades: ['D'] } },
  { case_id: 'F15', title: 'central · periods=["清"] + coordGrades=["C"] + contentTypes=["建修"]', datasetScope: 'central', filters: { periods: ['清'], coordGrades: ['C'], contentTypes: ['建修'] } },
  { case_id: 'F16', title: 'central · elevationRange=[200,400]（仅可靠高程记录命中）', datasetScope: 'central', filters: { elevationRange: [200, 400] } },
  { case_id: 'F17', title: 'central · elevationRange=[1500,2000]', datasetScope: 'central', filters: { elevationRange: [1500, 2000] } },
  { case_id: 'F18', title: 'central · elevationRange=[0,5000]（覆盖全部可靠高程）', datasetScope: 'central', filters: { elevationRange: [0, 5000] } },
  { case_id: 'F19', title: 'full · periods=["唐"]', datasetScope: 'full', filters: { periods: ['唐'] } },
  { case_id: 'F20', title: 'extant_candidates · periods=["唐"]', datasetScope: 'extant_candidates', filters: { periods: ['唐'] } },
  { case_id: 'F21', title: 'full · periods=["唐"] + regions=["岱顶及南天门"]', datasetScope: 'full', filters: { periods: ['唐'], regions: ['岱顶及南天门'] } },
  { case_id: 'F22', title: 'central · themes=["T01"]（生产模型 1047 条 approved 标签中的 T01，应为非零）', datasetScope: 'central', filters: { themes: ['T01'] } },
];

const HOTSPOT_HIGHLIGHTS = ['HS01', 'HS03', 'HS09'];
const SITE_HIGHLIGHTS = ['S001', 'G057'];

function compactState(state) {
  return {
    datasetScope: state.datasetScope,
    viewMode: state.viewMode || '2d',
    filters: state.filters || {},
    selectedSourceId: state.selectedSourceId || null,
    selectedInscriptionId: state.selectedInscriptionId || null,
    selectedSiteId: state.selectedSiteId || null,
  };
}

function highlights(counts) {
  const hg = {};
  for (const id of HOTSPOT_HIGHLIGHTS) {
    const g = counts.hotspot_groups.find((x) => x.hotspot_id === id);
    hg[id] = g ? {
      count: g.count,
      class: g.class,
      reliable_elevation_count: g.reliable_elevation_count,
      static_count: g.static_count,
      static_class: g.static_class,
      delta_vs_static: g.delta_vs_static,
    } : null;
  }
  const sited = {};
  for (const id of SITE_HIGHLIGHTS) {
    const s = counts.sites_breakdown.find((x) => x.site_id === id);
    sited[id] = s ? { count: s.count, reliable_elevation_count: s.reliable_elevation_count } : { count: 0, reliable_elevation_count: 0 };
  }
  return { hotspots: hg, sites: sited };
}

const filterCases = FILTER_CASES.map((c) => {
  const state = compactState({ datasetScope: c.datasetScope, filters: c.filters });
  const shared = { datasetScope: state.datasetScope, filters: state.filters, viewMode: '2d' };
  const full = cf.computeSpatialCounts(model, shared);
  const compact = cf.computeSpatialCounts(model, shared, { compact: true });
  return {
    case_id: c.case_id,
    title: c.title,
    state,
    counts: compact,
    highlights: highlights(full),
    matched_source_ids: cf.filterSpatialRecords(model, shared).map((r) => r.source_id),
  };
});

/* ------------------------------------------------------------------ */
/* 3. 选中派生样例                                                      */
/* ------------------------------------------------------------------ */
const SELECTION_CASES = [
  { case_id: 'SEL01', title: 'A2429 选中（central 基线）', state: { datasetScope: 'central', filters: {}, selectedSourceId: 'TSGW_322517_A2429' } },
  { case_id: 'SEL02', title: 'A2429 选中 + periods=["唐"]（不匹配筛选）', state: { datasetScope: 'central', filters: { periods: ['唐'] }, selectedSourceId: 'TSGW_322517_A2429' } },
  { case_id: 'SEL03', title: 'A2429 选中（viewMode=3d，应与 SEL01 仅差 view_mode）', state: { datasetScope: 'central', filters: {}, selectedSourceId: 'TSGW_322517_A2429', viewMode: '3d' } },
  { case_id: 'SEL04', title: 'S001 站点选中（central 基线）', state: { datasetScope: 'central', filters: {}, selectedSiteId: 'S001' } },
  { case_id: 'SEL05', title: 'S001 站点选中 + periods=["唐"]', state: { datasetScope: 'central', filters: { periods: ['唐'] }, selectedSiteId: 'S001' } },
  { case_id: 'SEL06', title: 'S001 站点选中 + periods=["清"]', state: { datasetScope: 'central', filters: { periods: ['清'] }, selectedSiteId: 'S001' } },
  { case_id: 'SEL07', title: 'HS09 热点显式选中', state: { datasetScope: 'central', filters: {}, selectedHotspotId: 'HS09' } },
  { case_id: 'SEL08', title: 'G013 未落图站点选中', state: { datasetScope: 'central', filters: {}, selectedSiteId: 'G013' } },
  { case_id: 'SEL09', title: 'NOPE_404 未知 source_id 选中', state: { datasetScope: 'central', filters: {}, selectedSourceId: 'NOPE_404' } },
  { case_id: 'SEL10', title: '无选择', state: { datasetScope: 'central', filters: {} } },
  { case_id: 'SEL11', title: 'S001 站点选中（full 范围）', state: { datasetScope: 'full', filters: {}, selectedSiteId: 'S001' } },
  { case_id: 'SEL12', title: 'S001 站点选中（extant_candidates 范围）', state: { datasetScope: 'extant_candidates', filters: {}, selectedSiteId: 'S001' } },
  { case_id: 'SEL13', title: 'A2429 选中 + 显式 selectedSiteId=S001（source 优先于 site）', state: { datasetScope: 'central', filters: {}, selectedSourceId: 'TSGW_322517_A2429', selectedSiteId: 'S001' } },
];

const selectionCases = SELECTION_CASES.map((c) => {
  const state = {
    ...compactState(c.state),
    ...(c.state.selectedHotspotId ? { selectedHotspotId: c.state.selectedHotspotId } : {}),
  };
  const selection = cf.deriveSelection(model, {
    datasetScope: state.datasetScope,
    viewMode: state.viewMode,
    filters: state.filters,
    selectedSourceId: state.selectedSourceId,
    selectedSiteId: state.selectedSiteId,
    selectedHotspotId: c.state.selectedHotspotId || null,
  });
  return { case_id: c.case_id, title: c.title, state, selection };
});

/* ------------------------------------------------------------------ */
/* 4. 2D / 3D 视角不变性                                                */
/* ------------------------------------------------------------------ */
const INVARIANCE_STATES = [
  { id: 'central_base', datasetScope: 'central', filters: {} },
  { id: 'central_tang', datasetScope: 'central', filters: { periods: ['唐'] } },
  { id: 'full_base', datasetScope: 'full', filters: {} },
  { id: 'central_elev_range', datasetScope: 'central', filters: { elevationRange: [200, 400] } },
];
const viewModeInvariance = INVARIANCE_STATES.map((st) => {
  const c2 = cf.computeSpatialCounts(model, { ...st, viewMode: '2d' });
  const c3 = cf.computeSpatialCounts(model, { ...st, viewMode: '3d' });
  const c2s = { ...c2, view_mode: undefined };
  const c3s = { ...c3, view_mode: undefined };
  const countsEqual = canonical(c2s) === canonical(c3s);
  const selStates = [
    { selectedSourceId: 'TSGW_322517_A2429' },
    { selectedSiteId: 'S001' },
    { selectedHotspotId: 'HS09' },
  ];
  const selEqual = selStates.every((sel) => {
    const s2 = cf.deriveSelection(model, { ...st, ...sel, viewMode: '2d' });
    const s3 = cf.deriveSelection(model, { ...st, ...sel, viewMode: '3d' });
    const a = { ...s2, view_mode: undefined };
    const b = { ...s3, view_mode: undefined };
    return canonical(a) === canonical(b);
  });
  return {
    id: st.id,
    state: { datasetScope: st.datasetScope, filters: st.filters },
    counts_equal_ignoring_view_mode: countsEqual,
    selection_equal_ignoring_view_mode: selEqual,
    view_mode_echo: { '2d': c2.view_mode, '3d': c3.view_mode },
    summary_2d: {
      matched_records: c2.matched_records,
      display_records: c2.display_records,
      reliable_elevation_records: c2.reliable_elevation_records,
      sites: c2.sites,
      hotspot_total_records: c2.hotspot_total_records,
    },
    summary_3d: {
      matched_records: c3.matched_records,
      display_records: c3.display_records,
      reliable_elevation_records: c3.reliable_elevation_records,
      sites: c3.sites,
      hotspot_total_records: c3.hotspot_total_records,
    },
  };
});

/* ------------------------------------------------------------------ */
/* 5. 展示集 vs 可靠高程子集（含热点覆盖）                               */
/* ------------------------------------------------------------------ */
const displayVsReliable = SCOPES.map((scope) => {
  const c = scopeBaselines[scope];
  const display = c.display_records;
  const reliable = c.reliable_elevation_records;
  const hotspotReliable = c.hotspot_groups.reduce((s, g) => s + g.reliable_elevation_count, 0);
  const siteReliable = c.sites_breakdown.reduce((s, x) => s + x.reliable_elevation_count, 0);
  return {
    scope,
    scope_records: c.scope_counts.records,
    display_records: display,
    reliable_elevation_records: reliable,
    unreliable_elevation_records: display - reliable,
    excluded_not_display: c.matched_records - display,
    hotspot_total_records: c.hotspot_total_records,
    display_records_outside_hotspots: display - c.hotspot_total_records,
    reliable_elevation_records_in_hotspots: hotspotReliable,
    reliable_elevation_records_outside_hotspots: reliable - hotspotReliable,
    sites_breakdown_total_records: c.sites_breakdown.reduce((s, x) => s + x.count, 0),
    sites_breakdown_total_reliable: siteReliable,
  };
});

/* ------------------------------------------------------------------ */
/* 6. 主题标签：生产 1047 approved + 内存 fixture（清空后仅注入 3 条）    */
/* ------------------------------------------------------------------ */
const fixture = clone(model);
for (const r of fixture.records) r.theme_ids = [];
const centralDisplay = fixture.records.filter((r) => cf.isDisplayRecord(r) && cf.inScope(r, 'central'));
const fixturePlan = [
  { tags: ['T01'], index: 0 },
  { tags: ['T01', 'P02'], index: 1 },
  { tags: ['P02'], index: 2 },
];
const fixtureTargets = fixturePlan.map((p) => {
  const r = centralDisplay[p.index];
  r.theme_ids = [...p.tags];
  return { source_id: r.source_id, name: r.name, theme_ids: r.theme_ids };
});
const fixtureCases = [
  { filter: { themes: ['T01'] }, expected_matched: 2 },
  { filter: { themes: ['P02'] }, expected_matched: 2 },
  { filter: { themes: ['T01', 'P02'] }, expected_matched: 3 },
  { filter: { themes: ['T01'], periods: ['唐'] }, expected_matched: null },
].map((fc) => {
  const c = cf.computeSpatialCounts(fixture, { datasetScope: 'central', filters: fc.filter }, { compact: true });
  return {
    filter: fc.filter,
    counts: c,
    fixture_only: true,
    note: fc.expected_matched === null
      ? '主题与年代跨维 AND（fixture 仅注入前 3 条记录，唐筛选下结果由实际交集决定）'
      : `fixture 注入 3 条记录：T01→2，P02→2，T01|P02→3`,
  };
});
const fixtureOptions = cf.getFilterOptions(fixture, 'central');

/* ------------------------------------------------------------------ */
/* 7. 输出                                                               */
/* ------------------------------------------------------------------ */
const out = {
  version: COUNTS_VERSION,
  release: RELEASE,
  date: DATE,
  owner: 'B',
  stage: 'D14',
  contract_version: cf.CONTRACT_VERSION,
  crossfilter_version: cf.CROSSFILTER_VERSION,
  model_version: model.version,
  model: {
    path: 'D14_B/data/spatial/crossfilter/spatial_model.json',
    bytes: modelBuf.length,
    sha256: modelSha,
    validation,
  },
  generated_by: 'D14_B/scripts/spatial/gen_d13_spatial_counts.mjs（调用 modules/spatial/crossfilter/index.js 纯函数；不修改任何输入文件）',
  rules: {
    scope: model.rules.scope,
    map_display: model.rules.map_display,
    reliable_elevation: model.rules.reliable_elevation,
    periods: model.rules.periods,
    yearRange: model.rules.yearRange,
    themes: model.rules.themes,
    regions: model.rules.regions,
    coordGrades: model.rules.coordGrades,
    elevationRange: model.rules.elevationRange,
    search: model.rules.search,
    hotspot_note: 'hotspot 计数只统计有 hotspot_id 的展示记录；sites_breakdown 覆盖全部展示记录；hotspot 静态基线与 static_* 恒为 central 口径（890 条）。',
  },
  model_summary: model.summary,
  theme_status: model.theme_status,
  inputs: model.inputs,
  filter_options: Object.fromEntries(SCOPES.map((s) => [s, cf.getFilterOptions(model, s)])),
  scopes: Object.fromEntries(SCOPES.map((s) => [s, scopeBaselines[s]])),
  display_vs_reliable: {
    scopes: displayVsReliable,
    elevation_range_cases: filterCases
      .filter((c) => c.case_id === 'F16' || c.case_id === 'F17' || c.case_id === 'F18')
      .map((c) => ({
        case_id: c.case_id,
        state: c.state,
        matched_records: c.counts.matched_records,
        display_records: c.counts.display_records,
        reliable_elevation_records: c.counts.reliable_elevation_records,
        excluded_no_reliable_elevation: c.counts.excluded_no_reliable_elevation,
        excluded_out_of_elevation_range: c.counts.excluded_out_of_elevation_range,
      })),
  },
  filter_cases: filterCases,
  selection_cases: selectionCases,
  view_mode_invariance: {
    all_equal: viewModeInvariance.every((x) => x.counts_equal_ignoring_view_mode && x.selection_equal_ignoring_view_mode),
    cases: viewModeInvariance,
  },
  theme_fixture: {
    production_approved_count: model.theme_status.approved_count,
    production_pending_count: model.theme_status.pending_count,
    production_rejected_count: model.theme_status.rejected_count,
    production_themes_filter_result: filterCases.find((c) => c.case_id === 'F22').counts.matched_records,
    fixture_targets: fixtureTargets,
    fixture_cases: fixtureCases,
    fixture_filter_options_themes: fixtureOptions.themes,
    note: '仅在内存克隆模型上先清空全部 theme_ids、再向 3 条 central 展示记录注入 T01/P02 用于验证 OR/fixture 通路；不写回 spatial_model.json，生产模型仍为 1047 条 approved（772 个目录）、pending 98、rejected 2。',
  },
};

fs.mkdirSync(path.dirname(OUT_PATH), { recursive: true });
const text = JSON.stringify(out, null, 2) + '\n';
fs.writeFileSync(OUT_PATH, text, 'utf8');
console.log(`wrote ${path.relative(PKG, OUT_PATH).replace(/\\/g, '/')} (${Buffer.byteLength(text)} bytes)`);
console.log('model sha256', modelSha);
console.log('scopes', SCOPES.map((s) => {
  const c = scopeBaselines[s];
  return `${s}: matched=${c.matched_records} display=${c.display_records} reliable=${c.reliable_elevation_records} sites=${c.sites} hotspot=${c.hotspot_total_records}/${c.hotspot_groups_active} total=${c.hotspot_groups_total}`;
}).join(' | '));
console.log('filter_cases', filterCases.length, 'selection_cases', selectionCases.length, 'view_mode_all_equal', out.view_mode_invariance.all_equal);
