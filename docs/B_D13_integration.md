# D13-B 空间联动接入说明与质量回归记录（给成员 C）

- 日期：2026-12-18
- 对应指南：§5.5 D13 空间联动及质量回归（任务编号 B01–B08）第 1–4 条
- 适用模块：`modules/spatial/crossfilter/index.js`（`CROSSFILTER_VERSION = '1.0.0-d13'`）、`modules/spatial/layers/index.js`（`MODULE_VERSION = '1.2.0-d13'`）、空间模型 `data/spatial/crossfilter/spatial_model.json`（`B_D13_spatial_model_v1.0`）、接入验证页 `modules/spatial/layers/integration.html`
- 证据：`evidence/B_D13_crossfilter.json`、`evidence/B_D13_crossfilter_terminal.txt`、`evidence/B_D13_integration_browser.json`、`evidence/B_D13_integration_terminal.txt`、`evidence/B_D13_module_test_terminal.txt`、`tests/B_D13_crossfilter.csv`、`docs/B_D13_spatial_counts.json`、`evidence/screenshots/B_D13_01…19_*.png`

## 0 先说结论

- **统一接口已就位（步骤 1）**：C 只需把既有共享状态（`src/state/stateContract.js` 的 `createInitialState()` 形状）交给 B 的纯函数模块；计数用 `computeSpatialCounts(model, sharedState)`，选中详情用 `deriveSelection(model, sharedState)`，图层更新用图层模块的 `registration.applySharedState(sharedState)`。`store.js` 的 7 个动作（`SELECT_SOURCE` / `SELECT_SITE` / `CLEAR_SELECTION` / `SET_SCOPE` / `SET_FILTERS` / `RESET_FILTERS` / `SET_VIEW_MODE`）直接驱动，不需要 C 改状态形状；C 状态里没有 `yearRange` 与 `selectedHotspotId` 时，crossfilter 自动按缺省值归一化（`yearRange: null`、热点由站点/记录派生）。
- **三种计数严格区分**：`matched_records`（命中） ⊇ `display_records`（地图展示全集） ⊇ `reliable_elevation_records`（可靠高程分析子集）。基线 central 913 / 890 / 671，full 1214 / 1167 / 882，extant_candidates 859 / 838 / 632。**未可靠高程记录绝不混入可靠高程统计**（central 展示 890 中 219 条未可靠，可靠 671；full 展示 1167 中 285 条未可靠，可靠 882）。
- **2D/3D 不改变任何数据（步骤 2）**：同一选中对象（A2429 → 站点 G057 → 热点 HS09）在 2D → 3D → 2D、以及 3D 下宿主 `setStyle` 重载前后，计数（7/7/7）、选中对象、经纬度（`117.1109933, 36.2068066`，`source: site_reference`）、定位可靠性表达（`C_hollow` / 空心圆 / `coord_grade C` / ±50 m / 代理点）、热点聚合数（HS09 当前 0、静态 35）完全一致；2D/3D 只改变 `viewMode` 与地形渲染（`d13b-terrain`，exaggeration 1.25，pitch 60）。图层数据在 3D 下仍是 46 个热点组 + 111 个可靠性点。
- **复合筛选已逐项核对（步骤 3）**：年代、年份区间、搜索、区域、对象类型、书体、内容类型、坐标等级、高程区间及跨维组合共 22 组（F01–F22），计数与独立 Python 复算（`tests/B_D13_crossfilter.csv` 1690 行全 PASS）和页面 DOM/图层高亮逐项一致。**主题标签生产数据 approved=0 / pending=612**，因此生产模型下 `themes` 非空筛选结果为 0（F22，不得把 pending 当已审展示）；同维 OR / 跨维 AND 逻辑仅用内存 fixture（T01/P02 三条记录）验证，不写回模型（I27）。
- **手机端地形与 2D 降级已实测（步骤 4）**：`evaluateTerrainCapability(env)` 输出 `ok | caution | fallback`。模拟 1 GB 内存（`?env=lowmem`）→ `fallback`，页面强制 2D、3D 入口被阻断（`reason: capability-fallback`）、不请求任何地形瓦片、横幅给出明确 2D 降级提示，计数与选中不变；模拟 2 GB 内存（`?env=caution`）→ `caution`，横幅建议优先 2D，用户可关闭并继续 3D；移动端正常档（390×456）切 3D 后 12 张地形瓦片（z11–z14）全部 200。无头 Chrome + SwiftShader 软件渲染加载耗时 4351–9150 ms，超过 4000 ms 阈值会触发 `slow-terrain-load` 的 caution 提示，属设计行为而非缺陷（I29）。
- **回归**：浏览器验证 128/128 项 PASS（桌面 11、筛选 25、范围 5、选中 26、3D 12、2D 5、图层 3、移动 24、故障 6、store 9、清理 2）；模块单测 31/31 PASS；独立复算 1690/1690 PASS；C 真实 `store.js` 契约追踪 6 步 + yearRange 组合全部通过。桌面与移动阶段控制台/页面错误均为 0。与 C 真实主网页的端到端联调仍待 C 接入后补做（I28）。

## 1 接入契约（给 C 的最小步骤）

```js
// 1) 页面 <head> 仍需 maplibre-gl.css 与 maplibre-gl.js（包内 vendor/ 可用）；地图容器必须有非零宽高
import {
  loadSpatialModel, validateSpatialModel, computeSpatialCounts, deriveSelection, getFilterOptions,
  normalizeSpatialState, CROSSFILTER_VERSION,
} from '<包根>/modules/spatial/crossfilter/index.js';
import {
  registerLayers, fetchLayersData, validateLayersManifest, evaluateTerrainCapability,
  getViewshedVariants, getContourLod, LAYER_IDS, TASK_CODES, DEFAULT_OPACITY,
} from '<包根>/modules/spatial/layers/index.js';

const PKG_ROOT = new URL('<包根>/', import.meta.url).href;   // 以 '/' 结尾，指向含 data/ 的包根
const manifest = await (await fetch(PKG_ROOT + 'data/spatial/layers/manifest.json')).json();
validateLayersManifest(manifest);
const data = await fetchLayersData(manifest, { baseUrl: PKG_ROOT });
const model = await loadSpatialModel({ baseUrl: PKG_ROOT });   // data/spatial/crossfilter/spatial_model.json
const mv = validateSpatialModel(model);                        // { ok, errors, recordCount:1214, siteCount:116, hotspotCount:46 }

// 2) 注册（D13 新增可选 context.model / context.sharedState；不传 model 时与 D12 行为完全相同）
const reg = registerLayers(map, {
  manifest, data, baseUrl: PKG_ROOT, state, maplibregl: window.maplibregl, dispatch,
  model, sharedState: store.getState(),   // C 的共享状态（createInitialState 形状）
});

// 3) 之后每当 C 的共享状态变化（store.subscribe 或组件事件后）：
reg.applySharedState(store.getState());    // 计数、选中、热点/可靠性源数据；保留图层显隐/不透明度/活动视点/地形
reg.getSpatialCounts();                    // 与 computeSpatialCounts 同结构（含 compact? 不传时为完整结构）
reg.getSelectionDetail();                  // 与 deriveSelection 同结构
reg.getSpatialState();                     // 归一化后的共享状态（scope / filters / selection / viewMode）
```

契约要点：

- **单一状态源**：数据集范围 `datasetScope`（`central` / `full` / `extant_candidates`）、筛选 `filters`、选择（`selectedSourceId` / `selectedInscriptionId` / `selectedSiteId`，可选 `selectedHotspotId`）、视角 `viewMode` 都由 C 持有；B 的 `crossfilter` 是纯函数（不读全局、不改输入），`layers` 模块只把派生结果写进 MapLibre 源与图层滤镜。
- **`applySharedState(next)` 的合并规则**：若 `next` 自带 `filters` 或 `datasetScope` 字段（C 的完整 store state 一定满足），视为完整共享状态**整体替换**；若只传局部字段（例如仅 `{ viewMode: '3d' }` 或仅选择字段），则与当前空间状态**合并**，不会误清筛选。
- **选择优先级**：`selectedSourceId`（按记录派生站点与热点） > `selectedSiteId` > `selectedHotspotId`（见 SEL13：同时给 `selectedSourceId=A2429` 与 `selectedSiteId=S001` 时以 A2429 为准，派生 G057/HS09）。
- **C 状态缺省字段**：`stateContract.createInitialState().filters` 没有 `yearRange`，也还没有 `selectedHotspotId`；`normalizeSpatialState` / `normalizeFilters` 会把缺失的 `yearRange` 归一为 `null`，`selectedHotspotId` 缺失按无热点选择处理。C 不需要改 `stateContract.js`；若 C 以后增加 `yearRange` 控件，直接放进 `filters` 即可生效（语义见 §4.4）。
- **图层与地形 API 与 D12 相同**：`update({state})`、`setLayerVisibility`、`setOpacity`、`setActiveViewshed`、`selectHotspot`、`selectSite`、`getState`、`getSelections`、`isAttached()`、`destroy()` 全部保留；D13 新增 `applySharedState`、`getSpatialCounts`、`getSpatialState`、`getSelectionDetail`、`getActiveData`。`registration.selectSite(id)` 同步把空间派生输入更新为站点选择（`getSelectionDetail()` 返回 `source:'site'` 并派生热点）；`getSelections()` 的 `hotspotId` 仍沿用 D12 的 `state.selectedHotspotId` 语义（D12 已知行为，如需同时清除热点高亮请显式 `update({state:{selectedHotspotId:null}})`）。
- **C store 动作 → 派生结果映射**（实测见 §2.4）：

| C store 动作 | 对共享状态的影响 | B 派生结果（实测） |
|---|---|---|
| `SELECT_SOURCE(source_id)` | 写 `selectedSourceId/selectedInscriptionId/selectedSiteId` | `deriveSelection` 返回 `source`，派生站点与热点；A2429 → G057 / HS09 |
| `SELECT_SITE(site_id)` | 清其它选择后写 `selectedSiteId` | `source: 'site'`，派生热点（S001 → HS01）及站点匹配计数 |
| `CLEAR_SELECTION` | 清三个选择字段 | `source: 'none'`，计数不变 |
| `SET_SCOPE(scope)` | **清选择、保留 filters**，改 `datasetScope` | 重新按范围基线计数；full 基线 1214/1167/882 |
| `SET_FILTERS(patch)` | 合并 `filters`，**保留选择** | 计数按新筛选重算；选中对象保留但 `matches_filters` 可为 false、热点当前计数可降为 0 |
| `RESET_FILTERS` | `filters` 重置为初始 | 回到当前范围基线 |
| `SET_VIEW_MODE('2d' \| '3d')` | 只改 `viewMode` | 计数/选中/经纬度/可靠性/图层数据全部不变；仅地形与 pitch 变化 |

## 2 统一筛选计数与地图更新接口（对应指南步骤 1）

### 2.1 `crossfilter/index.js` 导出（纯函数，无 DOM/全局依赖）

| 导出 | 作用 |
|---|---|
| `CROSSFILTER_VERSION='1.0.0-d13'`、`SPATIAL_MODEL_VERSION='B_D13_spatial_model_v1.0'`、`CONTRACT_VERSION='1.0.0-draft'`、`DATASET_SCOPES`、`DEFAULT_SCOPE='central'`、`FILTER_KEYS`、`EMPTY_FILTERS`、`HOTSPOT_CLASS_THRESHOLDS`、`PERIOD_ORDER`、`RELIABILITY_LABELS` | 常量（可作 UI 下拉与口径说明数据源） |
| `normalizeSearch` / `normalizeRange` / `normalizeFilters` / `isFilterActive` / `normalizeSpatialState`（别名 `normalizeSharedState`） | 共享状态归一化：NFKC、trim、小写、范围夹取、缺省补齐 |
| `inScope(record, scope)` / `isDisplayRecord(record)` / `isReliableElevationRecord(record)` / `hotspotClassForCount(n)` | 单条记录判定（口径唯一实现处） |
| `matchesSpatialFilters(record, filters)` / `filterSpatialRecords(model, sharedState)` | 记录级筛选（同维 OR、跨维 AND） |
| `computeSpatialCounts(model, sharedState, {compact})` | 计数总入口（字段见 §2.2）；`compact:true` 只保留标量与分级/可靠性摘要 |
| `buildFilteredLayerData(model, baseData, sharedState, {counts})` | 生成当前筛选下的 `hotspots`（46 组全保留）与 `reliability`（111 点全保留）GeoJSON，**不修改** `baseData` / 模型 |
| `deriveSelection(model, sharedState, {counts})` | 选中详情：来源、记录、站点、坐标、定位可靠性、热点聚合、站点匹配计数、筛选/展示判定 |
| `getFilterOptions(model, scope)` | 当前范围可用筛选项（年代 17/17/15、书体 6、对象类型 8/8/7、内容 7、区域 6/13/6、主题 `[]`、坐标等级 `['C','D']`、高程区间 central/extant `[151.2,1527.8]` / full `[139.5,1527.8]`、年份 `[168,2001]`、主题状态） |
| `validateSpatialModel` / `loadSpatialModel` | 模型校验与加载（默认 `data/spatial/crossfilter/spatial_model.json`，相对 `baseUrl` 拼接） |

### 2.2 计数结构（`getSpatialCounts()` / `computeSpatialCounts` 完整结构）

| 字段 | 含义 / 口径 |
|---|---|
| `scope` / `filter_active` / `filters` / `view_mode` | 归一化后的输入回显（`view_mode` 只是回显，不参与任何计数） |
| `scope_counts.{records, display_records, reliable_elevation_records}` | 范围基线（未应用筛选）：记录数 / 范围展示数 / 范围内可靠高程数 |
| `matched_records` | 范围内匹配筛选的记录数（含不可展示的） |
| `display_records` | 命中记录中 `stone_map_eligible=true` 且站点参照坐标有效的**地图展示全集** |
| `reliable_elevation_records` | 展示集中站点 `reliable_for_elevation=true` 且 `elevation_m` 有限的**可靠高程分析子集**（未可靠高程记录绝不进入） |
| `unreliable_elevation_records` | `display_records − reliable_elevation_records` |
| `excluded_not_display` | `matched_records − display_records`（非石质/无有效坐标） |
| `excluded_no_reliable_elevation` / `excluded_out_of_elevation_range` | 仅在 `elevationRange` 启用时非零：展示集中无可靠高程被排除 / 超出区间被排除（展示记录内口径，见 §4.3） |
| `sites` | 展示集中不同站点数 |
| `hotspot_groups_active` / `hotspot_groups_total` / `hotspot_total_records` | 当前计数 >0 的热点组数 / 46 / 展示集中带 `hotspot_id` 的记录数（full 热点外记录不计入） |
| `hotspot_class_counts` | 当前（筛选后）热点分级组数 L1–L5（阈值 10/20/35/60，仅展示分级） |
| `hotspot_groups[]` | 46 组全列：`static_count/static_class/static_reliable_elevation_count`（central 静态基线）与 `count/class/reliable_elevation_count/unique_objects/unique_inscriptions/records_without_inscription_id/delta_vs_static`（当前筛选） |
| `reliability_points` | `total:111`、`with_matches`、`zero_match`、`b_solid{total:68,with_matches}`、`c_hollow{total:43,with_matches}`、`unlocated_sites:5` |
| `sites_breakdown[]` | 展示集中的全部站点：`site_id,name,count,reliable_elevation_count,hotspot_id,reliability_class,coord_grade,lon,lat`（加总 = `display_records` / `reliable_elevation_records`） |

### 2.3 图层更新行为（`applySharedState` → `pushLayerData` + 滤镜/样式）

- 热点源：`buildFilteredLayerData` 输出的 46 个要素**全部保留**；每个要素同时带静态基线与当前值：`stone_mapped_records` / `class` / `reliable_elevation_records` = 当前筛选计数与分级（0 时 `class=0`、`filtered_zero=true`），`static_stone_mapped_records` / `static_class` / `static_records_without_inscription_id` 等保留 central 基线。核心层滤镜 `['>', ['get', 'stone_mapped_records'], 0]` 只隐藏当前为 0 的组；光晕层滤镜跟随 `selectedHotspotId`。
- 定位可靠性源：111 个点**全部保留**、B 实心 / C 空心符号不变；属性写 `matched_records`、`matched_reliable_elevation_records`、`filtered_zero`（`filter_active && 匹配数===0`）、`linked_central_stone_mapped`（当前值）与 `static_linked_central_stone_mapped`。仅当筛选启用时，0 匹配点按 0.25 倍不透明度淡化（B 实心 1.0 / C 空心 0.12 × 淡化）。
- 选中光晕：`d11b-reliability-halo` 滤镜为 `['==', ['get','site_id'], <派生 site_id>]`；`d11b-hotspots-halo` 跟随 `selectedHotspotId`。筛选**不清除**选中，选中对象即使 `matches_filters=false` 仍可读取详情与光晕。
- 静态资产（`contours.geojson`、`hotspots.geojson`、`location_reliability.geojson`、`hotspot_summary.json` 等）与模型文件**只读**；所有筛选结果只在运行期派生数据中，页面刷新即回到范围基线。

### 2.4 C 真实 store 契约追踪（`store_contract`，使用 `Taishan_V3_D13_test/src/state/store.js` 与 `stateContract.js`，1214 记录 / 116 站点）

| 步骤 | 动作 | scope / filters | 计数 命中/展示/可靠 | 选择与派生 |
|---|---|---|---|---|
| 1 | `SELECT_SOURCE(A2429)` | central / 无 | 913 / 890 / 671 | `selectedSourceId=A2429`，`selectedSiteId=G057`，派生热点 HS09 |
| 2 | `SET_FILTERS({periods:['唐']})` | central / 唐 | 7 / 7 / 7 | 选择保留（周期筛选不清选择） |
| 3 | `SET_VIEW_MODE('3d')` | central / 唐 / 3d | 7 / 7 / 7 | 除 `viewMode` 外与步骤 2 完全一致 |
| 4 | `SET_SCOPE('full')` | full / 唐（filters 保留） | 7 / 7 / 7 | 选择被清空（`SET_SCOPE` 语义），`selectedSourceId/selectedSiteId=null` |
| 5 | `RESET_FILTERS` | full / 无 | 1214 / 1167 / 882 | 无选择；full 基线 |
| 6 | `SELECT_SITE('S001')` + `SET_FILTERS({periods:['清']})` | central / 清 | 301 / 296 / 216 | 站点 S001 选中，HS01 当前 50 条、站点匹配 8 条 / 可靠 8 条（等价 SEL06） |

附加：`SET_FILTERS({periods:['清'], yearRange:[1900,2000]})` 在 C store 上组合得 37 条（清 301 条中已映射且落在 1900–2000 的），与 crossfilter 独立复算一致；`store.subscribe` 在每次 dispatch 后收到通知（`store.subscribe.notified` PASS）。

## 3 2D/3D 切换后选中景点、经纬度、聚合数量与定位可靠性表达（对应指南步骤 2）

测试场景：页面先 `SET_FILTERS({periods:['唐']})`（计数 7/7/7），`SELECT_SOURCE(A2429)`（A2429 在唐筛选下 `matches_filters=false`、`displayed=false`，用以同时检验“选中不丢、判定如实”）→ 切 3D（`map.setTerrain({source:'d13b-terrain', exaggeration:1.25})` + pitch 60 / bearing -17）→ 宿主 `setStyle` 重载（`host-v1 → host-v2`）→ 切回 2D。对应 3D 检查 12 项、2D 检查 5 项全部 PASS。

| 指标 | 2D 基线（唐筛选 + 选 A2429） | 3D 后 | 3D + 宿主 setStyle（host-v2）后 | 切回 2D 后 |
|---|---|---|---|---|
| 计数 命中/展示/可靠（站点/热点活跃） | 7 / 7 / 7（4 / 4） | 7 / 7 / 7（4 / 4） | 7 / 7 / 7（4 / 4） | 7 / 7 / 7（4 / 4） |
| 选中来源 / `selected` | `source`；A2429 / G057 / HS09 | 同左 | 同左 | 同左 |
| `matches_scope` / `matches_filters` / `displayed` | true / false / false | true / false / false | true / false / false | true / false / false |
| 经纬度 `coordinates` | `lon 117.1109933, lat 36.2068066, source site_reference` | 同左 | 同左 | 同左 |
| 定位可靠性 `reliability` | `C_hollow` / `hollow_ring` / C 级空心圆（近似/示意定位点） / `coord_grade C` / `osm_adjacent` / ±50 m / `proxy_point: true` | 同左 | 同左 | 同左 |
| 热点聚合 `hotspot` | HS09：当前 0（等级 0）/ 可靠 0 / 静态基线 35（等级 4）/ 来源 record | 同左 | 同左 | 同左 |
| 站点匹配 `site_matched` | G057：展示 0 / 可靠 0 | 同左 | 同左 | 同左 |
| 选中卡片 DOM（经纬度 / 可靠性 / 热点） | “经度 117.1109933 · 纬度 36.2068066”；“C_hollow · hollow_ring · C 级 · 空心圆（近似/示意定位点）（站点坐标等级 C） · osm_adjacent · ±50 m · 代理点”；“HS09（烈士祠）· 当前计数 0 条（等级 0）· 可靠高程 0 · 静态基线 35 条（等级 4）· 来源 record” | DOM 文本完全相同 | DOM 文本完全相同 | DOM 文本完全相同 |
| 图层数据（热点要素 / 可靠性要素） | 46 / 111 | 46 / 111（`layerData.invariant`） | 46 / 111（`setStyle.layerData.invariant`） | 46 / 111 |
| 选中站点在图上 | — | 投影点屏幕 `(428, 702)` 在视口 1000×900 内；可靠性光晕滤镜 `["==",["get","site_id"],"G057"]` | 模块图层 13/13、地形源恢复 `d13b-terrain`、`styleReloads=1` | 光晕滤镜仍指向 G057 |
| 地形 | 未启用，pitch 0 / bearing 0，无地形源请求 | `mapTerrain = {source:'d13b-terrain', exaggeration:1.25}`；pitch 60 / bearing -17；瓦片 18 张（18 个不同 URL）全部 200（z12–z14） | 地形保持启用 | 地图地形关闭（`mapTerrain=null`，pitch 0），`view2d.terrainDisabled` PASS |
| 能力评估 | 桌面 16 GB/16 核 → `ok` | 实测加载 9150 ms → `caution`（`slow-terrain-load`，软渲染所致，见 I29）；横幅“设备性能偏弱 · 建议优先使用 2D”（可继续 3D） | — | — |

说明：

- 3D 下用 `map.project(coordinates)` 投影后以 `queryRenderedFeatures` 在投影点 ±14 px 查询可靠性点返回空（俯视 60° 且带地形起伏时投影点与实际高程落点有视差，且该点当前被筛选淡化），因此**不**以“屏幕点击命中”作为 3D 不变性判据；判据改为：① 选中项与坐标在前端状态和 DOM 中逐字不变；② 可靠性要素仍为 111 且 `getActiveData()` 与 2D 逐字段相等；③ 光晕滤镜精确等于派生 `site_id`（G057）；④ 投影点在视口内（`inView=true`）。`reliabilityHit3d` 仅作证据记录（空数组）。
- 移动端 3D 切换同样验证了选中站点 S001（`B_solid` / 实心圆 / ±20 m / `reference`）的经纬度 DOM（“经度 117.125082 · 纬度 36.194706”）与计数在 3D 前后一致（`mobile.normal.3d.counts.invariant`、`3d.selection.invariant`）。
- 模块单测 T27 另以 MapLibre 替身验证 `applySharedState` 筛选联动与 2D↔3D 不变、检查 `applyViewMode` 只触发地形设置；T28 验证 `setStyle` 自动重挂后保留筛选数据/计数/选择；T31 验证 `mount` 路径。

## 4 复合筛选空间结果与“展示全集 vs 可靠高程子集”（对应指南步骤 3）

### 4.1 三个范围基线（`docs/B_D13_spatial_counts.json` → `scopes`，与页面 `scope.*` 检查一致）

| 范围 | 命中 / 展示 / 可靠 | 展示未可靠 | 非展示排除 | 命中站点 | 热点活跃/总 | 热点内展示 | 分级组数 L1–L5 | 可靠性 with_matches / zero | B 实心 / C 空心 with_matches | 热点外展示 / 可靠 |
|---|---|---|---|---|---|---|---|---|---|---|
| `central`（默认） | 913 / 890 / 671 | 219 | 23 | 63 | 46 / 46 | 890 | 25/6/6/5/4 | 63 / 48 | 42 / 21 | 0 / 0 |
| `full` | 1214 / 1167 / 882 | 285 | 47 | 103 | 46 / 46 | 950 | 24/5/8/5/4 | 103 / 8 | 62 / 41 | 217 / 197 |
| `extant_candidates` | 859 / 838 / 632 | 206 | 21 | 62 | 45 / 46 | 838 | 25/6/6/4/4 | 62 / 49 | 41 / 21 | 0 / 0 |

- 未落图站点 5 个（G013 / G077 / G086 / G087 / G096）在三个范围与所有筛选下**不进入地图点层**，但计入 `reliability_points.total=111` 与 `unlocated_sites=5`。
- full 热点内可靠 685、热点外可靠 197（合计 882）；`sites_breakdown` 加总 full 为 1167 / 882（覆盖包括热点外的全部展示记录）；HUD 并列展示“命中 1214 · 展示 1167 · 可靠高程 882 · 站点 103 · 热点 46/46”。
- 范围切换会清空选择并保留筛选（`scope.switchClearsSelection`、`store.SET_SCOPE.clearsSelectionKeepsFilters`）；切换后热点/可靠性源数据按新范围重写（`dataCounts.hotspotFeatures=46` 始终保留，`hotspotNonZero` 分别 46 / 46 / 45，`reliabilityFeatures=111`）。

### 4.2 复合筛选用例 F01–F22（全部 PASS：独立复算 462+110 行、页面 22 个 `filter.Fxx`、DOM 命中数、图层高亮 diff 为空）

| 用例 | 状态（central 除注明外） | 命中 / 展示 / 可靠 | 站点 | 热点活跃/总 | 热点内展示 | 说明 / 高亮要点 |
|---|---|---|---|---|---|---|
| F01 | `periods:['唐']` | 7 / 7 / 7 | 4 | 4 / 46 | 7 | HS01 静态 123(L5) → 当前 4(L1)；HS03/HS09 当前 0（`filtered_zero`） |
| F02 | `periods:['清']` | 301 / 296 / 216 | 38 | 29 / 46 | 296 | 展示未可靠 80，非展示排除 5 |
| F03 | `periods:['唐','宋']`（同维 OR） | 27 / 26 / 23 | 11 | 9 / 46 | 26 | 展示未可靠 3，排除 1 |
| F04 | `search:'岱庙'` | 2 / 2 / 2 | 2 | 2 / 46 | 2 | 名称命中 2 条 |
| F05 | `search:'  TSGW_322517_A2429 '`（首尾空白规范化） | 1 / 1 / 0 | 1 | 1 / 46 | 1 | 展示 1 但可靠 0（未可靠高程不混入）；HS09 → 1(L1) |
| F06 | `yearRange:[618,907]` | 6 / 6 / 6 | 3 | 3 / 46 | 6 | 仅已映射记录参与；与 periods 唐(7) 差 1（边界/映射语义，I33） |
| F07 | `yearRange:[1900,2000]` | 254 / 250 / 179 | 42 | 33 / 46 | 250 | 展示未可靠 71，排除 4 |
| F08 | `regions:['岱顶及南天门']` | 186 / 182 / 172 | 18 | 14 / 46 | 182 | 出现 L5 热点 1 组 |
| F09 | `regions:['岱顶及南天门'] + periods:['清']`（跨维 AND） | 45 / 44 / 43 | 7 | 7 / 46 | 44 | 展示未可靠 1，排除 1 |
| F10 | `regions:['岱庙'] + periods:['明','清'] + objectTypes:['碑碣']` | 108 / 108 / 46 | 6 | 4 / 46 | 108 | 展示未可靠 62 |
| F11 | `objectTypes:['摩崖题刻'] + scripts:['楷书']` | 280 / 268 / 234 | 39 | 32 / 46 | 268 | 排除 12 |
| F12 | `contentTypes:['诗文']` | 121 / 119 / 57 | 26 | 22 / 46 | 119 | 展示未可靠 62 |
| F13 | `coordGrades:['C']`（记录级） | 891 / 890 / 671 | 63 | 46 / 46 | 890 | 与 central 基线几乎一致（仅 1 条 D 级被排除、1 条无坐标） |
| F14 | `coordGrades:['D']` | 22 / 0 / 0 | 0 | 0 / 46 | 0 | 22 条命中全部不展示（`excluded_not_display=22`）；3 热点均归 0 |
| F15 | `periods:['清'] + coordGrades:['C'] + contentTypes:['建修']` | 32 / 32 / 26 | 16 | 13 / 46 | 32 | 三维 AND |
| F16 | `elevationRange:[200,400]` | 93 / 93 / 93 | 11 | 11 / 46 | 93 | `excluded_no_reliable_elevation=219`、`excluded_out_of_elevation_range=578` |
| F17 | `elevationRange:[1500,2000]` | 120 / 120 / 120 | 5 | 5 / 46 | 120 | 219 无可靠高程排除 / 551 超区间排除 |
| F18 | `elevationRange:[0,5000]`（覆盖全部可靠高程） | 671 / 671 / 671 | 42 | 42 / 46 | 671 | 等于 central 可靠高程子集；无可靠高程 219 条不命中 |
| F19 | full · `periods:['唐']` | 7 / 7 / 7 | 4 | 4 / 46 | 7 | 与 central 唐一致 |
| F20 | extant_candidates · `periods:['唐']` | 7 / 7 / 7 | 4 | 4 / 46 | 7 | 与 central 唐一致 |
| F21 | full · `periods:['唐'] + regions:['岱顶及南天门']` | 1 / 1 / 1 | 1 | 1 / 46 | 1 | 跨维 AND |
| F22 | `themes:['T01']`（生产 approved=0） | 0 / 0 / 0 | 0 | 0 / 46 | 0 | pending 标签不参与，不得展示为已审 |

页面联动核对：每个用例同时检查 `getSpatialCounts()` 等于 canonical、计数卡 `data-matched`/`data-display`/`data-reliable` 等于 DOM、HUD 文本、热点数据高亮 `filtered_records/filtered_class/filtered_zero` 与静态字段、可靠性点 `matched_records/filtered_zero` 差异为空（`hlDiff=[]`）。F01 另检查：源中仍有 46 组热点（`layerData.hotspots=46`）与 111 个可靠性点（`layerData.reliability=111`），核心层渲染只出现当前非零组（视口内 HS04/HS06，`activeDataCounts=4`）。

### 4.3 高程分析子集（可靠高程）与地图展示全集的区别

| 口径 | central | full | extant_candidates | 说明 |
|---|---|---|---|---|
| 范围记录 | 913 | 1214 | 859 | 范围基线 |
| 地图展示全集 `display_records` | 890 | 1167 | 838 | 石质且站点参照坐标有效 |
| 可靠高程分析子集 `reliable_elevation_records` | 671 | 882 | 632 | 展示集 ∩ 站点 `reliable_for_elevation=true` 且 `elevation_m` 有限 |
| 展示但未可靠高程 `unreliable_elevation_records` | 219 | 285 | 206 | 进入展示，但**不进入**可靠高程统计/高程区间分析 |
| 非展示排除 `excluded_not_display` | 23 | 47 | 21 | 非石质或无有效坐标 |

- `elevationRange` 筛选只对**可靠高程**记录命中：F16 `[200,400]` 命中 93 条且展示/可靠均为 93，同时报告 `excluded_no_reliable_elevation=219`（central 展示中未可靠高程的 219 条全部被排除）与 `excluded_out_of_elevation_range=578`（671 − 93）；F18 `[0,5000]` 命中 671 条 = central 可靠高程子集，且仍有 219 条无可靠高程排除。**任何情况下 `reliable_elevation_records ≤ display_records`，且未可靠高程记录不计入 `reliable_elevation_records`、`sites_breakdown[].reliable_elevation_count`、`hotspot_groups[].reliable_elevation_count` 或可靠性点 `matched_reliable_elevation_records`。**
- 模型自检：`model_summary.reliable_elevation_field_true=882`、`reliable_elevation_derived_true=882`、`mismatch=0`（full 口径），`validateSpatialModel` 拒绝任何 `reliable_elevation=true` 但缺高程/缺站点可靠标记的记录。
- 站点明细覆盖全部展示记录（`sites_breakdown` 合计 central 890/671、full 1167/882、extant 838/632），热点内展示只是展示集的子集（full 950/1167，热点外 217 展示 / 197 可靠，I32）；HUD/计数卡始终以 `display_records` 与 `reliable_elevation_records` 为准。

### 4.4 筛选维度口径与主题限制

- 同维多选取并集（OR），跨维取交集（AND）；`search` 按 NFKC + 去首尾空白 + 小写后做子串匹配（覆盖名称、source_id 等搜索键）。
- `periods`：已映射记录按 A 端 `filter_periods` 匹配（913 条已映射），未映射 301 条回退 `[dynasty]` 参与年代筛选；`yearRange`：按 A 端 `matchesTime` 仅对已映射记录生效（`timeline_years` 命中或 `timeline_range` 与区间相交，含端点），**未映射 301 条不落入任何年份区间**。因此同一年代词 `唐`（F01，7 条）与 `yearRange:[618,907]`（F06，6 条）不保证相等，差额来自边界与映射语义（I33），不是数据丢失。
- `regions` 按 `a_study_region`（运行时 `study_region`）精确匹配；`coordGrades` 是**记录级** `coord_grade`（C/D），与站点级定位可靠性符号（`B_solid` / `C_hollow`）不是同一维度：F14 的 D 级 22 条全部无有效坐标、不可展示（I30）。
- `themes`：仅 `review_status === 'approved'` 的标签参与；生产模型 `theme_approved_tags=0`、`theme_source_ids=0`、`theme_pending_tags=612`，所以生产数据下任何非空 `themes` 筛选结果为 0（F22）。用内存 fixture（不改模型、不落盘）给 3 条记录注入 T01 / T01+P02 / P02 后验证：`[T01]` → 2/2/1、`[P02]` → 2/2/2、`[T01,P02]` → 3/3/2（同维 OR）、`[T01] + 唐` → 0/0/0（跨维 AND）、`getFilterOptions` 主题项 `['P02','T01']`。**A 端完成主题审校并回填 approved 标签前，页面不得把 pending 标签当作已审展示；主题筛选正例只能以 fixture 单测/复算证据说明（I27）。**

## 5 手机端地形加载与 2D 降级提示（对应指南步骤 4）

### 5.1 `evaluateTerrainCapability(env)` 规则（纯函数，`TERRAIN_CAPABILITY_VERSION='1.0.0-d13'`）

`env` 字段均可缺省：`webgl`（bool）、`deviceMemory`（GB）、`hardwareConcurrency`、`isMobile`、`saveData`、`terrainLoadMs`、`fps`。返回 `{version, level, supported, recommend2d, force2d, message, advice, reasons[], signals{}}`。

| 输入信号 | 触发的 reason code | level | 说明文案（节选） |
|---|---|---|---|
| `webgl === false` | `no-webgl` | **fallback** | 浏览器未启用 WebGL，3D 地形无法渲染，请使用 2D 地图。 |
| `deviceMemory <= 1` | `very-low-memory` | **fallback** | 设备内存约 N GB，3D 地形可能卡顿或崩溃，建议使用 2D。 |
| `deviceMemory <= 2`（>1） | `low-memory` | caution | 设备内存约 N GB，3D 地形可能不流畅，建议优先使用 2D。 |
| `hardwareConcurrency <= 1` | `very-low-cpu` | **fallback** | CPU 核心数仅 N，3D 地形可能严重卡顿，建议使用 2D。 |
| `hardwareConcurrency <= 2`（>1） | `low-cpu` | caution | CPU 核心数仅 N，3D 地形可能不流畅，建议优先使用 2D。 |
| `saveData === true` | `save-data` | caution | 已开启省流量模式，建议优先使用 2D。 |
| `terrainLoadMs >= 4000` | `slow-terrain-load` | caution | 地形瓦片加载约 N ms，网络或设备响应偏慢，建议使用 2D。 |
| `fps < 24` | `low-fps` | caution | 3D 渲染帧率约 N fps，建议使用 2D 以保持流畅。 |
| 非 fallback 且同时 `terrainLoadMs >= 4000` 且 `fps < 24` | `degraded-terrain` | **fallback** | 地形加载慢且 3D 帧率偏低，建议切换到 2D 地图。 |
| 无上述项 | — | ok | 当前设备可正常加载 3D 地形。 |

派生字段：`supported = (webgl !== false)`；`recommend2d = level !== 'ok'`；`force2d = level === 'fallback'`。`message` 在 fallback 时为 `TERRAIN_2D_FALLBACK_HINT`（“设备性能或图形能力不足，建议 2D 降级：请切换到 2D 地图继续浏览；筛选计数、选中对象与定位可靠性数值不受 2D/3D 视角影响。”），caution 时为 `TERRAIN_2D_CAUTION_HINT`（“检测到设备性能或网络条件偏弱，建议优先使用 2D 地形；可随时切回 2D，筛选计数与选中对象不受影响。”），ok 时为空串；`advice` 分别为“请切换 2D 地图；筛选计数与选中对象保持不变。”/“可继续使用 3D，但建议在移动端或弱网环境优先 2D。”/“当前设备可正常加载 3D 地形。”。**降级只影响 3D 地形开关与提示，绝不改变筛选计数、选中对象、经纬度与定位可靠性数值。**

接入验证页可用 URL 参数模拟：`?env=lowmem`（deviceMemory 1 → fallback）、`?env=lowcpu`（hardwareConcurrency 1 → fallback）、`?env=caution` 或 `?env=lowmem2`（deviceMemory 2 → caution）、`?env=nowebgl`（webgl=false → fallback）、`?env=savedata`（saveData=true → caution）、`?env=slow`（terrainLoadMs=5000 → caution）、`?env=slowfps`（5000 ms + fps 15 → fallback `degraded-terrain`）。

### 5.2 接入验证页的降级行为（桌面/移动共用）

- 启动先评估能力；`force2d=true` 时强制 `sharedState.viewMode='2d'` 并阻断 3D：`host.applyViewMode('3d')` 返回 `{ok:false, blocked:true, reason:'capability-fallback', viewMode:'2d'}`，`map.setTerrain()` 不调用，`map.getTerrain()` 为 `null`，pitch 0，无任何地形瓦片请求。
- 横幅：fallback 标题“设备性能/图形能力不足 · 建议 2D 降级”，正文为 `TERRAIN_2D_FALLBACK_HINT`，附 `advice`，按钮“切换到 2D 地图”“知道了”；点击“切换到 2D 地图”后 `dismissedBy='switch-2d'`。caution 标题“设备性能偏弱 · 建议优先使用 2D”，按钮“切换到 2D 地图”“继续使用 3D”；用户可关闭（`dismissedBy='dismiss'`）并继续 3D。
- 3D 启用流程：`map.setTerrain({source:'d13b-terrain', exaggeration:1.25})` + `map.easeTo({pitch:60, bearing:-17})`；地图 `idle` 时记录实测 `lastTerrainLoadMs` 并重新评估能力（慢加载会在 3D 进行中追加 caution 横幅）。
- 地形源：`d13b-terrain`，瓦片模板默认 `../../../../D10_B/assets/terrain/web_terrain_rgb/{z}/{x}/{y}.png`（即 `D10_B/assets/terrain/web_terrain_rgb/{z}/{x}/{y}.png`，z11–z14 256 px terrain-RGB），可用 `?terrainBase=` 覆盖。**D13_B 资源包不包含地形瓦片**（I34）。

### 5.3 移动端/低配实测（`evidence/B_D13_integration_browser.json` → `mobile`）

| 场景 | 环境信号 | capability | 页面行为 | 计数 / 选中 | 地形瓦片 |
|---|---|---|---|---|---|
| 移动正常 `mobile.normal`（视口 390×456） | `deviceMemory 4, hardwareConcurrency 4, isMobile true, webgl true, saveData false` | 初始 `ok`（无横幅、2D） | 切 3D 成功；`mapTerrain {source d13b-terrain, exaggeration 1.25}`，pitch 60 / bearing -17；加载后实测 `terrainLoadMs=4351` → 重新评估为 `caution`（`slow-terrain-load`，显示 caution 横幅，可继续 3D） | 初始与 3D 后均 913 / 890 / 671 / 站点 63 / 热点 46/46；选中站点 S001（HS01，count 123）经纬度、可靠性（B_solid / ±20 m）不变 | 12 张，全部 200；按 z：z11 2、z12 4、z13 4、z14 2（如 `z13/6760/3210.png` 119812 B，`z12/3380/1604.png` 83336 B） |
| 低配 `mobile.lowmem`（`?env=lowmem`） | `deviceMemory 1, hardwareConcurrency 4, isMobile true` | `fallback`（`very-low-memory`，`supported=true, recommend2d=true, force2d=true`） | 启动即强制 2D 并显示 fallback 横幅（初始 `viewMode='2d'`、`terrain.enabled=false`、`mapTerrain=null`、pitch 0）；调用切换 3D 被阻断 `{ok:false, blocked:true, reason:'capability-fallback', viewMode:'2d'}`；点击“切换到 2D 地图”后横幅关闭 `dismissedBy='switch-2d'` | 前后及切换 2D 后均 913 / 890 / 671，选中 S001 保持 | **0 张**（`3dBlocked.noTerrainTiles` PASS） |
| 提示 `mobile.caution`（`?env=caution`） | `deviceMemory 2, hardwareConcurrency 4, isMobile true` | `caution`（`low-memory`，`force2d=false`） | 显示 caution 横幅；点“继续使用 3D”关闭横幅（`dismissedBy='dismiss'`）后允许 3D：`viewMode='3d'`、`terrain.enabled=true`、`mapTerrain.d13b-terrain`、`pendingMeasure=true` | 3D 后仍 913 / 890 / 671 | 允许加载 |

桌面正常路径（`desktop.viewMode`，1000×900，16 GB/16 核）：切 3D 后地形瓦片 18 张全部 200，实测 `terrainLoadMs=9150` → `caution`（`slow-terrain-load`）并显示 caution 横幅；计数、选中、DOM、图层数据不变。**无头 Chrome + SwiftShader 软件渲染下加载天然超过 4000 ms，触发的是设计内的 caution 提示而非失败；真机/真实 GPU 的阈值表现待 C 实测（I29）。**

## 6 回归：图层、故障与清理

### 6.1 图层回归（`desktop.layers`，3 项 PASS）

| 检查 | 结果 |
|---|---|
| 图层开关 `elevation/slope` | 关→`none`、开→`visible`；`contours/hotspots` 同步（核心+光晕两层） |
| 视点切换 `S001 → S018` | a：`S018=none, S001=visible`；b：`S018=visible, S001=none`（一次只显示一个视点） |
| 等高线 LOD | z11.5：`minzoom=13`，渲染 计/首 `78 / 0`，HUD“仅 100 m 计曲线”；z13.1：渲染 `78 / 242`，HUD“计 + 25 m 首曲线”；两档均显示 `设备能力 caution（建议优先 2D）`（桌面切 3D 后的提示延续） |

### 6.2 三类宿主侧加载失败回归（挂载 D13 模型与共享状态后复测，`faults`，6 项 PASS）

| 故障（`?fault=`） | 故障态实测 | 修复后实测 |
|---|---|---|
| `zero-height` 容器无高度 | `mapSize [0,0]`；13 个模块图层已注册；`navCtrlPositioned=false`；仍渲染出 `contours_index 14 / intermediate 50 / hotspots 6 / reliability 9`；console/page error 0 | `map.resize()` 后 `mapSize [1000,900]`、`navCtrlPositioned=true`、渲染 `78 / 242 / 42 / 99`、计数 913 / 890 / 671 |
| `no-css` 漏引 `maplibre-gl.css` | `cssLoaded=false`、`cssLinks=0`、导航容器 `position: static`、盒子 `[0,905,1000,20]`、`navCtrlPositioned=false`（画布 1000×900 正常） | 补 `<link>` 后 `cssLoaded=true`、`position: absolute`、盒子 `[961,0,39,97]`、`navCtrlPositioned=true` |
| `bad-baseurl` `baseUrl` 指到模块目录 | `baseUrlUsed=…/D13_B/modules/spatial/layers/`；13 图层已注册；PNG **404 = 120**（如 `…/modules/spatial/layers/data/spatial/layers/elevation/14/13521/6420.png`）；console 错误 120 条（全部为 404），page error 0 | `fixBaseUrl()`（先 `destroy` 再以 `…/D13_B/` 重新 `registerLayers`）后：`baseUrlUsed=…/D13_B/`、`png404AfterFix=0`、渲染恢复 `78 / 242 / 42 / 99`、计数 913 / 890 / 671 |

### 6.3 控制台与清理

- `bagSummary`：desktop 0 console / 0 page error；mobile normal 0 / 0；mobile lowmem 0 / 0；mobile caution 0 / 0；`clean.desktop.console`、`clean.mobile.console` 均 PASS（故障复现阶段 120 条 404 为预期，不计入正常路径总数）。
- 说明（I36）：run3 曾出现 1 条瞬时 pageerror「Cannot read properties of undefined (reading 'name')」，run4 复跑（本交付证据）与独立探针均未复现，所有 `.name` 访问已静态核对有守卫；保留记录待观察，不虚构根因（见 `docs/B_D13_issues.csv` I36）。

## 7 给 C 的接入清单

1. 取 `泰山V3_D13_B端空间联动与质量回归_v1.0.zip` 或在仓库 `dev-b-spatial` 检出 `D13_B/` 内容；`modules/spatial/crossfilter/index.js` 与 `modules/spatial/layers/index.js` 一起使用（模块 `1.2.0-d13` 内部 import crossfilter）。
2. 加载顺序：`manifest.json` → `validateLayersManifest` → `fetchLayersData(manifest,{baseUrl})`；`loadSpatialModel({baseUrl})`（或直接 fetch `data/spatial/crossfilter/spatial_model.json`）→ `validateSpatialModel`。
3. `registerLayers(map, {manifest, data, baseUrl, state, model, sharedState: store.getState()})`；之后每次 `store` 变化调用 `reg.applySharedState(store.getState())`（必须传完整共享状态或至少含 `filters`/`datasetScope` 的对象，否则按局部合并处理）。
4. HUD/计数卡直接读 `reg.getSpatialCounts()`：显示“命中 / 展示 / 可靠高程”三项，不要把 `matched_records` 当展示数，也不要把热点内记录数当展示全集；`sites_breakdown` 用于站点明细（覆盖全部展示记录）。
5. 选中卡片读 `reg.getSelectionDetail()`：`coordinates` 可能为 `null`（未落图），`reliability` 需同时展示符号（实心/空心）、等级（B/C）、`coord_grade`、`coord_accuracy_m` 与“代理点”标记；`hotspot.count/class` 是当前筛选值，`static_count/static_class` 仅作基线参考（I31）。
6. 2D/3D 只改 `viewMode` 与地形：`SET_VIEW_MODE` 后调用 `applySharedState`，不要重算或清空选择；`map.setStyle` 后模块会自动重挂并保留筛选数据、计数与选择（3D 地形源需宿主按自身样式重新 `setTerrain`，接入页已示范）。
7. 移动端/低配：`import { evaluateTerrainCapability } from '<包根>/modules/spatial/layers/index.js'`，传入 `navigator.deviceMemory`、`navigator.hardwareConcurrency`、`navigator.connection?.saveData`、`matchMedia('(pointer: coarse)')` 或 UA 判定的 `isMobile`、`navigator.userAgent` 判定、以及实测的 `terrainLoadMs`/`fps`；`level==='fallback'` 时强制 2D、禁用 3D 入口并展示 `message` + `advice`；`caution` 时展示提示但允许用户继续 3D（可关闭）；任何提示都不得改动计数、选中与可靠性数值。
8. 地形瓦片：D13_B 不含 `D10_B/assets/terrain/web_terrain_rgb/**`，请确保部署环境可访问该目录或自行提供 terrain-RGB 瓦片并更新地形源 URL（I34）。
9. 主题：生产模型 approved=0，`themes` 筛选当前恒为 0；请展示“主题标签待审（pending 612）”而非把 pending 当已审；待 A 回填 approved 后重跑 `scripts/spatial/build_d13_model.py`、`scripts/spatial/gen_d13_spatial_counts.mjs`、`scripts/spatial/validate_d13_crossfilter.py` 即可生效，接口不变。
10. 回归：`integration.html` 支持 `?scope=central|full|extant_candidates`、`?view=3d`、`?periods=唐`、`?search=`、`?regions=`、`?env=lowmem|lowcpu|caution|nowebgl|savedata|slow|slowfps`、`?fault=zero-height|no-css|bad-baseurl`、`?terrainBase=`；C 接入真实主网页后按本清单自检并回传截图/失败记录给 B 补记 I28。

## 8 局限

- 与 C 真实主网页的端到端联调尚未进行；`integration.html` 是宿主模拟页，但 `store_contract` 直接加载了 C 的真实 `store.js` / `stateContract.js`（I28）。
- 主题标签正例仅内存 fixture 验证；生产 approved=0（I27）。
- 移动端为无头 Chrome 设备模拟（视口 390×456 + 信号注入），非真机；SwiftShader 下 3D 地形加载 4351–9150 ms 触发 `slow-terrain-load` caution，不能代表真机 GPU/网络耗时与帧率（I29）。
- 站点坐标均为站点参照点（非碑刻单体实测）；`coordGrades`（记录级 C/D）与定位可靠性符号（站点级 B_solid/C_hollow）是两套维度（I30、I17）。
- full 范围 217 条展示 / 197 条可靠记录无 `hotspot_id`（热点外），热点图层只覆盖 950 条；热点分级仍为关联集中度展示分级（I32、I16）。
- `periods` 与 `yearRange` 语义不同：未映射 301 条不落入任何年份区间；唐 7 条 vs `yearRange[618,907]` 6 条（I33）。
- 3D 俯视 + 地形起伏下投影点 `queryRenderedFeatures` 无命中属预期现象，3D 选中不变性以状态、DOM、图层数据与光晕滤镜为判据（见 §3 说明）。
- `integration.html` 中 full“热点外 217 / 197”提示为固定文案（I35）。
- 地形瓦片依赖 `D10_B/assets/terrain/web_terrain_rgb/**`，D13_B 资源包不包含（I34）。
