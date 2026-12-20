# D14-B 最终验收及资源交付回执（成员 B）

版本 `B_D14_v1.1`（D14 RC2；空间模型 `B_D13_spatial_model_v1.1`，计数快照 `B_D13_spatial_counts_v1.1`，图层清单 `B_D12_layers_v1.1`，地形清单 `B_D10_terrain_v1.0`，2026-12-20，契约 `1.0.0-draft`，crossfilter `1.0.0-d13`，图层模块 `1.2.0-d13`，地形模块 `1.0.0-d10`，分支 `dev-b-spatial`）。v1.1 在已归档 v1.0 基础上并入 A 端 D14 RC2 已审主题表（1,047 approved / 98 pending / 2 rejected）、重建空间模型与计数并重跑全部验证，完成 G013 候选坐标复核；未改动已归档 v1.0。本回执对应 D14 指南 §5.6“GIS 最终验收及资源交付”（任务编号 B01–B08），记录冻结、检查、验收、问题与资源包校验结果；所有数字均由包内证据文件生成。

## 0 结论

- B01–B08 八项空间任务全部 PASS（证据逐项列于 §3 与 `docs/B_final_acceptance.csv`）；验收清单共 27 项：PASS 19、PENDING 8、FAIL 0。
- 冻结：相对 D13_B 新增 130 个文件、缺失 0 个、共同文件 665 个中仅 13 个变更（README.md、data/spatial/crossfilter/spatial_model.json、docs/B_D13_spatial_counts.json、evidence/B_D13_crossfilter.json、evidence/B_D13_crossfilter_terminal.txt、modules/spatial/crossfilter/index.js、modules/spatial/layers/integration.html、package.json、scripts/spatial/build_d13_model.py、scripts/spatial/gen_d13_spatial_counts.mjs、scripts/spatial/validate_d13_crossfilter.py、tests/B_D13_crossfilter.csv、tests/B_D13_module_check.mjs）；图层 23 项 + 地形 4 项资源逐字节哈希与包摘要复算一致。
- 公开部署检查（本地 HTTP 模拟 + 静态检查）：27 项中 26 PASS / 0 FAIL / 1 SKIP；SKIP 为 DEP-04 远端公网复检（本交付环境离线，`remote_check.executed=false`），已在验收清单 GATE-03 与 XC-02 标为 PENDING。
- 许可署名、NoData 规则、研究区边界与瓦片范围检查全部 PASS；可视域为地形通视理论分析，页面公开免责声明，**不构成真实观景保证**。
- 验证：独立复算 1777/1777 PASS；模块测试 31/31 PASS；浏览器重载 67/67 PASS（`/public/taishan/` 子路径，227 请求全部 200）；A 端 check.mjs 24 组 bridge 复跑与 A 端结果逐字节一致；资源包 K01–K03 全部 PASS。
- 问题：21 条（OPEN 17 / FIXED 4）；D14 修复 I27（RC2）、I34、I35，未新增；开放项均为坐标/宿主接入/公开上线/真机性能等跨方事项。
- 交付提交：`b4d1dc960c5aa98507612d95907cf07f25e84be7`（`b4d1dc9`）。

## 1 实际环境与输入

- 环境：Windows（Git Bash）；QGIS Python 3.12（`C:/Users/12592/AppData/Local/Programs/QGIS 3.44.16/apps/Python312/python.exe`，含 numpy/GDAL）；Node v24.18.0；Chrome/159.0.8154.59（headless，SwiftShader 软件 WebGL）。
- 工作包：`D14_B/`（795 个文件、55,111,243 B）；公开目录 `data/`、`assets/`、`modules/` 共 688 个文件、13,435,906 B；仓库副本 `Taishan_V3_D14_test`（分支 `dev-b-spatial`）。
- 冻结输入：图层资源 23 项（`B_D12_layers_v1.1`，567 张瓦片 + 16 个文件，包摘要 `c50935dd…`）；地形资源 4 项（`B_D10_terrain_v1.0`，2 DEM + 81 张 terrain-RGB 瓦片 + `sites.geojson`，包摘要 `2322ff15…`）；空间模型 `B_D13_spatial_model_v1.1`（1,508,178 B，sha256 `b6b64359…`）；计数 `B_D13_spatial_counts_v1.1`（373,619 B，sha256 `119775b0…`）；主题输入 `data/spatial/crossfilter/inputs/inscription_themes.csv`（A 端 D14 RC2 人工审核版，1,147 行，443,582 B，sha256 `e8f4d13f…`：approved 1,047 / pending 98 / rejected 2）。
- 原始输入：Copernicus GLO-30 瓦片 `Copernicus_DSM_COG_10_N36_00_E117_00_DEM.tif`（46,546,418 B，sha256 `33bed088…`）仅记录不复分发；A 端分期字典与 D14 RC2 人工审核版主题表随包存入 `data/spatial/crossfilter/inputs/`。
- 部署模拟前缀：`/public/taishan/`（本地 node:http / Python http.server，只读静态）；页面 `modules/spatial/layers/integration.html`。

## 2 指南执行状态（D14，§5.6）

### 2.1 步骤

| 步骤 | 要求 | 状态 | 证据 |
|---|---|---|---|
| 1 | 冻结空间表、图层清单及地形资源，保留源数据及生成脚本 | PASS | FRZ-01–06；`data/spatial/**`、`assets/terrain/**`、`scripts/spatial/` 14 个脚本；新增 130 / 缺失 0 |
| 2 | 检查公开部署环境的瓦片及图层地址、许可署名、NoData 和边界 | PASS（本地模拟）/ PENDING（远端） | DEP-01/02/03/05、LIC-01–05、ND-01–06、BND-01–05 全 PASS；DEP-04 远端复检 SKIP（离线） |
| 3 | 完成最终空间质量报告及 A/B/C 交叉验收，标记未解决问题 | PASS（B 端）/ PENDING（跨方） | `docs/B_final_quality.json`、`docs/B_final_acceptance.csv`、`docs/B_final_limitations.md`、`docs/B_D14_issues.csv`；交叉验收 XB/XC/XABC 7 项 PENDING |
| 4 | 输出独立资源包及校验清单；确认 C 可依 README 重新加载 | PASS | `泰山V3_D14_B端最终验收与资源交付_v1.1.zip` + `.sha256`、`resources/B_SHA256SUMS.txt`、`docs/B_README.md`；K01–K03；reload_check 67/67 PASS |

### 2.2 规定交付物

| 交付物 | 状态 | 说明 |
|---|---|---|
| `docs/B_final_acceptance.csv` | PASS | 27 行：B01–B08 任务项 8 + GATE-01–12 门槛/交付检查 12 + 交叉验收 XB/XC/XABC 7；列 item_id,item_type,task_code,title,status,owner,evidence,actual,notes |
| `docs/B_final_quality.json` | PASS | 版本 `B_D14_final_quality_v1.1`；冻结版本、28 个输出哈希、hashed_files 99、验证/验收/问题摘要、资源包校验摘要 |
| `docs/B_D14_g013_review.md` | PASS（附加） | G013 候选坐标复核记录与不纳入 v1.1 站点层的结论（`evidence/B_D14_g013_verification.json`） |
| `docs/B_final_limitations.md` | PASS | 数据口径、地形派生、可视域、许可部署、验证覆盖 5 类局限 + 未决问题台账 + 交叉验收待办 |
| `docs/B_README.md` | PASS | 给 C 的校验、静态部署重新加载 9 项预期观测、主网页接入检查清单、署名许可与关键数字 |
| `docs/B_CHANGELOG.md` | PASS | D10–D14 版本沿革；D14 新增 130 / 修改 3 / 冻结 652 / 移除 0 / 验证 / 问题变更 |
| `docs/B_D14_issues.csv` | PASS（附加） | 21 条问题台账（由 D13 台账派生并追加 D14 证据；D13 原文件未改动） |
| `docs/B_D14_handover.md` | PASS（附加） | 本回执 |
| `resources/B_SHA256SUMS.txt` | PASS | 794 行，覆盖除自身外全部 794 个文件 |

### 2.3 门槛

| 门槛 | 状态 | 证据 |
|---|---|---|
| B01–B08 逐项有证据 | PASS | §3 表；每项含 evidence 文件、actual 数值与备注 |
| 公开资源可访问且合法 | PASS（本地）/ PENDING（远端） | DEP-03 子路径 688/688 文件 200（13,435,906 B），负例 404；LIC-01–05、DEP-05 零外部依赖、27 项资源署名/许可/权利状态完整；远端 DEP-04 待上线复检 |
| 不得把理论可视域当真实观景保证 | PASS | LIC-04 与 reload_check `disclaimer.viewshedTheoreticalOnly` 5 关键词可见；`docs/B_final_limitations.md` §4；集成页与 README 均声明“仅作地形通视理论示意，不含植被/建筑遮挡，不替代现场勘测，不构成真实观景保证” |
| 最终版本对应共享仓库提交 + 资源版本 | PASS（提交见 §9） | 版本 `B_D14_v1.1`；`docs/B_final_quality.json` 的 `release` 字段记录提交；交付提交 + 文档补记提交 |
| 缺失/阻塞/失败项写入报告 | PASS | 验收清单 PENDING 8 项（GATE-03、GATE-08、XB-02、XC-01、XC-02、XC-03、XC-04、XABC-01）；部署检查 SKIP 1 项（DEP-04）；问题台账 OPEN 17 条；无 FAIL |

## 3 B01–B08 最终验收清单

| 编号 | 任务 | 状态 | 证据 | 实际结果 | 备注 |
|---|---|---|---|---|---|
| B01 | 完善景点及碑刻定位 | PASS | data/spatial/sites.csv、sites.geojson（111 要素）、location_links.csv（1,214 条）、location_reliability.geojson（111 点）；evidence/B_D14_crossfilter.json model_sites 19 + reliability_point 444 + unlocated_site 5 PASS；evidence/B_D14_deploy_check.json ND-01..06、BND-03/05 PASS；evidence/B_D14_g013_verification.json + docs/B_D14_g013_review.md（G013 候选复核） | 1214 关联记录 / 116 站点 / 111 落图（B_solid 68 + C_hollow 43）/ 5 未落图（G013/G077/G086/G087/G096）/ 22 条未落图记录；sites.geojson 111 要素；G013 候选 117.119454°,36.214851°（EIA 表 2.2-11 第 9 项）复核后 v1.1 不纳入站点层，18 条记录不补坐标 | 坐标为站点参照点，非碑刻单体实测坐标；C 级空心为近似/示意定位（含代理点）；未落图记录不进入点层；图例已注明站点参照位置/近似程度与展示 vs 可靠高程口径（I17，XB-02 待 A/C 确认） |
| B02 | 真实泰山三维地形 | PASS | assets/terrain/**（2 DEM + 81 terrain-RGB 瓦片）；data/spatial/terrain/manifest.json（B_D10_terrain_v1.0）；evidence/B_D14_deploy_check.json FRZ-02/ND-06/BND-02/04 PASS；evidence/B_D14_reload_check.json view3d.* PASS | Copernicus GLO-30 30 m DSM（EGM2008）；DEM 423,592 B（WGS84）+ 364,656 B（UTM50N）；terrain-RGB 81 张 4,126,421 B（z11–z14）；站点拟合 111/111 within 3 m（max 0.4 m，mean 0.046 m）；3D source d13b-terrain、exaggeration 1.25、18 张瓦片全 200、lastTerrainLoadMs 2698 ms | DSM 非实测 DTM；原始 Copernicus 瓦片不随包再分发（FRZ-05）；耗时为无头 Chrome + SwiftShader 软件渲染，不代表真机（I25、I29）；I34 已在 D14 修复 |
| B03 | 高程分层着色 | PASS | data/spatial/layers/elevation/**（81 张瓦片，84,656 B）；data/spatial/layers/manifest.json（legend 9 级）；evidence/B_D14_deploy_check.json tile_scan.d11b-elevation-tiles、ND-01 PASS；evidence/B_D14_reload_check.json legendCounts.elevation=9 | 9 级分层（200/400/600/800/1000/1200/1400/1500 m）；81 张瓦片有效像元 2,700,173 与清单一致；NoData→alpha 0；图例 9 条 | 由 30 m DEM 派生，仅作地形示意（I19）；alpha=0 的 NoData 不渲染 |
| B04 | 地形坡度可视化 | PASS | data/spatial/layers/slope/**（81 张瓦片，249,346 B）；data/spatial/layers/manifest.json（legend 8 级）；evidence/B_D14_deploy_check.json tile_scan.d11b-slope-tiles、ND-02 PASS；evidence/B_D14_reload_check.json legendCounts.slope=8 | UTM50N Horn 3×3 坡度（度）8 级；有效像元 2,672,322；NoData=-9999/255 → alpha 0；图例 8 条 | 仅作地形示意；研究区边界处 NoData 由 8 邻域规则产生（I19） |
| B05 | 等高线图层 | PASS | data/spatial/layers/contours.geojson（410 条）；data/spatial/layers/manifest.json（legend 2 类）；evidence/B_D14_reload_check.json baseline.rendered、layers.* | 计曲线 66 条（每 100 m）+ 首曲线 344 条（每 25 m，简化 10 m）；z11–z12 仅计曲线（首曲线 minzoom=13）；reload 渲染 contours_index 78 / contours_intermediate 242；筛选不改等高线 | z11–z12 首曲线隐藏为显示分级（I24），数据未简化；仅作地形示意（I19） |
| B06 | 碑刻聚合与文化热点地图 | PASS | data/spatial/layers/hotspots.geojson（46 组）、hotspot_sites.csv（74 行）、hotspot_summary.json；evidence/B_D14_crossfilter.json hotspot_baseline 138 + canonical_full_hotspot 13 PASS；evidence/B_D14_reload_check.json fullScope/fullTangDynamic/filter.F01/selection.A2429 | 46 组 / 74 站点；full 热点内 950 + 热点外 217（可靠 197）；分级 5→1 为 4/5/8/5/24；reload 渲染 42；full 提示 217/197、full+唐 7/7/7 且提示 0/0、F01 7/7/7；A2429 → HS09 当前 35（等级 4） | 按相同参照坐标合并的关联集中度展示分级，不代表碑刻实际间距或密度（I16）；浮窗读当前计数字段（I31）；热点外记录见 sites_breakdown（I32） |
| B07 | 地形可视域分析 | PASS | data/spatial/viewshed_parameters.csv；data/spatial/layers/viewshed/**（5 视点×81 瓦片）；evidence/B_D14_deploy_check.json tile_scan.d11b-viewshed-*、ND-05、LIC-04 PASS；evidence/B_D14_reload_check.json attribution.disclaimerFound | 5 视点（半径 5,000 m、步长 15 m、k=0.13、30 m DSM）：S018 玉皇顶 9.75%（6.2046 km²）、G046 瞻鲁台 11.78%（7.9092）、S014 南天门 0.78%（0.4833）、S010 中天门 2.37%（1.7901）、S001 岱庙 9.14%（5.4855）；公开免责 5 关键词可见 | 30 m DEM 径向视线理论模型，不含植被/建筑遮挡，未分析区不渲染，不构成真实观景保证（I18） |
| B08 | 定位可靠性可视化 | PASS | data/spatial/layers/location_reliability.geojson（111 点）；evidence/B_D14_crossfilter.json canonical_reliability 1 + reliability_point 444 PASS；evidence/B_D14_reload_check.json selection.A2429、legendCounts.reliability=2 | 111 点 = B_solid 68（实心）+ C_hollow 43（空心）；图例 2 类；reload 渲染 99；A2429 → G057：C_hollow / hollow_ring / C 级 / osm_adjacent / ±50 m / proxy_point=true；三范围 total 111 / unlocated 5 | 站点级可靠性符号与记录级 coord_grade 是两套维度（I30）；C 级不得表述为精确点位（I17）；integration.html 图例注明 B 级实心=可靠定位点、C 级空心=近似/示意定位（含代理点）、坐标为站点参照点非碑刻单体实测坐标、空坐标 5 站（含 G013 候选）不落图 |

## 4 关键数字

### 4.1 三范围基线（无筛选，`docs/B_D13_spatial_counts.json`）

| 范围 | 命中 | 展示 | 可靠高程 | 未可靠高程（不混入可靠） | 非展示排除 | 站点 | 热点活跃/总 | 热点内展示 | 分级 5→1 | 可靠性点（有匹配） |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| central | 913 | 890 | 671 | 219 | 23 | 63 | 46 / 46 | 890 | 4/5/6/6/25 | 111（63） |
| full | 1214 | 1167 | 882 | 285 | 47 | 103 | 46 / 46 | 950 | 4/5/8/5/24 | 111（103） |
| extant_candidates | 859 | 838 | 632 | 206 | 21 | 62 | 45 / 46 | 838 | 4/4/6/6/25 | 111（62） |

- 模型摘要：links 1214；period_mapped 913 / period_unmapped 301；theme_approved_tags 1047 / theme_source_ids 772 / theme_pending_tags 98 / theme_rejected_tags 2 / theme_total_tags 1147（vocabulary D13-v3）；records_with_hotspot 954；records_without_site 12；reliable_elevation_field_true 882 = derived_true 882，mismatch 0。
- 热点覆盖：46 组 / 74 站点；full 展示 1,167 = 热点内 950 + 热点外 217（可靠高程 882 = 热点内 685 + 热点外 197）；central、extant_candidates 热点外为 0。
- 定位可靠性：111 个落图点 = `B_solid` 68 + `C_hollow` 43；未落图站点 5（G013/G077/G086/G087/G096）；22 条未落图记录；无站点记录 12 条。

### 4.2 可视域五视点（半径 5,000 m，步长 15 m，k=0.13，眼高/目标 1.7 m，每视点 133,945 cell）

| 视点 | 站点 | 经度 | 纬度 | 可见 cell | 分析 cell | 未分析 cell | 可见比例 | 可见面积 km² | 不可见面积 km² |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| S018 | 玉皇顶 | 117.103265 | 36.257004 | 6,894 | 70,738 | 63,207 | 9.75% | 6.2046 | 57.4596 |
| G046 | 瞻鲁台 | 117.1059727 | 36.2543417 | 8,788 | 74,577 | 59,368 | 11.78% | 7.9092 | 59.2101 |
| S014 | 南天门 | 117.098369 | 36.255489 | 537 | 68,924 | 65,021 | 0.78% | 0.4833 | 61.5483 |
| S010 | 中天门 | 117.108326 | 36.241042 | 1,989 | 83,763 | 50,182 | 2.37% | 1.7901 | 73.5966 |
| S001 | 岱庙 | 117.125082 | 36.194706 | 6,095 | 66,651 | 67,294 | 9.14% | 5.4855 | 54.5004 |

可视域为 30 m DEM 径向视线理论模型，不含植被/建筑遮挡，仅作地形通视理论示意，不构成真实观景保证（详见 `docs/B_final_limitations.md` §4）。

### 4.3 验证汇总

| 验证 | 结果 | 证据 |
|---|---|---|
| 独立复算（Python，不导入构建/JS） | 1777/1777 PASS（24 类，fixture 15 行） | `tests/B_D14_crossfilter.csv`、`evidence/B_D14_crossfilter.json` |
| 模块测试（node --test，T01–T31） | 31/31 PASS，fail 0，595.037 ms | `evidence/B_D14_module_test_terminal.txt` |
| 冻结/部署/许可/NoData/边界（Python + GDAL） | 27 项：26 PASS / 0 FAIL / 1 SKIP（DEP-04） | `evidence/B_D14_deploy_check.json` |
| 浏览器重载（headless Chrome，/public/taishan/） | 67/67 PASS；227 请求 200、8,771,587 B；地形 20 张 1,018,989 B | `evidence/B_D14_reload_check.json`、7 张截图 |
| 主题 bridge 复跑（A 端 check.mjs，24 组） | exit=0；输出 CSV 与 A 端 联调实测.csv 逐字节一致（sha256 `3b9fd97c…`） | `evidence/B_D14_theme_bridge_rerun.json`、`evidence/B_D14_theme_bridge_rerun.csv` |
| 资源包校验 | K01 PASS / K02 PASS / K03 PASS | `_d14_work/zip_verify.json`、`docs/B_final_quality.json` |

### 4.4 主题与 G013 复核（D14 RC2）

- 主题：`inscription_themes.csv` 1,147 行 = approved 1,047（772 个目录）+ pending 98 + rejected 2；仅 approved 进入模型；canonical（central，命中/展示/可靠高程）：T01 344/337/263（站点 50）、T02 140/139/95、T03 118/118/96、T04 69/69/44、T05 122/120/89、T06 59/58/23、T07 30/29/20、T08 69/68/42、T09 24/23/13、T10 9/9/9、T11 44/43/29、T12 19/17/8；组合 T01|T05 409/401/317、T11|T12 62/59/36、T01|T05且唐宋 9/8/7、唐宋 27/26/23、唐 7/7/7、618—907 6/6/6、全选 772/757/557；`__unconfirmed__` 由 A 端 bridge queryView 先处理（141/133/114），B 模型直接匹配为 0。
- G013（泰山烈士纪念碑，别名泰山革命烈士纪念碑）：A 指认 EIA 2024-04 报告（泰安市博物馆泰山博物院建设项目生态环境影响专项评价）表 2.2-11 第 9 项 / 表 2.2-8 第 8 项 117.119454°,36.214851°；表 2.2-11 第 1 项万仙楼与 S006 偏差 1.63 m（仅邻近参照，不能证明坐标系相同）；候选点位于 S006 西北 111.9 m、距 S006–S007 连线 20.3 m、DEM 300.9 m、东降坡向桃花涧，与 18 条记录方位描述相符；因表格未声明坐标系、无实测精度、A 端明确 18 条不补坐标，v1.1 不纳入站点层（详见 `docs/B_D14_g013_review.md`）；站点/可靠性/未落图口径 116/111/68/43/5/22/18 不变。

## 5 冻结与资源版本

| 对象 | 版本 | 字节 | SHA-256 |
|---|---|---:|---|
| 图层清单 `data/spatial/layers/manifest.json` | B_D12_layers_v1.1（B_D12_layers_v1.1 / B_D12_v1.0） | 282,431 | `c50935dd3d6789fb5a74e5a491b636780e1176551bb5a1d59da174fb974d26d4` |
| 地形清单 `data/spatial/terrain/manifest.json` | B_D10_terrain_v1.0（B_D10_terrain_v1.0 / B_D10_v1.0） | 48,331 | `2322ff158540e6c7b0dc01aaca3c40bb126676e7b2b7878e239e467359ddfe39` |
| 空间模型 `data/spatial/crossfilter/spatial_model.json` | B_D13_spatial_model_v1.1（B_D13_spatial_model_v1.1） | 1,508,178 | `b6b64359e38331d6a36e1ad2bafde578a2af662a5c58e6c389f20929485bbc67` |
| 计数快照 `docs/B_D13_spatial_counts.json` | B_D13_spatial_counts_v1.1（B_D13_spatial_counts_v1.1） | 373,619 | `119775b0032e9656b91b2eb2767c8f5ba26a1f88ef28b8d4d81dcff723d0c750` |
| crossfilter 模块 `modules/spatial/crossfilter/index.js` | 1.0.0-d13（1.0.0-d13） | 35,905 | `8e4d2e45b01be08d14cc3391a0df7dc54d47f9d48069967d328c46f69782cb2f` |
| 图层模块 `modules/spatial/layers/index.js` | 1.2.0-d13（1.2.0-d13） | 73,892 | `098fa64bc2df613d7191b885af6bd33b28621e3702a0f0a5b8c7f36de8d731e1` |
| 地形模块 `modules/spatial/terrain/index.js` | 1.0.0-d10（1.0.0-d10） | 23,962 | `dcfabe3efe0c502d2031986000ad132702c754ae2c1a812e22e8bab0551496d4` |
| 集成页 `modules/spatial/layers/integration.html`（D14） | D14_v1.1（D14_v1.1） | 80,538 | `00c6eab12ecc8fc5bd35c205195d975300e5265527337cedae927453329e7b1c` |
| MapLibre GL JS（vendor） | 5.24.2（5.24.2，BSD-3-Clause） | — | `e9981d3455ab05bc493f11b7ec16148d4445335722dc1f48effb8abccf896db9` |

- 资源计数：图层 23 项（7 套专题瓦片 567 张 PNG + 8 GeoTIFF + 4 GeoJSON + 清单/CSV/JSON）；地形 4 项（2 DEM + 81 张 terrain-RGB 瓦片 4,126,421 B + `sites.geojson` 130,201 B）。两份清单的 27 项资源字节数/SHA-256/包摘要经 FRZ-01、FRZ-02 逐项复算一致。
- 冻结核心文件 16 个（D10 空间表 6、D13 模型/计数/输入 5、模块与 vendor 5）经 FRZ-03 复算一致；模块版本 FRZ-04 未变（crossfilter 常量随模型 v1.1 升级）；原始 DEM 不再分发 FRZ-05；相对 D13_B 仅 13 个允许文件变化 FRZ-06（清单见 `evidence/B_D14_deploy_check.json` FRZ-06 actual.changed）。
- 相对 D13_B：added 130 / missing 0 / common 665（unchanged 652，changed 13：README.md、data/spatial/crossfilter/spatial_model.json、docs/B_D13_spatial_counts.json、evidence/B_D13_crossfilter.json、evidence/B_D13_crossfilter_terminal.txt、modules/spatial/crossfilter/index.js、modules/spatial/layers/integration.html、package.json、scripts/spatial/build_d13_model.py、scripts/spatial/gen_d13_spatial_counts.mjs、scripts/spatial/validate_d13_crossfilter.py、tests/B_D13_crossfilter.csv、tests/B_D13_module_check.mjs）；新增分布：assets/terrain 83、evidence 11、docs 8、data/spatial 7、evidence/screenshots 7、modules/spatial/terrain 6、scripts/spatial 6、resources 1、tests 1。

## 6 部署、许可、免责、NoData、边界与重载

### 6.1 部署检查（`scripts/spatial/check_d14_deploy.py`，27 项）

| 分组 | 检查项 | 结果 |
|---|---|---|
| freeze | FRZ-01 图层清单版本与 23 项资源（567 瓦片 + 16 文件）字节/SHA-256/包摘要 | PASS |
| freeze | FRZ-02 地形清单与 4 项资源（DEM×2 + 81 地形瓦片 + sites.geojson）字节/SHA-256/包摘要 | PASS |
| freeze | FRZ-03 冻结核心文件哈希（D10 空间表/地形清单、D13 模型/计数、模块 1.0.0-d13/1.2.0-d13、vendor 5.24.2） | PASS |
| freeze | FRZ-04 模块版本未变（crossfilter 1.0.0-d13 / layers 1.2.0-d13 / terrain 1.0.0-d10） | PASS |
| freeze | FRZ-05 生成与校验脚本全部保留；原始 Copernicus DEM 不再分发（仅记录来源/大小/SHA-256） | PASS |
| freeze | FRZ-06 相对 D13_B：D10–D12 数据/图层/模块逐文件一致，仅 D13 模型/计数/主题输入/复算脚本与证据、integration.html、README/package.json 为 D14 允许变更 | PASS |
| deploy | DEP-01 URL 模板全部为包内相对路径（data/、assets/），无 scheme/绝对路径/上跳，展开 648 瓦片均存在 | PASS |
| deploy | DEP-02 集成页/模块引用相对解析到包内且存在；无 D1x_B / localhost / file:// / 盘符绝对路径 | PASS |
| deploy | DEP-03 本地子路径公开部署模拟（/public/taishan/ → 包根）：data/ assets/ modules/ 全量 HTTP 200、字节/SHA-256/Content-Type 一致；越界 404 | PASS |
| deploy | DEP-04 远端公开部署 URL 复检（--base-url） | SKIP |
| deploy | DEP-05 运行时零外部网络依赖：MapLibre 5.24.2 由 ./vendor 本地加载，无远程样式/字形/字体；页面关闭默认 attributionControl 改显式署名卡 | PASS |
| license | LIC-01 图层清单顶层 attribution/license 与 23 项资源 credit/license/rights_status/owner/source 完整 | PASS |
| license | LIC-02 地形清单 attribution/license/source/source_url 完整；4 项资源署名完整；原始 DEM 记录 SHA-256 且不再分发 | PASS |
| license | LIC-03 集成页公开可见「许可与署名」卡片（动态取 manifest.attribution/license）；图层源 attribution 写入；vendor 许可随包 | PASS |
| license | LIC-04 限制/免责文案：可视域为 30 m DEM 径向视线理论分析，不含植被/建筑遮挡，不替代现场勘测、不构成真实观景保证 | PASS |
| license | LIC-05 图层 23 + 地形 4 = 27 项资源全部具备 credit/license/rights_status/owner | PASS |
| nodata | ND-01 NoData 规则声明：图层瓦片 alpha=0/RGB=0；坡度 -9999/255；可视域未分析 cell=255→alpha=0 不计入不可见；地形 alpha=0 nodata | PASS |
| nodata | ND-02 648 张瓦片 PNG 头全部为 256×256、8-bit RGBA（color type 6）、非隔行 | PASS |
| nodata | ND-03 全部 648 张瓦片：alpha=0 像元 RGB 恒为 (0,0,0)；图层 alpha∈{0,255}、可视域 alpha∈{0,150,255}、地形 alpha∈{0,255} | PASS |
| nodata | ND-04 7 个专题瓦片包：非透明像元 RGBA 全部落在清单 legend 调色板内；逐瓦片有效像元数 == manifest tiles[].valid_pixels；合计 7 包一致 | PASS |
| nodata | ND-05 可视域 5 视点核算：total=analyzed+not_analyzed、analyzed=visible+invisible；未分析 alpha=0 从不计为不可见；可见比例/面积与清单一致 | PASS |
| nodata | ND-06 地形 81 张 terrain-RGB 瓦片：alpha=0 nodata(RGB=0)；逐瓦片有效像元与 min/max 高程吻合清单；全域 121.7–1531.9 m | PASS |
| boundary | BND-01 研究区边界 [117.06, 36.165, 117.16, 36.285] 在清单/地形/6 图层/全部带 bounds 资源中一致（UTM/3857 为同范围换算） | PASS |
| boundary | BND-02 z11–z14 XYZ 瓦片范围与边界复算一致：4/9/20/48=81 键；8 个瓦片包（7 图层 + 地形）键集合完全相同，共 648 张 | PASS |
| boundary | BND-03 GeoJSON 与站点/热点/模型坐标均为 [经度, 纬度]（未交换）且落在研究区内；要素数 410/46/111/111 与清单一致 | PASS |
| boundary | BND-04 GeoTIFF 元数据（8 图层栅格 + 2 DEM）：CRS/尺寸/类型/NoData/取值范围正确，范围覆盖研究区且不越界；DEM 有效像元与极值吻合地形清单 | PASS |
| boundary | BND-05 运行时边界常量一致：TERRAIN_BOUNDS / STUDY_BOUNDS = 研究区；地形源 bounds/minzoom 11/maxzoom 14；模块优先读 manifest.study_area | PASS |

- 本地 HTTP 子路径模拟：前缀 `/public/taishan/`，688 个文件全部 200（13,801,480 B），SHA-256/Content-Type 不一致 0；模板展开 URL 16 个全部存在；负例（缺失瓦片、越界前缀、路径穿越）均 404。
- 远端复检：`remote_check = {"executed":false,"base_url":null}` —— DEP-04 未执行（SKIP），不视为通过；C 上线后以 `--base-url` 复检。
- 零外部网络：MapLibre 5.24.2 由 `./vendor` 本地加载，无远程样式/字形/字体；页面关闭默认 attributionControl 改显式署名卡。

### 6.2 许可与署名

- 图层：`© ESA / Airbus — Copernicus DEM GLO-30; © OpenStreetMap contributors (ODbL); D10-B spatial tables (member B)`；`Copernicus DEM free licence (ESA/Airbus), attribution required; ODbL for OpenStreetMap-derived reference coordinates`。
- 地形：`© ESA / Airbus — Copernicus DEM GLO-30; © OpenStreetMap contributors (ODbL) for site reference coordinates`；`Copernicus DEM free licence (ESA/Airbus), attribution required`；来源 Copernicus DEM GLO-30 (COP30), European Space Agency / Airbus；source_url <https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N36_00_E117_00_DEM/>。
- 资源逐项：图层 23 项 + 地形 4 项 = 27 项均具备 credit / license / rights_status / owner（LIC-01、LIC-02、LIC-05）；MapLibre GL JS 5.24.2 BSD-3-Clause 许可文件随包；集成页公开「许可与署名」卡片动态读取 manifest（LIC-03）。

### 6.3 可视域免责声明

- 公开可见 5 关键词：理论分析、不含植被/建筑遮挡、仅作地形通视理论示意、不替代现场勘测、不构成真实观景保证（LIC-04、reload_check `disclaimer.viewshedTheoreticalOnly` PASS）。
- 可视域为 30 m DEM 径向视线理论分析，不含植被/建筑遮挡，不替代现场勘测，不构成真实观景保证。

### 6.4 NoData 规则（ND-01–06 PASS）

- 图层瓦片 alpha=0 ↔ RGB=(0,0,0)（NoData）；坡度 NoData -9999 / 255；可视域未分析 cell=255 → alpha=0（不渲染，不计入不可见）；地形 alpha=0 为 nodata。648 张瓦片全部 256×256 8-bit RGBA、非隔行；7 个专题瓦片包非透明像元 RGBA 全部落在清单 legend 调色板内，逐瓦片有效像元数与 manifest `tiles[].valid_pixels` 一致。
- 可视域 5 视点核算：total = analyzed + not_analyzed，analyzed = visible + invisible；可见比例/面积与清单一致。地形 81 张瓦片逐瓦片有效像元与 min/max 高程吻合清单（全域 121.7–1531.9 m）。

### 6.5 研究区边界（BND-01–05 PASS）

- 研究区 WGS84 `[117.06, 36.165, 117.16, 36.285]`（west,south,east,north），在清单/地形/6 图层/全部带 bounds 资源中一致（EPSG:3857 与 UTM50N 为同范围换算）。
- z11–z14 XYZ 瓦片范围按边界复算为 4 / 9 / 20 / 48 = 81 键；8 个瓦片包（7 图层 + 地形）键集合完全相同，共 648 张。
- GeoJSON 与站点/热点/模型坐标均为 [经度, 纬度] 且落在研究区内；要素数 contours 410 / hotspots 46 / reliability 111 / sites 111 与清单一致；10 个 GeoTIFF（8 图层 + 2 DEM）的 CRS/尺寸/NoData/取值范围正确且覆盖研究区。
- 运行时常量：TERRAIN_BOUNDS / STUDY_BOUNDS = 研究区；地形源 bounds / minzoom 11 / maxzoom 14；模块优先读 manifest.study_area。

### 6.6 重新加载验证（`evidence/B_D14_reload_check.json`，67/67 PASS）

- 方式：只读 node:http 静态服务器把 `D14_B` 挂到 `/public/taishan/` 子路径，Chrome headless（SwiftShader）按 DOM 控件驱动 integration.html（改范围、填筛选、点应用、点快捷选中、切 2D/3D、整页 reload），逐项核对计数/选中/地形瓦片/署名/免责/请求范围；Chrome/159.0.8154.59，Node v24.18.0。
- 服务端：227 个请求全部 200、8,771,587 B；分类 page 2 / modules 8 / data 197 / assets_terrain_rgb 20；地形瓦片 20 张 1,018,989 B；无外部请求、无旧路径引用。
- 浏览器：console error 0、page error 0、非 abort 请求失败 0、非 200 响应 0、外部请求 0、旧路径引用 0；`allRequestsUnderPrefix=true`。
- 关键阶段：初始 central 913/890/671、13 图层、图例 9/8/2/5/3/2、渲染 78/242/42/99；full 1214/1167/882 且提示“热点外 217 条（其中可靠高程 197 条）”；full+唐 7/7/7 且动态提示“热点外 0 条（其中可靠高程 0 条）”；F01 7/7/7；主题 T01 344/337/263（计数卡显示 approved=1047 / 772 目录，pending=98、rejected=2）；选中 A2429 → G057/HS09、C_hollow/hollow_ring/±50 m/代理点、HS09 当前 35（等级 4）/静态 35（4）；3D 地形 18 张瓦片 200/1,018,989 B（source d13b-terrain、exaggeration 1.25、pitch 60、lastTerrainLoadMs 6822 ms）；切回 2D 数据不变；整页 reload 后 13 图层/attached/913/890/671/无选中/刷新阶段 86 响应。
- 截图：`evidence/screenshots/B_D14_01_overview.png`、`evidence/screenshots/B_D14_02_attribution.png`、`evidence/screenshots/B_D14_03_full_dynamic_outside.png`、`evidence/screenshots/B_D14_04_filter_tang.png`、`evidence/screenshots/B_D14_05_filter_theme_t01.png`、`evidence/screenshots/B_D14_06_3d_terrain.png`、`evidence/screenshots/B_D14_07_reloaded.png`。

### 6.7 独立复算与模块测试

- `validate_d14_final.py`：1777/1777 PASS、fail 0；类别分布：inputs 15、model_records 34、model_sites 19、model_hotspots 11、model_summary 16、canonical_scope 27、canonical_reliability 1、scope_baseline 54、filter_options 30、theme_production 17、theme_negative 6、theme_canonical 61、filter_case 462、canonical_filter 110、selection 91、view_mode 17、display_vs_reliable 6、canonical_display_vs_reliable 17、hotspot_baseline 138、canonical_full_hotspot 13、site_breakdown 168、reliability_point 444、unlocated_site 5、theme_fixture 15。
- `node --test tests/B_D13_module_check.mjs`：31/31 PASS、fail 0、耗时 595.037 ms。

## 7 问题台账与交叉验收

问题台账 `docs/B_D14_issues.csv` 共 21 条：FIXED 4 / OPEN 17；严重度分布 LOW 18 / MEDIUM 3，OPEN 按严重度 LOW 16 / MEDIUM 1。D14 修复：I27、I34、I35；D13 沿用：I22；D14 新增：0。

| 编号 | 严重度 | 领域 | 状态 | 摘要 | 下一步 |
|---|---|---|---|---|---|
| I16 | LOW | hotspots | OPEN | 热点按相同参照坐标合并（46 组），仅表示目录关联集中度，不代表碑刻实际间距；D13 热点要素保留静态基线与当前筛选计数两套字段，仍不聚合、不合并 | 前端浮窗/图例显示当前计数字段（stone_mapped_records/class 或 counts.hotspot_groups），static_* 仅作 D12 基线对照（见 I31）；如需距离型热点须待碑刻单体坐标 |
| I17 | MEDIUM | reliability | OPEN | 111 个落图点均为站点参照点（B 实心 68 / C 空心 43），C 级为近似/示意定位；5 站未落图、22 条中路记录未落图仅以 CSV 清单交付；D13 筛选下 111 点全部保留、符号不变，仅 0 匹配点淡化 | 前端图例/浮窗保持“坐标为站点参照点，不是碑刻单体实测坐标”与实心/空心语义，并注明 5 站未落图；清单 CSV 可作说明面板数据源；G013 候选待 A/C 确认坐标系与精度后按 docs/B_D14_g013_review.md §5 条件回填并重跑 build_d13_model.py |
| I18 | LOW | viewshed | OPEN | 可视域为 30 m DSM 径向视线模型，不含植被/建筑遮挡；视点为站点参照点；D13 未改动可视域数据，视点切换回归通过 | 前端图例区分“可见/不可见/未分析（不渲染）”；文案注明“30 m DSM 径向视线模型，不含植被建筑遮挡，仅作地形通视示意”；不要把 DSM 当 DTM |
| I19 | LOW | elevation_slope_contours | OPEN | 高程分层/坡度/等高线均由 D10 30 m DEM 派生：坡度 UTM50N Horn 3×3（度），等高线 25 m 间距每 100 m 计曲线并简化 10 m；D13 未改动数据，等高线 LOD 回归通过 | 前端图例/说明标注“由 30 m DEM 派生，仅作地形示意”；如需更高精度需另采 DEM/实测数据 |
| I20 | LOW | packaging | OPEN | 图层资源（567 PNG 瓦片 + 8 GeoTIFF + 矢量/清单）与空间模型继续以独立资源包 + 校验和交付；仓库提交仅含代码/清单/矢量/模型/文档（不含瓦片、GeoTIFF 与截图 PNG） | 按手册以独立资源包/Release 或 Git LFS 托管瓦片与 GeoTIFF；仓库保留 manifest、spatial_model 与校验和 |
| I21 | LOW | module | OPEN | D13 提供跨模块接口：crossfilter 纯函数（1.0.0-d13）负责计数/派生/筛选图层数据，图层模块 1.2.0-d13 通过 registerLayers(map,{...,model,sharedState}) + applySharedState(sharedState) 原子更新；兼容 D12 既有字段与 mount/registerLayers，不传 model 时行为同 D12 | 请 C 在主网页按 B_D13_integration.md 第 1、7 节接入；如需调整事件/字段先与 B 对齐 |
| I22 | MEDIUM | module | FIXED | D11 模块 1.0.0-d11 在宿主 map.setStyle() 后丢失全部 13 个模块图层与 10 个源且 isAttached() 仍返回 true；D12 已修复，D13 在挂载空间模型与筛选数据后复验仍通过 | C 接入使用 D13_B 包内模块（>=1.2.0-d13）；保留 T20/T28 回归；宿主重载样式后无需手工重新 registerLayers（3D 地形源按宿主样式自行恢复） |
| I23 | LOW | integration | OPEN | 三类宿主侧接入失败（容器无高度、漏引 maplibre-gl.css、baseUrl 指错）在浏览器中表现为静默无瓦片或控件错位；D13 在挂载空间模型/共享状态后复现并验证修复；C 真实主网页尚未接入，端到端待验证 | C 按 B_D13_integration.md 第 6 节与 B_D12_integration.md 第 5 节检查：容器非零尺寸、引入 maplibre-gl.css、baseUrl 指向包根；接入后回传真实主网页截图与失败记录给 B 归档（见 I28） |
| I24 | LOW | display_lod | OPEN | z11–z12 仅显示 100 m 计曲线（25 m 首曲线 minzoom=13），热点圆半径 z11=0.5×、z12=0.65×；全部 46 组热点始终渲染，GeoJSON/瓦片数据未改动；D13 回归通过 | 图例/HUD 已提示“首曲线 z≥13 显示”；若 C 需要 z12 显示首曲线可覆盖 manifest zoom_behavior.contours.intermediate.minzoom（模块读取清单，不改代码） |
| I25 | LOW | performance | OPEN | 浏览器耗时在无头 Chrome + SwiftShader 软件渲染下测得，D12 两次重复与 D11 基线间波动 15–33%，无法据此声称加速；D13 移动/3D 实测加载 4351–9150 ms 同样为软件渲染；确定性指标（计数/请求数/渲染要素数）不受影响 | 由 C 在真实主网页/目标设备用 Performance 面板复测 terrainLoadMs 与 fps 并回传 B（I29）；需要时 B 可提供同一 benchmark_d12_layers.py 与 evaluateTerrainCapability 阈值参数 |
| I26 | LOW | tiles | OPEN | 栅格瓦片为 256×256、源 minzoom 11 / maxzoom 14；MapLibre 以 512 逻辑像素渲染 256 瓦片，显示缩放 z 实际请求瓦片 z+1（上限 z14），DPR=1 时 2× 放大，不做降采样；D13 地形瓦片为 z11–z14 256px terrain-RGB | 精度说明已写入 manifest zoom_behavior.raster_layers 与性能报告；若后续提供 512 瓦片需重生成资源并更新清单 |
| I27 | MEDIUM | themes | FIXED | D14 RC2（v1.1）已用 A 端人工审核版 inscription_themes.csv（1,147 行：approved 1,047 / pending 98 / rejected 2，772 个目录有 approved 标签）完整替换旧主题输入并重建模型与计数：仅 review_status=approved 进入模型；生产 themes 筛选可用（T01 344/337/263/50 站点、T01\|T05 409/401/317、T11\|T12 62/59/36、T01\|T05且唐宋 9/8/7、全选 772/757/557）；pending 98 与 rejected 2 不参与筛选；__unconfirmed__ 由 C queryView 先处理（A bridge 复跑 141/133/114，B 模型直接匹配为 0） | 保留 theme_production/theme_canonical/theme_negative/theme_fixture 与 A 端 check.mjs 24 组复跑回归；C 主网页按 B_README §4 使用 approved 标签与 bridge queryView 语义；最终签认见 XABC-01 |
| I28 | LOW | integration | OPEN | D13 空间联动、2D/3D 不变性、移动端地形与降级提示的浏览器验证在 integration.html 宿主模拟页完成；C 真实主网页端到端（真实底图/路由/组件）尚未联调 | C 接入后按 B_D13_integration.md 第 7 节自检并回传真实页面截图/失败记录；B 补记 E2E 结果 |
| I29 | LOW | terrain | OPEN | 移动端仅用无头 Chrome 设备模拟（视口 390×456 + deviceMemory/hardwareConcurrency/isMobile/saveData 信号注入）验证；SwiftShader 软件渲染下 3D 地形加载 4351–9150 ms 超过 4000 ms 阈值，触发 slow-terrain-load 的 caution 提示，属设计行为，不代表真机帧率 | C 在目标手机/真实网络实测 terrainLoadMs 与 fps 并回传 B；如需调整阈值仅改 evaluateTerrainCapability 入参/阈值常量，不改计数与选择逻辑 |
| I30 | LOW | coord_grade_vs_reliability | OPEN | 记录级 coord_grade（C/D，来自关联表）与站点级定位可靠性符号（B_solid/C_hollow，来自站点参照坐标）是两套维度：coordGrades 筛选只按记录级等级过滤，不改变可靠性符号与点位 | B_D13_integration.md 第 4.4 节已说明；C 前端卡/浮窗分别标注两字段；不改动模型 |
| I31 | LOW | hotspots | OPEN | D13 热点要素 properties 同时保留静态基线（static_stone_mapped_records/static_class 恒为 central 基线口径，与 D12 清单一致）与当前筛选计数（stone_mapped_records/class 随 scope 与筛选变化）；full 范围热点内 950 条，热点外 217 展示/197 可靠 | C 浮窗/图例显示当前计数字段（stone_mapped_records/class 或 counts.hotspot_groups），静态字段仅作基线说明；B_D13_integration.md 第 2.3 节已列明 |
| I32 | LOW | hotspots_display | OPEN | full 范围内 217 条展示记录（可靠高程 197 条）无 hotspot_id，位于热点图层覆盖之外；热点图层只统计/渲染有 hotspot_id 的 950 条展示记录；站点明细 sites_breakdown 覆盖全部展示记录 1167 条 | C 主网页说明面板引用 counts.display_records 与 sites_breakdown；热点图层文案注明仅覆盖有 hotspot_id 的记录 |
| I33 | LOW | yearRange_periods | OPEN | periods 按 A 端分期映射 filter_periods 匹配（已映射 913，未映射 301 回退 dynasty）；yearRange 按 matchesTime 仅对已映射记录生效，未映射 301 条不落入任何年份区间；唐 7 条 vs yearRange[618,907] 6 条为边界/映射语义差异（非数据丢失） | B_D13_integration.md 第 4.4 节已定义；C 若新增年份轴控件按 yearRange 语义并在 UI 标注“仅已映射记录”；与 C 对齐控件文案 |
| I34 | LOW | terrain_tiles | FIXED | D14 已将地形资源随包冻结：2 个 DEM（WGS84/UTM50N）+ 81 张 terrain-RGB 瓦片（z11–z14，256px，4,126,421 B）置于 D14_B/assets/terrain/，清单 B_D10_terrain_v1.0（FRZ-02/ND-06/BND-02/04 PASS）；integration.html 默认相对路径 ../../../assets/terrain/web_terrain_rgb/ 并支持 ?terrainBase= 覆盖，不再依赖 D10_B/；D14 RC2 复验仍 PASS | 保留 FRZ-02/ND-06/BND-02/04 回归；C 部署时原样发布 D14_B 的 assets/terrain/ 即可，无需额外配置，迁移目录再传 ?terrainBase= |
| I35 | LOW | integration_page | FIXED | D14 已把 integration.html 中 full 范围“热点外”提示改为由当前范围与筛选计数动态计算（含筛选后为 0 的场景），不再使用固定常量；默认 full 显示 217 / 197，full + 朝代=唐 显示 0 / 0 | 已修复；保留 dynamicOutside.* 回归（C 主网页若自绘同类提示应按当前 counts 动态计算） |
| I36 | LOW | browser_check | OPEN | D13 浏览器验证 run3 曾出现 1 条瞬时 pageerror『Cannot read properties of undefined (reading 'name')』；run4 复跑与独立探针（probe_click_err.mjs）均未复现，静态检查 host/crossfilter/layers 所有 .name 访问均有守卫；按未复现记录，不虚构根因 | 保留 run4 证据；C 接入后如复现，用 pageerror 堆栈 + 脚本 lastStep 标记定位 |

交叉验收待办（验收清单中 item_type=`cross_acceptance` 的 7 行，均 PENDING）：

| 编号 | 事项 | 责任方 | 状态 | 证据 | 待办 / 说明 |
|---|---|---|---|---|---|
| XB-01 | 主题标签审校（review_status=approved）后重跑模型与计数（I27） | A/B | PASS | evidence/B_D14_crossfilter.json（theme_production 17、theme_canonical 61、theme_negative 6、theme_fixture 15 行，合计 1777/1777 PASS）；evidence/B_D14_theme_bridge_rerun.json（A 端 check.mjs 24 组复跑）；evidence/B_D14_reload_check.json boot.themeReviewed + filter.themeT01.*；docs/B_D14_issues.csv I27（FIXED）；docs/B_final_limitations.md §2 | B 端更新、独立复算、模块测试 31/31、浏览器重载 67/67 完成（v1.1）；pending/rejected 不参与筛选；最终三方签认见 XABC-01；A 端 RC2 人工审核版 inscription_themes.csv（1,147 行：approved 1,047 / pending 98 / rejected 2；772 个目录有 approved）完整替换旧输入；B 重建模型 B_D13_spatial_model_v1.1、计数 B_D13_spatial_counts_v1.1；T01 344/337/263/50 站点、T01\|T05 409/401/317、T11\|T12 62/59/36、T01\|T05且唐宋 9/8/7、全选 772/757/557、__unconfirmed__（bridge）141/133/114；A check.mjs 24 组复跑 CSV 与 A 端结果逐字节一致 |
| XB-02 | 未落图站点与记录坐标核实（I17） | A/C/B | PENDING | data/spatial/layers/location_reliability.geojson（111 点）；evidence/B_D14_crossfilter.json unlocated_site 5 行 PASS；evidence/B_D14_g013_verification.json、docs/B_D14_g013_review.md（G013 候选复核） | G077/G086/G087/G096 仅区域描述无中心点；G013 候选待 A/C 确认坐标系（表格未声明）与精度后按 docs/B_D14_g013_review.md §5 条件回填并重算期望值；4 站与 22 条记录仍需 A/C 提供坐标；B 已复核 G013 候选（EIA 2024-04 表 2.2-11 第 9 项 117.119454°,36.214851°；与万仙楼偏移 1.63 m 仅邻近参照；距 S006 111.9 m、距 S006–S007 连线 20.3 m、DEM 300.9 m）；v1.1 不纳入冻结站点层：5 站未落图（G013/G077/G086/G087/G096）、22 条记录未落图；G013 18 条不补坐标，116/111/68/43/5/22/18 不变 |
| XC-01 | C 真实主网页接入端到端验证（I21/I23/I28） | C/B | PENDING | evidence/B_D14_reload_check.json 67/67（integration.html 模拟宿主，7 张截图）；docs/B_README.md §3–§4；docs/B_D13_integration.md | C 按 B_D13_integration.md 与 B_README.md §4 接入后回传真实页面截图与失败记录给 B 归档；C 真实主网页（真实底图/路由/组件）尚未接入联调；模拟宿主 67/67 PASS |
| XC-02 | 公开部署 URL 与远端复检（DEP-04 / GATE-03） | C/B | PENDING | evidence/B_D14_deploy_check.json remote_check.executed=false；http_simulation /public/taishan/ 688/688 文件 200（13,801,480 B） | C 上线后提供公开 URL，B 运行 check_d14_deploy.py --base-url <前缀> 复检并回写证据；远端公网未复检（本交付环境离线） |
| XC-03 | C 筛选控件与共享状态契约对齐（I21/I27/I33） | C/B | PENDING | evidence/B_D14_crossfilter.json filter_case 462 + canonical_filter 110 + theme_canonical 61 + theme_negative 6 PASS；docs/B_README.md §4；docs/B_D13_integration.md 第 4 节；evidence/B_D14_theme_bridge_rerun.json | 按 B_README.md §4 第 5–6、8 项接入：展示全集与可靠高程子集分开展示，主题仅用 approved 标签并提示 pending/rejected 不参与筛选，__unconfirmed__ 走 bridge queryView 语义，periods 与 yearRange 语义不同；crossfilter / layers 接口已就绪（生产主题 approved 1,047 / 772 目录，T01 344/337/263；__unconfirmed__ 须经 C queryView 处理，A bridge 复跑 141/133/114）；C 主网页筛选控件（periods / yearRange、themes、展示 vs 可靠口径）未联调 |
| XC-04 | 目标真机移动端地形性能实测（I25/I29） | C/B | PENDING | D13 evidence/B_D13_integration_browser.json mobile.*（D13 证据沿用）；evidence/B_D14_reload_check.json（仅桌面 headless） | C 在目标手机/真实网络实测 terrainLoadMs 与 fps 并回传 B；需要时调整 evaluateTerrainCapability 阈值参数；D14 未重测移动端；真机 terrainLoadMs 与 fps 未测（D14 桌面 headless lastTerrainLoadMs=2698 ms） |
| XABC-01 | A/B/C 三方最终签认 | A/B/C | PENDING | docs/B_final_acceptance.csv；docs/B_final_limitations.md §8；docs/B_D14_handover.md | 三方在最终验收记录签认后关闭 GATE-08；B 端交付物与证据已完成；待 A/C 核对交叉项后三方签认 |

## 8 交付物与打包校验

### 8.1 工作包文件（`D14_B/`，按仓库相对路径）

| 顶层目录/文件 | 文件数 | 字节数 |
|---|---:|---:|
| `README.md` | 1 | 6,633 |
| `assets` | 83 | 4,914,669 |
| `data` | 592 | 6,346,121 |
| `docs` | 19 | 911,914 |
| `evidence` | 63 | 37,520,617 |
| `modules` | 13 | 2,540,690 |
| `package.json` | 1 | 600 |
| `resources` | 1 | 90,652 |
| `scripts` | 14 | 758,754 |
| `tests` | 8 | 2,020,593 |
| **合计** | **795** | **55,111,243** |

- 公开部署目录 `data/`、`assets/`、`modules/`：688 个文件、13,801,480 B（data/, assets/, modules/）。
- 二进制栅格 694 个（图层瓦片 567、地形瓦片 81、截图 36、图层 GeoTIFF 8、DEM 2）；`hashed_files` 99 个非二进制文件；`resources/B_SHA256SUMS.txt` 794 行。
- 仓库 Git 跟踪代码/清单/矢量/模型/文档/证据 JSON（不含 PNG/TIF/截图，.gitignore）；完整可离线运行内容以资源包为准。

### 8.2 资源包与校验和

- 资源包：`泰山V3_D14_B端最终验收与资源交付_v1.1.zip`（工作区根目录；顶层目录 `D14_B/`；确定性 zip：固定时间戳 2026-12-20 00:00:00、条目排序、deflate 9、权限 0644）。已归档 v1.0 资源包原样保留未改动。
- 校验和：`泰山V3_D14_B端最终验收与资源交付_v1.1.zip.sha256`（`<sha256> *<name>` 格式，UTF-8 LF）；校验命令 `sha256sum -c "泰山V3_D14_B端最终验收与资源交付_v1.1.zip.sha256"`。zip 字节数与 SHA-256 以旁文件与 `_d14_work/zip_verify.json` 为准（不写入包内以避免自引用）。
- 包内逐文件清单：`resources/B_SHA256SUMS.txt`（`cd D14_B && sha256sum -c resources/B_SHA256SUMS.txt`），794 行，覆盖除自身外全部 794 个文件。

### 8.3 资源包校验 K01–K03

`_d14_work/verify_zip.py` 解压后逐文件复算，结果写入 `_d14_work/zip_verify.json`；同时记录在 `docs/B_final_quality.json` 的 `validation.zip_verify`：

| 检查 | 结果 | 实际 |
|---|---|---|
| K01 条目集合 | PASS | entries=795、folder_files=795、top_level_dirs=['D14_B']、zip_equals_folder=True |
| K02 旁文件/解压哈希 | PASS | sidecar_match=True、testzip_ok=True、extracted_mismatches=0 |
| K03 manifest/quality/SHA 清单 | PASS | 资源 27（图层 23 + 地形 4）、瓦片 648（8 套摘要，4,704,817 B）、SHA 清单 794 行（坏 0 / 缺 0）、hashed_files 99/99、outputs 28、errors 0 |

### 8.4 quality 输出哈希（`docs/B_final_quality.json`）

| 输出 | 字节 | SHA-256 |
|---|---:|---|
| layers_manifest（`data/spatial/layers/manifest.json`） | 282,431 | `c50935dd3d6789fb5a74e5a491b636780e1176551bb5a1d59da174fb974d26d4` |
| terrain_manifest（`data/spatial/terrain/manifest.json`） | 48,331 | `2322ff158540e6c7b0dc01aaca3c40bb126676e7b2b7878e239e467359ddfe39` |
| spatial_model（`data/spatial/crossfilter/spatial_model.json`） | 1,508,178 | `b6b64359e38331d6a36e1ad2bafde578a2af662a5c58e6c389f20929485bbc67` |
| spatial_counts（`docs/B_D13_spatial_counts.json`） | 373,619 | `119775b0032e9656b91b2eb2767c8f5ba26a1f88ef28b8d4d81dcff723d0c750` |
| crossfilter_module（`modules/spatial/crossfilter/index.js`） | 35,905 | `8e4d2e45b01be08d14cc3391a0df7dc54d47f9d48069967d328c46f69782cb2f` |
| layers_module（`modules/spatial/layers/index.js`） | 73,892 | `098fa64bc2df613d7191b885af6bd33b28621e3702a0f0a5b8c7f36de8d731e1` |
| terrain_module（`modules/spatial/terrain/index.js`） | 23,962 | `dcfabe3efe0c502d2031986000ad132702c754ae2c1a812e22e8bab0551496d4` |
| integration_page（`modules/spatial/layers/integration.html`） | 80,538 | `00c6eab12ecc8fc5bd35c205195d975300e5265527337cedae927453329e7b1c` |
| demo_page（`modules/spatial/layers/demo.html`） | 25,878 | `fbea34188aa0fccf859a9fb0146c99c1d15786d7d4ec5e633df9043e3f19d7bb` |
| final_acceptance（`docs/B_final_acceptance.csv`） | 15,637 | `57eda2bc6b770aec17f84a4386b92956e16d3dec7219e9d2fc823d18f2f64f72` |
| final_limitations（`docs/B_final_limitations.md`） | 27,587 | `f25f7d33ea88306c29a37c1b4328e9a6b39a9f53e7aa3d97972dd6b99258660b` |
| readme_for_c（`docs/B_README.md`） | 19,655 | `4ab12eea91c9cf73646bc6993db365e37a6390a017b8923ba224e1775029a271` |
| changelog（`docs/B_CHANGELOG.md`） | 10,726 | `78a67b355dd4ff6aa3ccc303a529e662c805c8c5a64994f80bb3f84f4b352427` |
| handover（`docs/B_D14_handover.md`） | — | 见 `docs/B_final_quality.json` 的 `outputs.handover`（本回执不内嵌自身哈希） |
| issues_csv（`docs/B_D14_issues.csv`） | 24,849 | `935a7ae93710d3c73e753d3c679da7ed1fa974cf11699a0872fd7ad0e32f4c5b` |
| crossfilter_csv（`tests/B_D14_crossfilter.csv`） | 827,252 | `b7d6831e6e4a93413ae9b6512ef3980a3c43b64ff4cd7a39b3c926e6f3c5b8bc` |
| crossfilter_evidence（`evidence/B_D14_crossfilter.json`） | 6,662 | `d60ddbf31b81b16962eed3fcdf1b2fc5c494559ca9afa3c93afac79747834206` |
| crossfilter_terminal（`evidence/B_D14_crossfilter_terminal.txt`） | 2,441 | `f1429aca7aa36cb12c6889b2891a2b41bad8a6ec57eea80e86606f484c3ab8ee` |
| module_test_log（`evidence/B_D14_module_test_terminal.txt`） | 3,890 | `5a293018feb7c21b057ea30a6dc80bda1ff7a53eb8c08ee763d58dec896e8fdb` |
| module_test_cases（`tests/B_D13_module_check.mjs`） | 129,164 | `18d56401230b2953a3515585c6ac463f4fe58e67f3cba3afee7bc8e98893619d` |
| deploy_check_script（`scripts/spatial/check_d14_deploy.py`） | 91,744 | `ee52a1284b076f7a6b0de5b8a41b762ff0f1ea751eb343d5280bcb540c57274f` |
| deploy_check_evidence（`evidence/B_D14_deploy_check.json`） | 51,063 | `7e58931a5dda8aeb3b4b7dd40c1306d64db4c2c10f32a9561f62b9b4360b13f2` |
| deploy_check_terminal（`evidence/B_D14_deploy_check_terminal.txt`） | 4,601 | `bd508492794f43a89c9a4f20107a9f202aa457505be7323af48a7c0c06a16b8c` |
| reload_check_evidence（`evidence/B_D14_reload_check.json`） | 64,622 | `2fd23efc1bf2c6f8b6f9f4ea44b757a9dd83ca97d665e877517f604587ad1d21` |
| reload_check_terminal（`evidence/B_D14_reload_check_terminal.txt`） | 4,046 | `e5e3e7ad356ae257aa3c4015601fd34a53385e55993695a98d0164f6aef83e2a` |
| final_validation_script（`scripts/spatial/validate_d14_final.py`） | 92,357 | `9385456952724feca4816532233708ee90a00700bc18813f68c6e5d6ef6c3bda` |
| integration_report（`docs/B_D13_integration.md`） | 43,627 | `80332c885b58e49ded92e08688e9e89e547361f3d27036fc16196ac97ae5291a` |
| sha256sums（`resources/B_SHA256SUMS.txt`） | — | 行数由 verify_zip.py K03 复核；SHA 清单自身不列入 quality 的 outputs/hashed_files 哈希，避免自引用 |

## 9 提交与推送

- 分支：`dev-b-spatial`（承接 D13 补记 `2d0ff7a`）；仓库副本 `Taishan_V3_D14_test`；作者沿用 `zhouzhou07142022-dotcom <zhouzhou07142022@gmail.com>`（仅仓库本地配置），`core.autocrlf=false`。
- **交付提交**：`b4d1dc960c5aa98507612d95907cf07f25e84be7`（简写 `b4d1dc9`）— `D14-B RC2: reviewed themes update, spatial model v1.1 and G013 review`。
- **文档补记提交**：`D14-B: record delivery commit sha in handover`（仅更新本回执与 `docs/handover/B/` 副本，不改代码/数据/证据），SHA 见仓库 `git log -1`。
- **推送状态**：已执行推送并成功：To https://github.com/zhouzhou07142022-dotcom/Taishan_V3.git 2d0ff7a..82a7d63 dev-b-spatial -> dev-b-spatial（经本地代理 127.0.0.1:7890；本地提交 b4d1dc9 + 82a7d63）；`main` 未改动。推送命令：`git -C "C:/Users/12592/Desktop/泰山可视化/Taishan_V3_D14_test" -c http.version=HTTP/1.1 push origin dev-b-spatial`。

## 10 给 C 与 A 的说明

1. 取 `泰山V3_D14_B端最终验收与资源交付_v1.1.zip` 解压得到 `D14_B/`；校验方法见 `docs/B_README.md` §2（`sha256sum -c` 旁文件与 `resources/B_SHA256SUMS.txt`）。
2. 重新加载：把 `D14_B/` 内 `data/`、`assets/`、`modules/` 原样放到站点 `/public/taishan/` 子路径（或 `D14_B/` 作为该子路径根），打开 `/public/taishan/modules/spatial/layers/integration.html`，按 `docs/B_README.md` §3.2 的 9 项预期观测核对（初始 913/890/671、13 图层、图例 9/8/2/5/3/2、3D 18 张地形瓦片、full 1214/1167/882 与动态热点外提示、full+唐 7/7/7、F01 7/7/7、A2429 选中、reload 后回到初始）。
3. 模块：`crossfilter 1.0.0-d13`、`layers 1.2.0-d13`、`terrain 1.0.0-d10`；`baseUrl` 指向包含 `data/spatial/layers/**` 的包根并以 `/` 结尾；按 `docs/B_D13_integration.md` 与 `docs/B_README.md` §4 接入主网页。
4. 地形：包内已含 DEM 与 terrain-RGB 瓦片，默认相对路径可达，无需 `?terrainBase=`；如更改地形目录再传该参数。原始 Copernicus 瓦片不随包再分发。
5. 口径：展示全集与可靠高程子集分开展示；热点浮窗读当前计数字段；主题仅匹配 approved 标签（A 端 D14 RC2：approved 1,047 / 772 个目录，pending 98、rejected 2 不参与筛选；`__unconfirmed__` 按 A 端 bridge queryView 语义处理）；未落图站点/记录以清单为准（G013 候选已复核，v1.1 不纳入站点层）。
6. 署名与免责：保留「许可与署名」卡片（读取 manifest）与可视域 5 项免责关键词；不得把理论可视域表述为真实观景保证。
7. 待 C 回传：公开部署 URL（B 运行 `check_d14_deploy.py --base-url` 复检，GATE-03/XC-02）、C 主网页接入截图与失败记录（XC-01/XC-03）、目标真机 terrainLoadMs 与 fps（XC-04）。
8. 待 A/C 提供：未落图站点/记录坐标核实（I17/XB-02：G077/G086/G087/G096 仅区域描述无中心点；G013 候选待 A/C 确认坐标系与精度后按 `docs/B_D14_g013_review.md` §5 条件回填），更新后需重跑 `build_d13_model.py` → `gen_d13_spatial_counts.mjs` → `validate_d14_final.py` 并重新打包。主题 `review_status=approved` 标签已由 A 端交付并在 v1.1 并入（I27 已修复，XB-01 B 端完成，最终签认见 XABC-01）。

## 11 局限

- 主题标签（D14 RC2，v1.1）：输入为 A 端人工审核版 inscription_themes.csv（1,147 行：approved 1,047 / pending 98 / rejected 2，772 个目录有 approved），仅 review_status=approved 参与筛选；生产 themes 筛选可用（T01 344/337/263、T01|T05 409/401/317、T11|T12 62/59/36、全选 772/757/557）；__unconfirmed__ 不是第 13 类，主网页须按 A 端 bridge queryView 语义先处理（141/133/114），B 模型直接匹配 __unconfirmed__ 为 0（I27 已修复，XB-01 B 端完成）。
- C 真实主网页 E2E 尚未联调：D14 重载验证在 B 端 integration.html 模拟宿主完成（67/67 PASS，7 张截图），C 按 docs/B_README.md §3–§4 接入后回传截图与失败记录（I28、XC-01）。
- D14 未重测移动端：移动端地形加载与降级结论沿用 D13 证据（约 390×456 视口、能力信号注入、SwiftShader 软件渲染）；真机 terrainLoadMs 与 fps 待 C 实测（I29、XC-04）。
- 定位坐标为站点参照点，不是碑刻单体实测坐标；C_hollow 43 点为近似/示意定位（部分为代理点）；5 站未落图、22 条记录未落图仅以清单交付；G013 候选点（EIA 2024-04 报告 117.119454°,36.214851°）经 B 复核（docs/B_D14_g013_review.md）：万仙楼偏移 1.63 m 仅作邻近参照、表格未声明坐标系、无实测精度，v1.1 不纳入冻结站点层、18 条记录不补坐标（I17、XB-02 PENDING）。
- 记录级 coord_grade 与站点级可靠性符号（B_solid / C_hollow）是两套不同维度，图例/浮窗须分别标注（I30）。
- full 范围热点内展示 950 条，热点外 217 条（可靠高程 197 条）无 hotspot_id；热点图层只覆盖有 hotspot_id 的记录，HUD/说明面板须用 display/reliable 计数与 sites_breakdown（I16、I32）。
- periods（A 端分期映射 913 / 未映射 301）与 yearRange（仅对已映射记录生效）语义不同，不能互相替代（I33）。
- 公开部署远端复检 DEP-04 未执行（离线 SKIP）：本地 /public/taishan/ 子路径模拟 688/688 文件 200（13,801,480 B）；真实公网 URL 待 C 上线后由 B 运行 check_d14_deploy.py --base-url 复检（GATE-03、XC-02）。
- 瓦片为 256×256（z11–z14），DPR=1 时 2× 放大；z11–z12 仅显示 100 m 计曲线（首曲线 minzoom=13）属显示分级；地形为 Copernicus GLO-30 30 m DSM 非实测 DTM，可视域为理论通视模型，不含植被/建筑遮挡，不构成真实观景保证（I18、I19、I24、I26）。重载与 lastTerrainLoadMs=6822 ms 在无头 Chrome + SwiftShader 下测得，不代表真机 GPU/网络（I25）。
