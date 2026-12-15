# D11_B — 六项空间专题图层（成员 B）

版本 `B_D11_v1.0`（图层清单 `B_D11_layers_v1.0`，2026-12-15，契约 `1.0.0-draft`，分支 `dev-b-spatial`）。本目录是 D11 阶段成员 B 的完整工作包与交接包，按仓库相对路径组织，可直接合并到 `Taishan_V3` 工程根目录后使用。

## 内容

| 路径 | 说明 |
|---|---|
| `data/spatial/layers/manifest.json` | 图层清单：6 图层（B03–B08）、23 项资源、参数/图例/阈值/限制与逐资源 SHA-256，通过 `resource_manifest.schema.json` |
| `data/spatial/layers/elevation/` | B03 高程分层：`elevation_bands_4326.tif`（361×433，9 级）+ z11–z14 共 81 张 RGBA 瓦片 |
| `data/spatial/layers/slope/` | B04 坡度：`slope_degrees_utm50n.tif`（Float32 度）、`slope_classes_utm50n.tif`（8 级）+ 81 张瓦片 |
| `data/spatial/layers/contours.geojson` | B05 等高线 410 条（25 m 间距，每 100 m 计曲线 66 / 首曲线 344，57 级 125–1525 m，19348 顶点） |
| `data/spatial/layers/viewshed/` | B07 可视域 5 视点：`<vp>/viewshed_<vp>_utm50n.tif` + 每视点 81 张瓦片（共 405 张） |
| `data/spatial/viewshed_parameters.csv` | B07 视点参数与统计（5 行 × 35 列：半径 5000 m、眼高/目标高 1.7 m、步长 15 m、k=0.13 等） |
| `data/spatial/layers/hotspots.geojson` / `hotspot_sites.csv` / `hotspot_summary.json` | B06 碑刻聚合与文化热点：46 组、74 站点、890 条记录 = 890 唯一对象、671 可靠高程 |
| `data/spatial/layers/location_reliability.geojson` + 2 个清单 CSV | B08 定位可靠性：111 点（B 实心 68 / C 空心 43）；未落图 5 站、未落图中路记录 22 条 |
| `modules/spatial/layers/index.js` | 图层模块：`mount(container, context)` + `registerLayers(map, context)` 契约 + 校验/样式/统计纯函数 |
| `modules/spatial/layers/demo.html` | 独立原型（六图层卡片、图例、视点单选、Top-10 热点、诊断面板、事件日志） |
| `modules/spatial/layers/vendor/` | MapLibre GL JS 5.24.2 及许可（离线可用） |
| `scripts/spatial/build_layers.py` | 六图层构建 + manifest/quality 生成 + C01–C19 内建检查（QGIS Python / GDAL / numpy / shapely） |
| `scripts/spatial/validate_layers.py` | V01–V16 独立复算校验（不导入构建脚本） |
| `tests/B_D11_module_check.mjs` | T01–T14 模块测试（`node --test`） |
| `tests/B_D11_cases.csv` | 63 条用例设计（C/V/T/P/K） |
| `tests/B_D11_results.csv` | 全部用例结果（63 条，全部 PASS） |
| `docs/B_D11_quality.json` | 质量报告：输入/输出哈希、图层统计、C01–C19 检查、可视域参数、限制 |
| `docs/B_D11_handover.md` | 交接回执（口径与参数、模块契约、测试结论、提交、给 C 的接入说明） |
| `docs/B_D11_issues.csv` | 问题台账 I16–I21 |
| `evidence/` | 构建/校验/模块测试/浏览器终端输出、结构化校验结果、11 张截图 |

## 关键数字

| 图层 | 任务 | 关键数字 |
|---|---|---|
| 高程分层 | B03 | 阈值 `[200,400,600,800,1000,1200,1400,1500]` m，9 级；有效 156313 像元；81 瓦片 |
| 地形坡度 | B04 | Horn 3×3 / UTM50N 30 m / 单位度；mean 16.48°、p90 35.09°、max 57.90°；有效 132171，NoData 1774 |
| 等高线 | B05 | 间距 25 m、计曲线 100 m、简化 10 m；410 条（66/344）、57 级、19348 顶点 |
| 热点 | B06 | 46 组 / 63 有记录站 / 74 同坐标站 / 890 记录 = 890 对象（843 + 47）/ 671 可靠高程；HS01 岱庙 123 条 |
| 可视域 | B07 | 5 视点（S018 玉皇顶、G046 瞻鲁台、S014 南天门、S010 中天门、S001 岱庙）；半径 5000 m、15 m 步长、k=0.13；405 瓦片 |
| 定位可靠性 | B08 | 111 点 = B 实心 68 (`#2dd4bf`) + C 空心 43 (`#fbbf24`，填充 0.12)；未落图 5 站 / 22 条中路记录 |

图层资源目录共 583 文件（567 PNG 瓦片 578396 B + 8 GeoTIFF 515821 B + 8 CSV/GeoJSON/JSON）；manifest 288707 B。

## 运行步骤

在完整工作区布局下（本包位于 `<工作区>/D11_B`，同级有只读的 `D10_B/`，仓库契约在 `Taishan_V3_D11_test/docs/contracts/`；可用环境变量 `D11_D10_ROOT` 指定 D10 根目录）：

```bash
# 1) 重建六图层（需 GDAL/numpy/shapely；下面是本机 QGIS Python 路径，约 56 s）
"C:/Users/12592/AppData/Local/Programs/QGIS 3.44.16/apps/Python312/python.exe" D11_B/scripts/spatial/build_layers.py

# 2) 独立复算校验（V01–V16，写 evidence/B_D11_layers_validation.json）
"C:/Users/12592/AppData/Local/Programs/QGIS 3.44.16/apps/Python312/python.exe" D11_B/scripts/spatial/validate_layers.py

# 3) 模块测试（T01–T14）
cd D11_B && node --test tests/B_D11_module_check.mjs

# 4) 本地查看独立原型（以包根为站点根，http://127.0.0.1:8766/modules/spatial/layers/demo.html）
cd D11_B && python -m http.server 8766 --bind 127.0.0.1
```

浏览器证据（`evidence/browser_layers_check.json` 与 11 张截图）由工作区辅助脚本 `_d11_work/browser_check/run.mjs`（Chrome headless + puppeteer-core，不随包）生成；无头软件渲染首屏约 30 s，真实 GPU 浏览器更快。

## 模块调用（给 C）

```js
import { mount, fetchLayersData } from './modules/spatial/layers/index.js';
// 页面先加载 MapLibre GL JS（可复用 modules/spatial/layers/vendor/maplibre-gl.js 与 .css）

const data = await fetchLayersData(manifest, { baseUrl: '/' });
const controller = mount(document.getElementById('map'), {
  manifest, data, baseUrl: '/',      // 站点根：拼接 data/spatial/layers/... 瓦片与矢量
  state: { visible: { elevation: true }, activeViewshed: 'S018' },
  dispatch,                          // 可选：HOTSPOT_SELECTED / SITE_SELECTED 回传宿主
  maplibregl,                        // 可选：显式注入；缺省取 globalThis.maplibregl
  options: { center: [117.105, 36.234], zoom: 13.3 },
});
const info = await controller.ready; // { ok, loaded, layerCount: 6, resourceCount: 23, validation, style, ... }
controller.setLayerVisibility('slope', true);
controller.setActiveViewshed('G046');
controller.setOpacity('elevation', 0.5);
controller.selectHotspot('HS01');
controller.destroy();
```

也可对宿主已有地图调用 `registerLayers(map, { manifest, data, baseUrl, dispatch })`，仅添加 10 个源 / 13 个图层（不含背景），返回 `{ attach, detach, isAttached, update, setLayerVisibility, setOpacity, setActiveViewshed, selectHotspot, selectSite, getState, getSelections, layerMapIds }`。缺少 MapLibre、manifest 或数据时 `mount` 不抛未捕获异常，`ready` 解析为 `{ ok:false, error }`；模块不保存第二份全局状态，不依赖在线 glyphs，底图由宿主提供。

## 问题与限制

- 遗留问题 I16–I21 见 `docs/B_D11_issues.csv`：I16 热点为相同参照坐标合并的关联集中度（非实际间距）；I17 坐标均为站点参照点，C 级为近似/示意定位，未落图 5 站/22 条记录仅 CSV 清单；I18 可视域为 30 m DEM 径向视线（无植被/建筑遮挡，未分析 ≠ 不可见）；I19 高程/坡度/等高线由 30 m DSM 派生，仅作示意；I20 瓦片与 GeoTIFF 入库/托管方式沿用 D10 I13 待 C 确认；I21 接口为草案契约，D12 集成时反馈调整。
- 无坐标站点与未落图记录绝不填 0；栅格 NoData 用 255/-9999，瓦片 `alpha=0` 且 RGB=0。
- 原始 DEM 与 A 文化数据仅只读使用，不随本包再分发。

## 资源包与校验

- 资源包：`泰山V3_D11_B端空间专题图层_v1.0.zip`（工作区根目录，顶层目录 `D11_B/`，含本包全部文件，含瓦片/GeoTIFF 与截图）。
- 校验文件：同目录 `泰山V3_D11_B端空间专题图层_v1.0.zip.sha256`（`sha256sum` 格式）。校验：`sha256sum -c "泰山V3_D11_B端空间专题图层_v1.0.zip.sha256"`。
- 仓库 Git 提交只包含代码、脚本、manifest、小型结构化数据（GeoJSON/CSV/JSON）、文档、测试与文本/JSON 证据；`data/spatial/layers/**` 下的 PNG/TIF 与截图只随资源包交付（I20）。仅检出仓库分支时，栅格图层会因缺瓦片/ TIF 无法离线显示（矢量三图层与模块测试 T01–T14 不受影响，T10 在缺少 D10 主表时跳过）；先解压资源包放回对应目录即可。

## 仓库提交

- 仓库副本：`Taishan_V3_D11_test`，分支 `dev-b-spatial`（承接 D10 提交 `928b4b5`）。
- 交付提交：`92d969ebb5a291048eaca02a661fbfd69e0b5538`（简写 `92d969e`；`D11-B: add six spatial thematic layers, layer module and validation evidence`）；文档补记提交 `D11-B: record delivery commit sha in handover` 紧随其上（SHA 见 `git log -2`，说明见 `docs/B_D11_handover.md` 第 9 节）。仓库本地设 `core.autocrlf=false`，已提交的文本文件与资源包逐字节一致（SHA-256 可直接对照）。
- **已推送**：经用户明确确认后已执行 `git push origin dev-b-spatial`（本机经代理 `127.0.0.1:7890` 连接 GitHub；`main` 未改动，仍为 `e0eb1ba`），`origin/dev-b-spatial` 现指向 `D11-B: record push status in handover` 提交（`git log -1 origin/dev-b-spatial` 复核）。PR 由 C 协调发起（base `main`，compare `dev-b-spatial`）。
