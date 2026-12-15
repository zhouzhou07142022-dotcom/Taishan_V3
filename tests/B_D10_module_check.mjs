import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

import {
  MODULE_ID, MODULE_VERSION, CONTRACT_VERSION, STUDY_BOUNDS, TERRAIN_SOURCE_ID,
  decodeTerrainRgb, encodeTerrainRgb, decodeTerrainRgba,
  getTerrainResource, resolveTileUrlTemplate, buildTerrainSource,
  validateSitesFeatureCollection, buildAggregationPoints, summarizeSites,
  buildTerrainStyle, mount,
} from '../modules/spatial/terrain/index.js';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const PKG = path.resolve(HERE, '..');
const readJson = (rel) => JSON.parse(readFileSync(path.join(PKG, rel), 'utf8'));

const manifest = readJson('data/spatial/terrain/manifest.json');
const sites = readJson('data/spatial/sites.geojson');

function fakeContainer() {
  return { innerHTML: '', appendChild() {} };
}

test('T01 模块常量与契约版本', () => {
  assert.equal(MODULE_ID, 'd10b-terrain-module');
  assert.equal(MODULE_VERSION, '1.0.0-d10');
  assert.equal(CONTRACT_VERSION, '1.0.0-draft');
  assert.deepEqual(STUDY_BOUNDS, [117.06, 36.165, 117.16, 36.285]);
  assert.equal(TERRAIN_SOURCE_ID, 'd10bTerrain');
});

test('T02 terrain-RGB 编解码符合 Mapbox 公式', () => {
  for (const h of [0, 121.76, 153.4, 847.0, 1531.93, 2000.0]) {
    const [r, g, b] = encodeTerrainRgb(h);
    const decoded = decodeTerrainRgb(r, g, b);
    assert.ok(Math.abs(decoded - h) <= 0.051, `h=${h} decoded=${decoded}`);
  }
  // 官方公式：-10000 + (R*65536 + G*256 + B) * 0.1
  assert.equal(decodeTerrainRgb(1, 134, 160), -10000 + (1 * 65536 + 134 * 256 + 160) * 0.1);
  assert.equal(decodeTerrainRgba([1, 134, 160, 255]), decodeTerrainRgb(1, 134, 160));
  assert.equal(decodeTerrainRgb(0, 0, 0), -10000);
});

test('T03 地形 manifest 通过资源清单必填字段检查', () => {
  assert.equal(manifest.version, 'B_D10_terrain_v1.0');
  assert.ok(Array.isArray(manifest.resources) && manifest.resources.length >= 3);
  const res = getTerrainResource(manifest);
  assert.equal(res.resource_id, 'd10b-terrain-rgb-tiles-v1');
  assert.equal(res.resource_type, 'terrain_tiles');
  for (const k of ['bounds', 'crs', 'resolution', 'resolution_unit', 'vertical_datum', 'encoding', 'minzoom', 'maxzoom']) {
    assert.ok(res[k] !== undefined && res[k] !== null && res[k] !== '', `缺少 ${k}`);
  }
  assert.deepEqual(res.bounds, STUDY_BOUNDS);
  assert.equal(res.crs, 'EPSG:3857');
  assert.equal(res.vertical_datum, 'EGM2008');
  assert.equal(res.minzoom, 11);
  assert.equal(res.maxzoom, 14);
  assert.equal(res.resolution_unit, 'm');
  assert.match(res.sha256, /^[0-9a-f]{64}$/);
  assert.equal(res.bytes, manifest.files.total_bytes);
  const dem = manifest.resources.filter((r) => r.resource_type === 'dem');
  assert.equal(dem.length, 2);
  assert.deepEqual(dem.map((d) => d.crs).sort(), ['EPSG:32650', 'EPSG:4326']);
  for (const r of manifest.resources) {
    for (const k of ['resource_id', 'resource_type', 'version', 'relative_path', 'url', 'bytes', 'sha256', 'source', 'license', 'rights_status', 'credit', 'owner']) {
      assert.ok(k in r, `${r.resource_id} 缺少 ${k}`);
    }
    assert.equal(r.owner, 'B');
  }
  // 资源 id 唯一
  assert.equal(new Set(manifest.resources.map((r) => r.resource_id)).size, manifest.resources.length);
});

test('T04 getTerrainResource 对缺字段/缺数组抛错', () => {
  assert.throws(() => getTerrainResource({}), /resources/);
  assert.throws(() => getTerrainResource({ resources: [] }), /terrain_tiles/);
  const bad = JSON.parse(JSON.stringify(manifest));
  delete bad.resources.find((r) => r.resource_type === 'terrain_tiles').vertical_datum;
  assert.throws(() => getTerrainResource(bad), /vertical_datum/);
});

test('T05 瓦片 URL 模板拼接与 raster-dem 源', () => {
  const tpl = resolveTileUrlTemplate(manifest, 'https://example.test/app/');
  assert.equal(tpl, 'https://example.test/app/assets/terrain/web_terrain_rgb/{z}/{x}/{y}.png');
  assert.equal(resolveTileUrlTemplate(manifest, ''), 'assets/terrain/web_terrain_rgb/{z}/{x}/{y}.png');
  const src = buildTerrainSource(manifest, { baseUrl: 'https://example.test/app' });
  assert.equal(src.type, 'raster-dem');
  assert.deepEqual(src.tiles, ['https://example.test/app/assets/terrain/web_terrain_rgb/{z}/{x}/{y}.png']);
  assert.equal(src.tileSize, 256);
  assert.equal(src.encoding, 'mapbox');
  assert.equal(src.minzoom, 11);
  assert.equal(src.maxzoom, 14);
  assert.deepEqual(src.bounds, STUDY_BOUNDS);
  assert.match(src.attribution, /Copernicus/);
});

test('T06 站点 GeoJSON：111 点、[lon, lat] 顺序、全部在研究区内', () => {
  const v = validateSitesFeatureCollection(sites);
  assert.equal(v.ok, true, v.errors.join('; '));
  assert.equal(v.featureCount, 111);
  assert.equal(v.insideBounds, 111);
  assert.equal(v.coordinateOrder, '[longitude, latitude]');
  const [minLon, minLat, maxLon, maxLat] = v.bounds;
  assert.ok(minLon >= 117.06 && maxLon <= 117.16, 'longitude 范围');
  assert.ok(minLat >= 36.165 && maxLat <= 36.285, 'latitude 范围');
  assert.ok(minLon > 117 && maxLon < 118, 'lon 在 117.x');
  assert.ok(minLat > 36 && maxLat < 37, 'lat 在 36.x');
  assert.deepEqual(manifest.validation.coordinate_order_check.status, 'PASS');
});

test('T07 坐标写反/越界会被校验拦截', () => {
  const flipped = {
    type: 'FeatureCollection',
    features: [{
      type: 'Feature', id: 'X1',
      geometry: { type: 'Point', coordinates: [36.194706, 117.125082] },
      properties: { site_id: 'X1', name: '反转坐标' },
    }],
  };
  const v = validateSitesFeatureCollection(flipped);
  assert.equal(v.ok, false);
  assert.ok(v.errors.some((e) => e.includes('坐标顺序')));
  const outside = JSON.parse(JSON.stringify(sites));
  outside.features[0].geometry.coordinates = [116.5, 36.19];
  const v2 = validateSitesFeatureCollection(outside);
  assert.equal(v2.ok, false);
  assert.equal(v2.allInsideBounds, false);
  assert.equal(validateSitesFeatureCollection({ type: 'FeatureCollection' }).ok, false);
});

test('T08 聚合点：同参照坐标合并、计数按 source_id 去重求和守恒', () => {
  const agg = buildAggregationPoints(sites);
  assert.equal(agg.type, 'FeatureCollection');
  assert.equal(agg.metadata.source_feature_count, 111);
  const totalRecords = agg.features.reduce((a, f) => a + f.properties.record_count, 0);
  const totalMapped = agg.features.reduce((a, f) => a + f.properties.mapped_count, 0);
  const totalReliable = agg.features.reduce((a, f) => a + f.properties.reliable_count, 0);
  assert.equal(totalRecords, 890, '中路石刻主题可制图记录守恒');
  assert.equal(totalMapped, 891, '中路可制图记录守恒');
  assert.equal(totalReliable, 671, '中路石刻主题可靠高程记录守恒');
  assert.equal(agg.features.reduce((a, f) => a + f.properties.site_count, 0), 111, '站点不重不漏');
  const seen = new Set();
  for (const f of agg.features) {
    const p = f.properties;
    assert.equal(p.site_ids.split('|').length, p.site_count);
    for (const id of p.site_ids.split('|')) {
      assert.ok(!seen.has(id), `站点重复 ${id}`);
      seen.add(id);
    }
    assert.ok(f.geometry.coordinates[0] > 117 && f.geometry.coordinates[0] < 118);
    assert.ok(f.geometry.coordinates[1] > 36 && f.geometry.coordinates[1] < 37);
    assert.ok(p.record_count >= 0);
  }
  assert.equal(seen.size, 111);
  // 排序：记录数降序
  for (let i = 1; i < agg.features.length; i++) {
    assert.ok(agg.features[i - 1].properties.record_count >= agg.features[i].properties.record_count);
  }
  assert.ok(agg.features.some((f) => f.properties.site_count > 1), '应存在同坐标聚合多站点');
  assert.equal(agg.metadata.point_count, agg.features.length);
});

test('T09 汇总与 D10 质量报告一致', () => {
  const agg = buildAggregationPoints(sites);
  const sum = summarizeSites(sites, agg);
  const q = readJson('docs/B_D10_quality.json');
  assert.equal(sum.site_count, 111);
  assert.equal(sum.record_count, q.d10.central.derived.stone_mapped_records); // 890
  assert.equal(sum.mapped_record_count, q.d10.central.derived.mapped_records); // 891
  assert.equal(sum.reliable_elevation_record_count, q.d10.central.derived.stone_reliable_elevation_records); // 671
  assert.equal(sum.aggregation_point_count, agg.features.length);
  assert.ok(sum.elevation_min > 100 && sum.elevation_max > 1500 && sum.elevation_max < 1600);
  assert.equal(sum.reliable_site_count, 68);
});

test('T10 样式包含真实站点、聚合点与山体阴影层，不依赖在线 glyphs', () => {
  const style = buildTerrainStyle({ manifest, sitesGeojson: sites, baseUrl: 'https://example.test/app/' });
  assert.equal(style.version, 8);
  assert.equal(style.terrain.source, TERRAIN_SOURCE_ID);
  assert.ok(style.sources[TERRAIN_SOURCE_ID].type === 'raster-dem');
  assert.equal(style.sources.d10bSites.type, 'geojson');
  assert.equal(style.sources.d10bAggregation.type, 'geojson');
  const ids = style.layers.map((l) => l.id);
  for (const id of ['background', 'terrain-hillshade', 'site-dots', 'aggregation-bubbles', 'selected-site-halo']) {
    assert.ok(ids.includes(id), `缺少图层 ${id}`);
  }
  const hill = style.layers.find((l) => l.id === 'terrain-hillshade');
  assert.equal(hill.type, 'hillshade');
  assert.notEqual(hill.source, TERRAIN_SOURCE_ID, 'hillshade 应使用独立 raster-dem 源，避免与地形共用源的渲染告警');
  assert.equal(style.sources[hill.source].type, 'raster-dem');
  assert.ok(!style.layers.some((l) => l.type === 'symbol'), '不应包含需要 glyphs 的 symbol 层');
  assert.deepEqual(style.layers.find((l) => l.id === 'aggregation-bubbles').filter, ['>', ['get', 'record_count'], 0]);
});

test('T11 mount 缺少 MapLibre 时给出明确错误且可安全销毁', async () => {
  const el = fakeContainer();
  const c = mount(el, { data: { sitesGeojson: sites, terrainManifest: manifest } });
  assert.equal(c.map, null);
  assert.match(c.error, /MapLibre/);
  const r = await c.ready;
  assert.equal(r.ok, false);
  assert.match(el.innerHTML, /缺少 MapLibre/);
  c.update({ state: { selectedSiteId: 'S001' } });
  c.destroy();
  assert.equal(el.innerHTML, '');
});

test('T12 mount 缺数据或无效容器时报错', async () => {
  assert.throws(() => mount(null, {}), /有效的 DOM 容器/);
  const el = fakeContainer();
  const c1 = mount(el, { data: {}, maplibregl: {} });
  assert.match(c1.error, /sitesGeojson/);
  const c2 = mount(el, { data: { sitesGeojson: sites }, maplibregl: {} });
  assert.match(c2.error, /manifest/);
  await c1.ready; await c2.ready;
});

test('T13 地形 manifest 瓦片文件与校验和抽样核对', () => {
  const tiles = manifest.tiles || [];
  assert.equal(tiles.length, 81);
  assert.deepEqual(Object.fromEntries(Object.entries(manifest.zoom_summary).map(([k, v]) => [k, v.tile_count])), { 11: 4, 12: 9, 13: 20, 14: 48 });
  assert.equal(tiles.reduce((a, t) => a + t.bytes, 0), manifest.files.total_bytes);
  assert.ok(tiles.every((t) => t.valid_pixels > 0));
  assert.equal(manifest.validation.site_fit.sites_tested, 111);
  assert.equal(manifest.validation.site_fit.sites_invalid_or_missing, 0);
  assert.ok(manifest.validation.site_fit.max_abs_diff_m <= 2.0);
});
