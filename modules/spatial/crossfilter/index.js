/**
 * D13-B 空间交叉筛选与联动接口（modules/spatial/crossfilter/index.js）
 *
 * 职责：以 data/spatial/crossfilter/spatial_model.json（source_id 主键的派生交叉索引）为基础，
 * 提供与 C 端共享状态一致的纯函数：范围/筛选匹配、空间计数（整条记录 / 地图展示集 / 可靠高程子集）、
 * 聚合热点与定位可靠性点更新数据（不修改静态图层文件）、选中对象派生（与 2D/3D 视角无关）。
 *
 * 约定：
 * - 不持有全局状态，不修改入参；筛选计算只依赖 datasetScope + filters，与 viewMode 无关。
 * - 未可靠高程记录（reliable_elevation=false 或 elevation_m 非有限值）绝不进入可靠高程统计；
 *   启用 elevationRange 时这类记录不满足条件并单独计数 excluded_no_reliable_elevation。
 * - 仅 review_status=approved 的主题标签进入模型（D14 RC2：1047 条 / 772 个目录；pending 98 条与 rejected 2 条不参与，见 theme_status）。
 */

export const CROSSFILTER_ID = 'd13b-spatial-crossfilter';
export const CROSSFILTER_VERSION = '1.0.0-d13';
export const CONTRACT_VERSION = '1.0.0-draft';
export const SPATIAL_MODEL_VERSION = 'B_D13_spatial_model_v1.1';

export const DATASET_SCOPES = Object.freeze({
  FULL: 'full',
  CENTRAL: 'central',
  EXTANT_CANDIDATES: 'extant_candidates',
});
export const DEFAULT_SCOPE = DATASET_SCOPES.CENTRAL;

export const FILTER_KEYS = Object.freeze([
  'search', 'periods', 'yearRange', 'scripts', 'objectTypes', 'contentTypes',
  'regions', 'themes', 'coordGrades', 'elevationRange',
]);

export const EMPTY_FILTERS = Object.freeze({
  search: '',
  periods: [],
  yearRange: null,
  scripts: [],
  objectTypes: [],
  contentTypes: [],
  regions: [],
  themes: [],
  coordGrades: [],
  elevationRange: null,
});

/* 热点展示分级阈值（与 B06 静态图层一致；筛选后按同一阈值对当前计数重算等级） */
export const HOTSPOT_CLASS_THRESHOLDS = Object.freeze([
  { min: 60, class: 5 },
  { min: 35, class: 4 },
  { min: 20, class: 3 },
  { min: 10, class: 2 },
]);

/* 分期播放/展示顺序（与 A 端 timeline 一致，仅用于筛选选项排序） */
export const PERIOD_ORDER = Object.freeze([
  '秦', '汉', '晋', '南北朝', '隋', '唐', '五代十国', '宋', '金', '元', '明', '清', '民国', '中华人民共和国',
  '近现代（细分未详）', '跨期（待核）', '未详',
]);

export const RELIABILITY_LABELS = Object.freeze({
  B_solid: 'B 级 · 实心圆（可靠定位点）',
  C_hollow: 'C 级 · 空心圆（近似/示意定位点）',
});

/* ------------------------------------------------------------------ */
/* 1. 规范化与基础判定                                                 */
/* ------------------------------------------------------------------ */

export function normalizeSearch(value) {
  return String(value ?? '').normalize('NFKC').trim().toLowerCase();
}

function toFinite(v) {
  if (v === null || v === undefined || v === '') return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}

export function normalizeRange(value) {
  if (!Array.isArray(value) || value.length !== 2) return null;
  const a = toFinite(value[0]);
  const b = toFinite(value[1]);
  if (a === null || b === null) return null;
  return a <= b ? [a, b] : [b, a];
}

function normalizeStringArray(value) {
  if (!Array.isArray(value)) return [];
  const out = [];
  const seen = new Set();
  for (const item of value) {
    if (typeof item !== 'string' || item === '') continue;
    if (seen.has(item)) continue;
    seen.add(item);
    out.push(item);
  }
  return out;
}

export function normalizeFilters(input) {
  const f = input && typeof input === 'object' && !Array.isArray(input) ? input : {};
  return {
    search: typeof f.search === 'string' ? f.search : '',
    periods: normalizeStringArray(f.periods !== undefined ? f.periods : f.dynasties),
    yearRange: normalizeRange(f.yearRange),
    scripts: normalizeStringArray(f.scripts),
    objectTypes: normalizeStringArray(f.objectTypes),
    contentTypes: normalizeStringArray(f.contentTypes),
    regions: normalizeStringArray(f.regions),
    themes: normalizeStringArray(f.themes),
    coordGrades: normalizeStringArray(f.coordGrades),
    elevationRange: normalizeRange(f.elevationRange),
  };
}

export function isFilterActive(filters) {
  const f = filters && filters.filters ? normalizeFilters(filters.filters) : normalizeFilters(filters);
  return Boolean(
    normalizeSearch(f.search)
    || f.periods.length || f.yearRange
    || f.scripts.length || f.objectTypes.length || f.contentTypes.length
    || f.regions.length || f.themes.length || f.coordGrades.length
    || f.elevationRange
  );
}

/**
 * 把 C 共享状态规范化为本模块使用的快照（只读，不修改入参）。
 * selectedHotspotId 为图层模块选择桥接字段（共享状态契约本身不含此字段）。
 */
export function normalizeSpatialState(input = {}) {
  const s = input && typeof input === 'object' ? input : {};
  const scope = Object.values(DATASET_SCOPES).includes(s.datasetScope) ? s.datasetScope : DEFAULT_SCOPE;
  const str = (v) => (typeof v === 'string' && v !== '' ? v : null);
  const filters = normalizeFilters(s.filters || {});
  return {
    datasetScope: scope,
    viewMode: s.viewMode === '3d' ? '3d' : '2d',
    filters,
    filterActive: isFilterActive(filters),
    selectedSourceId: str(s.selectedSourceId),
    selectedInscriptionId: str(s.selectedInscriptionId),
    selectedSiteId: str(s.selectedSiteId),
    selectedHotspotId: str(s.selectedHotspotId),
  };
}

export const normalizeSharedState = normalizeSpatialState;

export function inScope(record, scope = DEFAULT_SCOPE) {
  if (!record) return false;
  if (scope === DATASET_SCOPES.FULL) return true;
  if (scope === DATASET_SCOPES.CENTRAL) return record.central_route_status === 'included';
  if (scope === DATASET_SCOPES.EXTANT_CANDIDATES) {
    return record.central_route_status === 'included' && record.extant_original_candidate === true;
  }
  return false;
}

/* 地图展示集：石质可制图 + 站点参照坐标有效（非石质对象、无坐标记录不进入地图展示） */
export function isDisplayRecord(record) {
  return Boolean(
    record
    && record.stone_map_eligible === true
    && record.coord_available === true
    && Number.isFinite(record.site_lon)
    && Number.isFinite(record.site_lat)
  );
}

/* 可靠高程分析子集：展示集内且站点 reliable_for_elevation 与 elevation_m 均有效 */
export function isReliableElevationRecord(record) {
  return Boolean(
    isDisplayRecord(record)
    && record.reliable_for_elevation === true
    && record.reliable_elevation === true
    && Number.isFinite(record.elevation_m)
  );
}

export function hotspotClassForCount(count) {
  const n = Number(count);
  if (!Number.isFinite(n) || n <= 0) return 0;
  for (const t of HOTSPOT_CLASS_THRESHOLDS) if (n >= t.min) return t.class;
  return 1;
}

export function recordSearchKey(record) {
  if (!record) return '';
  return normalizeSearch([record.source_id, record.inscription_id, record.name].filter(Boolean).join('\u0001'));
}

/* ------------------------------------------------------------------ */
/* 2. 筛选匹配（与 C dataContext / A matchesTime 对齐）                 */
/* ------------------------------------------------------------------ */

function matchesNormalizedFilters(record, f) {
  if (!record) return false;
  const q = f.searchKey !== undefined ? f.searchKey : normalizeSearch(f.search);
  if (q && !recordSearchKey(record).includes(q)) return false;

  if (f.periods.length) {
    const ps = Array.isArray(record.period_filter_periods) ? record.period_filter_periods : [];
    if (!ps.some((p) => f.periods.includes(p))) return false;
  }
  if (f.yearRange) {
    if (!record.period_mapped) return false; // 未映射记录不落入年份区间（A matchesTime 语义）
    const [a, b] = f.yearRange;
    const years = Array.isArray(record.timeline_years) ? record.timeline_years : [];
    let ok = years.some((y) => Number.isFinite(y) && y >= a && y <= b);
    if (!ok && Array.isArray(record.timeline_range) && record.timeline_range.length === 2) {
      const r0 = Number(record.timeline_range[0]);
      const r1 = Number(record.timeline_range[1]);
      ok = Number.isFinite(r0) && Number.isFinite(r1) && r0 <= b && r1 >= a;
    }
    if (!ok) return false;
  }
  if (f.scripts.length && !f.scripts.includes(record.script)) return false;
  if (f.objectTypes.length && !f.objectTypes.includes(record.object_type)) return false;
  if (f.contentTypes.length && !f.contentTypes.includes(record.content_type)) return false;
  if (f.regions.length && !f.regions.includes(record.study_region)) return false;
  if (f.themes.length) {
    const tags = Array.isArray(record.theme_ids) ? record.theme_ids : [];
    if (!tags.some((t) => f.themes.includes(t))) return false;
  }
  if (f.coordGrades.length && !f.coordGrades.includes(record.coord_grade)) return false;
  if (f.elevationRange) {
    if (!isReliableElevationRecord(record)) return false;
    const [a, b] = f.elevationRange;
    if (!(record.elevation_m >= a && record.elevation_m <= b)) return false;
  }
  return true;
}

/**
 * 记录级筛选判定（不含范围判定；范围见 inScope / filterSpatialRecords）。
 * filters 可传 filters 对象或含 filters 字段的共享状态（也兼容旧别名 dynasties）。
 */
export function matchesSpatialFilters(record, filters = {}) {
  const raw = filters && typeof filters === 'object' && filters.filters ? filters.filters : filters;
  const f = normalizeFilters(raw);
  f.searchKey = normalizeSearch(f.search);
  return matchesNormalizedFilters(record, f);
}

export function filterSpatialRecords(model, sharedState = {}) {
  const state = sharedState && sharedState.datasetScope ? normalizeSpatialState(sharedState) : normalizeSpatialState(sharedState);
  const f = { ...state.filters, searchKey: normalizeSearch(state.filters.search) };
  const out = [];
  for (const r of model.records || []) {
    if (!inScope(r, state.datasetScope)) continue;
    if (!matchesNormalizedFilters(r, f)) continue;
    out.push(r);
  }
  return out;
}

/* ------------------------------------------------------------------ */
/* 3. 计数                                                             */
/* ------------------------------------------------------------------ */

const CLASS_KEYS = [1, 2, 3, 4, 5];

function emptyClassCounts() {
  return { 1: 0, 2: 0, 3: 0, 4: 0, 5: 0 };
}

export function computeSpatialCounts(model, sharedState = {}, options = {}) {
  if (!model || !Array.isArray(model.records)) throw new Error('computeSpatialCounts 需要 spatial model');
  const state = normalizeSpatialState(sharedState);
  const scope = state.datasetScope;
  const f = { ...state.filters, searchKey: normalizeSearch(state.filters.search) };
  const fNoElev = f.elevationRange ? { ...f, elevationRange: null } : null;
  const records = model.records;

  let scopeRecords = 0;
  let scopeDisplay = 0;
  let scopeReliable = 0;
  let matchedRecords = 0;
  let displayRecords = 0;
  let reliableRecords = 0;
  let excludedNoReliableElevation = 0;
  let excludedOutOfElevationRange = 0;

  const siteCount = new Map();
  const siteReliable = new Map();
  const hotspotStat = new Map(); // id -> { count, reliable, inscriptions:Set, noInscription }

  for (const r of records) {
    if (!inScope(r, scope)) continue;
    scopeRecords += 1;
    const display = isDisplayRecord(r);
    const reliable = isReliableElevationRecord(r);
    if (display) scopeDisplay += 1;
    if (reliable) scopeReliable += 1;

    if (fNoElev) {
      // 统计被 elevationRange 排除的两类记录：无可靠高程 / 有可靠高程但超出区间
      if (matchesNormalizedFilters(r, fNoElev) && display) {
        if (!reliable) excludedNoReliableElevation += 1;
        else if (!matchesNormalizedFilters(r, f)) excludedOutOfElevationRange += 1;
      }
    }
    if (!matchesNormalizedFilters(r, f)) continue;

    matchedRecords += 1;
    if (!display) continue;
    displayRecords += 1;
    if (r.site_id) siteCount.set(r.site_id, (siteCount.get(r.site_id) || 0) + 1);
    if (r.hotspot_id) {
      let stat = hotspotStat.get(r.hotspot_id);
      if (!stat) {
        stat = { count: 0, reliable: 0, inscriptions: new Set(), noInscription: 0 };
        hotspotStat.set(r.hotspot_id, stat);
      }
      stat.count += 1;
      const iid = r.inscription_id == null ? '' : String(r.inscription_id);
      if (iid) stat.inscriptions.add(iid); else stat.noInscription += 1;
    }
    if (reliable) {
      reliableRecords += 1;
      if (r.site_id) siteReliable.set(r.site_id, (siteReliable.get(r.site_id) || 0) + 1);
      if (r.hotspot_id) {
        const stat = hotspotStat.get(r.hotspot_id);
        if (stat) stat.reliable += 1;
      }
    }
  }

  // 聚合热点：46 组全部列出，count 为当前范围+筛选下地图展示记录数
  const hotspotGroups = (model.hotspot_groups || []).map((g) => {
    const stat = hotspotStat.get(g.hotspot_id) || null;
    const count = stat ? stat.count : 0;
    const reliableCount = stat ? stat.reliable : 0;
    return {
      hotspot_id: g.hotspot_id,
      rank: g.rank,
      primary_site_id: g.primary_site_id,
      primary_site_name: g.primary_site_name,
      lon: g.lon,
      lat: g.lat,
      site_ids: Array.isArray(g.site_ids) ? [...g.site_ids] : [],
      static_count: Number(g.static_stone_mapped_records) || 0,
      static_class: Number(g.class) || 0,
      static_reliable_elevation_count: Number(g.static_reliable_elevation_records) || 0,
      count,
      class: hotspotClassForCount(count),
      reliable_elevation_count: reliableCount,
      unique_objects: stat ? stat.inscriptions.size + stat.noInscription : 0,
      unique_inscriptions: stat ? stat.inscriptions.size : 0,
      records_without_inscription_id: stat ? stat.noInscription : 0,
      delta_vs_static: count - (Number(g.static_stone_mapped_records) || 0),
    };
  }).sort((a, b) => (b.count - a.count) || (a.rank || 0) - (b.rank || 0) || a.hotspot_id.localeCompare(b.hotspot_id));

  const classCounts = emptyClassCounts();
  let hotspotActive = 0;
  let hotspotTotal = 0;
  for (const g of hotspotGroups) {
    if (g.count > 0) {
      hotspotActive += 1;
      classCounts[g.class] += 1;
    }
    hotspotTotal += g.count;
  }

  // 站点明细（仅当前范围+筛选下地图展示记录数 > 0 的站点）
  const siteMeta = new Map((model.sites || []).map((s) => [s.site_id, s]));
  const sitesBreakdown = Array.from(siteCount.entries()).map(([siteId, count]) => {
    const meta = siteMeta.get(siteId) || {};
    return {
      site_id: siteId,
      name: meta.name || siteId,
      count,
      reliable_elevation_count: siteReliable.get(siteId) || 0,
      hotspot_id: meta.hotspot_id || null,
      reliability_class: meta.reliability_class || null,
      coord_grade: meta.coord_grade || null,
      lon: meta.lon ?? null,
      lat: meta.lat ?? null,
    };
  }).sort((a, b) => (b.count - a.count) || a.site_id.localeCompare(b.site_id));

  // 定位可靠性点（111 个已落图站点；B_solid 68 / C_hollow 43）
  const relPoints = { total: 0, with_matches: 0, zero_match: 0, b_solid: { total: 0, with_matches: 0 }, c_hollow: { total: 0, with_matches: 0 } };
  for (const s of model.sites || []) {
    if (!s.reliability_class) continue;
    relPoints.total += 1;
    const has = (siteCount.get(s.site_id) || 0) > 0;
    if (has) relPoints.with_matches += 1; else relPoints.zero_match += 1;
    const bucket = s.reliability_class === 'B_solid' ? relPoints.b_solid : (s.reliability_class === 'C_hollow' ? relPoints.c_hollow : null);
    if (bucket) {
      bucket.total += 1;
      if (has) bucket.with_matches += 1;
    }
  }
  const unlocatedSites = (model.sites || []).filter((s) => !s.reliability_class && !s.plotted).length;
  relPoints.unlocated_sites = unlocatedSites;

  const counts = {
    version: CROSSFILTER_VERSION,
    scope,
    view_mode: state.viewMode,
    filter_active: state.filterActive,
    filters: {
      search: state.filters.search,
      periods: [...state.filters.periods],
      yearRange: state.filters.yearRange ? [...state.filters.yearRange] : null,
      scripts: [...state.filters.scripts],
      objectTypes: [...state.filters.objectTypes],
      contentTypes: [...state.filters.contentTypes],
      regions: [...state.filters.regions],
      themes: [...state.filters.themes],
      coordGrades: [...state.filters.coordGrades],
      elevationRange: state.filters.elevationRange ? [...state.filters.elevationRange] : null,
    },
    scope_counts: {
      records: scopeRecords,
      display_records: scopeDisplay,
      reliable_elevation_records: scopeReliable,
    },
    matched_records: matchedRecords,
    display_records: displayRecords,
    reliable_elevation_records: reliableRecords,
    unreliable_elevation_records: displayRecords - reliableRecords,
    excluded_not_display: matchedRecords - displayRecords,
    excluded_no_reliable_elevation: excludedNoReliableElevation,
    excluded_out_of_elevation_range: excludedOutOfElevationRange,
    sites: sitesBreakdown.length,
    hotspot_groups_active: hotspotActive,
    hotspot_groups_total: hotspotGroups.length,
    hotspot_total_records: hotspotTotal,
    hotspot_class_counts: classCounts,
    hotspot_groups: hotspotGroups,
    reliability_points: relPoints,
    sites_breakdown: sitesBreakdown,
  };
  if (options.compact) {
    return {
      version: counts.version, scope, view_mode: state.viewMode, filter_active: counts.filter_active,
      scope_counts: counts.scope_counts, matched_records: matchedRecords, display_records: displayRecords,
      reliable_elevation_records: reliableRecords,
      unreliable_elevation_records: counts.unreliable_elevation_records,
      excluded_not_display: counts.excluded_not_display,
      excluded_no_reliable_elevation: counts.excluded_no_reliable_elevation,
      excluded_out_of_elevation_range: counts.excluded_out_of_elevation_range,
      sites: counts.sites, hotspot_groups_active: counts.hotspot_groups_active,
      hotspot_groups_total: counts.hotspot_groups_total, hotspot_total_records: counts.hotspot_total_records,
      hotspot_class_counts: counts.hotspot_class_counts, reliability_points: counts.reliability_points,
    };
  }
  return counts;
}

/* ------------------------------------------------------------------ */
/* 4. 图层数据派生（热点 / 定位可靠性）                                 */
/* ------------------------------------------------------------------ */

function cloneJson(v) {
  return v == null ? v : JSON.parse(JSON.stringify(v));
}

/**
 * 把筛选/范围结果写回热点与可靠性 GeoJSON 属性（返回新对象，不修改 baseData）。
 * - 热点：46 组全部保留；用当前计数重写 stone_mapped_records / class / reliable_elevation_records / unique_*，
 *   原始静态值保存在 static_* 字段；半径与颜色表达式直接使用新计数。
 * - 可靠性：111 点全部保留，符号/等级/坐标不变；写入 matched_records 与 filtered_zero（仅筛选启用时标记）。
 */
export function buildFilteredLayerData(model, baseData = {}, sharedState = {}, options = {}) {
  if (!model) {
    return { hotspots: baseData.hotspots || null, reliability: baseData.reliability || null, filter_active: false, summary: null };
  }
  const state = normalizeSpatialState(sharedState);
  const counts = options.counts || computeSpatialCounts(model, state);
  const filterActive = counts.filter_active;
  const groupById = new Map(counts.hotspot_groups.map((g) => [g.hotspot_id, g]));
  const siteById = new Map(counts.sites_breakdown.map((s) => [s.site_id, s]));

  const baseHotspots = baseData.hotspots;
  let hotspots = baseHotspots || null;
  if (baseHotspots && Array.isArray(baseHotspots.features)) {
    hotspots = {
      ...baseHotspots,
      features: baseHotspots.features.map((f) => {
        const p = f.properties || {};
        const g = groupById.get(p.hotspot_id) || null;
        const count = g ? g.count : 0;
        const klass = g ? g.class : 0;
        const rel = g ? g.reliable_elevation_count : 0;
        return {
          ...f,
          properties: {
            ...p,
            static_class: p.class,
            static_stone_mapped_records: p.stone_mapped_records,
            static_reliable_elevation_records: p.reliable_elevation_records,
            static_unique_objects: p.unique_objects,
            static_unique_inscriptions: p.unique_inscriptions,
            static_records_without_inscription_id: p.records_without_inscription_id,
            class: klass,
            stone_mapped_records: count,
            reliable_elevation_records: rel,
            unique_objects: g ? g.unique_objects : 0,
            unique_inscriptions: g ? g.unique_inscriptions : 0,
            records_without_inscription_id: g ? g.records_without_inscription_id : 0,
            filtered_records: count,
            filtered_class: klass,
            filtered_reliable_elevation_records: rel,
            filter_active: filterActive,
            filtered_zero: count === 0,
          },
        };
      }),
    };
  }

  const baseReliability = baseData.reliability;
  let reliability = baseReliability || null;
  if (baseReliability && Array.isArray(baseReliability.features)) {
    reliability = {
      ...baseReliability,
      features: baseReliability.features.map((f) => {
        const p = f.properties || {};
        const s = siteById.get(p.site_id) || null;
        const count = s ? s.count : 0;
        const rel = s ? s.reliable_elevation_count : 0;
        return {
          ...f,
          properties: {
            ...p,
            static_linked_central_stone_mapped: Number(p.linked_central_stone_mapped) || 0,
            linked_central_stone_mapped: count,
            matched_records: count,
            matched_reliable_elevation_records: rel,
            filter_active: filterActive,
            filtered_zero: filterActive && count === 0,
          },
        };
      }),
    };
  }

  const summary = {
    filter_active: filterActive,
    scope: counts.scope,
    hotspots_total: counts.hotspot_groups_total,
    hotspots_with_records: counts.hotspot_groups_active,
    hotspot_total_records: counts.hotspot_total_records,
    reliability_points_total: counts.reliability_points.total,
    reliability_points_with_matches: counts.reliability_points.with_matches,
    reliability_points_zero_match: counts.reliability_points.zero_match,
  };
  return { hotspots, reliability, filter_active: filterActive, summary };
}

/* ------------------------------------------------------------------ */
/* 5. 选中派生（与视角无关）                                            */
/* ------------------------------------------------------------------ */

export function deriveSelection(model, sharedState = {}, options = {}) {
  const state = normalizeSpatialState(sharedState);
  const counts = options.counts || computeSpatialCounts(model, state);
  const groupById = new Map(counts.hotspot_groups.map((g) => [g.hotspot_id, g]));
  const siteMatchById = new Map(counts.sites_breakdown.map((s) => [s.site_id, s]));
  const siteMetaById = new Map((model.sites || []).map((s) => [s.site_id, s]));
  const recordById = new Map((model.records || []).map((r) => [r.source_id, r]));

  let record = null;
  let sourceKind = 'none';
  let siteId = state.selectedSiteId;
  if (state.selectedSourceId) {
    record = recordById.get(state.selectedSourceId) || null;
    if (record) {
      sourceKind = 'source';
      siteId = record.site_id || siteId;
    } else {
      sourceKind = 'source_unknown';
    }
  } else if (state.selectedHotspotId) {
    sourceKind = 'hotspot';
  } else if (state.selectedSiteId) {
    sourceKind = 'site';
  }

  const site = siteId ? siteMetaById.get(siteId) || null : null;
  if (sourceKind === 'hotspot' && !siteId) {
    const g = groupById.get(state.selectedHotspotId);
    if (g && g.primary_site_id) siteId = g.primary_site_id;
  }
  const siteResolved = siteId ? siteMetaById.get(siteId) || null : null;
  const hotspotId = state.selectedHotspotId
    || (record && record.hotspot_id)
    || (siteResolved && siteResolved.hotspot_id)
    || null;
  const hotspotSource = state.selectedHotspotId ? 'explicit'
    : (record && record.hotspot_id ? 'record' : (siteResolved && siteResolved.hotspot_id ? 'site' : 'none'));
  const group = hotspotId ? groupById.get(hotspotId) || null : null;

  let matchesScope = null;
  let matchesFilters = null;
  let displayed = null;
  if (record) {
    matchesScope = inScope(record, state.datasetScope);
    matchesFilters = matchesScope ? matchesSpatialFilters(record, state.filters) : false;
    displayed = Boolean(matchesFilters && isDisplayRecord(record));
  } else if (siteResolved) {
    const sm = siteMatchById.get(siteResolved.site_id);
    displayed = Boolean(sm && sm.count > 0);
  }

  let coordinates = null;
  if (siteResolved && Number.isFinite(siteResolved.lon) && Number.isFinite(siteResolved.lat)) {
    coordinates = { lon: siteResolved.lon, lat: siteResolved.lat, source: 'site_reference' };
  } else if (record && Number.isFinite(record.site_lon) && Number.isFinite(record.site_lat)) {
    coordinates = { lon: record.site_lon, lat: record.site_lat, source: 'site_reference' };
  }

  const siteMatched = siteId
    ? (siteMatchById.get(siteId)
      ? { site_id: siteId, count: siteMatchById.get(siteId).count, reliable_elevation_count: siteMatchById.get(siteId).reliable_elevation_count }
      : { site_id: siteId, count: 0, reliable_elevation_count: 0 })
    : null;

  return {
    version: CROSSFILTER_VERSION,
    scope: state.datasetScope,
    view_mode: state.viewMode,
    source: sourceKind,
    valid_source: record ? true : (state.selectedSourceId ? false : null),
    selected: {
      source_id: record ? record.source_id : (state.selectedSourceId || null),
      inscription_id: record ? record.inscription_id : state.selectedInscriptionId,
      site_id: siteId || null,
      hotspot_id: hotspotId || null,
    },
    matches_scope: matchesScope,
    matches_filters: matchesFilters,
    displayed,
    record: record ? {
      source_id: record.source_id,
      inscription_id: record.inscription_id,
      name: record.name,
      dynasty: record.dynasty,
      primary_period: record.primary_period,
      object_type: record.object_type,
      script: record.script,
      content_type: record.content_type,
      study_region: record.study_region,
      coord_grade: record.coord_grade,
      coord_available: record.coord_available,
      coord_quality: record.coord_quality,
      coord_accuracy_m: record.coord_accuracy_m,
      proxy_point: record.proxy_point,
      stone_map_eligible: record.stone_map_eligible,
      site_id: record.site_id,
      site_name: record.site_name,
      hotspot_id: record.hotspot_id,
      elevation_m: record.elevation_m,
      reliable_elevation: record.reliable_elevation,
      reliability_class: record.reliability_class,
    } : null,
    site: siteResolved ? {
      site_id: siteResolved.site_id,
      name: siteResolved.name,
      lon: siteResolved.lon,
      lat: siteResolved.lat,
      zone: siteResolved.zone,
      coord_grade: siteResolved.coord_grade,
      coord_quality: siteResolved.coord_quality,
      coord_accuracy_m: siteResolved.coord_accuracy_m,
      proxy_point: siteResolved.proxy_point,
      reliability_class: siteResolved.reliability_class,
      symbol: siteResolved.symbol,
      plotted: siteResolved.plotted,
      hotspot_id: siteResolved.hotspot_id,
      elevation_m: siteResolved.elevation_m,
      reliable_for_elevation: siteResolved.reliable_for_elevation,
    } : null,
    coordinates,
    reliability: siteResolved && siteResolved.reliability_class ? {
      reliability_class: siteResolved.reliability_class,
      symbol: siteResolved.symbol,
      coord_grade: siteResolved.coord_grade,
      label: RELIABILITY_LABELS[siteResolved.reliability_class] || siteResolved.reliability_class,
      coord_quality: siteResolved.coord_quality,
      coord_accuracy_m: siteResolved.coord_accuracy_m,
      proxy_point: siteResolved.proxy_point,
    } : null,
    hotspot: group ? {
      hotspot_id: group.hotspot_id,
      source: hotspotSource,
      count: group.count,
      class: group.class,
      reliable_elevation_count: group.reliable_elevation_count,
      static_count: group.static_count,
      static_class: group.static_class,
      primary_site_id: group.primary_site_id,
      primary_site_name: group.primary_site_name,
      site_ids: [...(group.site_ids || [])],
    } : null,
    site_matched: siteMatched,
  };
}

/* ------------------------------------------------------------------ */
/* 6. 模型校验、加载与筛选选项                                          */
/* ------------------------------------------------------------------ */

export function validateSpatialModel(model) {
  const errors = [];
  if (!model || typeof model !== 'object') return { ok: false, errors: ['模型不是对象'], recordCount: 0, siteCount: 0, hotspotCount: 0 };
  if (typeof model.version !== 'string' || !model.version) errors.push('缺少 version');
  if (!Array.isArray(model.records)) errors.push('缺少 records 数组');
  if (!Array.isArray(model.sites)) errors.push('缺少 sites 数组');
  if (!Array.isArray(model.hotspot_groups)) errors.push('缺少 hotspot_groups 数组');
  const records = Array.isArray(model.records) ? model.records : [];
  const sites = Array.isArray(model.sites) ? model.sites : [];
  const groups = Array.isArray(model.hotspot_groups) ? model.hotspot_groups : [];
  const seenSource = new Set();
  const seenSite = new Set();
  const seenHotspot = new Set();
  const requiredRecord = ['source_id', 'central_route_status', 'stone_map_eligible', 'reliable_elevation', 'period_filter_periods'];
  for (const r of records) {
    if (!r || typeof r.source_id !== 'string' || !r.source_id) { errors.push('record 缺少 source_id'); continue; }
    if (seenSource.has(r.source_id)) errors.push(`source_id 重复: ${r.source_id}`);
    seenSource.add(r.source_id);
    for (const k of requiredRecord) if (r[k] === undefined) { errors.push(`record ${r.source_id} 缺少 ${k}`); break; }
    if (r.reliable_elevation === true && !(Number.isFinite(r.elevation_m) && r.reliable_for_elevation === true)) {
      errors.push(`record ${r.source_id} 可靠高程标记缺少高程/站点可靠标记`);
    }
  }
  for (const s of sites) {
    if (!s || typeof s.site_id !== 'string' || !s.site_id) { errors.push('site 缺少 site_id'); continue; }
    if (seenSite.has(s.site_id)) errors.push(`site_id 重复: ${s.site_id}`);
    seenSite.add(s.site_id);
  }
  for (const g of groups) {
    if (!g || typeof g.hotspot_id !== 'string' || !g.hotspot_id) { errors.push('hotspot_group 缺少 hotspot_id'); continue; }
    if (seenHotspot.has(g.hotspot_id)) errors.push(`hotspot_id 重复: ${g.hotspot_id}`);
    seenHotspot.add(g.hotspot_id);
    const n = Number(g.static_stone_mapped_records);
    if (!Number.isFinite(n) || n <= 0) errors.push(`hotspot ${g.hotspot_id} static_count 无效`);
    if (hotspotClassForCount(n) !== Number(g.class)) errors.push(`hotspot ${g.hotspot_id} static class 与计数不一致`);
  }
  if (model.summary && Number(model.summary.reliable_elevation_mismatch || 0) !== 0) {
    errors.push(`模型 summary.reliable_elevation_mismatch=${model.summary.reliable_elevation_mismatch}`);
  }
  return {
    ok: errors.length === 0,
    errors,
    recordCount: records.length,
    siteCount: sites.length,
    hotspotCount: groups.length,
    version: model.version || null,
    themeApproved: model.theme_status ? Number(model.theme_status.approved_count) : null,
    themePending: model.theme_status ? Number(model.theme_status.pending_count) : null,
  };
}

export async function loadSpatialModel(options = {}) {
  const fetchImpl = options.fetchImpl || (typeof fetch !== 'undefined' ? fetch.bind(globalThis) : null);
  if (!fetchImpl) throw new Error('当前环境没有 fetch，无法加载 spatial_model.json');
  const rel = options.relativePath || 'data/spatial/crossfilter/spatial_model.json';
  let url = options.url;
  if (!url) {
    const base = String(options.baseUrl || '').replace(/\/+$/, '');
    url = base ? `${base}/${rel.replace(/^\/+/, '')}` : rel;
  }
  const resp = await fetchImpl(url);
  if (!resp.ok) throw new Error(`spatial_model 加载失败 HTTP ${resp.status}: ${url}`);
  const model = await resp.json();
  const v = validateSpatialModel(model);
  if (!v.ok) throw new Error(`spatial_model 校验未通过: ${v.errors.slice(0, 3).join('; ')}`);
  return model;
}

export function getFilterOptions(model, scope = DEFAULT_SCOPE) {
  const sc = Object.values(DATASET_SCOPES).includes(scope) ? scope : DEFAULT_SCOPE;
  const rows = (model.records || []).filter((r) => inScope(r, sc));
  const distinct = (fn) => {
    const set = new Set();
    for (const r of rows) {
      const v = fn(r);
      if (Array.isArray(v)) v.forEach((x) => { if (x !== '' && x != null) set.add(x); });
      else if (v !== '' && v != null) set.add(v);
    }
    return Array.from(set);
  };
  const periodsSet = new Set();
  for (const r of rows) for (const p of r.period_filter_periods || []) periodsSet.add(p);
  const periods = Array.from(periodsSet).sort((a, b) => {
    const ia = PERIOD_ORDER.indexOf(a); const ib = PERIOD_ORDER.indexOf(b);
    return (ia === -1 ? 999 : ia) - (ib === -1 ? 999 : ib) || a.localeCompare(b);
  });
  let elevMin = null; let elevMax = null;
  let yearMin = null; let yearMax = null;
  for (const r of rows) {
    if (isReliableElevationRecord(r)) {
      elevMin = elevMin === null ? r.elevation_m : Math.min(elevMin, r.elevation_m);
      elevMax = elevMax === null ? r.elevation_m : Math.max(elevMax, r.elevation_m);
    }
    if (r.period_mapped) {
      for (const y of r.timeline_years || []) {
        if (!Number.isFinite(y)) continue;
        yearMin = yearMin === null ? y : Math.min(yearMin, y);
        yearMax = yearMax === null ? y : Math.max(yearMax, y);
      }
      if (Array.isArray(r.timeline_range) && r.timeline_range.length === 2) {
        for (const y of r.timeline_range) {
          if (!Number.isFinite(Number(y))) continue;
          yearMin = yearMin === null ? Number(y) : Math.min(yearMin, Number(y));
          yearMax = yearMax === null ? Number(y) : Math.max(yearMax, Number(y));
        }
      }
    }
  }
  return {
    scope: sc,
    periods,
    scripts: distinct((r) => r.script).sort((a, b) => a.localeCompare(b, 'zh')),
    objectTypes: distinct((r) => r.object_type),
    contentTypes: distinct((r) => r.content_type),
    regions: distinct((r) => r.study_region),
    themes: distinct((r) => r.theme_ids).sort(),
    coordGrades: distinct((r) => r.coord_grade).sort(),
    elevationRange: elevMin === null ? null : [elevMin, elevMax],
    yearRange: yearMin === null ? null : [yearMin, yearMax],
    themeStatus: cloneJson(model.theme_status || null),
  };
}

export default {
  CROSSFILTER_ID,
  CROSSFILTER_VERSION,
  CONTRACT_VERSION,
  SPATIAL_MODEL_VERSION,
  DATASET_SCOPES,
  DEFAULT_SCOPE,
  FILTER_KEYS,
  EMPTY_FILTERS,
  HOTSPOT_CLASS_THRESHOLDS,
  PERIOD_ORDER,
  RELIABILITY_LABELS,
  normalizeSearch,
  normalizeRange,
  normalizeFilters,
  isFilterActive,
  normalizeSpatialState,
  normalizeSharedState,
  inScope,
  isDisplayRecord,
  isReliableElevationRecord,
  hotspotClassForCount,
  matchesSpatialFilters,
  filterSpatialRecords,
  computeSpatialCounts,
  buildFilteredLayerData,
  deriveSelection,
  validateSpatialModel,
  loadSpatialModel,
  getFilterOptions,
};
