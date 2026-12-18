/**
 * D11-B / D12-B / D13-B 空间专题图层组件（modules/spatial/layers/index.js）
 *
 * 职责：消费 B 端图层资源清单（data/spatial/layers/manifest.json）与六项图层数据，
 * 构建 MapLibre 栅格/矢量源与样式，注册到 C 端地图或在独立原型中挂载，
 * 通过 context.state / dispatch 与宿主同步图层开关、透明度、当前可视域视点与选中对象。
 * 约定：不依赖打包器、在线 glyphs 或在线字体；MapLibre 由 context.maplibregl 注入或页面全局提供；
 *      模块内不持有第二份全局状态。
 * D12 更新（1.1.0-d12）：① 等高线分级加载——首曲线 minzoom 由 manifest zoom_behavior 控制（默认 13），
 *      z11–z12 仅显示 100 m 计曲线，数据与精度不变；② 热点半径按缩放级别缩放（11→0.5、12→0.65、13+→1.0），
 *      减轻低缩放重叠，不聚合/不隐藏；③ registerLayers 监听 styledata，宿主 setStyle 后可自动重新附加。
 * D13 更新（1.2.0-d13）：接入空间交叉筛选接口（modules/spatial/crossfilter/index.js）——
 *      ① registerLayers/mount 可选 context.model（spatial_model.json）与 context.sharedState（C 共享状态）；
 *      ② 新增 applySharedState / getSpatialCounts / getSpatialState / getSelectionDetail，按 datasetScope+filters
 *         重算计数并刷新热点（46 组全部保留、按当前计数重算等级、0 条隐藏）与定位可靠性点（111 点保留、
 *         0 匹配淡化），选中派生与 2D/3D 视角无关；setStyle 自动重挂沿用当前筛选后的数据与选择；
 *      ③ 新增 evaluateTerrainCapability(env)：移动端/低配设备的地形能力分级与明确的 2D 降级提示。
 *      未提供 model 时保持 D12 行为（纯图层开关/选择，不改变样式源与图层数量）。
 */

import {
  CROSSFILTER_VERSION as D13_CROSSFILTER_VERSION,
  normalizeSpatialState,
  computeSpatialCounts,
  buildFilteredLayerData,
  deriveSelection,
} from '../crossfilter/index.js';

export const MODULE_ID = 'd11b-layers-module';
export const MODULE_VERSION = '1.2.0-d13';
export const CONTRACT_VERSION = '1.0.0-draft';
export const SPATIAL_FILTER_VERSION = D13_CROSSFILTER_VERSION;
export const TERRAIN_CAPABILITY_VERSION = '1.0.0-d13';
export const TERRAIN_2D_FALLBACK_HINT = '设备性能或图形能力不足，建议 2D 降级：请切换到 2D 地图继续浏览；筛选计数、选中对象与定位可靠性数值不受 2D/3D 视角影响。';
export const TERRAIN_2D_CAUTION_HINT = '检测到设备性能或网络条件偏弱，建议优先使用 2D 地形；可随时切回 2D，筛选计数与选中对象不受影响。';
export const LAYER_IDS = ['elevation', 'slope', 'contours', 'hotspots', 'viewshed', 'location_reliability'];
export const TASK_CODES = {
  elevation: 'B03', slope: 'B04', contours: 'B05', hotspots: 'B06', viewshed: 'B07', location_reliability: 'B08',
};
export const STUDY_BOUNDS = [117.06, 36.165, 117.16, 36.285];
export const DEFAULT_VIEW = { center: [117.105, 36.234], zoom: 13.0, pitch: 0, bearing: 0 };
export const DEFAULT_OPACITY = {
  elevation: 0.88, slope: 0.85, contours: 1.0, hotspots: 1.0, viewshed: 0.62, location_reliability: 1.0,
};
export const LAYER_MAP_IDS = {
  elevation: ['d11b-elevation'],
  slope: ['d11b-slope'],
  contours: ['d11b-contours-intermediate', 'd11b-contours-index'],
  hotspots: ['d11b-hotspots-halo', 'd11b-hotspots-core'],
  viewshed: [],
  location_reliability: ['d11b-reliability-halo', 'd11b-reliability'],
};
export const CONTOUR_INTERVAL_M = 25;
/* D12：低缩放级别分级加载默认值（可由 manifest layers[].zoom_behavior 覆盖） */
export const CONTOUR_INTERMEDIATE_MINZOOM = 13;
export const HOTSPOT_RADIUS_SCALE = { 11: 0.5, 12: 0.65, 13: 1.0 };

const SOURCE_IDS = {
  elevation: 'd11b-elevation',
  slope: 'd11b-slope',
  contours: 'd11b-contours',
  hotspots: 'd11b-hotspots',
  reliability: 'd11b-location-reliability',
};
const viewshedSourceId = (viewpointId) => `d11b-viewshed-${viewpointId}`;
const viewshedLayerId = (viewpointId) => `d11b-viewshed-${viewpointId}`;
const EMPTY_FC = () => ({ type: 'FeatureCollection', features: [] });

/* ------------------------------------------------------------------ */
/* 1. 通用工具                                                         */
/* ------------------------------------------------------------------ */

function clone(v) {
  return v == null ? v : JSON.parse(JSON.stringify(v));
}

export function joinUrl(baseUrl, relativePath) {
  const p = String(relativePath || '');
  if (/^https?:\/\//i.test(p) || p.startsWith('data:') || p.startsWith('blob:')) return p;
  if (!baseUrl) return p;
  return `${String(baseUrl).replace(/\/+$/, '')}/${p.replace(/^\/+/, '')}`;
}

function escapeHtml(s) {
  return String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

/* ------------------------------------------------------------------ */
/* 2. manifest 解析与校验                                              */
/* ------------------------------------------------------------------ */

const LAYER_REQUIRED = ['layer_id', 'task_code', 'title', 'type', 'units', 'legend', 'parameters', 'bounds', 'crs', 'limitations', 'resource_ids'];
const RESOURCE_REQUIRED = ['resource_id', 'resource_type', 'version', 'relative_path', 'url', 'bytes', 'sha256', 'source', 'license', 'rights_status', 'credit', 'owner'];

export function getLayer(manifest, layerId) {
  if (!manifest || typeof manifest !== 'object' || !Array.isArray(manifest.layers)) {
    throw new Error('图层 manifest 缺少 layers 数组');
  }
  const layer = manifest.layers.find((l) => l.layer_id === layerId);
  if (!layer) throw new Error(`图层 manifest 中未找到图层 ${layerId}`);
  return layer;
}

export function getLayerResource(manifest, resourceId) {
  if (!manifest || !Array.isArray(manifest.resources)) throw new Error('图层 manifest 缺少 resources 数组');
  const res = manifest.resources.find((r) => r.resource_id === resourceId);
  if (!res) throw new Error(`图层 manifest 中未找到资源 ${resourceId}`);
  const missing = RESOURCE_REQUIRED.filter((k) => res[k] === undefined);
  if (missing.length) throw new Error(`资源 ${res.resource_id} 缺少字段: ${missing.join(', ')}`);
  return res;
}

export function validateLayersManifest(manifest, options = {}) {
  const errors = [];
  if (!manifest || typeof manifest !== 'object') {
    return { ok: false, errors: ['manifest 不是对象'], layerCount: 0, resourceCount: 0, taskCodes: [], layerIds: [] };
  }
  if (!manifest.version) errors.push('缺少 version');
  if (!Array.isArray(manifest.layers)) errors.push('缺少 layers 数组');
  if (!Array.isArray(manifest.resources)) errors.push('缺少 resources 数组');
  const layers = Array.isArray(manifest.layers) ? manifest.layers : [];
  const resources = Array.isArray(manifest.resources) ? manifest.resources : [];
  const resourceIds = new Set(resources.map((r) => r.resource_id));
  const seenLayers = new Set();
  for (const layer of layers) {
    const lid = layer && layer.layer_id ? layer.layer_id : '(unknown)';
    for (const k of LAYER_REQUIRED) {
      if (layer[k] === undefined || layer[k] === null || layer[k] === '') errors.push(`图层 ${lid} 缺少 ${k}`);
    }
    if (lid && seenLayers.has(lid)) errors.push(`图层 ${lid} 重复`);
    seenLayers.add(lid);
    if (Array.isArray(layer.resource_ids)) {
      for (const rid of layer.resource_ids) if (!resourceIds.has(rid)) errors.push(`图层 ${lid} 引用未知资源 ${rid}`);
    }
    if (Array.isArray(layer.bounds) && layer.bounds.length === 4) {
      const expected = options.bounds || STUDY_BOUNDS;
      if (layer.bounds.some((v, i) => Math.abs(v - expected[i]) > 1e-9)) errors.push(`图层 ${lid} bounds 与研究区不一致`);
    }
  }
  const ids = layers.map((l) => l.layer_id);
  const missingLayerIds = (options.expectedLayerIds || LAYER_IDS).filter((id) => !seenLayers.has(id));
  if (missingLayerIds.length) errors.push(`缺少图层: ${missingLayerIds.join(', ')}`);
  const taskCodes = layers.map((l) => l.task_code);
  for (const id of LAYER_IDS) {
    if (seenLayers.has(id)) {
      const layer = layers.find((l) => l.layer_id === id);
      if (layer.task_code !== TASK_CODES[id]) errors.push(`图层 ${id} task_code 应为 ${TASK_CODES[id]}`);
    }
  }
  for (const res of resources) {
    const rid = res && res.resource_id ? res.resource_id : '(unknown)';
    for (const k of RESOURCE_REQUIRED) {
      if (res[k] === undefined) errors.push(`资源 ${rid} 缺少 ${k}`);
    }
    if (res.resource_type === 'thematic_layer') {
      for (const k of ['layer_id', 'type', 'units', 'legend', 'parameters', 'bounds', 'crs', 'limitations']) {
        if (res[k] === undefined) errors.push(`资源 ${rid} (thematic_layer) 缺少 ${k}`);
      }
    }
  }
  return {
    ok: errors.length === 0,
    errors,
    layerCount: layers.length,
    resourceCount: resources.length,
    layerIds: ids,
    taskCodes,
    resourceIds: Array.from(resourceIds),
  };
}

export function getViewshedVariants(manifest) {
  const layer = getLayer(manifest, 'viewshed');
  const variants = Array.isArray(layer.variants) ? layer.variants : [];
  if (!variants.length) throw new Error('viewshed 图层缺少 variants');
  return variants.map((v) => ({ ...v }));
}

export function resolveLayerTemplate(manifest, layerId, options = {}) {
  const layer = getLayer(manifest, layerId);
  if (layerId === 'viewshed') {
    const variants = getViewshedVariants(manifest);
    const want = options.variantId || options.viewpointId || (options.state && options.state.activeViewshed)
      || (manifest.default_layer_state && manifest.default_layer_state.viewshed_viewpoint) || variants[0].viewpoint_id;
    const variant = variants.find((v) => v.layer_id === want || v.viewpoint_id === want || v.site_id === want) || variants[0];
    const template = variant.tile_url_template || (layer.capabilities && layer.capabilities.tile_url_template);
    if (!template) throw new Error(`可视域视点 ${want} 缺少 tile_url_template`);
    return joinUrl(options.baseUrl || '', template);
  }
  const caps = layer.capabilities || {};
  const template = caps.tile_url_template;
  if (!template) throw new Error(`图层 ${layerId} 不是栅格瓦片图层或缺少 tile_url_template`);
  return joinUrl(options.baseUrl || '', template);
}

export function buildRasterSource(manifest, layerId, options = {}) {
  const template = resolveLayerTemplate(manifest, layerId, options);
  const ts = manifest.tile_scheme || {};
  const layer = getLayer(manifest, layerId);
  const caps = layer.capabilities || {};
  return {
    type: 'raster',
    tiles: [template],
    tileSize: ts.tile_size || caps.tile_size || 256,
    minzoom: ts.minzoom ?? caps.minzoom ?? 11,
    maxzoom: ts.maxzoom ?? caps.maxzoom ?? 14,
    bounds: manifest.study_area?.bounds_wgs84 || STUDY_BOUNDS,
    attribution: manifest.attribution || '',
  };
}

export function getDefaultLayerState(manifest = {}) {
  const d = manifest.default_layer_state || {};
  const visible = {};
  for (const id of LAYER_IDS) visible[id] = Boolean(d[id]);
  return {
    visible,
    opacity: { ...DEFAULT_OPACITY },
    activeViewshed: d.viewshed_viewpoint || 'S018',
    selectedHotspotId: null,
    selectedSiteId: null,
  };
}

export function normalizeState(manifest, input = {}) {
  const base = getDefaultLayerState(manifest || {});
  const s = input || {};
  const visible = { ...base.visible };
  if (s.visible && typeof s.visible === 'object') {
    for (const id of LAYER_IDS) if (s.visible[id] !== undefined) visible[id] = Boolean(s.visible[id]);
  }
  const opacity = { ...base.opacity };
  if (s.opacity && typeof s.opacity === 'object') {
    for (const id of LAYER_IDS) {
      const v = Number(s.opacity[id]);
      if (Number.isFinite(v)) opacity[id] = Math.max(0, Math.min(1, v));
    }
  }
  return {
    visible,
    opacity,
    activeViewshed: s.activeViewshed || base.activeViewshed,
    selectedHotspotId: s.selectedHotspotId ?? base.selectedHotspotId ?? null,
    selectedSiteId: s.selectedSiteId ?? base.selectedSiteId ?? null,
  };
}

/* ------------------------------------------------------------------ */
/* 3. 样式构建                                                         */
/* ------------------------------------------------------------------ */

/**
 * D12：读取 manifest 中的缩放行为配置（缺省回退到内置默认值，兼容 D11 清单）。
 * contours.zoom_behavior.intermediate.minzoom 控制首曲线最小显示级别（分级加载，不改数据）。
 */
export function getContourLod(manifest) {
  let minzoom = CONTOUR_INTERMEDIATE_MINZOOM;
  try {
    const layer = manifest && Array.isArray(manifest.layers)
      ? manifest.layers.find((l) => l.layer_id === 'contours') : null;
    const raw = layer && layer.zoom_behavior && layer.zoom_behavior.intermediate
      ? layer.zoom_behavior.intermediate.minzoom : undefined;
    const v = (raw === null || raw === undefined || raw === '') ? NaN : Number(raw);
    if (Number.isFinite(v) && v >= 0 && v <= 24) minzoom = v;
  } catch (_) { /* fall back to default */ }
  return { intermediateMinzoom: minzoom };
}

export function getHotspotRadiusScale(manifest) {
  const out = { ...HOTSPOT_RADIUS_SCALE };
  try {
    const layer = manifest && Array.isArray(manifest.layers)
      ? manifest.layers.find((l) => l.layer_id === 'hotspots') : null;
    const rs = layer && layer.zoom_behavior && layer.zoom_behavior.radius_scale;
    if (rs && typeof rs === 'object') {
      for (const z of [11, 12, 13]) {
        const v = Number(rs[z] ?? rs[String(z)]);
        if (Number.isFinite(v) && v > 0 && v <= 4) out[z] = v;
      }
    }
  } catch (_) { /* fall back to default */ }
  return out;
}

/**
 * D12：热点圆圈半径表达式。顶层按 zoom 分段线性插值（MapLibre 要求 zoom 表达式位于顶层
 * interpolate 输入），各段内部保留按 stone_mapped_records 的半径插值；offset 为外圈增量（px）。
 */
export function hotspotRadiusExpression(manifest, offset = 0) {
  const base = ['interpolate', ['linear'], ['get', 'stone_mapped_records'],
    1, 5, 10, 8, 20, 12, 35, 15, 60, 18, 123, 22];
  const sc = getHotspotRadiusScale(manifest);
  const seg = (z) => {
    const r = ['*', base, sc[z]];
    return offset ? ['+', r, offset] : r;
  };
  return ['interpolate', ['linear'], ['zoom'], 11, seg(11), 12, seg(12), 13, seg(13)];
}

/**
 * D13：移动端/低配设备地形能力评估与 2D 降级提示（纯函数，不读取全局 navigator）。
 * env 字段（均可缺省）：
 *   webgl:boolean、deviceMemory:number(GB)、hardwareConcurrency:number、isMobile:boolean、
 *   saveData:boolean、terrainLoadMs:number（地形瓦片加载实测耗时）、fps:number（3D 渲染实测帧率）
 * 返回 level: 'ok' | 'caution' | 'fallback'；fallback 表示设备性能/图形能力不足，应明确提示改用 2D，
 * 但不得因此改变筛选计数、选中对象或定位可靠性数值。
 */
export function evaluateTerrainCapability(env = {}) {
  const e = env && typeof env === 'object' ? env : {};
  const num = (v) => {
    if (v === null || v === undefined || v === '') return null;
    const n = Number(v);
    return Number.isFinite(n) ? n : null;
  };
  const webgl = e.webgl === false ? false : (e.webgl === true ? true : null);
  const deviceMemory = num(e.deviceMemory);
  const hardwareConcurrency = num(e.hardwareConcurrency);
  const isMobile = e.isMobile === true;
  const saveData = e.saveData === true;
  const terrainLoadMs = num(e.terrainLoadMs);
  const fps = num(e.fps);
  const reasons = [];
  const push = (code, level, message) => reasons.push({ code, level, message });

  if (webgl === false) push('no-webgl', 'fallback', '浏览器未启用 WebGL，3D 地形无法渲染，请使用 2D 地图。');
  if (deviceMemory !== null && deviceMemory <= 1) {
    push('very-low-memory', 'fallback', `设备内存约 ${deviceMemory} GB，3D 地形可能卡顿或崩溃，建议使用 2D。`);
  } else if (deviceMemory !== null && deviceMemory <= 2) {
    push('low-memory', 'caution', `设备内存约 ${deviceMemory} GB，3D 地形可能不流畅，建议优先使用 2D。`);
  }
  if (hardwareConcurrency !== null && hardwareConcurrency <= 1) {
    push('very-low-cpu', 'fallback', `CPU 核心数仅 ${hardwareConcurrency}，3D 地形可能严重卡顿，建议使用 2D。`);
  } else if (hardwareConcurrency !== null && hardwareConcurrency <= 2) {
    push('low-cpu', 'caution', `CPU 核心数仅 ${hardwareConcurrency}，3D 地形可能不流畅，建议优先使用 2D。`);
  }
  if (saveData) push('save-data', 'caution', '已开启省流量模式，3D 地形需加载高程瓦片，建议优先使用 2D。');
  const slowLoad = terrainLoadMs !== null && terrainLoadMs >= 4000;
  const lowFps = fps !== null && fps < 24;
  if (slowLoad) push('slow-terrain-load', 'caution', `地形瓦片加载约 ${Math.round(terrainLoadMs)} ms，网络或设备响应偏慢，建议使用 2D。`);
  if (lowFps) push('low-fps', 'caution', `3D 渲染帧率约 ${Math.round(fps)} fps，建议使用 2D 以保持流畅。`);

  let level = reasons.some((r) => r.level === 'fallback') ? 'fallback' : (reasons.length ? 'caution' : 'ok');
  if (level !== 'fallback' && slowLoad && lowFps) {
    push('degraded-terrain', 'fallback', '地形加载慢且 3D 帧率偏低，建议切换到 2D 地图。');
    level = 'fallback';
  }
  const message = level === 'fallback' ? TERRAIN_2D_FALLBACK_HINT : (level === 'caution' ? TERRAIN_2D_CAUTION_HINT : '');
  return {
    version: TERRAIN_CAPABILITY_VERSION,
    level,
    supported: webgl !== false,
    recommend2d: level !== 'ok',
    force2d: level === 'fallback',
    message,
    advice: level === 'ok' ? '当前设备可正常加载 3D 地形。' : (level === 'caution' ? '可继续使用 3D，但建议在移动端或弱网环境优先 2D。' : '请切换 2D 地图；筛选计数与选中对象保持不变。'),
    reasons,
    signals: { webgl, deviceMemory, hardwareConcurrency, isMobile, saveData, terrainLoadMs, fps },
  };
}

export function buildLayersStyle(manifest, data = {}, options = {}) {
  if (!manifest) throw new Error('buildLayersStyle 需要 manifest');
  const state = normalizeState(manifest, options.state);
  const baseUrl = options.baseUrl || '';
  const backgroundColor = options.backgroundColor || manifest.basemap?.background_color || '#0e1621';
  const variants = getViewshedVariants(manifest);
  const vis = (group) => (state.visible[group] ? 'visible' : 'none');
  const contourLod = getContourLod(manifest);
  const hotspotRadius = hotspotRadiusExpression(manifest, 0);
  const hotspotHaloRadius = hotspotRadiusExpression(manifest, 4);

  const sources = {
    [SOURCE_IDS.elevation]: buildRasterSource(manifest, 'elevation', { baseUrl }),
    [SOURCE_IDS.slope]: buildRasterSource(manifest, 'slope', { baseUrl }),
    [SOURCE_IDS.contours]: { type: 'geojson', data: data.contours || EMPTY_FC() },
    [SOURCE_IDS.hotspots]: { type: 'geojson', data: data.hotspots || EMPTY_FC() },
    [SOURCE_IDS.reliability]: { type: 'geojson', data: data.reliability || EMPTY_FC() },
  };
  for (const v of variants) {
    sources[viewshedSourceId(v.viewpoint_id)] = buildRasterSource(manifest, 'viewshed', { baseUrl, variantId: v.viewpoint_id });
  }

  const layers = [
    {
      id: 'd11b-background',
      type: 'background',
      paint: { 'background-color': backgroundColor },
    },
    {
      id: 'd11b-elevation',
      type: 'raster',
      source: SOURCE_IDS.elevation,
      layout: { visibility: vis('elevation') },
      paint: { 'raster-opacity': state.opacity.elevation, 'raster-fade-duration': 0 },
    },
    {
      id: 'd11b-slope',
      type: 'raster',
      source: SOURCE_IDS.slope,
      layout: { visibility: vis('slope') },
      paint: { 'raster-opacity': state.opacity.slope, 'raster-fade-duration': 0 },
    },
    {
      id: 'd11b-contours-intermediate',
      type: 'line',
      source: SOURCE_IDS.contours,
      filter: ['==', ['get', 'kind'], 'intermediate'],
      minzoom: contourLod.intermediateMinzoom,
      layout: { visibility: vis('contours'), 'line-cap': 'round', 'line-join': 'round' },
      paint: { 'line-color': '#f1d9b5', 'line-width': 1.0, 'line-opacity': 0.55 * state.opacity.contours },
    },
    {
      id: 'd11b-contours-index',
      type: 'line',
      source: SOURCE_IDS.contours,
      filter: ['==', ['get', 'is_index'], true],
      layout: { visibility: vis('contours'), 'line-cap': 'round', 'line-join': 'round' },
      paint: { 'line-color': '#fff3dc', 'line-width': 2.0, 'line-opacity': 0.95 * state.opacity.contours },
    },
    ...variants.map((v) => ({
      id: viewshedLayerId(v.viewpoint_id),
      type: 'raster',
      source: viewshedSourceId(v.viewpoint_id),
      layout: {
        visibility: (state.visible.viewshed && state.activeViewshed === v.viewpoint_id) ? 'visible' : 'none',
      },
      paint: { 'raster-opacity': state.opacity.viewshed, 'raster-fade-duration': 0 },
    })),
    {
      id: 'd11b-hotspots-halo',
      type: 'circle',
      source: SOURCE_IDS.hotspots,
      filter: ['==', ['get', 'hotspot_id'], '__none__'],
      layout: { visibility: vis('hotspots') },
      paint: {
        'circle-radius': hotspotHaloRadius,
        'circle-color': 'rgba(0,0,0,0)',
        'circle-stroke-width': 2.6,
        'circle-stroke-color': '#ffffff',
        'circle-stroke-opacity': state.opacity.hotspots,
      },
    },
    {
      id: 'd11b-hotspots-core',
      type: 'circle',
      source: SOURCE_IDS.hotspots,
      layout: { visibility: vis('hotspots') },
      paint: {
        'circle-radius': hotspotRadius,
        'circle-color': ['match', ['get', 'class'], 5, '#dc2626', 4, '#f97316', 3, '#f59e0b', 2, '#fbbf24', 1, '#fde68a', '#fde68a'],
        'circle-opacity': 0.9 * state.opacity.hotspots,
        'circle-stroke-width': 1.2,
        'circle-stroke-color': '#0f172a',
      },
    },
    {
      id: 'd11b-reliability-halo',
      type: 'circle',
      source: SOURCE_IDS.reliability,
      filter: ['==', ['get', 'site_id'], '__none__'],
      layout: { visibility: vis('location_reliability') },
      paint: {
        'circle-radius': 9,
        'circle-color': 'rgba(0,0,0,0)',
        'circle-stroke-width': 2.2,
        'circle-stroke-color': '#ffffff',
      },
    },
    {
      id: 'd11b-reliability',
      type: 'circle',
      source: SOURCE_IDS.reliability,
      layout: { visibility: vis('location_reliability') },
      paint: {
        'circle-radius': ['match', ['get', 'reliability_class'], 'B_solid', 5, 'C_hollow', 5, 4],
        'circle-color': ['match', ['get', 'reliability_class'], 'B_solid', '#2dd4bf', 'C_hollow', '#fbbf24', '#94a3b8'],
        'circle-opacity': ['*', ['match', ['get', 'reliability_class'], 'B_solid', 1.0, 'C_hollow', 0.12, 0], state.opacity.location_reliability],
        'circle-stroke-width': ['match', ['get', 'reliability_class'], 'B_solid', 1.5, 'C_hollow', 2.0, 1.0],
        'circle-stroke-color': ['match', ['get', 'reliability_class'], 'B_solid', '#0f766e', 'C_hollow', '#fbbf24', '#94a3b8'],
      },
    },
  ];

  return {
    version: 8,
    name: 'd11b-layers-prototype',
    sources,
    layers,
  };
}

/* ------------------------------------------------------------------ */
/* 4. 数据加载与纯函数统计                                             */
/* ------------------------------------------------------------------ */

export async function fetchLayersData(manifest, options = {}) {
  const baseUrl = options.baseUrl || '';
  const fetchImpl = options.fetchImpl || (typeof fetch !== 'undefined' ? fetch.bind(globalThis) : null);
  if (!fetchImpl) throw new Error('当前环境没有 fetch，无法加载图层数据');
  const getJson = async (url) => {
    const resp = await fetchImpl(url);
    if (!resp.ok) throw new Error(`加载失败 HTTP ${resp.status}: ${url}`);
    return resp.json();
  };
  const urlOf = (layerId, key = 'data_url') => {
    const layer = getLayer(manifest, layerId);
    const rel = (layer.capabilities && layer.capabilities[key]) || layer[key];
    if (!rel) throw new Error(`图层 ${layerId} 缺少 ${key}`);
    return joinUrl(baseUrl, rel);
  };
  const out = {};
  out.contours = await getJson(urlOf('contours'));
  out.hotspots = await getJson(urlOf('hotspots'));
  out.hotspotSummary = await getJson(urlOf('hotspots', 'summary_url'));
  out.reliability = await getJson(urlOf('location_reliability'));
  return out;
}

export function computeHotspotCounts(records, options = {}) {
  const map = new Map();
  let considered = 0;
  for (const r of records || []) {
    if (!r) continue;
    if (!options.skipCentralFilter && r.a_central_route_status !== 'included') continue;
    if (!options.skipStoneFilter && r.stone_map_eligible !== 'true' && r.stone_map_eligible !== true) continue;
    const lon = String(r.site_lon ?? r.lon ?? '');
    const lat = String(r.site_lat ?? r.lat ?? '');
    if (!lon || !lat) continue;
    const key = `${lon},${lat}`;
    if (!map.has(key)) {
      map.set(key, {
        key, lon: Number(lon), lat: Number(lat), site_ids: new Set(),
        stone_mapped_records: 0, inscription_ids: new Set(),
        records_without_inscription_id: 0, reliable_elevation_records: 0,
      });
    }
    const g = map.get(key);
    considered += 1;
    if (r.site_id) g.site_ids.add(r.site_id);
    g.stone_mapped_records += 1;
    const iid = r.inscription_id == null ? '' : String(r.inscription_id);
    if (iid) g.inscription_ids.add(iid); else g.records_without_inscription_id += 1;
    if (r.reliable_elevation === 'true' || r.reliable_elevation === true) g.reliable_elevation_records += 1;
  }
  const groups = Array.from(map.values()).map((g) => ({
    key: g.key,
    lon: g.lon,
    lat: g.lat,
    site_ids: Array.from(g.site_ids).sort(),
    stone_mapped_records: g.stone_mapped_records,
    unique_objects: g.inscription_ids.size + g.records_without_inscription_id,
    unique_inscriptions: g.inscription_ids.size,
    records_without_inscription_id: g.records_without_inscription_id,
    reliable_elevation_records: g.reliable_elevation_records,
  })).sort((a, b) => (b.stone_mapped_records - a.stone_mapped_records) || a.site_ids[0].localeCompare(b.site_ids[0]));
  const sum = (fn) => groups.reduce((acc, g) => acc + fn(g), 0);
  // Preserve set size across groups without JSON-unfriendly sets.
  const allSites = new Set();
  for (const g of groups) for (const s of g.site_ids) allSites.add(s);
  return {
    groups,
    totals: {
      hotspot_groups: groups.length,
      sites: allSites.size,
      stone_mapped_records: sum((g) => g.stone_mapped_records),
      unique_objects: sum((g) => g.unique_objects),
      unique_inscriptions: sum((g) => g.unique_inscriptions),
      records_without_inscription_id: sum((g) => g.records_without_inscription_id),
      reliable_elevation_records: sum((g) => g.reliable_elevation_records),
      records_considered: considered,
    },
  };
}

export function summarizeHotspots(hotspotGeojson) {
  if (!hotspotGeojson || !Array.isArray(hotspotGeojson.features)) {
    return { ok: false, error: '热点数据不是 FeatureCollection', featureCount: 0 };
  }
  const classCounts = {};
  let totalRecords = 0;
  let totalObjects = 0;
  let totalReliable = 0;
  const features = [...hotspotGeojson.features].sort((a, b) => (a.properties?.rank || 0) - (b.properties?.rank || 0));
  for (const f of features) {
    const p = f.properties || {};
    classCounts[p.class] = (classCounts[p.class] || 0) + 1;
    totalRecords += Number(p.stone_mapped_records || 0);
    totalObjects += Number(p.unique_objects || 0);
    totalReliable += Number(p.reliable_elevation_records || 0);
  }
  return {
    ok: true,
    featureCount: features.length,
    totalStoneMappedRecords: totalRecords,
    totalUniqueObjects: totalObjects,
    totalReliableElevationRecords: totalReliable,
    classCounts,
    top: features.slice(0, 10).map((f) => ({ ...f.properties, coordinates: f.geometry?.coordinates || null })),
  };
}

export function summarizeReliability(reliabilityGeojson) {
  if (!reliabilityGeojson || !Array.isArray(reliabilityGeojson.features)) {
    return { ok: false, error: '定位可靠性数据不是 FeatureCollection', featureCount: 0 };
  }
  const byClass = { B_solid: 0, C_hollow: 0 };
  const byGrade = {};
  const byQuality = {};
  let withElevation = 0;
  for (const f of reliabilityGeojson.features) {
    const p = f.properties || {};
    if (byClass[p.reliability_class] !== undefined) byClass[p.reliability_class] += 1;
    byGrade[p.coord_grade] = (byGrade[p.coord_grade] || 0) + 1;
    byQuality[p.coord_quality] = (byQuality[p.coord_quality] || 0) + 1;
    if (p.elevation_m !== '' && p.elevation_m != null) withElevation += 1;
  }
  return { ok: true, featureCount: reliabilityGeojson.features.length, byClass, byGrade, byQuality, withElevation };
}

export function validateContours(contours, options = {}) {
  const errors = [];
  const bounds = options.bounds || STUDY_BOUNDS;
  const interval = options.interval || CONTOUR_INTERVAL_M;
  const indexInterval = options.indexInterval || 100;
  let indexCount = 0;
  let intermediateCount = 0;
  let vertexCount = 0;
  const levels = new Set();
  if (!contours || contours.type !== 'FeatureCollection' || !Array.isArray(contours.features)) {
    return { ok: false, errors: ['等高线不是 FeatureCollection'], featureCount: 0 };
  }
  for (const f of contours.features) {
    const p = f.properties || {};
    const g = f.geometry || {};
    if (g.type !== 'LineString' || !Array.isArray(g.coordinates) || g.coordinates.length < 2) {
      errors.push(`等高线 ${p.contour_id || '?'} 几何无效`);
      continue;
    }
    const elev = Number(p.elevation_m);
    if (!Number.isFinite(elev) || Math.abs(elev / interval - Math.round(elev / interval)) > 1e-6) {
      errors.push(`等高线 ${p.contour_id || '?'} 高程 ${p.elevation_m} 不是 ${interval} m 整倍数`);
    }
    const shouldIndex = Math.abs(elev / indexInterval - Math.round(elev / indexInterval)) < 1e-6;
    if (Boolean(p.is_index) !== shouldIndex) errors.push(`等高线 ${p.contour_id || '?'} is_index 与高程不一致`);
    if ((p.kind === 'index') !== shouldIndex) errors.push(`等高线 ${p.contour_id || '?'} kind 与高程不一致`);
    if (shouldIndex) indexCount += 1; else intermediateCount += 1;
    levels.add(elev);
    vertexCount += g.coordinates.length;
    for (const c of g.coordinates) {
      if (!Array.isArray(c) || c.length !== 2) { errors.push('坐标不是 [lon, lat]'); break; }
      const [lon, lat] = c;
      if (!(lon >= 117 && lon <= 118 && lat >= 36 && lat <= 37)) { errors.push(`等高线 ${p.contour_id || '?'} 坐标顺序疑似不是 [lon, lat]`); break; }
      if (lon < bounds[0] - 0.001 || lon > bounds[2] + 0.001 || lat < bounds[1] - 0.001 || lat > bounds[3] + 0.001) {
        errors.push(`等高线 ${p.contour_id || '?'} 超出研究区`); break;
      }
    }
  }
  return {
    ok: errors.length === 0,
    errors,
    featureCount: contours.features.length,
    indexCount,
    intermediateCount,
    levelCount: levels.size,
    vertexCount,
    minElevation: levels.size ? Math.min(...levels) : null,
    maxElevation: levels.size ? Math.max(...levels) : null,
    interval_m: interval,
  };
}

export function validateHotspots(hotspots, options = {}) {
  const errors = [];
  const bounds = options.bounds || STUDY_BOUNDS;
  if (!hotspots || hotspots.type !== 'FeatureCollection' || !Array.isArray(hotspots.features)) {
    return { ok: false, errors: ['热点不是 FeatureCollection'], featureCount: 0 };
  }
  const seen = new Set();
  let prevRank = 0;
  for (const f of hotspots.features) {
    const p = f.properties || {};
    const c = f.geometry && f.geometry.coordinates;
    if (!f.geometry || f.geometry.type !== 'Point' || !Array.isArray(c) || c.length !== 2) errors.push(`热点 ${p.hotspot_id} 几何无效`);
    else if (!(c[0] >= bounds[0] && c[0] <= bounds[2] && c[1] >= bounds[1] && c[1] <= bounds[3])) errors.push(`热点 ${p.hotspot_id} 超出研究区`);
    if (!p.hotspot_id || seen.has(p.hotspot_id)) errors.push(`热点编号缺失或重复 ${p.hotspot_id}`);
    else seen.add(p.hotspot_id);
    if (!p.primary_site_id) errors.push(`热点 ${p.hotspot_id} 缺少主站`);
    const n = Number(p.stone_mapped_records);
    if (!Number.isFinite(n) || n <= 0) errors.push(`热点 ${p.hotspot_id} 记录数无效`);
    const expectedClass = n >= 60 ? 5 : n >= 35 ? 4 : n >= 20 ? 3 : n >= 10 ? 2 : 1;
    if (Number(p.class) !== expectedClass) errors.push(`热点 ${p.hotspot_id} 等级与记录数不一致`);
    if (Number(p.unique_objects) < Number(p.unique_inscriptions || 0)) errors.push(`热点 ${p.hotspot_id} 对象数小于题刻号数`);
    if (Number(p.rank) < prevRank) errors.push('热点未按记录数降序排列');
    prevRank = Number(p.rank);
  }
  return { ok: errors.length === 0, errors, featureCount: hotspots.features.length };
}

export function validateReliability(reliability, options = {}) {
  const errors = [];
  const bounds = options.bounds || STUDY_BOUNDS;
  if (!reliability || reliability.type !== 'FeatureCollection' || !Array.isArray(reliability.features)) {
    return { ok: false, errors: ['定位可靠性不是 FeatureCollection'], featureCount: 0 };
  }
  const seen = new Set();
  for (const f of reliability.features) {
    const p = f.properties || {};
    const c = f.geometry && f.geometry.coordinates;
    if (!f.geometry || f.geometry.type !== 'Point' || !Array.isArray(c) || c.length !== 2) { errors.push(`站点 ${p.site_id} 几何无效`); continue; }
    if (!(c[0] >= bounds[0] && c[0] <= bounds[2] && c[1] >= bounds[1] && c[1] <= bounds[3])) errors.push(`站点 ${p.site_id} 超出研究区`);
    if (!p.site_id || seen.has(p.site_id)) errors.push(`站点编号缺失或重复 ${p.site_id}`);
    else seen.add(p.site_id);
    const gradeOk = p.coord_grade === 'B' && p.reliability_class === 'B_solid' && p.symbol === 'solid_circle';
    const gradeCOk = p.coord_grade === 'C' && p.reliability_class === 'C_hollow' && p.symbol === 'hollow_ring';
    if (!gradeOk && !gradeCOk) errors.push(`站点 ${p.site_id} 坐标等级与符号不一致`);
    if (p.plotted === false) errors.push(`站点 ${p.site_id} 不应出现在已落图图层`);
  }
  return { ok: errors.length === 0, errors, featureCount: reliability.features.length };
}

/* ------------------------------------------------------------------ */
/* 5. 地图状态应用（供 mount 与 registerLayers 共用）                  */
/* ------------------------------------------------------------------ */

export function applyLayerState(map, manifest, state) {
  if (!map || typeof map.getLayer !== 'function') return;
  const variants = getViewshedVariants(manifest);
  const setVis = (id, v) => { if (map.getLayer(id)) map.setLayoutProperty(id, 'visibility', v ? 'visible' : 'none'); };
  const s = normalizeState(manifest, state);
  setVis('d11b-elevation', s.visible.elevation);
  setVis('d11b-slope', s.visible.slope);
  setVis('d11b-contours-intermediate', s.visible.contours);
  setVis('d11b-contours-index', s.visible.contours);
  setVis('d11b-hotspots-halo', s.visible.hotspots);
  setVis('d11b-hotspots-core', s.visible.hotspots);
  setVis('d11b-reliability-halo', s.visible.location_reliability);
  setVis('d11b-reliability', s.visible.location_reliability);
  for (const v of variants) {
    setVis(viewshedLayerId(v.viewpoint_id), s.visible.viewshed && s.activeViewshed === v.viewpoint_id);
  }
  const setPaint = (id, prop, val) => { if (map.getLayer(id)) map.setPaintProperty(id, prop, val); };
  setPaint('d11b-elevation', 'raster-opacity', s.opacity.elevation);
  setPaint('d11b-slope', 'raster-opacity', s.opacity.slope);
  for (const v of variants) setPaint(viewshedLayerId(v.viewpoint_id), 'raster-opacity', s.opacity.viewshed);
  setPaint('d11b-contours-intermediate', 'line-opacity', 0.55 * s.opacity.contours);
  setPaint('d11b-contours-index', 'line-opacity', 0.95 * s.opacity.contours);
  setPaint('d11b-hotspots-core', 'circle-opacity', 0.9 * s.opacity.hotspots);
  setPaint('d11b-hotspots-halo', 'circle-stroke-opacity', s.opacity.hotspots);
  setPaint('d11b-reliability', 'circle-opacity', ['*', ['match', ['get', 'reliability_class'], 'B_solid', 1.0, 'C_hollow', 0.12, 0], s.opacity.location_reliability]);
  applySelectionState(map, s);
}

export function applySelectionState(map, state) {
  if (!map || typeof map.setFilter !== 'function') return;
  const s = state || {};
  if (map.getLayer('d11b-hotspots-halo')) {
    map.setFilter('d11b-hotspots-halo', s.selectedHotspotId
      ? ['==', ['get', 'hotspot_id'], s.selectedHotspotId]
      : ['==', ['get', 'hotspot_id'], '__none__']);
  }
  if (map.getLayer('d11b-reliability-halo')) {
    map.setFilter('d11b-reliability-halo', s.selectedSiteId
      ? ['==', ['get', 'site_id'], s.selectedSiteId]
      : ['==', ['get', 'site_id'], '__none__']);
  }
}

/* ------------------------------------------------------------------ */
/* 5.1 D13 空间交叉筛选图层联动（可选 model；未提供时全部为空操作）     */
/* ------------------------------------------------------------------ */

/** 由空间模型与共享状态计算当前活动数据、计数与选中派生（不修改 baseData / spatialState） */
export function buildSpatialView(manifest, baseData, model, sharedState = {}) {
  const spatialState = normalizeSpatialState(sharedState || {});
  if (!model) {
    return { enabled: false, spatialState, counts: null, activeData: baseData, derived: null };
  }
  const counts = computeSpatialCounts(model, spatialState);
  const filtered = buildFilteredLayerData(model, baseData, spatialState, { counts });
  const activeData = {
    ...baseData,
    hotspots: filtered.hotspots || baseData.hotspots || EMPTY_FC(),
    reliability: filtered.reliability || baseData.reliability || EMPTY_FC(),
  };
  const derived = deriveSelection(model, spatialState, { counts });
  return { enabled: true, spatialState, counts, activeData, derived };
}

/** 把当前活动矢量数据推送到已注册的 GeoJSON 源（真实 MapLibre GeoJSONSource.setData；测试替身可实现 setData） */
export function pushLayerData(map, data) {
  if (!map || typeof map.getSource !== 'function' || !data) return false;
  let pushed = false;
  for (const [sid, fc] of [[SOURCE_IDS.hotspots, data.hotspots], [SOURCE_IDS.reliability, data.reliability]]) {
    if (!fc) continue;
    try {
      const src = map.getSource(sid);
      if (src && typeof src.setData === 'function') { src.setData(fc); pushed = true; }
    } catch (_) { /* source may be absent before attach */ }
  }
  return pushed;
}

/**
 * 在 applyLayerState 之后叠加空间筛选表现：
 * - 热点核心层隐藏当前计数为 0 的组（46 组要素仍保留在源中，计数 0 时 filtered_zero=true）；
 * - 定位可靠性点保留全部 111 点与 B/C 符号；仅筛选启用时，0 匹配点淡化到 0.25 倍不透明度；
 * - 选择光晕仍由选择状态决定（筛选不清除选择）。
 */
export function applySpatialLayerState(map, manifest, layerState, spatial) {
  if (!map || typeof map.getLayer !== 'function' || !spatial || !spatial.enabled) return;
  const s = normalizeState(manifest, layerState);
  if (map.getLayer('d11b-hotspots-core') && typeof map.setFilter === 'function') {
    map.setFilter('d11b-hotspots-core', ['>', ['get', 'stone_mapped_records'], 0]);
  }
  if (map.getLayer('d11b-reliability') && typeof map.setPaintProperty === 'function') {
    map.setPaintProperty('d11b-reliability', 'circle-opacity', [
      '*',
      ['match', ['get', 'reliability_class'], 'B_solid', 1.0, 'C_hollow', 0.12, 0],
      ['case', ['==', ['get', 'filtered_zero'], true], 0.25, 1],
      s.opacity.location_reliability,
    ]);
  }
  if (typeof map.setFilter === 'function') {
    if (map.getLayer('d11b-hotspots-halo')) {
      map.setFilter('d11b-hotspots-halo', s.selectedHotspotId
        ? ['==', ['get', 'hotspot_id'], s.selectedHotspotId]
        : ['==', ['get', 'hotspot_id'], '__none__']);
    }
    if (map.getLayer('d11b-reliability-halo')) {
      map.setFilter('d11b-reliability-halo', s.selectedSiteId
        ? ['==', ['get', 'site_id'], s.selectedSiteId]
        : ['==', ['get', 'site_id'], '__none__']);
    }
  }
}

function applyFullLayerState(map, manifest, layerState, spatial) {
  applyLayerState(map, manifest, layerState);
  if (spatial && spatial.enabled) applySpatialLayerState(map, manifest, layerState, spatial);
}

/* ------------------------------------------------------------------ */
/* 6. 弹出信息                                                         */
/* ------------------------------------------------------------------ */

function hotspotPopupHtml(p) {
  const ids = String(p.site_ids || '').split(';').filter(Boolean);
  return `<div style="min-width:220px;max-width:300px;font:12px/1.55 system-ui,sans-serif">
    <div style="font-weight:700;font-size:13px;margin-bottom:4px">${escapeHtml(p.hotspot_id)} · ${escapeHtml(p.primary_site_name)}</div>
    <div>石刻主题可制图记录：<b>${escapeHtml(p.stone_mapped_records)}</b> 条（等级 ${escapeHtml(p.class)}）</div>
    <div>唯一对象：${escapeHtml(p.unique_objects)}（题刻号 ${escapeHtml(p.unique_inscriptions)} + 无题刻号 ${escapeHtml(p.records_without_inscription_id)}）</div>
    <div>可靠高程记录：${escapeHtml(p.reliable_elevation_records)} 条</div>
    <div>同坐标站点：${escapeHtml(p.site_count)} 个（${ids.map(escapeHtml).join('、')}）</div>
    <div>主站：${escapeHtml(p.primary_site_id)} ${escapeHtml(p.primary_site_name)}（${escapeHtml(p.primary_site_coord_grade)} 级）</div>
    <div style="color:#666;margin-top:4px">聚合口径：相同参照坐标合并；热点等级为展示分级，不代表碑刻实际间距。</div>
  </div>`;
}

function reliabilityPopupHtml(p) {
  const sym = p.reliability_class === 'B_solid' ? 'B 级 · 实心圆（可靠定位点）' : 'C 级 · 空心圆（近似/示意定位点）';
  return `<div style="min-width:200px;max-width:280px;font:12px/1.55 system-ui,sans-serif">
    <div style="font-weight:700;font-size:13px;margin-bottom:4px">${escapeHtml(p.name)}（${escapeHtml(p.site_id)}）</div>
    <div>符号：${escapeHtml(sym)}</div>
    <div>坐标质量：${escapeHtml(p.coord_quality)}；精度约 ${escapeHtml(p.coord_accuracy_m)} m${p.proxy_point === 'true' || p.proxy_point === true ? ' · 代理点' : ''}</div>
    <div>参考高程：${p.elevation_m === '' || p.elevation_m == null ? '—' : `${escapeHtml(p.elevation_m)} m（EGM2008）`}</div>
    <div>关联中路石刻可制图记录：${escapeHtml(p.linked_central_stone_mapped ?? 0)} 条</div>
    <div style="color:#666;margin-top:4px">坐标为站点参照点，不是碑刻单体实测坐标。</div>
  </div>`;
}

function contourPopupHtml(p) {
  return `<div style="min-width:160px;font:12px/1.5 system-ui,sans-serif">
    <div style="font-weight:700;font-size:13px">${escapeHtml(p.contour_id)}</div>
    <div>高程：<b>${escapeHtml(p.elevation_m)} m</b>（EGM2008）</div>
    <div>类型：${p.is_index ? '计曲线（每 100 m）' : '首曲线（每 25 m）'}</div>
    <div style="color:#666;margin-top:4px">由 30 m DEM 生成并简化 10 m，仅作地形示意。</div>
  </div>`;
}

/* ------------------------------------------------------------------ */
/* 7. 挂载（组件契约：mount(container, context) -> {update, destroy, …}） */
/* ------------------------------------------------------------------ */

function resolveContext(context = {}) {
  const data = context.data || {};
  const resources = context.resources || {};
  const manifest = context.manifest || resources.layersManifest || data.manifest || context.layersManifest || null;
  const baseUrl = context.baseUrl ?? resources.layersBaseUrl ?? resources.baseUrl ?? '';
  const maplibregl = context.maplibregl || (typeof globalThis !== 'undefined' ? globalThis.maplibregl : undefined);
  const dispatch = typeof context.dispatch === 'function' ? context.dispatch : () => {};
  // D13：可选空间交叉索引模型（data/spatial/crossfilter/spatial_model.json）与 C 共享状态
  const model = context.model || data.spatialModel || data.crossfilterModel || resources.spatialModel || null;
  let sharedState = context.sharedState || resources.sharedState || null;
  if (!sharedState && context.state && typeof context.state === 'object'
    && (context.state.filters || context.state.datasetScope || context.state.viewMode)) {
    sharedState = context.state;
  }
  return {
    manifest,
    baseUrl,
    data: {
      contours: data.contours || null,
      hotspots: data.hotspots || null,
      reliability: data.reliability || data.locationReliability || null,
      hotspotSummary: data.hotspotSummary || null,
    },
    model,
    sharedState,
    state: context.state || {},
    options: context.options || {},
    maplibregl,
    dispatch,
    raw: context,
  };
}

function validateVectorData(data) {
  const contours = data.contours ? validateContours(data.contours) : { ok: false, errors: ['缺少 data.contours'], featureCount: 0 };
  const hotspots = data.hotspots ? validateHotspots(data.hotspots) : { ok: false, errors: ['缺少 data.hotspots'], featureCount: 0 };
  const reliability = data.reliability ? validateReliability(data.reliability) : { ok: false, errors: ['缺少 data.reliability'], featureCount: 0 };
  const hotspotSummary = data.hotspots ? summarizeHotspots(data.hotspots) : null;
  const reliabilitySummary = data.reliability ? summarizeReliability(data.reliability) : null;
  const errors = [...contours.errors, ...hotspots.errors, ...reliability.errors];
  return { ok: errors.length === 0, errors, contours, hotspots, reliability, hotspotSummary, reliabilitySummary };
}

function failureResult(el, message, onDestroy) {
  if (typeof document !== 'undefined' && el) {
    el.innerHTML = '';
    const box = document.createElement('div');
    box.setAttribute('role', 'alert');
    box.className = 'd11b-layers-error';
    box.style.cssText = 'padding:16px;margin:12px;border:1px solid #b45309;background:#2b1a0c;color:#fde68a;border-radius:8px;font:14px/1.6 system-ui,sans-serif;';
    box.textContent = message;
    el.appendChild(box);
  }
  if (typeof console !== 'undefined') console.error('[D11B layers]', message);
  return {
    map: null,
    error: message,
    ready: Promise.resolve({ ok: false, loaded: false, error: message }),
    validation: null,
    update() { return null; },
    destroy() { if (onDestroy) onDestroy(); else if (el) el.innerHTML = ''; },
    getState() { return null; },
    getSelection() { return { hotspotId: null, siteId: null }; },
    getSelectionDetail() { return null; },
    applySharedState() { return null; },
    getSpatialCounts() { return null; },
    getSpatialState() { return null; },
    getMap() { return null; },
  };
}

export function mount(container, context = {}) {
  let el = container;
  if (typeof el === 'string' && typeof document !== 'undefined') el = document.getElementById(el);
  if (!el || typeof el.appendChild !== 'function') {
    throw new Error('mount(container, context): 需要有效的 DOM 容器元素');
  }
  let ctx = resolveContext(context);
  let destroyed = false;
  let loaded = false;
  let map = null;
  let popup = null;
  const listeners = [];

  if (!ctx.maplibregl) {
    return failureResult(el, '图层模块初始化失败：缺少 MapLibre GL JS。请先加载 maplibre-gl.js 或通过 context.maplibregl 注入。');
  }
  if (!ctx.manifest) {
    return failureResult(el, '图层模块初始化失败：context.manifest / resources.layersManifest 缺失');
  }
  const manifest = ctx.manifest;
  const manifestValidation = validateLayersManifest(manifest);
  if (!manifestValidation.ok) {
    return failureResult(el, `图层清单校验未通过：${manifestValidation.errors.slice(0, 4).join('; ')}`);
  }
  if (!ctx.data.contours || !ctx.data.hotspots || !ctx.data.reliability) {
    return failureResult(el, '图层模块初始化失败：context.data 需要 contours、hotspots、reliability 三项 GeoJSON（可用 fetchLayersData 加载）');
  }
  const dataValidation = validateVectorData(ctx.data);
  if (!dataValidation.ok) {
    return failureResult(el, `图层数据校验未通过：${dataValidation.errors.slice(0, 4).join('; ')}`);
  }

  let state = normalizeState(manifest, ctx.state);
  const variants = getViewshedVariants(manifest);
  if (!variants.some((v) => v.viewpoint_id === state.activeViewshed)) {
    state.activeViewshed = variants[0].viewpoint_id;
  }

  // D13：可选空间模型 → 当前活动数据（未提供 model 时 activeData === ctx.data，行为与 D12 一致）
  const baseData = ctx.data;
  let spatial = buildSpatialView(manifest, baseData, ctx.model, ctx.sharedState || {});
  let activeData = spatial.activeData;
  if (spatial.enabled && spatial.derived) {
    state = {
      ...state,
      selectedSiteId: spatial.derived.selected.site_id || null,
      selectedHotspotId: spatial.derived.selected.hotspot_id || null,
    };
  }
  // 显式选择输入（与图层高亮 state 区分：站点选择派生的热点只用于高亮，不视为显式热点选择）
  const pickSel = (ss) => ({
    selectedSourceId: ss.selectedSourceId || null,
    selectedSiteId: ss.selectedSiteId || null,
    selectedHotspotId: ss.selectedHotspotId || null,
  });
  let selectionInput = pickSel(spatial.spatialState);

  let style;
  try {
    style = buildLayersStyle(manifest, activeData, { baseUrl: ctx.baseUrl, state });
  } catch (err) {
    return failureResult(el, `图层样式构建失败：${err.message || err}`);
  }

  let readyResolve;
  const ready = new Promise((resolve) => { readyResolve = resolve; });
  const mgl = ctx.maplibregl;
  const initialView = ctx.options.view || DEFAULT_VIEW;
  map = new mgl.Map({
    container: el,
    style,
    center: ctx.options.center || initialView.center,
    zoom: ctx.options.zoom ?? initialView.zoom,
    pitch: ctx.options.pitch ?? initialView.pitch ?? 0,
    bearing: ctx.options.bearing ?? initialView.bearing ?? 0,
    maxZoom: ctx.options.maxZoom ?? 18,
    attributionControl: { compact: false },
  });

  function dispatch(type, payload = {}) {
    try {
      ctx.dispatch({ type, ...payload, origin: 'spatial-layers-module', module: MODULE_ID });
    } catch (err) {
      if (typeof console !== 'undefined') console.warn('[D11B layers] dispatch failed', err);
    }
  }

  function showPopup(html, lngLat) {
    if (popup) popup.remove();
    popup = new mgl.Popup({ offset: 12, closeButton: true, maxWidth: '320px' }).setLngLat(lngLat).setHTML(html).addTo(map);
  }

  function hotspotFeature(hotspotId) {
    return (activeData.hotspots.features || []).find((f) => f.properties && f.properties.hotspot_id === hotspotId) || null;
  }

  function emitHotspot(f, lngLat) {
    const p = f.properties || {};
    state = { ...state, selectedHotspotId: p.hotspot_id || null, selectedSiteId: p.primary_site_id || null };
    selectionInput = { selectedSourceId: null, selectedSiteId: p.primary_site_id || null, selectedHotspotId: p.hotspot_id || null };
    applySelectionState(map, state);
    if (lngLat) showPopup(hotspotPopupHtml(p), lngLat);
    const siteIds = String(p.site_ids || '').split(';').filter(Boolean);
    dispatch('HOTSPOT_SELECTED', {
      hotspotId: p.hotspot_id,
      primarySiteId: p.primary_site_id,
      primarySiteName: p.primary_site_name,
      siteIds,
      siteCount: Number(p.site_count || siteIds.length || 0),
      stoneMappedRecords: Number(p.stone_mapped_records || 0),
      uniqueObjects: Number(p.unique_objects || 0),
      reliableElevationRecords: Number(p.reliable_elevation_records || 0),
      hotspotClass: Number(p.class || 0),
    });
  }

  function emitSite(f, lngLat) {
    const p = f.properties || {};
    state = { ...state, selectedSiteId: p.site_id || null };
    selectionInput = { ...selectionInput, selectedSourceId: null, selectedSiteId: p.site_id || null, selectedHotspotId: null };
    applySelectionState(map, state);
    if (lngLat) showPopup(reliabilityPopupHtml(p), lngLat);
    dispatch('SITE_SELECTED', {
      siteId: p.site_id,
      siteName: p.name,
      coordGrade: p.coord_grade,
      reliabilityClass: p.reliability_class,
      coordQuality: p.coord_quality,
      matchedRecords: Number(p.matched_records ?? p.linked_central_stone_mapped ?? 0),
    });
  }

  map.on('load', () => {
    if (destroyed) return;
    loaded = true;
    try {
      map.addControl(new mgl.NavigationControl({ visualizePitch: false }), 'top-right');
      map.addControl(new mgl.ScaleControl({ unit: 'metric', maxWidth: 120 }), 'bottom-left');
    } catch (err) { /* controls are optional */ }
    applyFullLayerState(map, manifest, state, spatial);

    // 每类要素只绑定一个 click 处理，避免同一点命中多图层时重复派发事件。
    // 热点/站点重叠时按距点击位置最近（站点再按 B 级优先、site_id 升序）确定唯一目标。
    const pickNearestHotspot = (feats, lngLat) => {
      let best = feats[0];
      let bestD = Infinity;
      const cosLat = Math.cos((lngLat.lat * Math.PI) / 180);
      for (const f of feats) {
        const c = f.geometry && f.geometry.coordinates;
        if (!Array.isArray(c)) continue;
        const dx = (c[0] - lngLat.lng) * cosLat;
        const dy = c[1] - lngLat.lat;
        const d = dx * dx + dy * dy;
        if (d < bestD) { bestD = d; best = f; }
      }
      return best;
    };
    const pickSite = (feats) => {
      const rank = (f) => {
        const p = f.properties || {};
        return `${p.reliability_class === 'B_solid' ? '0' : '1'}|${p.site_id || ''}`;
      };
      return [...feats].sort((a, b) => rank(a).localeCompare(rank(b)))[0];
    };
    const clickTargets = [
      { kind: 'site', layers: ['d11b-reliability'] },
      { kind: 'hotspot', layers: ['d11b-hotspots-core'] },
      { kind: 'contour', layers: ['d11b-contours-index', 'd11b-contours-intermediate'] },
    ].map((t) => ({ ...t, layers: t.layers.filter((id) => map.getLayer(id)) }))
      .filter((t) => t.layers.length);

    for (const target of clickTargets) {
      const fn = (e) => {
        const feats = map.queryRenderedFeatures(e.point, { layers: target.layers });
        if (!feats.length) return;
        if (target.kind === 'hotspot') emitHotspot(pickNearestHotspot(feats, e.lngLat), e.lngLat);
        else if (target.kind === 'site') emitSite(pickSite(feats), e.lngLat);
        else {
          const f = feats.find((x) => x.layer && x.layer.id === 'd11b-contours-index') || feats[0];
          showPopup(contourPopupHtml(f.properties || {}), e.lngLat);
        }
      };
      map.on('click', fn);
      listeners.push(() => map.off('click', fn));
    }
    const hoverLayers = Array.from(new Set(clickTargets.flatMap((t) => t.layers)));
    for (const layerId of hoverLayers) {
      const enter = () => { map.getCanvas().style.cursor = 'pointer'; };
      const leave = () => { map.getCanvas().style.cursor = ''; };
      map.on('mouseenter', layerId, enter);
      map.on('mouseleave', layerId, leave);
      listeners.push(() => map.off('mouseenter', layerId, enter));
      listeners.push(() => map.off('mouseleave', layerId, leave));
    }

    readyResolve({
      ok: true,
      loaded: true,
      layerCount: manifestValidation.layerCount,
      resourceCount: manifestValidation.resourceCount,
      layerIds: manifestValidation.layerIds,
      taskCodes: manifestValidation.taskCodes,
      viewshedVariants: variants.map((v) => v.viewpoint_id),
      activeViewshed: state.activeViewshed,
      hotspotSummary: dataValidation.hotspotSummary,
      reliabilitySummary: dataValidation.reliabilitySummary,
      contourSummary: dataValidation.contours,
      validation: {
        ok: manifestValidation.ok && dataValidation.ok,
        manifest: manifestValidation,
        vectors: { ok: dataValidation.ok, errors: dataValidation.errors },
      },
      style,
      sources: Object.keys(style.sources),
      mapLayerIds: style.layers.map((l) => l.id),
    });
  });

  map.on('error', (e) => {
    if (typeof console !== 'undefined') console.error('[D11B layers] map error', e && e.error ? e.error.message : e);
  });

  function update(next = {}) {
    if (destroyed) return null;
    const ns = next.state || {};
    const merged = {
      visible: { ...state.visible, ...(ns.visible || {}) },
      opacity: { ...state.opacity, ...(ns.opacity || {}) },
      activeViewshed: ns.activeViewshed ?? state.activeViewshed,
      selectedHotspotId: ns.selectedHotspotId !== undefined ? ns.selectedHotspotId : state.selectedHotspotId,
      selectedSiteId: ns.selectedSiteId !== undefined ? ns.selectedSiteId : state.selectedSiteId,
    };
    state = normalizeState(manifest, merged);
    if (ns.selectedHotspotId !== undefined || ns.selectedSiteId !== undefined) {
      selectionInput = {
        ...selectionInput,
        selectedHotspotId: ns.selectedHotspotId !== undefined ? ns.selectedHotspotId : selectionInput.selectedHotspotId,
        selectedSiteId: ns.selectedSiteId !== undefined ? ns.selectedSiteId : selectionInput.selectedSiteId,
      };
    }
    if (!variants.some((v) => v.viewpoint_id === state.activeViewshed)) state.activeViewshed = variants[0].viewpoint_id;
    if (loaded && map) applyFullLayerState(map, manifest, state, spatial);
    return clone(state);
  }

  function setLayerVisibility(layerId, visible) {
    if (!LAYER_IDS.includes(layerId)) throw new Error(`未知图层 ${layerId}`);
    return update({ state: { visible: { [layerId]: Boolean(visible) } } });
  }

  function setOpacity(layerId, value) {
    if (!LAYER_IDS.includes(layerId)) throw new Error(`未知图层 ${layerId}`);
    return update({ state: { opacity: { [layerId]: Number(value) } } });
  }

  function setActiveViewshed(viewpointId) {
    const v = variants.find((x) => x.viewpoint_id === viewpointId || x.layer_id === viewpointId || x.site_id === viewpointId);
    if (!v) throw new Error(`未知视点 ${viewpointId}`);
    return update({ state: { activeViewshed: v.viewpoint_id } });
  }

  function selectHotspot(hotspotId) {
    const f = hotspotFeature(hotspotId);
    if (!f) return null;
    emitHotspot(f, null);
    return clone(state);
  }

  function selectSite(siteId) {
    const f = (activeData.reliability.features || []).find((x) => x.properties && x.properties.site_id === siteId);
    if (!f) return null;
    emitSite(f, null);
    return clone(state);
  }

  /**
   * D13：应用 C 共享状态（datasetScope / filters / 选中 / viewMode）。
   * 传入完整共享状态（含 filters 或 datasetScope）时整体替换；仅传 viewMode 等局部字段时与现有空间状态合并。
   * 返回 { ok, spatialState, selection, counts, layerState }；未提供 model 时返回 null。
   */
  function applySharedState(nextSharedState = {}) {
    if (destroyed || !ctx.model) return null;
    const raw = nextSharedState && typeof nextSharedState === 'object' ? nextSharedState : {};
    const full = Object.hasOwn(raw, 'filters') || Object.hasOwn(raw, 'datasetScope');
    let source;
    if (full) {
      source = raw;
    } else {
      const hasSel = ['selectedSourceId', 'selectedSiteId', 'selectedHotspotId'].some((k) => Object.hasOwn(raw, k));
      source = { ...spatial.spatialState, ...raw };
      if (!hasSel) {
        source.selectedSourceId = selectionInput.selectedSourceId;
        source.selectedSiteId = selectionInput.selectedSiteId;
        source.selectedHotspotId = selectionInput.selectedHotspotId;
      }
    }
    spatial = buildSpatialView(manifest, baseData, ctx.model, source);
    activeData = spatial.activeData;
    selectionInput = pickSel(spatial.spatialState);
    if (spatial.derived) {
      state = {
        ...state,
        selectedSiteId: spatial.derived.selected.site_id || null,
        selectedHotspotId: spatial.derived.selected.hotspot_id || null,
      };
    }
    pushLayerData(map, activeData);
    if (loaded && map) applyFullLayerState(map, manifest, state, spatial);
    return {
      ok: true,
      spatialState: clone(spatial.spatialState),
      selection: clone(spatial.derived),
      counts: clone(spatial.counts),
      layerState: clone(state),
    };
  }

  function getSpatialCounts() { return destroyed || !spatial.counts ? null : clone(spatial.counts); }
  function getSpatialState() { return clone(spatial.spatialState); }
  function getSelectionDetail() {
    if (destroyed || !ctx.model) return null;
    const merged = {
      ...spatial.spatialState,
      ...selectionInput,
    };
    return clone(deriveSelection(ctx.model, merged, { counts: spatial.counts }));
  }

  function flyToHotspot(hotspotId, opts = {}) {
    const f = hotspotFeature(hotspotId);
    if (!f || !map) return false;
    map.flyTo({
      center: f.geometry.coordinates,
      zoom: opts.zoom ?? 15.0,
      speed: opts.speed ?? 0.8,
      essential: true,
    });
    return true;
  }

  function flyToSite(siteId, opts = {}) {
    const f = (activeData.reliability.features || []).find((x) => x.properties && x.properties.site_id === siteId);
    if (!f || !map) return false;
    map.flyTo({
      center: f.geometry.coordinates,
      zoom: opts.zoom ?? 15.5,
      speed: opts.speed ?? 0.8,
      essential: true,
    });
    return true;
  }

  function destroy() {
    if (destroyed) return;
    destroyed = true;
    loaded = false;
    for (const off of listeners.splice(0)) { try { off(); } catch (_) { /* noop */ } }
    if (popup) { try { popup.remove(); } catch (_) { /* noop */ } popup = null; }
    if (map) { try { map.remove(); } catch (_) { /* noop */ } map = null; }
    el.innerHTML = '';
  }

  return {
    map,
    ready,
    update,
    destroy,
    validation: {
      ok: manifestValidation.ok && dataValidation.ok,
      manifest: manifestValidation,
      vectors: { ok: dataValidation.ok, errors: dataValidation.errors },
      contours: dataValidation.contours,
      hotspots: dataValidation.hotspots,
      reliability: dataValidation.reliability,
    },
    summaries: {
      hotspot: dataValidation.hotspotSummary,
      reliability: dataValidation.reliabilitySummary,
      contours: dataValidation.contours,
    },
    setLayerVisibility,
    setOpacity,
    setActiveViewshed,
    selectHotspot,
    selectSite,
    flyToHotspot,
    flyToSite,
    applySharedState,
    getSpatialCounts,
    getSpatialState,
    getSelectionDetail,
    getState() { return clone(state); },
    getSelection() { return { hotspotId: state.selectedHotspotId, siteId: state.selectedSiteId }; },
    getMap() { return map; },
  };
}

/* ------------------------------------------------------------------ */
/* 8. 宿主注册（registerLayers(map, context)）                          */
/* ------------------------------------------------------------------ */

export function registerLayers(map, context = {}) {
  if (!map || typeof map.addSource !== 'function' || typeof map.addLayer !== 'function') {
    throw new Error('registerLayers(map, context): 需要 MapLibre map 实例');
  }
  const ctx = resolveContext(context);
  if (!ctx.manifest) throw new Error('registerLayers 需要 context.manifest');
  const manifest = ctx.manifest;
  const manifestValidation = validateLayersManifest(manifest);
  if (!manifestValidation.ok) {
    return { ok: false, errors: manifestValidation.errors, validation: { ok: false, manifest: manifestValidation } };
  }
  const baseData = {
    contours: ctx.data.contours || EMPTY_FC(),
    hotspots: ctx.data.hotspots || EMPTY_FC(),
    reliability: ctx.data.reliability || EMPTY_FC(),
    hotspotSummary: ctx.data.hotspotSummary || null,
  };
  const dataValidation = validateVectorData({
    contours: ctx.data.contours || null, hotspots: ctx.data.hotspots || null, reliability: ctx.data.reliability || null,
  });
  const model = ctx.model || null;
  let state = normalizeState(manifest, ctx.state);
  const variants = getViewshedVariants(manifest);
  if (!variants.some((v) => v.viewpoint_id === state.activeViewshed)) state.activeViewshed = variants[0].viewpoint_id;
  // D13：可选空间模型 → 活动数据（未提供 model 时与 D12 完全相同）
  let spatial = buildSpatialView(manifest, baseData, model, ctx.sharedState || {});
  let activeData = spatial.activeData;
  if (spatial.enabled && spatial.derived) {
    state = {
      ...state,
      selectedSiteId: spatial.derived.selected.site_id || null,
      selectedHotspotId: spatial.derived.selected.hotspot_id || null,
    };
  }
  // 显式选择输入（与图层高亮 state 区分：站点选择派生的热点只用于高亮，不视为显式热点选择）
  const pickSel = (ss) => ({
    selectedSourceId: ss.selectedSourceId || null,
    selectedSiteId: ss.selectedSiteId || null,
    selectedHotspotId: ss.selectedHotspotId || null,
  });
  let selectionInput = pickSel(spatial.spatialState);
  let attached = false;
  let attaching = false;
  const addedSources = [];
  const addedLayers = [];

  function attach() {
    if (attached && addedLayers.every((id) => map.getLayer(id))) return true;
    if (attaching) return false;
    attaching = true;
    try {
      const style = buildLayersStyle(manifest, activeData, { baseUrl: ctx.baseUrl, state });
      for (const [sid, src] of Object.entries(style.sources)) {
        if (!map.getSource(sid)) {
          map.addSource(sid, src);
          if (!addedSources.includes(sid)) addedSources.push(sid);
        }
      }
      for (const layer of style.layers) {
        if (layer.id === 'd11b-background') continue;
        if (!map.getLayer(layer.id)) {
          map.addLayer(layer);
          if (!addedLayers.includes(layer.id)) addedLayers.push(layer.id);
        }
      }
      attached = true;
      applyFullLayerState(map, manifest, state, spatial);
    } finally {
      attaching = false;
    }
    return true;
  }

  function detach() {
    for (const id of addedLayers.slice().reverse()) {
      if (map.getLayer(id)) map.removeLayer(id);
    }
    for (const sid of addedSources.slice().reverse()) {
      if (map.getSource(sid)) map.removeSource(sid);
    }
    addedLayers.length = 0;
    addedSources.length = 0;
    attached = false;
  }

  // D12：宿主 setStyle（切换底图/主题/2D-3D 样式）会清空模块附加的源与图层。
  // 监听 styledata，一旦发现模块图层丢失且仍处于 attached 状态，自动重新附加并恢复状态。
  function onStyledata() {
    if (!attached || attaching) return;
    const missing = addedLayers.some((id) => !map.getLayer(id));
    if (!missing) return;
    addedLayers.length = 0;
    addedSources.length = 0;
    attached = false;
    attach();
  }
  const listensStyle = typeof map.on === 'function';
  if (listensStyle) map.on('styledata', onStyledata);

  function maybeAttach() {
    if (typeof map.isStyleLoaded === 'function' && map.isStyleLoaded()) attach();
    else if (typeof map.once === 'function') map.once('load', attach);
  }
  maybeAttach();

  function update(next = {}) {
    const ns = next.state || {};
    const merged = {
      visible: { ...state.visible, ...(ns.visible || {}) },
      opacity: { ...state.opacity, ...(ns.opacity || {}) },
      activeViewshed: ns.activeViewshed ?? state.activeViewshed,
      selectedHotspotId: ns.selectedHotspotId !== undefined ? ns.selectedHotspotId : state.selectedHotspotId,
      selectedSiteId: ns.selectedSiteId !== undefined ? ns.selectedSiteId : state.selectedSiteId,
    };
    state = normalizeState(manifest, merged);
    if (ns.selectedHotspotId !== undefined || ns.selectedSiteId !== undefined) {
      selectionInput = {
        ...selectionInput,
        selectedHotspotId: ns.selectedHotspotId !== undefined ? ns.selectedHotspotId : selectionInput.selectedHotspotId,
        selectedSiteId: ns.selectedSiteId !== undefined ? ns.selectedSiteId : selectionInput.selectedSiteId,
      };
    }
    if (!variants.some((v) => v.viewpoint_id === state.activeViewshed)) state.activeViewshed = variants[0].viewpoint_id;
    if (attached) applyFullLayerState(map, manifest, state, spatial);
    return clone(state);
  }

  /**
   * D13：应用 C 共享状态（datasetScope / filters / 选中 / viewMode）。
   * 完整共享状态（含 filters 或 datasetScope）整体替换；仅 viewMode 等局部字段时与现有空间状态合并。
   * 纯函数计算计数与活动数据，不修改模型/静态图层数据；2D↔3D 仅改变 viewMode，计数与选中派生不变。
   */
  function applySharedState(nextSharedState = {}) {
    if (!model) return null;
    const raw = nextSharedState && typeof nextSharedState === 'object' ? nextSharedState : {};
    const full = Object.hasOwn(raw, 'filters') || Object.hasOwn(raw, 'datasetScope');
    let source;
    if (full) {
      source = raw;
    } else {
      const hasSel = ['selectedSourceId', 'selectedSiteId', 'selectedHotspotId'].some((k) => Object.hasOwn(raw, k));
      source = { ...spatial.spatialState, ...raw };
      if (!hasSel) {
        source.selectedSourceId = selectionInput.selectedSourceId;
        source.selectedSiteId = selectionInput.selectedSiteId;
        source.selectedHotspotId = selectionInput.selectedHotspotId;
      }
    }
    spatial = buildSpatialView(manifest, baseData, model, source);
    activeData = spatial.activeData;
    selectionInput = pickSel(spatial.spatialState);
    if (spatial.derived) {
      state = {
        ...state,
        selectedSiteId: spatial.derived.selected.site_id || null,
        selectedHotspotId: spatial.derived.selected.hotspot_id || null,
      };
    }
    pushLayerData(map, activeData);
    if (attached) applyFullLayerState(map, manifest, state, spatial);
    return {
      ok: true,
      spatialState: clone(spatial.spatialState),
      selection: clone(spatial.derived),
      counts: clone(spatial.counts),
      layerState: clone(state),
    };
  }

  function getSelectionDetail() {
    if (!model) return null;
    const merged = {
      ...spatial.spatialState,
      ...selectionInput,
    };
    return clone(deriveSelection(model, merged, { counts: spatial.counts }));
  }

  function currentActiveData() { return activeData; }

  return {
    ok: true,
    manifestValidation,
    validation: {
      ok: dataValidation.ok, manifest: manifestValidation,
      vectors: { ok: dataValidation.ok, errors: dataValidation.errors },
    },
    attach,
    detach,
    isAttached: () => attached && addedLayers.every((id) => map.getLayer(id)),
    destroy() {
      detach();
      if (listensStyle && typeof map.off === 'function') map.off('styledata', onStyledata);
    },
    update,
    applySharedState,
    getSpatialCounts() { return spatial.counts ? clone(spatial.counts) : null; },
    getSpatialState() { return clone(spatial.spatialState); },
    getSelectionDetail,
    getActiveData: currentActiveData,
    getDataSummary() { return spatial.counts ? clone(spatial.counts) : null; },
    setLayerVisibility(layerId, visible) {
      if (!LAYER_IDS.includes(layerId)) throw new Error(`未知图层 ${layerId}`);
      return update({ state: { visible: { [layerId]: Boolean(visible) } } });
    },
    setOpacity(layerId, value) {
      if (!LAYER_IDS.includes(layerId)) throw new Error(`未知图层 ${layerId}`);
      return update({ state: { opacity: { [layerId]: Number(value) } } });
    },
    setActiveViewshed(viewpointId) {
      const v = variants.find((x) => x.viewpoint_id === viewpointId || x.layer_id === viewpointId || x.site_id === viewpointId);
      if (!v) throw new Error(`未知视点 ${viewpointId}`);
      return update({ state: { activeViewshed: v.viewpoint_id } });
    },
    selectHotspot(hotspotId) {
      const f = (activeData.hotspots.features || []).find((x) => x.properties && x.properties.hotspot_id === hotspotId);
      if (!f) return null;
      state = { ...state, selectedHotspotId: hotspotId, selectedSiteId: f.properties.primary_site_id || null };
      selectionInput = { selectedSourceId: null, selectedSiteId: f.properties.primary_site_id || null, selectedHotspotId: hotspotId };
      if (attached) applySelectionState(map, state);
      return clone(state);
    },
    selectSite(siteId) {
      state = { ...state, selectedSiteId: siteId };
      selectionInput = { ...selectionInput, selectedSourceId: null, selectedSiteId: siteId, selectedHotspotId: null };
      if (attached) applySelectionState(map, state);
      return clone(state);
    },
    getState() { return clone(state); },
    getSelections() { return { hotspotId: state.selectedHotspotId, siteId: state.selectedSiteId }; },
    layerMapIds: () => ({ ...LAYER_MAP_IDS, viewshed: variants.map((v) => viewshedLayerId(v.viewpoint_id)) }),
  };
}

export default {
  mount,
  registerLayers,
  validateLayersManifest,
  validateContours,
  validateHotspots,
  validateReliability,
  buildLayersStyle,
  buildRasterSource,
  fetchLayersData,
  computeHotspotCounts,
  summarizeHotspots,
  summarizeReliability,
  getDefaultLayerState,
  normalizeState,
  getLayer,
  getLayerResource,
  getViewshedVariants,
  resolveLayerTemplate,
  applyLayerState,
  applySelectionState,
  applySpatialLayerState,
  buildSpatialView,
  pushLayerData,
  evaluateTerrainCapability,
  getContourLod,
  getHotspotRadiusScale,
  hotspotRadiusExpression,
};
