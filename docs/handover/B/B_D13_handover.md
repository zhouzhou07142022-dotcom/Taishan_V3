# D13-B 空间联动及质量回归回执（成员 B）

**项目**：石刻千年 · 泰山印记
**阶段**：D13 空间联动及质量回归（成员 B / `dev-b-spatial`，指南 §5.5，任务编号 B01–B08）
**日期**：2026-12-18
**版本**：`B_D13_v1.0`（空间模型 `B_D13_spatial_model_v1.0`，计数快照 `B_D13_spatial_counts_v1.0`，crossfilter 模块 `1.0.0-d13`，图层模块 `1.2.0-d13`，契约 `1.0.0-draft`）
**状态**：**B 侧 D13 完成（独立复算 1690 行：1690 PASS / 0 FAIL，其中主题 fixture 10 行；模块测试 31/31；用例 130/130 PASS；浏览器检查 128/128 PASS，控制台/页面错误 0，正常路径 0 个 404）；已推送 `origin/dev-b-spatial`（交付提交 `338e645`，推送 `d42b9c6..071c465`，其后推送本回执状态补记提交）**

---

## 0 结论

在 `D13_B` 工作包中，围绕 D12 交付的六项空间专题图层（B03–B08）完成 D13 四项任务。**未改动任何 D12/D11 数据资产**：manifest 23 项资源（567 张瓦片 + 16 个数据文件）sha256 与 D12 一致（K03），D13 只新增跨模块模型/接口/验证/文档。

1. **统一筛选计数与图层更新接口（任务 1）**：新增 `modules/spatial/crossfilter/index.js`（`1.0.0-d13`，纯函数）与 `data/spatial/crossfilter/spatial_model.json`（1214 条关联记录 / 116 站点 / 46 热点组）；图层模块升至 `1.2.0-d13`，`registerLayers(map, {model, sharedState, ...})` 后宿主每次改共享状态调用 `applySharedState(next)` 即可重算计数、重写热点/可靠性图层数据、更新图例与选中详情。已与 C 的真实 `src/state/stateContract.js` + `store.js` 追踪 6 步动作与 yearRange 复合（`store_contract` 9/9 PASS）。
2. **2D/3D 切换不变性（任务 2）**：2D→3D（真实 D10_B 地形瓦片 18 张全部 200，pitch 60）→宿主 `setStyle('host-v2')` 重载→切回 2D，计数 7/7/7、选中 A2429/G057/HS09、经纬度、可靠性（C_hollow 空心圆 · ±50 m · 代理点）、热点计数（0/静态 35）与图层数据 46/111 全部不变；4 组 canonical `view_mode_invariance` 全部 `all_equal=true`；移动端 S001 3D 前后同样不变。3D 俯视投影点 `queryRenderedFeatures` 命中为空属预期，判据为状态/DOM/图层数据/光晕滤镜（`siteScreen.inView=true`、`halo filter == ['==',['get','site_id'],'G057']`）。
3. **复合筛选与“展示全集 vs 可靠高程子集”（任务 3）**：22 组筛选用例（F01–F22：分期/年段/检索/区域/字体/类别/内容/coord_grade/高程区间/三范围、主题）计数与独立 Python 复算逐项一致；`docs/B_D13_spatial_counts.json` 与 `tests/B_D13_crossfilter.csv` 为权威快照。三范围基线 **central 913/890/671**、**full 1214/1167/882**、**extant_candidates 859/838/632**（命中/展示/可靠高程）；未可靠高程记录 219/285/206 条只计入展示、绝不混入可靠高程统计（F16–F18 高程区间只筛可靠高程子集：`excluded_no_reliable_elevation=219`）；未审主题标签 approved=0、pending=612 不当已审展示，生产 themes 非空筛选结果恒为 0（I27）。
4. **手机端地形加载与 2D 降级（任务 4）**：新增 `evaluateTerrainCapability(env)`（`1.0.0-d13`）与降级横幅/强制 2D 逻辑。390×456 模拟下：正常档能力 ok、3D 12 张地形瓦片（z11–z14）全部 200，软渲染 `terrainLoadMs=4351` 复评为 caution（可继续 3D）；低配档（deviceMemory=1）fallback + `force2d=true` + 明确降级横幅（「切换到 2D 地图」/「知道了」），3D 被拦截且不请求地形瓦片；caution 档（deviceMemory=2）可「继续使用 3D」。三类故障（容器无高度、漏引 CSS、baseUrl 指错）在 D13 模型下回归仍按 D12 方式复现并可修复。

问题台账 I16–I36 共 21 条：OPEN 20、FIXED 1（I22）；无阻断交接的问题。

---

## 1 实际环境与输入

| 项目 | 实际值 | 用途 |
|---|---|---|
| 操作系统 | Windows 11（10.0.26300） | — |
| Git | 2.52.0.windows.1 | 本地提交 `dev-b-spatial`；推送待用户确认 |
| Node | v24.18.0 | 模块测试（`node --test`，T01–T31）与计数快照生成 |
| QGIS Python | 3.12.16（标准库 csv/json/hashlib；无第三方依赖） | 独立复算校验（不导入构建脚本与 JS 模块） |
| 浏览器 | Chrome headless 159.0.8154.59（puppeteer-core 23.11.1，SwiftShader 软件渲染） | 桌面 1000×900 与移动 390×456 接入验证、19 张截图 |
| 前端依赖 | MapLibre GL JS 5.24.2（vendor 离线） | 模块与原型 |
| 仓库基点 | `Taishan_V3_D13_test`（`dev-b-spatial`，承接 D12 文档补记 `d42b9c6`） | D13 仓库副本 |

输入（只读）：D13_B 内 D12 六图层数据资产（manifest 23 项、瓦片 567 张、矢量 3 个）、C 真实共享状态 `Taishan_V3_D13_test/src/state/stateContract.js` 与 `src/state/store.js`、D10_B 3D 地形瓦片 `D10_B/assets/terrain/web_terrain_rgb/{z}/{x}/{y}.png`（z11–z14，供 3D 实测）；**未修改**任何输入文件与 C 的 store。

---

## 2 指南执行状态（D13，§5.5）

| 指南任务 | 执行情况 | 产物 / 证据 |
|---|---|---|
| 1. 与 C 统一筛选后的景点数量计算及地图图层更新接口 | 完成。crossfilter 纯函数（`computeSpatialCounts` / `buildFilteredLayerData` / `deriveSelection` / `filterSpatialRecords` / `getFilterOptions` / `validateSpatialModel` / `loadSpatialModel`）+ 图层模块 `applySharedState` / `getSpatialCounts` / `getSelectionDetail` / `getSpatialState` / `getActiveData`；兼容 C 的 stateContract（无 yearRange/selectedHotspotId，filters 8 维）并做 6 步动作追踪 | `modules/spatial/crossfilter/index.js`；`modules/spatial/layers/index.js`；`docs/B_D13_integration.md` §1–§2；模块 T21–T26、T31；浏览器 `store.*` 9 项 |
| 2. 测试 2D/3D 切换后选中景点、经纬度、聚合数量与定位可靠性表达 | 完成。桌面与移动端 2D→3D→setStyle 重载→2D 全流程核对；4 组 canonical 不变性；3D 下选中站点投影在视口内、光晕滤镜指向派生 site_id、111 点保留 | `docs/B_D13_spatial_counts.json`（`view_mode_invariance`、SEL01–SEL13）；`docs/B_D13_integration.md` §3；浏览器 `view3d.*` 12 项、`view2d.*` 5 项、`mobile.normal.3d.*`；模块 T27/T28/T31 |
| 3. 验证年代、文化主题、区域等复合筛选的空间结果，校核高程分析子集与地图展示全集的区别 | 完成。`spatial_model.json` 1214/116/46；三范围基线、F01–F22、过滤选项、`display_vs_reliable`、sites_breakdown、可靠性点 111 逐项；独立 Python 复算 1690 行全 PASS；生产主题 approved=0（fixture 验证 OR/AND） | `docs/B_D13_spatial_counts.json`；`tests/B_D13_crossfilter.csv`（1690 行）；`evidence/B_D13_crossfilter.json`；`scripts/spatial/validate_d13_crossfilter.py`；`docs/B_D13_integration.md` §4；浏览器 `filter.*` 25 项、`scope.*` 5 项 |
| 4. 协助测试手机端地形加载，设备性能不足时给出明确 2D 降级提示 | 完成。`evaluateTerrainCapability` 规则（webgl/deviceMemory/hardwareConcurrency/saveData/terrainLoadMs/fps）+ 降级横幅 + 强制 2D + 3D 拦截；移动 390×456 正常/低配/caution 三档实测；集成页 `?env=lowmem` 等可复现；C 真实主网页联调待做（I28） | `modules/spatial/layers/index.js`；`modules/spatial/layers/integration.html`；`docs/B_D13_integration.md` §5；浏览器 `mobile.*` 24 项；模块 T29/T30 |

当日专属交付文件核对：

| 指南要求路径 | 状态 | 字节 | SHA-256 |
|---|---|---:|---|
| `tests/B_D13_crossfilter.csv` | 已交付（1690 行 + 表头） | 791650 | `02e423e1698269a96c6c2f14a4baab4ba0f5da3066c1f00c56cfa04306d929a3` |
| `docs/B_D13_integration.md` | 已交付 | 43627 | `80332c885b58e49ded92e08688e9e89e547361f3d27036fc16196ac97ae5291a` |
| `docs/B_D13_spatial_counts.json` | 已交付（`B_D13_spatial_counts_v1.0`） | 361649 | `f94fb3fa5a3861e187e8a348f5f64358a4ca55f9b8e39c8d543835fec1f6247f` |
| `docs/B_D13_quality.json` | 已交付 | 50578 | `0ca02105f80af39ee35619fafa97579127e7fc65c9a75aa83f55f9e0e267367d` |
| `tests/B_D13_cases.csv` | 已交付（130 条用例） | 56469 | `f73914ffeeccbd6e48b802e3221a17887de62b48b9a875159f9e20aea3d11e3a` |
| `tests/B_D13_results.csv` | 已交付（130 条全部 PASS） | 59993 | `d6a1837a62c8de31a91440b544965802344b575d9a4eeb28f5dcd2bab0f69478` |
| `docs/B_D13_issues.csv` / `docs/B_D13_handover.md` | 已交付 | — | 见 `docs/B_D13_quality.json` 与各文件 |
| `data/spatial/crossfilter/spatial_model.json` | 已交付（`B_D13_spatial_model_v1.0`） | 1485352 | `9815da7d1b45f586033a48163524af354a2ef0f25a38c26d6e6105ad369443b0` |
| `modules/spatial/crossfilter/index.js`（`1.0.0-d13`） | 已交付（新增） | 35854 | `732fc215f50097d38332c058bfa93959a55722b880a579c48b8fa8948e354445` |
| `modules/spatial/layers/index.js`（`1.2.0-d13`） | 已交付 | 73892 | `098fa64bc2df613d7191b885af6bd33b28621e3702a0f0a5b8c7f36de8d731e1` |
| `modules/spatial/layers/integration.html`（新增） | 已交付 | 76655 | `8d2b49780ffec0bfd5125dbb62a2b7c4beab6dc68dd2284f0f2171261dfa4d56` |
| 其余数据资产（瓦片/TIF/GeoJSON/清单） | 与 D12 一致（23/23） | — | manifest `resources` 与 K03 校验 |

验收门槛对照：

| 验收项 | 证据 | 结果 |
|---|---|---|
| 所有抽查计数与真实关联表一致 | `tests/B_D13_crossfilter.csv` 1690 行（inputs 15、model_records 34、model_sites 19、model_hotspots 11、model_summary 13、canonical_scope 27、scope_baseline 54、filter_case 462、canonical_filter 110、selection 91、reliability_point 444、site_breakdown 168、unlocated_site 5 等），独立 Python 复算不导入构建/模块脚本 | 1690 PASS / 0 FAIL |
| 不得因视角切换改变数据 | canonical `view_mode_invariance` 4 组 `all_equal=true`；浏览器 `view3d.*` / `view2d.*` / `mobile.normal.3d.*` 前后计数、选择、图层数据一致；单测 T27/T28/T31 | PASS |
| 未可靠高程记录不得混入可靠高程统计 | `display_vs_reliable` 三范围（展示 ≠ 可靠）；F05（展示 1 / 可靠 0）、F16–F18（`excluded_no_reliable_elevation=219`）；`isReliableElevationRecord` 单测；canonical_reliability 1 行 + display_vs_reliable 6 行 + canonical_display_vs_reliable 17 行 | PASS |
| 未审主题标签不得当已审展示 | 生产 approved=0 / pending=612；`theme_production` 5 行（themes 非空结果 0）；`theme_fixture` 10 行仅内存 fixture 验证并注明 | PASS |
| 模块回归 | `node --test` T01–T31 | 31/31 PASS（347.024 ms） |

---

## 3 关键数字

### 3.1 空间模型（`spatial_model.json`，1,485,352 bytes）

| 指标 | 数值 |
|---|---|
| 关联记录 / 站点 / 热点组 | 1214 / 116 / 46 |
| 分期已映射 / 未映射 | 913 / 301（未映射回退 dynasty） |
| 主题已审标签 / 候选 pending | 0 / 612（`themes` 生产筛选恒为 0） |
| 有 hotspot_id 的记录 / 无站点记录 | 954 / 12 |
| 有 stone_map_eligible 但无坐标 | 0 |
| 可靠高程（字段 true / 派生 true / mismatch） | 882 / 882 / 0 |
| 模型校验 `validateSpatialModel` | ok=true（records 1214、sites 116、hotspots 46、themeApproved 0、themePending 612） |

### 3.2 三范围基线（无筛选）

| 范围 | 命中 | 展示 | 可靠高程 | 未可靠高程 | 非展示排除 | 站点 | 热点活跃/总 | 热点内展示 | 分级（5→1） | 可靠性点 B/C（未落图 5） | 热点外展示/可靠 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|---|
| central | 913 | 890 | 671 | 219 | 23 | 63 | 46/46 | 890 | 4/5/6/6/25 | 68/43 | 0/0 |
| full | 1214 | 1167 | 882 | 285 | 47 | 103 | 46/46 | 950 | 4/5/8/5/24 | 68/43 | 217/197 |
| extant_candidates | 859 | 838 | 632 | 206 | 21 | 62 | 45/46 | 838 | 4/4/6/6/25 | 68/43 | 0/0 |

> 分级为热点展示分级（同参照坐标合并组的展示分级，不代表碑刻实际间距）。

### 3.3 筛选用例 F01–F22（命中/展示/可靠；详见 `docs/B_D13_spatial_counts.json` 与 `tests/B_D13_crossfilter.csv`）

| 用例 | 输入（scope=central，另注者除外） | 命中/展示/可靠 | 热点活跃/46 | 热点内展示 | 备注 |
|---|---|---|---:|---:|---|
| F01 | periods=[唐] | 7/7/7 | 4 | 7 | 可靠性点 4（B4/C0） |
| F02 | periods=[清] | 301/296/216 | 29 | 296 | 可靠性点 38（B28/C10） |
| F03 | periods=[唐,宋] | 27/26/23 | 9 | 26 | 同维 OR |
| F04 | search=岱庙 | 2/2/2 | 2 | 2 | 规范检索 |
| F05 | search="  TSGW_322517_A2429 " | 1/1/**0** | 1 | 1 | 展示 1 但可靠 0（C 级点） |
| F06 | yearRange=[618,907] | 6/6/6 | 3 | 6 | 仅已映射分期记录（I33） |
| F07 | yearRange=[1900,2000] | 254/250/179 | 33 | 250 | — |
| F08 | regions=[岱顶及南天门] | 186/182/172 | 14 | 182 | — |
| F09 | 岱顶及南天门 + 清 | 45/44/43 | 7 | 44 | 跨维 AND |
| F10 | 岱庙 + [明,清] + [碑碣] | 108/108/46 | 4 | 108 | 检索+分期+类别 |
| F11 | 摩崖题刻 + 楷书 | 280/268/234 | 32 | 268 | 类别+字体 |
| F12 | 内容=诗文 | 121/119/57 | 22 | 119 | — |
| F13 | coordGrades=[C] | 891/890/671 | 46 | 890 | 记录级口径（I30）；排除 1 条 |
| F14 | coordGrades=[D] | 22/0/0 | 0 | 0 | 22 条均非展示 |
| F15 | 清 + coordGrades=[C] + 建修 | 32/32/26 | 13 | 32 | — |
| F16 | elevationRange=[200,400] | 93/93/93 | 11 | 93 | 高程子集：excluded 219 / 578 |
| F17 | elevationRange=[1500,2000] | 120/120/120 | 5 | 120 | excluded 219 / 551 |
| F18 | elevationRange=[0,5000] | 671/671/671 | 42 | 671 | 全部可靠高程 671；excluded 219 / 0 |
| F19 | scope=full，periods=[唐] | 7/7/7 | 4 | 7 | 三范围同结果 |
| F20 | scope=extant_candidates，periods=[唐] | 7/7/7 | 4 | 7 | 同上 |
| F21 | scope=full，periods=[唐] + 岱顶及南天门 | 1/1/1 | 1 | 1 | — |
| F22 | themes=[T01]（生产） | 0/0/0 | 0 | 0 | approved=0（I27） |

### 3.4 选中派生 SEL01–SEL13（canonical `selection_cases`）

| 用例 | 输入要点 | 结果 |
|---|---|---|
| SEL01 | A2429（source） | G057/HS09；展示 true；C_hollow 空心圆 ±50 m 代理点；热点 35（静态 35，等级 4） |
| SEL02 | A2429 + periods=[唐] | matches_filters=false，展示 false，热点 0 |
| SEL03 | SEL01 + viewMode=3d | 仅 view_mode 不同，其余与 SEL01 一致 |
| SEL04 | S001（site） | HS01 展示 true；B_solid 实心圆 ±20 m；热点 123 |
| SEL05 | S001 + 唐 | 热点 4 |
| SEL06 | S001 + 清 | 热点 50（等级 4；site_matched 8/8） |
| SEL07 | HS09 显式选中 | G057/C_hollow，热点 35 |
| SEL08 | G013（未落图站点） | 展示 false；可靠性 null；热点 null；站点匹配 0/0 |
| SEL09 | NOPE_404 | source_unknown，不抛错 |
| SEL10 | 无选择 | 空选择 valid_source=null |
| SEL11 | S001，scope=full | 热点 123 |
| SEL12 | S001，scope=extant_candidates | 热点 117 |
| SEL13 | A2429 + selectedSiteId=S001 | source 优先：A2429/G057/HS09 |

### 3.5 2D/3D 不变性与接入（浏览器 `run4`，128/128 PASS）

| 检查 | 结果 |
|---|---|
| 桌面启动 | ready=true、error=null；初始计数 913/890/671；图例条目 9/8/2/5/3/2；首屏渲染 `{计曲线 78, 首曲线 242, 热点 42, 可靠性 99}`；地图点击 `(500,450)` 命中 6 点 → 选中 G002（B_solid 优先+字典序）、HS13（22 条/等级 3） |
| 过滤 F01–F22（页面） | 22 条 `ok`，DOM 命中数与 canonical 一致，热点高亮/可靠性 with_matches 逐项核对；F01 另核 layerData hotspots=46 / reliability=111、rendered active only（热点 4） |
| 范围切换 | full 后 HUD「命中 1214 · 展示 1167 · 可靠高程 882 · 站点 103 · 热点 46/46」；full 热点外 217/197；extant_candidates 859/838/632；切换清空选择保留筛选 |
| 2D 基线（唐 + A2429） | 计数 7/7/7；选中 A2429/G057/HS09，`matches_filters=false` 但保留选中详情；DOM 经纬度「经度 117.1109933 · 纬度 36.2068066」，可靠性「C_hollow · hollow_ring · C 级 · 空心圆（近似/示意定位点）（站点坐标等级 C） · osm_adjacent · ±50 m · 代理点」，热点「HS09（烈士祠）· 当前计数 35 条（等级 4）· 可靠高程 0 · 静态基线 35 条（等级 4） · 来源 record」 |
| 3D 后（pitch 60、bearing −17、地形 `d13b-terrain` ×1.25、实测 `lastTerrainLoadMs=9150` → caution） | 计数 7/7/7、选择/经纬度/可靠性/热点/光晕滤镜/图层数据 46/111 全部不变；地形瓦片 18 张全部 200；站点投影 `(428,702)` inView（视口 1000×900） |
| 3D 下宿主 `setStyle('host-v2')` | 13 模块图层自动重挂；地形源恢复；styleReloads=1；计数 7/7/7、选择与渲染不变 |
| 切回 2D | 地形关闭、pitch 0；计数/选择/经纬度/可靠性/图层数据不变 |
| 图层回归 | 显隐开关 6/6；视点 S001↔S018 单选正确；等高线 z11.5 仅计曲线（首曲线 0、minzoom 13）→ z13.1 计+首（78/242） |
| 移动档（390×456） | 正常档：capability ok、无横幅、初始 2D、13 层、计数 913/890/671；3D 12 张地形瓦片（z11–z14）全部 200，`terrainLoadMs=4351` → caution 横幅；S001 选中详情 3D 前后不变（B_solid 实心圆 ±20 m、热点 123/可靠 32）。低配档 `?env=lowmem`（deviceMemory=1）：fallback、`force2d=true`、强制 2D、3D 被拦截（不请求地形瓦片）、横幅可见、`dismissedBy=switch-2d`。caution 档（deviceMemory=2）：caution 横幅、点「继续使用 3D」后允许 3D、计数不变 |
| 故障回归（挂 D13 模型） | 容器无高度：`[0,0]`→`[1000,900]`；漏引 CSS：`navCtrlPositioned false→true`、盒 `[0,905,1000,20]`→`[961,0,39,97]`；baseUrl 指模块目录：PNG 404 120→修复后 0、渲染恢复 |
| 控制台/页面错误 | 全流程 consoleErrors=0、pageErrors=0（`clean.desktop.console`、`clean.mobile.console` 均 PASS）；desktop 12 个 `net::ERR_ABORTED` 为视点切换回归时隐藏 S001 图层取消在途瓦片（预期，见 §6） |
| C store 契约追踪 | 6 步动作（SELECT_SOURCE A2429 → SET_FILTERS 唐 → SET_VIEW_MODE 3d → SET_SCOPE full → RESET_FILTERS → SELECT_SITE S001 + SET_FILTERS 清）与 yearRange 复合（清 301、清∧[1900,2000] 37）均一致；subscribe 通知 |

### 3.6 检查与测试汇总

| 检查 | 命令/脚本 | 结果 |
|---|---|---|
| 独立复算校验 | `python scripts/spatial/validate_d13_crossfilter.py`（在 `D13_B/` 内） | 1690 行：1690 PASS / 0 FAIL（fixture 10 行），22 类，输出 `tests/B_D13_crossfilter.csv`（791650 B）与 `evidence/B_D13_crossfilter.json`（6157 B） |
| 模块测试 | `node --test tests/B_D13_module_check.mjs` | 31/31 PASS，fail 0，347.024 ms（新增 T21–T31） |
| 浏览器原型/接入 | `_d13_work/browser_check/integration_d13.mjs` | 128/128 PASS；0 console error / 0 page error；19 张截图 |
| 资源包校验 | `_d13_work/verify_zip.py` | K01–K03 3/3 PASS（见 §8.3） |
| 用例 | `tests/B_D13_cases.csv` / `B_D13_results.csv` | 130 条（CF18/MT31/FLT22/SCP5/SEL13/VM5/LAY3/MOB9/FAL6/ST9/UI6/K3）全部 PASS |

---

## 4 模块变更（`crossfilter 1.0.0-d13` / `layers 1.2.0-d13`）

1. **新增 `modules/spatial/crossfilter/index.js`**（35,854 bytes）：纯函数、无 DOM/map 依赖。导出常量 `CROSSFILTER_ID`、`CROSSFILTER_VERSION`、`SPATIAL_MODEL_VERSION`、`DATASET_SCOPES`、`DEFAULT_SCOPE`、`FILTER_KEYS`、`EMPTY_FILTERS`、`HOTSPOT_CLASS_THRESHOLDS`、`PERIOD_ORDER`、`RELIABILITY_LABELS`；函数 `normalizeSearch`、`normalizeRange`、`normalizeFilters`、`isFilterActive`、`normalizeSpatialState`（别名 `normalizeSharedState`）、`inScope`、`isDisplayRecord`、`isReliableElevationRecord`、`hotspotClassForCount`、`recordSearchKey`、`matchesSpatialFilters`、`filterSpatialRecords`、`computeSpatialCounts`、`buildFilteredLayerData`、`deriveSelection`、`validateSpatialModel`、`loadSpatialModel`、`getFilterOptions` 与默认导出。
2. **计数口径**：展示全集 = `inScope && isDisplayRecord`；可靠高程子集 = 展示 ∧ `isReliableElevationRecord`（`reliable_elevation=true` 且 `reliable_elevation_value` 非空）；热点按展示记录中 `hotspot_id` 聚合，静态基线 `static_*` 与当前 `*` 双字段并存；`elevationRange` 只筛可靠高程记录（未可靠记录记 `excluded_no_reliable_elevation`，超出区间记 `excluded_out_of_elevation_range`）；`themes` 只匹配 `review_status=approved` 标签（pending 永不命中）。
3. **图层模块 `registerLayers(map, context)` 扩展**：接受 `context.model` / `context.sharedState`，返回对象新增 `applySharedState`、`getSpatialCounts`、`getSpatialState`、`getSelectionDetail`、`getActiveData`、`getDataSummary`；`applySharedState(next)` 当 next 含自有 `filters` 或 `datasetScope` 时整体替换，否则与现有空间状态合并（无选择字段时保留 selectionInput）；选择优先级 `selectedSourceId > selectedSiteId > selectedHotspotId`。
4. **图层写回**：热点源写筛选后要素（`stone_mapped_records`/`class` 为当前计数，`static_stone_mapped_records`/`static_class` 为 D12 基线，核心滤镜 `['>',['get','stone_mapped_records'],0]`）；可靠性源写 111 点并给每点 `filtered_zero`/`filtered_count`（B 实心半径 1.0、C 空心 0.12 × 0.25 淡化当无命中）；选中光晕滤镜 `['==',['get','site_id'],siteId]`。
5. **地形能力与降级**：导出 `evaluateTerrainCapability(env)`、`TERRAIN_CAPABILITY_VERSION='1.0.0-d13'`、`TERRAIN_2D_FALLBACK_HINT`、`TERRAIN_2D_CAUTION_HINT`；规则：webgl=false→fallback `no-webgl`；deviceMemory≤1→fallback `very-low-memory`、≤2→caution `low-memory`；hardwareConcurrency≤1→fallback `very-low-cpu`、≤2→caution `low-cpu`；saveData→caution；terrainLoadMs≥4000→caution `slow-terrain-load`；fps<24→caution `low-fps`；非 fallback 且慢加载∧低帧率→追加 fallback `degraded-terrain`。返回 `{version, level, supported, recommend2d, force2d, message, advice, reasons[], signals{webgl,deviceMemory,hardwareConcurrency,isMobile,saveData,terrainLoadMs,fps}}`。
6. **原有 D12 行为不变**：`mount` / `registerLayers` 既有字段与事件保留；`styledata` 自动重挂、`destroy()`、视点单选、等高线 LOD、热点半径缩放均通过回归（LAY01–LAY03、T15–T20）。

---

## 5 2D/3D 不变性与移动端降级提示（摘要，详见 `docs/B_D13_integration.md` §3、§5）

- **不变性判据**：视角切换只改变 `viewMode` 与相机/地形（pitch 0↔60、bearing −17、`map.setTerrain({source:'d13b-terrain', exaggeration:1.25})`）；计数、选中（source_id/site_id/hotspot_id）、经纬度（站点参照点）、可靠性符号/等级/精度/代理点、热点当前计数/静态基线/等级、图层数据要素数（46 热点 / 111 可靠性点）均不随视角变化。canonical 4 组 `view_mode_invariance` 全部 `all_equal=true`；浏览器桌面 view3d 12 + view2d 5、移动端 8 项检查全部 PASS。
- **3D 下表达**：选中站点按经纬度投影到屏幕（`(428,702)` inView）；选中光晕 filter 指向派生 `site_id`（G057）；俯视+地形起伏下用屏幕像素反查矢量点可能为空，属预期（不以屏幕命中作判据）。
- **能力评估与降级**：启动时在移动端/弱信号环境执行 `evaluateTerrainCapability`；`force2d` 时忽略 `?view=3d` 强制 2D 并显示 fallback 横幅（文案含 `TERRAIN_2D_FALLBACK_HINT`：「切换到 2D 地图」/「知道了」）；此时 `applyViewMode('3d')` 返回 `{ok:false, blocked:true, reason:'capability-fallback', viewMode:'2d'}`，不创建地形源、不请求地形瓦片、计数与选中不变。caution 时显示横幅但允许「继续使用 3D」，`dismissedBy='dismiss'` 后不再阻断。
- **实测**：移动正常档 capability ok → 3D 后 `terrainLoadMs=4351` 复评 caution（slow-terrain-load，横幅可见）；低配档 fallback 强制 2D；caution 档 deviceMemory=2 允许继续 3D。软渲染下桌面 9150 ms、移动 4351 ms 均为 SwiftShader 现象，不代表真机（I29）。

---

## 6 接入与故障记录（摘要，详见 `docs/B_D13_integration.md` §1、§6）

- **接入契约**：`loadSpatialModel` → `validateSpatialModel` → `registerLayers(map, {manifest, data, baseUrl, state, sharedState, model, dispatch, maplibregl})`；宿主唯一状态源为 `sharedState`（C 的 stateContract 形状），每次 store 变化 `applySharedState(sharedState)`；`getSpatialCounts()` / `getSelectionDetail()` / `getSpatialState()` 供 HUD/图例/浮窗；卸载 `reg.destroy()`。
- **C 真实 store 契约**：`stateContract.createInitialState()` = `{datasetScope:'central', selectedSourceId:null, selectedInscriptionId:null, selectedSiteId:null, viewMode:'2d', filters:{search,periods,scripts,objectTypes,contentTypes,regions,themes,coordGrades,elevationRange}}`（无 yearRange / selectedHotspotId，模块兼容）；`SELECT_SOURCE` 未知 source 抛错会被模块 `source_unknown` 捕获为无效选择；`SET_FILTERS` 保留选择；`SET_SCOPE` 清选择保留 filters；`SET_VIEW_MODE` 只改 viewMode；`RESET_FILTERS` 回到全量 1214/1167/882。
- **三类故障（D13 模型下回归，`?fault=zero-height|no-css|bad-baseurl`）**：容器无高度 `mapSize [0,0]`（仍注册 13 层、无报错）→ 非零尺寸 + `map.resize()` 恢复 `[1000,900]`、渲染 78/242/42/99；漏引 CSS 导航容器 `position:static` 盒 `[0,905,1000,20]` → 补 `<link>` 后 `absolute` 盒 `[961,0,39,97]`；`baseUrl` 指向 `modules/spatial/layers/` 时 120 张 PNG 404 → 改为包根 `http://127.0.0.1:8767/D13_B/` 后 404=0、计数 913/890/671、渲染恢复。
- **预期现象**：desktop 12 个 `net::ERR_ABORTED` 是视点切换回归中隐藏 S001 图层时 MapLibre 取消在途瓦片（无 404、无控制台错误）；3D 俯视下矢量点屏幕反查为空属预期（见 §5）；`selectSite` 后 `getSelections().hotspotId` 仍沿用 D12 语义（`state.selectedHotspotId`），`getSelectionDetail()` 已正确派生热点（SEL04/SEL06）。
- **给 C 的要点**：使用 `D13_B` 包内 `crossfilter/index.js`（1.0.0-d13）与 `layers/index.js`（≥1.2.0-d13）；`baseUrl` 指向含 `data/` 的包根并以 `/` 结尾；页面引入 `maplibre-gl.css`；容器非零高度；`sharedState` 直接传 C 的 state 对象（模块读 `filters`/`datasetScope`/`viewMode`/选择字段，不改写宿主持有对象）；地形瓦片路径默认 `D10_B/assets/terrain/web_terrain_rgb/{z}/{x}/{y}.png`，可用 `?terrainBase=` 或 `registerLayers` 的选项覆盖；图例/文案保持“坐标为站点参照点”“30 m DSM 径向视线模型，不含植被建筑遮挡”“热点为相同参照坐标合并的关联集中度、等级为展示分级”“z11–z12 仅 100 m 计曲线”“未审主题不展示”。

---

## 7 问题台账

`docs/B_D13_issues.csv` 共 21 条（列：`issue_id,severity,phase,area,summary,evidence,impact,owner,status,next_action,due`）：

| ID | 级别 | 主题 | 状态 | 说明 |
|---|---|---|---|---|
| I16 | LOW | 热点聚合口径 | OPEN | 同参照坐标合并 46 组；D13 热点要素保留静态基线与当前计数，不聚合（承接 D12） |
| I17 | MEDIUM | 定位可靠性 | OPEN | 111 站点参照点（B 68/C 43）；5 未落图站、22 条未落图中路记录仅 CSV；待坐标回填 |
| I18 | LOW | 可视域限制 | OPEN | 30 m DSM 径向视线模型，不含植被/建筑遮挡；D13 视点切换回归通过 |
| I19 | LOW | 地形派生 | OPEN | 高程/坡度/等高线由 30 m DEM 派生；D13 未改动 |
| I20 | LOW | 资源入库 | OPEN | 资源包 + 校验和交付，仓库不含 PNG/TIF/截图 |
| I21 | LOW | 接口契约 | OPEN | D13 提供 crossfilter 1.0.0-d13 + layers 1.2.0-d13；C 主网页待接入 |
| I22 | MEDIUM | 宿主 setStyle 丢图层 | **FIXED** | D12 修复（自动重挂 + 真实 `isAttached` + `destroy`）；D13 3D 下 setStyle 回归通过（VM04、T28） |
| I23 | LOW | 宿主接入失败 | OPEN | 三类失败 D13 回归并记录；C 真实主网页 E2E 待做 |
| I24 | LOW | 显示分级 | OPEN | z11–z12 首曲线隐藏、热点半径 0.5×/0.65×；数据未变 |
| I25 | LOW | 性能证据 | OPEN | 软渲染耗时方差大，无 GPU/真实网络数字 |
| I26 | LOW | 瓦片显示 | OPEN | 256 瓦片显示 z 请求 z+1（上限 14），DPR=1 2× 放大 |
| I27 | MEDIUM | 文化主题 themes | OPEN | 生产 approved=0 / pending=612，themes 非空筛选恒为 0；仅内存 fixture 验证 OR/AND（T01/P02） |
| I28 | LOW | 宿主集成 integration | OPEN | 浏览器验证在 integration.html 模拟页完成；C 真实主网页 E2E 待 C 接入后补记 |
| I29 | LOW | 移动端地形 terrain | OPEN | 设备模拟 + SwiftShader（4351–9150 ms 触发 caution），非真机 GPU/网络/帧率 |
| I30 | LOW | 计数口径 coord_grade_vs_reliability | OPEN | 记录级 coord_grade（C/D）与站点级可靠性符号（B_solid/C_hollow）是两套维度，已分开标注 |
| I31 | LOW | 热点计数 hotspots | OPEN | 要素内静态基线 `static_*` 与当前 `stone_mapped_records`/`class` 并存，前端取当前计数 |
| I32 | LOW | 热点覆盖 hotspots_display | OPEN | full 217 条展示 / 197 条可靠无 hotspot_id（热点外）；sites_breakdown 覆盖全部 1167 展示 |
| I33 | LOW | 年段/分期语义 yearRange_periods | OPEN | periods 映射 913/未映射 301 回退 dynasty；yearRange 仅已映射（唐 7 vs [618,907] 6） |
| I34 | LOW | 地形资源 terrain_tiles | OPEN | 3D 地形瓦片依赖 D10_B/assets/terrain（D13_B 不含），可用 terrainBase 覆盖 |
| I35 | LOW | 页面说明 integration_page | OPEN | integration.html full 热点外 217/197 提示为固定文案，D14 前改为动态计算 |
| I36 | LOW | 验证稳定性 browser_check | OPEN | run3 瞬时 1 条 pageerror，run4 未复现（最终证据 0/0） |

---

## 8 交付物与打包校验

### 8.1 工作包文件（`D13_B/`，按仓库相对路径）

- 数据：`data/spatial/crossfilter/spatial_model.json`（新增）；`data/spatial/layers/**` 与 `data/spatial/viewshed_parameters.csv`（与 D12 一致）。
- 模块：`modules/spatial/crossfilter/index.js`（新增）；`modules/spatial/layers/index.js`、`demo.html`、`integration.html`、`vendor/`。
- 脚本：`scripts/spatial/build_d13_model.py`、`gen_d13_spatial_counts.mjs`、`validate_d13_crossfilter.py`（另保留 D12 的 `validate_d12_layers.py`、`benchmark_d12_layers.py`、`probe_d12_tile_zoom.mjs`、`build_layers.py`、`validate_layers.py` 供查阅）。
- 测试：`tests/B_D13_module_check.mjs`、`B_D13_crossfilter.csv`、`B_D13_cases.csv`、`B_D13_results.csv`。
- 文档：`docs/B_D13_spatial_counts.json`、`B_D13_integration.md`、`B_D13_issues.csv`、`B_D13_quality.json`、`B_D13_handover.md`、`README.md`。
- 证据：`evidence/B_D13_crossfilter.json` 及终端日志、`B_D13_module_test_terminal.txt`、`B_D13_integration_browser.json` / `_terminal.txt`、`screenshots/B_D13_01…19_*.png`（19 张）。

### 8.2 资源包

- 文件：`泰山V3_D13_B端空间联动与质量回归_v1.0.zip`（工作区根目录，顶层目录 `D13_B/`，含本包全部文件；确定性时间戳 2026-12-18、sorted、deflate 9、权限 0644）。
- 校验和：`泰山V3_D13_B端空间联动与质量回归_v1.0.zip.sha256`（`sha256sum` 格式 `<hash> *<name>`，与 zip 同目录；最终 SHA-256 见 `_d13_work/zip_verify.json` 与交付汇报）。
- 校验：`sha256sum -c "泰山V3_D13_B端空间联动与质量回归_v1.0.zip.sha256"`。
- 仓库 Git 提交**不包含** `data/spatial/layers/**/*.png`、`*.tif` 与 `evidence/screenshots/*.png`（沿用 I20 方式）；C 拿到资源包按 `docs/B_D13_integration.md` 与第 10 节放置。

### 8.3 资源包校验 K01–K03

`_d13_work/verify_zip.py` 解压后逐文件复算：zip 条目与工作包文件集合一致（`zip_equals_folder=true`）、旁文件 sha256 一致、`testzip` 通过、解压逐文件哈希差异 0；manifest 23 项资源与 567 张瓦片（7 套瓦片包摘要一致）、quality `hashed_files` 47 项与 `outputs` 16 项全部一致、错误 0。核对结果写入 `_d13_work/zip_verify.json`，并在 `tests/B_D13_results.csv` K01–K03 记录为 PASS。

---

## 9 提交与推送

- 分支：`dev-b-spatial`（承接 D12 文档补记 `d42b9c6`）；仓库副本 `Taishan_V3_D13_test`；作者沿用 `zhouzhou07142022-dotcom <zhouzhou07142022@gmail.com>`（仅仓库本地配置），`core.autocrlf=false`。
- **交付提交**：`338e645c2877dc4b26ab762a9e1b2491ba6673df`（简写 `338e645`）— `D13-B: spatial crossfilter, 2D/3D invariance, mobile terrain fallback and evidence`（25 文件：2 修改 + 23 新增，+81169/−129）。
- **文档补记提交**：`D13-B: record delivery commit sha in handover`（`071c465`，仅更新本回执与 `docs/handover/B/` 副本，不改代码/数据/证据），及其后仅更新推送状态的补记提交（`D13-B: record push status in handover`，SHA 见仓库 `git log -1`）。
- **推送状态**：经用户明确确认后已执行推送（直连默认报 `Connection was reset`，改用 HTTP/1.1 重试成功，无需代理）：`d42b9c6..071c465  dev-b-spatial -> dev-b-spatial`；随后推送本回执状态补记提交，`origin/dev-b-spatial` 现指向该提交（`git log -1 origin/dev-b-spatial` 复核），并设置 upstream（`git push -u`）；`main` 未改动。推送命令：

```bash
git -C "C:/Users/12592/Desktop/泰山可视化/Taishan_V3_D13_test" -c http.version=HTTP/1.1 push origin dev-b-spatial    # 直连报 Connection was reset 时重试或加 -c http.proxy=http://127.0.0.1:7890 -c https.proxy=http://127.0.0.1:7890
```

---

## 10 给 C 的接入说明

1. 取 `泰山V3_D13_B端空间联动与质量回归_v1.0.zip` 解压，将 `D13_B/` 内文件按相对路径合并到仓库根；或检出 `dev-b-spatial` 后把资源包中 `data/spatial/layers/**` 的 PNG/TIF 放回（仓库不含二进制瓦片）。
2. 模块使用 `modules/spatial/crossfilter/index.js`（`1.0.0-d13`）与 `modules/spatial/layers/index.js`（`1.2.0-d13`）。顺序：`loadSpatialModel()` → `validateSpatialModel(model)` → `fetch(manifest)` + `validateLayersManifest` → `fetchLayersData(manifest, {baseUrl})` → `registerLayers(map, {manifest, data, baseUrl, state, sharedState, model, dispatch})`。
3. `baseUrl` 必须是包含 `data/spatial/layers/**` 的包根并**以 `/` 结尾**（如 `http://host/D13_B/`），不要指向 `modules/spatial/layers/`。
4. 宿主持有唯一共享状态（C 的 `stateContract` 形状），每次 dispatch 后调用 `registration.applySharedState(state)`；不要直接改模块内部状态。`getSpatialCounts()` 取计数、`getSelectionDetail()` 取选中详情、`getSpatialState()` 取派生状态。
5. 筛选计数口径：展示全集 `display_records` 与可靠高程子集 `reliable_elevation_records` 分开展示；`elevationRange` 只筛可靠高程记录；`themes` 仅匹配已审标签（当前生产数据无已审标签，筛选结果为 0，UI 应提示待审/不可用而非显示全部）。
6. 2D/3D 切换只调用 `SET_VIEW_MODE`/`applySharedState`，不改筛选与选择；宿主切换底图 `map.setStyle` 后模块自动重挂（≥1.2.0-d13）。
7. 移动端：页面加载时调用 `evaluateTerrainCapability(env)`（或使用模块返回的能力对象）；`force2d=true` 时隐藏/禁用 3D 入口并显示 fallback 横幅（含「切换到 2D 地图」）；`caution` 时显示横幅但允许继续 3D，3D 加载超过 4 s 或 fps<24 重新评估并提示。
8. 图例与文案：六图层图例条目数与 `manifest.layers[].legend` 一致；热点注明“相同参照坐标合并、等级为展示分级，不代表碑刻实际间距”；可靠性注明“站点参照点、C 级为近似/示意定位、未落图不入图层”；可视域注明“30 m DSM 径向视线模型，不含植被建筑遮挡，仅作地形通视示意；未分析区域不渲染”；等高线注明“z11–z12 仅 100 m 计曲线，z13 起显示 25 m 首曲线（数据未简化）”。
9. 接入自检：`map.getCanvas()` 尺寸 > 0、导航控件 `position: absolute`、资源 404 数为 0、模块图层数 13、`registration.isAttached()` 为 true、`getSpatialCounts()` 与 `docs/B_D13_spatial_counts.json` 对应范围基线一致。
10. 失败记录与修复按 `docs/B_D13_integration.md` §6 与 `docs/B_D12_integration.md` §5 归档；接入完成后回传 B 补记 I28（真实主网页 E2E）与 I23。

---

## 11 局限

- 主题标签生产数据 612 条候选全部 pending（approved=0），生产 themes 非空筛选结果恒为 0；同维 OR / 跨维 AND 仅用内存 fixture（T01/P02）验证，未写回模型（I27）。
- C 真实主网页端到端尚未联调；`integration.html` 为宿主模拟页，`store_contract` 直接使用 C 真实 `store.js` / `stateContract.js`（I28）。
- 手机端为无头 Chrome 设备模拟（390×456 + 信号注入）+ SwiftShader 软件渲染；3D 地形加载 4351–9150 ms 触发 slow-terrain-load caution，不代表真机 GPU/网络表现与帧率（I29）。
- 计数与可靠性采用站点参照坐标口径（`location_links.csv` / `sites.csv`），不是碑刻单体实测坐标；5 个未落图站点不进入地图点层（I17）。
- 记录级 `coord_grade`（C/D）与站点级定位可靠性符号（B_solid/C_hollow）是两套维度（I30）；热点要素静态基线 `static_*` 与当前计数并存（I31）。
- full 范围 217 条展示 / 197 条可靠记录无 hotspot_id（热点外），热点图层只覆盖 950 条展示；热点等级为相同参照坐标合并的关联集中度展示分级（I16、I32）。
- periods（已映射 913，未映射 301 回退 dynasty）与 yearRange（仅已映射记录）语义不同：唐 7 条 vs yearRange[618,907] 6 条（I33）。
- 3D 俯视 + 地形起伏下投影点 `queryRenderedFeatures` 命中为空属预期，选中不变性以状态/DOM/图层数据/光晕滤镜为判据（`docs/B_D13_integration.md` §3）。
- 地形瓦片依赖 `D10_B/assets/terrain/web_terrain_rgb/**`（z11–z14），D13_B 资源包不包含；可用 `?terrainBase=` 覆盖（I34）。
- `integration.html` 中 full 热点外 217/197 提示为固定文案（I35）；run3 曾出现 1 条瞬时 pageerror 于 run4 未复现（I36，最终证据 run4 为 0/0）。
- 栅格为 256 瓦片，显示 z 请求 z+1（上限 z14），DPR=1 时 2× 放大，不降采样（I26）；z11–z12 仅显示计曲线、热点圆半径 0.5×/0.65× 为显示分级取舍（I24），数据精度未变。
- DSM 为 Copernicus GLO-30（30 m，EGM2008），含植被/建筑表面，不是 DTM，也不含植被/建筑遮挡建模；可视域为径向视线模型示意（I18）。
