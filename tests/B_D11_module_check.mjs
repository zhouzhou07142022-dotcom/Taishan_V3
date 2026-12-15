// D11-B 空间专题图层模块独立测试（node --test）
// 运行：node --test tests/B_D11_module_check.mjs
// 说明：测试不依赖浏览器与网络；使用本地数据文件 + 小型 MapLibre 模拟对象。
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

import layers, {
  MODULE_ID, MODULE_VERSION, CONTRACT_VERSION, LAYER_IDS, TASK_CODES, STUDY_BOUNDS,
  DEFAULT_VIEW, DEFAULT_OPACITY, LAYER_MAP_IDS, CONTOUR_INTERVAL_M,
  joinUrl, getLayer, getLayerResource, validateLayersManifest, getViewshedVariants,
  resolveLayerTemplate, buildRasterSource, getDefaultLayerState, normalizeState,
  buildLayersStyle, fetchLayersData, computeHotspotCounts, summarizeHotspots,
  summarizeReliability, validateContours, validateHotspots, validateReliability,
  applyLayerState, applySelectionState, mount, registerLayers,
} from '../modules/spatial/layers/index.js';

const here = path.dirname(fileURLToPath(import.meta.url));
const layerFile = (rel) => path.join(here, '..', 'data', 'spatial', 'layers', rel);
const readJson = (rel) => JSON.parse(readFileSync(layerFile(rel), 'utf8'));

const manifest = readJson('manifest.json');
const contours = readJson('contours.geojson');
const hotspots = readJson('hotspots.geojson');
const reliability = readJson('location_reliability.geojson');
const hotspotSummary = readJson('hotspot_summary.json');
const DATA = { contours, hotspots, reliability, hotspotSummary };
const BASE = 'https://example.test/app/';

/* ------------------------------------------------------------------ */
/* 测试替身：MapLibre 最小模拟                                          */
/* ------------------------------------------------------------------ */
class FakePopup {
  constructor(opts) { this.opts = opts; this.removed = false; this.html = null; this.lngLat = null; }
  setLngLat(ll) { this.lngLat = ll; return this; }
  setHTML(html) { this.html = html; return this; }
  addTo(map) { this.map = map; map.popups.push(this); return this; }
  remove() { this.removed = true; }
}
class FakeControl { constructor(opts) { this.opts = opts; } }

class FakeMap {
  constructor(opts = {}) {
    this.opts = opts;
    this.sources = new Map();
    this.layers = new Map();
    if (opts.style && Array.isArray(opts.style.layers)) {
      for (const l of opts.style.layers) this.layers.set(l.id, l);
    }
    this.handlers = new Map();
    this.layoutProps = {};
    this.paintProps = {};
    this.filters = {};
    this.popups = [];
    this.controls = [];
    this.flyTos = [];
    this.removed = false;
    this.styleLoaded = true;
    this.queryImpl = () => [];
    this.failAddSource = null;
  }
  on(type, a, b) {
    const fn = typeof a === 'function' ? a : b;
    if (!this.handlers.has(type)) this.handlers.set(type, []);
    this.handlers.get(type).push(fn);
    return this;
  }
  off(type, a, b) {
    const fn = typeof a === 'function' ? a : b;
    const list = this.handlers.get(type) || [];
    const i = list.indexOf(fn);
    if (i >= 0) list.splice(i, 1);
    return this;
  }
  once(type, a, b) {
    const fn = typeof a === 'function' ? a : b;
    const wrap = (...args) => { this.off(type, wrap); fn(...args); };
    return this.on(type, wrap);
  }
  emit(type, ev) {
    for (const fn of [...(this.handlers.get(type) || [])]) fn(ev);
  }
  listenerCount(type) { return (this.handlers.get(type) || []).length; }
  addControl(c, pos) { this.controls.push({ c, pos }); return this; }
  addSource(id, src) {
    if (this.failAddSource) throw new Error(this.failAddSource);
    this.sources.set(id, src); return this;
  }
  getSource(id) { return this.sources.get(id); }
  removeSource(id) { this.sources.delete(id); return this; }
  addLayer(layer) { this.layers.set(layer.id, layer); return this; }
  getLayer(id) { return this.layers.get(id); }
  removeLayer(id) { this.layers.delete(id); return this; }
  setLayoutProperty(id, prop, val) {
    if (!this.layoutProps[id]) this.layoutProps[id] = {};
    this.layoutProps[id][prop] = val; return this;
  }
  setPaintProperty(id, prop, val) {
    if (!this.paintProps[id]) this.paintProps[id] = {};
    this.paintProps[id][prop] = val; return this;
  }
  setFilter(id, filter) { this.filters[id] = filter; return this; }
  queryRenderedFeatures(point, opts) { return this.queryImpl(point, opts); }
  getCanvas() { return { style: { cursor: '' } }; }
  flyTo(opts) { this.flyTos.push(opts); return this; }
  isStyleLoaded() { return this.styleLoaded; }
  remove() { this.removed = true; return this; }
}
const fakeMgl = {
  Map: FakeMap,
  Popup: FakePopup,
  NavigationControl: FakeControl,
  ScaleControl: FakeControl,
};
const fakeEl = () => ({ innerHTML: '', appendChild() {} });

/** 用真实数据启动一个已加载的 mount 实例 */
async function mountLoaded(state = {}, options = {}) {
  const dispatched = [];
  const el = fakeEl();
  const controller = mount(el, {
    manifest, data: DATA, maplibregl: fakeMgl, baseUrl: BASE, state, options,
    dispatch: (ev) => dispatched.push(ev),
  });
  const map = controller.map;
  map.emit('load');
  const ready = await controller.ready;
  return { controller, map, el, ready, dispatched };
}

/* ------------------------------------------------------------------ */
/* T01 模块常量与宿主契约                                               */
/* ------------------------------------------------------------------ */
test('T01 模块常量、任务编号与默认导出契约', () => {
  assert.equal(MODULE_ID, 'd11b-layers-module');
  assert.match(MODULE_VERSION, /^1\.0\.0/);
  assert.equal(CONTRACT_VERSION, '1.0.0-draft');
  assert.deepEqual(LAYER_IDS, ['elevation', 'slope', 'contours', 'hotspots', 'viewshed', 'location_reliability']);
  assert.deepEqual(TASK_CODES, {
    elevation: 'B03', slope: 'B04', contours: 'B05', hotspots: 'B06', viewshed: 'B07', location_reliability: 'B08',
  });
  assert.deepEqual(STUDY_BOUNDS, [117.06, 36.165, 117.16, 36.285]);
  assert.deepEqual(DEFAULT_VIEW.center, [117.105, 36.234]);
  assert.equal(DEFAULT_VIEW.zoom, 13.0);
  assert.equal(CONTOUR_INTERVAL_M, 25);
  for (const id of LAYER_IDS) {
    assert.equal(typeof DEFAULT_OPACITY[id], 'number');
    assert.ok(DEFAULT_OPACITY[id] >= 0 && DEFAULT_OPACITY[id] <= 1);
    assert.ok(Array.isArray(LAYER_MAP_IDS[id]));
  }
  assert.deepEqual(LAYER_MAP_IDS.viewshed, []);
  assert.deepEqual(LAYER_MAP_IDS.contours, ['d11b-contours-intermediate', 'd11b-contours-index']);
  // 宿主契约：default 导出与命名导出一致
  for (const k of ['mount', 'registerLayers', 'validateLayersManifest', 'buildLayersStyle', 'fetchLayersData']) {
    assert.equal(typeof layers[k], 'function');
  }
  assert.equal(joinUrl('', 'a/b.json'), 'a/b.json');
  assert.equal(joinUrl('https://x.test/base/', '/a/b.json'), 'https://x.test/base/a/b.json');
  assert.equal(joinUrl('https://x.test', 'https://cdn.test/t.png'), 'https://cdn.test/t.png');
});

/* ------------------------------------------------------------------ */
/* T02 manifest 读取与校验                                              */
/* ------------------------------------------------------------------ */
test('T02 manifest 校验（真实 manifest 通过，缺字段/错编号/错范围被拒）', () => {
  const v = validateLayersManifest(manifest);
  assert.equal(v.ok, true, JSON.stringify(v.errors));
  assert.equal(v.layerCount, 6);
  assert.equal(v.resourceCount, 23);
  assert.deepEqual(v.layerIds, LAYER_IDS);
  assert.deepEqual(v.taskCodes, ['B03', 'B04', 'B05', 'B06', 'B07', 'B08']);
  assert.equal(getLayer(manifest, 'viewshed').task_code, 'B07');
  assert.equal(getLayerResource(manifest, 'd11b-elevation-tiles').resource_type, 'thematic_layer');
  assert.equal(getLayerResource(manifest, 'd11b-elevation-bands-raster').resource_type, 'data');
  assert.throws(() => getLayer(manifest, 'nope'), /未找到图层/);
  assert.throws(() => getLayerResource(manifest, 'nope'), /未找到资源/);

  assert.equal(validateLayersManifest(null).ok, false);
  const noLayers = validateLayersManifest({ ...manifest, layers: [] });
  assert.equal(noLayers.ok, false);
  assert.ok(noLayers.errors.some((e) => e.includes('缺少图层')));
  const badBounds = structuredClone(manifest);
  badBounds.layers[0].bounds = [117.0, 36.0, 117.1, 36.1];
  const vb = validateLayersManifest(badBounds);
  assert.equal(vb.ok, false);
  assert.ok(vb.errors.some((e) => e.includes('bounds')));
  const badTask = structuredClone(manifest);
  badTask.layers[1].task_code = 'B99';
  assert.ok(validateLayersManifest(badTask).errors.some((e) => e.includes('task_code')));
  const badRes = structuredClone(manifest);
  delete badRes.resources[0].sha256;
  assert.ok(validateLayersManifest(badRes).errors.some((e) => e.includes('sha256')));
  const badRef = structuredClone(manifest);
  badRef.layers[0].resource_ids.push('missing_resource');
  assert.ok(validateLayersManifest(badRef).errors.some((e) => e.includes('未知资源')));
  const dup = structuredClone(manifest);
  dup.layers.push(structuredClone(dup.layers[0]));
  assert.ok(validateLayersManifest(dup).errors.some((e) => e.includes('重复')));
});

/* ------------------------------------------------------------------ */
/* T03 视点变体、模板解析与栅格源                                        */
/* ------------------------------------------------------------------ */
test('T03 视点变体与瓦片模板解析（B07 五视点）', () => {
  const variants = getViewshedVariants(manifest);
  assert.equal(variants.length, 5);
  const ids = variants.map((v) => v.viewpoint_id);
  assert.deepEqual([...ids].sort(), ['G046', 'S001', 'S010', 'S014', 'S018']);
  for (const v of variants) {
    assert.ok(v.layer_id.startsWith('viewshed_'));
    assert.match(v.tile_url_template, new RegExp(`viewshed/${v.viewpoint_id}/\\{z\\}/\\{x\\}/\\{y\\}\\.png`));
  }
  const def = resolveLayerTemplate(manifest, 'viewshed', { baseUrl: BASE });
  assert.equal(def, `${BASE}data/spatial/layers/viewshed/S018/{z}/{x}/{y}.png`);
  assert.match(resolveLayerTemplate(manifest, 'viewshed', { baseUrl: BASE, variantId: 'G046' }), /viewshed\/G046\//);
  assert.match(resolveLayerTemplate(manifest, 'viewshed', { baseUrl: BASE, state: { activeViewshed: 'S014' } }), /viewshed\/S014\//);
  assert.equal(resolveLayerTemplate(manifest, 'elevation', { baseUrl: BASE }), `${BASE}data/spatial/layers/elevation/{z}/{x}/{y}.png`);
  assert.throws(() => resolveLayerTemplate(manifest, 'hotspots', {}), /不是栅格瓦片图层|缺少/);

  const src = buildRasterSource(manifest, 'elevation', { baseUrl: BASE });
  assert.equal(src.type, 'raster');
  assert.deepEqual(src.tiles, [`${BASE}data/spatial/layers/elevation/{z}/{x}/{y}.png`]);
  assert.equal(src.tileSize, 256);
  assert.equal(src.minzoom, 11);
  assert.equal(src.maxzoom, 14);
  assert.deepEqual(src.bounds, STUDY_BOUNDS);
  assert.ok(src.attribution.length > 0);
  const vs = buildRasterSource(manifest, 'viewshed', { baseUrl: BASE, variantId: 'S010' });
  assert.match(vs.tiles[0], /viewshed\/S010\/\{z\}\/\{x\}\/\{y\}\.png$/);
});

/* ------------------------------------------------------------------ */
/* T04 状态默认值与归一化                                               */
/* ------------------------------------------------------------------ */
test('T04 默认状态与 normalizeState（默认全部隐藏、透明度夹取 0–1）', () => {
  const d = getDefaultLayerState(manifest);
  for (const id of LAYER_IDS) assert.equal(d.visible[id], false);
  assert.equal(d.activeViewshed, 'S018');
  assert.equal(d.selectedHotspotId, null);
  assert.equal(d.selectedSiteId, null);
  assert.deepEqual(d.opacity, DEFAULT_OPACITY);

  const n = normalizeState(manifest, {
    visible: { slope: 1, elevation: 0, bogus: true },
    opacity: { elevation: 2, slope: -1, viewshed: 0.4, contours: 'x' },
    activeViewshed: 'G046',
    selectedHotspotId: 'HS01',
  });
  assert.equal(n.visible.slope, true);
  assert.equal(n.visible.elevation, false);
  assert.equal(n.visible.hotspots, false);
  assert.equal('bogus' in n.visible, false);
  assert.equal(n.opacity.elevation, 1);
  assert.equal(n.opacity.slope, 0);
  assert.equal(n.opacity.viewshed, 0.4);
  assert.equal(n.opacity.contours, DEFAULT_OPACITY.contours);
  assert.equal(n.activeViewshed, 'G046');
  assert.equal(n.selectedHotspotId, 'HS01');
  assert.equal(n.selectedSiteId, null);
  // 输入对象不被修改
  const input = { visible: { slope: true } };
  normalizeState(manifest, input);
  assert.deepEqual(input, { visible: { slope: true } });
});

/* ------------------------------------------------------------------ */
/* T05 样式构建                                                         */
/* ------------------------------------------------------------------ */
test('T05 buildLayersStyle（10 源 / 14 图层 / 过滤与配色 / 状态联动）', () => {
  const style = buildLayersStyle(manifest, DATA, { baseUrl: BASE });
  const srcIds = Object.keys(style.sources).sort();
  assert.deepEqual(srcIds, [
    'd11b-contours', 'd11b-elevation', 'd11b-hotspots', 'd11b-location-reliability', 'd11b-slope',
    'd11b-viewshed-G046', 'd11b-viewshed-S001', 'd11b-viewshed-S010', 'd11b-viewshed-S014', 'd11b-viewshed-S018',
  ]);
  assert.equal(style.layers.length, 14);
  const byId = Object.fromEntries(style.layers.map((l) => [l.id, l]));
  assert.equal(byId['d11b-background'].type, 'background');
  assert.equal(byId['d11b-background'].paint['background-color'], manifest.basemap.background_color);
  // 默认隐藏
  for (const id of ['d11b-elevation', 'd11b-slope', 'd11b-contours-intermediate', 'd11b-contours-index',
    'd11b-hotspots-halo', 'd11b-hotspots-core', 'd11b-reliability-halo', 'd11b-reliability', 'd11b-viewshed-S018']) {
    assert.equal(byId[id].layout.visibility, 'none', id);
  }
  // 源数据挂接
  assert.equal(style.sources['d11b-contours'].type, 'geojson');
  assert.equal(style.sources['d11b-contours'].data.features.length, 410);
  assert.equal(style.sources['d11b-hotspots'].data.features.length, 46);
  assert.equal(style.sources['d11b-location-reliability'].data.features.length, 111);
  assert.equal(style.sources['d11b-elevation'].tiles[0], `${BASE}data/spatial/layers/elevation/{z}/{x}/{y}.png`);
  // 等高线分级样式
  assert.deepEqual(byId['d11b-contours-intermediate'].filter, ['==', ['get', 'kind'], 'intermediate']);
  assert.deepEqual(byId['d11b-contours-index'].filter, ['==', ['get', 'is_index'], true]);
  assert.equal(byId['d11b-contours-index'].paint['line-width'], 2.0);
  // 热点：等级配色 + 半径随记录数插值
  const core = byId['d11b-hotspots-core'];
  const colorExpr = JSON.stringify(core.paint['circle-color']);
  for (const hex of ['#dc2626', '#f97316', '#f59e0b', '#fbbf24', '#fde68a']) assert.ok(colorExpr.includes(hex));
  const radiusExpr = JSON.stringify(core.paint['circle-radius']);
  for (const n of ['"stone_mapped_records"', '60', '123']) assert.ok(radiusExpr.includes(n));
  assert.deepEqual(byId['d11b-hotspots-halo'].filter, ['==', ['get', 'hotspot_id'], '__none__']);
  // 可靠性：B 实心 / C 空心
  const rel = byId['d11b-reliability'];
  const relColor = JSON.stringify(rel.paint['circle-color']);
  assert.ok(relColor.includes('B_solid') && relColor.includes('#2dd4bf'));
  assert.ok(relColor.includes('C_hollow') && relColor.includes('#fbbf24'));
  const relStroke = JSON.stringify(rel.paint['circle-stroke-width']);
  assert.ok(relStroke.includes('1.5') && relStroke.includes('2'));
  assert.deepEqual(byId['d11b-reliability-halo'].filter, ['==', ['get', 'site_id'], '__none__']);

  // 状态联动
  const s2 = buildLayersStyle(manifest, DATA, {
    baseUrl: BASE, state: { visible: { elevation: true, slope: true, contours: true, hotspots: true, location_reliability: true, viewshed: true }, activeViewshed: 'G046', opacity: { hotspots: 0.5 } },
  });
  const b2 = Object.fromEntries(s2.layers.map((l) => [l.id, l]));
  assert.equal(b2['d11b-elevation'].layout.visibility, 'visible');
  assert.equal(b2['d11b-slope'].layout.visibility, 'visible');
  assert.equal(b2['d11b-contours-intermediate'].layout.visibility, 'visible');
  assert.equal(b2['d11b-contours-index'].layout.visibility, 'visible');
  assert.equal(b2['d11b-hotspots-core'].layout.visibility, 'visible');
  assert.equal(b2['d11b-reliability'].layout.visibility, 'visible');
  assert.equal(b2['d11b-viewshed-S018'].layout.visibility, 'none');
  assert.equal(b2['d11b-viewshed-G046'].layout.visibility, 'visible');
  assert.equal(b2['d11b-viewshed-S014'].layout.visibility, 'none');
  assert.equal(b2['d11b-hotspots-core'].paint['circle-opacity'], 0.9 * 0.5);
  assert.throws(() => buildLayersStyle(null, DATA, {}), /需要 manifest/);
});

/* ------------------------------------------------------------------ */
/* T06 等高线数据校验                                                   */
/* ------------------------------------------------------------------ */
test('T06 validateContours（真实 410 条通过；非法高程/坐标/退化线被拒）', () => {
  const r = validateContours(contours);
  assert.equal(r.ok, true, JSON.stringify(r.errors.slice(0, 3)));
  assert.equal(r.featureCount, 410);
  assert.equal(r.indexCount, 66);
  assert.equal(r.intermediateCount, 344);
  assert.equal(r.levelCount, 57);
  assert.equal(r.vertexCount, 19348);
  assert.equal(r.minElevation, 125);
  assert.equal(r.maxElevation, 1525);
  assert.equal(r.interval_m, 25);

  const base = () => ({
    type: 'FeatureCollection',
    features: [{
      type: 'Feature',
      properties: { contour_id: 'C0001', elevation_m: 200, kind: 'index', is_index: true },
      geometry: { type: 'LineString', coordinates: [[117.10, 36.20], [117.11, 36.21]] },
    }],
  });
  assert.equal(validateContours(base()).ok, true);
  const notMultiple = base(); notMultiple.features[0].properties.elevation_m = 210;
  assert.ok(validateContours(notMultiple).errors.some((e) => e.includes('25 m 整倍数')));
  const wrongIndex = base(); wrongIndex.features[0].properties.elevation_m = 250;
  wrongIndex.features[0].properties.is_index = true; wrongIndex.features[0].properties.kind = 'index';
  const wi = validateContours(wrongIndex);
  assert.equal(wi.ok, false);
  assert.equal(wi.indexCount, 0);
  assert.ok(wi.errors.some((e) => e.includes('is_index')));
  const swapped = base(); swapped.features[0].geometry.coordinates = [[36.2, 117.1], [36.21, 117.11]];
  assert.ok(validateContours(swapped).errors.some((e) => e.includes('坐标顺序')));
  const outside = base(); outside.features[0].geometry.coordinates = [[117.5, 36.2], [117.6, 36.21]];
  assert.ok(validateContours(outside).errors.some((e) => e.includes('超出研究区')));
  const degenerate = base(); degenerate.features[0].geometry.coordinates = [[117.10, 36.20]];
  assert.ok(validateContours(degenerate).errors.some((e) => e.includes('几何无效')));
  assert.equal(validateContours({ type: 'FeatureCollection', features: [] }).ok, true);
  assert.equal(validateContours(null).ok, false);
});

/* ------------------------------------------------------------------ */
/* T07 热点数据校验                                                     */
/* ------------------------------------------------------------------ */
test('T07 validateHotspots（真实 46 组通过；等级/排序/重复/越界被拒）', () => {
  const r = validateHotspots(hotspots);
  assert.equal(r.ok, true, JSON.stringify(r.errors.slice(0, 3)));
  assert.equal(r.featureCount, 46);
  const first = hotspots.features[0];
  assert.equal(first.properties.hotspot_id, 'HS01');
  assert.equal(first.properties.primary_site_id, 'S001');
  assert.equal(first.properties.stone_mapped_records, 123);
  assert.equal(first.properties.class, 5);

  const one = (over = {}) => ({
    type: 'FeatureCollection',
    features: [{
      type: 'Feature',
      properties: { hotspot_id: 'HX', primary_site_id: 'S000', stone_mapped_records: 12, class: 2, unique_objects: 12, unique_inscriptions: 12, rank: 1, ...over },
      geometry: { type: 'Point', coordinates: [117.10, 36.20] },
    }],
  });
  assert.equal(validateHotspots(one()).ok, true);
  assert.ok(validateHotspots(one({ class: 4 })).errors.some((e) => e.includes('等级')));
  assert.ok(validateHotspots(one({ stone_mapped_records: 0, class: 1 })).errors.some((e) => e.includes('记录数')));
  assert.ok(validateHotspots(one({ primary_site_id: '' })).errors.some((e) => e.includes('主站')));
  assert.ok(validateHotspots(one({ unique_objects: 5, unique_inscriptions: 9 })).errors.some((e) => e.includes('对象数')));
  const out = one(); out.features[0].geometry.coordinates = [118.0, 36.2];
  assert.ok(validateHotspots(out).errors.some((e) => e.includes('超出研究区')));
  const dup = one(); dup.features.push(structuredClone(dup.features[0]));
  assert.ok(validateHotspots(dup).errors.some((e) => e.includes('重复')));
  const unordered = one();
  unordered.features.push({ type: 'Feature', properties: { hotspot_id: 'HY', primary_site_id: 'S001', stone_mapped_records: 50, class: 4, unique_objects: 50, unique_inscriptions: 50, rank: 1 }, geometry: { type: 'Point', coordinates: [117.10, 36.20] } });
  unordered.features[0].properties.rank = 5;
  assert.ok(validateHotspots(unordered).errors.some((e) => e.includes('降序')));
  assert.equal(validateHotspots(null).ok, false);
});

/* ------------------------------------------------------------------ */
/* T08 定位可靠性数据校验与汇总                                         */
/* ------------------------------------------------------------------ */
test('T08 validateReliability / summarizeReliability（111 点，B 68 / C 43）', () => {
  const r = validateReliability(reliability);
  assert.equal(r.ok, true, JSON.stringify(r.errors.slice(0, 3)));
  assert.equal(r.featureCount, 111);
  const s = summarizeReliability(reliability);
  assert.equal(s.ok, true);
  assert.equal(s.featureCount, 111);
  assert.deepEqual(s.byClass, { B_solid: 68, C_hollow: 43 });
  assert.equal(Object.values(s.byGrade).reduce((a, b) => a + b, 0), 111);
  assert.ok(s.withElevation > 0 && s.withElevation <= 111);

  const pt = (over = {}) => ({
    type: 'FeatureCollection',
    features: [{
      type: 'Feature',
      properties: { site_id: 'S999', coord_grade: 'B', reliability_class: 'B_solid', symbol: 'solid_circle', coord_quality: 'surveyed', ...over },
      geometry: { type: 'Point', coordinates: [117.10, 36.20] },
    }],
  });
  assert.equal(validateReliability(pt()).ok, true);
  assert.equal(validateReliability(pt({ coord_grade: 'C', symbol: 'hollow_ring', reliability_class: 'C_hollow' })).ok, true);
  assert.ok(validateReliability(pt({ symbol: 'hollow_ring' })).errors.some((e) => e.includes('符号')));
  assert.ok(validateReliability(pt({ plotted: false })).errors.some((e) => e.includes('不应出现')));
  const out = pt(); out.features[0].geometry.coordinates = [117.9, 36.2];
  assert.ok(validateReliability(out).errors.some((e) => e.includes('超出研究区')));
  const dup = pt(); dup.features.push(structuredClone(dup.features[0]));
  assert.ok(validateReliability(dup).errors.some((e) => e.includes('重复')));
  assert.equal(validateReliability(null).ok, false);
  assert.equal(summarizeReliability(null).ok, false);
});

/* ------------------------------------------------------------------ */
/* T09 热点汇总纯函数                                                   */
/* ------------------------------------------------------------------ */
test('T09 summarizeHotspots（46 组 / 890 条 / 890 对象 / 671 可靠高程 / 等级分布）', () => {
  const s = summarizeHotspots(hotspots);
  assert.equal(s.ok, true);
  assert.equal(s.featureCount, 46);
  assert.equal(s.totalStoneMappedRecords, 890);
  assert.equal(s.totalUniqueObjects, 890);
  assert.equal(s.totalReliableElevationRecords, 671);
  assert.deepEqual(s.classCounts, { 5: 4, 4: 5, 3: 6, 2: 6, 1: 25 });
  assert.equal(s.top.length, 10);
  assert.equal(s.top[0].hotspot_id, 'HS01');
  assert.equal(s.top[0].primary_site_name, '岱庙');
  assert.equal(s.top[0].stone_mapped_records, 123);
  assert.deepEqual(s.top[0].coordinates, [117.125082, 36.194706]);
  for (let i = 1; i < s.top.length; i++) {
    assert.ok(s.top[i].stone_mapped_records <= s.top[i - 1].stone_mapped_records);
  }
  // 与产物 hotspot_summary.json 对账
  const outTotals = hotspotSummary.totals || hotspotSummary;
  assert.equal(outTotals.hotspot_groups ?? outTotals.groups, 46);
  assert.deepEqual(summarizeHotspots(null), { ok: false, error: '热点数据不是 FeatureCollection', featureCount: 0 });
  assert.equal(summarizeHotspots({ type: 'FeatureCollection', features: [] }).featureCount, 0);
});

/* ------------------------------------------------------------------ */
/* T10 热点统计从原始主表复算                                           */
/* ------------------------------------------------------------------ */
function parseCsv(text) {
  text = text.replace(/^\uFEFF/, '');
  const rows = [];
  let row = [], field = '', inQ = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (inQ) {
      if (c === '"') { if (text[i + 1] === '"') { field += '"'; i++; } else inQ = false; } else field += c;
    } else if (c === '"') inQ = true;
    else if (c === ',') { row.push(field); field = ''; }
    else if (c === '\n') {
      row.push(field); field = '';
      if (row.length > 1 || row[0] !== '') rows.push(row);
      row = [];
    } else if (c !== '\r') field += c;
  }
  if (field.length || row.length) { row.push(field); rows.push(row); }
  const header = rows[0];
  return rows.slice(1).map((r) => { const o = {}; header.forEach((h, j) => { o[h] = r[j] ?? ''; }); return o; });
}
function findLinksCsv() {
  const cands = [
    process.env.D11_D10_ROOT && path.join(process.env.D11_D10_ROOT, 'data', 'spatial', 'location_links.csv'),
    path.join(here, '..', '..', 'D10_B', 'data', 'spatial', 'location_links.csv'),
    path.join(here, '..', 'data', 'spatial', 'location_links.csv'),
    path.join(here, '..', '..', 'data', 'spatial', 'location_links.csv'),
  ].filter(Boolean);
  return cands.find((p) => existsSync(p)) || null;
}

test('T10 computeHotspotCounts 从 location_links.csv 复算并与热点图层对账', (t) => {
  const csvPath = findLinksCsv();
  if (!csvPath) { t.skip('未找到 D10 location_links.csv（独立资源包中不包含原始主表）'); return; }
  const rows = parseCsv(readFileSync(csvPath, 'utf8'));
  assert.ok(rows.length > 1000, `location_links 行数异常: ${rows.length}`);
  const res = computeHotspotCounts(rows);
  assert.equal(res.totals.hotspot_groups, 46);
  assert.equal(res.totals.sites, 63, '有可制图记录的站点数');
  assert.equal(res.totals.stone_mapped_records, 890);
  assert.equal(res.totals.unique_objects, 890);
  assert.equal(res.totals.unique_inscriptions, 843);
  assert.equal(res.totals.records_without_inscription_id, 47);
  assert.equal(res.totals.reliable_elevation_records, 671);
  assert.equal(res.totals.records_considered, 890);
  assert.equal(res.groups.length, 46);
  assert.equal(res.groups[0].stone_mapped_records, 123);
  assert.deepEqual(res.groups[0].site_ids, ['G003', 'G004', 'G006', 'S001'], 'HS01 组内有记录的站点（4 个；同坐标无记录站点 G007 由 sites.csv 坐标组补充）');
  // 有记录站点 63 个；同坐标组站点总数 74 需结合 sites.csv 判定（见 validate_layers.py V09）
  const recSites = new Set(res.groups.flatMap((g) => g.site_ids));
  assert.equal(recSites.size, res.totals.sites);
  assert.equal(res.totals.sites, 63);
  // 与 GeoJSON 逐组对账
  const gjIds = hotspots.features.map((f) => `${f.properties.lon},${f.properties.lat}`).sort();
  const calcIds = res.groups.map((g) => g.key).sort();
  assert.deepEqual(calcIds, gjIds);
  for (const g of res.groups) {
    const f = hotspots.features.find((x) => `${x.properties.lon},${x.properties.lat}` === g.key);
    assert.ok(f, `热点缺少坐标组 ${g.key}`);
    assert.equal(f.properties.stone_mapped_records, g.stone_mapped_records);
    assert.equal(f.properties.unique_objects, g.unique_objects);
    assert.equal(f.properties.reliable_elevation_records, g.reliable_elevation_records);
    assert.equal(f.properties.record_site_ids, g.site_ids.join(';'));
  }
  // 关闭业务过滤时计数应大于等于过滤后
  const unfiltered = computeHotspotCounts(rows, { skipCentralFilter: true, skipStoneFilter: true });
  assert.ok(unfiltered.totals.records_considered >= 890);
  assert.equal(computeHotspotCounts(null).totals.hotspot_groups, 0);
});

/* ------------------------------------------------------------------ */
/* T11 数据加载（fetch 替身）                                           */
/* ------------------------------------------------------------------ */
test('T11 fetchLayersData（URL 拼接、四项数据、HTTP 错误与无 fetch 环境）', async () => {
  const calls = [];
  const payload = {
    'data/spatial/layers/contours.geojson': contours,
    'data/spatial/layers/hotspots.geojson': hotspots,
    'data/spatial/layers/hotspot_summary.json': hotspotSummary,
    'data/spatial/layers/location_reliability.geojson': reliability,
  };
  const fetchImpl = async (url) => {
    calls.push(url);
    const rel = url.replace(BASE, '');
    if (!(rel in payload)) return { ok: false, status: 404, json: async () => ({}) };
    return { ok: true, status: 200, json: async () => payload[rel] };
  };
  const data = await fetchLayersData(manifest, { baseUrl: BASE, fetchImpl });
  assert.equal(data.contours.features.length, 410);
  assert.equal(data.hotspots.features.length, 46);
  assert.equal(data.reliability.features.length, 111);
  assert.equal(data.hotspotSummary.totals ? data.hotspotSummary.totals.hotspot_groups : 46, 46);
  assert.equal(calls.length, 4);
  assert.ok(calls.includes(`${BASE}data/spatial/layers/hotspot_summary.json`));
  assert.ok(calls.every((u) => u.startsWith(BASE)));
  // 404 报错
  await assert.rejects(() => fetchLayersData(manifest, { baseUrl: BASE, fetchImpl: async () => ({ ok: false, status: 404 }) }), /HTTP 404/);
  // 无 fetch 实现的环境
  const savedFetch = globalThis.fetch;
  globalThis.fetch = undefined;
  try {
    await assert.rejects(() => fetchLayersData(manifest, { baseUrl: BASE }), /没有 fetch/);
  } finally {
    globalThis.fetch = savedFetch;
  }
});

/* ------------------------------------------------------------------ */
/* T12 mount 失败模式                                                   */
/* ------------------------------------------------------------------ */
test('T12 mount 失败路径（无容器/无 MapLibre/无 manifest/缺数据/脏数据）', () => {
  assert.throws(() => mount(null, {}), /有效的 DOM 容器/);
  const el = fakeEl();
  const r1 = mount(el, { manifest, data: DATA });
  assert.equal(r1.map, null);
  assert.match(r1.error, /MapLibre/);
  let ready1;
  return r1.ready.then(async (v) => {
    ready1 = v;
    assert.equal(ready1.ok, false);
    assert.equal(ready1.loaded, false);
    const r2 = mount(fakeEl(), { maplibregl: fakeMgl, data: DATA });
    assert.match(r2.error, /manifest/);
    const r3 = mount(fakeEl(), { maplibregl: fakeMgl, manifest, data: { contours } });
    assert.match(r3.error, /context\.data/);
    const badHot = structuredClone(hotspots);
    badHot.features[0].properties.class = 1;
    const r4 = mount(fakeEl(), { maplibregl: fakeMgl, manifest, data: { ...DATA, hotspots: badHot } });
    assert.match(r4.error, /数据校验未通过/);
    assert.equal(r4.getState(), null);
    assert.deepEqual(r4.getSelection(), { hotspotId: null, siteId: null });
    assert.equal(r4.getMap(), null);
    r4.destroy();
    assert.equal(el.innerHTML, '');
  });
});

/* ------------------------------------------------------------------ */
/* T13 mount 正常路径（模拟 MapLibre）                                  */
/* ------------------------------------------------------------------ */
test('T13 mount 成功路径：ready、状态更新、视点切换、点击派发与销毁', async () => {
  const { controller, map, ready, dispatched } = await mountLoaded({ visible: { elevation: true } });
  assert.equal(ready.ok, true);
  assert.equal(ready.loaded, true);
  assert.equal(ready.layerCount, 6);
  assert.equal(ready.resourceCount, 23);
  assert.deepEqual(ready.layerIds, LAYER_IDS);
  assert.deepEqual(ready.viewshedVariants, ['S018', 'G046', 'S014', 'S010', 'S001']);
  assert.equal(ready.activeViewshed, 'S018');
  assert.equal(ready.validation.ok, true);
  assert.equal(ready.hotspotSummary.featureCount, 46);
  assert.equal(ready.hotspotSummary.totalStoneMappedRecords, 890);
  assert.equal(ready.reliabilitySummary.byClass.B_solid, 68);
  assert.equal(ready.reliabilitySummary.byClass.C_hollow, 43);
  assert.equal(ready.contourSummary.featureCount, 410);
  assert.equal(ready.sources.length, 10);
  assert.equal(ready.mapLayerIds.length, 14);
  assert.equal(controller.validation.ok, true);
  assert.equal(controller.summaries.hotspots, undefined); // summaries 键名为 hotspot / reliability / contours
  assert.equal(controller.summaries.hotspot.featureCount, 46);
  assert.equal(map.layers.size, 14);
  assert.equal(map.controls.length, 2);
  // 初始状态：elevation 可见，其余隐藏
  assert.equal(map.layoutProps['d11b-elevation'].visibility, 'visible');
  assert.equal(map.layoutProps['d11b-slope'].visibility, 'none');
  assert.equal(map.layoutProps['d11b-viewshed-S018'].visibility, 'none');
  assert.equal(map.paintProps['d11b-elevation']['raster-opacity'], 0.88);

  // 图层显隐与透明度
  controller.setLayerVisibility('slope', true);
  assert.equal(map.layoutProps['d11b-slope'].visibility, 'visible');
  controller.setLayerVisibility('contours', true);
  assert.equal(map.layoutProps['d11b-contours-index'].visibility, 'visible');
  assert.equal(map.layoutProps['d11b-contours-intermediate'].visibility, 'visible');
  const st = controller.setOpacity('elevation', 0.5);
  assert.equal(st.opacity.elevation, 0.5);
  assert.equal(map.paintProps['d11b-elevation']['raster-opacity'], 0.5);
  assert.throws(() => controller.setLayerVisibility('nope', true), /未知图层/);
  assert.throws(() => controller.setOpacity('nope', 0.5), /未知图层/);

  // 视域：单视点可见
  controller.setLayerVisibility('viewshed', true);
  assert.equal(map.paintProps['d11b-viewshed-S018']['raster-opacity'], 0.62);
  controller.setActiveViewshed('G046');
  assert.equal(map.layoutProps['d11b-viewshed-S018'].visibility, 'none');
  assert.equal(map.layoutProps['d11b-viewshed-G046'].visibility, 'visible');
  assert.equal(controller.getState().activeViewshed, 'G046');
  // 传入图层 id 或未知视点
  controller.setActiveViewshed('viewshed_S014');
  assert.equal(controller.getState().activeViewshed, 'S014');
  assert.throws(() => controller.setActiveViewshed('X999'), /未知视点/);
  // 非法视点回落到首个变体
  const u = controller.update({ state: { activeViewshed: 'bogus' } });
  assert.equal(u.activeViewshed, 'S018');

  // 热点选择（列表触发）→ 事件 + 高亮过滤
  controller.setLayerVisibility('hotspots', true);
  const sel = controller.selectHotspot('HS01');
  assert.equal(sel.selectedHotspotId, 'HS01');
  assert.equal(sel.selectedSiteId, 'S001');
  assert.equal(controller.selectHotspot('HS99'), null);
  const evH = dispatched.filter((e) => e.type === 'HOTSPOT_SELECTED');
  assert.equal(evH.length, 1);
  assert.equal(evH[0].hotspotId, 'HS01');
  assert.equal(evH[0].primarySiteId, 'S001');
  assert.equal(evH[0].primarySiteName, '岱庙');
  assert.equal(evH[0].stoneMappedRecords, 123);
  assert.equal(evH[0].siteCount, 5);
  assert.deepEqual(evH[0].siteIds, ['G003', 'G004', 'G006', 'G007', 'S001']);
  assert.equal(evH[0].hotspotClass, 5);
  assert.equal(evH[0].origin, 'spatial-layers-module');
  assert.equal(evH[0].module, MODULE_ID);
  assert.deepEqual(map.filters['d11b-hotspots-halo'], ['==', ['get', 'hotspot_id'], 'HS01']);

  // 站点选择（列表触发）
  controller.setLayerVisibility('location_reliability', true);
  const selSite = controller.selectSite('S001');
  assert.equal(selSite.selectedSiteId, 'S001');
  assert.equal(controller.selectSite('S404'), null);
  const evS = dispatched.filter((e) => e.type === 'SITE_SELECTED');
  assert.equal(evS.length, 1);
  assert.equal(evS[0].siteId, 'S001');
  assert.equal(evS[0].coordGrade, 'B');
  assert.equal(evS[0].reliabilityClass, 'B_solid');
  assert.deepEqual(map.filters['d11b-reliability-halo'], ['==', ['get', 'site_id'], 'S001']);

  // 地图点击：热点重叠时取最近点，且只派发一次
  const f1 = hotspots.features[0];
  const f2 = hotspots.features[1];
  map.queryImpl = (point, opts) => {
    if (point.x === 1) {
      if (opts.layers.includes('d11b-hotspots-core')) return [f2, f1]; // 故意逆序
      return [];
    }
    if (point.x === 2) {
      if (opts.layers.includes('d11b-reliability')) return [reliability.features.find((f) => f.properties.reliability_class === 'C_hollow'), reliability.features.find((f) => f.properties.site_id === 'S001')];
      return [];
    }
    if (point.x === 3) {
      if (opts.layers.some((id) => id.startsWith('d11b-contours'))) {
        return [{ properties: { contour_id: 'C0001', elevation_m: 200, is_index: true }, layer: { id: 'd11b-contours-index' } }];
      }
      return [];
    }
    return [];
  };
  const beforeH = dispatched.filter((e) => e.type === 'HOTSPOT_SELECTED').length;
  map.emit('click', { point: { x: 1, y: 1 }, lngLat: { lng: f1.geometry.coordinates[0], lat: f1.geometry.coordinates[1] } });
  const afterH = dispatched.filter((e) => e.type === 'HOTSPOT_SELECTED');
  assert.equal(afterH.length, beforeH + 1, '一次点击只应派发一次 HOTSPOT_SELECTED');
  assert.equal(afterH[afterH.length - 1].hotspotId, f1.properties.hotspot_id);
  assert.ok(map.popups.length >= 1);
  assert.match(map.popups[map.popups.length - 1].html, /HS01/);
  map.emit('click', { point: { x: 2, y: 1 }, lngLat: { lng: 117.125, lat: 36.194 } });
  const afterS = dispatched.filter((e) => e.type === 'SITE_SELECTED');
  assert.equal(afterS[afterS.length - 1].siteId, 'S001', 'B 级站点优先于同坐标 C 级');
  assert.match(map.popups[map.popups.length - 1].html, /S001/);
  const popBefore = map.popups.length;
  const evBefore = dispatched.length;
  map.emit('click', { point: { x: 3, y: 1 }, lngLat: { lng: 117.1, lat: 36.2 } });
  assert.equal(map.popups.length, popBefore + 1);
  assert.match(map.popups[map.popups.length - 1].html, /C0001/);
  assert.equal(dispatched.length, evBefore, '等高线点击不派发选择事件');
  // 空白处点击不产生任何变化
  map.emit('click', { point: { x: 0, y: 0 }, lngLat: { lng: 117.1, lat: 36.2 } });
  assert.equal(map.popups.length, popBefore + 1);
  assert.equal(dispatched.length, evBefore);

  // 飞行定位
  assert.equal(controller.flyToHotspot('HS01'), true);
  assert.deepEqual(map.flyTos[map.flyTos.length - 1].center, f1.geometry.coordinates);
  assert.equal(controller.flyToHotspot('nope'), false);

  // 销毁
  controller.destroy();
  assert.equal(map.removed, true);
  assert.equal(controller.update({ state: { visible: { slope: false } } }), null);
  assert.equal(controller.getSelection().hotspotId, 'HS01');
});

/* ------------------------------------------------------------------ */
/* T14 registerLayers 宿主注册                                          */
/* ------------------------------------------------------------------ */
test('T14 registerLayers（附加/更新/切换视点/选择高亮/卸载/非法输入）', () => {
  assert.throws(() => registerLayers(null, { manifest }), /需要 MapLibre map/);
  assert.throws(() => registerLayers(new FakeMap(), { manifest: null }), /需要 context\.manifest/);
  const bad = registerLayers(new FakeMap(), { manifest: { ...manifest, layers: [] }, data: DATA });
  assert.equal(bad.ok, false);
  assert.ok(bad.errors.length > 0);

  const map = new FakeMap();
  const dispatched = [];
  const reg = registerLayers(map, {
    manifest, data: DATA, baseUrl: BASE,
    dispatch: (ev) => dispatched.push(ev),
  });
  assert.equal(reg.ok, true);
  assert.equal(reg.validation.ok, true);
  assert.equal(reg.validation.manifest.ok, true);
  assert.equal(reg.isAttached(), true, '样式已加载时应立即附加');
  assert.equal(map.sources.size, 10);
  assert.equal(map.layers.size, 13, '不含背景图层');
  assert.equal(map.getLayer('d11b-background'), undefined);
  assert.equal(map.getLayer('d11b-elevation').layout.visibility, 'none');
  assert.deepEqual(reg.layerMapIds().viewshed, ['d11b-viewshed-S018', 'd11b-viewshed-G046', 'd11b-viewshed-S014', 'd11b-viewshed-S010', 'd11b-viewshed-S001']);
  // 幂等附加
  assert.equal(reg.attach(), true);
  assert.equal(map.sources.size, 10);
  assert.equal(map.layers.size, 13);

  // 状态更新
  reg.setLayerVisibility('elevation', true);
  assert.equal(map.layoutProps['d11b-elevation'].visibility, 'visible');
  reg.setLayerVisibility('viewshed', true);
  reg.setActiveViewshed('S014');
  assert.equal(map.layoutProps['d11b-viewshed-S014'].visibility, 'visible');
  assert.equal(map.layoutProps['d11b-viewshed-S018'].visibility, 'none');
  reg.setOpacity('elevation', 0.33);
  assert.equal(map.paintProps['d11b-elevation']['raster-opacity'], 0.33);
  assert.equal(reg.update({ state: { opacity: { slope: 0.7 } } }).opacity.slope, 0.7);
  assert.equal(reg.getState().visible.elevation, true);
  assert.throws(() => reg.setLayerVisibility('nope', true), /未知图层/);

  // 选择高亮
  reg.selectHotspot('HS01');
  assert.deepEqual(map.filters['d11b-hotspots-halo'], ['==', ['get', 'hotspot_id'], 'HS01']);
  assert.deepEqual(reg.getSelections(), { hotspotId: 'HS01', siteId: 'S001' });
  reg.selectSite('S018');
  assert.deepEqual(map.filters['d11b-reliability-halo'], ['==', ['get', 'site_id'], 'S018']);
  reg.selectSite(null);
  assert.deepEqual(map.filters['d11b-reliability-halo'], ['==', ['get', 'site_id'], '__none__']);
  assert.equal(reg.selectHotspot('nope'), null);
  assert.equal(dispatched.length, 0, 'registerLayers 仅更新高亮，不重复派发选择事件');

  // 卸载与重新附加
  reg.detach();
  assert.equal(reg.isAttached(), false);
  assert.equal(map.sources.size, 0);
  assert.equal(map.layers.size, 0);
  reg.detach(); // 幂等
  reg.attach();
  assert.equal(reg.isAttached(), true);
  assert.equal(map.sources.size, 10);
  assert.equal(map.layers.size, 13);

  // 样式未加载时：等待 load 事件后附加
  const map2 = new FakeMap();
  map2.styleLoaded = false;
  const reg2 = registerLayers(map2, { manifest, data: DATA, baseUrl: BASE });
  assert.equal(reg2.isAttached(), false);
  assert.equal(map2.listenerCount('load'), 1);
  map2.emit('load');
  assert.equal(reg2.isAttached(), true);
  assert.equal(map2.sources.size, 10);
  assert.equal(map2.layers.size, 13);
});
