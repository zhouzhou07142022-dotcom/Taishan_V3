# D12_B — 空间图层复核与性能优化（成员 B）

版本 `B_D12_v1.0`（图层清单 `B_D12_layers_v1.1`，2026-12-17，契约 `1.0.0-draft`，模块 `1.1.0-d12`，分支 `dev-b-spatial`）。本目录是 D12 阶段成员 B 的完整工作包与交接包，按仓库相对路径组织；数据资产沿用 D11_B（23/23 资源 sha256 不变），D12 只改清单说明、模块显示层并补充复核/性能/接入文档与证据。

## 内容

| 路径 | 说明 |
|---|---|
| `data/spatial/layers/**` | 六图层数据资产（与 D11 完全一致：567 PNG 瓦片 + 8 GeoTIFF + 矢量/清单）；`manifest.json` 升级为 `B_D12_layers_v1.1`，新增 `zoom_behavior`（分级/半径/视点加载/底图说明）与 `d12_review` |
| `modules/spatial/layers/index.js` | 图层模块 `1.1.0-d12`：`mount` / `registerLayers` 契约 + 新增 `getContourLod` / `getHotspotRadiusScale` / `hotspotRadiusExpression`；`styledata` 自动重挂、真实 `isAttached()`、`destroy()` |
| `modules/spatial/layers/demo.html` | 独立原型（六图层卡片、图例、视点单选、Top-10 热点、HUD 显示当前分級状态） |
| `modules/spatial/layers/integration.html` | 宿主模拟接入页：`registerLayers(map, context)`、样式重载（v1/v2）、`?fault=zero-height|no-css|bad-baseurl` 故障复现与修复 |
| `modules/spatial/layers/vendor/` | MapLibre GL JS 5.24.2 及许可（离线） |
| `scripts/spatial/validate_d12_layers.py` | 独立复算校验（271 行：代表点 180 / 可视域 60 / 资源 23 / 清单 6 / 精度 2） |
| `scripts/spatial/benchmark_d12_layers.py` | 静态密度复算 + 浏览器性能基准（`--mode static|browser`，`--label/--out`） |
| `scripts/spatial/probe_d12_tile_zoom.mjs` | 缩放级瓦片请求探针（显示 z → 请求瓦片 z 映射） |
| `scripts/spatial/build_layers.py`、`validate_layers.py` | D11 构建/校验脚本原样保留（D12 未重建数据） |
| `tests/B_D12_module_check.mjs` | T01–T20 模块测试（`node --test`） |
| `tests/B_D12_cases.csv` / `tests/B_D12_results.csv` | 63 条用例设计（V14/T20/P13/I13/K3）与结果 |
| `docs/B_D12_layer_validation.csv` | 代表点/可视域/清单/精度核查记录（271 行） |
| `docs/B_D12_performance.md` | 性能与缩放分级报告（瓦片、等高线、热点、耗时、精度说明） |
| `docs/B_D12_integration.md` | 宿主接入说明、图例、D11 缺陷 A/B、三类加载失败复现与修复 |
| `docs/B_D12_issues.csv` | 问题台账 I16–I26 |
| `docs/B_D12_quality.json` | 质量报告：模块/清单哈希、验证摘要、性能摘要、接入摘要、用例统计、哈希文件清单 |
| `docs/B_D12_handover.md` | 交接回执（结论、执行状态、提交、给 C 的接入说明） |
| `evidence/` | 校验/模块测试/性能/接入的终端日志与 JSON、10 张浏览器截图 |

## 关键数字

| 项目 | 结果 |
|---|---|
| 代表点核查 | 15 点 × 12 项 = 180 行全 PASS（elev_band、elev_tile_z11–14、slope_deg/class、slope_tile_z11–14、contour_consistency） |
| 可视域复核 | 5 视点 × 12 项 = 60 行：55 PASS + 5 INFO（站点参考高程 vs DSM 差异仅记录）；S018 可见率 9.75%、G046 11.78%、S014 0.78%、S010 2.37%、S001 9.14% |
| 独立校验合计 | 271 行：266 PASS / 0 FAIL / 5 INFO；资源 23/23 |
| 数据资产 | 23/23 资源 sha256/bytes 与 D11 一致（只改 manifest 说明字段）；410 等高线 = 66 计 + 344 首；46 热点组 / 890 条 / 671 可靠高程；111 点（B 68 / C 43） |
| 缩放分级 | 等高线首曲线 `minzoom=13`（z11–z12 静态顶点 19348→4568，−76.4%）；热点半径 z11 0.5×、z12 0.65×（核心重叠对 280→140、140→93，46 组不聚合）；可视域仅活动视点加载 |
| 瓦片映射 | 显示 z11 请求 z12（每层 9 张，27 张 56031 B）；z12 请求 z13（每层 20 张，60 张 108064 B）；z13+ 复用 z14（0 新增）；tileSize 256、DPR=1 |
| 模块测试 | 20/20 PASS，fail 0（新增 T15–T20） |
| 浏览器接入 | 正常路径 0 console error / 0 page error / 0 404；D11 模块 setStyle 后 13→0 图层（陈旧 attached=true），D12 自动重挂 13 图层/10 源 |
| 用例 | 63 条：V 14、T 20、P 13、I 13、K 3，全部 PASS |
| 问题台账 | I16–I26 共 11 条：OPEN 10、FIXED 1（I22 setStyle 丢图层） |

## 运行步骤

在完整工作区布局下（本包位于 `<工作区>/D12_B`，同级有只读 `D11_B/`、`D10_B/`）：

```bash
PY="C:/Users/12592/AppData/Local/Programs/QGIS 3.44.16/apps/Python312/python.exe"

# 1) 独立复算校验（271 行，写 docs/B_D12_layer_validation.csv 与 evidence/B_D12_layer_validation.json）
"$PY" D12_B/scripts/spatial/validate_d12_layers.py

# 2) 静态性能复算（等高线密度、热点重叠、瓦片盘点）
"$PY" D12_B/scripts/spatial/benchmark_d12_layers.py --mode static

# 3) 模块测试（T01–T20）
node --test D12_B/tests/B_D12_module_check.mjs

# 4) 浏览器原型 + 宿主接入页（需先启动本地服务 http://127.0.0.1:8767；harness 在 _d12_work/browser_check/）
cd D12_B && python -m http.server 8767 --bind 127.0.0.1
# 另一终端：
node _d12_work/browser_check/perf.mjs http://127.0.0.1:8767/modules/spatial/layers/demo.html D12_B/evidence/B_D12_perf_browser.json D12_B
node _d12_work/browser_check/integration.mjs D12_B/evidence/B_D12_integration_browser.json

# 5) 生成议题/用例/质量元数据，打包并校验
"$PY" _d12_work/gen_d12_meta.py
"$PY" _d12_work/make_zip.py
"$PY" _d12_work/verify_zip.py
```

说明：`_d12_work/` 为打包工作目录（make_zip / verify_zip / gen_d12_meta 与浏览器 harness），不属于资源包；D12 没有重建数据，`build_layers.py` 为 D11 原样保留，仅作参考。
