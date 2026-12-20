# D14-B 变更记录（B_CHANGELOG）

当前版本 `B_D14_v1.1`（D14 RC2，2026-12-20）：在 v1.0（已归档，未改动）基础上按 A 端人工审核版主题表替换主题输入、重建空间模型与计数快照并重跑全部验证，完成 G013 候选坐标复核。v1.0 相对 D13_B 并入 D10 地形资源与 D10 空间表、更新集成页与元数据，并补齐最终验收、质量报告、局限说明、README、变更记录与 SHA-256 校验清单；六图层数据与模块逻辑未重建。

## 版本沿革

| 阶段 | 版本 | 日期 | 主题 | 关键交付 |
|---|---|---|---|---|
| D10 | `B_D10_v1.0` | 2026-12-15 | 空间数据修订与三维地形 | D10 空间表、DEM（WGS84/UTM50N）、terrain-RGB 瓦片与地形清单 `B_D10_terrain_v1.0`、terrain 模块 `1.0.0-d10`、站点拟合 111/111 |
| D11 | `B_D11_v1.0` | 2026-12-15 | 六项空间专题图层 | 高程分层/坡度/等高线/热点/可视域/定位可靠性六图层与图层模块 `1.0.0-d11`、清单 `B_D11_layers_v1.0` |
| D12 | `B_D12_v1.0` | 2026-12-17 | 空间图层复核与性能优化 | 图层复核、显示分级、styledata 自动重挂修复、模块 `1.1.0-d12`、清单 `B_D12_layers_v1.1` |
| D13 | `B_D13_v1.0` | 2026-12-18 | 空间联动与质量回归 | 空间模型 `B_D13_spatial_model_v1.0`、计数快照 `B_D13_spatial_counts_v1.0`、crossfilter `1.0.0-d13`、图层模块 `1.2.0-d13`、1690 行独立复算、128 项浏览器接入验证 |
| D14 | `B_D14_v1.0` | 2026-12-19 | 最终验收与资源交付 | 冻结空间表/图层/地形资源、集成页 D14 适配、部署/许可/NoData/边界 27 项检查、重载验证、最终验收/质量/局限/README/变更记录、独立资源包与 SHA-256 清单（已归档） |
| D14 RC2 | `B_D14_v1.1` | 2026-12-20 | 已审主题并入与 G013 复核 | A 端 RC2 主题表替换（approved 1,047 / pending 98 / rejected 2）、模型/计数 v1.1、独立复算 1,777 行、模块测试 31/31、重载验证 67/67、G013 候选复核与图例更新 |

## D14 RC2（v1.1）变更（2026-12-20）

### 替换与重建

- 主题输入：`data/spatial/crossfilter/inputs/inscription_themes.csv` 以 A 端 D14 RC2 人工审核版完整替换（1,147 行：approved 1,047 / pending 98 / rejected 2；772 个目录有 approved；vocabulary `D13-v3`；不追加旧 612 行）；`build_d13_model.py` 的 INPUTS 指向包内真实输入。
- 空间模型：`data/spatial/crossfilter/spatial_model.json` 重建为 `B_D13_spatial_model_v1.1`（1,508,178 B，sha256 `b6b64359…`）；仅 `review_status == approved` 的标签写入记录 `theme_ids`；`theme_status` 记录 approved/pending/rejected/total 与 `source_ids_with_approved`，删除旧零命中提示。
- 计数快照：`docs/B_D13_spatial_counts.json` 重生成 `B_D13_spatial_counts_v1.1`（373,619 B，sha256 `119775b0…`）；F22（T01）由 0/0/0 变为 344/337/263（站点 50）；filter_options central themes 为 T01–T12。
- `modules/spatial/crossfilter/index.js`：仅模型版本常量升级为 `B_D13_spatial_model_v1.1`（`CROSSFILTER_VERSION` 仍 `1.0.0-d13`，FRZ-04 PASS）。
- 复算与测试：`validate_d14_final.py` / `validate_d13_crossfilter.py` 的 THM/THF/主题组合断言改为从 CSV 独立重算（保留 T99 与 `__unconfirmed__` 负例）；`gen_d13_spatial_counts.mjs` 主题 fixture 改为先清空克隆 `theme_ids` 再注入；`tests/B_D13_module_check.mjs` T21 更新为 approved 1,047 / 772 目录 / pending 98 / rejected 2 / T01 344/337/263。
- 集成页 `modules/spatial/layers/integration.html`：主题说明与计数卡动态显示 approved/pending/rejected；定位可靠性图例注明 B 级实心=可靠定位点、C 级空心=近似/示意定位（含代理点）、坐标为站点参照点非碑刻单体实测坐标、空坐标 5 站（含 G013 候选）不落图；“热点外”提示仍为动态计算。
- G013 候选坐标复核：新增 `evidence/B_D14_g013_verification.json` 与 `docs/B_D14_g013_review.md`；结论为 v1.1 不纳入冻结站点层（18 条记录不补坐标），站点/可靠性/未落图口径 116/111/68/43/5/22/18 不变。

### 重生成证据

- `tests/B_D14_crossfilter.csv` 与 `tests/B_D13_crossfilter.csv`（各 1,777 行）；`evidence/B_D14_crossfilter.json`、`evidence/B_D13_crossfilter.json` 与终端日志（1777/1777 PASS，24 类，fixture 15 行）。
- `evidence/B_D14_module_test_terminal.txt`（31/31 PASS）；`evidence/B_D14_deploy_check.json`（27 项：26 PASS / 0 FAIL / 1 SKIP）；`evidence/B_D14_reload_check.json` 与终端（67/67 PASS，7 张截图，新增 `B_D14_05_filter_theme_t01.png`）。
- `evidence/B_D14_theme_bridge_rerun.{csv,json}`、`evidence/B_D14_theme_bridge_rerun_terminal.txt`：B 端在重建模型上复跑 A 端 `check.mjs` 24 组 bridge 检查，输出 CSV 与 A 端 `联调实测.csv` 逐字节一致（sha256 `3b9fd97c…`）。
- 重写 `docs/B_final_acceptance.csv`、`docs/B_D14_issues.csv`（I27 → FIXED；I17/I31/I33 追加 RC2 证据；XB-01 → PASS；XB-02 记录 B 复核结论仍 PENDING）、`docs/B_final_quality.json`（`B_D14_final_quality_v1.1`）、`resources/B_SHA256SUMS.txt`（794 行）、本变更记录、README 与交接回执；已归档的 v1.0 资源包未改动。

## D14 v1.0 变更（已归档）

### 新增

- 地形资源（83 个文件）：`assets/terrain/taishan_dem_30m_wgs84.tif`（423,592 B）、`assets/terrain/taishan_dem_30m_utm50n.tif`（364,656 B）与 `assets/terrain/web_terrain_rgb/**` 81 张 terrain-RGB 瓦片（z11–z14，4,126,421 B）。
- 空间表与输入（7 个文件）：`data/spatial/location_links.csv`、`sites.csv`、`sites.geojson`、`location_quality.csv`、`terrain/manifest.json`（`B_D10_terrain_v1.0`）、`crossfilter/inputs/period_dictionary.json`、`inscription_themes.csv`。
- 地形模块（6 个文件）：`modules/spatial/terrain/index.js`（`1.0.0-d10`）、`demo.html`、`vendor/`（MapLibre GL JS 5.24.2 与许可）、`.gitkeep`。
- 生成与校验脚本（6 个）：`scripts/spatial/build_d10_spatial.py`、`build_terrain.py`、`check_terrain_fit.py`、`validate_d10_spatial.py`（D10 原样并入，供复现源数据）；`check_d14_deploy.py`、`validate_d14_final.py`（D14 新增）。
- 测试与证据（14 个）：`tests/B_D14_crossfilter.csv`（1,690 行）；`evidence/B_D14_crossfilter.{json,txt}`、`B_D14_deploy_check.{json,txt}`、`B_D14_module_test_terminal.txt`、`B_D14_reload_check.{json,txt}`；`evidence/screenshots/B_D14_01…06_*.png`（6 张）。
- 文档与校验清单（8 个）：`docs/B_final_acceptance.csv`、`B_final_quality.json`、`B_final_limitations.md`、`B_README.md`、`B_CHANGELOG.md`、`B_D14_handover.md`、`B_D14_issues.csv`、`resources/B_SHA256SUMS.txt`。
- 合计新增 130 个文件（相对 D13_B）；完整文件数 795、55,107,791 B。

### 修改

- `modules/spatial/layers/integration.html`（D14）：默认地形根改为包内相对路径 `../../../assets/terrain/web_terrain_rgb/`（仍支持 `?terrainBase=` 覆盖）；full 范围“热点外”提示改为由当前计数动态计算（修复 I35）；新增公开「许可与署名」卡片（读取 manifest.attribution / license）与可视域免责声明（5 关键词）；关闭 MapLibre 默认 attribution 控件避免重复。
- `README.md`（D14_B 根，D14 版本说明）、`package.json`（D14 交接包元数据）。（v1.0 基线；v1.1 起 FRZ-06 允许 13 个文件变化，见上文 D14 RC2 节。）
- `docs/B_D14_issues.csv`：由 `docs/B_D13_issues.csv` 派生（D13 文件原样保留），I34/I35 改为 FIXED，I17/I18/I20/I21/I22/I23/I25/I28/I36 追加 D14 证据；v1.1 中 I27 改为 FIXED，I17/I31/I33 追加 RC2 证据。

### 冻结（与 D13_B 逐文件字节一致）

- `data/spatial/layers/**`（23 项资源：567 PNG 瓦片 + 8 GeoTIFF + 4 GeoJSON + 清单/CSV/JSON）、`data/spatial/location_links.csv`、`sites.csv`、`sites.geojson`、`location_quality.csv`、`viewshed_parameters.csv`、`terrain/manifest.json`、`crossfilter/inputs/period_dictionary.json`、`modules/spatial/layers/index.js`、`modules/spatial/layers/demo.html`、`modules/spatial/terrain/**`、`assets/terrain/**`、D10–D12 脚本/测试/证据/文档均与 D13_B 逐字节一致（FRZ-01/02/03/04/05 PASS）。v1.1 中被 RC2 重生成的文件（空间模型、计数快照、主题输入、crossfilter 常量、复算脚本/测试/交叉筛选证据）见上文 D14 RC2 节。
- 共同文件 665 个，其中未变更 652 个；`docs/B_D13_issues.csv` 等 D13 文件未改动（问题更新写入 `docs/B_D14_issues.csv`）。

### 移除

- 无（相对 D13_B 缺失 0 个文件）。原始 Copernicus 瓦片 `Copernicus_DSM_COG_10_N36_00_E117_00_DEM.tif` 仍不随包再分发，只在 `data/spatial/terrain/manifest.json` 记录来源/大小/SHA-256（FRZ-05）。

### 验证结果

- 独立复算：1777/1777 PASS（24 类，fixture 15 行；`validate_d14_final.py`）。
- 模块测试：31/31 PASS，fail 0，耗时 595.037 ms（T01–T31）。
- 冻结/部署/许可/NoData/边界：27 项中 26 PASS / 0 FAIL / 1 SKIP；本地 `/public/taishan/` 子路径模拟 688/688 文件 200（13,801,480 B），负例 404；远端 DEP-04 离线 SKIP。
- 浏览器重载：67/67 PASS（Chrome/159.0.8154.59）；227 请求全部 200（8,771,587 B），3D 地形 20 张（1,018,989 B），console/page error 0。初始计数 913/890/671，full 1214/1167/882 且热点外提示 217/197，full+唐 7/7/7 且动态提示 0/0，主题 T01 344/337/263，选中 A2429 → G057/HS09（C_hollow ±50 m 代理点），整页 reload 后 13 图层 / 913/890/671。
- 资源包：`泰山V3_D14_B端最终验收与资源交付_v1.1.zip`（顶层目录 `D14_B/`，确定性 zip：固定时间戳 2026-12-20 00:00:00、sorted、deflate 9、0644）；K01–K03 校验结果见 `docs/B_final_quality.json`（`validation.zip_verify`）与 `_d14_work/zip_verify.json`。
- 验收清单 27 项：PASS 17 / PENDING 10 / FAIL 0；问题台账 21 条：OPEN 17 / FIXED 4。

### 已修复与开放问题

- 已在 D14 RC2（v1.1）修复：I27（A 端已审主题表并入生产模型，themes 筛选可用）。
- 已在 D14 v1.0 修复：I34（地形瓦片与 DEM 随包冻结、默认包内相对路径，不再依赖 D10_B/ 外部目录）；I35（full 范围热点外提示改为动态计算，`dynamicOutside.*` 3 项 PASS）。
- 之前已修复并在 D14 复验：I22（宿主 `map.setStyle` 后自动重挂：reload_check `reload.*`、`view3d.*` PASS）。
- 仍开放：I16、I17、I18、I19、I20、I21、I23、I24、I25、I26、I28、I29、I30、I31、I32、I33、I36（17 条 OPEN，详见 `docs/B_final_limitations.md` §7 与 `docs/B_D14_issues.csv`）。
