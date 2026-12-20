# D14_B — GIS 最终验收及资源交付（成员 B）

版本 `B_D14_v1.1`（D14 RC2，2026-12-20；空间模型 `B_D13_spatial_model_v1.1`，计数快照 `B_D13_spatial_counts_v1.1`，图层清单 `B_D12_layers_v1.1`，地形清单 `B_D10_terrain_v1.0`，契约 `1.0.0-draft`，crossfilter `1.0.0-d13`，图层模块 `1.2.0-d13`，地形模块 `1.0.0-d10`，分支 `dev-b-spatial`）。本目录是 D14 阶段成员 B 的最终工作包与交付包，按仓库相对路径组织；在 D13_B 基础上并入 D10 地形资源与空间表、更新集成页与元数据，并新增最终验收/质量/局限/README/变更记录与 SHA-256 校验清单。v1.1（D14 RC2）已用 A 端人工审核版主题表（1,147 行：approved 1,047 / pending 98 / rejected 2）完整替换主题输入、重建模型与计数并重跑全部验证，完成 G013 候选坐标复核；已归档的 v1.0 未改动。

## 内容

| 路径 | 说明 |
|---|---|
| `data/spatial/**` | D10 空间表（`location_links.csv`、`sites.csv`、`sites.geojson`、`location_quality.csv`、`viewshed_parameters.csv`）、地形清单 `terrain/manifest.json`、空间模型 `crossfilter/spatial_model.json` 与输入 `crossfilter/inputs/`、六图层数据资产 `layers/**`（与 D12 一致） |
| `assets/terrain/**` | 2 个 DEM GeoTIFF + 81 张 terrain-RGB 瓦片（z11–z14，4,126,421 B） |
| `modules/spatial/**` | `crossfilter/index.js`（1.0.0-d13）、`layers/index.js`（1.2.0-d13）+ `integration.html`（D14：包内地形路径、动态热点外提示、署名卡与免责声明；v1.1：主题动态说明、已审主题筛选与可靠性图例站点参照/近似程度说明）+ `demo.html` + `vendor/` MapLibre 5.24.2、`terrain/index.js`（1.0.0-d10）+ `vendor/` |
| `scripts/spatial/**` | 14 个生成/校验脚本（D10–D14；D14 新增 `check_d14_deploy.py`、`validate_d14_final.py`） |
| `tests/**` | `B_D13_module_check.mjs`（31 项）、`B_D14_crossfilter.csv`（1,777 行）及 D11–D13 用例/校验表 |
| `docs/B_final_acceptance.csv` | 最终验收清单（B01–B08、GATE-01–12、交叉验收 7 项，共 27 行） |
| `docs/B_final_quality.json` | 最终空间质量报告（冻结版本、输出哈希、hashed_files 99、验证/验收/问题摘要、资源包校验摘要） |
| `docs/B_final_limitations.md` | 最终局限与未决问题（含可视域免责说明与交叉验收待办） |
| `docs/B_README.md` | 给 C 的校验、静态部署重新加载步骤、接入检查清单、署名与关键数字 |
| `docs/B_CHANGELOG.md` | D10–D14 版本沿革与 D14 变更 |
| `docs/B_D14_handover.md` | 交接回执（结论、指南执行状态、B01–B08、冻结版本、提交与推送） |
| `docs/B_D14_issues.csv` | 问题台账 I16–I36（D13 原台账保留未改；v1.1：I27 FIXED，I17/I31/I33 追加 RC2 证据） |
| `docs/B_D14_g013_review.md` | G013 候选坐标复核记录（EIA 表 2.2-11 第 9 项、几何与 DEM 核对、不纳入 v1.1 站点层的结论） |
| `resources/B_SHA256SUMS.txt` | 全包 794 个文件的 SHA-256（不含自身） |
| `evidence/**` | D12–D14 证据 JSON/终端日志与截图（D14：crossfilter/deploy/reload/module test/theme bridge rerun/g013 verification + 36 张截图） |

## 关键数字

| 项目 | 结果 |
|---|---|
| 包规模 | 795 个文件、55,107,791 B；公开目录 data/assets/modules 688 个文件、13,435,906 B；相对 D13_B 新增 130 / 缺失 0 / 共同 665（变更 13） |
| 三范围（命中/展示/可靠） | central 913/890/671；full 1214/1167/882；extant_candidates 859/838/632 |
| 主题（D14 RC2） | approved 1,047 / 772 目录（pending 98、rejected 2 不参与）；T01 344/337/263；T01\|T05 409/401/317；全选 772/757/557；__unconfirmed__（A bridge queryView）141/133/114 |
| 热点（full） | 46 组 / 74 站点；热点内 950 + 热点外 217（可靠 197） |
| 定位可靠性 | 111 点 = B_solid 68 + C_hollow 43；未落图站点 5；未落图记录 22；G013 候选（EIA 报告表 2.2-11 第 9 项 117.119454°,36.214851°）已复核但不纳入 v1.1（18 条不补坐标） |
| 可视域（5 视点） | S018 玉皇顶 9.75%（6.2046 km²）、G046 瞻鲁台 11.78%（7.9092）、S014 南天门 0.78%（0.4833）、S010 中天门 2.37%（1.7901）、S001 岱庙 9.14%（5.4855）；仅作地形通视理论示意 |
| 地形 | Copernicus GLO-30 30 m；站点拟合 111/111 within 3 m（max 0.4 m，mean 0.046 m）；terrain-RGB 81 张 |
| 独立复算 | 1777/1777 PASS（24 类，fixture 15 行） |
| 模块测试 | 31/31 PASS，fail 0，595.037 ms |
| 部署检查 | 27 项：26 PASS / 0 FAIL / 1 SKIP（DEP-04 远端离线）；本地 /public/taishan/ 688 文件 200 |
| 重载验证 | 67/67 PASS；227 请求 200（8,771,587 B）；地形瓦片 20 张（1,018,989 B）；console/page error 0 |
| 验收与问题 | 验收 27 项（PASS 17 / PENDING 10 / FAIL 0）；问题 21 条（OPEN 17 / FIXED 4） |

## 运行步骤

完整的校验、重新加载与接入说明见 `docs/B_README.md`。常用命令（在 `D14_B` 的上一级目录或任意目录均可，脚本按自身位置定位包根）：

```bash
PY="C:/Users/12592/AppData/Local/Programs/QGIS 3.44.16/apps/Python312/python.exe"
"$PY" D14_B/scripts/spatial/validate_d14_final.py            # 独立复算 1,777 行
"$PY" D14_B/scripts/spatial/check_d14_deploy.py              # 冻结/部署/许可/NoData/边界 27 项
"$PY" D14_B/scripts/spatial/check_d14_deploy.py --base-url https://<域名>/public/taishan/   # C 上线后远端复检
node --test D14_B/tests/B_D13_module_check.mjs              # 模块测试 31 项
cd D14_B && sha256sum -c resources/B_SHA256SUMS.txt         # 包内逐文件校验
```

## 注意

- 本包不再依赖 `D10_B/`：地形瓦片与 DEM 已随包冻结在 `assets/terrain/`，`integration.html` 默认相对路径加载并支持 `?terrainBase=` 覆盖。
- 六图层数据、地形资源、D10 空间表与模块版本保持冻结（FRZ-01–05 PASS）；v1.1 仅按 A 端 RC2 已审主题表重建空间模型 `B_D13_spatial_model_v1.1` 与计数快照 `B_D13_spatial_counts_v1.1` 并重跑验证（FRZ-06 允许 13 个文件变化）；原始 Copernicus 瓦片不随包再分发。
- 公开部署的远端可达性（DEP-04）、C 主网页 E2E、真机性能、G013/未落图坐标确认（XB-02）与三方签认（XABC-01）为 PENDING/OPEN；XB-01（已审主题并入与复跑）B 端已完成，见 `docs/B_final_limitations.md` 与 `docs/B_final_acceptance.csv`。
- 可视域为理论地形通视分析，不含植被/建筑遮挡，不替代现场勘测，不构成真实观景保证。
