# D12-B 空间图层复核与性能优化回执（成员 B）

**项目**：石刻千年 · 泰山印记
**阶段**：D12 空间图层复核及性能优化（成员 B / `dev-b-spatial`，指南 §5.4，任务编码 B02–B08）
**日期**：2026-12-17
**版本**：`B_D12_v1.0`（图层清单 `B_D12_layers_v1.1`，修订自 `B_D11_layers_v1.0`，模块 `1.1.0-d12`，契约 `1.0.0-draft`）
**状态**：**B 侧 D12 完成（独立校验 271 行：266 PASS / 0 FAIL / 5 INFO；模块测试 20/20；用例 63/63 PASS；浏览器接入正常路径 0 error、0 404）；已推送 `origin/dev-b-spatial`（交付提交 `590e3a0`，推送后 `origin/dev-b-spatial` 指向 `df48ea0` 及其后的推送状态补记提交）**

---

## 0 结论

在 `D12_B` 工作包中，围绕 D11 交付的六项空间专题图层（B03–B08）完成 D12 四项任务。**数据资产未重建**：23/23 资源 sha256 与 D11 逐项一致（PV-267、P13），D12 只修改清单说明字段（`zoom_behavior`、`d12_review`）、模块显示层与文档。

1. **代表点与边界一致性（任务 1）**：15 个代表点（低/中/高海拔与边界）逐点核对高程分层、z11–z14 高程瓦片、坡度度值与分级、z11–z14 坡度瓦片、最近等高线与 DEM 一致性，180 行全部 PASS。
2. **可视域复核（任务 2）**：5 视点（S018 玉皇顶、G046 瞻鲁台、S014 南天门、S010 中天门、S001 岱庙）核对观察位置/UTM/栅格/DSM 地面/眼高、可见/不可见/未分析像元计数与可见率、未分析规则（违例 0）、射线抽样 25×5；60 行中 55 PASS、5 INFO（站点参考高程与 DSM 地表差 −3.34…+0.92 m，仅记录）。明确写入 6 条限制：**30 m DSM 非 DTM、含植被/建筑表面、不含植被建筑遮挡**。
3. **缩放分级与性能（任务 3）**：等高线首曲线 `minzoom=13`（z11–z12 仅 100 m 计曲线，静态视口顶点 19348→4568，−76.4%；z13+ 与 D11 相同）；热点仅缩放圆半径（z11 0.5×、z12 0.65×，核心重叠对 z11 280→140、z12 140→93；**46 组始终渲染、不聚合**）；可视域仅加载活动视点（隐藏视点 0 请求）；显示 z11/z12 请求瓦片 z12/z13（27 张 56031 B / 60 张 108064 B），z13 以上复用 z14 瓦片（0 新增）。精度说明写入 manifest `zoom_behavior` 与 `docs/B_D12_performance.md`。
4. **宿主接入与失败记录（任务 4）**：`integration.html` 以 `registerLayers(map, context)` 模拟宿主接入，六图层开关、视点切换、选择、图例与事件全部通过；发现并修复 **D11 模块缺陷**：宿主 `setStyle` 后 13 个模块图层与 10 个源全部丢失且 `isAttached()` 陈旧返回 true（I22，D12 自动重挂已修复，A/B 证据）；复现并给出三类宿主侧加载失败（容器无高度、漏引 CSS、baseUrl 指错）的检测字段与修复（I23）。**C 真实主网页尚未接入，端到端待 C 完成。**

遗留 I16–I26 共 11 条：OPEN 10、FIXED 1（I22）；无阻断交接的问题。

---

## 1 实际环境与输入

| 项目 | 实际值 | 用途 |
|---|---|---|
| 操作系统 | Windows 11（10.0.26300） | — |
| Git | 2.52.0.windows.1 | 本地提交 `dev-b-spatial`；推送待用户确认 |
| Node | v24.18.0 | 模块测试（`node --test`，T01–T20） |
| QGIS Python | 3.12.16（GDAL 3.13.3, numpy 2.5.4, shapely 2.2.0） | 独立校验与静态性能复算 |
| 浏览器 | Chrome headless（puppeteer-core 23.11.1，SwiftShader 软件渲染） | 性能基准、接入页与 A/B、10 张截图 |
| 前端依赖 | MapLibre GL JS 5.24.2（vendor 离线） | 模块与原型 |
| 仓库基点 | `Taishan_V3_D11_test` 副本（`dev-b-spatial`，D11 交付提交 `92d969e` 之上的文档补记 `294f248`） | D12 仓库副本 `Taishan_V3_D12_test` |

输入：只读复用 D11_B 六图层数据资产（manifest 资源 23 项、瓦片 567 张、矢量 3 个）；D12 不读取/不改写 D10 原始数据，未重新构建。

---

## 2 指南执行状态（D12，§5.4）

| 指南任务 | 执行情况 | 产物 / 证据 |
|---|---|---|
| 1. 核查典型低海拔、高海拔及边界位置的高程分层、坡度与等高线一致性 | 完成。15 点（P01–P15，覆盖最低像元、最高像元、研究区边界与中海拔）生成 180 行核查：`elev_band`、`elev_tile_z11–14`、`slope_deg`、`slope_class`、`slope_tile_z11–14`、`contour_consistency` 全 PASS；独立复算不导入构建/模块脚本 | `docs/B_D12_layer_validation.csv` V01–V06；`evidence/B_D12_layer_validation.json`；`scripts/spatial/validate_d12_layers.py` |
| 2. 复核代表性可视域结果及观察位置；明确 DSM 分辨率、植被建筑和地形遮挡限制 | 完成。5 视点 60 行（55 PASS / 5 INFO），观察点坐标/UTM/栅格/DSM 地面/眼高、可见率（9.75/11.78/0.78/2.37/9.14%）、未分析规则违例 0、射线抽样 25×5；6 条限制写入 JSON 与清单 | V07–V11；`docs/B_D12_performance.md` §2.2；`docs/B_D12_integration.md` §2 |
| 3. 检查不同缩放级别的瓦片、等高线密度及聚合表现；必要时简化或分级加载，保留精度说明 | 完成。静态盘点 7 套 × 81 张 = 567 张；瓦片探针确认显示 z→瓦片 z 映射；等高线首曲线 `minzoom=13`（−76.4% 顶点）；热点半径缩放 0.5×/0.65×（重叠对 280→140 / 140→93，不聚合）；可视域单视点加载；耗时重复测量并声明方差，不作加速结论；精度说明入 manifest `zoom_behavior` 与性能报告 | `docs/B_D12_performance.md`；`evidence/B_D12_perf_static.json`、`B_D12_perf_browser.json`、`_run2.json`、`_d11_baseline.json`、`B_D12_tile_zoom_probe.json`；模块 T15–T18 |
| 4. 协助 C 把地形图层及可靠性图例接入主网页，记录真实加载失败及修复 | 部分完成（B 侧可做部分全部完成）。`integration.html` 宿主模拟页验证接入契约、六图层图例（9/8/2/5/3/2 条）、图层开关、视点切换、选择、等高线 LOD、样式重载自动重挂、destroy/重注册；D11 缺陷 A/B 对照；三类真实加载失败（zero-height/no-css/bad-baseurl）复现与修复；C 真实主网页端到端待 C 接入后由 B 补记（I23） | `docs/B_D12_integration.md`；`evidence/B_D12_integration_browser.json`；截图 `B_D12_integration_01–10`；模块 T20 |

当日专属交付文件核对：

| 指南要求路径 | 状态 | 字节 | SHA-256 |
|---|---|---:|---|
| `docs/B_D12_layer_validation.csv` | 已交付（271 行 + 表头） | 73283 | `647c645781c54f50c46f8f87c712119b5d457bf206d4740b4c4d8189e4558c78` |
| `docs/B_D12_performance.md` | 已交付 | 17829 | `7f5fb8bf98f458fed1f29f44c547ae4f5c2376c65673dd245af6db47f423ef2c` |
| `data/spatial/layers/manifest.json` | 已交付（`B_D12_layers_v1.1`） | 282431 | `c50935dd3d6789fb5a74e5a491b636780e1176551bb5a1d59da174fb974d26d4` |
| `tests/B_D12_cases.csv` | 已交付（63 条用例） | 28972 | `61b44571f104df035b1fbc7eb2d9795af29f2381013ab57f798c19e03aa9eee1` |
| `tests/B_D12_results.csv` | 已交付（63 条全部 PASS） | 28645 | `e99fbd9279da0aa39095727a0e34201e5b34e6886efc22504aa06918dabb635b` |
| `docs/B_D12_integration.md` / `docs/B_D12_issues.csv` / `docs/B_D12_quality.json` / `docs/B_D12_handover.md` | 已交付 | — | 见 `docs/B_D12_quality.json` 与各文件 |
| `modules/spatial/layers/index.js`（`1.1.0-d12`） | 已交付 | 56438 | `913ce0b58ec1d4cc8f11716301a424879fbcf394bc388026e59ec2700df829f6` |
| `modules/spatial/layers/integration.html`（新增） | 已交付 | 26681 | `5015710cc378ab34a5376765c2085db8b75e16429c0031b10b6d76ed14a28481` |
| 其余数据资产（瓦片/TIF/GeoJSON） | 与 D11 一致（23/23） | — | 见 manifest `resources` 与 `_d12_work/zip_verify.json` |

验收门槛对照：

| 验收项 | 证据 | 结果 |
|---|---|---|
| 代表点核查有记录 | V01–V14（271 行）；`validate_d12_layers.py` 独立复算 | 266 PASS / 0 FAIL / 5 INFO |
| 图层开关、图例、边界和缺值表现正确 | I01–I05、I09；demo 与 integration 实测；边界/NoData 在 V01–V07、P01；图例条目 9/8/2/5/3/2 | PASS |
| 优化不引入未说明的数据精度变化 | P13 / PV-267：23/23 资源 sha256 不变；manifest `zoom_behavior` 与性能报告 §3–§5、§8 说明分级仅影响显示 | PASS |
| 模块回归 | `node --test` T01–T20 | 20/20 PASS |
| 接入失败记录与修复 | integration §5–§6、§A/B；I22 FIXED、I23 OPEN | D11 缺陷已修；三类宿主失败已记录 |

---

## 3 关键数字

### 3.1 图层与数据（D12 未改动）

| 图层 | 任务 | 数字 |
|---|---|---|
| 高程分层 | B03 | 9 级（阈值 200–1500 m）；15 代表点 elev_band 与 z11–z14 瓦片全一致 |
| 坡度 | B04 | Horn 3×3 / UTM50N 30 m / 度；8 级；15 点度值/分级/z11–z14 瓦片全一致 |
| 等高线 | B05 | 410 条（66 计 + 344 首）、57 级 125–1525 m、19348 顶点；25 m 间距、10 m 简化；`index_minzoom 11`、`intermediate_minzoom 13` |
| 热点 | B06 | 46 组 / 890 条 / 890 对象 / 671 可靠高程；等级分布 1:25、2:6、3:6、4:5、5:4；HS01 岱庙 123 条；`radius_scale {11:0.5,12:0.65,13:1.0}`，不聚合 |
| 可视域 | B07 | 5 视点；半径 5000 m、步长 15 m、眼高/目标高 1.7 m、k=0.13、R=6371000 m、30 m 栅格；可见率 S018 9.75%、G046 11.78%、S014 0.78%、S010 2.37%、S001 9.14%；未分析规则违例 0 |
| 定位可靠性 | B08 | 111 点 = B_solid 68 + C_hollow 43；未落图 5 站、未落图中路记录 22 条（CSV）；图例 2 项 |

### 3.2 检查与测试

| 检查 | 命令/脚本 | 结果 |
|---|---|---|
| 独立复算校验 | `validate_d12_layers.py` | 271 行：266 PASS / 0 FAIL / 5 INFO（point 180、viewshed 60、resource 23、manifest 6、precision 2），3.54 s |
| 静态性能复算 | `benchmark_d12_layers.py --mode static` | 7 套瓦片盘点、等高线密度、热点重叠、zoom_behavior 同步全通过 |
| 模块测试 | `node --test tests/B_D12_module_check.mjs` | 20/20 PASS，fail 0（新增 T15–T20） |
| 浏览器原型/接入 | `_d12_work/browser_check/integration.mjs` | 正常路径 0 console error / 0 page error / 0 404；fault 复现阶段 3 条预期 404；截图 10 张 |
| 资源包校验 | `_d12_work/verify_zip.py` | K01–K03 3/3 PASS（见 §8） |
| 用例 | `tests/B_D12_cases.csv` / `B_D12_results.csv` | 63 条（V14/T20/P13/I13/K3）全部 PASS |

---

## 4 缩放分级与精度说明（摘要，详见 `docs/B_D12_performance.md`）

- **瓦片映射**：栅格为 256×256、源 minzoom 11 / maxzoom 14；MapLibre 以 512 逻辑像素渲染，显示 z 实际请求瓦片 z+1（上限 z14）。实测：初始 z13.3 加载 z14 每层 25 张共 75；z11→z12 每层 9 张共 27（56031 B）；z12→z13 每层 20 张共 60（108064 B）；z13/z14/z15 新增 0（复用缓存）；DPR=1 时 2× 放大，不降采样。
- **等高线**：`CONTOUR_INTERMEDIATE_MINZOOM=13`，首曲线层 `minzoom:13`；z11–z12 仅 100 m 计曲线。静态视口顶点 z11/z12 为 66 要素 4568 顶点（相对 D11 410/19348 为 −76.4%），z13/z14 与 D11 相同（407/19311、193/11979）。浏览器渲染首曲线 z11–z12 为 0，z13 ↑ 299、z14 187（D11 同级 386/435/299/187）。
- **热点**：不启用 cluster，46 组始终全部渲染；`HOTSPOT_RADIUS_SCALE={11:0.5,12:0.65,13:1.0}` 经 `hotspotRadiusExpression` 叠加到记录数半径插值上（外圈 +4 px）。屏幕 px 重叠对：核心 z11 280→140、z12 140→93，含外圈 375→261、209→160；z13/z14 不变。
- **可视域**：一次只加载当前视点瓦片（`loaded_variants=active_only`），切换时旧视点图层 `visibility:none`，不请求隐藏视点瓦片。
- **耗时**：无头 Chrome + SwiftShader 两次 D12 与 D11 基线之间波动 15–33%（如 all_z12 8980/7001/6378 ms；all_z13 1631/1096/1498 ms），**不作加速结论**（I25）；确定性收益以请求数/字节/渲染要素计。
- **精度声明**：D12 未重建瓦片/矢量/栅格，23/23 资源 sha256 不变；分级只影响显示（I24、I26）。

---

## 5 模块 `1.1.0-d12` 变更

1. 读取清单 `zoom_behavior`：`contours.index/intermediate.minzoom`、`hotspots.radius_scale`、`raster_layers`、`viewshed.loaded_variants`；缺失时回退默认常量（D11 清单可用，T18 验证）。
2. `buildLayersStyle` 为首曲线写 `minzoom`，热点 `circle-radius` 使用 `hotspotRadiusExpression(manifest, offset)`（顶层 `['interpolate',['linear'],['zoom'],...]`）。
3. `registerLayers`：监听 `styledata`，发现模块图层丢失且仍 attached 时自动重挂并恢复状态；`isAttached()` 真实检查每个图层存在；`destroy()` 解绑监听并 detach；重挂幂等（T20）。
4. 新增只读导出：`CONTOUR_INTERMEDIATE_MINZOOM`、`HOTSPOT_RADIUS_SCALE`、`getContourLod`、`getHotspotRadiusScale`、`hotspotRadiusExpression`。修复 `getContourLod` 对 `null`/空串误转 0 的边界（现回退 13）。
5. 原 `mount` / `registerLayers` 字段与事件不变；`selectSite` 不清空 `selectedHotspotId` 为既有契约，已在接入文档 §6 说明。

---

## 6 接入与加载失败记录（摘要，详见 `docs/B_D12_integration.md`）

- **正常接入（宿主模拟页）**：13 模块图层 + 2 宿主图层 = 15 图层，10 模块源 + 1 宿主源；图例条目 elevation 9 / slope 8 / contours 2 / hotspots 5 / viewshed 3（+5 视点）/ reliability 2；六图层开关 6/6 OK；视点切换 S018↔G046 正确；z11.2 首曲线 0 → z13.2 232；`setStyle('host-v2')` 后自动重挂 13 层/10 源；`destroy` 后 0 模块层、宿主 2 层保留，再注册恢复；正常路径 0 console error / 0 page error / 0 404（16 个 `ERR_ABORTED` 为快速切换视点时被 MapLibre 取消的 G046 z14 瓦片，预期行为）。
- **D11 vs D12 A/B（I22 FIXED）**：同一宿主页真实加载两包模块并 `setStyle`：D11 `1.0.0-d11` 重载前 13 层 → 重载后 0 层/0 源、总图层 2、`attached=true`（陈旧）、无 `destroy`；D12 `1.1.0-d12` 重载后 13 层/10 源、总图层 15、`attached=true`、有 `destroy`。对应单测 T20。
- **三类宿主侧加载失败（I23 OPEN，待 C 主网页实测）**：
  - 容器无高度：`mapSize [0,0]`、仅 18 PNG 请求、无报错；修复（容器非零 + `map.resize()`）后 `[1040,900]`、75 PNG、渲染恢复。
  - 漏引 `maplibre-gl.css`：导航容器 `position=static`、box `[0,905,1040,20]`、`navCtrlPositioned=false`；补引后 `absolute`、`[1001,0,39,97]`、true。
  - `baseUrl` 指向模块目录：72/72 PNG 404、图层空白；修复为包根 `http://127.0.0.1:8767/` 后 75 PNG 全 200、404=0、渲染恢复。
- **给 C 的要点**：使用 `D12_B` 包内模块（≥`1.1.0-d12`）；`baseUrl` 指向包含 `data/spatial/layers/**` 的包根并以 `/` 结尾；页面引入 `maplibre-gl.css`；容器非零高度；`registerLayers` 后无需在样式重载后手工重注册；通过 `mapSize`、`navCtrlPositioned`、404 数与 `isAttached()` 自检；图例文案保持“坐标为站点参照点”“30 m DSM 径向视线模型，不含植被建筑遮挡，仅作地形通视示意”“热点为相同参照坐标合并的关联集中度、等级为展示分级”。

---

## 7 问题台账

`docs/B_D12_issues.csv` 共 11 条（列：`issue_id,severity,phase,area,summary,evidence,impact,owner,status,next_action,due`）：

| ID | 级别 | 主题 | 状态 | 说明 |
|---|---|---|---|---|
| I16 | LOW | 热点聚合口径 | OPEN | 相同参照坐标合并 46 组为展示分级；D12 只缩半径不聚合 |
| I17 | MEDIUM | 定位可靠性 | OPEN | 111 站点参照点（B 68/C 43）；5 未落图站、22 条未落图中路记录；待回填坐标 |
| I18 | LOW | 可视域限制 | OPEN | 30 m DSM、不含植被/建筑遮挡；D12 已复核 5 视点 |
| I19 | LOW | 地形派生 | OPEN | 高程/坡度/等高线均由 30 m DEM 派生；D12 代表点三方核对一致 |
| I20 | LOW | 资源入库 | OPEN | 资源包 + 校验和交付，仓库不含 PNG/TIF/截图 |
| I21 | LOW | 接口契约 | OPEN | 模块 `1.1.0-d12`，兼容既有字段；C 主网页待接入 |
| I22 | MEDIUM | 宿主 setStyle 丢图层 | **FIXED** | D11 缺陷已在 D12 修复；T20 + A/B 对照 |
| I23 | LOW | 宿主接入失败 | OPEN | 三类失败已复现/检测/修复说明；C 真实主网页 E2E 待做 |
| I24 | LOW | 显示分级 | OPEN | z11–z12 首曲线隐藏、热点半径缩小；数据未变，可在清单覆盖 |
| I25 | LOW | 性能证据 | OPEN | 软件渲染耗时方差 15–33%，无 GPU/真实网络数字 |
| I26 | LOW | 瓦片显示 | OPEN | 256 瓦片显示 z 请求 z+1（上限 14），DPR=1 2× 放大；已写入精度说明 |

---

## 8 交付物与打包校验

### 8.1 工作包文件（`D12_B/`，按仓库相对路径）

- 数据：`data/spatial/layers/**`（与 D11 相同资产 + 更新后的 `manifest.json`）。
- 模块：`modules/spatial/layers/index.js`、`demo.html`、`integration.html`、`vendor/`。
- 脚本：`scripts/spatial/validate_d12_layers.py`、`benchmark_d12_layers.py`、`probe_d12_tile_zoom.mjs`（另保留 D11 的 `build_layers.py`、`validate_layers.py` 供查阅）。
- 测试：`tests/B_D12_module_check.mjs`、`B_D12_cases.csv`、`B_D12_results.csv`。
- 文档：`docs/B_D12_layer_validation.csv`、`B_D12_performance.md`、`B_D12_integration.md`、`B_D12_issues.csv`、`B_D12_quality.json`、`B_D12_handover.md`、`README.md`。
- 证据：`evidence/B_D12_layer_validation.json` 及终端日志、`B_D12_module_test_terminal.txt`、`B_D12_perf_static.json`、`B_D12_perf_browser.json`、`B_D12_perf_browser_run2.json`、`B_D12_perf_browser_d11_baseline.json`、`B_D12_tile_zoom_probe.json`、`B_D12_integration_browser.json` / `_terminal.txt`、`screenshots/B_D12_integration_01–10_*.png`（10 张）。

### 8.2 资源包

- 文件：`泰山V3_D12_B端图层复核与性能优化_v1.0.zip`（工作区根目录，顶层目录 `D12_B/`，含本包全部 627 个文件；确定性时间戳 2026-12-17、deflate 9、权限 0644）。
- 校验和：`泰山V3_D12_B端图层复核与性能优化_v1.0.zip.sha256`（`sha256sum` 格式 `<hash> *<name>`，与 zip 同目录）。
- 校验：`sha256sum -c "泰山V3_D12_B端图层复核与性能优化_v1.0.zip.sha256"`。
- 仓库 Git 提交**不包含** `data/spatial/layers/**/*.png`、`*.tif` 与 `evidence/screenshots/*.png`（沿用 I20 方式）；C 拿到资源包按第 10 节放置。

### 8.3 资源包校验 K01–K03

`_d12_work/verify_zip.py` 解压后逐文件复算：zip 条目与工作包文件集合一致（`zip_equals_folder=true`）、旁文件 sha256 一致、`testzip` 通过、解压逐文件哈希差异 0；manifest 23 项资源与 567 张瓦片（7 套瓦片包摘要一致）、quality `hashed_files` 40 项全部一致、错误 0。核对结果写入 `_d12_work/zip_verify.json`，并在 `tests/B_D12_results.csv` K01–K03 记录为 PASS。

---

## 9 提交与推送

- 分支：`dev-b-spatial`（承接 D11 文档补记 `294f248`）；仓库副本 `Taishan_V3_D12_test`；作者沿用 `zhouzhou07142022-dotcom <zhouzhou07142022@gmail.com>`（仅仓库本地配置），`core.autocrlf=false`。
- **交付提交**：`590e3a0c4ef11113a64d9d0a22679d5c563d04dc`（简写 `590e3a0`）— `D12-B: layer validation, zoom-level LOD, host integration fixes and evidence`（31 文件：4 修改 + 27 新增，+17628/−9083）。
- **文档补记提交**：`D12-B: record delivery commit sha in handover` 及其后两条仅文档的修正提交（`D12-B: correct file stats in handover`、`D12-B: update results.csv hash in handover`），仅更新本回执、README 与 `docs/handover/B/` 副本，不改代码/数据/证据；其 SHA 见仓库 `git log -1`。
- **推送状态**：经用户明确确认后已执行 `git push origin dev-b-spatial`（直连报 `Connection was reset`，经本机代理 `127.0.0.1:7890` 成功），推送结果 `294f248..df48ea0  dev-b-spatial -> dev-b-spatial`；随后推送补记提交 `D12-B: record push status in handover`（仅更新本回执状态），`origin/dev-b-spatial` 现指向该提交（`git log -1 origin/dev-b-spatial` 复核），并设置 upstream（`git push -u`）；`main` 未改动。
- 推送命令：

```bash
git -C "C:/Users/12592/Desktop/泰山可视化/Taishan_V3_D12_test" push origin dev-b-spatial    # 直连超时时加 -c http.proxy=http://127.0.0.1:7890 -c https.proxy=http://127.0.0.1:7890
```

---

## 10 给 C 的接入说明

1. 取 `泰山V3_D12_B端图层复核与性能优化_v1.0.zip` 解压，将 `D12_B/` 内文件按相对路径合并到仓库根；或检出 `dev-b-spatial` 后把资源包中 `data/spatial/layers/**` 的 PNG/TIF 放回（仓库不含二进制瓦片）。
2. 模块使用 `modules/spatial/layers/index.js`（`1.1.0-d12`）。加载顺序：`manifest.json` → `validateLayersManifest` → `fetchLayersData(manifest, {baseUrl})` → `registerLayers(map, {manifest, data, baseUrl, state, dispatch})`。
3. `baseUrl` 必须是包含 `data/spatial/layers/**` 的包根并**以 `/` 结尾**（如 `http://host/`），不要指向 `modules/spatial/layers/`。
4. 宿主注入 `map`（MapLibre GL JS，已加载 `maplibre-gl.css`）与底图样式；容器必须有非零高度。
5. 图层显隐/透明度/视点/选择分别调用 `setLayerVisibility` / `setOpacity` / `setActiveViewshed` / `selectHotspot` / `selectSite` 或 `update({state})`；D12 新增只读导出可按需做 HUD 提示（`getContourLod`、`getHotspotRadiusScale`）。
6. 宿主切换底图/主题/2D-3D 调用 `map.setStyle` 时，模块会自动重挂并恢复状态（≥`1.1.0-d12`）；卸载时调用 `registration.destroy()`。
7. 图例与文案：六图层图例条目数与 `manifest.layers[].legend` 一致；热点注明“相同参照坐标合并、等级为展示分级，不代表碑刻实际间距”；可靠性注明“站点参照点、C 级为近似/示意定位、未落图不入图层”；可视域注明“30 m DSM 径向视线模型，不含植被建筑遮挡，仅作地形通视示意；未分析区域不渲染”；等高线注明“z11–z12 仅 100 m 计曲线，z13 起显示 25 m 首曲线（数据未简化）”。
8. 接入自检：`map.getCanvas()` 尺寸 > 0、导航控件 `position: absolute`、资源 404 数为 0、模块图层数 13、`registration.isAttached()` 为 true。失败记录与修复按 `docs/B_D12_integration.md` §5 归档，完成后回传 B 补记 I23。

---

## 11 局限

- 无头 Chrome + SwiftShader 的耗时波动 15–33%，不代表真实 GPU/网络/移动端表现（I25）。
- `integration.html` 是宿主模拟页，不是 C 的真实主网页；C 接入后需补真实页面 E2E、失败与修复记录（I23）。
- z11–z12 仅显示计曲线、热点圆半径 0.5×/0.65× 为显示分级取舍，低缩放点击目标相应变小（I24）；数据精度未变（P13）。
- 栅格为 256 瓦片，显示 z 请求 z+1（上限 z14），DPR=1 时 2× 放大，不降采样（I26）。
- DSM 为 Copernicus GLO-30（30 m，EGM2008），含植被/建筑表面，不是 DTM，也不含植被/建筑遮挡建模；可视域为径向视线模型示意（I18）。
- 定位可靠性点位为站点参照点，非碑刻单体实测坐标；未落图站/记录仅有清单 CSV（I17）。
