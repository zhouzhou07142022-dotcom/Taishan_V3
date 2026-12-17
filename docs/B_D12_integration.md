# D12-B 宿主接入说明与真实加载失败记录（给成员 C）

- 日期：2026-12-17
- 对应指南：§5.4 D12 任务项第 4 条「协助 C 把地形图层及可靠性图例接入主网页，记录真实加载失败及修复」
- 适用模块：`modules/spatial/layers/index.js`（`MODULE_VERSION = '1.1.0-d12'`），清单 `data/spatial/layers/manifest.json`（`B_D12_layers_v1.1`）
- 证据：`evidence/B_D12_integration_browser.json`、`evidence/B_D12_integration_terminal.txt`、`evidence/screenshots/B_D12_integration_01…10_*.png`、`modules/spatial/layers/integration.html`（宿主接入示例页，模拟 C 端主网页）

## 0 先说结论

- 仓库里**没有 C 的实际主网页**（只有 B 的 `demo.html` 与 `modules/spatial/layers/`）。所以本节的"接入验证"是在 `integration.html` 里模拟一个宿主页：宿主自建 `maplibregl.Map`、自持底图样式（`host-background` + `host-study-boundary`）、自建图层开关与图例面板，再调用 B 的 `registerLayers(map, context)`。**与 C 真实主网页的联调仍待 C 接入后补做**，本页只保证"按契约接入时行为正确、常见错误可复现且可修复"。
- 真实浏览器实测确认了 **1 个 D11 模块缺陷**（宿主 `map.setStyle()` 换底图/切主题后，模块的 13 个图层和 10 个源全部丢失且 `isAttached()` 仍返回 `true`）和 **3 类宿主侧接入错误**（容器无高度、漏引 `maplibre-gl.css`、`baseUrl` 指到模块目录）。四者都在 D12 中修复或给出明确修复方法，并有前后对照截图与数值。

## 1 接入契约（最小可用步骤）

```js
// 1) 宿主页面 <head>：必须引入 MapLibre 样式（否则控件与 Popup 不定位），脚本可用包内 vendor 或宿主自己的同版本
<link rel="stylesheet" href="<包根>/modules/spatial/layers/vendor/maplibre-gl.css" />
<script src="<包根>/modules/spatial/layers/vendor/maplibre-gl.js"></script>
// 2) 宿主容器必须有明确宽高（CSS height 0 的地图不会报错，但不会绘制、不会请求瓦片）
// <div id="map" style="position:absolute; inset:0"></div> 或 height: 100%

import {
  registerLayers, fetchLayersData, validateLayersManifest,
  getViewshedVariants, getContourLod, getHotspotRadiusScale,
  LAYER_IDS, TASK_CODES, DEFAULT_OPACITY,
} from '<包根>/modules/spatial/layers/index.js';

const PKG_ROOT = new URL('<包根>/', import.meta.url).href;   // 结尾带 '/'，指向含 data/ 的包根
const manifest = await (await fetch(PKG_ROOT + 'data/spatial/layers/manifest.json')).json();
validateLayersManifest(manifest);                             // { ok, errors, ... }
const data = await fetchLayersData(manifest, { baseUrl: PKG_ROOT });   // 取矢量 GeoJSON 运行期数据

const state = {                                               // 宿主持有唯一一份状态
  visible: { elevation: true, slope: false, contours: false, hotspots: false, viewshed: false, location_reliability: false },
  opacity: { ...DEFAULT_OPACITY },
  activeViewshed: 'S018',
  selectedHotspotId: null, selectedSiteId: null,
};

const map = new maplibregl.Map({ container: 'map', style: hostStyle, center: [117.105, 36.234], zoom: 13 });
// ... map 加载完成后：
const reg = registerLayers(map, { manifest, data, baseUrl: PKG_ROOT, state, maplibregl: window.maplibregl, dispatch });
// dispatch(action) 由宿主实现：把 { type, hotspotId, siteId, layerId, viewpointId, origin, ... } 写入宿主自己的日志/状态

// 3) 之后所有交互都走 reg：
reg.update({ state });                     // 开关/不透明度/活动视点/选中变化后调用
reg.setLayerVisibility('contours', true);  // 或直接用便捷方法
reg.setActiveViewshed('G046');
reg.selectHotspot('HS01');  reg.selectSite('S001');
reg.getSelections();                       // { hotspotId, siteId }

// 4) 宿主卸载页面/销毁地图前：
reg.destroy();
```

契约要点：

- **没有第二套全局状态**：六项图层的可见性、不透明度、活动视点、选中项都在宿主传入的 `state` 里，模块只读 `context.state` 并据此重绘；模块内部只保留图层 id、源 id 与 MapLibre 对象引用。
- `registerLayers` 返回 `{ ok, errors, mapLayerIds, sourceIds, isAttached(), destroy(), update(), setLayerVisibility(), setOpacity(), setActiveViewshed(), selectHotspot(), selectSite(), getState(), getSelections() }`。
- 模块**不添加底图**：`registerLayers` 不会创建或修改 `d11b-background`（`demo.html` 专用的背景层），宿主的底图与自有图层原样保留，模块图层追加在其上（可通过 `beforeId` 调整）。
- 模块**不加载任何在线资源**：不使用 glyphs、字体、在线底图或 CDN；`vendor/maplibre-gl.js` 与 `vendor/maplibre-gl.css` 随包提供（MapLibre GL JS 5.24.2）。
- **1.1.0-d12 新行为**：`registerLayers` 监听 `styledata`，当宿主调用 `map.setStyle(...)`（切换底图、明暗主题、重设样式）导致模块图层不在新样式里时，自动重新添加全部模块源与 13 个图层，并沿用宿主当前 `state`（可见性、不透明度、活动视点）。宿主不需要重新 `registerLayers`。若宿主确实要卸载，请调用 `reg.destroy()` 移除监听并删除模块图层/源（宿主图层保留）。

## 2 六项图层与图例（从清单读取，不要手写颜色）

图例全部来自 `manifest.layers[].legend` 与清单统计字段，宿主只需渲染，不要复制一份写死的色表：

| 任务码 | layer_id | 图例来源 | 实测渲染条目数 | 说明 |
| --- | --- | --- | --- | --- |
| B03 | `elevation` | `layers[elevation].legend[]`（9 级，`color`/`label`） | 9 | 阈值 200/400/600/800/1000/1200/1400/1500 m（EGM2008），mode 重采样 |
| B04 | `slope` | `layers[slope].legend[]`（8 级） | 8 | Horn(1981) 30 m 坡度，阈值 5/10/15/20/25/30/40°；NoData 透明、不填 0° |
| B05 | `contours` | `layers[contours].legend[]`（2 类：计曲线/首曲线，`line_width_px`/`color`/`opacity`/`feature_count`） | 2 | 25 m 等高距、计曲线每 100 m；`zoom_behavior` 说明 z11–z12 只显示计曲线 |
| B06 | `hotspots` | `layers[hotspots].legend[]`（5 个展示等级，`color`/`label`/`group_count`） | 5 | 口径 `a_central_route_status=included` 且 `stone_map_eligible=true`，同参照坐标合并；`hotspots.totals`：46 组 / 890 条记录 / 890 个唯一对象 / 843 个唯一碑刻号；等级仅为展示分级，不代表碑刻实际间距 |
| B07 | `viewshed` | `layers[viewshed].legend[]`（可见 `#ffd166` α255 / 不可见 `#64748b` α150 / 未分析透明）+ `getViewshedVariants(manifest)` 视点单选 | 3 类 + 5 视点 | 单选视点，切视点只换可见图层；参数：半径 5000 m、眼高/目标高 1.7 m、步长 15 m、k=0.13；30 m DSM、不含 <30 m 遮挡体；"未分析"透明、不计入不可见 |
| B08 | `location_reliability` | `layers[location_reliability].legend.classes[]`（`B_solid` 实心圆 / `C_hollow` 空心圆）+ `legend.missing_sites`、`legend.unmapped_records`、`reliability.symbol_counts` | 2 类 | B 级实心圆=可靠定位点（68 个）；C 级空心圆=近似/示意定位点（43 个），不表示精确点位；未落图站点 5 个（G013、G077、G086、G087、G096），未落图中路记录 22 条，清单在 `location_reliability_unlocated.csv` / `location_reliability_unmapped_records.csv`；**空坐标保持为空，绝不填 0**，图上不画这些站点 |

集成页实测（1440×900，地图容器 1040×900，启动 z13.1，全部图层打开）：模块图层 13/13、宿主图层 2/2、样式源 11（模块 10 + 宿主 1）、总图层 15；图例条目数 `{elevation:9, slope:8, contours:2, hotspots:5, viewshed:3, reliability:2}`；首屏渲染要素 `{计曲线:79, 首曲线:248, 热点核心:42, 可靠性:99}`（`evidence/B_D12_integration_browser.json` → `normal.initial`，截图 `screenshots/B_D12_integration_01_overview.png`）。

B08 图例在集成页里的实际文案（`normal.initial.legendReliabilityText`）：

> B 级 · 实心圆（可靠定位点）（68 个） C 级 · 空心圆（近似/示意定位点）（43 个）；B 实心圆=可靠定位点；C 空心圆=近似/示意定位点，不表示精确点位。未落图站点 5 个（G013、G077、G086、G087、G096），未落图中路记录 22 条，清单见 location_reliability_unlocated.csv / location_reliability_unmapped_records.csv；空坐标保持为空，绝不填 0。

## 3 正常接入路径实测（`evidence/B_D12_integration_browser.json` → `normal`）

| 检查 | 结果 |
| --- | --- |
| 启动 | `ready=true`，`error=null`；13/13 模块图层、2/2 宿主图层、15 图层、11 源 |
| 图层开关（逐项关→开，读 `map.getLayoutProperty(id,'visibility')`） | 6/6 通过。elevation/slope 各 1 层；contours/hotspots/reliability 各 2 层（主线 + halo）；viewshed 关→5 层全 `none`，开→仅当前视点 S018 为 `visible`、其余 4 个 `none`（设计如此：一次只显示一个视点） |
| 可视域切换 `S018 → G046 → S018` | G046 时 `S018=none, G046=visible, state=G046`；切回 `S018=visible, G046=none`；图例单选高亮随状态更新 |
| 选择与事件 | `reg.selectHotspot('HS01')` → `{hotspotId:'HS01', siteId:'S001'}`；随后 `reg.selectSite('S001')` → 仍为 `{hotspotId:'HS01', siteId:'S001'}`（`selectSite` 不清空 `selectedHotspotId`，属现有契约行为，宿主若要单选高亮请自行用 `update({state})` 传入要清空的字段） |
| 等高线 LOD | z11.2：`minzoom=13`，渲染 计/首 `78 / 0`，HUD「等高线：仅 100 m 计曲线（首曲线 z≥13 显示）」；z13.2：渲染 `77 / 232`，HUD「计曲线 + 25 m 首曲线」（截图 `_02_zoom11_lod.png`） |
| 宿主 `setStyle` 重载（`host-v1 → host-v2`） | 自动重挂：重载后 `moduleLayerCount=13`、宿主图层 2 个保留、总图层 15、源 11、`visible` 六项全部保持 true、`contours intermediate minzoom=13`；`reloadOk=true`（截图 `_03_style_reload.png`）。重载后再点"全部隐藏/显示"：`d11b-elevation` `none → visible`，`update` 生效 |
| `destroy()` 卸载 | 模块图层 13 → 0，宿主图层 2 个保留，`isAttached()=false` |
| 卸载后重新注册（`fixBaseUrl()` 内部先 `destroy` 再 `registerLayers`） | 恢复 13/13 模块图层、15 图层、11 源，`isAttached()=true` |
| 网络 | 232 个资源响应（224 张 PNG、0 个 404）；16 个 `net::ERR_ABORTED` 全部是切到 G046 后 250 ms 内又切回 S018 时在途的 G046 z14 瓦片被取消（见 §6 说明） |
| 控制台 | 正常路径 `consoleErrors=0`、`pageErrors=0`（重跑前曾有 24 条 `queryRenderedFeatures` 报错，查明是集成页自己的状态轮询在图层尚未挂载时查询了不存在的图层，已改为先用 `map.getLayer(id)` 判断；模块本身无报错） |

## 4 D11 vs D12：宿主 `setStyle` 后模块图层丢失（真实缺陷，已在 D12 修复）

对照页面 `_d12_work/browser_check/style_reload_ab.html`（由工作区根 8768 端口提供，同时加载 D11_B 的 `1.0.0-d11` 与 D12_B 的 `1.1.0-d12`，两个地图各自用同一宿主样式注册全部图层可见，等待空闲后截图，再 `setStyle('host-v2')`，再等 2.5 s 截图；截图 `screenshots/B_D12_integration_10_d11_vs_d12_style_reload.png`）：

| 指标 | D11 `1.0.0-d11` | D12 `1.1.0-d12` |
| --- | --- | --- |
| setStyle 前模块图层 / 源 | 13 / 10（总 15 图层、11 源） | 13 / 10（总 15、11） |
| setStyle 后模块图层 / 源 | **0 / 0**（总图层只剩宿主 2 个、1 源） | 13 / 10（总 15、11，宿主 2 层保留） |
| setStyle 后 `isAttached()` | **仍返回 `true`**（陈旧判断，宿主无法感知丢失） | `true`（真实校验 13 个图层都在样式里） |
| `destroy` 方法 | 无 | 有 |
| 控制台错误 | 0（静默丢失，无任何报错） | 0 |

原因：D11 `registerLayers` 只在调用时把源和图层加进 `map.getStyle()`，宿主 `setStyle` 会用新样式整体替换，模块没有任何重挂机制，`isAttached()` 只返回注册时的闭包标志。D12 的处理：`attach()` 记录本模块新增的源/图层 id；监听 `styledata`，一旦 `attached && !attaching` 且发现任一模块图层不在样式中，就清空记录并重新 `attach()`；`isAttached()` 改为"attached 且 13 个图层都存在于 map"；`destroy()` 移除监听并调用 `removeLayer`/`removeSource`（仅限模块自己添加的 id）。`integration.html` 的"宿主切换底图样式（setStyle）"按钮和 `?fault=` 开关保留下来，C 可直接用它们复现/回归。

## 5 三类宿主侧加载失败：复现、判定与修复

集成页用 `?fault=...` 复现，每一项都截取了"故障态"与"修复后"两张图（`evidence/screenshots/B_D12_integration_04…09_*.png`）。

### 5.1 容器无高度（`?fault=zero-height`）

| 项 | 故障态 | 修复后（去掉 0 高度样式并 `map.resize()`） |
| --- | --- | --- |
| 地图容器尺寸 | **0 × 0** | 1040 × 900 |
| `registerLayers` 结果 | 成功，13 个图层已注册（模块不报错） | 13 个图层 |
| 瓦片请求 | 已发出 18 张（白白浪费） | 新增 57 张（累计 75 张 = 当前视口所需 z14 瓦片） |
| 渲染要素 | 0（无画布） | 计曲线 79 / 首曲线 248 / 热点 42 / 可靠性 99 |
| 控制台 / 页面错误 | 0 / 0 | 0 / 0 |

判定与修复：宿主 `#map` 没有有效高度时，MapLibre 只给出 0×0 画布，**没有报错**，最容易"页面一片空白却查不到原因"。集成页的诊断面板用 `画布尺寸` 一项直接标红。修复：给地图容器明确的尺寸（`position:absolute; inset:0` 或 `height:100%`，父元素 `#map-wrap{position:relative}` 且有高度）；若尺寸在初始化后才变化（如侧栏折叠、弹窗展开），调用 `map.resize()` 即可恢复绘制并补齐瓦片。

### 5.2 漏引 `maplibre-gl.css`（`?fault=no-css`）

| 项 | 故障态 | 修复后（补 `<link rel="stylesheet" href="./vendor/maplibre-gl.css">`） |
| --- | --- | --- |
| 样式表 | `cssLoaded=false`，`cssLinks=0` | `cssLoaded=true`，`cssLinks=1` |
| 右上角导航控件容器 `.maplibregl-ctrl-top-right` | `position: static`，盒子 `[0, 905, 1040, 20]`（整行流式排在画布左下方） | `position: absolute`，盒子 `[1001, 0, 39, 97]`（贴右上角） |
| 地图画布 | 1040×900，瓦片与图层正常渲染 | 同左 |
| 控制台 / 页面错误 | 0 / 0（无报错，只是样式缺失） | 0 / 0 |

判定与修复：漏引 CSS 时地图瓦片其实能画出来，但缩放/指南针按钮会掉到画布左下角变成一行无样式文字，Popup 也会错位；`console` 无任何报错，只能靠视觉或诊断面板里的 `maplibre CSS`/控件定位指标发现（集成页以"已加载，导航控件定位正常（absolute）"判定）。修复：宿主页面 `<head>` 引入与 `maplibre-gl.js` 同版本的 `maplibre-gl.css`（包内 `modules/spatial/layers/vendor/maplibre-gl.css` 可直接用）。

### 5.3 `baseUrl` 指到模块目录而不是包根（`?fault=bad-baseurl`）

| 项 | 故障态（`baseUrl=http://127.0.0.1:8767/modules/spatial/layers/`） | 修复后（`__D12_HOST.fixBaseUrl()` → `baseUrl=http://127.0.0.1:8767/`） |
| --- | --- | --- |
| 模块注册 | 成功，13 个图层已在样式里（矢量来自 `fetchLayersData`，也一起失败或为空） | 成功，13 个图层 |
| PNG 请求 | 72 张全部 **404**（如 `…/modules/spatial/layers/data/spatial/layers/elevation/14/13521/6420.png`） | 新增 75 张全部 **200** |
| 控制台错误 | 5 条 404 资源错误（`Failed to load resource: … 404`） | 0 |
| 渲染要素 | 0（栅格全缺；等高线/热点若有 data 另行判定） | 计曲线 79 / 首曲线 248 / 热点 42 / 可靠性 99 |

判定与修复：模块把 `baseUrl` 与清单里的 `tile_url_template`（`data/spatial/layers/...`）直接拼接。若宿主传入的是**模块文件所在目录**（很多人会写成 `new URL('./', import.meta.url)` 或 `./modules/spatial/layers/`），路径会变成 `…/modules/spatial/layers/data/spatial/layers/…`，全部 404；而 `registerLayers` 本身仍返回成功，只有瓦片加载失败在控制台留 404 记录。修复：`baseUrl` 必须是**包根**（含 `data/` 的目录，结尾带 `/`），即 `new URL('../../../', import.meta.url).href` 这种形式。`fixBaseUrl()` 演示了正确修复步骤：先 `registration.destroy()`（避免重复源/图层），再用正确 `baseUrl` 重新 `registerLayers`（或宿主直接改正配置后刷新页面）。

## 6 证据里的两个"看似异常、实为预期"的现象

1. **`net::ERR_ABORTED`（正常路径 16 个）**：可视域切换用例故意在切到 G046 后 250 ms 就切回 S018。MapLibre 在图层 `visibility` 变为 `none` 时会卸载该源正在加载的瓦片，于是 16 张 G046 的 z14 瓦片请求被浏览器中止，记为 `ERR_ABORTED`；服务器无 404、控制台无错误、切回 S018 后渲染正常（232 个响应中 224 张 PNG 成功，其余为 js/css/json/geojson）。真实用户快速来回切视点时也会看到同类记录，属预期行为，不是加载失败。
2. **`selectSite` 不清空 `selectedHotspotId`**：`reg.selectHotspot('HS01')` 后再 `reg.selectSite('S001')`，`getSelections()` 为 `{hotspotId:'HS01', siteId:'S001'}`。模块把"热点选中"和"站点选中"视为两个可并存的字段；如果宿主希望选站点时取消热点高亮，请在调用 `selectSite` 后 `update({ state: { ...state, selectedHotspotId: null } })`，或直接在 `state` 里两个字段一起改后 `update`。

## 7 给 C 的接入清单

1. 引入 `maplibre-gl.css` 与 `maplibre-gl.js`（同版本；包内 `vendor/` 可用）。
2. 地图容器有明确宽高；尺寸变化时 `map.resize()`。
3. `baseUrl` 指向含 `data/` 的包根并以 `/` 结尾；先 `fetch` 清单并 `validateLayersManifest`，再 `fetchLayersData(manifest, { baseUrl })`。
4. 宿主只保留一份 `state`（初始值可用 `manifest.default_layer_state` 与 `DEFAULT_OPACITY`），所有交互改 `state` 后 `reg.update({ state })` 或调 `reg.setLayerVisibility` 等便捷方法。
5. 图例按 `manifest.layers[].legend` 与 `TASK_CODES` 渲染；B08 必须带实心/空心两种符号语义与未落图清单入口，B07 必须带"未分析透明、不计入不可见"与视点单选；低缩放等高线/热点口径见 `zoom_behavior`。
6. 宿主换底图调用 `map.setStyle` 后无需重新注册（1.1.0-d12 自动重挂）；卸载时 `reg.destroy()`。
7. 若 C 的宿主还需要 `d11b-background`（仅 demo 用），需自行提供，`registerLayers` 不会添加它。
8. 接入完成后建议用 `integration.html`（正常 + `?fault=zero-height|no-css|bad-baseurl`）做一次回归，再对照 `docs/B_D12_integration.md` 核对数值；**与真实 C 主网页的端到端联调仍待进行**。

## 8 局限

- `integration.html` 只是按契约搭的模拟宿主，不能替代 C 真实主网页；真实页面的底图（若有在线瓦片/glyphs）、路由、状态管理与卸载时机都可能暴露新问题。
- 故障复现用 URL 开关驱动（`?fault=` 在 `<head>` 内联脚本里移除 CSS 或加 0 高度样式），是"人工复现"而非真实事故日志；修复方法已在同一页面实测生效（改样式 + `map.resize()`、补 `<link>`、`fixBaseUrl()`）。
- 浏览器为 headless Chrome + SwiftShader；未测试移动端触摸、窄屏布局与真实网络。
- D11/D12 A/B 对照只覆盖 `setStyle` 一种宿主行为；宿主若直接 `map.remove()` 后复用 `reg` 无意义，应先 `destroy()`。
- 控制台 24 条 `queryRenderedFeatures` 报错来自集成页自身轮询（已修），与模块无关；若 C 宿主也在图层未挂载前查询图层会触发同样的 MapLibre 报错，查询前请先 `map.getLayer(id)`。
