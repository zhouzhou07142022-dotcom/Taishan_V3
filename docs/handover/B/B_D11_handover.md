# D11-B 六项空间专题图层回执（成员 B）

**项目**：石刻千年 · 泰山印记
**阶段**：D11 六项空间专题功能（成员 B / `dev-b-spatial`，指南 §5.3 D11 / B03–B08）
**日期**：2026-12-15
**版本**：`B_D11_v1.0`（图层清单 `B_D11_layers_v1.0`，契约 `1.0.0-draft`）
**状态**：**B 侧 D11 完成（构建 19/19、独立校验 16/16、模块测试 14/14、浏览器原型 11/11 通过）；已推送 `origin/dev-b-spatial`（交付提交 `92d969e`）**

---

## 0 结论

在 `D11_B` 独立工作包中，基于 D10 交接的 `sites.csv`、`location_links.csv`、`sites.geojson` 与 30 m DEM，完成六项空间专题图层（B03–B08）、统一图层清单、宿主注册模块与独立验证：

1. **六项图层**：B03 高程分层 9 级（200–1500 m 阈值，361×433 栅格 + 81 张瓦片）；B04 坡度以 UTM50N 30 m DEM 按 Horn 3×3 计算（单位度，8 级 + 连续度栅格，有效 132171 / NoData 1774）；B05 等高线 25 m 间距、每 100 m 计曲线、简化 10 m（410 条 = 66 计 + 344 首，57 级 125–1525 m，19348 顶点）；B06 碑刻聚合与文化热点（46 组 / 63 有记录站 / 74 同坐标站点 / 890 条记录 = 890 唯一对象，843 题刻号 + 47 无号 / 671 可靠高程）；B07 可视域 5 视点预计算（半径 5000 m、眼高/目标高 1.7 m、步长 15 m、k=0.13，可见/不可见/未分析三态）；B08 定位可靠性（111 点 = B 实心 68 + C 空心 43；未落图 5 站与未落图中路记录 22 条单列 CSV）。
2. **统一清单**：`data/spatial/layers/manifest.json` 通过仓库 `resource_manifest.schema.json` 校验（0 错误），登记 6 图层（B03–B08）、23 项资源（10 `thematic_layer` + 13 `data`），含参数、图例、阈值、限制与逐资源 SHA-256。
3. **注册模块与原型**：`modules/spatial/layers/index.js` 导出 `mount(container, context)` 与 `registerLayers(map, context)` 两套接口及校验/样式/统计纯函数；`demo.html` 在 MapLibre GL JS 5.24.2（vendor）上独立验证六图层显隐、透明度、五视点切换、热点/站点点击与弹窗。
4. **验证**：构建内建检查 19/19、独立复算校验 16/16、Node 模块测试 14/14、无头 Chrome 原型 11 项全通过（控制台 0 报错、0 失败请求、0 非 200）；证据见 `evidence/`。

没有阻断交接的问题。遗留 I16–I21 为口径提示（热点为关联集中度、C 级为示意定位、可视域为 DEM 示意）与资源入库/接口约定，详见第 6 节。

---

## 1 实际环境与输入版本

### 1.1 环境

| 项目 | 实际值 | 用途 |
|---|---|---|
| 操作系统 | Windows 11（10.0.26300） | — |
| Git | 2.52.0.windows.1 | 本地提交并经用户确认后推送 `origin/dev-b-spatial` |
| Node | v24.18.0 | 模块测试（`node --test`） |
| Python（默认） | 3.8 32 位，仅标准库 | 本轮未用于计算（脚本可读文档） |
| QGIS Python | 3.12.16，GDAL 3.13.3，numpy 2.5.4，shapely 2.2.0 | 构建（`build_layers.py`）与独立校验（`validate_layers.py`） |
| 浏览器 | Chrome headless（puppeteer-core 23.11.1） | 原型证据截图，1600×1000 |
| 前端依赖 | MapLibre GL JS 5.24.2（vendor 本地文件，许可随附） | 独立原型，不依赖在线底图/glyphs |
| 仓库基点 | `Taishan_V3_D10_test` 副本（`dev-b-spatial` 既有历史） | 交接分支 |
| 仓库契约 | `docs/contracts/resource_manifest.schema.json`（6415 B，SHA-256 `f0761ffa9093c8e8b311f8775f4a7c4c98f92be1cf1b5a477fdfd5026dbe3e3d`） | manifest schema 校验依据 |

### 1.2 输入材料（只读，取自 D10_B，不作为本包再分发）

| 路径（相对 D10_B） | 字节 | SHA-256 | 说明 |
|---|---:|---|---|
| `data/spatial/sites.csv` | 29537 | `20e9674394da735f86b0460f5d0bb5596a7fb8d5161a040d6a32370ad20b9b5a` | 116 站点 / 29 列 |
| `data/spatial/location_links.csv` | 776814 | `1814bc187f60a5b33ac1cfd7e35bf66ef287e8d894bbde666a506098ca4d2723` | 1214 行 / 79 列 |
| `data/spatial/sites.geojson` | 130201 | `750d9d6866d30fa3732bb81f7ec630eaeeaa018c25ccee5f6f472575d14a5ee6` | 111 点 |
| `data/spatial/terrain/manifest.json` | 48331 | `2322ff158540e6c7b0dc01aaca3c40bb126676e7b2b7878e239e467359ddfe39` | 地形资源清单 |
| `assets/terrain/taishan_dem_30m_wgs84.tif` | 423592 | `6a943f310ad9fb9a3954d8303ef8d19c6bc730453ba292c18cc89e2b04e0fc3e` | 361×433 EPSG:4326 Float32，nodata -9999 |
| `assets/terrain/taishan_dem_30m_utm50n.tif` | 364656 | `d5666dba935b731175b3bd693ac813e3ba0b73b073aefe34b5cf38962bc6176a` | 301×445 EPSG:32650 30 m（gt [505380,30,0,4015590,0,-30]，nodata -9999） |

构建与校验均对上述 6 个文件复算字节数与 SHA-256（C01、V01），并与 manifest `inputs` 对账；原始 DEM 与 A 文化数据不随本包再分发。

---

## 2 指南执行状态（D11，§5.3）

| 指南步骤 | 执行情况 | 产物 / 证据 |
|---|---|---|
| 1. 统一高程栅格生成高程分层，记录阈值与单位 m | 完成。WGS84 30 m DEM 按固定阈值 `[200,400,600,800,1000,1200,1400,1500]` 分 9 级，`class = 1 + searchsorted(breaks, h, side='right')`；单位 m（EGM2008） | `data/spatial/layers/elevation/elevation_bands_4326.tif` + 81 瓦片；C02/C03/V04/V05 |
| 2. 米制投影算坡度（度）保留算法参数；栅格生成主辅等高线记录间隔与简化 | 完成。坡度在 EPSG:32650 30 m DEM 上按 Horn(1981) 3×3 差分（角度制），8 级；等高线 `gdal.ContourGenerate` 25 m 间距、索引字段每 100 m，shapely 在 32650 简化 10 m 后转 4326 | `slope/slope_degrees_utm50n.tif`、`slope_classes_utm50n.tif` + 81 瓦片；`contours.geojson`；C04–C08/V06–V08 |
| 3. 按正式景点关联聚合与热点统计，筛选后按唯一碑刻 ID 计数；解释热点为目录关联集中度 | 完成。过滤 `a_central_route_status=included AND stone_map_eligible=true` → 890 条；按站点参照坐标完全相同合并 46 组；`stone_mapped_records` 与 `unique_objects`（843 题刻号 + 47 无号）逐组对账 890/890/671 | `hotspots.geojson`、`hotspot_sites.csv`、`hotspot_summary.json`；C12/C13/V09 |
| 4. 选可靠观景点生成预计算可视域，记录视角高度/目标高度/半径/地形源/算法；区分不可见与未分析 | 完成。5 视点 S018 玉皇顶 / G046 瞻鲁台 / S014 南天门 / S010 中天门 / S001 岱庙；半径 5000 m、观察者 1.7 m、目标 1.7 m、步长 15 m、双线性、k=0.13、R=6371000 m、30 m UTM 栅格；1 可见 / 0 不可见 / 255 未分析（距离>5000 m 或 DEM nodata），未分析瓦片透明不渲染 | `data/spatial/viewshed_parameters.csv`（35 列）、`viewshed/<vp>/`（5×81 瓦片）、`viewshed_<vp>_utm50n.tif`；C09–C11/V11–V13 |
| 5. 定义定位可靠性符号、图例及缺失规则；图层注册接口交 C 并独立测试 | 完成。B 级实心圆（#2dd4bf，描边 #0f766e，r5，描边 1.5）/ C 级空心圆（#fbbf24，填充透明度 0.12，r5，描边 2）；未落图 5 站与未落图中路记录 22 条单列 CSV，空坐标不填 0；`mount` / `registerLayers` 接口 + demo + 14 项模块测试 + 浏览器实测 | `location_reliability.geojson` 及 2 个清单 CSV；`modules/spatial/layers/index.js`、`demo.html`；C14/V10/T01–T14/P01–P11 |

当日专属交付文件核对：

| 指南要求路径 | 状态 | 字节 | SHA-256 |
|---|---|---:|---|
| `data/spatial/layers/manifest.json` | 已交付 | 288707 | `2e346ea9daf2f86dcc119c520bf153294cc6134179a17d998ef01a897bb68a06` |
| `data/spatial/layers/elevation/` | 已交付（81 PNG + 1 TIF） | — | 见 manifest `resources` |
| `data/spatial/layers/slope/` | 已交付（81 PNG + 2 TIF） | — | 见 manifest `resources` |
| `data/spatial/layers/contours.geojson` | 已交付 | 506239 | `ed4ab0232ef28638142c25eade62e5846f7efbe3cbcec7f1a9bfd893d61a442c` |
| `data/spatial/layers/viewshed/` | 已交付（5×81 PNG + 5 TIF） | — | 见 manifest `resources` |
| `data/spatial/viewshed_parameters.csv` | 已交付 | 3407 | `e73a3e610d40e214b35e293a36a730e68fe7bd900862b1c09b31d7c8e073e6ff` |
| `modules/spatial/layers/index.js` | 已交付 | 52543 | `8e9993916b8fa19ce2b0488cd74894630214e57ae6cb0fb3745f10cb8961e870` |
| `scripts/spatial/build_layers.py` | 已交付 | 126394 | `e112aed2bf7598df121dfc62cd46bbd22305b8d2ab06787a85a952423d2eca3d` |
| `tests/B_D11_cases.csv` | 已交付 | — | 63 条用例设计（C/V/T/P/K） |

验收门槛对照：

| 验收项 | 结论 | 依据 |
|---|---|---|
| 六项图层可独立加载 | 通过 | manifest 每图层独立 `resource_ids` 与参数/图例；模块可按图层单独显隐；demo 逐图层切换与浏览器实测 P02–P09 |
| 坡度单位、等高线间隔、可视域参数明确 | 通过 | slope `units=degree` + Horn 公式 + 30 m；contours `interval_m=25 / index_interval_m=100 / simplify_tolerance_m=10`；viewshed CSV 35 列 + manifest 图层参数（V11/V15） |
| 无 NoData 伪值 | 通过 | 栅格仅类值/255 或 -9999；瓦片 alpha=0 处 RGB=0（坏像素 0）；未分析=255 与不可见=0 分离；空坐标不填 0（C18/V14） |
| 热点统计与主表对账 | 通过 | 890 记录 = links 890 = sites.csv 合计 890；唯一对象 890 = 843 + 47；可靠高程 671 = links 671 = sites.csv 671；46 组 / 63 有记录站 / 74 同坐标站（C13/V09/T10） |
| 定位可靠性符号/图例/缺失规则定义并注册接口给 C、独立测试 | 通过 | manifest `reliability` 与图层 legend；`mount`/`registerLayers`；T01–T14、P01–P11、K01–K03 |

---

## 3 六项图层口径与参数

### 3.1 通用约定

- 研究区 `[117.06, 36.165, 117.16, 36.285]`（west/south/east/north），所有 GeoJSON 坐标为 EPSG:4326 `[longitude, latitude]` 6 位小数。
- 高程基准 EGM2008（沿用 D10 DEM）；计算投影为 EPSG:32650（UTM 50N，30 m）。
- 瓦片方案：XYZ / Web Mercator（EPSG:3857），256×256 RGBA PNG（filter 0），z11–z14，每套 81 张（z11 4 / z12 9 / z13 20 / z14 48）；7 套瓦片（elevation、slope、viewshed×5）= 567 张、578396 B；重采样：elevation/slope 用 mode，viewshed 用 near；`alpha=0` 为 NoData 且 RGB=(0,0,0)。
- manifest：`layer_order` = elevation, slope, contours, hotspots, viewshed, location_reliability；`default_layer_state` 六图层均 false、`viewshed_viewpoint=S018`；底图 `mode=none, background_color=#0e1621`（底图由宿主提供）；`basemap`/`attribution`/`license` 明确标注 Copernicus GLO-30 许可与 OSM ODbL。
- 资源根目录 `data/spatial/layers/` 共 583 文件（567 PNG + 8 TIF + 3 CSV + 3 GeoJSON + 2 JSON），合计 1999705 B；其中 manifest 288707 B。

### 3.2 B03 高程分层着色（`elevation`）

- 阈值（m）：`[200, 400, 600, 800, 1000, 1200, 1400, 1500]`，9 级；阈值单位 m，左开右闭（`<200` 为 1 级，`>=1500` 为 9 级）。
- 配色：`#3d8f63, #5aa86a, #86bf74, #b7d67f, #e6e08a, #f2c66d, #e39a55, #c56d48, #a64b3c`。
- 分级像元计数：`1:57519, 2:25971, 3:19120, 4:21318, 5:18618, 6:8905, 7:3795, 8:962, 9:105`，有效 156313；源 DEM 有效高程 121.759–1531.931 m；NoData 存 255。
- 产物：`elevation/elevation_bands_4326.tif`（361×433 Byte）+ `elevation/{z}/{x}/{y}.png`（81）。
- 校验：C02/C03、V04（逐像元复算）+ V05（12 张瓦片 GDAL 重采样逐像元比对）。

### 3.3 B04 地形坡度可视化（`slope`）

- 算法：Horn (1981) 3×3 有限差分，在 UTM50N 30 m DEM 上：
  `dzdx = ((NE+2E+SE)-(NW+2W+SW))/(8*30)`，`dzdy = ((SW+2S+SE)-(NW+2N+NE))/(8*30)`，`slope = degrees(atan(sqrt(dzdx²+dzdy²)))`；8 邻域全部有效才计算，否则 NoData。
- 单位：度（`units=degree`）。统计：min 0、max 57.8995、mean 16.4755、median 15.2984、p90 35.0895、p99 44.1924；有效 132171、NoData 1774（Float32 存 -9999，分级栅格与瓦片存 255）。
- 分级阈值（°）：`[5, 10, 15, 20, 25, 30, 40]`，8 级；配色 `#d9f0c7, #f3f0b6, #fbd98a, #f9b56b, #f08a57, #df5f4c, #b43a52, #6d2452`；计数 `1:45930, 2:11434, 3:8137, 4:10340, 5:13218, 6:15505, 7:23076, 8:4531`。
- 产物：`slope/slope_degrees_utm50n.tif`（Float32 度）、`slope/slope_classes_utm50n.tif`（Byte 1–8/255）、`slope/{z}/{x}/{y}.png`（81）。
- 校验：C04–C06、V06（numpy 独立 Horn 复算 max|diff| 0.000000°）+ V07（12 张瓦片重采样比对）。

### 3.4 B05 等高线图层（`contours`）

- 生成：`gdal.ContourGenerate(25 m, base 0, index 100 m)`，源为 UTM50N 30 m DEM；在 EPSG:32650 以 shapely `simplify(10 m, preserve_topology=False)` 简化，再转 4326 并取 6 位小数、去重相邻重复点。
- 计数：原始 435 线 / 68213 顶点 → 简化后 410 要素（计曲线 66 / 首曲线 344），57 个高程级 125–1525 m（均为 25 整倍数），19348 顶点。
- 属性：`contour_id`（C0001…）、`elevation_m`（int）、`kind`（index/intermediate）、`is_index`（bool）；样式：首曲线 `#f1d9b5` 宽 1 透明度 0.55，计曲线 `#fff3dc` 宽 2 透明度 0.95。
- 校验：C07/C08、V08（逐顶点转回 UTM 在 DEM 双线性采样，19072 顶点 max 0.092 m、mean 0.0129 m ≤ 0.5 m）。

### 3.5 B06 碑刻聚合与文化热点地图（`hotspots`）

- 过滤：`location_links.csv` 中 `a_central_route_status == 'included'` 且 `stone_map_eligible == 'true'` → 890 条记录，覆盖 63 个有记录站点。
- 聚合：站点参照坐标完全相同的站点合并为一组（`aggregation_unit=coordinate_group_exact_site_coords`）→ 46 组，组内站点合计 74 个（12 组为多站同坐标，含同坐标无记录站点）；主站规则：坐标等级 B 优先 → 石刻记录更多者 → `site_id` 升序。
- 计数：`stone_mapped_records` 890 = `unique_objects` 890 = 843 个唯一题刻号 + 47 条无题刻号；`reliable_elevation_records` 671；与 `sites.csv` 的 `linked_central_stone_mapped` 合计 890、`linked_central_reliable_elevation` 合计 671 一致。
- 等级（展示分级）：5 级 ≥60 条 `#dc2626` r18（4 组）；4 级 35–59 `#f97316` r15（5 组）；3 级 20–34 `#f59e0b` r12（6 组）；2 级 10–19 `#fbbf24` r9（6 组）；1 级 <10 `#fde68a` r6（25 组）。前五：HS01 岱庙 123、HS02 云步桥 90、HS03 普照寺 79、HS04 大观峰 61、HS05 中天门 51。热点表示**目录关联集中度**，不代表碑刻实际间距。
- 产物：`hotspots.geojson`（46 点）、`hotspot_sites.csv`（74 行 / 15 列，逐站含 `is_primary` 与关联计数）、`hotspot_summary.json`（totals / classes / top_hotspots / reconciliation）。
- 校验：C12/C13、V09（独立复算 46 组与主表对账）、T09/T10（模块内复算）。

### 3.6 B07 地形可视域分析（`viewshed`）

- 参数（写入 `viewshed_parameters.csv` 与 manifest 图层参数）：半径 5000 m；观察者高 1.7 m（眼高 = 地面 + 1.7）；目标高 1.7 m；射线步长 15 m；地球曲率 + 大气折光 k=0.13，R=6371000 m（`c=(1-0.13)/(2R)`）；地形源 `assets/terrain/taishan_dem_30m_utm50n.tif`（EPSG:32650，30 m）；双线性采样；算法为逐单元格径向 LOS。
- 视点（D10 站点参照点，非碑刻单体）：S018 玉皇顶、G046 瞻鲁台、S014 南天门、S010 中天门、S001 岱庙。

| 视点 | 名称 | 栅格地面高程 (m) | 眼高 (m) | 可见像元 | 已分析像元 | 可见占比 | 可见面积 (km²) | 不可见 | 未分析 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| S018 | 玉皇顶 | 1525.59 | 1527.29 | 6894 | 70738 | 9.75% | 6.2046 | 63844 | 63207 |
| G046 | 瞻鲁台 | 1461.06 | 1462.76 | 8788 | 74577 | 11.78% | 7.9092 | 65789 | 59368 |
| S014 | 南天门 | 1425.37 | 1427.07 | 537 | 68924 | 0.78% | 0.4833 | 68387 | 65021 |
| S010 | 中天门 | 820.22 | 821.92 | 1989 | 83763 | 2.37% | 1.7901 | 81774 | 50182 |
| S001 | 岱庙 | 153.17 | 154.87 | 6095 | 66651 | 9.14% | 5.4855 | 60556 | 67294 |

- 三态：栅格 1 可见 / 0 不可见 / 255 未分析（规则：距视点 >5000 m 或 DEM nodata；单元面积 900 m²）。瓦片调色板：可见 `#ffd166` α255、不可见 `#64748b` α150、未分析透明（α0，RGB 0，不渲染），**不可见与未分析严格区分**。
- 产物：`data/spatial/viewshed_parameters.csv`（5 行 × 35 列）、`viewshed/<vp>/viewshed_<vp>_utm50n.tif`（Byte，301×445）+ `viewshed/<vp>/{z}/{x}/{y}.png`（每视点 81 张，共 405 张 244394 B）。
- 校验：C09–C11、V11（CSV/栅格/manifest 对账）、V12（40 张瓦片重采样比对）、V13（每视点抽 40 可见 + 40 不可见单元格独立 LOS 复算 400/400 一致，60 个未分析抽样与规则一致，全域 255 规则违例 0）。

### 3.7 B08 定位可靠性可视化（`location_reliability`）

- 符号：坐标等级 B → `B_solid` 实心圆 `#2dd4bf`、描边 `#0f766e`、填充透明度 1.0、r5、描边 1.5（68 站，可靠定位点）；坐标等级 C → `C_hollow` 空心圆 `#fbbf24`、填充透明度 0.12、r5、描边 2（43 站，近似/示意定位点，含代理点）。共 111 落图点（= D10 `sites.geojson` 点）。
- 缺失规则：无坐标站点 5 个（G013 泰山烈士纪念碑、G077 西溪、G086 岱顶、G087 岱麓、G096 泰山中路）**不落图**，列入 `location_reliability_unlocated.csv`（含缺失原因与关联中路记录数）；中路未落图记录 22 条（G013 18、G044 3、G086 1）列入 `location_reliability_unmapped_records.csv`；空坐标绝不填 0；`plotted=false` 行不得进入已落图图层（模块校验强制）。
- 产物：`location_reliability.geojson`（111 点）、`location_reliability_unlocated.csv`（5 行）、`location_reliability_unmapped_records.csv`（22 行）。
- 校验：C14、V10（逐点对账、符号/色值/透明度与 legend 一致、缺失清单对账）、T08。

---

## 4 模块契约与独立原型

### 4.1 `modules/spatial/layers/index.js`（52543 B，SHA-256 `8e999391…`）

- 常量：`MODULE_ID='d11b-layers-module'`、`MODULE_VERSION='1.0.0-d11'`、`CONTRACT_VERSION='1.0.0-draft'`、`LAYER_IDS`、`TASK_CODES`（B03–B08）、`STUDY_BOUNDS`、`DEFAULT_VIEW={center:[117.105,36.234],zoom:13.0}`、`DEFAULT_OPACITY`、`LAYER_MAP_IDS`、`CONTOUR_INTERVAL_M=25`。
- 纯函数：`getLayer / getLayerResource / validateLayersManifest / getViewshedVariants / resolveLayerTemplate / buildRasterSource / getDefaultLayerState / normalizeState / buildLayersStyle / fetchLayersData / computeHotspotCounts / summarizeHotspots / summarizeReliability / validateContours / validateHotspots / validateReliability / applyLayerState / applySelectionState / joinUrl`。
- `mount(container, context)`：`context = { manifest | resources.layersManifest, data:{contours,hotspots,reliability,hotspotSummary}, baseUrl, state, dispatch, maplibregl, options }`；构造 10 个源、14 个图层（背景 + 6 类专题；等高线分首/计两层、热点/可靠性各带高亮圈层），不做 glyphs/在线底图；`load` 后准备就绪。返回 `{ map, ready, update, destroy, validation, summaries, setLayerVisibility, setOpacity, setActiveViewshed, selectHotspot, selectSite, flyToHotspot, flyToSite, getState, getSelection, getMap }`。`ready` 解析为 `{ ok, loaded, layerCount:6, resourceCount:23, layerIds, taskCodes, viewshedVariants, activeViewshed, hotspotSummary, reliabilitySummary, contourSummary, validation, style, sources, mapLayerIds }`。缺少 MapLibre / manifest / 数据或数据校验失败时不抛未捕获异常，返回 `ready -> {ok:false,error}`。
- 事件：点击热点派发 `HOTSPOT_SELECTED`（hotspotId、primarySiteId、primarySiteName、siteIds、siteCount、stoneMappedRecords、uniqueObjects、reliableElevationRecords、hotspotClass）；点击站点派发 `SITE_SELECTED`（siteId、siteName、coordGrade、reliabilityClass、coordQuality）；均带 `origin:'spatial-layers-module', module:'d11b-layers-module'`。每类要素仅绑定一个 click 处理：热点重叠取最近点，站点重叠 B 级优先再按 `site_id` 升序；等高线点击仅弹窗不派发事件。
- `registerLayers(map, context)`：面向已有 MapLibre 实例的宿主，添加除背景外的 10 源 / 13 图层，`attach / detach / isAttached / update / setLayerVisibility / setOpacity / setActiveViewshed / selectHotspot / selectSite / getState / getSelections / layerMapIds`；样式未加载时监听 `load` 自动附加；重复 attach/detach 幂等。
- 状态：`{ visible:{elevation,slope,contours,hotspots,viewshed,location_reliability}, opacity:{6}, activeViewshed:'S018', selectedHotspotId, selectedSiteId }`；`update({state})` 合并并夹取透明度 0–1；可视域一次仅显示当前视点图层。

### 4.2 `demo.html`（25211 B，SHA-256 `40475f61…`）与 vendor

- 独立原型：`./vendor/maplibre-gl.js`（1060736 B）+ `.css`（70024 B），MIT/BSD 许可随附；`BASE_URL` 与 `MANIFEST_URL` 均以 `import.meta.url` 相对定位，演示页可直接以包根为站点根打开。
- 页面内容：顶部统计（图层 6、资源 23、瓦片 567、等高线 410 条、热点 46 组/890 条、视点 5、构建校验 19/19）、六张图层卡片（开关 + 透明度滑杆 + 图例）、B07 视点单选、Top-10 热点列表、诊断面板（清单/矢量校验、等高线/热点/可靠性汇总）、事件日志与 HUD；暴露 `window.__D11_LAYERS` 供自动化读取状态。
- 图例要义：热点五级色圈与阈值；等高线首/计曲线；可视域三态（可见/不可见/未分析不渲染）；可靠性 B 实心 / C 空心 + 缺失规则说明。

### 4.3 浏览器实测（`evidence/browser_layers_check.json`，2026-12-15T11:23:06Z–11:23:37Z）

- 环境：Chrome headless（`--use-angle=swiftshader` 软件 WebGL），1600×1000；URL `http://127.0.0.1:8766/modules/spatial/layers/demo.html`；辅助脚本 `_d11_work/browser_check/run.mjs`（不随包）。
- 结果：`ready.ok=true`、6 图层 / 23 资源、DOM 6 卡片与 Top-10 列表、诊断文本完整；逐图层切换（B03→B04→B05→B06→B07→B08）均只显示对应图层且 HUD/事件正确；视点切换 S018→G046→S014→S010→S001 每次仅 1 个可视图层且单选同步；热点列表选 HS01 与地图点击均只派发一次 `HOTSPOT_SELECTED` 并弹窗；站点选择 S001 派发 `SITE_SELECTED`（B_solid）并弹窗；透明度 50% 写入 paint 0.5；网络请求 184 条非 200 为 0（elevation 25、slope 25、viewshed 每视点 25、矢量 4、其他 5），`pageErrors=0`、`failedRequests=0`、控制台 0 error（4 条软件 WebGL 性能 warning）；11 张截图见 `evidence/screenshots/`。

---

## 5 独立校验与测试结论

| 套件 | 命令 | 结果 | 证据 |
|---|---|---|---|
| 构建内建检查 C01–C19 | `"<QGIS>/apps/Python312/python.exe" scripts/spatial/build_layers.py` | **19/19 PASS**（构建 55.54 s） | `evidence/B_D11_build_layers_terminal.txt`、`docs/B_D11_quality.json.checks` |
| 独立复算校验 V01–V16 | `"<QGIS>/apps/Python312/python.exe" scripts/spatial/validate_layers.py` | **16/16 PASS**，exit 0（3.6 s） | `evidence/B_D11_layers_validation.json`、`evidence/B_D11_layers_validation_terminal.txt` |
| 模块测试 T01–T14 | `cd D11_B && node --test tests/B_D11_module_check.mjs` | **14/14 PASS**（312.6 ms） | `evidence/B_D11_module_test_terminal.txt` |
| 浏览器原型 P01–P11 | `_d11_work/browser_check/run.mjs`（工作区辅助脚本，不随包） | **11/11 PASS**，11 张截图 | `evidence/browser_layers_check.json`、`evidence/browser_layers_check_terminal.txt`、`evidence/screenshots/` |
| 资源包校验 K01–K03 | `_d11_work/verify_zip.py`（解压后逐文件 SHA-256 与工作包/清单比对） | **3/3 PASS** | 见 8.4 节、`_d11_work/zip_verify.json` |

- `validate_layers.py` 不导入 `build_layers.py`，独立重算：高程分级逐像元、瓦片调色板逐像素（567 张全扫 + 重采样抽样）、Horn 坡度逐像元、等高线顶点 DEM 贴合、热点从 `location_links.csv` 复算逐组对账、可靠性逐点对账、可视域径向 LOS 独立复算（400/400）、NoData 规则、跨图层网格一致性、文件清单与 quality 哈希自洽。
- 逐用例明细见 `tests/B_D11_results.csv`（C01–C19、V01–V16、T01–T14、P01–P11、K01–K03 共 63 条），用例设计见 `tests/B_D11_cases.csv`。
- `validate_layers.py` 读取 D10 输入的默认位置为工作区同级 `D10_B/`（可用环境变量 `D11_D10_ROOT` 指定）；在独立副本复跑时保持 `D11_B/` 与 `D10_B/` 同级即可。模块测试 T10 在找不到 `location_links.csv` 时自动跳过（资源包内不含原始主表）。

---

## 6 问题台账

完整字段见 `docs/B_D11_issues.csv`。

| 编号 | 级别 | 责任 | 问题 | 状态 | 下一步 |
|---|---|---|---|---|---|
| I16 | LOW | B/C | 热点按相同参照坐标合并（46 组），仅表示目录关联集中度，不代表碑刻实际间距；等级为展示分级 | OPEN | 浮窗与图例已注明口径；距离型热点待碑刻单体坐标 |
| I17 | MEDIUM | B/C | 111 落图点均为站点参照点，C 级 43 个为近似/示意定位；5 站与 22 条中路记录未落图，仅 CSV 清单 | OPEN | 前端保持参照点文案；待 A/C 核实坐标后重算 |
| I18 | LOW | B/C | 可视域为 30 m DSM 径向视线模型，不含植被/建筑遮挡；S014 可见率 0.78% | OPEN | 图例区分三态并注明模型限制 |
| I19 | LOW | B/C | 坡度/等高线/高程分层均由 30 m DEM 派生，仅作地形示意 | OPEN | 前端标注派生来源与示意性质 |
| I20 | LOW | C/B | 图层瓦片与 GeoTIFF（约 2.0 MB）入库/托管方式沿用 D10 I13 待 C 确认 | OPEN | 独立资源包/Release 或 LFS；仓库保留 manifest 与校验和 |
| I21 | LOW | C/B | `mount`/`registerLayers` 为草案契约；宿主需自备 MapLibre 与底图 | OPEN | D12 集成时按第 10 节接入并反馈调整 |

---

## 7 边界与限制

- 所有高程为 Copernicus GLO-30 DSM（EGM2008）派生值，含植被/建筑面积；站点坐标为 D10 参照点，不是碑刻单体实测坐标（I16/I17/I19）。
- 热点为目录关联集中度（相同参照坐标合并），不是核密度或碑刻实际间距；同坐标无记录站点随组展示但不计数（I16）。
- 可视域为 30 m DEM 径向视线（15 m 步长、双线性、k=0.13），不含植被/建筑遮挡；未分析（255/透明）不等于不可见（0）；视点为站点参照点（I18）。
- 等高线经 10 m 简化（410 条），研究区边界顶点允许 ±0.001° 容差（实测 lon 117.0598–117.1601、lat 36.1654–36.2853）；坡度边界 8 邻域规则产生 1774 个 NoData 像元（I19）。
- 底图由宿主提供（manifest `basemap.mode=none`），模块离线可用、不依赖在线 glyphs；原始 DEM 与 A 文化数据不随本包再分发。
- 本报告只验证本地数据、本地静态服务与无头浏览器的渲染一致性，不验证宿主前端集成效果（I21）。

---

## 8 交付物、证据与资源包

### 8.1 专属交付物

| 路径 | 字节 | SHA-256 |
|---|---:|---|
| `data/spatial/layers/manifest.json` | 288707 | `2e346ea9daf2f86dcc119c520bf153294cc6134179a17d998ef01a897bb68a06` |
| `data/spatial/viewshed_parameters.csv` | 3407 | `e73a3e610d40e214b35e293a36a730e68fe7bd900862b1c09b31d7c8e073e6ff` |
| `data/spatial/layers/contours.geojson` | 506239 | `ed4ab0232ef28638142c25eade62e5846f7efbe3cbcec7f1a9bfd893d61a442c` |
| `data/spatial/layers/hotspots.geojson` | 24933 | `c958c06b158081938e235464ec9b013b10f4baac358f804800d5133b9645b093` |
| `data/spatial/layers/hotspot_sites.csv` | 6219 | `192be287314459e75ade9b4268495101582e77f6bf066c313fc35303c031e4f0` |
| `data/spatial/layers/hotspot_summary.json` | 6239 | `bf0a5e140b4dad0e8245515b621905c36757e923cb7683b6a7ad4da12b6f0075` |
| `data/spatial/layers/location_reliability.geojson` | 65958 | `012ea9f54496bf10df331d68a632f875e37476ffb7254cb27448b7bad5044fda` |
| `data/spatial/layers/location_reliability_unlocated.csv` | 1067 | `c523e1889a085e3d9c4c6cbace22d7b89d92737a5a1b2b7922ed2f38857d7b63` |
| `data/spatial/layers/location_reliability_unmapped_records.csv` | 6126 | `4b14918cfcce1bd283f220420af70515e73c4a2209ec69f441083364c6ae6fd1` |
| `modules/spatial/layers/index.js` | 52543 | `8e9993916b8fa19ce2b0488cd74894630214e57ae6cb0fb3745f10cb8961e870` |
| `modules/spatial/layers/demo.html` | 25211 | `40475f61a6834fe5df49715ed8a854102f2a330faaaa2e19f07bd4ed2bb323b7` |
| `docs/B_D11_quality.json` | 25457 | `cf37a6d6984f71eb2da463b415194719be9ed91f2f382db3c2cc485801dfb458` |

图层资源目录（`data/spatial/layers/**`，除 manifest 外 582 文件 1710998 B）：7 套瓦片 567 张 PNG 578396 B（逐张 SHA-256 见 manifest 各瓦片资源的 `tiles[]` 与包摘要）+ 8 个 GeoTIFF 515821 B（elevation 1、slope 2、viewshed 5）；23 项资源的字节数与 SHA-256 见 manifest `resources`（C16/V03 复算 23/23 一致）。

### 8.2 公共交付物

`docs/B_D11_handover.md`、`docs/B_D11_issues.csv`、`tests/B_D11_cases.csv`、`tests/B_D11_results.csv`；另在仓库 `docs/handover/B/` 留有同一份回执、问题台账、质量报告与 `README.md` 副本。

### 8.3 脚本、测试与证据

| 路径 | 说明 |
|---|---|
| `scripts/spatial/build_layers.py`（126394 B，`e112aed2…`） | 六图层构建 + manifest/quality 生成 + C01–C19 内建检查（QGIS Python / GDAL / numpy / shapely） |
| `scripts/spatial/validate_layers.py`（87113 B，`f96bbab8…`） | V01–V16 独立复算校验（QGIS Python / GDAL / numpy / shapely，不导入构建脚本） |
| `tests/B_D11_module_check.mjs`（43142 B，`88f2bbc3…`） | T01–T14 模块测试（node:test + 模拟 MapLibre） |
| `tests/B_D11_cases.csv` | 63 条用例设计（编号、类别、需求、标题、方法、期望、证据） |
| `tests/B_D11_results.csv` | 63 条用例结果（C/V/T/P/K 全部 PASS） |
| `evidence/B_D11_build_layers_terminal.txt`（6484 B，`0d0dbdad…`） | 构建输出 |
| `evidence/B_D11_layers_validation.json`（13018 B，`5847ff50…`） | V01–V16 结构化结果（16/16 PASS） |
| `evidence/B_D11_layers_validation_terminal.txt`（7060 B，`05249f82…`） | 独立校验终端输出 |
| `evidence/B_D11_module_test_terminal.txt`（1893 B，`85316deb…`） | 模块测试 TAP 输出 |
| `evidence/browser_layers_check.json`（29062 B，`c63606fb…`） | 浏览器原型实测证据 |
| `evidence/browser_layers_check_terminal.txt`（12643 B，`1378dfc4…`） | 浏览器实测终端摘要 |
| `evidence/screenshots/01–11_*.png` | 11 张截图（约 3.0 MB）：初始高程、坡度、等高线、热点、热点选中、热点弹窗、可视域 S018/G046、可靠性、可靠性弹窗、组合与透明度 |
| `modules/spatial/layers/vendor/*` | MapLibre GL JS 5.24.2、`maplibre-gl.css` 与许可 |
| `package.json` | 交接包元信息（`type: module`，非仓库运行时 package.json） |

### 8.4 资源包

- 文件：`泰山V3_D11_B端空间专题图层_v1.0.zip`（工作区根目录，顶层目录 `D11_B/`，含本包全部文件：图层资源 583 文件、模块与 vendor、脚本、文档、测试、证据与 11 张截图；不含原始 DEM、A 文化数据、D10 主表副本、`node_modules`）。
- 校验和：`泰山V3_D11_B端空间专题图层_v1.0.zip.sha256`（`sha256sum` 格式 `<hash> *<name>`，与 zip 同目录）。校验：`sha256sum -c "泰山V3_D11_B端空间专题图层_v1.0.zip.sha256"`。
- 仓库 Git 提交**不包含** `data/spatial/layers/**/*.png`、`*.tif` 与 `evidence/screenshots/*.png`（沿用 D10 I13 方式，见 I20）；仓库保留 manifest、代码、脚本、小型结构化数据、文档、测试与文本/JSON 证据，C 拿到资源包按第 10 节放置即可。

---

## 9 提交与推送

- 仓库副本：`C:\Users\12592\Desktop\泰山可视化\Taishan_V3_D11_test`（从 `Taishan_V3_D10_test` 复制，不含 `node_modules`/`dist`/`local_resources`）。
- 分支：`dev-b-spatial`（承接 D10 提交 `928b4b5` 与其后文档补记）；作者沿用 `zhouzhou07142022-dotcom <zhouzhou07142022@gmail.com>`（仅仓库本地配置），仓库本地 `core.autocrlf=false`。
- 交付提交：`92d969e` — `D11-B: add six spatial thematic layers, layer module and validation evidence`（32 文件，+19788/−74；仓库共 125 个跟踪文件）。
- 文档补记提交：`D11-B: record delivery commit sha in handover`（仅把交付提交 SHA 与最终状态补记到本回执、README 与 `docs/handover/B/` 副本，代码/数据/证据不变）。
- 推送状态：经用户明确确认后已执行 `git push origin dev-b-spatial`（本机经代理 `127.0.0.1:7890` 连接 GitHub），首次推送结果为 `0f0953a..840bebb  dev-b-spatial -> dev-b-spatial`；随后 `D11-B: record push status in handover` 提交再次推送，`origin/dev-b-spatial` 现指向该提交（`git log -1 origin/dev-b-spatial` 复核），已设置 upstream，`main` 未改动（仍为 `e0eb1ba`）。推送命令：

```bash
git push origin dev-b-spatial    # 直连超时时加 -c http.proxy=http://127.0.0.1:7890 -c https.proxy=http://127.0.0.1:7890
```

  推送后由 C 协调发起 PR（base `main`，compare `dev-b-spatial`）。

**交付提交**：`92d969ebb5a291048eaca02a661fbfd69e0b5538`（简写 `92d969e`；分支 `dev-b-spatial`，已推送）。
**文档补记提交**：`840bebb`（`D11-B: record delivery commit sha in handover`，紧接交付提交之上，仅改本回执、README 与 `docs/handover/B/` 副本；已推送）。
**推送状态补记提交**：`D11-B: record push status in handover`（更新本回执与 README 为已推送状态；其 SHA 见仓库 `git log -1`，已推送）。

---

## 10 给 C 的交接

1. **放置文件**：解压 `泰山V3_D11_B端空间专题图层_v1.0.zip`，将 `D11_B/` 内文件按相对路径合并到仓库根目录（或直接用仓库提交 + 资源包覆盖二进制）。需要落到仓库的路径：
   - `data/spatial/layers/manifest.json`、`contours.geojson`、`hotspots.geojson`、`hotspot_sites.csv`、`hotspot_summary.json`、`location_reliability.geojson`、两个清单 CSV
   - `data/spatial/layers/elevation/**`、`slope/**`、`viewshed/**`（PNG 瓦片与 GeoTIFF）、`data/spatial/viewshed_parameters.csv`
   - `modules/spatial/layers/index.js`、`demo.html`、`vendor/`
   - 说明：仓库提交不含 PNG 瓦片、TIF 与截图（I20）；仅检出分支时栅格图层会缺瓦片（矢量三图层与校验脚本不受影响），请先把资源包对应目录放回。
2. **消费清单**：读取 `data/spatial/layers/manifest.json`；`layers[]` 每项含 `layer_id / task_code / title / type / units / legend / parameters / bounds / crs / limitations / resource_ids`，`capabilities.tile_url_template` 或 `variants[].tile_url_template` 是相对包根的 URL 模板（如 `data/spatial/layers/elevation/{z}/{x}/{y}.png`）；`resources[]` 含每项资源的 `bytes / sha256`（瓦片资源另有 `tiles[]` 逐张校验与包摘要）。瓦片 z11–z14，bounds `[117.06, 36.165, 117.16, 36.285]`，`default_layer_state` 全 false，`viewshed_viewpoint=S018`。
3. **接入模块（两种方式）**：

```js
import { mount, fetchLayersData, registerLayers } from './modules/spatial/layers/index.js';
// 页面先加载 MapLibre GL JS（可复用 modules/spatial/layers/vendor/maplibre-gl.js 与 .css，随附许可）

// 方式 A：模块自行创建地图（独立原型/专题页）
const data = await fetchLayersData(manifest, { baseUrl: '/' });
const controller = mount(document.getElementById('map'), {
  manifest, data, baseUrl: '/',       // 站点根：拼接 data/spatial/layers/... 瓦片与矢量相对路径
  state: { visible: { elevation: true }, activeViewshed: 'S018' },
  dispatch,                           // 可选：HOTSPOT_SELECTED / SITE_SELECTED 事件回传宿主
  maplibregl,                         // 可选：显式注入；缺省取 globalThis.maplibregl
  options: { center: [117.105, 36.234], zoom: 13.3 },
});
const info = await controller.ready;  // { ok, loaded, layerCount: 6, resourceCount: 23, validation, style, ... }
controller.setLayerVisibility('slope', true);
controller.setActiveViewshed('G046');
controller.setOpacity('elevation', 0.5);
controller.selectHotspot('HS01');     // 派发 HOTSPOT_SELECTED 并高亮
controller.destroy();

// 方式 B：注册到宿主已有 MapLibre 实例（仅添加 10 源 / 13 图层，不含背景）
const reg = registerLayers(map, { manifest, data, baseUrl: '/', dispatch });
reg.setLayerVisibility('hotspots', true);
reg.selectSite('S001');
reg.update({ state: { visible: { viewshed: true }, activeViewshed: 'S010' } });
reg.detach();                         // 移除已添加的源与图层
```

   事件载荷与返回对象字段见 4.1 节；状态完全由 `context.state / update() / dispatch` 与宿主同步，模块不保存第二份全局状态，不依赖在线 glyphs。
4. **呈现口径**：B03/B04 图例用 manifest `legend`（含 `color / label / pixel_count`）；B05 首曲线细淡、计曲线粗亮；B06 圆圈半径随 `stone_mapped_records` 插值、颜色按 `class`，浮窗文案注明“相同参照坐标合并；热点等级为展示分级，不代表碑刻实际间距”；B07 一次仅显示一个视点（单选），未分析透明不渲染且不计入不可见；B08 以实心/空心区分 B/C 级，建议在图例旁常驻“空缺不落图（5 站）/ 未落图中路记录（22 条）”说明并可链接清单 CSV。
5. **本地验证**：以包根为静态服务器根目录（如 `cd D11_B && python -m http.server 8766 --bind 127.0.0.1`），打开 `http://127.0.0.1:8766/modules/spatial/layers/demo.html`；诊断面板应显示“清单校验通过 / 矢量校验通过 / 等高线 410 条（66/344）· 57 级 · 19348 顶点 / 热点 46 组 · 890 条 · 890 对象 · 可靠高程 671 / 可靠性 111（68/43）· 未落图 5 / 22”。命令行复核：`node --test tests/B_D11_module_check.mjs`（14/14）。
6. **验收建议**：对照 `tests/B_D11_results.csv` 与 `evidence/` 复核；前端文案按 I16–I19 标注口径；资源托管方案（I20）与接口调整（I21）请在 D12 集成时反馈给 B。
