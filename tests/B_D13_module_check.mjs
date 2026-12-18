// D13-B 空间联动模块独立测试（node --test tests/B_D13_module_check.mjs）
// 运行：node --test tests/B_D13_module_check.mjs
// 说明：测试不依赖浏览器与网络；使用本地数据文件（图层数据 + spatial_model.json）+ 小型 MapLibre 模拟对象。
//       T01–T20 继承自 D12（T01 版本断言更新为 1.2.0-d13，T19 区分清单 d12_review.module_version 与当前模块版本）；
//       T21–T31 为 D13 新增：交叉索引模型校验、范围/筛选计数、展示集与可靠高程子集分离、
//       图层数据派生、选中派生（与视角无关）、registerLayers 筛选联动与 applySharedState、
//       setStyle 重挂保留筛选与选择、范围切换、移动端地形能力评估与 2D 降级提示、mount 筛选联动。
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

import layers, {
  MODULE_ID, MODULE_VERSION, CONTRACT_VERSION, LAYER_IDS, TASK_CODES, STUDY_BOUNDS,
  DEFAULT_VIEW, DEFAULT_OPACITY, LAYER_MAP_IDS, CONTOUR_INTERVAL_M,
  CONTOUR_INTERMEDIATE_MINZOOM, HOTSPOT_RADIUS_SCALE,
  SPATIAL_FILTER_VERSION, TERRAIN_CAPABILITY_VERSION, TERRAIN_2D_FALLBACK_HINT, TERRAIN_2D_CAUTION_HINT,
  joinUrl, getLayer, getLayerResource, validateLayersManifest, getViewshedVariants,
  resolveLayerTemplate, buildRasterSource, getDefaultLayerState, normalizeState,
  buildLayersStyle, fetchLayersData, computeHotspotCounts, summarizeHotspots,
  summarizeReliability, validateContours, validateHotspots, validateReliability,
  applyLayerState, applySelectionState, applySpatialLayerState, buildSpatialView, pushLayerData,
  evaluateTerrainCapability, mount, registerLayers,
  getContourLod, getHotspotRadiusScale, hotspotRadiusExpression,
} from '../modules/spatial/layers/index.js';
import * as cf from '../modules/spatial/crossfilter/index.js';

const here = path.dirname(fileURLToPath(import.meta.url));
const layerFile = (rel) => path.join(here, '..', 'data', 'spatial', 'layers', rel);
const readJson = (rel) => JSON.parse(readFileSync(layerFile(rel), 'utf8'));

const manifest = readJson('manifest.json');
const contours = readJson('contours.geojson');
const hotspots = readJson('hotspots.geojson');
const reliability = readJson('location_reliability.geojson');
const hotspotSummary = readJson('hotspot_summary.json');
const DATA = { contours, hotspots, reliability, hotspotSummary };
const model = JSON.parse(readFileSync(path.join(here, '..', 'data', 'spatial', 'crossfilter', 'spatial_model.json'), 'utf8'));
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
    if (opts.style && opts.style.sources) {
      for (const [sid, src] of Object.entries(opts.style.sources)) this.addSource(sid, src);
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
    if (src && src.type === 'geojson') {
      const rec = { ...src, data: src.data, setDataCalls: 0 };
      rec.setData = (d) => { rec.data = d; rec.setDataCalls += 1; };
      this.sources.set(id, rec);
    } else {
      this.sources.set(id, src);
    }
    return this;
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
  assert.equal(MODULE_VERSION, '1.2.0-d13');
  assert.match(MODULE_VERSION, /^1\.2\.0-d13$/);
  assert.equal(SPATIAL_FILTER_VERSION, '1.0.0-d13');
  assert.equal(TERRAIN_CAPABILITY_VERSION, '1.0.0-d13');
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

/* ================================================================== */
/* D12 新增：分层加载、热点缩放半径、清单一致性、宿主 setStyle 重挂      */
/* ================================================================== */

/** 去掉 zoom_behavior（模拟 D11 旧清单），用于验证回退默认值 */
function stripZoomBehavior(m) {
  const c = structuredClone(m);
  delete c.zoom_behavior;
  delete c.d12_review;
  delete c.revision_of;
  for (const l of c.layers) delete l.zoom_behavior;
  return c;
}

const HOTSPOT_BASE_RADIUS = ['interpolate', ['linear'], ['get', 'stone_mapped_records'],
  1, 5, 10, 8, 20, 12, 35, 15, 60, 18, 123, 22];

/** 微型表达式求值器：只实现热点半径表达式用到的节点（数字、get、*、+、interpolate 线性） */
function evalCircleExpr(e, zoom, records) {
  if (typeof e === 'number') return e;
  if (!Array.isArray(e)) throw new Error('unexpected leaf: ' + JSON.stringify(e));
  const op = e[0];
  if (op === 'get') return records;
  if (op === 'zoom') return zoom;
  if (op === '*') return evalCircleExpr(e[1], zoom, records) * evalCircleExpr(e[2], zoom, records);
  if (op === '+') return evalCircleExpr(e[1], zoom, records) + evalCircleExpr(e[2], zoom, records);
  if (op === 'interpolate') {
    const x = evalCircleExpr(e[2], zoom, records);
    const pts = [];
    for (let i = 3; i < e.length; i += 2) pts.push([evalCircleExpr(e[i], zoom, records), evalCircleExpr(e[i + 1], zoom, records)]);
    if (x <= pts[0][0]) return pts[0][1];
    if (x >= pts[pts.length - 1][0]) return pts[pts.length - 1][1];
    for (let i = 0; i < pts.length - 1; i++) {
      if (x >= pts[i][0] && x <= pts[i + 1][0]) {
        const t = (x - pts[i][0]) / (pts[i + 1][0] - pts[i][0]);
        return pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t;
      }
    }
  }
  throw new Error('unsupported expr op: ' + op);
}

/* T15 等高线分级加载                                                     */
test('T15 等高线分级加载：CONTOUR_INTERMEDIATE_MINZOOM / getContourLod / 首曲线 minzoom=13', () => {
  assert.equal(CONTOUR_INTERMEDIATE_MINZOOM, 13);
  // 真实清单
  assert.deepEqual(getContourLod(manifest), { intermediateMinzoom: 13 });
  // 缺省与非法输入都回退到 13
  assert.deepEqual(getContourLod(null), { intermediateMinzoom: 13 });
  assert.deepEqual(getContourLod({}), { intermediateMinzoom: 13 });
  assert.deepEqual(getContourLod({ layers: [] }), { intermediateMinzoom: 13 });
  // D11 旧清单（无 zoom_behavior）→ 默认 13，行为一致
  const d11 = stripZoomBehavior(manifest);
  assert.equal(d11.layers.find((l) => l.layer_id === 'contours').zoom_behavior, undefined);
  assert.deepEqual(getContourLod(d11), { intermediateMinzoom: 13 });
  // 清单可覆盖
  const c14 = structuredClone(manifest);
  c14.layers.find((l) => l.layer_id === 'contours').zoom_behavior.intermediate.minzoom = 14;
  assert.deepEqual(getContourLod(c14), { intermediateMinzoom: 14 });
  for (const bad of [-3, 25, 'abc', null]) {
    const c = structuredClone(manifest);
    c.layers.find((l) => l.layer_id === 'contours').zoom_behavior.intermediate.minzoom = bad;
    assert.deepEqual(getContourLod(c), { intermediateMinzoom: 13 }, `非法值 ${bad} 应回退 13`);
  }
  // 写入样式：计曲线无 minzoom（z11 起全部显示），首曲线 minzoom=13；过滤条件不变
  const style = buildLayersStyle(manifest, DATA, { baseUrl: BASE });
  const byId = Object.fromEntries(style.layers.map((l) => [l.id, l]));
  assert.equal(byId['d11b-contours-intermediate'].minzoom, 13);
  assert.equal(byId['d11b-contours-index'].minzoom, undefined);
  assert.deepEqual(byId['d11b-contours-intermediate'].filter, ['==', ['get', 'kind'], 'intermediate']);
  assert.deepEqual(byId['d11b-contours-index'].filter, ['==', ['get', 'is_index'], true]);
  assert.equal(buildLayersStyle(c14, DATA, { baseUrl: BASE }).layers.find((l) => l.id === 'd11b-contours-intermediate').minzoom, 14);
  assert.equal(buildLayersStyle(d11, DATA, { baseUrl: BASE }).layers.find((l) => l.id === 'd11b-contours-intermediate').minzoom, 13);
  // 数据未简化：仍是 410 条（66 计 + 344 首）
  assert.equal(contours.features.length, 410);
  assert.equal(contours.features.filter((f) => f.properties.kind === 'index' && f.properties.is_index === true).length, 66);
  assert.equal(contours.features.filter((f) => f.properties.kind === 'intermediate' && f.properties.is_index === false).length, 344);
  assert.equal(manifest.layers.find((l) => l.layer_id === 'contours').zoom_behavior.intermediate.minzoom, CONTOUR_INTERMEDIATE_MINZOOM);
});

/* T16 热点缩放半径配置                                                   */
test('T16 热点缩放半径：HOTSPOT_RADIUS_SCALE / getHotspotRadiusScale 与清单一致', () => {
  assert.deepEqual(HOTSPOT_RADIUS_SCALE, { 11: 0.5, 12: 0.65, 13: 1.0 });
  assert.deepEqual(getHotspotRadiusScale(manifest), { 11: 0.5, 12: 0.65, 13: 1.0 });
  // 与清单 radius_scale 一致（含字符串键写法）
  const rs = manifest.layers.find((l) => l.layer_id === 'hotspots').zoom_behavior.radius_scale;
  assert.deepEqual(rs, { 11: 0.5, 12: 0.65, 13: 1.0 });
  const strKeys = structuredClone(manifest);
  strKeys.layers.find((l) => l.layer_id === 'hotspots').zoom_behavior.radius_scale = { '11': 0.6, '12': 0.8, '13': 1.2 };
  assert.deepEqual(getHotspotRadiusScale(strKeys), { 11: 0.6, 12: 0.8, 13: 1.2 });
  // 缺省 / 旧清单回退默认
  assert.deepEqual(getHotspotRadiusScale(null), { 11: 0.5, 12: 0.65, 13: 1.0 });
  assert.deepEqual(getHotspotRadiusScale({ layers: [] }), { 11: 0.5, 12: 0.65, 13: 1.0 });
  assert.deepEqual(getHotspotRadiusScale(stripZoomBehavior(manifest)), { 11: 0.5, 12: 0.65, 13: 1.0 });
  // 非法值按项忽略（0、负数、超上限 4、非数字）
  for (const bad of [0, -1, 4.1, 'x', null]) {
    const c = structuredClone(manifest);
    c.layers.find((l) => l.layer_id === 'hotspots').zoom_behavior.radius_scale = { 11: bad, 12: 0.7, 13: bad };
    assert.deepEqual(getHotspotRadiusScale(c), { 11: 0.5, 12: 0.7, 13: 1.0 }, `非法值 ${bad} 应按项回退`);
  }
});

/* T17 热点半径表达式                                                     */
test('T17 hotspotRadiusExpression：顶层 zoom 插值 × 记录数半径（核心 / 外圈 +4 px）', () => {
  const expr = hotspotRadiusExpression(manifest, 0);
  assert.deepEqual(expr, [
    'interpolate', ['linear'], ['zoom'],
    11, ['*', HOTSPOT_BASE_RADIUS, 0.5],
    12, ['*', HOTSPOT_BASE_RADIUS, 0.65],
    13, ['*', HOTSPOT_BASE_RADIUS, 1.0],
  ]);
  const halo = hotspotRadiusExpression(manifest, 4);
  assert.deepEqual(halo[4], ['+', ['*', HOTSPOT_BASE_RADIUS, 0.5], 4]);
  assert.deepEqual(halo[6], ['+', ['*', HOTSPOT_BASE_RADIUS, 0.65], 4]);
  assert.deepEqual(halo[8], ['+', ['*', HOTSPOT_BASE_RADIUS, 1.0], 4]);
  // 数值验证：1 条记录基础半径 5 px；123 条记录基础半径 22 px
  const near = (a, b, msg) => assert.ok(Math.abs(a - b) < 1e-9, `${msg || ''} ${a} ≈ ${b}`);
  near(evalCircleExpr(expr, 11, 1), 2.5);
  near(evalCircleExpr(expr, 11, 123), 11);
  near(evalCircleExpr(expr, 11, 35), 7.5);
  near(evalCircleExpr(expr, 12, 1), 3.25);
  near(evalCircleExpr(expr, 12, 123), 14.3);
  near(evalCircleExpr(expr, 13, 1), 5);
  near(evalCircleExpr(expr, 13, 123), 22);
  near(evalCircleExpr(expr, 14, 1), 5, 'z>13 保持 1.0 倍');
  near(evalCircleExpr(expr, 16.5, 60), 18);
  near(evalCircleExpr(expr, 11.5, 1), 2.875, 'z11 与 z12 之间线性插值');
  near(evalCircleExpr(expr, 12.5, 123), 18.15);
  // 外圈 halo = 核心 + 4 px
  near(evalCircleExpr(halo, 11, 1), 6.5);
  near(evalCircleExpr(halo, 13, 123), 26);
  // 清单值可覆盖表达式
  const c = structuredClone(manifest);
  c.layers.find((l) => l.layer_id === 'hotspots').zoom_behavior.radius_scale = { 11: 0.6, 12: 0.8, 13: 1.2 };
  const custom = hotspotRadiusExpression(c, 0);
  near(evalCircleExpr(custom, 11, 1), 3);
  near(evalCircleExpr(custom, 12, 1), 4);
  near(evalCircleExpr(custom, 13, 1), 6);
  // 旧清单回退默认缩放
  assert.deepEqual(hotspotRadiusExpression(stripZoomBehavior(manifest), 0), expr);
});

/* T18 样式与 registerLayers 中的 D12 显示参数（不聚合、不隐藏）           */
test('T18 buildLayersStyle / registerLayers 写入 minzoom=13 与缩放半径，且 46 组热点不聚合', () => {
  const style = buildLayersStyle(manifest, DATA, { baseUrl: BASE });
  const byId = Object.fromEntries(style.layers.map((l) => [l.id, l]));
  assert.equal(style.sources['d11b-hotspots'].cluster, undefined, '热点源不得启用聚合');
  assert.equal(style.sources['d11b-hotspots'].data.features.length, 46, '全部 46 组始终在源里');
  assert.deepEqual(byId['d11b-hotspots-core'].paint['circle-radius'], hotspotRadiusExpression(manifest, 0));
  assert.deepEqual(byId['d11b-hotspots-halo'].paint['circle-radius'], hotspotRadiusExpression(manifest, 4));
  assert.equal(byId['d11b-contours-intermediate'].minzoom, 13);
  assert.equal(byId['d11b-contours-index'].minzoom, undefined);
  assert.equal(style.layers.length, 14);
  // 旧清单（D11）构建出的样式与 D12 完全一致（兼容）
  const d11 = stripZoomBehavior(manifest);
  assert.deepEqual(buildLayersStyle(d11, DATA, { baseUrl: BASE }), style);

  // registerLayers 挂到模拟地图后的图层定义
  const map = new FakeMap();
  const reg = registerLayers(map, { manifest, data: DATA, baseUrl: BASE, state: { visible: { hotspots: true, contours: true } } });
  assert.equal(reg.ok, true);
  assert.equal(reg.isAttached(), true);
  assert.equal(map.layers.size, 13);
  assert.equal(map.getLayer('d11b-contours-intermediate').minzoom, 13);
  assert.equal(map.getLayer('d11b-contours-index').minzoom, undefined);
  assert.deepEqual(map.getLayer('d11b-hotspots-core').paint['circle-radius'], hotspotRadiusExpression(manifest, 0));
  assert.deepEqual(map.getLayer('d11b-hotspots-halo').paint['circle-radius'], hotspotRadiusExpression(manifest, 4));
  assert.equal(map.getSource('d11b-hotspots').cluster, undefined);
  assert.equal(map.getSource('d11b-hotspots').data.features.length, 46);

  // 旧清单注册：回退默认值，同样得到 minzoom=13 与 0.5/0.65/1.0 缩放
  const mapD11 = new FakeMap();
  const regD11 = registerLayers(mapD11, { manifest: d11, data: DATA, baseUrl: BASE });
  assert.equal(regD11.ok, true);
  assert.equal(mapD11.getLayer('d11b-contours-intermediate').minzoom, 13);
  assert.deepEqual(mapD11.getLayer('d11b-hotspots-core').paint['circle-radius'], hotspotRadiusExpression(manifest, 0));

  // 自定义清单覆盖后注册结果随之变化
  const c = structuredClone(manifest);
  c.layers.find((l) => l.layer_id === 'contours').zoom_behavior.intermediate.minzoom = 14;
  c.layers.find((l) => l.layer_id === 'hotspots').zoom_behavior.radius_scale = { 11: 0.6, 12: 0.8, 13: 1.2 };
  const mapC = new FakeMap();
  registerLayers(mapC, { manifest: c, data: DATA, baseUrl: BASE });
  assert.equal(mapC.getLayer('d11b-contours-intermediate').minzoom, 14);
  assert.deepEqual(mapC.getLayer('d11b-hotspots-core').paint['circle-radius'], hotspotRadiusExpression(c, 0));
});

/* T19 清单 zoom_behavior / d12_review 与资源口径一致性                   */
test('T19 清单 D12 元数据：版本、zoom_behavior、d12_review 引用文档与瓦片盘点', () => {
  assert.equal(manifest.version, 'B_D12_layers_v1.1');
  assert.equal(manifest.revision_of, 'B_D11_layers_v1.0');
  assert.equal(manifest.stage, 'D12');
  assert.equal(manifest.package, 'D12_B');
  // 顶层 zoom_behavior
  const zb = manifest.zoom_behavior;
  assert.equal(zb.raster_layers.minzoom, 11);
  assert.equal(zb.raster_layers.maxzoom, 14);
  assert.equal(zb.contours.index_minzoom, 11);
  assert.equal(zb.contours.intermediate_minzoom, CONTOUR_INTERMEDIATE_MINZOOM);
  assert.deepEqual(zb.hotspots.radius_scale, HOTSPOT_RADIUS_SCALE);
  assert.equal(zb.viewshed.loaded_variants, 'active_only');
  assert.ok(zb.basemap && typeof zb.basemap.note === 'string' && zb.basemap.note.length > 0);
  // 图层级 zoom_behavior
  const cLayer = manifest.layers.find((l) => l.layer_id === 'contours');
  assert.equal(cLayer.zoom_behavior.index.minzoom, 11);
  assert.equal(cLayer.zoom_behavior.index.maxzoom, 14);
  assert.equal(cLayer.zoom_behavior.intermediate.minzoom, CONTOUR_INTERMEDIATE_MINZOOM);
  assert.equal(cLayer.zoom_behavior.intermediate.maxzoom, 14);
  assert.ok(cLayer.zoom_behavior.precision_note.includes('不改动数据'));
  const hLayer = manifest.layers.find((l) => l.layer_id === 'hotspots');
  assert.deepEqual(hLayer.zoom_behavior.radius_scale, HOTSPOT_RADIUS_SCALE);
  assert.ok(hLayer.zoom_behavior.note.includes('不聚合'));
  // d12_review 指向的交付物在包内真实存在
  const d12 = manifest.d12_review;
  assert.equal(d12.date, '2026-12-17');
  // 清单为 D12 冻结的数据资产（B_D12_layers_v1.1），其 d12_review 记录的是 D12 模块版本；
  // D13 模块版本升级为 1.2.0-d13，不修改清单与数据资产。
  assert.equal(d12.module_version, '1.1.0-d12');
  assert.equal(MODULE_VERSION, '1.2.0-d13');
  for (const key of ['layer_validation_csv', 'performance_report', 'integration_note', 'issues']) {
    const rel = d12[key];
    assert.ok(rel && rel.startsWith('docs/'), `${key} 应指向 docs/：${rel}`);
    assert.equal(existsSync(path.join(here, '..', rel)), true, `缺少 ${rel}`);
  }
  // 栅格瓦片资源：7 组 × 81 张（z11 4 / z12 9 / z13 20 / z14 48），tile_size=256，minzoom 11，maxzoom 14
  const tileRes = manifest.resources.filter((r) => Array.isArray(r.tiles) && r.tiles.length);
  assert.equal(tileRes.length, 7);
  const perZ = { 11: 4, 12: 9, 13: 20, 14: 48 };
  for (const r of tileRes) {
    assert.equal(r.tile_size, 256, r.resource_id);
    assert.equal(r.minzoom, 11, r.resource_id);
    assert.equal(r.maxzoom, 14, r.resource_id);
    assert.equal(r.tiles.length, 81, r.resource_id);
    const cnt = {};
    for (const t of r.tiles) cnt[t.z] = (cnt[t.z] || 0) + 1;
    assert.deepEqual(cnt, perZ, r.resource_id);
  }
  // 热点统计口径（不因 D12 改变）
  assert.equal(manifest.hotspots.totals.hotspot_groups, 46);
  assert.equal(manifest.hotspots.totals.stone_mapped_records, 890);
  // 可靠性符号计数
  assert.deepEqual(manifest.reliability.symbol_counts, { B_solid: 68, C_hollow: 43 });
});

/* T20 宿主 setStyle 重挂、isAttached 真实校验与 destroy                  */
test('T20 registerLayers：styledata 自动重挂（保留宿主图层与状态）、isAttached 真实校验、destroy 清理', () => {
  const map = new FakeMap();
  const hostStyle = () => {
    map.layers.clear();
    map.sources.clear();
    map.layoutProps = {};
    map.paintProps = {};
    map.filters = {};
    map.addSource('host-study-area', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
    map.addLayer({ id: 'host-background', type: 'background', paint: { 'background-color': '#15212e' } });
  };
  hostStyle();
  const reg = registerLayers(map, {
    manifest, data: DATA, baseUrl: BASE,
    state: {
      visible: { elevation: true, slope: false, contours: true, hotspots: true, viewshed: true, location_reliability: true },
      opacity: { slope: 0.6 },
      activeViewshed: 'G046',
    },
  });
  assert.equal(reg.ok, true);
  assert.equal(reg.isAttached(), true);
  assert.equal(map.listenerCount('styledata'), 1, '应监听 styledata');
  assert.equal(map.layers.size, 14, '13 模块图层 + 1 宿主图层');
  assert.equal(map.sources.size, 11, '10 模块源 + 1 宿主源');
  assert.equal(map.getLayer('d11b-contours-intermediate').minzoom, 13);
  assert.equal(map.layoutProps['d11b-viewshed-G046'].visibility, 'visible');
  assert.equal(map.layoutProps['d11b-viewshed-S018'].visibility, 'none');

  // isAttached 真实校验：任一模块图层被移除即返回 false（D11 的陈旧 true 缺陷）
  assert.equal(typeof reg.destroy, 'function');
  map.removeLayer('d11b-hotspots-core');
  assert.equal(reg.isAttached(), false, '图层缺失时 isAttached 必须为 false');

  // 模拟宿主 map.setStyle：整份样式被替换，模块图层/源全部不在
  hostStyle();
  assert.equal(reg.isAttached(), false);
  const origAddLayer = map.addLayer.bind(map);
  const origAddSource = map.addSource.bind(map);
  let addLayerCalls = 0; let addSourceCalls = 0;
  map.addLayer = (l) => { addLayerCalls += 1; return origAddLayer(l); };
  map.addSource = (id, s) => { addSourceCalls += 1; return origAddSource(id, s); };
  map.emit('styledata');
  assert.equal(reg.isAttached(), true, 'styledata 后应自动重挂');
  assert.equal(addLayerCalls, 13, '只重挂 13 个模块图层');
  assert.equal(addSourceCalls, 10, '只重挂 10 个模块源');
  assert.equal(map.layers.size, 14);
  assert.equal(map.sources.size, 11);
  assert.equal(map.getLayer('host-background').paint['background-color'], '#15212e', '宿主图层保留');
  assert.equal(map.getSource('host-study-area').type, 'geojson', '宿主源保留');
  assert.equal(map.getLayer('d11b-background'), undefined, '不添加 demo 背景层');
  assert.equal(map.getLayer('d11b-contours-intermediate').minzoom, 13);
  // 状态在重挂后恢复
  assert.equal(map.layoutProps['d11b-elevation'].visibility, 'visible');
  assert.equal(map.layoutProps['d11b-slope'].visibility, 'none');
  assert.equal(map.paintProps['d11b-slope']['raster-opacity'], 0.6);
  assert.equal(map.layoutProps['d11b-contours-intermediate'].visibility, 'visible');
  assert.equal(map.layoutProps['d11b-hotspots-core'].visibility, 'visible');
  assert.equal(map.layoutProps['d11b-viewshed-G046'].visibility, 'visible');
  assert.equal(map.layoutProps['d11b-viewshed-S018'].visibility, 'none');
  // 再次触发 styledata 且图层齐全：不重复添加
  map.emit('styledata');
  map.emit('styledata');
  assert.equal(addLayerCalls, 13);
  assert.equal(addSourceCalls, 10);
  // 重挂后 update 仍生效
  reg.setLayerVisibility('slope', true);
  assert.equal(map.layoutProps['d11b-slope'].visibility, 'visible');
  reg.setActiveViewshed('S014');
  assert.equal(map.layoutProps['d11b-viewshed-S014'].visibility, 'visible');
  assert.equal(map.layoutProps['d11b-viewshed-G046'].visibility, 'none');

  // destroy：移除监听、删除模块图层与源、保留宿主、之后 styledata 不再重挂
  reg.destroy();
  assert.equal(reg.isAttached(), false);
  assert.equal(map.listenerCount('styledata'), 0, 'destroy 应注销 styledata 监听');
  assert.equal(map.getLayer('host-background') !== undefined, true, '宿主图层保留');
  assert.equal(map.sources.has('host-study-area'), true, '宿主源保留');
  assert.deepEqual([...map.layers.keys()].filter((id) => id.startsWith('d11b-')), [], '模块图层全部移除');
  assert.deepEqual([...map.sources.keys()].filter((id) => id.startsWith('d11b-')), [], '模块源全部移除');
  hostStyle();
  map.emit('styledata');
  assert.equal(reg.isAttached(), false);
  assert.equal(map.layers.size, 1, 'destroy 后 styledata 不得再挂载模块图层');
  reg.destroy(); // 幂等
  // destroy 后重新 registerLayers（宿主卸载/重挂路径）
  const reg2 = registerLayers(map, { manifest, data: DATA, baseUrl: BASE });
  assert.equal(reg2.isAttached(), true);
  assert.equal(map.layers.size, 14);
  assert.equal(map.sources.size, 11);
  assert.equal(map.listenerCount('styledata'), 1);
});

/* ------------------------------------------------------------------ */
/* D13 新增：空间交叉索引 / 筛选计数 / 图层联动 / 2D-3D / 地形能力       */
/* ------------------------------------------------------------------ */
const clone = (v) => JSON.parse(JSON.stringify(v));
const recById = new Map(model.records.map((r) => [r.source_id, r]));
const summarizeCounts = (c) => ({
  m: c.matched_records,
  d: c.display_records,
  r: c.reliable_elevation_records,
  u: c.unreliable_elevation_records,
  nd: c.excluded_not_display,
  ne: c.excluded_no_reliable_elevation,
  no: c.excluded_out_of_elevation_range,
  s: c.sites,
  ha: c.hotspot_groups_active,
  ht: c.hotspot_total_records,
});
function expectCounts(sharedState, expected) {
  const c = cf.computeSpatialCounts(model, sharedState, { compact: true });
  assert.deepEqual(summarizeCounts(c), expected, JSON.stringify(sharedState));
  return c;
}
function makeHostMap() {
  const map = new FakeMap();
  const reset = () => {
    map.layers.clear();
    map.sources.clear();
    map.layoutProps = {};
    map.paintProps = {};
    map.filters = {};
    map.addSource('host-study-area', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
    map.addLayer({ id: 'host-background', type: 'background', paint: { 'background-color': '#15212e' } });
  };
  reset();
  return { map, reset };
}

/* ------------------------------------------------------------------ */
/* T21 空间模型校验、主题状态与夹具                                     */
/* ------------------------------------------------------------------ */
test('T21 空间模型校验（真实模型通过、篡改被拒）与主题状态/夹具匹配', () => {
  const v = cf.validateSpatialModel(model);
  assert.equal(v.ok, true, JSON.stringify(v.errors));
  assert.equal(v.version, 'B_D13_spatial_model_v1.0');
  assert.equal(v.recordCount, 1214);
  assert.equal(v.siteCount, 116);
  assert.equal(v.hotspotCount, 46);
  assert.equal(v.themeApproved, 0);
  assert.equal(v.themePending, 612);
  assert.equal(model.summary.links, 1214);
  assert.equal(model.summary.period_mapped, 913);
  assert.equal(model.summary.period_unmapped, 301);
  assert.equal(model.summary.reliable_elevation_field_true, 882);
  assert.equal(model.summary.reliable_elevation_derived_true, 882);
  assert.equal(model.summary.reliable_elevation_mismatch, 0);
  assert.equal(model.summary.theme_approved_tags, 0);
  assert.equal(model.summary.theme_pending_tags, 612);
  assert.equal(model.records.length, 1214);
  assert.equal(new Set(model.records.map((r) => r.source_id)).size, 1214);

  // 主题生产状态：612 候选全部 pending → 生产 themes 筛选结果恒为 0
  assert.equal(model.theme_status.approved_count, 0);
  assert.equal(model.theme_status.pending_count, 612);
  assert.equal(cf.computeSpatialCounts(model, { filters: { themes: ['T01'] } }).matched_records, 0);
  assert.equal(cf.computeSpatialCounts(model, { filters: { themes: ['T01', 'P02'] } }).display_records, 0);
  assert.equal(cf.isFilterActive({ themes: ['T01'] }), true);
  assert.deepEqual(cf.getFilterOptions(model, 'central').themes, []);
  assert.equal(cf.getFilterOptions(model, 'central').themeStatus.approved_count, 0);

  // 篡改检测
  const badDup = clone(model);
  badDup.records.push(clone(badDup.records[0]));
  let r = cf.validateSpatialModel(badDup);
  assert.equal(r.ok, false);
  assert.ok(r.errors.some((e) => e.includes('source_id 重复')));
  const badMissing = clone(model);
  badMissing.records.push({ name: '缺主键' });
  r = cf.validateSpatialModel(badMissing);
  assert.ok(r.errors.some((e) => e.includes('缺少 source_id')));
  const badRel = clone(model);
  const relRec = badRel.records.find((x) => x.reliable_elevation === true);
  assert.ok(relRec);
  relRec.elevation_m = null;
  r = cf.validateSpatialModel(badRel);
  assert.ok(r.errors.some((e) => e.includes('可靠高程标记')));
  const badClass = clone(model);
  badClass.hotspot_groups[0].class = 0;
  r = cf.validateSpatialModel(badClass);
  assert.ok(r.errors.some((e) => e.includes('static class 与计数不一致')));
  const badSum = clone(model);
  badSum.summary.reliable_elevation_mismatch = 1;
  r = cf.validateSpatialModel(badSum);
  assert.ok(r.errors.some((e) => e.includes('reliable_elevation_mismatch')));
  const badReq = clone(model);
  delete badReq.records[0].period_filter_periods;
  r = cf.validateSpatialModel(badReq);
  assert.ok(r.errors.some((e) => e.includes('period_filter_periods')));
  assert.equal(cf.validateSpatialModel(null).ok, false);
  assert.equal(cf.validateSpatialModel({}).ok, false);

  // 夹具：在结构化克隆上注入已审主题标签，验证匹配/OR 逻辑（不改生产模型文件）
  const fx = clone(model);
  const centralDisplay = fx.records.filter((x) => cf.inScope(x, 'central') && cf.isDisplayRecord(x));
  assert.ok(centralDisplay.length >= 3);
  centralDisplay[0].theme_ids = ['T01'];
  centralDisplay[1].theme_ids = ['T01', 'P02'];
  centralDisplay[2].theme_ids = ['P02'];
  assert.equal(cf.computeSpatialCounts(fx, { filters: { themes: ['T01'] } }).matched_records, 2);
  assert.equal(cf.computeSpatialCounts(fx, { filters: { themes: ['P02'] } }).matched_records, 2);
  assert.equal(cf.computeSpatialCounts(fx, { filters: { themes: ['T01', 'P02'] } }).matched_records, 3);
  const fxCounts = cf.computeSpatialCounts(fx, { filters: { themes: ['T01', 'P02'] } });
  assert.equal(fxCounts.display_records, 3);
  assert.equal(fxCounts.hotspot_total_records, 3);
  assert.equal(fxCounts.hotspot_groups_active > 0, true);
  assert.deepEqual(cf.getFilterOptions(fx, 'central').themes.sort(), ['P02', 'T01']);

  // 筛选选项（生产）
  const opts = cf.getFilterOptions(model, 'central');
  assert.ok(opts.periods.includes('唐') && opts.periods.includes('清'));
  assert.equal(new Set(opts.periods).size, opts.periods.length);
  assert.ok(opts.objectTypes.includes('碑碣') && opts.objectTypes.includes('摩崖题刻'));
  assert.ok(opts.scripts.includes('楷书'));
  assert.ok(opts.contentTypes.includes('诗文'));
  assert.ok(opts.regions.includes('岱顶及南天门'));
  assert.deepEqual(opts.coordGrades, ['C', 'D']);
  // 记录级坐标等级仅 C/D；B 级为站点参照点等级（定位可靠性符号 B_solid，见 sites）
  assert.deepEqual([...new Set(model.records.map((r) => r.coord_grade))].sort(), ['C', 'D']);
  assert.ok(model.sites.some((s) => s.coord_grade === 'B' && s.reliability_class === 'B_solid'));
  assert.ok(opts.elevationRange[0] <= opts.elevationRange[1]);
  assert.ok(opts.yearRange[0] <= opts.yearRange[1]);
});

/* ------------------------------------------------------------------ */
/* T22 范围基线与静态图层对账                                           */
/* ------------------------------------------------------------------ */
test('T22 范围基线计数与静态图层对账（central / full / extant_candidates）', () => {
  const central = cf.computeSpatialCounts(model, {});
  assert.deepEqual(summarizeCounts(central), { m: 913, d: 890, r: 671, u: 219, nd: 23, ne: 0, no: 0, s: 63, ha: 46, ht: 890 });
  assert.equal(central.scope, 'central');
  assert.equal(central.filter_active, false);
  assert.deepEqual(central.scope_counts, { records: 913, display_records: 890, reliable_elevation_records: 671 });
  assert.deepEqual(central.hotspot_class_counts, { 1: 25, 2: 6, 3: 6, 4: 5, 5: 4 });
  assert.deepEqual(central.reliability_points, {
    total: 111, with_matches: 63, zero_match: 48,
    b_solid: { total: 68, with_matches: 42 }, c_hollow: { total: 43, with_matches: 21 }, unlocated_sites: 5,
  });
  assert.equal(cf.computeSpatialCounts(model, { datasetScope: 'central' }).matched_records, 913);
  // 非法 scope 回退 central，未知 scope inScope 为 false
  const fallback = cf.computeSpatialCounts(model, { datasetScope: 'bogus' });
  assert.equal(fallback.scope, 'central');
  assert.equal(fallback.matched_records, 913);
  assert.equal(cf.inScope(recById.get('TSGW_322517_A2429'), 'bogus'), false);

  // 与 hotspots.geojson 逐组对账（0 mismatch）
  assert.equal(central.hotspot_groups.length, 46);
  let hm = 0;
  for (const f of hotspots.features) {
    const p = f.properties;
    const g = central.hotspot_groups.find((x) => x.hotspot_id === p.hotspot_id);
    if (!g) { hm += 1; continue; }
    if (g.count !== p.stone_mapped_records || g.class !== p.class
      || g.reliable_elevation_count !== p.reliable_elevation_records
      || g.static_count !== p.stone_mapped_records || g.static_class !== p.class) hm += 1;
  }
  assert.equal(hm, 0);
  assert.equal(central.hotspot_groups.reduce((s, g) => s + g.count, 0), 890);
  assert.equal(central.hotspot_groups.reduce((s, g) => s + g.static_reliable_elevation_count, 0), 671);
  assert.ok(central.hotspot_groups.every((g) => g.delta_vs_static === 0));

  // 与 location_reliability.geojson 逐站对账（0 mismatch）
  assert.equal(reliability.features.length, 111);
  let rm = 0;
  let linkedSum = 0;
  for (const f of reliability.features) {
    const p = f.properties;
    const exp = Number(p.linked_central_stone_mapped);
    linkedSum += exp;
    const b = central.sites_breakdown.find((x) => x.site_id === p.site_id);
    if (exp > 0) { if (!b || b.count !== exp) rm += 1; } else if (b) { rm += 1; }
  }
  assert.equal(rm, 0);
  assert.equal(linkedSum, 890);
  assert.equal(central.sites_breakdown.length, 63);
  assert.equal(central.sites_breakdown.reduce((s, x) => s + x.count, 0), 890);
  assert.equal(central.sites_breakdown.reduce((s, x) => s + x.reliable_elevation_count, 0), 671);

  // full / extant_candidates 基线
  const full = cf.computeSpatialCounts(model, { datasetScope: 'full' });
  assert.deepEqual(summarizeCounts(full), { m: 1214, d: 1167, r: 882, u: 285, nd: 47, ne: 0, no: 0, s: 103, ha: 46, ht: 950 });
  assert.deepEqual(full.hotspot_class_counts, { 1: 24, 2: 5, 3: 8, 4: 5, 5: 4 });
  assert.equal(full.reliability_points.total, 111);
  assert.equal(full.reliability_points.with_matches, 103);
  assert.equal(full.reliability_points.zero_match, 8);
  // full 热点合计 950 > 静态 890：非 central 但落在同一站点参照坐标的记录并入热点计数；static_* 仍是 central 基线
  const grew = full.hotspot_groups.filter((g) => g.delta_vs_static > 0);
  assert.ok(grew.length > 0);
  assert.equal(grew.reduce((s, g) => s + g.delta_vs_static, 0), 950 - 890);
  for (const g of full.hotspot_groups) {
    const p = hotspots.features.find((f) => f.properties.hotspot_id === g.hotspot_id).properties;
    assert.equal(g.static_count, p.stone_mapped_records);
    assert.equal(g.static_class, p.class);
  }
  const extant = cf.computeSpatialCounts(model, { datasetScope: 'extant_candidates' });
  assert.deepEqual(summarizeCounts(extant), { m: 859, d: 838, r: 632, u: 206, nd: 21, ne: 0, no: 0, s: 62, ha: 45, ht: 838 });
  assert.deepEqual(extant.hotspot_class_counts, { 1: 25, 2: 6, 3: 6, 4: 4, 5: 4 });
  assert.equal(extant.reliability_points.with_matches, 62);
  assert.equal(extant.hotspot_groups_active, 45);
  // 站点/热点明细与 compact 一致
  const compact = cf.computeSpatialCounts(model, {}, { compact: true });
  assert.equal(compact.hotspot_groups, undefined);
  assert.equal(compact.sites_breakdown, undefined);
  assert.equal(compact.matched_records, central.matched_records);
});

/* ------------------------------------------------------------------ */
/* T23 多维筛选与复合筛选                                               */
/* ------------------------------------------------------------------ */
test('T23 筛选维度与复合筛选（年代/年份/搜索/区域/类型/书体/内容/坐标等级/跨范围）', () => {
  expectCounts({ filters: { periods: ['唐'] } }, { m: 7, d: 7, r: 7, u: 0, nd: 0, ne: 0, no: 0, s: 4, ha: 4, ht: 7 });
  expectCounts({ filters: { periods: ['清'] } }, { m: 301, d: 296, r: 216, u: 80, nd: 5, ne: 0, no: 0, s: 38, ha: 29, ht: 296 });
  expectCounts({ filters: { periods: ['唐', '宋'] } }, { m: 27, d: 26, r: 23, u: 3, nd: 1, ne: 0, no: 0, s: 11, ha: 9, ht: 26 });
  expectCounts({ filters: { search: '岱庙' } }, { m: 2, d: 2, r: 2, u: 0, nd: 0, ne: 0, no: 0, s: 2, ha: 2, ht: 2 });
  expectCounts({ filters: { search: 'A2429' } }, { m: 1, d: 1, r: 0, u: 1, nd: 0, ne: 0, no: 0, s: 1, ha: 1, ht: 1 });
  expectCounts({ filters: { search: '  TSGW_322517_A2429 ' } }, { m: 1, d: 1, r: 0, u: 1, nd: 0, ne: 0, no: 0, s: 1, ha: 1, ht: 1 });
  expectCounts({ filters: { search: 'tsgw_322517_a2429' } }, { m: 1, d: 1, r: 0, u: 1, nd: 0, ne: 0, no: 0, s: 1, ha: 1, ht: 1 });
  expectCounts({ filters: { yearRange: [618, 907] } }, { m: 6, d: 6, r: 6, u: 0, nd: 0, ne: 0, no: 0, s: 3, ha: 3, ht: 6 });
  expectCounts({ filters: { yearRange: [1900, 2000] } }, { m: 254, d: 250, r: 179, u: 71, nd: 4, ne: 0, no: 0, s: 42, ha: 33, ht: 250 });
  expectCounts({ filters: { regions: ['岱顶及南天门'] } }, { m: 186, d: 182, r: 172, u: 10, nd: 4, ne: 0, no: 0, s: 18, ha: 14, ht: 182 });
  expectCounts({ filters: { regions: ['岱顶及南天门'], periods: ['清'] } }, { m: 45, d: 44, r: 43, u: 1, nd: 1, ne: 0, no: 0, s: 7, ha: 7, ht: 44 });
  expectCounts({ filters: { regions: ['岱庙'], periods: ['明', '清'], objectTypes: ['碑碣'] } }, { m: 108, d: 108, r: 46, u: 62, nd: 0, ne: 0, no: 0, s: 6, ha: 4, ht: 108 });
  expectCounts({ filters: { objectTypes: ['摩崖题刻'], scripts: ['楷书'] } }, { m: 280, d: 268, r: 234, u: 34, nd: 12, ne: 0, no: 0, s: 39, ha: 32, ht: 268 });
  expectCounts({ filters: { contentTypes: ['诗文'] } }, { m: 121, d: 119, r: 57, u: 62, nd: 2, ne: 0, no: 0, s: 26, ha: 22, ht: 119 });
  expectCounts({ filters: { coordGrades: ['C'] } }, { m: 891, d: 890, r: 671, u: 219, nd: 1, ne: 0, no: 0, s: 63, ha: 46, ht: 890 });
  expectCounts({ filters: { coordGrades: ['D'] } }, { m: 22, d: 0, r: 0, u: 0, nd: 22, ne: 0, no: 0, s: 0, ha: 0, ht: 0 });
  expectCounts({ filters: { periods: ['清'], coordGrades: ['C'], contentTypes: ['建修'] } }, { m: 32, d: 32, r: 26, u: 6, nd: 0, ne: 0, no: 0, s: 16, ha: 13, ht: 32 });
  expectCounts({ datasetScope: 'full', filters: { periods: ['唐'] } }, { m: 7, d: 7, r: 7, u: 0, nd: 0, ne: 0, no: 0, s: 4, ha: 4, ht: 7 });
  expectCounts({ datasetScope: 'extant_candidates', filters: { periods: ['唐'] } }, { m: 7, d: 7, r: 7, u: 0, nd: 0, ne: 0, no: 0, s: 4, ha: 4, ht: 7 });
  expectCounts({ datasetScope: 'full', filters: { periods: ['唐'], regions: ['岱顶及南天门'] } }, { m: 1, d: 1, r: 1, u: 0, nd: 0, ne: 0, no: 0, s: 1, ha: 1, ht: 1 });

  // 唐 筛选的 7 条记录主键（与独立复算一致）
  const tang = cf.filterSpatialRecords(model, { filters: { periods: ['唐'] } });
  assert.deepEqual(tang.map((r) => r.source_id).sort(), [
    'TSGW_322517_A1585', 'TSGW_322517_A1983', 'TSGW_322517_A2032', 'TSGW_322517_A2055',
    'TSGW_322517_A2056', 'TSGW_322517_A2057', 'TSGW_322517_A2058',
  ]);
  // periods 与 yearRange 语义不同：唐=7 条，618–907 年=6 条
  assert.equal(cf.computeSpatialCounts(model, { filters: { periods: ['唐'] } }).matched_records, 7);
  assert.equal(cf.computeSpatialCounts(model, { filters: { yearRange: [618, 907] } }).matched_records, 6);
  // 年份区间：未映射记录（301 条）不落入 yearRange
  assert.equal(model.records.filter((r) => !r.period_mapped).length, 301);
  assert.ok(cf.filterSpatialRecords(model, { filters: { yearRange: [1900, 2000] } }).every((r) => r.period_mapped));

  // 规范化与匹配
  assert.deepEqual(cf.normalizeFilters({ dynasties: ['唐', '唐', '', 3] }).periods, ['唐']);
  assert.deepEqual(cf.normalizeFilters({ periods: ['唐'], scripts: ['楷书'] }).scripts, ['楷书']);
  assert.deepEqual(cf.normalizeRange([400, 200]), [200, 400]);
  assert.equal(cf.normalizeRange([null, 1]), null);
  assert.equal(cf.normalizeRange('x'), null);
  assert.equal(cf.normalizeRange([1]), null);
  assert.deepEqual(cf.normalizeFilters({ elevationRange: [900, 100] }).elevationRange, [100, 900]);
  assert.equal(cf.normalizeSearch('  TSGW_322517_A2429 '), 'tsgw_322517_a2429');
  assert.equal(cf.matchesSpatialFilters(recById.get('TSGW_322517_A2429'), { search: 'a2429' }), true);
  assert.equal(cf.matchesSpatialFilters(recById.get('TSGW_322517_A2429'), { search: '冯玉祥' }), true);
  assert.equal(cf.matchesSpatialFilters(recById.get('TSGW_322517_A2429'), { periods: ['唐'] }), false);
  assert.equal(cf.matchesSpatialFilters(recById.get('TSGW_322517_A2429'), { periods: ['中华人民共和国'] }), true);
  assert.deepEqual(cf.normalizeSpatialState({ datasetScope: 'full', viewMode: '3d' }).viewMode, '3d');
  assert.equal(cf.normalizeSpatialState({ viewMode: 'globe' }).viewMode, '2d');
  assert.equal(cf.normalizeSpatialState({ datasetScope: 'x' }).datasetScope, 'central');
  assert.equal(cf.isFilterActive({}), false);
  assert.equal(cf.isFilterActive({ periods: [] }), false);
});

/* ------------------------------------------------------------------ */
/* T24 展示全集与可靠高程分析子集                                       */
/* ------------------------------------------------------------------ */
test('T24 地图展示全集 ≠ 可靠高程分析子集（未可靠高程记录不混入可靠统计）', () => {
  expectCounts({ filters: { elevationRange: [200, 400] } }, { m: 93, d: 93, r: 93, u: 0, nd: 0, ne: 219, no: 578, s: 11, ha: 11, ht: 93 });
  expectCounts({ filters: { elevationRange: [1500, 2000] } }, { m: 120, d: 120, r: 120, u: 0, nd: 0, ne: 219, no: 551, s: 5, ha: 5, ht: 120 });
  // 全高程区间：仅可靠高程分析子集（671）被计入，219 条展示记录因无可靠高程被排除且不填 0
  expectCounts({ filters: { elevationRange: [0, 5000] } }, { m: 671, d: 671, r: 671, u: 0, nd: 0, ne: 219, no: 0, s: 42, ha: 42, ht: 671 });
  const central = cf.computeSpatialCounts(model, {});
  assert.equal(central.display_records - central.reliable_elevation_records, 219);
  assert.equal(central.excluded_no_reliable_elevation, 0);
  assert.equal(central.excluded_out_of_elevation_range, 0);
  // 展示全集 1167（full）/ 可靠高程子集 882（full）
  assert.equal(model.records.filter((r) => cf.isDisplayRecord(r)).length, 1167);
  assert.equal(model.records.filter((r) => cf.isReliableElevationRecord(r)).length, 882);
  assert.equal(model.records.filter((r) => cf.isDisplayRecord(r) && !cf.isReliableElevationRecord(r)).length, 285);

  // 不可靠记录：可展示、有高程数值 216.9，但不是可靠高程记录，也不被高程筛选命中
  const a2429 = recById.get('TSGW_322517_A2429');
  assert.equal(cf.isDisplayRecord(a2429), true);
  assert.equal(a2429.reliable_elevation, false);
  assert.equal(a2429.reliable_for_elevation, false);
  assert.equal(cf.isReliableElevationRecord(a2429), false);
  assert.equal(a2429.elevation_m, 216.9);
  assert.equal(cf.matchesSpatialFilters(a2429, { elevationRange: [200, 400] }), false);
  const inRange = cf.filterSpatialRecords(model, { filters: { elevationRange: [200, 400] } });
  assert.equal(inRange.some((r) => r.source_id === 'TSGW_322517_A2429'), false);
  assert.equal(inRange.length, 93);
  assert.ok(inRange.every((r) => cf.isReliableElevationRecord(r)));

  // 每条可靠高程记录必须同时是展示记录且三项条件齐全
  for (const r of model.records) {
    if (cf.isReliableElevationRecord(r)) {
      assert.equal(cf.isDisplayRecord(r), true);
      assert.equal(r.reliable_for_elevation, true);
      assert.equal(r.reliable_elevation, true);
      assert.ok(Number.isFinite(r.elevation_m));
    }
  }
  assert.equal(cf.isReliableElevationRecord({ ...a2429, reliable_for_elevation: true, reliable_elevation: true, elevation_m: 216.9 }), true);
  assert.equal(cf.isReliableElevationRecord({ ...a2429, reliable_for_elevation: true, reliable_elevation: true, elevation_m: null }), false);
  assert.equal(cf.isReliableElevationRecord({ ...a2429, reliable_for_elevation: true, reliable_elevation: true, elevation_m: undefined }), false);
  assert.equal(cf.isReliableElevationRecord({ ...a2429, stone_map_eligible: false }), false);

  // 热点/站点的可靠高程计数不超过其展示计数；站点合计等于 reliable_elevation_records
  // （热点组仅覆盖已映射 hotspot_id 的站点：full 有 217 条展示记录位于 46 组热点之外的站点，故热点合计 ≤ 展示合计）
  for (const st of [{}, { filters: { periods: ['清'] } }, { datasetScope: 'full' }, { filters: { elevationRange: [200, 400] } }]) {
    const c = cf.computeSpatialCounts(model, st, { compact: true });
    const fullC = cf.computeSpatialCounts(model, st);
    for (const g of fullC.hotspot_groups) {
      assert.ok(g.reliable_elevation_count <= g.count);
      assert.ok(g.reliable_elevation_count >= 0);
    }
    const hsRelSum = fullC.hotspot_groups.reduce((s, g) => s + g.reliable_elevation_count, 0);
    assert.ok(hsRelSum <= c.reliable_elevation_records);
    assert.equal(fullC.hotspot_total_records, c.hotspot_total_records);
    assert.ok(fullC.hotspot_total_records <= c.display_records);
    for (const b of fullC.sites_breakdown) assert.ok(b.reliable_elevation_count <= b.count);
    assert.equal(fullC.sites_breakdown.reduce((s, b) => s + b.reliable_elevation_count, 0), c.reliable_elevation_records);
    assert.equal(fullC.sites_breakdown.reduce((s, b) => s + b.count, 0), c.display_records);
    if (c.scope === 'central') {
      assert.equal(hsRelSum, c.reliable_elevation_records);
      assert.equal(fullC.hotspot_total_records, c.display_records);
    }
  }
  const fullC = cf.computeSpatialCounts(model, { datasetScope: 'full' });
  assert.equal(fullC.display_records - fullC.hotspot_total_records, 217);
  assert.equal(fullC.reliable_elevation_records - fullC.hotspot_groups.reduce((s, g) => s + g.reliable_elevation_count, 0), 197);
  assert.equal(fullC.sites_breakdown.reduce((s, b) => s + b.count, 0), 1167);
});

/* ------------------------------------------------------------------ */
/* T25 图层数据派生（不修改静态数据）                                   */
/* ------------------------------------------------------------------ */
test('T25 buildFilteredLayerData：不修改静态数据；基线复现静态值；唐筛选与 full 范围重写计数', () => {
  const baseData = { hotspots, reliability };
  const before = JSON.stringify(baseData);
  // 无模型：原样返回
  const none = cf.buildFilteredLayerData(null, baseData, {});
  assert.equal(none.hotspots, hotspots);
  assert.equal(none.reliability, reliability);
  assert.equal(none.filter_active, false);
  assert.equal(none.summary, null);

  // central 无筛选：与静态图层逐要素一致
  const baseF = cf.buildFilteredLayerData(model, baseData, {});
  assert.equal(baseF.filter_active, false);
  assert.equal(baseF.hotspots.features.length, 46);
  assert.equal(baseF.reliability.features.length, 111);
  let hsMism = 0;
  for (const f0 of hotspots.features) {
    const p0 = f0.properties;
    const p1 = baseF.hotspots.features.find((f) => f.properties.hotspot_id === p0.hotspot_id).properties;
    if (p1.stone_mapped_records !== p0.stone_mapped_records || p1.class !== p0.class
      || p1.reliable_elevation_records !== p0.reliable_elevation_records || p1.unique_objects !== p0.unique_objects
      || p1.unique_inscriptions !== p0.unique_inscriptions || p1.records_without_inscription_id !== p0.records_without_inscription_id
      || p1.static_stone_mapped_records !== p0.stone_mapped_records || p1.static_class !== p0.class
      || p1.static_reliable_elevation_records !== p0.reliable_elevation_records
      || p1.filtered_zero !== false || p1.filter_active !== false || p1.filtered_records !== p1.stone_mapped_records) hsMism += 1;
  }
  assert.equal(hsMism, 0);
  let relMism = 0;
  for (const f0 of reliability.features) {
    const p0 = f0.properties;
    const p1 = baseF.reliability.features.find((f) => f.properties.site_id === p0.site_id).properties;
    if (Number(p1.linked_central_stone_mapped) !== Number(p0.linked_central_stone_mapped)
      || Number(p1.static_linked_central_stone_mapped) !== Number(p0.linked_central_stone_mapped)
      || p1.matched_records !== Number(p0.linked_central_stone_mapped)
      || p1.filtered_zero !== false || p1.filter_active !== false) relMism += 1;
  }
  assert.equal(relMism, 0);
  assert.equal(baseF.summary.hotspots_total, 46);
  assert.equal(baseF.summary.hotspots_with_records, 46);
  assert.equal(baseF.summary.hotspot_total_records, 890);
  assert.equal(baseF.summary.reliability_points_total, 111);
  assert.equal(baseF.summary.reliability_points_with_matches, 63);
  assert.equal(baseF.summary.reliability_points_zero_match, 48);

  // 唐 筛选
  const tang = cf.buildFilteredLayerData(model, baseData, { filters: { periods: ['唐'] } });
  assert.equal(tang.filter_active, true);
  assert.equal(tang.hotspots.features.length, 46, '46 组热点要素全部保留');
  const hs1 = tang.hotspots.features.find((f) => f.properties.hotspot_id === 'HS01').properties;
  assert.equal(hs1.stone_mapped_records, 4);
  assert.equal(hs1.class, 1);
  assert.equal(hs1.reliable_elevation_records, 4);
  assert.equal(hs1.static_stone_mapped_records, 123);
  assert.equal(hs1.static_class, 5);
  assert.equal(hs1.static_reliable_elevation_records, 32);
  assert.equal(hs1.filtered_class, 1);
  assert.equal(hs1.filtered_records, 4);
  assert.equal(hs1.filter_active, true);
  assert.equal(hs1.filtered_zero, false);
  const zeroHs = tang.hotspots.features.filter((f) => f.properties.filtered_zero);
  assert.equal(zeroHs.length, 42);
  for (const f of zeroHs) {
    assert.equal(f.properties.stone_mapped_records, 0);
    assert.equal(f.properties.class, 0);
    assert.equal(f.properties.reliable_elevation_records, 0);
  }
  assert.equal(tang.hotspots.features.reduce((s, f) => s + f.properties.stone_mapped_records, 0), 7);
  assert.equal(tang.reliability.features.length, 111, '111 个可靠性点全部保留');
  const s1r = tang.reliability.features.find((f) => f.properties.site_id === 'S001');
  assert.equal(s1r.properties.linked_central_stone_mapped, 4);
  assert.equal(s1r.properties.static_linked_central_stone_mapped, 32);
  assert.equal(s1r.properties.matched_reliable_elevation_records, 4);
  assert.equal(s1r.properties.filtered_zero, false);
  // 符号/等级/坐标不变
  const s1base = reliability.features.find((f) => f.properties.site_id === 'S001');
  assert.equal(s1r.properties.reliability_class, s1base.properties.reliability_class);
  assert.equal(s1r.geometry.coordinates[0], s1base.geometry.coordinates[0]);
  assert.equal(s1r.geometry.coordinates[1], s1base.geometry.coordinates[1]);
  assert.equal(tang.reliability.features.filter((f) => f.properties.filtered_zero).length, 107);
  assert.equal(tang.summary.hotspots_with_records, 4);
  assert.equal(tang.summary.hotspot_total_records, 7);
  assert.equal(tang.summary.reliability_points_with_matches, 4);
  assert.equal(tang.summary.reliability_points_zero_match, 107);

  // full 范围：热点计数可高于静态基线（HS03 83 > 79），static_* 仍是 central 基线
  const full = cf.buildFilteredLayerData(model, baseData, { datasetScope: 'full' });
  const fullCounts = cf.computeSpatialCounts(model, { datasetScope: 'full' });
  assert.equal(full.hotspots.features.reduce((s, f) => s + f.properties.stone_mapped_records, 0), 950);
  for (const f of full.hotspots.features) {
    const p = f.properties;
    const g = fullCounts.hotspot_groups.find((x) => x.hotspot_id === p.hotspot_id);
    assert.equal(p.stone_mapped_records, g.count);
    assert.equal(p.class, g.class);
    assert.equal(p.reliable_elevation_records, g.reliable_elevation_count);
    assert.equal(p.static_stone_mapped_records, hotspots.features.find((x) => x.properties.hotspot_id === p.hotspot_id).properties.stone_mapped_records);
  }
  const hs3f = full.hotspots.features.find((f) => f.properties.hotspot_id === 'HS03').properties;
  assert.equal(hs3f.stone_mapped_records, 83);
  assert.equal(hs3f.static_stone_mapped_records, 79);
  assert.equal(hs3f.class, 5);
  // 原数据未被修改
  assert.equal(before, JSON.stringify(baseData));
});

/* ------------------------------------------------------------------ */
/* T26 选中派生（与 2D/3D 视角无关）                                    */
/* ------------------------------------------------------------------ */
test('T26 deriveSelection：记录/站点/热点/未知与未落图选择，坐标与可靠性表达稳定且与视角无关', () => {
  // 记录选择
  const s = cf.deriveSelection(model, { selectedSourceId: 'TSGW_322517_A2429' });
  assert.equal(s.source, 'source');
  assert.equal(s.valid_source, true);
  assert.deepEqual(s.selected, { source_id: 'TSGW_322517_A2429', inscription_id: null, site_id: 'G057', hotspot_id: 'HS09' });
  assert.equal(s.matches_scope, true);
  assert.equal(s.matches_filters, true);
  assert.equal(s.displayed, true);
  assert.equal(s.record.name, '冯玉祥、赵望云诗画碑四十八首');
  assert.equal(s.record.site_id, 'G057');
  assert.equal(s.site.site_id, 'G057');
  assert.equal(s.site.name, '烈士祠');
  assert.deepEqual(s.coordinates, { lon: 117.1109933, lat: 36.2068066, source: 'site_reference' });
  assert.equal(s.reliability.reliability_class, 'C_hollow');
  assert.equal(s.reliability.symbol, 'hollow_ring');
  assert.equal(s.reliability.coord_grade, 'C');
  assert.ok(s.reliability.label.includes('空心圆'));
  assert.equal(s.reliability.coord_quality, 'osm_adjacent');
  assert.equal(s.reliability.coord_accuracy_m, 50);
  assert.equal(s.reliability.proxy_point, true);
  assert.equal(s.hotspot.hotspot_id, 'HS09');
  assert.equal(s.hotspot.source, 'record');
  assert.equal(s.hotspot.count, 35);
  assert.equal(s.hotspot.class, 4);
  assert.equal(s.hotspot.reliable_elevation_count, 0);
  assert.equal(s.hotspot.static_count, 35);
  assert.equal(s.hotspot.static_class, 4);
  assert.equal(s.hotspot.primary_site_id, 'G057');
  assert.equal(s.hotspot.primary_site_name, '烈士祠');
  assert.deepEqual(s.site_matched, { site_id: 'G057', count: 35, reliable_elevation_count: 0 });

  // 2D/3D：除 view_mode 外完全相同
  const s2d = cf.deriveSelection(model, { selectedSourceId: 'TSGW_322517_A2429', viewMode: '2d' });
  const s3d = cf.deriveSelection(model, { selectedSourceId: 'TSGW_322517_A2429', viewMode: '3d' });
  assert.equal(s2d.view_mode, '2d');
  assert.equal(s3d.view_mode, '3d');
  const a2 = clone(s2d); delete a2.view_mode;
  const a3 = clone(s3d); delete a3.view_mode;
  assert.deepEqual(a3, a2);
  const c2 = cf.computeSpatialCounts(model, { viewMode: '2d' });
  const c3 = cf.computeSpatialCounts(model, { viewMode: '3d' });
  delete c2.view_mode; delete c3.view_mode;
  assert.deepEqual(c3, c2);

  // 唐 筛选下：记录不在筛选结果中（displayed=false），但坐标/可靠性/热点静态值仍可解释
  const st = cf.deriveSelection(model, { filters: { periods: ['唐'] }, selectedSourceId: 'TSGW_322517_A2429' });
  assert.equal(st.matches_scope, true);
  assert.equal(st.matches_filters, false);
  assert.equal(st.displayed, false);
  assert.deepEqual(st.coordinates, { lon: 117.1109933, lat: 36.2068066, source: 'site_reference' });
  assert.equal(st.reliability.reliability_class, 'C_hollow');
  assert.equal(st.reliability.symbol, 'hollow_ring');
  assert.equal(st.hotspot.hotspot_id, 'HS09');
  assert.equal(st.hotspot.count, 0);
  assert.equal(st.hotspot.class, 0);
  assert.equal(st.hotspot.static_count, 35);
  assert.equal(st.hotspot.static_class, 4);
  assert.deepEqual(st.site_matched, { site_id: 'G057', count: 0, reliable_elevation_count: 0 });

  // 站点选择：S001 岱庙（B 级实心圆）
  const site = cf.deriveSelection(model, { selectedSiteId: 'S001' });
  assert.equal(site.source, 'site');
  assert.equal(site.valid_source, null);
  assert.deepEqual(site.selected, { source_id: null, inscription_id: null, site_id: 'S001', hotspot_id: 'HS01' });
  assert.equal(site.displayed, true);
  assert.deepEqual(site.coordinates, { lon: 117.125082, lat: 36.194706, source: 'site_reference' });
  assert.equal(site.reliability.reliability_class, 'B_solid');
  assert.equal(site.reliability.symbol, 'solid_circle');
  assert.equal(site.reliability.label, 'B 级 · 实心圆（可靠定位点）');
  assert.equal(site.reliability.coord_grade, 'B');
  assert.equal(site.reliability.proxy_point, false);
  assert.equal(site.hotspot.hotspot_id, 'HS01');
  assert.equal(site.hotspot.source, 'site');
  assert.equal(site.hotspot.count, 123);
  assert.equal(site.hotspot.class, 5);
  assert.equal(site.hotspot.reliable_elevation_count, 32);
  assert.equal(site.hotspot.static_count, 123);
  assert.equal(site.hotspot.static_class, 5);
  assert.equal(site.hotspot.primary_site_id, 'S001');
  assert.equal(site.hotspot.primary_site_name, '岱庙');
  assert.deepEqual(site.hotspot.site_ids, ['G003', 'G004', 'G006', 'G007', 'S001']);
  assert.deepEqual(site.site_matched, { site_id: 'S001', count: 32, reliable_elevation_count: 32 });
  assert.equal(site.site.plotted, true);

  // 唐 筛选下 S001：选择保留，热点计数 4、静态 123
  const siteTang = cf.deriveSelection(model, { filters: { periods: ['唐'] }, selectedSiteId: 'S001' });
  assert.equal(siteTang.displayed, true);
  assert.equal(siteTang.hotspot.hotspot_id, 'HS01');
  assert.equal(siteTang.hotspot.count, 4);
  assert.equal(siteTang.hotspot.class, 1);
  assert.equal(siteTang.hotspot.reliable_elevation_count, 4);
  assert.equal(siteTang.hotspot.static_count, 123);
  assert.deepEqual(siteTang.site_matched, { site_id: 'S001', count: 4, reliable_elevation_count: 4 });

  // 显式热点选择：主站参照坐标与可靠性
  const hot = cf.deriveSelection(model, { selectedHotspotId: 'HS09' });
  assert.equal(hot.source, 'hotspot');
  assert.equal(hot.selected.hotspot_id, 'HS09');
  assert.equal(hot.selected.site_id, 'G057');
  assert.equal(hot.hotspot.source, 'explicit');
  assert.equal(hot.hotspot.count, 35);
  assert.deepEqual(hot.coordinates, { lon: 117.1109933, lat: 36.2068066, source: 'site_reference' });
  assert.equal(hot.site.site_id, 'G057');
  assert.equal(hot.reliability.reliability_class, 'C_hollow');

  // 记录选择优先于站点选择
  const prio = cf.deriveSelection(model, { selectedSourceId: 'TSGW_322517_A2429', selectedSiteId: 'S001' });
  assert.equal(prio.source, 'source');
  assert.equal(prio.selected.site_id, 'G057');

  // 未知 source_id
  const unk = cf.deriveSelection(model, { selectedSourceId: 'NOPE_404' });
  assert.equal(unk.source, 'source_unknown');
  assert.equal(unk.valid_source, false);
  assert.equal(unk.record, null);
  assert.equal(unk.selected.source_id, 'NOPE_404');
  assert.equal(unk.selected.site_id, null);
  assert.equal(unk.selected.hotspot_id, null);
  assert.equal(unk.coordinates, null);
  assert.equal(unk.reliability, null);
  assert.equal(unk.hotspot, null);
  assert.equal(unk.displayed, null);

  // 未落图站点（G013，空坐标 Q 级）：坐标为 null，绝不填 0；无符号/热点
  const g013 = cf.deriveSelection(model, { selectedSiteId: 'G013' });
  assert.equal(g013.source, 'site');
  assert.equal(g013.displayed, false);
  assert.equal(g013.coordinates, null);
  assert.equal(g013.reliability, null);
  assert.equal(g013.hotspot, null);
  assert.equal(g013.site.plotted, false);
  assert.equal(g013.site.lon, null);
  assert.deepEqual(g013.site_matched, { site_id: 'G013', count: 0, reliable_elevation_count: 0 });

  // 无选择
  const noneSel = cf.deriveSelection(model, {});
  assert.equal(noneSel.source, 'none');
  assert.equal(noneSel.selected.source_id, null);
  assert.equal(noneSel.coordinates, null);
  assert.equal(noneSel.hotspot, null);
  assert.equal(noneSel.displayed, null);
});

/* ------------------------------------------------------------------ */
/* T27 registerLayers + 模型：筛选联动、2D/3D、选择                     */
/* ------------------------------------------------------------------ */
test('T27 registerLayers + 空间模型：基线、applySharedState 筛选联动、2D↔3D 不变、选择与清空', () => {
  const { map } = makeHostMap();
  const reg = registerLayers(map, {
    manifest, data: DATA, baseUrl: BASE, model,
    state: { visible: { elevation: true, slope: false, contours: true, hotspots: true, viewshed: true, location_reliability: true }, activeViewshed: 'S018' },
    sharedState: {},
  });
  assert.equal(reg.ok, true);
  assert.equal(reg.isAttached(), true);
  assert.equal(map.layers.size, 14);
  assert.equal(map.sources.size, 11);
  // 基线计数（返回副本）
  let c = reg.getSpatialCounts();
  assert.equal(c.scope, 'central');
  assert.equal(c.filter_active, false);
  assert.equal(c.matched_records, 913);
  assert.equal(c.display_records, 890);
  assert.equal(c.reliable_elevation_records, 671);
  c.matched_records = 1;
  c.hotspot_groups.length = 0;
  assert.equal(reg.getSpatialCounts().matched_records, 913);
  assert.equal(reg.getSpatialCounts().hotspot_groups.length, 46);
  assert.equal(reg.getDataSummary().matched_records, 913);
  // 图层表现
  assert.deepEqual(map.filters['d11b-hotspots-core'], ['>', ['get', 'stone_mapped_records'], 0]);
  assert.ok(JSON.stringify(map.paintProps['d11b-reliability']['circle-opacity']).includes('filtered_zero'));
  let hsSrc = map.getSource('d11b-hotspots').data;
  assert.equal(hsSrc.features.length, 46);
  const hs1 = hsSrc.features.find((f) => f.properties.hotspot_id === 'HS01').properties;
  assert.equal(hs1.stone_mapped_records, 123);
  assert.equal(hs1.static_stone_mapped_records, 123);
  assert.equal(hs1.filtered_zero, false);
  assert.equal(map.getSource('d11b-location-reliability').data.features.length, 111);
  assert.deepEqual(map.filters['d11b-hotspots-halo'], ['==', ['get', 'hotspot_id'], '__none__']);
  assert.deepEqual(map.filters['d11b-reliability-halo'], ['==', ['get', 'site_id'], '__none__']);
  assert.equal(reg.getSelectionDetail().source, 'none');

  // 唐 + 选中 S001
  const tangState = {
    datasetScope: 'central', viewMode: '2d', filters: { periods: ['唐'] },
    selectedSourceId: null, selectedInscriptionId: null, selectedSiteId: 'S001', selectedHotspotId: null,
  };
  let res = reg.applySharedState(tangState);
  assert.equal(res.ok, true);
  assert.equal(res.counts.matched_records, 7);
  assert.equal(res.counts.display_records, 7);
  assert.equal(res.counts.reliable_elevation_records, 7);
  assert.equal(res.counts.sites, 4);
  assert.equal(res.counts.hotspot_groups_active, 4);
  assert.equal(res.selection.source, 'site');
  assert.equal(res.selection.selected.site_id, 'S001');
  assert.equal(res.selection.selected.hotspot_id, 'HS01');
  assert.equal(res.selection.displayed, true);
  assert.equal(res.selection.hotspot.hotspot_id, 'HS01');
  assert.equal(res.selection.hotspot.count, 4);
  assert.equal(res.selection.hotspot.static_count, 123);
  assert.deepEqual(res.selection.coordinates, { lon: 117.125082, lat: 36.194706, source: 'site_reference' });
  assert.equal(res.selection.reliability.reliability_class, 'B_solid');
  assert.equal(res.selection.reliability.symbol, 'solid_circle');
  assert.equal(res.selection.site_matched.count, 4);
  assert.equal(res.layerState.selectedSiteId, 'S001');
  assert.equal(res.layerState.selectedHotspotId, 'HS01');
  hsSrc = map.getSource('d11b-hotspots').data;
  assert.equal(hsSrc.features.length, 46);
  const hs1t = hsSrc.features.find((f) => f.properties.hotspot_id === 'HS01').properties;
  assert.equal(hs1t.stone_mapped_records, 4);
  assert.equal(hs1t.class, 1);
  assert.equal(hs1t.static_stone_mapped_records, 123);
  assert.equal(hs1t.static_class, 5);
  assert.equal(hs1t.reliable_elevation_records, 4);
  assert.equal(hs1t.filtered_zero, false);
  assert.equal(hsSrc.features.filter((f) => f.properties.filtered_zero).length, 42);
  assert.equal(hsSrc.features.reduce((s, f) => s + f.properties.stone_mapped_records, 0), 7);
  const relSrc = map.getSource('d11b-location-reliability').data;
  assert.equal(relSrc.features.length, 111);
  const s1r = relSrc.features.find((f) => f.properties.site_id === 'S001').properties;
  assert.equal(s1r.linked_central_stone_mapped, 4);
  assert.equal(s1r.static_linked_central_stone_mapped, 32);
  assert.equal(s1r.filtered_zero, false);
  assert.equal(relSrc.features.filter((f) => f.properties.filtered_zero).length, 107);
  assert.ok(map.getSource('d11b-hotspots').setDataCalls >= 1);
  assert.ok(map.getSource('d11b-location-reliability').setDataCalls >= 1);
  assert.deepEqual(map.filters['d11b-hotspots-halo'], ['==', ['get', 'hotspot_id'], 'HS01']);
  assert.deepEqual(map.filters['d11b-reliability-halo'], ['==', ['get', 'site_id'], 'S001']);
  const detS = reg.getSelectionDetail();
  assert.equal(detS.selected.site_id, 'S001');
  assert.equal(detS.hotspot.count, 4);
  assert.equal(detS.coordinates.lon, 117.125082);
  // 活动数据与静态基线数据分离
  const active = reg.getActiveData();
  assert.equal(active.hotspots.features.length, 46);
  assert.equal(active.hotspots.features.find((f) => f.properties.hotspot_id === 'HS01').properties.stone_mapped_records, 4);
  assert.equal(DATA.hotspots.features.find((f) => f.properties.hotspot_id === 'HS01').properties.stone_mapped_records, 123);

  // 2D ↔ 3D：计数、选中、图层数据完全一致
  const snapSrc = JSON.stringify({ h: map.getSource('d11b-hotspots').data, r: map.getSource('d11b-location-reliability').data });
  const res3d = reg.applySharedState({ ...tangState, viewMode: '3d' });
  assert.equal(res3d.counts.matched_records, 7);
  const rc2 = clone(res.counts); delete rc2.view_mode;
  const rc3 = clone(res3d.counts); delete rc3.view_mode;
  assert.deepEqual(rc3, rc2);
  const sel2 = clone(res.selection); delete sel2.view_mode;
  const sel3 = clone(res3d.selection); delete sel3.view_mode;
  assert.deepEqual(sel3, sel2);
  assert.equal(JSON.stringify({ h: map.getSource('d11b-hotspots').data, r: map.getSource('d11b-location-reliability').data }), snapSrc);
  assert.equal(reg.getSpatialState().viewMode, '3d');
  // 局部更新 viewMode 保留筛选与选中
  const resPartial = reg.applySharedState({ viewMode: '2d' });
  assert.equal(resPartial.counts.matched_records, 7);
  assert.equal(resPartial.selection.selected.site_id, 'S001');
  assert.equal(resPartial.selection.selected.hotspot_id, 'HS01');
  assert.equal(resPartial.selection.hotspot.count, 4);
  assert.deepEqual(resPartial.selection.coordinates, { lon: 117.125082, lat: 36.194706, source: 'site_reference' });
  assert.equal(map.getSource('d11b-hotspots').data.features.find((f) => f.properties.hotspot_id === 'HS01').properties.stone_mapped_records, 4);

  // SET_FILTERS（选择保留）：清 → S001 仍选中并显示当前计数 8
  const qing = reg.applySharedState({
    datasetScope: 'central', viewMode: '2d', filters: { periods: ['清'] },
    selectedSourceId: null, selectedSiteId: 'S001', selectedHotspotId: null,
  });
  assert.equal(qing.counts.matched_records, 301);
  assert.equal(qing.selection.selected.site_id, 'S001');
  assert.equal(qing.selection.displayed, true);
  assert.equal(qing.selection.site_matched.count, 8);
  assert.equal(qing.selection.hotspot.count, qing.counts.hotspot_groups.find((g) => g.hotspot_id === 'HS01').count);

  // 选中记录：坐标/可靠性/热点计数
  const srcSel = reg.applySharedState({
    datasetScope: 'central', viewMode: '2d', filters: {},
    selectedSourceId: 'TSGW_322517_A2429', selectedSiteId: null, selectedHotspotId: null,
  });
  assert.equal(srcSel.selection.source, 'source');
  assert.equal(srcSel.selection.valid_source, true);
  assert.equal(srcSel.selection.selected.site_id, 'G057');
  assert.equal(srcSel.selection.selected.hotspot_id, 'HS09');
  assert.equal(srcSel.selection.displayed, true);
  assert.deepEqual(srcSel.selection.coordinates, { lon: 117.1109933, lat: 36.2068066, source: 'site_reference' });
  assert.equal(srcSel.selection.reliability.reliability_class, 'C_hollow');
  assert.equal(srcSel.selection.reliability.symbol, 'hollow_ring');
  assert.equal(srcSel.selection.hotspot.count, 35);
  assert.deepEqual(map.filters['d11b-hotspots-halo'], ['==', ['get', 'hotspot_id'], 'HS09']);
  assert.deepEqual(map.filters['d11b-reliability-halo'], ['==', ['get', 'site_id'], 'G057']);

  // 清空选择 + 清筛选 → 基线恢复
  const cleared = reg.applySharedState({
    datasetScope: 'central', viewMode: '2d', filters: {},
    selectedSourceId: null, selectedSiteId: null, selectedHotspotId: null,
  });
  assert.equal(cleared.counts.matched_records, 913);
  assert.equal(cleared.counts.display_records, 890);
  assert.equal(cleared.counts.reliable_elevation_records, 671);
  assert.equal(cleared.selection.source, 'none');
  assert.equal(cleared.selection.coordinates, null);
  assert.deepEqual(map.filters['d11b-hotspots-halo'], ['==', ['get', 'hotspot_id'], '__none__']);
  assert.deepEqual(map.filters['d11b-reliability-halo'], ['==', ['get', 'site_id'], '__none__']);
  assert.equal(map.getSource('d11b-hotspots').data.features.find((f) => f.properties.hotspot_id === 'HS01').properties.stone_mapped_records, 123);
  assert.equal(map.getSource('d11b-location-reliability').data.features.filter((f) => f.properties.filtered_zero).length, 0);
  reg.destroy();
});

/* ------------------------------------------------------------------ */
/* T28 registerLayers + 模型：setStyle 重挂保留筛选与选择                */
/* ------------------------------------------------------------------ */
test('T28 registerLayers + 模型：宿主 setStyle（styledata）自动重挂后保留筛选数据、计数与选择', () => {
  const { map, reset } = makeHostMap();
  const reg = registerLayers(map, {
    manifest, data: DATA, baseUrl: BASE, model,
    state: { visible: { elevation: true, slope: false, contours: true, hotspots: false, viewshed: true, location_reliability: true }, activeViewshed: 'G046' },
    sharedState: { filters: { periods: ['唐'] }, selectedSiteId: 'S001' },
  });
  assert.equal(reg.ok, true);
  assert.equal(reg.isAttached(), true);
  assert.equal(reg.getSpatialCounts().matched_records, 7);
  assert.equal(map.getSource('d11b-hotspots').data.features.find((f) => f.properties.hotspot_id === 'HS01').properties.stone_mapped_records, 4);
  assert.equal(map.layoutProps['d11b-hotspots-core'].visibility, 'none');
  assert.equal(map.layoutProps['d11b-reliability'].visibility, 'visible');

  // 模拟宿主 setStyle：整份样式被替换
  reset();
  assert.equal(reg.isAttached(), false);
  const origAddLayer = map.addLayer.bind(map);
  const origAddSource = map.addSource.bind(map);
  let layerCalls = 0;
  let sourceCalls = 0;
  map.addLayer = (l) => { layerCalls += 1; return origAddLayer(l); };
  map.addSource = (id, s) => { sourceCalls += 1; return origAddSource(id, s); };
  map.emit('styledata');
  assert.equal(reg.isAttached(), true);
  assert.equal(layerCalls, 13);
  assert.equal(sourceCalls, 10);
  assert.equal(map.layers.size, 14);
  assert.equal(map.sources.size, 11);
  assert.equal(map.getLayer('host-background').paint['background-color'], '#15212e', '宿主图层保留');
  // 筛选后的源数据恢复
  const hsSrc = map.getSource('d11b-hotspots').data;
  assert.equal(hsSrc.features.length, 46);
  const hs1 = hsSrc.features.find((f) => f.properties.hotspot_id === 'HS01').properties;
  assert.equal(hs1.stone_mapped_records, 4);
  assert.equal(hs1.static_stone_mapped_records, 123);
  assert.equal(hs1.class, 1);
  assert.equal(map.getSource('d11b-location-reliability').data.features.find((f) => f.properties.site_id === 'S001').properties.linked_central_stone_mapped, 4);
  // 筛选表现恢复
  assert.deepEqual(map.filters['d11b-hotspots-core'], ['>', ['get', 'stone_mapped_records'], 0]);
  assert.ok(JSON.stringify(map.paintProps['d11b-reliability']['circle-opacity']).includes('filtered_zero'));
  assert.deepEqual(map.filters['d11b-hotspots-halo'], ['==', ['get', 'hotspot_id'], 'HS01']);
  assert.deepEqual(map.filters['d11b-reliability-halo'], ['==', ['get', 'site_id'], 'S001']);
  // 计数与视图状态恢复
  assert.equal(reg.getSpatialCounts().matched_records, 7);
  assert.equal(reg.getSpatialCounts().display_records, 7);
  assert.equal(reg.getSpatialCounts().reliable_elevation_records, 7);
  assert.equal(map.layoutProps['d11b-hotspots-core'].visibility, 'none');
  assert.equal(map.layoutProps['d11b-slope'].visibility, 'none');
  assert.equal(map.layoutProps['d11b-elevation'].visibility, 'visible');
  assert.equal(map.layoutProps['d11b-viewshed-G046'].visibility, 'visible');
  assert.equal(map.layoutProps['d11b-viewshed-S018'].visibility, 'none');
  // 重挂后 update / applySharedState 仍生效
  reg.update({ state: { visible: { hotspots: true } } });
  assert.equal(map.layoutProps['d11b-hotspots-core'].visibility, 'visible');
  const res = reg.applySharedState({
    datasetScope: 'central', viewMode: '2d', filters: { periods: ['清'] },
    selectedSourceId: null, selectedSiteId: 'S001', selectedHotspotId: null,
  });
  assert.equal(res.counts.matched_records, 301);
  assert.equal(map.getSource('d11b-hotspots').data.features.find((f) => f.properties.hotspot_id === 'HS01').properties.stone_mapped_records, 50);
  assert.equal(reg.getSelectionDetail().hotspot.count, 50);
  // 幂等 styledata
  map.emit('styledata');
  map.emit('styledata');
  assert.equal(layerCalls, 13);
  assert.equal(sourceCalls, 10);
  // destroy
  reg.destroy();
  assert.equal(reg.isAttached(), false);
  assert.equal(map.listenerCount('styledata'), 0);
  assert.deepEqual([...map.layers.keys()].filter((id) => id.startsWith('d11b-')), []);
  assert.deepEqual([...map.sources.keys()].filter((id) => id.startsWith('d11b-')), []);
  assert.equal(map.getLayer('host-background') !== undefined, true);
});

/* ------------------------------------------------------------------ */
/* T29 范围切换与跨范围选择稳定                                         */
/* ------------------------------------------------------------------ */
test('T29 范围切换（central → full → extant_candidates → central）：基线、选择清除与跨范围选择稳定', () => {
  const { map } = makeHostMap();
  const reg = registerLayers(map, {
    manifest, data: DATA, baseUrl: BASE, model,
    state: { visible: { elevation: true, slope: true, contours: true, hotspots: true, viewshed: true, location_reliability: true } },
  });
  assert.equal(reg.getSpatialCounts().matched_records, 913);

  // SET_SCOPE 清选择（C 契约）：full
  const fullRes = reg.applySharedState({
    datasetScope: 'full', viewMode: '2d', filters: {},
    selectedSourceId: null, selectedSiteId: null, selectedHotspotId: null,
  });
  assert.deepEqual(summarizeCounts(fullRes.counts), { m: 1214, d: 1167, r: 882, u: 285, nd: 47, ne: 0, no: 0, s: 103, ha: 46, ht: 950 });
  assert.equal(fullRes.selection.source, 'none');
  assert.deepEqual(map.filters['d11b-hotspots-halo'], ['==', ['get', 'hotspot_id'], '__none__']);
  assert.deepEqual(map.filters['d11b-reliability-halo'], ['==', ['get', 'site_id'], '__none__']);
  // full 热点合计 950；HS03 由静态 79 增至 83；static_* 仍为 central 基线
  const fullSrc = map.getSource('d11b-hotspots').data;
  assert.equal(fullSrc.features.length, 46);
  assert.equal(fullSrc.features.reduce((s, f) => s + f.properties.stone_mapped_records, 0), 950);
  const hs3 = fullSrc.features.find((f) => f.properties.hotspot_id === 'HS03').properties;
  assert.equal(hs3.stone_mapped_records, 83);
  assert.equal(hs3.static_stone_mapped_records, 79);
  assert.equal(hs3.class, 5);
  assert.equal(hs3.filtered_zero, false);

  // 保留同一选择跨范围：坐标/可靠性不变，热点与站点计数随范围变化
  const fullSel = reg.applySharedState({
    datasetScope: 'full', viewMode: '2d', filters: {},
    selectedSourceId: null, selectedSiteId: 'S001', selectedHotspotId: null,
  });
  assert.deepEqual(fullSel.selection.coordinates, { lon: 117.125082, lat: 36.194706, source: 'site_reference' });
  assert.equal(fullSel.selection.reliability.reliability_class, 'B_solid');
  assert.equal(fullSel.selection.reliability.symbol, 'solid_circle');
  assert.equal(fullSel.selection.hotspot.count, 123);
  assert.equal(fullSel.selection.site_matched.count, 32);

  const exRes = reg.applySharedState({
    datasetScope: 'extant_candidates', viewMode: '2d', filters: {},
    selectedSourceId: null, selectedSiteId: 'S001', selectedHotspotId: null,
  });
  assert.deepEqual(summarizeCounts(exRes.counts), { m: 859, d: 838, r: 632, u: 206, nd: 21, ne: 0, no: 0, s: 62, ha: 45, ht: 838 });
  assert.deepEqual(exRes.selection.coordinates, fullSel.selection.coordinates);
  assert.equal(exRes.selection.reliability.reliability_class, 'B_solid');
  assert.equal(exRes.selection.reliability.symbol, 'solid_circle');
  assert.equal(exRes.selection.hotspot.count, 117);
  assert.equal(exRes.selection.site_matched.count, 30);
  assert.equal(map.getSource('d11b-hotspots').data.features.reduce((s, f) => s + f.properties.stone_mapped_records, 0), 838);

  // 回到 central 并清选择
  const back = reg.applySharedState({
    datasetScope: 'central', viewMode: '2d', filters: {},
    selectedSourceId: null, selectedSiteId: null, selectedHotspotId: null,
  });
  assert.deepEqual(summarizeCounts(back.counts), { m: 913, d: 890, r: 671, u: 219, nd: 23, ne: 0, no: 0, s: 63, ha: 46, ht: 890 });
  assert.equal(back.selection.source, 'none');
  assert.equal(map.getSource('d11b-hotspots').data.features.find((f) => f.properties.hotspot_id === 'HS01').properties.stone_mapped_records, 123);
  assert.equal(map.getSource('d11b-hotspots').data.features.find((f) => f.properties.hotspot_id === 'HS03').properties.stone_mapped_records, 79);
  assert.equal(map.getSource('d11b-location-reliability').data.features.filter((f) => f.properties.filtered_zero).length, 0);
  reg.destroy();
});

/* ------------------------------------------------------------------ */
/* T30 移动端地形能力评估与 2D 降级提示                                 */
/* ------------------------------------------------------------------ */
test('T30 evaluateTerrainCapability：桌面/移动正常、弱性能提示与低配 2D 降级提示', () => {
  const desktop = evaluateTerrainCapability({ webgl: true, deviceMemory: 8, hardwareConcurrency: 8, isMobile: false, saveData: false, terrainLoadMs: 800, fps: 60 });
  assert.equal(desktop.version, TERRAIN_CAPABILITY_VERSION);
  assert.equal(desktop.level, 'ok');
  assert.equal(desktop.supported, true);
  assert.equal(desktop.recommend2d, false);
  assert.equal(desktop.force2d, false);
  assert.equal(desktop.message, '');
  assert.deepEqual(desktop.reasons, []);
  assert.equal(desktop.signals.isMobile, false);
  // 移动端设备正常（4 GB / 4 核）不降级
  const mobileOk = evaluateTerrainCapability({ webgl: true, deviceMemory: 4, hardwareConcurrency: 4, isMobile: true, saveData: false, terrainLoadMs: 1500, fps: 45 });
  assert.equal(mobileOk.level, 'ok');
  assert.equal(mobileOk.recommend2d, false);
  assert.equal(mobileOk.message, '');
  assert.equal(mobileOk.signals.isMobile, true);
  // 无信号缺省 → ok
  assert.equal(evaluateTerrainCapability().level, 'ok');
  assert.equal(evaluateTerrainCapability({}).message, '');

  // caution：内存/核心数偏低、省流量、加载偏慢、帧率偏低
  for (const [env, code] of [
    [{ webgl: true, deviceMemory: 2, hardwareConcurrency: 8 }, 'low-memory'],
    [{ webgl: true, deviceMemory: 8, hardwareConcurrency: 2 }, 'low-cpu'],
    [{ webgl: true, deviceMemory: 8, hardwareConcurrency: 8, saveData: true }, 'save-data'],
    [{ webgl: true, deviceMemory: 8, hardwareConcurrency: 8, terrainLoadMs: 4500 }, 'slow-terrain-load'],
    [{ webgl: true, deviceMemory: 8, hardwareConcurrency: 8, fps: 18 }, 'low-fps'],
  ]) {
    const r = evaluateTerrainCapability(env);
    assert.equal(r.level, 'caution', code);
    assert.equal(r.supported, true, code);
    assert.equal(r.recommend2d, true, code);
    assert.equal(r.force2d, false, code);
    assert.equal(r.message, TERRAIN_2D_CAUTION_HINT, code);
    assert.ok(r.reasons.some((x) => x.code === code && x.level === 'caution'), code);
    assert.ok(r.message.includes('2D'), code);
  }

  // fallback：无 WebGL / 内存 ≤1 / 单核 / 慢加载且低帧
  const noWebgl = evaluateTerrainCapability({ webgl: false });
  assert.equal(noWebgl.level, 'fallback');
  assert.equal(noWebgl.supported, false);
  assert.equal(noWebgl.recommend2d, true);
  assert.equal(noWebgl.force2d, true);
  assert.equal(noWebgl.message, TERRAIN_2D_FALLBACK_HINT);
  assert.ok(noWebgl.reasons.some((x) => x.code === 'no-webgl' && x.level === 'fallback'));
  const mem1 = evaluateTerrainCapability({ webgl: true, deviceMemory: 1, hardwareConcurrency: 8 });
  assert.equal(mem1.level, 'fallback');
  assert.equal(mem1.supported, true);
  assert.equal(mem1.force2d, true);
  assert.equal(mem1.message, TERRAIN_2D_FALLBACK_HINT);
  assert.ok(mem1.reasons.some((x) => x.code === 'very-low-memory' && x.level === 'fallback'));
  const cores1 = evaluateTerrainCapability({ webgl: true, deviceMemory: 8, hardwareConcurrency: 1 });
  assert.equal(cores1.level, 'fallback');
  assert.equal(cores1.force2d, true);
  assert.ok(cores1.reasons.some((x) => x.code === 'very-low-cpu' && x.level === 'fallback'));
  const slowLow = evaluateTerrainCapability({ webgl: true, deviceMemory: 8, hardwareConcurrency: 8, terrainLoadMs: 5000, fps: 15 });
  assert.equal(slowLow.level, 'fallback');
  assert.equal(slowLow.force2d, true);
  assert.equal(slowLow.message, TERRAIN_2D_FALLBACK_HINT);
  assert.ok(slowLow.reasons.some((x) => x.code === 'degraded-terrain' && x.level === 'fallback'));
  assert.ok(slowLow.reasons.some((x) => x.code === 'slow-terrain-load' && x.level === 'caution'));
  assert.ok(slowLow.reasons.some((x) => x.code === 'low-fps' && x.level === 'caution'));

  // 2D 降级提示文案必须明确指向 2D，并说明视角不影响计数/选中/可靠性数值
  assert.ok(TERRAIN_2D_FALLBACK_HINT.includes('2D 降级'));
  assert.ok(TERRAIN_2D_FALLBACK_HINT.includes('切换到 2D 地图'));
  assert.ok(TERRAIN_2D_FALLBACK_HINT.includes('筛选计数、选中对象与定位可靠性数值不受 2D/3D 视角影响'));
  assert.ok(TERRAIN_2D_CAUTION_HINT.includes('2D'));
  assert.notEqual(TERRAIN_2D_FALLBACK_HINT, TERRAIN_2D_CAUTION_HINT);
});

/* ------------------------------------------------------------------ */
/* T31 mount + 模型                                                     */
/* ------------------------------------------------------------------ */
test('T31 mount + 空间模型：初始筛选/选中生效、图层状态联动、视角切换与销毁', async () => {
  const el = fakeEl();
  const dispatched = [];
  const controller = mount(el, {
    manifest, data: DATA, model, maplibregl: fakeMgl, baseUrl: BASE, options: {},
    state: { visible: { elevation: true, slope: false, contours: true, hotspots: true, viewshed: true, location_reliability: true } },
    sharedState: {
      datasetScope: 'central', viewMode: '2d', filters: { periods: ['唐'] },
      selectedSourceId: null, selectedInscriptionId: null, selectedSiteId: 'S001',
    },
    dispatch: (ev) => dispatched.push(ev),
  });
  const map = controller.map;
  map.emit('load');
  const ready = await controller.ready;
  assert.equal(ready.ok, true);
  assert.equal(ready.loaded, true);
  assert.equal(map.layers.size, 14);
  assert.equal(map.sources.size, 10);
  assert.equal(Object.keys(ready.style.sources).length, 10);
  // 初始即使用筛选后的活动数据
  const hsSrc = map.getSource('d11b-hotspots').data;
  assert.equal(hsSrc.features.length, 46);
  assert.equal(hsSrc.features.find((f) => f.properties.hotspot_id === 'HS01').properties.stone_mapped_records, 4);
  const relSrc = map.getSource('d11b-location-reliability').data;
  assert.equal(relSrc.features.length, 111);
  assert.equal(relSrc.features.find((f) => f.properties.site_id === 'S001').properties.linked_central_stone_mapped, 4);
  assert.equal(relSrc.features.filter((f) => f.properties.filtered_zero).length, 107);
  assert.deepEqual(summarizeCounts(controller.getSpatialCounts()), { m: 7, d: 7, r: 7, u: 0, nd: 0, ne: 0, no: 0, s: 4, ha: 4, ht: 7 });
  // 图层表现
  assert.deepEqual(map.filters['d11b-hotspots-core'], ['>', ['get', 'stone_mapped_records'], 0]);
  assert.deepEqual(map.filters['d11b-hotspots-halo'], ['==', ['get', 'hotspot_id'], 'HS01']);
  assert.deepEqual(map.filters['d11b-reliability-halo'], ['==', ['get', 'site_id'], 'S001']);
  assert.ok(JSON.stringify(map.paintProps['d11b-reliability']['circle-opacity']).includes('filtered_zero'));
  // 初始选中详情
  const det = controller.getSelectionDetail();
  assert.equal(det.source, 'site');
  assert.equal(det.selected.site_id, 'S001');
  assert.equal(det.hotspot.hotspot_id, 'HS01');
  assert.equal(det.hotspot.count, 4);
  assert.deepEqual(det.coordinates, { lon: 117.125082, lat: 36.194706, source: 'site_reference' });
  assert.equal(det.reliability.reliability_class, 'B_solid');
  assert.equal(det.reliability.symbol, 'solid_circle');
  // 图层开关不影响筛选数据/计数
  controller.setLayerVisibility('slope', true);
  assert.equal(map.layoutProps['d11b-slope'].visibility, 'visible');
  assert.equal(map.getSource('d11b-hotspots').data.features.find((f) => f.properties.hotspot_id === 'HS01').properties.stone_mapped_records, 4);
  assert.equal(controller.getSpatialCounts().matched_records, 7);
  assert.deepEqual(map.filters['d11b-hotspots-core'], ['>', ['get', 'stone_mapped_records'], 0]);
  // 2D ← 3D：计数与选中不变，源数据仍为筛选结果
  const snap = JSON.stringify({ h: map.getSource('d11b-hotspots').data, r: map.getSource('d11b-location-reliability').data });
  const r3 = controller.applySharedState({ viewMode: '3d' });
  assert.equal(r3.counts.matched_records, 7);
  assert.equal(r3.selection.selected.site_id, 'S001');
  assert.equal(r3.selection.selected.hotspot_id, 'HS01');
  assert.equal(r3.selection.hotspot.count, 4);
  assert.equal(r3.selection.reliability.reliability_class, 'B_solid');
  assert.equal(JSON.stringify({ h: map.getSource('d11b-hotspots').data, r: map.getSource('d11b-location-reliability').data }), snap);
  // 清筛选与选择 → 基线恢复
  const cleared = controller.applySharedState({
    datasetScope: 'central', viewMode: '2d', filters: {},
    selectedSourceId: null, selectedSiteId: null, selectedHotspotId: null,
  });
  assert.equal(cleared.counts.matched_records, 913);
  assert.equal(cleared.counts.display_records, 890);
  assert.equal(cleared.counts.reliable_elevation_records, 671);
  assert.equal(cleared.selection.source, 'none');
  assert.equal(map.getSource('d11b-hotspots').data.features.find((f) => f.properties.hotspot_id === 'HS01').properties.stone_mapped_records, 123);
  assert.equal(map.getSource('d11b-location-reliability').data.features.filter((f) => f.properties.filtered_zero).length, 0);
  // update 仍生效
  controller.update({ state: { activeViewshed: 'G046' } });
  assert.equal(map.layoutProps['d11b-viewshed-G046'].visibility, 'visible');
  assert.equal(map.layoutProps['d11b-viewshed-S018'].visibility, 'none');
  // 销毁
  controller.destroy();
  assert.equal(map.removed, true);
  assert.equal(controller.getSpatialCounts(), null);
});
