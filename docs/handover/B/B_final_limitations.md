# D14-B 最终空间质量局限与未决问题（B_final_limitations）

- 版本：`B_D14_v1.1`（最终验收与资源交付 · D14 RC2 主题并入与 G013 复核）；日期：2026-12-20；归属：成员 B（空间与地形）
- 对应工作包：`D14_B/`；质量报告：`docs/B_final_quality.json`；验收清单：`docs/B_final_acceptance.csv`；问题台账：`docs/B_D14_issues.csv`
- 对应提交：`b4d1dc960c5aa98507612d95907cf07f25e84be7`（`b4d1dc9`）
- 资源包：`泰山V3_D14_B端最终验收与资源交付_v1.1.zip`（含 `resources/B_SHA256SUMS.txt`）

本文档对应 D14 指南步骤（3）“完成最终空间质量报告及 A/B/C 交叉验收，标记未解决问题”。所有结论以包内冻结数据与证据文件为准；未完成或依赖他方的事项一律标为 OPEN / PENDING，不以 PASS 代替。

## 1 范围与版本

D14 是 B 端最终验收与资源交付阶段：冻结空间表、图层清单与地形资源，检查公开部署环境的瓦片/图层地址、许可署名、NoData 与边界，输出最终质量报告、局限说明、验收清单、给 C 的重新加载说明（`docs/B_README.md`）、变更记录与独立资源包。v1.0 不重建六图层数据、不改模块逻辑：相对 D13_B 新增地形资源/D10 空间表/生成脚本/证据/文档，并更新集成页与元数据。v1.1（D14 RC2）按 A 端人工审核版主题表（`inscription_themes.csv`，1,147 行：approved 1,047 / pending 98 / rejected 2）完整替换主题输入，重建空间模型 `B_D13_spatial_model_v1.1` 与计数快照 `B_D13_spatial_counts_v1.1`，同步重跑独立复算、模块测试、部署检查与浏览器重载（67/67 PASS），并完成 G013 候选坐标复核（`docs/B_D14_g013_review.md`）；六图层数据/瓦片/地形资源与模块版本保持冻结；已归档的 v1.0 未改动。

| 项目 | 版本 / 值 |
|---|---|
| 交付版本 | `B_D14_v1.1`（D14 RC2，2026-12-20） |
| 空间模型 | `B_D13_spatial_model_v1.1`（1,214 条关联记录 / 116 站点 / 46 热点组；主题输入 A 端 RC2 已审表：approved 1,047 / pending 98 / rejected 2） |
| 计数快照 | `B_D13_spatial_counts_v1.1`（`docs/B_D13_spatial_counts.json`） |
| 图层清单 | `B_D12_layers_v1.1`（release `B_D12_v1.0`，23 项资源） |
| 地形清单 | `B_D10_terrain_v1.0`（release `B_D10_v1.0`，4 项资源） |
| 模块 | crossfilter `1.0.0-d13`、layers `1.2.0-d13`、terrain `1.0.0-d10`、MapLibre GL JS `5.24.2`（vendor 离线） |
| 契约 | `1.0.0-draft` |
| 验收范围 | B01–B08 任务项 8 项 + 门槛/交付检查 12 项 + A/B/C 交叉验收 7 项 = 27 项（PASS 19 / PENDING 8 / FAIL 0） |

## 2 数据口径限制

- 所有空间计数与定位均以站点参照坐标（`data/spatial/location_links.csv` / `sites.csv`）为准，不是碑刻单体实测坐标。记录级 `coord_grade`（C/D，来自关联表）与站点级可靠性符号（`B_solid` / `C_hollow`，来自站点参照坐标）是两套不同维度，不可互相替代（I17、I30）。
- 116 个站点中 111 个落图：`B_solid` 68 个、`C_hollow` 43 个（C 级为近似/示意定位，部分为代理点）；5 个站点未落图（G013、G077、G086、G087、G096），22 条未落图记录仅以 CSV 清单交付，不进入地图点层，空坐标不填 0（I17）。G013 泰山烈士纪念碑候选坐标（EIA 2024-04 报告表 2.2-11 第 9 项 117.119454°,36.214851°）已经 B 复核：候选点位于 S006 西北 111.9 m、距 S006–S007 连线 20.3 m、30 m DEM 300.9 m、东降坡向桃花涧，与 18 条记录方位描述相符；但表格未声明坐标系、无实测精度，且 A 端明确 18 条不补坐标，v1.1 不将其纳入冻结站点层（`docs/B_D14_g013_review.md`、`evidence/B_D14_g013_verification.json`），116/111/68/43/5/22/18 不变。
- 三范围基线（命中/展示/可靠高程）：central 913/890/671，full 1214/1167/882，extant_candidates 859/838/632；未可靠高程 219/285/206 条不计入可靠高程统计；非展示排除 23/47/21 条。可靠高程字段与重新派生结果一致（mismatch 0）。
- full 范围内热点内展示 950 条，热点外 217 条展示（其中可靠高程 197 条）；热点图层只统计/渲染有 `hotspot_id` 的记录，热点外记录只在站点明细 `sites_breakdown`（展示 1,167 / 可靠 882）与 HUD 中体现（I16、I32）。
- 热点按相同参照坐标合并为 46 组（`hotspot_sites.csv` 74 个站点），等级与圆圈大小只是“关联集中度”展示分级（阈值 60/35/20/10），不代表碑刻实际间距、不是密度核估计（I16）。静态基线 `static_*` 与当前筛选计数并存，页面应展示当前计数字段（I31）。
- 主题标签（D14 RC2，v1.1）：A 端人工审核版 `inscription_themes.csv` 共 1,147 行——approved 1,047 条（覆盖 772 个目录）进入模型，pending 98 条与 rejected 2 条不参与筛选；词表 `D13-v3`。生产 themes 筛选可用：T01 344/337/263（站点 50）、T01|T05 409/401/317、T11|T12 62/59/36、T01|T05 且唐宋 9/8/7、全选 772/757/557；`__unconfirmed__` 不是第 13 类，须由 C 端 bridge queryView 先处理（141/133/114），B 模型直接匹配 `__unconfirmed__` 为 0（I27 已修复，XB-01 B 端完成）。
- `periods` 按 A 端分期映射（已映射 913，未映射 301 回退 dynasty），`yearRange` 仅对已映射记录生效，两者语义不同（I33）。

## 3 地形与派生图层限制

- 地形为 Copernicus DEM GLO-30（30 m DSM，EGM2008），不是实测 DTM；站点拟合 111/111 within 3 m（max 0.4 m，mean 0.046 m，z14 terrain-RGB 双线性解码对比裁剪后 Float32 DEM）。
- 原始 Copernicus 瓦片 `Copernicus_DSM_COG_10_N36_00_E117_00_DEM.tif`（46,546,418 B，sha256 `33bed0881c0f065a3e82c699ab72872f0a8b97cc341c055eb8e19dbb11323e31`）不随交付包再分发，仅记录来源、大小与 SHA-256（FRZ-05）；包内只含 2 个裁剪后 DEM GeoTIFF（WGS84 / UTM50N）与 81 张 terrain-RGB 瓦片（z11–z14，4,126,421 B）。
- 高程分层着色（9 级）、地形坡度（8 级，UTM50N Horn 3×3，单位度）、等高线（410 条：计曲线 66 条每 100 m，首曲线 344 条每 25 m，简化 10 m）均由 30 m DEM 派生，仅作地形示意，不能替代实测地形图、工程测量或更高精度 DEM（I19）。
- 坡度 NoData 为 -9999 / 255；研究区边界处坡度 NoData 由 8 邻域规则产生；全部瓦片 alpha=0 表示 NoData（RGB 恒为 0，不渲染），可视域 alpha=0 表示未分析/范围外，不计入不可见（ND-01、ND-03）。
- z11–z12 仅显示 100 m 计曲线（首曲线 minzoom=13），热点圆半径 z11=0.5×、z12=0.65×；属显示分级，数据未简化（I24）。
- 栅格瓦片为 256×256、z11–z14；MapLibre 以 512 逻辑像素渲染 256 瓦片，DPR=1 时显示为 2× 放大，不做降采样（I26）。3D 地形在无头 Chrome + SwiftShader 下单次加载 lastTerrainLoadMs=6822 ms，不代表真机 GPU/网络耗时（I25、I29）。

## 4 可视域限制（理论模型，不构成真实观景保证）

- 模型：30 m DEM（D10-B EPSG:32650）径向视线模型，双线性采样，步长 15.0 m，地球曲率 + 折射系数 k=0.13，观测/目标高 1.7 m，分析半径 5000.0 m（5 km）；每视点网格 133,945 cell（30 m）。

| 视点 | 站点 | 经度 | 纬度 | 可见 cell | 分析 cell | 未分析 cell | 可见比例 | 可见面积 km² | 不可见面积 km² |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| S018 | 玉皇顶 | 117.103265 | 36.257004 | 6,894 | 70,738 | 63,207 | 9.75% | 6.2046 | 57.4596 |
| G046 | 瞻鲁台 | 117.1059727 | 36.2543417 | 8,788 | 74,577 | 59,368 | 11.78% | 7.9092 | 59.2101 |
| S014 | 南天门 | 117.098369 | 36.255489 | 537 | 68,924 | 65,021 | 0.78% | 0.4833 | 61.5483 |
| S010 | 中天门 | 117.108326 | 36.241042 | 1,989 | 83,763 | 50,182 | 2.37% | 1.7901 | 73.5966 |
| S001 | 岱庙 | 117.125082 | 36.194706 | 6,095 | 66,651 | 67,294 | 9.14% | 5.4855 | 54.5004 |

- 可视域只考虑地形遮挡，**不含植被/建筑遮挡**；视点为站点参照点坐标，不是碑刻单体位置；未分析/范围外 cell=255 → 瓦片 alpha=0 不渲染，不可误读为“不可见”。S014 南天门可见比例 0.78% 较低与视点地形、山脊遮挡和 5 km 半径有关。
- 全部可视域结果**仅作地形通视理论示意，不替代现场勘测，不构成真实观景保证**；集成页公开免责声明包含 5 项关键词（理论分析、不含植被/建筑遮挡、仅作地形通视理论示意、不替代现场勘测、不构成真实观景保证），reload_check `disclaimer.viewshedTheoreticalOnly` 与部署检查 LIC-04 均 PASS。
- 视点切换只加载活动视点瓦片；视点选择不改变任何计数与选中对象。

## 5 许可、署名与部署限制

- 图层署名（`data/spatial/layers/manifest.json`）：`© ESA / Airbus — Copernicus DEM GLO-30; © OpenStreetMap contributors (ODbL); D10-B spatial tables (member B)`；许可：`Copernicus DEM free licence (ESA/Airbus), attribution required; ODbL for OpenStreetMap-derived reference coordinates`。
- 地形署名（`data/spatial/terrain/manifest.json`）：`© ESA / Airbus — Copernicus DEM GLO-30; © OpenStreetMap contributors (ODbL) for site reference coordinates`；许可：`Copernicus DEM free licence (ESA/Airbus), attribution required`；来源：Copernicus DEM GLO-30 (COP30), European Space Agency / Airbus，source_url：https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N36_00_E117_00_DEM/。
- MapLibre GL JS 5.24.2（BSD-3-Clause）以 vendor 文件随包离线提供（layers 与 terrain 模块各一份，含 `maplibre-gl.LICENSE.txt`）；运行时零外部网络依赖（DEP-05）。
- 图层 23 项 + 地形 4 项 = 27 项资源的 credit/license/rights_status/owner 均完整（LIC-01、LIC-02、LIC-05）；集成页公开「许可与署名」卡片动态读取 manifest，并关闭 MapLibre 默认 attribution 控件避免重复（LIC-03、DEP-05）。
- 公开部署检查：本地 HTTP 子路径 `/public/taishan/` 模拟（DEP-03）——data/、assets/、modules/ 共 688 个文件全部 HTTP 200、13,801,480 B，648 张瓦片与全部图层地址/模板展开 URL 的字节、SHA-256、Content-Type 一致；缺失瓦片、越界前缀、路径穿越均 404。
- **远端公开部署复检 DEP-04 未执行（SKIP）**：本交付环境离线，`remote_check.executed=false`。真实公网域名/HTTPS/CDN 可达性需 C 上线后用 `check_d14_deploy.py --base-url <公开前缀>` 复验（GATE-03、XC-02）；跨源加载需服务端开启 CORS 或同源子路径部署。
- 仓库 Git 提交不含 PNG/TIF 与截图（供代码/清单/矢量/模型/文档入库，I20）；完整可离线运行的资源以独立资源包与 `resources/B_SHA256SUMS.txt` 为准。

## 6 验证覆盖与局限

- 独立复算：`validate_d14_final.py` 1777/1777 PASS（24 类；fixture 15 行），不导入构建脚本与 JS 模块。
- 模块测试：`node --test D14_B/tests/B_D13_module_check.mjs` 31/31 PASS，fail 0，耗时 595.037 ms（T01–T31）。
- 冻结/部署/许可/NoData/边界检查：27 项中 26 PASS / 0 FAIL / 1 SKIP（DEP-04）；分组 freeze 6/6、deploy 4 PASS + 1 SKIP、license 5/5、nodata 6/6、boundary 5/5。
- 浏览器重新加载：reload_check 67/67 PASS（Chrome/159.0.8154.59，headless Chrome，SwiftShader 软件 WebGL；本机 node:http `/public/taishan/` 子路径；227 个请求全部 200、8,771,587 B；3D 地形瓦片 20 张、1,018,989 B；console error 0 / page error 0）。
- 浏览器验证对象是 B 端集成/自检页 `modules/spatial/layers/integration.html`，不等同于 C 端主网页；C 主网页接入后需按 `docs/B_README.md` 自测并回传截图/失败记录（I28、XC-01）。D14 未重测移动端，移动端地形与降级结论沿用 D13 证据（I29、XC-04）。
- 资源包校验：K01–K03 全部 PASS（条目集合一致、旁文件/解压哈希一致、manifest 与 quality 复算一致）。zip 的字节数与 SHA-256 记录在旁文件 `.sha256` 与工作区 `_d14_work/zip_verify.json`，不写入包内以避免自引用。
- 未执行的外部验证：DEP-04 远端复检（离线）、C 真实主网页 E2E、C 目标设备真机性能、A 端主题审校后的模型重跑、三方签认；均已在验收清单标为 PENDING。

## 7 未决问题台账（`docs/B_D14_issues.csv`）

共 21 条：FIXED 4 / OPEN 17；D14 新增 0 条。D14 修复 I34（地形资源随包冻结）与 I35（热点外提示改为动态计算）；I22 已在 D12 修复并在 D14 复验。其余 OPEN 项均为数据/坐标/主题标签/宿主接入/真机性能等依赖他方或环境的事项，逐条如下：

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

## 8 A/B/C 交叉验收待办（`docs/B_final_acceptance.csv`）

| 编号 | 事项 | 责任方 | 状态 | 证据 | 待办 / 说明 |
|---|---|---|---|---|---|
| XB-01 | 主题标签审校（review_status=approved）后重跑模型与计数（I27） | A/B | PASS | evidence/B_D14_crossfilter.json（theme_production 17、theme_canonical 61、theme_negative 6、theme_fixture 15 行，合计 1777/1777 PASS）；evidence/B_D14_theme_bridge_rerun.json（A 端 check.mjs 24 组复跑）；evidence/B_D14_reload_check.json boot.themeReviewed + filter.themeT01.*；docs/B_D14_issues.csv I27（FIXED）；docs/B_final_limitations.md §2 | B 端更新、独立复算、模块测试 31/31、浏览器重载 67/67 完成（v1.1）；pending/rejected 不参与筛选；最终三方签认见 XABC-01；A 端 RC2 人工审核版 inscription_themes.csv（1,147 行：approved 1,047 / pending 98 / rejected 2；772 个目录有 approved）完整替换旧输入；B 重建模型 B_D13_spatial_model_v1.1、计数 B_D13_spatial_counts_v1.1；T01 344/337/263/50 站点、T01\|T05 409/401/317、T11\|T12 62/59/36、T01\|T05且唐宋 9/8/7、全选 772/757/557、__unconfirmed__（bridge）141/133/114；A check.mjs 24 组复跑 CSV 与 A 端结果逐字节一致 |
| XB-02 | 未落图站点与记录坐标核实（I17） | A/C/B | PENDING | data/spatial/layers/location_reliability.geojson（111 点）；evidence/B_D14_crossfilter.json unlocated_site 5 行 PASS；evidence/B_D14_g013_verification.json、docs/B_D14_g013_review.md（G013 候选复核） | G077/G086/G087/G096 仅区域描述无中心点；G013 候选待 A/C 确认坐标系（表格未声明）与精度后按 docs/B_D14_g013_review.md §5 条件回填并重算期望值；4 站与 22 条记录仍需 A/C 提供坐标；B 已复核 G013 候选（EIA 2024-04 表 2.2-11 第 9 项 117.119454°,36.214851°；与万仙楼偏移 1.63 m 仅邻近参照；距 S006 111.9 m、距 S006–S007 连线 20.3 m、DEM 300.9 m）；v1.1 不纳入冻结站点层：5 站未落图（G013/G077/G086/G087/G096）、22 条记录未落图；G013 18 条不补坐标，116/111/68/43/5/22/18 不变 |
| XC-01 | C 真实主网页接入端到端验证（I21/I23/I28） | C/B | PENDING | evidence/B_D14_reload_check.json 67/67（integration.html 模拟宿主，7 张截图）；docs/B_README.md §3–§4；docs/B_D13_integration.md | C 按 B_D13_integration.md 与 B_README.md §4 接入后回传真实页面截图与失败记录给 B 归档；C 真实主网页（真实底图/路由/组件）尚未接入联调；模拟宿主 67/67 PASS |
| XC-02 | 公开部署 URL 与远端复检（DEP-04 / GATE-03） | C/B | PENDING | evidence/B_D14_deploy_check.json remote_check.executed=false；http_simulation /public/taishan/ 688/688 文件 200（13,801,480 B） | C 上线后提供公开 URL，B 运行 check_d14_deploy.py --base-url <前缀> 复检并回写证据；远端公网未复检（本交付环境离线） |
| XC-03 | C 筛选控件与共享状态契约对齐（I21/I27/I33） | C/B | PENDING | evidence/B_D14_crossfilter.json filter_case 462 + canonical_filter 110 + theme_canonical 61 + theme_negative 6 PASS；docs/B_README.md §4；docs/B_D13_integration.md 第 4 节；evidence/B_D14_theme_bridge_rerun.json | 按 B_README.md §4 第 5–6、8 项接入：展示全集与可靠高程子集分开展示，主题仅用 approved 标签并提示 pending/rejected 不参与筛选，__unconfirmed__ 走 bridge queryView 语义，periods 与 yearRange 语义不同；crossfilter / layers 接口已就绪（生产主题 approved 1,047 / 772 目录，T01 344/337/263；__unconfirmed__ 须经 C queryView 处理，A bridge 复跑 141/133/114）；C 主网页筛选控件（periods / yearRange、themes、展示 vs 可靠口径）未联调 |
| XC-04 | 目标真机移动端地形性能实测（I25/I29） | C/B | PENDING | D13 evidence/B_D13_integration_browser.json mobile.*（D13 证据沿用）；evidence/B_D14_reload_check.json（仅桌面 headless） | C 在目标手机/真实网络实测 terrainLoadMs 与 fps 并回传 B；需要时调整 evaluateTerrainCapability 阈值参数；D14 未重测移动端；真机 terrainLoadMs 与 fps 未测（D14 桌面 headless lastTerrainLoadMs=2698 ms） |
| XABC-01 | A/B/C 三方最终签认 | A/B/C | PENDING | docs/B_final_acceptance.csv；docs/B_final_limitations.md §8；docs/B_D14_handover.md | 三方在最终验收记录签认后关闭 GATE-08；B 端交付物与证据已完成；待 A/C 核对交叉项后三方签认 |

验收清单共 27 项：PASS 19 项、PENDING 8 项、FAIL 0 项。B 端可独立完成的任务项（B01–B08）与检查项（GATE-01、02、04–07、09–12）均为 PASS；PENDING 项（GATE-03、GATE-08、XB-02、XC-01、XC-02、XC-03、XC-04、XABC-01）均需 A 端数据、C 端主网页/公开上线环境、真机或三方签认，已在清单中逐项标注责任方与证据，不视为已完成。
