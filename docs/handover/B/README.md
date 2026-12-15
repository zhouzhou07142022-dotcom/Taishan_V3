# D10_B — 泰山中路空间数据修订与三维地形（成员 B）

版本 `B_D10_v1.0`（2026-12-15，契约 `1.0.0-draft`，分支 `dev-b-spatial`）。本目录是 D10 阶段成员 B 的完整工作包与交接包，按仓库相对路径组织，可直接合并到 `Taishan_V3` 工程根目录后使用。

## 内容

| 路径 | 说明 |
|---|---|
| `data/spatial/sites.csv` | 116 站点（29 列，UTF-8 BOM）；坐标分级 B68/C43/D5，其中 111 个有坐标 |
| `data/spatial/location_links.csv` | 1214 条记录位置关联（79 列）；中路 913 条中 8 条有 D10 改判，原值在 `d8_*` 列 |
| `data/spatial/location_quality.csv` | 1330 行质量台账（1214 链接行 + 116 站点行，27 列） |
| `data/spatial/sites.geojson` | 111 个 WGS84 点要素，坐标顺序 `[longitude, latitude]` |
| `data/spatial/terrain/manifest.json` | 地形资源清单（瓦片方案、zoom 11–14、bounds、terrain-RGB 编码、81 张瓦片逐张 SHA-256、DEM/资源条目） |
| `assets/terrain/taishan_dem_30m_wgs84.tif` | 研究区裁剪 Float32 DEM，EPSG:4326，EGM2008（361×433） |
| `assets/terrain/taishan_dem_30m_utm50n.tif` | 派生 30 m 米制 DEM，EPSG:32650（301×445） |
| `assets/terrain/web_terrain_rgb/{z}/{x}/{y}.png` | z11–z14 共 81 张 256×256 terrain-RGB RGBA 瓦片（4.1 MB） |
| `modules/spatial/terrain/index.js` | 三维地形模块：`mount(container, context)` 契约 + 编解码/校验/聚合/样式纯函数 |
| `modules/spatial/terrain/demo.html` | 独立三维原型（真实 111 站点 + 74 聚合点，贴合自检面板） |
| `modules/spatial/terrain/vendor/` | MapLibre GL JS 5.24.2 及许可（离线可用） |
| `scripts/spatial/build_d10_spatial.py` | 空间表构建 + C01–C17 内建检查（Python 标准库） |
| `scripts/spatial/build_terrain.py` | 地形裁剪/重投影/瓦片/清单构建（需 GDAL + numpy，QGIS Python 可用） |
| `scripts/spatial/validate_d10_spatial.py` | S01–S16 空间独立校验（Python 标准库） |
| `scripts/spatial/check_terrain_fit.py` | V01–V12 地形独立校验（自解码 PNG、schema 校验、贴合复算） |
| `tests/B_D10_module_check.mjs` | T01–T13 模块测试（`node --test`） |
| `tests/B_D10_results.csv` | 全部测试用例结果（C/S/V/T/P/K 共 70 条，全部 PASS） |
| `docs/B_D10_quality.json` | 质量报告：输入/输出哈希、统计、8 条修订明细、站点统计、问题、限制、C01–C17 |
| `docs/B_D10_handover.md` | 交接回执（口径、地形处理、模块契约、测试结论、提交、给 C 的接入说明） |
| `docs/B_D10_issues.csv` | 问题台账 I10–I15 |
| `evidence/` | 构建/校验/测试终端输出、结构化校验结果、贴合 CSV、浏览器证据、4 张截图 |

## 关键数字（中路 913 条，central_913）

| 指标 | D8 基线 | D10 | 说明 |
|---|---:|---:|---|
| 坐标 C / D 级 | 883 / 30 | **891 / 22** | 8 条 multi_candidate 改判为 specific_site |
| 可制图记录 `map_eligible` | 883 | **891** | |
| 石刻可制图 `stone_mapped` | 882 | **890** | 只排除 A2384 非石质对象 |
| 可靠高程记录（全部 / 石刻） | 664 / 663 | **672 / 671** | `location_links.csv` 的 `reliable_elevation` 为石刻口径 671；`quality.json` 派生 672 含 A2384 |
| 可制图站点 / 可靠高程站点 | 61 / 40 | **63 / 42** | 新增 G037 白云洞、G038 青云洞 |
| 待复核 `review_required` | 153 | **145** | |

站点：116 行，111 个有坐标（B 68 / C 43 / D 5），5 个无坐标（G013、G077、G086、G087、G096）；111 站点按同参照坐标合并为 74 个聚合点；站点外接范围 `[117.073533, 36.1826051, 117.1275933, 36.275453]`。

地形：研究区 `[117.06, 36.165, 117.16, 36.285]`，原始数据 Copernicus GLO-30（`33bed0881c0f065a3e82c699ab72872f0a8b97cc341c055eb8e19dbb11323e31`，**不随包再分发**）；z14 瓦片解码 vs Float32 DEM 双线性 @111 站点：max 0.40 m，mean 0.046 m，≤2 m 111/111；瓦片解码 vs `sites.csv.elevation_m`：max 0.497 m，mean 0.182 m；坐标顺序 `[lon, lat]` 校验 111/111 PASS。

## 运行步骤

在完整工作区布局下（本包位于 `<工作区>/D10_B`，同级有 `D8_B_EXPANSION/`、`_d10_work/A_D10/`、`_cache_D8/terrain_raw/`、`Taishan_V3_D9_test/docs/contracts/`）：

```bash
# 1) 重建空间表（只读输入：A D10 sources/inscription_texts + D8_B_EXPANSION）
PYTHONIOENCODING=utf-8 python D10_B/scripts/spatial/build_d10_spatial.py

# 2) 独立校验空间表（S01–S16，写 evidence/B_D10_spatial_validation.json）
PYTHONIOENCODING=utf-8 python D10_B/scripts/spatial/validate_d10_spatial.py

# 3) 重建地形资源（需 GDAL/numpy；下面是本机 QGIS Python 路径）
"C:/Users/12592/AppData/Local/Programs/QGIS 3.44.16/apps/Python312/python.exe" D10_B/scripts/spatial/build_terrain.py

# 4) 独立校验地形（V01–V12）
"C:/Users/12592/AppData/Local/Programs/QGIS 3.44.16/apps/Python312/python.exe" D10_B/scripts/spatial/check_terrain_fit.py

# 5) 模块测试（T01–T13）
cd D10_B && node --test tests/B_D10_module_check.mjs

# 6) 本地查看独立三维原型（以包根为站点根，http://127.0.0.1:8765/modules/spatial/terrain/demo.html）
cd D10_B && python -m http.server 8765 --bind 127.0.0.1
```

浏览器证据（`evidence/browser_prototype_check.json` 与 4 张截图）由工作区辅助脚本 `_d10_work/browser_check/run.mjs`（Chrome headless + puppeteer-core，不随包）生成；无头软件渲染首屏约 30 s，真实 GPU 浏览器更快。

## 模块调用（给 C）

```js
import { mount } from './modules/spatial/terrain/index.js';
// 页面先加载 MapLibre GL JS（可复用 modules/spatial/terrain/vendor/maplibre-gl.js 与 .css）

const controller = mount(document.getElementById('map'), {
  data: { sitesGeojson, terrainManifest: manifest },   // data/spatial/sites.geojson + data/spatial/terrain/manifest.json
  resources: { terrainManifest: manifest, terrainBaseUrl: '/' }, // 站点根：拼接瓦片相对路径 assets/terrain/web_terrain_rgb/...
  state: { selectedSiteId: null },
  dispatch,                       // 可选：站点选择事件回传宿主
  options: { exaggeration: 1.25 },
  maplibregl,                     // 可选：显式注入；缺省取 globalThis.maplibregl
});
const info = await controller.ready;  // { ok, loaded, siteCount: 111, aggregationPoints: 74, validation, style, terrainSource }
controller.update({ state: { selectedSiteId: 'G003' } });
controller.destroy();
```

返回对象：`{ map, ready, update, destroy, aggregation, validation, getSelection, getMap }`。缺少 MapLibre、站点 GeoJSON 或 manifest 时不会抛未捕获异常，`ready` 解析为 `{ ok: false, error }` 且可安全 `destroy()`。模块不保存第二份全局状态，全部通过 `context.state / update() / dispatch` 与宿主同步；不依赖在线 glyphs 或字体。

## 问题与限制

- 遗留问题 I10–I15 见 `docs/B_D10_issues.csv`：I10 玉皇庙/丈人峰 3 条未改判；I11 G013 无坐标 18 条保持 D 级；I12 象鼻峰未收录 1 条保持区域级；I13 地形资源入库/托管方式待 C 确认；I14 8 条改判待 A/C 复核；I15 高程为 DSM/EGM2008 站点参照点采样，非碑刻实测海拔。
- 坐标为站点参照点，不是碑刻单体实测坐标；未套用 `offset_text` 偏移；高程为 Copernicus GLO-30 DSM 双线性采样（EGM2008）。
- 非中路 301 条随表保留，D10 未复核、未改判。
- 原始 DEM 与 A 文化数据仅只读使用，不随本包再分发。

## 资源包与校验

- 资源包：`泰山V3_D10_B端空间与地形_v1.0.zip`（工作区根目录，顶层目录 `D10_B/`，含本包全部文件，含 `assets/terrain/**` 与截图）。
- 校验文件：同目录 `泰山V3_D10_B端空间与地形_v1.0.zip.sha256`（`sha256sum` 格式）。校验：`sha256sum -c "泰山V3_D10_B端空间与地形_v1.0.zip.sha256"`。
- 仓库 Git 提交只包含代码、小型结构化数据、manifest、文档、测试与文本/JSON 证据；`assets/terrain/` 二进制与截图只随资源包交付（I13）。仅检出仓库分支时，`assets/terrain/` 为空，T13 与 demo 会因缺瓦片失败；先解压资源包放回 `assets/terrain/` 即可，校验脚本 `validate_d10_spatial.py` 无需瓦片。

## 仓库提交

- 仓库副本：`Taishan_V3_D10_test`，分支 `dev-b-spatial`（基点 `c7e147de4c9164f8c2c849e1018f8e289192b95a`）。
- 交付提交与文档补记提交 SHA 见 `docs/B_D10_handover.md` 第 10 节。仓库本地设 `core.autocrlf=false`，已提交的 32 个交付文本文件与资源包逐字节一致（SHA-256 可直接对照）。
- **已推送**：经用户确认后 `git push -u origin dev-b-spatial`，`e0eb1ba..8609d2b`，`origin/dev-b-spatial` 指向 `8609d2b`（本机经代理 `127.0.0.1:7890` 连接 GitHub；`main` 仍为 `e0eb1ba`）。推送状态补记提交见 `git log`，PR 由 C 协调发起。
