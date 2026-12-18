# D13_B — 空间联动及质量回归（成员 B）

版本 `B_D13_v1.0`（空间模型 `B_D13_spatial_model_v1.0`，计数快照 `B_D13_spatial_counts_v1.0`，2026-12-18，契约 `1.0.0-draft`，crossfilter 模块 `1.0.0-d13`，图层模块 `1.2.0-d13`，分支 `dev-b-spatial`）。本目录是 D13 阶段成员 B 的完整工作包与交接包，按仓库相对路径组织；六图层数据资产沿用 D12（manifest 23/23 资源 sha256 与 D12 一致），D13 新增跨模块空间模型/crossfilter 接口/集成验证页/测试与文档。

## 内容

| 路径 | 说明 |
|---|---|
| `data/spatial/crossfilter/spatial_model.json` | 新增跨模块空间模型（1214 条关联记录 / 116 站点 / 46 热点组；`B_D13_spatial_model_v1.0`，1,485,352 bytes） |
| `data/spatial/layers/**` | 六图层数据资产（与 D12 完全一致：567 PNG 瓦片 + 8 GeoTIFF + 矢量/清单） |
| `data/spatial/viewshed_parameters.csv` | 可视域参数（与 D12 一致） |
| `modules/spatial/crossfilter/index.js` | 新增 crossfilter 纯函数模块 `1.0.0-d13`：计数、筛选、派生图层数据、选中派生、过滤选项、模型加载/校验 |
| `modules/spatial/layers/index.js` | 图层模块 `1.2.0-d13`：`registerLayers(map, {model, sharedState, ...})` + `applySharedState` / `getSpatialCounts` / `getSelectionDetail` / `getSpatialState` / `getActiveData`；`evaluateTerrainCapability` 与 2D 降级提示；保留 D12 的 `styledata` 自动重挂、`destroy()`、等高线 LOD、热点半径缩放 |
| `modules/spatial/layers/demo.html` | 独立原型（与 D12 一致） |
| `modules/spatial/layers/integration.html` | 宿主模拟接入页：筛选联动（F01–F22）、范围切换、选中与浮窗、2D/3D、`?env=lowmem|caution|nowebgl|...` 移动降级、`?fault=zero-height|no-css|bad-baseurl` 故障复现与修复、宿主 setStyle 重载 |
| `modules/spatial/layers/vendor/` | MapLibre GL JS 5.24.2 及许可（离线） |
| `scripts/spatial/build_d13_model.py` | 由 A 端关联表/站点/图层构建 `spatial_model.json`（只读输入） |
| `scripts/spatial/gen_d13_spatial_counts.mjs` | 调用 crossfilter 纯函数生成 `docs/B_D13_spatial_counts.json`（不修改输入） |
| `scripts/spatial/validate_d13_crossfilter.py` | 独立 Python 复算（不导入构建/JS）：1690 行校验 + 输出 `tests/B_D13_crossfilter.csv` / `evidence/B_D13_crossfilter.json` |
| `scripts/spatial/validate_d12_layers.py`、`benchmark_d12_layers.py`、`probe_d12_tile_zoom.mjs`、`build_layers.py`、`validate_layers.py` | D11/D12 脚本原样保留供查阅（D13 未重建数据） |
| `tests/B_D13_module_check.mjs` | T01–T31 模块测试（`node --test`；T21–T31 为 D13 新增） |
| `tests/B_D13_crossfilter.csv` | 独立复算明细（1690 行 × 分类/输入/预期/实际/状态/证据） |
| `tests/B_D13_cases.csv` / `tests/B_D13_results.csv` | 130 条用例设计（CF18/MT31/FLT22/SCP5/SEL13/VM5/LAY3/MOB9/FAL6/ST9/UI6/K3）与结果（全部 PASS） |
| `docs/B_D13_spatial_counts.json` | 权威计数快照：三范围基线、F01–F22、SEL01–SEL13、view_mode_invariance、display_vs_reliable、过滤选项、主题 fixture |
| `docs/B_D13_integration.md` | 给 C 的接入契约、统一筛选计数/图层更新接口、2D/3D 不变性、复合筛选口径、手机端降级、故障回归、接入清单与局限 |
| `docs/B_D13_issues.csv` | 问题台账 I16–I36（OPEN 20 / FIXED 1） |
| `docs/B_D13_quality.json` | 质量报告：模块/模型/计数哈希、独立复算摘要、模块测试、浏览器接入摘要、问题/用例统计、47 项哈希文件清单 |
| `docs/B_D13_handover.md` | 交接回执（结论、执行状态、提交、给 C 的接入说明、局限） |
| `evidence/` | 独立复算/模块测试/接入验证的终端日志与 JSON、19 张浏览器截图（`B_D13_01…19`） |

## 关键数字

| 项目 | 结果 |
|---|---|
| 空间模型 | 1214 条关联记录 / 116 站点 / 46 热点组；分期已映射 913（未映射 301）；主题 approved=0 / pending=612；可靠高程 882（mismatch 0）；954 条有 hotspot_id |
| 三范围基线（命中/展示/可靠高程） | central 913/890/671；full 1214/1167/882；extant_candidates 859/838/632；未可靠高程 219/285/206 不混入可靠统计 |
| 热点覆盖（full） | 展示 1167 = 热点内 950 + 热点外 217（可靠 197 + 685）；46 组全部活跃；分级（5→1）4/5/8/5/24 |
| 可靠性点 | 111 = B_solid 68 + C_hollow 43；未落图站点 5（G013/G077/G086/G087/G096）；记录级 coord_grade C/D 与站点级符号分属两套维度 |
| 独立复算 | 1690 行：1690 PASS / 0 FAIL（fixture 10 行）；22 类（filter_case 462、reliability_point 444、site_breakdown 168、hotspot_baseline 138、canonical_filter 110、selection 91 等） |
| 筛选用例 | F01–F22 全部与独立复算一致（如 F01 唐 7/7/7；F02 清 301/296/216；F16 高程 [200,400] 93/93/93 且 excluded 219/578；F22 themes 生产 0/0/0） |
| 选中派生 | SEL01–SEL13 覆盖 source/site/hotspot、筛选不匹配保留详情、未落图 G013 不展示、无效 source 不抛错、范围切换（full 123 / extant 117） |
| 2D/3D 不变性 | 4 组 canonical 全部 all_equal=true；桌面 2D→3D→setStyle→2D 计数 7/7/7、选中/经纬度/可靠性/热点/图层数据 46/111 不变；移动端 3D 前后同样不变 |
| 移动端地形与降级 | 正常档 3D 12 张地形瓦片（z11–z14）全 200，软渲染 4351 ms 复评 caution；低配 `?env=lowmem` fallback + 强制 2D + 横幅（3D 被拦截、0 瓦片请求）；caution 可继续 3D |
| 模块测试 | 31/31 PASS，fail 0，347.024 ms（新增 T21–T31） |
| 浏览器接入 | 128/128 PASS；console error 0 / page error 0；19 张截图；三类故障回归通过 |
| 用例 | 130 条全部 PASS；问题台账 I16–I36 共 21 条（OPEN 20、FIXED 1） |

## 运行步骤

在完整工作区布局下（本包位于 `<工作区>/D13_B`，同级有只读 `D12_B/`、`D10_B/` 与仓库副本 `Taishan_V3_D13_test/`）：

```bash
PY="C:/Users/12592/AppData/Local/Programs/QGIS 3.44.16/apps/Python312/python.exe"

# 1) 独立复算校验（1690 行，写 tests/B_D13_crossfilter.csv 与 evidence/B_D13_crossfilter.json）
"$PY" D13_B/scripts/spatial/validate_d13_crossfilter.py

# 2) 模块测试（T01–T31）
node --test D13_B/tests/B_D13_module_check.mjs

# 3) 浏览器接入验证（需本地服务 http://127.0.0.1:8767 指向工作区根；harness 在 _d13_work/browser_check/）
python -m http.server 8767 --bind 127.0.0.1
# 另一终端：
node _d13_work/browser_check/integration_d13.mjs

# 4) 生成问题/用例/质量元数据，打包并校验
"$PY" _d13_work/gen_d13_meta.py
"$PY" _d13_work/make_zip.py
"$PY" _d13_work/verify_zip.py
```

说明：`_d13_work/` 为打包工作目录（gen_d13_meta / make_zip / verify_zip 与浏览器 harness），不属于资源包；D13 没有重建六图层数据，`build_d13_model.py` 只读 `Taishan_V3_D13_test/data/` 的关联表与 `D13_B/data/spatial/layers/` 构建空间模型，`gen_d13_spatial_counts.mjs` 与 `validate_d13_crossfilter.py` 不修改任何输入文件。
