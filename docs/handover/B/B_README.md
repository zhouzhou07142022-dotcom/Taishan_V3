# D14-B 最终验收与资源交付 — 校验与重新加载说明（B_README）

版本 `B_D14_v1.1`（D14 RC2，2026-12-20；A 端已审主题并入、模型/计数重生成、G013 候选复核）。本文件面向 C 端（前端）与 A 端（文化）：说明如何校验资源包、以静态服务重新加载、接入 C 主网页时的检查清单，以及必须保留的署名、许可与免责声明。包内另有 `docs/B_CHANGELOG.md`（变更）、`docs/B_final_limitations.md`（局限与未决问题）、`docs/B_final_acceptance.csv`（验收清单）、`docs/B_final_quality.json`（质量报告）、`docs/B_D14_handover.md`（交接回执）、`docs/B_D14_issues.csv`（问题台账）、`docs/B_D14_g013_review.md`（G013 候选复核）。

## 1 包内有什么

| 路径 | 内容 |
|---|---|
| `data/spatial/` | 空间表（`location_links.csv` 1,214 条关联记录、`sites.csv` 116 站点、`sites.geojson`、`location_quality.csv`、`viewshed_parameters.csv`）；`terrain/manifest.json`；`crossfilter/spatial_model.json`（`B_D13_spatial_model_v1.1`）与 `crossfilter/inputs/`（A 端分期字典与 D14 RC2 人工审核版主题表 `inscription_themes.csv`：approved 1,047 / pending 98 / rejected 2） |
| `data/spatial/layers/` | 六图层数据资产（冻结，与 D12 一致）：7 套专题瓦片 567 张 PNG、8 个 GeoTIFF、`contours.geojson`（410 条）、`hotspots.geojson`（46 组）、`hotspot_sites.csv`（74 行）、`hotspot_summary.json`、`location_reliability.geojson`（111 点）、未落图/未落图记录清单、`manifest.json` |
| `assets/terrain/` | 2 个 DEM GeoTIFF（WGS84 423,592 B / UTM50N 364,656 B）与 81 张 terrain-RGB 瓦片（z11–z14，4,126,421 B） |
| `modules/spatial/` | `crossfilter/index.js`（1.0.0-d13）、`layers/index.js`（1.2.0-d13，含 `integration.html` 自检页、`demo.html`、`vendor/` MapLibre GL JS 5.24.2）、`terrain/index.js`（1.0.0-d10，含 `demo.html`、`vendor/`） |
| `scripts/spatial/` | 14 个生成与校验脚本（D10–D14：`build_d10_spatial.py`、`build_terrain.py`、`build_layers.py`、`build_d13_model.py`、`validate_*.py`、`check_*.py`、`gen_d13_spatial_counts.mjs`、`benchmark_d12_layers.py`、`probe_d12_tile_zoom.mjs`） |
| `tests/` | `B_D13_module_check.mjs`（31 项模块测试）、`B_D14_crossfilter.csv`（1,777 行独立复算）、D11–D13 用例/结果/校验表 |
| `docs/` | 本次最终交付：`B_README.md`、`B_CHANGELOG.md`、`B_final_acceptance.csv`、`B_final_quality.json`、`B_final_limitations.md`、`B_D14_issues.csv`、`B_D14_handover.md`、`B_D14_g013_review.md`；沿用：`B_D13_integration.md`、`B_D13_spatial_counts.json`（v1.1 重生成）、D12/D13 报告与问题台账 |
| `evidence/` | D12–D14 证据 JSON 与终端日志（`B_D14_crossfilter.*`、`B_D14_deploy_check.*`、`B_D14_module_test_terminal.txt`、`B_D14_reload_check.*`、`B_D14_theme_bridge_rerun.*`、`B_D14_g013_verification.json`）与 36 张截图（D14 为 `B_D14_01…07_*.png`，含 `B_D14_05_filter_theme_t01.png`） |
| `resources/B_SHA256SUMS.txt` | 全包 794 个文件的 SHA-256 清单（不含自身） |

包统计：795 个文件、55,107,791 B；公开部署目录 `data/`、`assets/`、`modules/` 共 688 个文件、13,801,480 B（其中 648 张 PNG 瓦片）。

与 D13_B 的差异：新增 130 个文件、删除 0 个；共同文件 665 个中仅 13 个变更（FRZ-06 允许：integration.html、README.md、package.json 与 D14 RC2 重生成的空间模型、计数快照、主题输入、crossfilter 常量、复算脚本/测试/交叉筛选证据，共 13 个文件）。

## 2 校验

```bash
# 1) 资源包整体（.zip 与 .zip.sha256 需在同一目录）
sha256sum -c "泰山V3_D14_B端最终验收与资源交付_v1.1.zip.sha256"
# PowerShell 可用：Get-FileHash .\泰山V3_D14_B端最终验收与资源交付_v1.1.zip -Algorithm SHA256
# 2) 包内逐文件（解开 zip 后在 D14_B 目录）
cd D14_B
sha256sum -c resources/B_SHA256SUMS.txt
```

- `resources/B_SHA256SUMS.txt` 为 `<sha256>  <相对路径>` 格式（UTF-8、LF），覆盖除自身外的全部 794 个文件（含 PNG/TIF 与 `docs/B_final_quality.json`），共 794 行。
- `docs/B_final_quality.json` 的 `hashed_files`（99 项）只列数据/模块/脚本/文档/证据等非二进制文件，排除 `.png/.tif/.tiff`、质量报告自身与 SHA 清单自身；二进制栅格以 `resources/B_SHA256SUMS.txt` 为准。
- 资源包 zip 的字节数与 SHA-256 记录在旁文件 `.zip.sha256` 与工作区 `_d14_work/zip_verify.json`（不写入包内，避免自引用）；K01–K03 结果见 `docs/B_final_quality.json` 的 `validation.zip_verify`。

## 3 以静态服务重新加载（C 可依此复现）

D14 已把地形瓦片、DEM 与空间表一并冻结进包内，**只需部署 `D14_B` 的内容**，不再依赖 `D10_B/` 或任何外部网络（MapLibre 亦为 vendor 离线文件）。

### 3.1 本地复现

```bash
# 在 D14_B 的上一级目录启动纯静态服务（无需构建）
python -m http.server 8080 --bind 127.0.0.1
# 浏览器打开：
#   http://127.0.0.1:8080/D14_B/modules/spatial/layers/integration.html
```

公开部署（与 D14 部署检查的模拟一致）：把 `D14_B/` 内的 `data/`、`assets/`、`modules/` 原样放到站点的 `/public/taishan/` 子路径下（即 `D14_B/` 的内容作为 `/public/taishan/` 的根），页面地址为 `https://<域名>/public/taishan/modules/spatial/layers/integration.html`。页面与模块内全部使用相对路径（DEP-01、DEP-02），无需改写；跨源加载需服务端开启 CORS，推荐同源子路径部署。

### 3.2 预期观测（与 `evidence/B_D14_reload_check.json` 67/67 PASS 对应）

| # | 操作 | 预期结果 | 证据项 |
|---|---|---|---|
| 1 | 打开页面（初始 2D、central、无筛选） | 计数 913 / 890 / 671（命中/展示/可靠高程）；模块图层 13、attached=true；crossfilter 1.0.0-d13 / layers 1.2.0-d13，模型 `B_D13_spatial_model_v1.1`（1,214 记录 / 116 站点 / 46 热点；主题 approved 1,047 / 772 目录，pending 98、rejected 2，主题选项 T01–T12）；图例条目 9 / 8 / 2 / 5 / 3 / 2（高程/坡度/等高线/热点/可视域/可靠性，随图层加载顺序见 `boot.legendCounts`）；首屏渲染 contours_index 78、contours_intermediate 242、hotspots 42、reliability 99（随视口略有差异） | `boot.*`（含 `boot.themeReviewed`） |
| 2 | 查看署名与免责 | 公开「许可与署名」卡片可见，内容取自 manifest.attribution / manifest.license；无重复 attribution 控件；免责文案含 5 关键词（理论分析、不含植被/建筑遮挡、仅作地形通视理论示意、不替代现场勘测、不构成真实观景保证） | `attribution.*`、`disclaimer.viewshedTheoreticalOnly` |
| 3 | 切换到 full 范围 | 计数 1,214 / 1,167 / 882；动态提示“热点外 217 条（其中可靠高程 197 条）” | `fullScope.*` |
| 4 | full 范围下筛选 朝代=唐 | 计数 7 / 7 / 7；动态提示“热点外 0 条（其中可靠高程 0 条）”（由当前计数计算，不再是固定文案） | `fullTangDynamic.*` |
| 5 | 清空筛选，central 范围筛选 朝代=唐（F01） | 计数 7 / 7 / 7；页面摘要 `datasetScope=central（central · 中路范围）· filters: periods=[唐]` | `filter.F01.*` |
| 6 | 清空筛选，central 范围筛选 主题=山水与景观（T01） | 计数 344 / 337 / 263（站点 50、热点内 337、热点外 0）；页面摘要含 `themes=[T01]`；计数卡提示“approved=1047 条 / 772 个目录，pending=98、rejected=2 不参与筛选” | `filter.themeT01.*`（`filter_theme_t01` 截图） |
| 7 | 清空筛选，选中 A2429 | 站点 G057 / 热点 HS09；坐标 117.1109933, 36.2068066（site_reference）；可靠性 `C_hollow · hollow_ring · C 级 · ±50 m · 代理点`（proxy_point=true）；HS09 当前 35 条（等级 4），静态基线 35（等级 4） | `selection.A2429.*` |
| 8 | 切换 3D 地形 | terrain 启用（source=`d13b-terrain`、exaggeration 1.25、pitch 60）；地形瓦片 20 张全部 200、共 900,298 B，URL 位于部署前缀下 `.../assets/terrain/web_terrain_rgb/{z}/{x}/{y}.png`；计数/选中/DOM 不变 | `view3d.*` |
| 9 | 切回 2D，然后整页 reload | 2D 关闭地形且数据不变；reload 后回到初始 central 无选中、模块图层 13、attached=true、计数 913 / 890 / 671，刷新阶段 86 个请求全部在该前缀下 200；全程 227 请求 200、8,771,587 B，console error 0 / page error 0，无外部请求与旧路径引用 | `back2d.*`、`reload.*`、`server.*`、`browser.*` |

### 3.3 URL 参数

- `?terrainBase=<url>`：覆盖地形瓦片根地址（默认是包内 `assets/terrain/web_terrain_rgb/`，按页面相对解析）。
- `?env=lowmem|caution|nowebgl|...`：移动端/低配能力模拟（D13 证据）：fallback 强制 2D 并显示降级横幅，caution 可继续 3D；生产由宿主调用模块 `evaluateTerrainCapability(env)`。
- `?fault=zero-height|no-css|bad-baseurl`：宿主侧故障复现与页面内修复（D13 证据）。

## 4 接入 C 主网页检查清单

1. 模块版本：`modules/spatial/crossfilter/index.js`（1.0.0-d13）、`modules/spatial/layers/index.js`（1.2.0-d13）、`modules/spatial/terrain/index.js`（1.0.0-d10）；契约 `1.0.0-draft`。不要混用 D11/D12 旧模块。
2. `baseUrl` 指向包含 `data/spatial/layers/**` 的**包根**并以 `/` 结尾（如 `https://<域名>/public/taishan/`），不要指向 `modules/spatial/layers/`。
3. 引入 `maplibre-gl.css` 与 `maplibre-gl.js`（可直接使用包内 `modules/spatial/layers/vendor/` 的 5.24.2，或宿主自带同版本）；容器必须有非零高度（否则画布 0×0）。
4. 加载顺序：`loadSpatialModel()` → `validateSpatialModel(model)` → fetch `data/spatial/layers/manifest.json` → `validateLayersManifest` → `fetchLayersData(manifest, {baseUrl})` → `registerLayers(map, {manifest, data, baseUrl, state, sharedState, model, dispatch})`。
5. 状态联动：宿主持有唯一共享状态；每次 `dispatch` 后调用 `registration.applySharedState(state)`；`getSpatialCounts()` 取计数、`getSelectionDetail()` 取选中详情、`getSpatialState()` 取派生状态。
6. 计数口径：展示全集 `display_records` 与可靠高程子集 `reliable_elevation_records` 分开展示（未可靠高程不混入可靠统计）；`elevationRange` 只筛可靠高程；热点浮窗/图例读当前计数字段（`stone_mapped_records` / `class`），`static_*` 仅作 D12 基线对照；`themes` 仅匹配 `review_status=approved` 标签（A 端 D14 RC2：approved 1,047 条 / 772 个目录，pending 98 与 rejected 2 不参与筛选，不要显示未审标签）；`__unconfirmed__` 不是第 13 类，主网页须按 A 端 bridge 的 `queryView` 语义先处理（仅覆盖 recordStatus 且无 approved 标签的目录 141 条），不能直接传给 B 的 `filterSpatialRecords`（会命中 0）。
7. 3D 地形：`applyViewMode('3d')` 或 `map.setTerrain`（source=`d13b-terrain`）；默认瓦片来自包内 `assets/terrain/web_terrain_rgb/`，无需 `terrainBase`；如迁移地形目录再传 `terrainBase`。宿主 `map.setStyle` 切换底图后模块自动重挂（≥1.2.0-d13），无需手工重注册。
8. 文案与署名：保留「许可与署名」卡片（读取 manifest.attribution / license）与可视域免责声明 5 关键词（理论分析、不含植被/建筑遮挡、仅作地形通视理论示意、不替代现场勘测、不构成真实观景保证）；图例注明热点为“相同参照坐标合并的展示分级”、可靠性为“坐标为站点参照点，不是碑刻单体实测坐标；B 级实心=可靠定位点（68 个），C 级空心=近似/示意定位（43 个，含代理点）；空坐标 5 站（含 G013 候选）不落图”、等高线“z11–z12 仅 100 m 计曲线，z13 起 25 m 首曲线”、可视域“未分析区域不渲染”、主题“仅收录 review_status=approved 标签（approved 1,047 / 772 目录，pending 98、rejected 2 不参与）”，并区分展示全集与可靠高程子集。

自检与回传：接入后把 `integration.html` 按同一部署前缀放置并比对 §3.2 的 8 项观测；在 C 主网页重复 §3.2 的初始/reload/3D 三项，回传真实页面截图与失败记录给 B 归档（I28、XC-01）；公开上线后把 URL 提供给 B 运行 `check_d14_deploy.py --base-url` 复检（GATE-03、XC-02）。

## 5 必须保留的署名与许可

| 资源 | 署名（attribution） | 许可（license） |
|---|---|---|
| 六图层数据资产 `data/spatial/layers/**` | `© ESA / Airbus — Copernicus DEM GLO-30; © OpenStreetMap contributors (ODbL); D10-B spatial tables (member B)` | `Copernicus DEM free licence (ESA/Airbus), attribution required; ODbL for OpenStreetMap-derived reference coordinates` |
| 地形 `assets/terrain/**`、`data/spatial/terrain/manifest.json` | `© ESA / Airbus — Copernicus DEM GLO-30; © OpenStreetMap contributors (ODbL) for site reference coordinates` | `Copernicus DEM free licence (ESA/Airbus), attribution required` |
| MapLibre GL JS 5.24.2（`modules/spatial/layers/vendor/`、`modules/spatial/terrain/vendor/`） | MapLibre GL JS contributors | BSD-3-Clause（`maplibre-gl.LICENSE.txt` 随包） |

- 地形来源：Copernicus DEM GLO-30 (COP30), European Space Agency / Airbus；source_url：<https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N36_00_E117_00_DEM/>；原始 Copernicus 瓦片 `Copernicus_DSM_COG_10_N36_00_E117_00_DEM.tif`（46,546,418 B，sha256 `33bed0881c0f065a3e82c699ab72872f0a8b97cc341c055eb8e19dbb11323e31`）不随包再分发，仅记录来源/大小/SHA-256。
- 页面必须公开可见署名与许可（D14 集成页为「许可与署名」卡片，`attribution.visible` / `attribution.manifestValues` / `license.manifestValues` PASS），并关闭 MapLibre 默认 attribution 控件避免重复。
- 可视域与地形派生图层必须附免责声明：**仅作地形通视理论示意，不含植被/建筑遮挡，不替代现场勘测，不构成真实观景保证**。

## 6 关键数字速查

| 项目 | 数值 |
|---|---|
| 空间模型 | 1,214 条关联记录 / 116 站点 / 46 热点组；分期已映射 913、未映射 301；主题 approved=1047（772 个目录）/ pending=98 / rejected=2（共 1147 行）；可靠高程 882（mismatch 0）；有 hotspot_id 954 条；无站点记录 12 条 |
| 主题筛选（central，D14 RC2） | approved 1,047 / 772 目录（pending 98、rejected 2 不参与）；T01 344/337/263（站点 50）；T01\|T05 409/401/317；T11\|T12 62/59/36；T01\|T05且唐宋 9/8/7；唐宋 27/26/23；唐 7/7/7；618—907 6/6/6；全选 772/757/557；__unconfirmed__（A bridge queryView）141/133/114 |
| 三范围基线（命中/展示/可靠） | central 913/890/671；full 1214/1167/882；extant_candidates 859/838/632 |
| 热点（full） | 展示 1,167 = 热点内 950 + 热点外 217（其中可靠 197）；可靠高程 882 = 热点内 685 + 热点外 197；46 组全部活跃；分级 5→1 为 4/5/8/5/24 |
| 可靠性点 | 111 = B_solid 68 + C_hollow 43；未落图站点 5（G013/G077/G086/G087/G096）；未落图记录 22 条 |
| 可视域（半径 5 km，30 m DEM，步长 15 m，k=0.13，眼高/目标 1.7 m） | S018 玉皇顶 9.75%（6.2046 km²）；G046 瞻鲁台 11.78%（7.9092 km²）；S014 南天门 0.78%（0.4833 km²）；S010 中天门 2.37%（1.7901 km²）；S001 岱庙 9.14%（5.4855 km²） |
| 地形 | Copernicus GLO-30 30 m；DEM 2 个 + terrain-RGB 81 张（4,126,421 B）；站点拟合 111/111 within 3 m（max 0.4 m，mean 0.046 m）；研究区 [117.06, 36.165, 117.16, 36.285] |
| 瓦片 | 8 套 × 81 = 648 张 256×256 RGBA PNG（z11–z14：4/9/20/48）；图层 567 + 地形 81；瓦片合计 4,704,817 B |
| 冻结版本 | 图层清单 `B_D12_layers_v1.1`；地形清单 `B_D10_terrain_v1.0`；模型 `B_D13_spatial_model_v1.1`；计数 `B_D13_spatial_counts_v1.1`；模块 crossfilter `1.0.0-d13` / layers `1.2.0-d13` / terrain `1.0.0-d10`；MapLibre `5.24.2` |
| 验证 | 独立复算 1777/1777 PASS；模块测试 31/31 PASS（595.037 ms）；部署检查 26/27 PASS + 1 SKIP；重载 67/67 PASS |
| 验收与问题 | 验收清单 27 项（PASS 17 / PENDING 10 / FAIL 0）；问题台账 21 条（OPEN 17 / FIXED 4） |

## 7 复跑校验（包内脚本）

```bash
PY="C:/Users/12592/AppData/Local/Programs/QGIS 3.44.16/apps/Python312/python.exe"   # check_d14_deploy.py 需要 numpy 与 GDAL(osgeo)，建议用 QGIS 自带 Python；其余脚本仅标准库
# 1) 独立复算 1,777 行（会重写 tests/B_D14_crossfilter.csv 与 evidence/B_D14_crossfilter.json，建议在解压副本上运行）
"$PY" D14_B/scripts/spatial/validate_d14_final.py
# 2) 冻结 / 部署 / 许可 / NoData / 边界检查（27 项；离线时 DEP-04 为 SKIP）
"$PY" D14_B/scripts/spatial/check_d14_deploy.py
# 3) C 上线后的远端公开部署复检（--base-url 指向部署前缀）
"$PY" D14_B/scripts/spatial/check_d14_deploy.py --base-url https://example.com/public/taishan/
# 4) 模块测试（31 项，node --test）
node --test D14_B/tests/B_D13_module_check.mjs
```

- 脚本以自身位置定位包根（`scripts/spatial/` 的上两级 = `D14_B/`），可在任意工作目录运行；除 `--base-url` 外不联网。
- 六图层/地形资源未重建：`build_d10_spatial.py` / `build_terrain.py` / `build_layers.py` 保留供复现（只读 `D10_B/`、`_cache_D8/`）；D14 RC2 用 `build_d13_model.py`（读包内 `data/spatial/` 与 `crossfilter/inputs/` 的 A 端分期字典与已审主题表）重建模型，`gen_d13_spatial_counts.mjs` 重生成计数快照，`validate_d14_final.py` / `validate_d13_crossfilter.py` 独立复算。
- 浏览器重载 harness（`_d14_work/browser_check/reload_check.mjs`）与打包/元数据脚本（`_d14_work/gen_d14_meta.py`、`make_zip.py`、`verify_zip.py`）位于工作区，不随资源包发布；其输出证据已随包。

## 8 文档索引

| 文件 | 内容 |
|---|---|
| `docs/B_README.md` | 本文件：校验、重新加载、接入检查清单、署名与关键数字 |
| `docs/B_CHANGELOG.md` | D10–D14 版本沿革与 D14 新增/修改/冻结/移除/验证/问题变更 |
| `docs/B_final_acceptance.csv` | 最终验收清单：B01–B08、GATE-01–12、交叉验收 XB/XC/XABC |
| `docs/B_final_quality.json` | 最终空间质量报告（冻结版本、70+ 输出哈希、hashed_files 99、验证摘要、验收/问题统计） |
| `docs/B_final_limitations.md` | 数据/地形/可视域/许可/验证局限、未决问题台账与交叉验收待办 |
| `docs/B_D14_handover.md` | 交接回执（结论、指南执行状态、B01–B08、冻结版本、提交与推送） |
| `docs/B_D14_issues.csv` | 问题台账 I16–I36（D14 更新证据与状态；v1.1：I27 → FIXED，I17/I31/I33 追加 RC2 证据） |
| `docs/B_D14_g013_review.md` | G013 候选坐标复核：EIA 报告表 2.2-11 第 9 项、与 S006/S007 几何与 DEM 核对、不纳入 v1.1 站点层的结论与将来纳入条件 |
| `docs/B_D13_integration.md` | C 接入契约、接口字段、筛选口径、故障回归（D13，继续有效） |
| `docs/B_D13_spatial_counts.json` | 权威计数快照（三范围基线、F01–F22、SEL01–SEL13、view_mode_invariance） |
| `evidence/` | 独立复算、模块测试、部署检查、重载检查、主题 bridge 复跑（A 端 check.mjs 24 组）与 G013 复核的 JSON 与终端日志、7 张 D14 截图 |
| `resources/B_SHA256SUMS.txt` | 全包 794 个文件的 SHA-256 |
