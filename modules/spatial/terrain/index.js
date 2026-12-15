/**
 * D10-B 地形组件（modules/spatial/terrain/index.js）
 *
 * 职责：消费 B 端地形资源清单与站点 GeoJSON，构建 MapLibre raster-dem 源/样式，
 * 在独立三维原型中显示真实站点与同坐标聚合点，并校验坐标顺序与地形贴合。
 * 约束：不自持全局状态；选中/筛选通过 context.dispatch 发出事件，由 C 端统一状态管理。
 * 不依赖打包器或第三方运行时（MapLibre 由 context.maplibregl 注入或页面全局提供）。
 */

export const MODULE_ID = 'd10b-terrain-module';
export const MODULE_VERSION = '1.0.0-d10';
export const CONTRACT_VERSION = '1.0.0-draft';
export const TERRAIN_SOURCE_ID = 'd10bTerrain';
export const HILLSHADE_SOURCE_ID = 'd10bTerrainHillshade';
export const DEFAULT_COUNT_FIELD = 'linked_central_stone_mapped';
export const STUDY_BOUNDS = [117.06, 36.165, 117.16, 36.285];

/* ------------------------------------------------------------------ */
/* 1. terrain-RGB 编解码                                               */
/* ------------------------------------------------------------------ */

export function decodeTerrainRgb(r, g, b) {
  return -10000 + (Number(r) * 65536 + Number(g) * 256 + Number(b)) * 0.1;
}

export function encodeTerrainRgb(height) {
  const v = Math.max(0, Math.min(0xffffff, Math.round((Number(height) + 10000) * 10)));
  return [(v >> 16) & 255, (v >> 8) & 255, v & 255];
}

export function decodeTerrainRgba(rgba) {
  if (!rgba || rgba.length < 3) throw new Error('rgba pixel 需要至少 3 个通道');
  return decodeTerrainRgb(rgba[0], rgba[1], rgba[2]);
}

/* ------------------------------------------------------------------ */
/* 2. 资源清单解析                                                     */
/* ------------------------------------------------------------------ */

const TERRAIN_REQUIRED_FIELDS = [
  'resource_id', 'resource_type', 'version', 'relative_path', 'bytes', 'sha256',
  'source', 'license', 'rights_status', 'credit', 'owner',
  'bounds', 'crs', 'resolution', 'resolution_unit', 'vertical_datum',
  'encoding', 'minzoom', 'maxzoom',
];

export function getTerrainResource(manifest, resourceId) {
  if (!manifest || typeof manifest !== 'object' || !Array.isArray(manifest.resources)) {
    throw new Error('地形 manifest 缺少 resources 数组');
  }
  const res = resourceId
    ? manifest.resources.find((r) => r.resource_id === resourceId)
    : manifest.resources.find((r) => r.resource_type === 'terrain_tiles');
  if (!res) throw new Error(`未在地形 manifest 中找到 terrain_tiles 资源${resourceId ? `（${resourceId}）` : ''}`);
  const missing = TERRAIN_REQUIRED_FIELDS.filter((k) => res[k] === undefined || res[k] === null || res[k] === '');
  if (missing.length) throw new Error(`地形资源 ${res.resource_id} 缺少字段: ${missing.join(', ')}`);
  if (!Array.isArray(res.bounds) || res.bounds.length !== 4) {
    throw new Error(`地形资源 ${res.resource_id} 的 bounds 必须为 [west, south, east, north]`);
  }
  return res;
}

export function joinUrl(baseUrl, relativePath) {
  const p = String(relativePath || '');
  if (/^https?:\/\//i.test(p) || p.startsWith('data:') || p.startsWith('blob:')) return p;
  if (!baseUrl) return p;
  return `${String(baseUrl).replace(/\/+$/, '')}/${p.replace(/^\/+/, '')}`;
}

export function resolveTileUrlTemplate(manifest, baseUrl = '', resourceId) {
  const res = getTerrainResource(manifest, resourceId);
  const template =
    (res.parameters && res.parameters.url_template) ||
    manifest.url_template ||
    res.url ||
    res.relative_path;
  if (!template) throw new Error('地形资源缺少 url_template / url / relative_path');
  if (String(template).startsWith('/')) return template;
  return joinUrl(baseUrl, template);
}

export function buildTerrainSource(manifest, options = {}) {
  const res = getTerrainResource(manifest, options.resourceId);
  const baseUrl = options.baseUrl || '';
  const template = resolveTileUrlTemplate(manifest, baseUrl, options.resourceId);
  const source = {
    type: 'raster-dem',
    tiles: [template],
    tileSize: options.tileSize || manifest.tile_size || 256,
    minzoom: options.minzoom ?? res.minzoom,
    maxzoom: options.maxzoom ?? res.maxzoom,
    encoding: options.encoding || 'mapbox',
    attribution: manifest.attribution || res.credit || '',
  };
  const bounds = options.bounds || res.bounds;
  if (Array.isArray(bounds) && bounds.length === 4) source.bounds = bounds;
  return source;
}

/* ------------------------------------------------------------------ */
/* 3. 站点与聚合                                                       */
/* ------------------------------------------------------------------ */

export function validateSitesFeatureCollection(geojson, options = {}) {
  const bounds = options.bounds || STUDY_BOUNDS;
  const errors = [];
  let minLon = Infinity, minLat = Infinity, maxLon = -Infinity, maxLat = -Infinity;
  if (!geojson || geojson.type !== 'FeatureCollection' || !Array.isArray(geojson.features)) {
    return { ok: false, errors: ['不是 GeoJSON FeatureCollection'], featureCount: 0, bounds: null };
  }
  const seen = new Set();
  let insideBounds = 0;
  for (const f of geojson.features) {
    if (!f || f.type !== 'Feature' || !f.geometry || f.geometry.type !== 'Point') {
      errors.push(`要素 ${f && f.id}: 不是 Point`);
      continue;
    }
    const c = f.geometry.coordinates;
    if (!Array.isArray(c) || c.length !== 2 || !Number.isFinite(c[0]) || !Number.isFinite(c[1])) {
      errors.push(`要素 ${f.id}: 坐标无效`);
      continue;
    }
    const [lon, lat] = c;
    if (lon < -180 || lon > 180 || lat < -90 || lat > 90) errors.push(`要素 ${f.id}: 经纬度超范围`);
    // 泰山研究区：经度 117.x、纬度 36.x；若写反为 [lat, lon] 会被这里拦截
    if (lon < 117 || lon > 118 || lat < 36 || lat > 37) {
      errors.push(`要素 ${f.id}: 坐标顺序疑似不是 [longitude, latitude]（lon=${lon}, lat=${lat}）`);
    }
    const p = f.properties || {};
    if (!p.site_id) errors.push(`要素 ${f.id}: 缺少 properties.site_id`);
    else if (seen.has(p.site_id)) errors.push(`要素 ${f.id}: site_id 重复 ${p.site_id}`);
    else seen.add(p.site_id);
    minLon = Math.min(minLon, lon); maxLon = Math.max(maxLon, lon);
    minLat = Math.min(minLat, lat); maxLat = Math.max(maxLat, lat);
    if (lon >= bounds[0] && lon <= bounds[2] && lat >= bounds[1] && lat <= bounds[3]) insideBounds += 1;
    else errors.push(`要素 ${f.id}: 超出研究区 ${JSON.stringify(bounds)}`);
  }
  return {
    ok: errors.length === 0,
    errors,
    featureCount: geojson.features.length,
    insideBounds,
    allInsideBounds: insideBounds === geojson.features.length,
    bounds: Number.isFinite(minLon) ? [minLon, minLat, maxLon, maxLat] : null,
    coordinateOrder: '[longitude, latitude]',
  };
}

const GRADE_RANK = { B: 0, C: 1, D: 2 };

export function buildAggregationPoints(sitesGeojson, options = {}) {
  const countField = options.countField || DEFAULT_COUNT_FIELD;
  if (!sitesGeojson || sitesGeojson.type !== 'FeatureCollection') {
    throw new Error('buildAggregationPoints 需要站点 FeatureCollection');
  }
  const groups = new Map();
  for (const f of sitesGeojson.features) {
    if (!f.geometry || f.geometry.type !== 'Point') continue;
    const [lon, lat] = f.geometry.coordinates;
    const key = `${lon.toFixed(6)},${lat.toFixed(6)}`;
    if (!groups.has(key)) groups.set(key, { lon, lat, features: [] });
    groups.get(key).features.push(f);
  }
  const features = [];
  for (const [key, g] of groups) {
    let recordCount = 0;
    let mappedCount = 0;
    let reliableCount = 0;
    let bestGrade = 'D';
    const names = [];
    const ids = [];
    const zones = new Set();
    for (const f of g.features) {
      const p = f.properties || {};
      ids.push(p.site_id);
      names.push(p.name || p.site_id);
      if (p.zone) zones.add(p.zone);
      recordCount += Number(p[countField] ?? p.linked_central_mapped ?? 0) || 0;
      mappedCount += Number(p.linked_central_mapped || 0) || 0;
      reliableCount += Number(p.linked_central_reliable_elevation || 0) || 0;
      if (GRADE_RANK[p.coord_grade] < GRADE_RANK[bestGrade]) bestGrade = p.coord_grade;
    }
    const first = g.features[0].properties || {};
    ids.sort();
    features.push({
      type: 'Feature',
      id: `AGG_${ids[0]}`,
      geometry: { type: 'Point', coordinates: [g.lon, g.lat] },
      properties: {
        agg_id: `AGG_${ids[0]}`,
        site_id: ids[0],
        site_ids: ids.join('|'),
        site_names: names.join(' / '),
        site_count: ids.length,
        record_count: recordCount,
        mapped_count: mappedCount,
        reliable_count: reliableCount,
        elevation_m: first.elevation_m ?? null,
        reliable_for_elevation: g.features.some((f) => f.properties && f.properties.reliable_for_elevation === true),
        coord_grade: bestGrade,
        zone: Array.from(zones).join(' / '),
        coord_key: key,
      },
    });
  }
  features.sort((a, b) => (b.properties.record_count - a.properties.record_count) || a.properties.site_id.localeCompare(b.properties.site_id));
  return {
    type: 'FeatureCollection',
    name: 'd10b_site_aggregation_points',
    metadata: {
      count_field: countField,
      aggregation_rule: '相同参照坐标（经纬度四舍五入到 6 位小数）合并为一个聚合点；计数按 source_id 去重后求和',
      source_feature_count: sitesGeojson.features.length,
      point_count: features.length,
    },
    features,
  };
}

export function summarizeSites(sitesGeojson, aggregation) {
  const feats = sitesGeojson.features;
  const agg = aggregation || buildAggregationPoints(sitesGeojson);
  const sum = (fn) => feats.reduce((a, f) => a + (Number(fn(f.properties || {})) || 0), 0);
  return {
    site_count: feats.length,
    aggregation_point_count: agg.features.length,
    cluster_points: agg.features.filter((f) => f.properties.site_count > 1).length,
    record_count: sum((p) => p.linked_central_stone_mapped),
    mapped_record_count: sum((p) => p.linked_central_mapped),
    reliable_elevation_record_count: sum((p) => p.linked_central_reliable_elevation),
    reliable_site_count: feats.filter((f) => f.properties && f.properties.reliable_for_elevation).length,
    elevation_min: Math.min(...feats.map((f) => Number(f.properties.elevation_m)).filter(Number.isFinite)),
    elevation_max: Math.max(...feats.map((f) => Number(f.properties.elevation_m)).filter(Number.isFinite)),
  };
}

/* ------------------------------------------------------------------ */
/* 4. 样式构建                                                         */
/* ------------------------------------------------------------------ */

export function buildTerrainStyle(options = {}) {
  const { manifest, sitesGeojson, baseUrl = '', countField = DEFAULT_COUNT_FIELD } = options;
  if (!manifest) throw new Error('buildTerrainStyle 需要 manifest');
  if (!sitesGeojson) throw new Error('buildTerrainStyle 需要 sitesGeojson');
  const terrainSource = buildTerrainSource(manifest, { baseUrl });
  const aggregation = options.aggregation || buildAggregationPoints(sitesGeojson, { countField });
  const exaggeration = options.exaggeration ?? 1.25;
  return {
    version: 8,
    name: 'd10b-terrain-prototype',
    sources: {
      [TERRAIN_SOURCE_ID]: terrainSource,
      // hillshade 使用独立的 raster-dem 源，避免与三维地形共用源时 MapLibre 的渲染告警
      [HILLSHADE_SOURCE_ID]: { ...terrainSource },
      d10bSites: { type: 'geojson', data: sitesGeojson },
      d10bAggregation: { type: 'geojson', data: aggregation },
    },
    terrain: { source: TERRAIN_SOURCE_ID, exaggeration },
    layers: [
      {
        id: 'background',
        type: 'background',
        paint: { 'background-color': options.backgroundColor || '#0b1620' },
      },
      {
        id: 'terrain-hillshade',
        type: 'hillshade',
        source: HILLSHADE_SOURCE_ID,
        paint: {
          'hillshade-exaggeration': options.hillshadeExaggeration ?? 0.62,
          'hillshade-illumination-direction': 315,
          'hillshade-shadow-color': '#08131a',
          'hillshade-highlight-color': '#f1e2bf',
          'hillshade-accent-color': '#3f6f6c',
        },
      },
      {
        id: 'site-dots',
        type: 'circle',
        source: 'd10bSites',
        paint: {
          'circle-radius': 2.2,
          'circle-color': '#f6e7c8',
          'circle-opacity': 0.8,
          'circle-stroke-width': 0.6,
          'circle-stroke-color': '#15222c',
        },
      },
      {
        id: 'aggregation-bubbles',
        type: 'circle',
        source: 'd10bAggregation',
        filter: ['>', ['get', 'record_count'], 0],
        paint: {
          'circle-radius': [
            'interpolate', ['linear'], ['get', 'record_count'],
            0, 4.5, 1, 6.5, 3, 9.5, 6, 13, 12, 18, 25, 25, 60, 34, 120, 44,
          ],
          'circle-color': [
            'step', ['get', 'record_count'],
            '#5fb0c9', 5, '#e2b45a', 15, '#e0704f',
          ],
          'circle-opacity': 0.55,
          'circle-stroke-width': 1.4,
          'circle-stroke-color': '#f6efe0',
        },
      },
      {
        id: 'selected-site-halo',
        type: 'circle',
        source: 'd10bAggregation',
        filter: ['==', ['get', 'site_id'], '__none__'],
        paint: {
          'circle-radius': 18,
          'circle-color': 'rgba(0,0,0,0)',
          'circle-stroke-width': 3,
          'circle-stroke-color': '#ffffff',
        },
      },
    ],
  };
}

/* ------------------------------------------------------------------ */
/* 5. 挂载（组件契约：mount(container, context) -> {update, destroy}）  */
/* ------------------------------------------------------------------ */

const DEFAULT_CENTER = [117.105, 36.234];

function escapeHtml(s) {
  return String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function resolveContext(context = {}) {
  const data = context.data || {};
  const resources = context.resources || {};
  const sitesGeojson = data.sitesGeojson || data.sites || context.sitesGeojson || null;
  const manifest = resources.terrainManifest || data.terrainManifest || data.manifest || context.terrainManifest || null;
  const baseUrl = resources.terrainBaseUrl ?? context.terrainBaseUrl ?? '';
  const state = context.state || {};
  const maplibregl = context.maplibregl || (typeof globalThis !== 'undefined' ? globalThis.maplibregl : undefined);
  return { sitesGeojson, manifest, baseUrl, state, maplibregl, dispatch: typeof context.dispatch === 'function' ? context.dispatch : () => {} , raw: context };
}

export function mount(container, context = {}) {
  let el = container;
  if (typeof el === 'string' && typeof document !== 'undefined') el = document.getElementById(el);
  if (!el || typeof el.appendChild !== 'function') {
    throw new Error('mount(container, context): 需要有效的 DOM 容器元素');
  }
  let ctx = resolveContext(context);
  let map = null;
  let popup = null;
  let destroyed = false;
  let loaded = false;
  const listeners = [];

  function showFatal(message) {
    if (typeof document === 'undefined') {
      el.innerHTML = message;
      return;
    }
    el.innerHTML = '';
    const box = document.createElement('div');
    box.setAttribute('role', 'alert');
    box.className = 'd10b-terrain-error';
    box.style.cssText = 'padding:16px;margin:12px;border:1px solid #b45309;background:#2b1a0c;color:#fde68a;border-radius:8px;font:14px/1.6 system-ui,sans-serif;';
    box.textContent = message;
    el.appendChild(box);
  }

  function fail(reason, err) {
    const msg = `地形模块初始化失败：${reason}${err ? `（${err.message || err}）` : ''}`;
    showFatal(msg);
    if (typeof console !== 'undefined') console.error('[D10B terrain]', reason, err || '');
    return { error: msg };
  }

  if (!ctx.maplibregl) {
    const res = fail('缺少 MapLibre GL JS。请在页面中先加载 maplibre-gl.js，或通过 context.maplibregl 注入。');
    return {
      map: null, error: res.error, ready: Promise.resolve({ ok: false, error: res.error }),
      update(next) { ctx = resolveContext(next); }, destroy() { destroyed = true; el.innerHTML = ''; },
    };
  }
  if (!ctx.sitesGeojson) {
    const res = fail('context.data.sitesGeojson 缺失');
    return {
      map: null, error: res.error, ready: Promise.resolve({ ok: false, error: res.error }),
      update(next) { ctx = resolveContext(next); }, destroy() { destroyed = true; el.innerHTML = ''; },
    };
  }
  if (!ctx.manifest) {
    const res = fail('context.resources.terrainManifest（地形 manifest）缺失');
    return {
      map: null, error: res.error, ready: Promise.resolve({ ok: false, error: res.error }),
      update(next) { ctx = resolveContext(next); }, destroy() { destroyed = true; el.innerHTML = ''; },
    };
  }

  const validation = validateSitesFeatureCollection(ctx.sitesGeojson);
  let aggregation;
  let style;
  try {
    aggregation = buildAggregationPoints(ctx.sitesGeojson);
    style = buildTerrainStyle({
      manifest: ctx.manifest,
      sitesGeojson: ctx.sitesGeojson,
      aggregation,
      baseUrl: ctx.baseUrl,
      exaggeration: ctx.options?.exaggeration ?? 1.25,
    });
  } catch (err) {
    const res = fail('资源校验未通过', err);
    return {
      map: null, error: res.error, ready: Promise.resolve({ ok: false, error: res.error }),
      update(next) { ctx = resolveContext(next); }, destroy() { destroyed = true; el.innerHTML = ''; },
    };
  }

  let readyResolve;
  const ready = new Promise((resolve) => { readyResolve = resolve; });

  const mgl = ctx.maplibregl;
  map = new mgl.Map({
    container: el,
    style,
    center: DEFAULT_CENTER,
    zoom: 13.15,
    pitch: 55,
    bearing: -18,
    maxPitch: 75,
    antialias: true,
    attributionControl: { compact: false },
  });

  function dispatch(type, payload = {}) {
    try {
      ctx.dispatch({ type, ...payload, origin: 'spatial-terrain-module', module: MODULE_ID });
    } catch (err) {
      if (typeof console !== 'undefined') console.warn('[D10B terrain] dispatch failed', err);
    }
  }

  function showPopup(feature, lngLat) {
    if (!feature) return;
    const p = feature.properties || {};
    const layerId = feature.layer && feature.layer.id;
    let html = '';
    if (layerId === 'aggregation-bubbles') {
      html = `<div style="min-width:210px;max-width:280px;font:12px/1.5 system-ui,sans-serif">
        <div style="font-weight:700;font-size:13px;margin-bottom:4px">${escapeHtml(p.site_names)}</div>
        <div>聚合站点：${escapeHtml(p.site_count)} 个（同参照坐标）</div>
        <div>关联中路石刻可制图记录：<b>${escapeHtml(p.record_count)}</b> 条</div>
        <div>可靠高程记录：${escapeHtml(p.reliable_count)} 条</div>
        <div>参考高程：${p.elevation_m == null ? '—' : `${escapeHtml(p.elevation_m)} m（EGM2008）`}</div>
        <div style="color:#666;margin-top:4px">坐标等级 ${escapeHtml(p.coord_grade)}；站点 ${escapeHtml(p.site_ids)}</div>
      </div>`;
    } else {
      html = `<div style="min-width:190px;max-width:260px;font:12px/1.5 system-ui,sans-serif">
        <div style="font-weight:700;font-size:13px;margin-bottom:4px">${escapeHtml(p.name)}（${escapeHtml(p.site_id)}）</div>
        <div>区域：${escapeHtml(p.zone)}；类型：${escapeHtml(p.site_type)}</div>
        <div>坐标质量：${escapeHtml(p.coord_quality)}（${escapeHtml(p.coord_grade)} 级）${p.proxy_point ? ' · 代理点' : ''}</div>
        <div>关联中路可制图记录：${escapeHtml(p.linked_central_mapped)} 条</div>
        <div>参考高程：${p.elevation_m == null ? '—' : `${escapeHtml(p.elevation_m)} m`}${p.reliable_for_elevation ? '' : '（不建议用于可靠高程统计）'}</div>
      </div>`;
    }
    if (popup) popup.remove();
    popup = new mgl.Popup({ offset: 12, closeButton: true, maxWidth: '300px' }).setLngLat(lngLat).setHTML(html).addTo(map);
  }

  function setSelection(siteId) {
    if (!loaded || !map || !map.getLayer('selected-site-halo')) return;
    const ids = [];
    if (siteId && aggregation) {
      for (const f of aggregation.features) {
        const p = f.properties;
        if (p.site_id === siteId || (p.site_ids || '').split('|').includes(siteId)) ids.push(p.site_id);
      }
    }
    const unique = Array.from(new Set(ids));
    map.setFilter('selected-site-halo', unique.length
      ? ['in', ['get', 'site_id'], ['literal', unique]]
      : ['==', ['get', 'site_id'], '__none__']);
  }

  map.on('load', () => {
    if (destroyed) return;
    loaded = true;
    map.setTerrain({ source: TERRAIN_SOURCE_ID, exaggeration: ctx.options?.exaggeration ?? 1.25 });
    map.addControl(new mgl.NavigationControl({ visualizePitch: true }), 'top-right');
    map.addControl(new mgl.ScaleControl({ unit: 'metric', maxWidth: 120 }), 'bottom-left');

    const onClick = (layerId) => (e) => {
      const feats = map.queryRenderedFeatures(e.point, { layers: [layerId] });
      if (!feats.length) return;
      const f = feats[0];
      showPopup(f, e.lngLat);
      const p = f.properties || {};
      if (layerId === 'aggregation-bubbles') {
        dispatch('SITE_SELECTED', {
          siteId: p.site_id,
          siteIds: String(p.site_ids || '').split('|').filter(Boolean),
          aggregatedSiteIds: String(p.site_ids || '').split('|').filter(Boolean),
          recordCount: Number(p.record_count || 0),
        });
        setSelection(p.site_id);
      } else {
        dispatch('SITE_SELECTED', { siteId: p.site_id, siteIds: [p.site_id] });
        setSelection(p.site_id);
      }
    };
    for (const layerId of ['aggregation-bubbles', 'site-dots']) {
      const fn = onClick(layerId);
      map.on('click', layerId, fn);
      listeners.push(() => map.off('click', layerId, fn));
      map.on('mouseenter', layerId, () => { map.getCanvas().style.cursor = 'pointer'; });
      map.on('mouseleave', layerId, () => { map.getCanvas().style.cursor = ''; });
    }
    setSelection(ctx.state?.selectedSiteId || ctx.state?.selectedSiteId === 0 ? ctx.state.selectedSiteId : null);
    readyResolve({
      ok: true,
      loaded: true,
      validation,
      siteCount: ctx.sitesGeojson.features.length,
      aggregationPoints: aggregation.features.length,
      style,
      terrainSource: style.sources[TERRAIN_SOURCE_ID],
    });
  });

  map.on('error', (e) => {
    if (typeof console !== 'undefined') console.error('[D10B terrain] map error', e && e.error ? e.error.message : e);
  });

  function update(nextContext = {}) {
    if (destroyed) return;
    const prevState = ctx.state || {};
    ctx = resolveContext({ ...ctx.raw, ...nextContext, state: nextContext.state || ctx.state, data: nextContext.data || ctx.raw.data, resources: nextContext.resources || ctx.raw.resources });
    const nextSiteId = ctx.state?.selectedSiteId ?? null;
    if (nextSiteId !== (prevState.selectedSiteId ?? null)) setSelection(nextSiteId);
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
    aggregation,
    validation,
    getSelection() { return ctx.state?.selectedSiteId ?? null; },
    getMap() { return map; },
  };
}

export default { mount, buildTerrainStyle, buildTerrainSource, buildAggregationPoints, validateSitesFeatureCollection, decodeTerrainRgb, encodeTerrainRgb, summarizeSites };
