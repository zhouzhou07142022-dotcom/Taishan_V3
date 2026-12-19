# D14-B 变更记录（B_CHANGELOG）

版本 `B_D14_v1.0`（最终验收与资源交付，2026-12-19）。D14 不重建六图层数据、不改空间模型与计数、不改模块逻辑：在 D13_B（`B_D13_v1.0`）基础上并入 D10 地形资源与 D10 空间表、更新集成页与元数据，并补齐最终验收、质量报告、局限说明、README、变更记录与 SHA-256 校验清单。

## 版本沿革

| 阶段 | 版本 | 日期 | 主题 | 关键交付 |
|---|---|---|---|---|
| D10 | `B_D10_v1.0` | 2026-12-15 | 空间数据修订与三维地形 | D10 空间表、DEM（WGS84/UTM50N）、terrain-RGB 瓦片与地形清单 `B_D10_terrain_v1.0`、terrain 模块 `1.0.0-d10`、站点拟合 111/111 |
| D11 | `B_D11_v1.0` | 2026-12-15 | 六项空间专题图层 | 高程分层/坡度/等高线/热点/可视域/定位可靠性六图层与图层模块 `1.0.0-d11`、清单 `B_D11_layers_v1.0` |
| D12 | `B_D12_v1.0` | 2026-12-17 | 空间图层复核与性能优化 | 图层复核、显示分级、styledata 自动重挂修复、模块 `1.1.0-d12`、清单 `B_D12_layers_v1.1` |
| D13 | `B_D13_v1.0` | 2026-12-18 | 空间联动与质量回归 | 空间模型 `B_D13_spatial_model_v1.0`、计数快照 `B_D13_spatial_counts_v1.0`、crossfilter `1.0.0-d13`、图层模块 `1.2.0-d13`、1690 行独立复算、128 项浏览器接入验证 |
| D14 | `B_D14_v1.0` | 2026-12-19 | 最终验收与资源交付 | 冻结空间表/图层/地形资源、集成页 D14 适配、部署/许可/NoData/边界 27 项检查、64 项重载验证、最终验收/质量/局限/README/变更记录、独立资源包与 SHA-256 清单 |

## D14 变更

### 新增

- 地形资源（83 个文件）：`assets/terrain/taishan_dem_30m_wgs84.tif`（423,592 B）、`assets/terrain/taishan_dem_30m_utm50n.tif`（364,656 B）与 `assets/terrain/web_terrain_rgb/**` 81 张 terrain-RGB 瓦片（z11–z14，4,126,421 B）。
- 空间表与输入（7 个文件）：`data/spatial/location_links.csv`、`sites.csv`、`sites.geojson`、`location_quality.csv`、`terrain/manifest.json`（`B_D10_terrain_v1.0`）、`crossfilter/inputs/period_dictionary.json`、`inscription_themes.csv`。
- 地形模块（6 个文件）：`modules/spatial/terrain/index.js`（`1.0.0-d10`）、`demo.html`、`vendor/`（MapLibre GL JS 5.24.2 与许可）、`.gitkeep`。
- 生成与校验脚本（6 个）：`scripts/spatial/build_d10_spatial.py`、`build_terrain.py`、`check_terrain_fit.py`、`validate_d10_spatial.py`（D10 原样并入，供复现源数据）；`check_d14_deploy.py`、`validate_d14_final.py`（D14 新增）。
- 测试与证据（14 个）：`tests/B_D14_crossfilter.csv`（1,690 行）；`evidence/B_D14_crossfilter.{json,txt}`、`B_D14_deploy_check.{json,txt}`、`B_D14_module_test_terminal.txt`、`B_D14_reload_check.{json,txt}`；`evidence/screenshots/B_D14_01…06_*.png`（6 张）。
- 文档与校验清单（8 个）：`docs/B_final_acceptance.csv`、`B_final_quality.json`、`B_final_limitations.md`、`B_README.md`、`B_CHANGELOG.md`、`B_D14_handover.md`、`B_D14_issues.csv`、`resources/B_SHA256SUMS.txt`。
- 合计新增 124 个文件（相对 D13_B）；完整文件数 789、53,266,604 B。

### 修改

- `modules/spatial/layers/integration.html`（D14）：默认地形根改为包内相对路径 `../../../assets/terrain/web_terrain_rgb/`（仍支持 `?terrainBase=` 覆盖）；full 范围“热点外”提示改为由当前计数动态计算（修复 I35）；新增公开「许可与署名」卡片（读取 manifest.attribution / license）与可视域免责声明（5 关键词）；关闭 MapLibre 默认 attribution 控件避免重复。
- `README.md`（D14_B 根，D14 版本说明）、`package.json`（D14 交接包元数据）。FRZ-06 允许 D14_B 相对 D13_B 仅上述 3 个文件变化。
- `docs/B_D14_issues.csv`：由 `docs/B_D13_issues.csv` 派生（D13 文件原样保留），I34/I35 改为 FIXED，I17/I18/I20/I21/I22/I23/I25/I27/I28/I36 追加 D14 证据。

### 冻结（与 D13_B 逐文件字节一致）

- `data/spatial/layers/**`（23 项资源：567 PNG 瓦片 + 8 GeoTIFF + 4 GeoJSON + 清单/CSV/JSON）、`data/spatial/crossfilter/spatial_model.json`、`data/spatial/viewshed_parameters.csv`、`docs/B_D13_spatial_counts.json`、`modules/spatial/crossfilter/index.js`、`modules/spatial/layers/index.js`、`modules/spatial/layers/demo.html`、D10–D13 测试/证据/文档、`scripts/spatial/` 既有脚本。
- 共同文件 665 个，其中未变更 662 个；`docs/B_D13_issues.csv` 等 D13 文件未改动（问题更新写入 `docs/B_D14_issues.csv`）。

### 移除

- 无（相对 D13_B 缺失 0 个文件）。原始 Copernicus 瓦片 `Copernicus_DSM_COG_10_N36_00_E117_00_DEM.tif` 仍不随包再分发，只在 `data/spatial/terrain/manifest.json` 记录来源/大小/SHA-256（FRZ-05）。

### 验证结果

- 独立复算：1690/1690 PASS（22 类，fixture 10 行；`validate_d14_final.py`）。
- 模块测试：31/31 PASS，fail 0，耗时 679.092 ms（T01–T31）。
- 冻结/部署/许可/NoData/边界：27 项中 26 PASS / 0 FAIL / 1 SKIP；本地 `/public/taishan/` 子路径模拟 688/688 文件 200（13,435,906 B），负例 404；远端 DEP-04 离线 SKIP。
- 浏览器重载：64/64 PASS（Chrome/159.0.8154.59）；223 请求全部 200（8,604,332 B），3D 地形 18 张（900,298 B），console/page error 0。初始计数 913/890/671，full 1214/1167/882 且热点外提示 217/197，full+唐 7/7/7 且动态提示 0/0，选中 A2429 → G057/HS09（C_hollow ±50 m 代理点），整页 reload 后 13 图层 / 913/890/671。
- 资源包：`泰山V3_D14_B端最终验收与资源交付_v1.0.zip`（顶层目录 `D14_B/`，确定性 zip：固定时间戳 2026-12-19 00:00:00、sorted、deflate 9、0644）；K01–K03 校验结果见 `docs/B_final_quality.json`（`validation.zip_verify`）与 `_d14_work/zip_verify.json`。
- 验收清单 27 项：PASS 17 / PENDING 10 / FAIL 0；问题台账 21 条：OPEN 18 / FIXED 3。

### 已修复与开放问题

- 已在 D14 修复：I34（地形瓦片与 DEM 随包冻结、默认包内相对路径，不再依赖 D10_B/ 外部目录）；I35（full 范围热点外提示改为动态计算，`dynamicOutside.*` 3 项 PASS）。
- 之前已修复并在 D14 复验：I22（宿主 `map.setStyle` 后自动重挂：reload_check `reload.*`、`view3d.*` PASS）。
- 仍开放：I16、I17、I18、I19、I20、I21、I23、I24、I25、I26、I27、I28、I29、I30、I31、I32、I33、I36（18 条 OPEN，详见 `docs/B_final_limitations.md` §7 与 `docs/B_D14_issues.csv`）。
