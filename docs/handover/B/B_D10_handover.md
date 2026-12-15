# D10-B 空间数据与三维地形回执（成员 B）

**项目**：石刻千年 · 泰山印记
**阶段**：D10 空间数据修订与三维地形（成员 B / `dev-b-spatial`，指南 §5.2 D10 / B01·B02）
**日期**：2026-12-15
**版本**：`B_D10_v1.0`（契约 `1.0.0-draft`）
**状态**：**B 侧 D10 完成（构建 17/17、空间校验 16/16、地形校验 12/12、模块测试 13/13、浏览器三维原型通过）；已推送 `origin/dev-b-spatial`（交付提交 `928b4b5`）**

---

## 0 结论

在 `D10_B` 独立工作包中，基于 A 的 D10 中路目录 913 条与 D8_B 扩展成果完成四项工作：

1. **空间表修订**：`sites.csv`（116 行）、`location_links.csv`（1214 行）、`location_quality.csv`（1330 行）、`sites.geojson`（111 点）。只对 8 条“原文明确写出站点名且站点有 OSM 节点坐标”的 D8 `multi_candidate` 记录改判（D→C、可制图、清复核标记），原值完整保留在 `d8_*` 列；其余 1206 条 `d8_*` 快照逐字段不变。中路统计由 **883 / 882 / 664 / 663**（C / 石刻可制图 / 可靠高程 / 石刻可靠高程）变为 **891 / 890 / 672 / 671**；可制图站点 61→63，可靠高程站点 40→42。
2. **地形资源**：按统一研究区 `[117.06, 36.165, 117.16, 36.285]` 裁剪 Copernicus GLO-30（保留 Float32 与 EGM2008），输出 WGS84 与 UTM50N 两份 GeoTIFF、z11–z14 共 81 张 terrain-RGB RGBA 瓦片，以及通过仓库 `resource_manifest.schema.json` 校验的 `manifest.json`；原始 DEM 未修改、不随包再分发，处理记录与 SHA-256 留存。
3. **三维模块与原型**：`modules/spatial/terrain/index.js` 实现 `mount(container, context)` 契约，真实 111 站点 + 聚合点（111 个站点按相同参照坐标合并为 74 个聚合点）叠加在 terrain-RGB 三维地形上；`demo.html` 通过 MapLibre GL JS 5.24.2（本地 vendor）验证 3D/2D 切换、夸张系数、站点选择与高程贴合。
4. **验证**：构建检查 17/17、空间独立校验 16/16、地形独立校验 12/12、模块测试 13/13，浏览器原型 `ready/fit` 全部通过，控制台 0 报错、资源 0 非 200；证据见 `evidence/`。

没有阻断 D10 的问题。遗留 I10–I15 中 I10–I12 是数据口径（未改判记录与无坐标站点），I13 是地形资源的入库/托管方式，I14/I15 是口径提示，详见第 7 节。

---

## 1 实际环境与输入版本

### 1.1 环境

| 项目 | 实际值 | 用途 |
|---|---|---|
| 操作系统 | Windows 11（10.0.26300） | — |
| Git | 2.52.0.windows.1 | 本地提交（未推送） |
| Node | v24.18.0 | 模块测试（`node --test`） |
| Python（默认） | 3.8 32 位，仅标准库 | 空间表构建与空间校验 |
| QGIS Python | 3.12.16，GDAL 3.13.3，numpy 2.5.4 | 地形构建与地形校验 |
| 浏览器 | Chrome headless（puppeteer-core 23.11.1） | 三维原型证据截图 |
| 前端依赖 | MapLibre GL JS 5.24.2（vendor 本地文件，MIT/BSD 许可随附） | 独立三维原型，不依赖在线 glyphs |
| 仓库基点 | `c7e147de4c9164f8c2c849e1018f8e289192b95a`（`Taishan_V3_D9_test` 副本） | 交接分支基点 |
| 仓库契约 | `docs/contracts/resource_manifest.schema.json`（6415 B，SHA-256 `f0761ffa9093c8e8b311f8775f4a7c4c98f92be1cf1b5a477fdfd5026dbe3e3d`） | manifest schema 校验依据 |

### 1.2 输入材料（只读，不作为本包再分发）

| 输入 | 路径（工作区相对） | 字节 | SHA-256 | 行/说明 |
|---|---|---:|---|---|
| A D10 文化目录 | `_d10_work/A_D10/data/culture/sources.csv` | 563763 | `0c34ca4ca7437b52f456edc802bc29dabbccdf6d3e033fa046c7e58c0e956f90` | 913 行（中路） |
| A D10 碑文文本 | `_d10_work/A_D10/data/culture/inscription_texts.json` | 1335228 | `61d6eae91482a8d0a145fcdb8edb02e8fcf2d860fac8d54ad11252f2d4e442f6` | 原文核对 |
| D8 站点辞典 | `D8_B_EXPANSION/gazetteer.csv` | 22409 | `f83ec74256d97e123e07ae9f7ae56a5e2b84e7be1993e48dce817e76565d1711` | 116 站点 |
| D8 位置关联（扩展） | `D8_B_EXPANSION/expanded_location_links.csv` | 531998 | `80df2b6f4ee0ef8995ff6ed37349792d2e72241ab91d6329e5b649b057f9593b` | 1214 行（后作为 `d8_*` 快照） |
| D8 站点高程（扩展） | `D8_B_EXPANSION/site_elevation_expanded.csv` | 25971 | `aa961810c0c2c68482b739f1a08bf6cd1053e0bd8e0f12e9f6233b16ebfe2e76` | 116 站点，EGM2008 |
| D8 位置复核 | `D8_B_EXPANSION/location_review.csv` | 64580 | `65b4bcc9193140236ef67de6c6a9826075c0e40424b26f2da727aed05776d364` | 230 行 |
| 原始 DEM | `_cache_D8/terrain_raw/Copernicus_DSM_COG_10_N36_00_E117_00_DEM.tif` | 46546418 | `33bed0881c0f065a3e82c699ab72872f0a8b97cc341c055eb8e19dbb11323e31` | Copernicus GLO-30，3600×3600；仅缓存，**不随包再分发** |

输入哈希在构建时逐个校验（`evidence/B_D10_build_*_terminal.txt`），并在 `docs/B_D10_quality.json` 的 `inputs`、`evidence/B_D10_*_validation.json` 中登记复算。

---

## 2 指南执行状态（D10）

| 指南要求 | 状态 | 结果与交付 |
|---|---|---|
| 1 在原空间表上做有证据的修订，保留原坐标、修订原因、来源、坐标等级与高程可靠性 | 完成 | `data/spatial/sites.csv`、`location_links.csv`、`location_quality.csv`、`sites.geojson`；8 条修订 + `d8_*` 原值列；`docs/B_D10_quality.json` 记录 `revisions` 与逐条 reason/basis/source |
| 2 按统一研究区裁剪连续地形（必要时重投影），处理 NoData，保留原始栅格与处理记录 | 完成 | `assets/terrain/taishan_dem_30m_wgs84.tif`（EPSG:4326）、`taishan_dem_30m_utm50n.tif`（EPSG:32650 30 m）；原始 DEM 只在缓存并记录 SHA/裁剪窗口/处理步骤；NoData 规则见 `manifest.json.processing` |
| 3 生成 Web 高程资源与清单（瓦片方案、缩放范围、范围、编码、校验和） | 完成 | `assets/terrain/web_terrain_rgb/{z}/{x}/{y}.png` 81 张（z11–z14）；`data/spatial/terrain/manifest.json` 通过 `resource_manifest.schema.json` |
| 4 独立三维原型，真实站点 + 聚合点，验证坐标顺序与地形贴合，交接 C | 完成 | `modules/spatial/terrain/index.js`、`demo.html`、`vendor/`；浏览器证据 `evidence/browser_prototype_check.json` + 4 张截图；交接说明见第 11 节 |
| 5 公共交付：回执、问题台账、结果表；本地提交、资源包 | 完成 | `docs/B_D10_handover.md`、`docs/B_D10_issues.csv`、`tests/B_D10_results.csv`；仓库本地提交见第 10 节；资源包与 `.sha256` 见第 9 节 |

---

## 3 空间数据口径与新旧对照

### 3.1 表结构与契约

- **编码**：3 个 CSV 为 UTF-8 with BOM；`sites.geojson` 与全部 JSON 为 UTF-8 无 BOM。
- **主键**：`sites.csv` → `site_id`；`location_links.csv` / `location_quality.csv` 链接行 → `source_id`；`location_quality.csv` 站点行以 `site_id` 标识（`record_type=site`，与链接行 `record_type=inscription_link` 区分）。`inscription_id` 允许为空，`source_id` 绝不为空。
- **坐标**：WGS84 经纬度；GeoJSON 顺序 `[longitude, latitude]`；空值留空，绝不填 0。
- **高程**：米，垂直基准 EGM2008；站点高程为 Copernicus GLO-30 DSM 双线性采样的参照点高程，不是碑刻实测海拔。
- **列数**：`sites.csv` 29 列 × 116 行；`location_links.csv` 79 列 × 1214 行；`location_quality.csv` 27 列 × 1330 行（1214 链接行 + 116 站点行）；`sites.geojson` 111 个点要素。
- **原值保留**：`location_links.csv` 保留 `d8_site_id / d8_coord_grade / d8_map_eligible / d8_review_required` 等 `d8_*` 快照列；D9 的石刻口径“只排除 `object_type = 非石质对象`”未变，原 B 的 `map_eligible` 语义保留在 `d8_map_eligible`，激活列另由 D10 修订结果生成。

| 输出文件 | 字节 | SHA-256 | 行/要素 |
|---|---:|---|---:|
| `data/spatial/sites.csv` | 29537 | `20e9674394da735f86b0460f5d0bb5596a7fb8d5161a040d6a32370ad20b9b5a` | 116 |
| `data/spatial/location_links.csv` | 776814 | `1814bc187f60a5b33ac1cfd7e35bf66ef287e8d894bbde666a506098ca4d2723` | 1214 |
| `data/spatial/location_quality.csv` | 440240 | `e183d4f57aebc343b8ed9e8e892dbacac323f3a3cefc4e797dedbb8b0acb212c` | 1330 |
| `data/spatial/sites.geojson` | 130201 | `750d9d6866d30fa3732bb81f7ec630eaeeaa018c25ccee5f6f472575d14a5ee6` | 111 |

### 3.2 统计新旧对照（A D10 中路 913 条，`scope=central_913`）

| 指标（记录口径） | D8 基线 | D10 | 增量 |
|---|---:|---:|---:|
| coord_grade C | 883 | **891** | +8 |
| coord_grade D | 30 | **22** | −8 |
| map_eligible | 883 | **891** | +8 |
| 石刻主题可制图 `stone_mapped` | 882 | **890** | +8 |
| 可靠高程 `reliable_elevation` | 664 | **672** | +8 |
| 石刻主题可靠高程 `stone_reliable_elevation` | 663 | **671** | +8 |
| review_required | 153 | **145** | −8 |
| 可制图站点 | 61 | **63** | +2（新增 G037 白云洞、G038 青云洞） |
| 可靠高程站点 | 40 | **42** | +2（新增 G037、G038） |
| 关联站点（geojson 外键） | 65 | **65** | 0 |

D10 复核原因分布：`low_confidence 1 / mgmt_zone_conflict 29 / multi_candidate 4 / offset_large 15 / pending_coord 18 / proxy_coord 64 / region_only 1 / relocation 19`（合计 145）；`match_status`：`specific_site 909 / multi_candidate 3 / region_only 1`。

全目录 1214 条（含区外 301 条）：C 1168 / D 46，可制图 1168，石刻可制图 1167，可靠高程 883，石刻可靠高程 882，待复核 222；区外 301 条仅随表保留、未复核未改判（`d10_catalog=D8_expansion_outside_central`）；12 条 `site_id` 为空且全部为区外 `no_match`。

### 3.3 8 条修订记录

修订规则：只改 `location_raw` 原文明确指出落点站点、且该站点为 OSM 节点（`coord_quality=osm_node`，精度 15 m）的 D8 `multi_candidate` 记录；不新增站点、不造坐标、不套用 `offset_text`、不改 A 的文化属性/对象状态/范围判断。

| source_id | inscription_id | 题刻名 | D8 站点 | D10 站点 | 站点坐标（经度, 纬度） | 高程 m | 等级 | 修订要点 |
|---|---|---|---|---|---|---:|---|---|
| `TSGW_322517_A2251` | TS0229 | 明嘉靖“中流砥柱”题刻 | G013 泰山烈士纪念碑 | **G024 罗汉崖** | 117.119865, 36.2206472 | 383.7 | D→C | 原文落点主体“罗汉崖处盘路东溪内巨石上”；纪念碑为方位参照 |
| `TSGW_322517_A2254` | TS0226 | 清吴大澂望岳诗题刻 | G013 泰山烈士纪念碑 | **G024 罗汉崖** | 117.119865, 36.2206472 | 383.7 | D→C | 原文“罗汉崖盘路西侧”；230 m 为纪念碑至罗汉崖一带描述，改挂后不计 offset_large |
| `TSGW_322517_A1967` | TS0441 | 明万历“白云深处”题刻 | G037 白云洞 | G037 白云洞 | 117.0996755, 36.2549019 | 1421.5 | D→C | “天街南侧”为区域参照，“白云洞稍东约20米”落点主体为白云洞；偏移未套用 |
| `TSGW_322517_A1966` | TS0442 | “石鼓”题刻 | G037 白云洞 | G037 白云洞 | 117.0996755, 36.2549019 | 1421.5 | D→C | 同上，“稍东约15米”未套用 |
| `TSGW_322517_A1965` | TS0443 | 黄廷惠题 “白雲洞”题刻 | G037 白云洞 | G037 白云洞 | 117.0996755, 36.2549019 | 1421.5 | D→C | 同上，“东6米”未套用 |
| `TSGW_322517_A1964` | TS0444 | 青云洞题刻 | G038 青云洞 | G038 青云洞 | 117.1003419, 36.2550219 | 1433.7 | D→C | “天街南侧”为区域参照，落点主体为青云洞洞口之上 |
| `TSGW_322517_A1534` | TS0823 | “仙人桥”题刻 | G046 瞻鲁台 | **G047 仙人桥** | 117.1052892, 36.2549106 | 1497.9 | D→C | 题刻名与原文均含“仙人桥”，落点“仙人桥东侧”；瞻鲁台为参照 |
| `TSGW_322517_A1303` | TS1039 | 冯玉祥自题墓志碑 | G058 冯玉祥墓 | G058 冯玉祥墓 | 117.102197, 36.2071367 | 226.4 | D→C | “三阳观西约1,5公里”为方位参照，落点主体“冯玉祥墓壁正中稍下方” |

8 条均由 `multi_candidate` 改为 `specific_site`，`map_eligible true`、`review_required false`、`reliable_elevation true`，`d10_review_status=resolved_d10`；逐条 reason / basis / source 见 `location_links.csv` 与 `docs/B_D10_quality.json.revisions.items`。修订涉及的站点 G024、G037、G038、G047、G058 均为 gazetteer 中 OSM 节点，坐标与 gazetteer 完全一致（C16）。

### 3.4 671 与 672 的口径差

- `location_links.csv` 的 `reliable_elevation` 是**石刻口径**：`map_eligible=true ∧ object_type≠非石质对象 ∧ 站点 reliable_for_elevation=true ∧ 高程非空`，为 **671**。
- `quality.json` 的派生统计 `reliable_elevation_records` = `map_eligible ∧ 站点可靠 ∧ 高程非空`，不剔除非石质，为 **672**；两者差 1 条即 `TSGW_322517_A2384`（木刻匾额，非石质对象：`map_eligible=true`、`stone_map_eligible=false`、`reliable_elevation=false`）。
- 全目录同一口径差为 883（全部可制图可靠）对 882（石刻可靠高程）。

### 3.5 未改判项（保持 D8 原状）

| 记录 | 状态 | 原因 | 问题号 |
|---|---|---|---|
| A1459 / A1462 / A1463（“天下第一山”“峻极”“国泰民安”） | G044 玉皇庙，`coord_grade=D`、`map_eligible=false`、`review_required=true`、`multi_candidate` | 原文称“玉皇庙西北60米、丈人峰石壁”，但 G045 丈人峰是 `osm_adjacent` 代理点且与 G044 相距约 200.9 m，证据不足以改判 | I10 |
| A1968 清乾隆题白云洞诗刻二首 | G086 岱顶（区域级），`coord_grade=D`、`map_eligible=false`、`region_only\|multi_candidate\|low_confidence` | “象鼻峰”未收入 116 站点辞典，D10 不新增站点 | I12 |
| G013 泰山烈士纪念碑关联的 18 条中路记录 | 全部 `coord_grade=D`、`map_eligible=false`、`pending_coord` | G013 无可靠坐标（`coord_quality=none`）；OSM 金山公园节点未经核实未采用 | I11 |

### 3.6 站点表统计（116 行）

- 有坐标 111、无坐标 5（G013、G077、G086、G087、G096）；坐标分级 B 68 / C 43 / D 5；`map_eligible` 111；`proxy_point` 43；`reliable_for_elevation` 68（B 级且有高程）。
- `coord_quality`：none 1 / osm_adjacent 6 / osm_node 27 / osm_way_center 20 / parent_proxy 26 / parent_within 11 / reference 21 / region 4。
- 与中路目录关联站点 65（可制图 63，石刻可制图 63，可靠高程 42）；站点聚合：111 个有坐标站点按相同参照坐标（经纬度 6 位小数）合并为 74 个聚合点（17 个共享坐标组含 54 站 + 57 个独立站点）；其中带中路关联记录的 63 站里 `aggregation_class` 为 cluster 50、single 13；`coord_group_multi_sites=54`。
- 外接范围（sites.geojson）：`[117.073533, 36.1826051, 117.1275933, 36.275453]`，全部位于研究区 `[117.06, 36.165, 117.16, 36.285]` 内。

### 3.7 质量表（1330 行）

`location_quality.csv` 逐行镜像链接表（1214）与站点表（116），`mirror_mismatch=0`；`verification_status`：checked_remote 828 / pending 494 / cross_checked 8；链接行 `revision_status=revised` 8 条；站点行 `reliable_elevation / stone_map_eligible / review_required` 留空（站点表口径不同），站点 `open_issue` 标记 I10（G045）、I11（G013）。

---

## 4 地形资源与处理记录

### 4.1 研究区与原始数据

- 统一研究区：`west=117.06, south=36.165, east=117.16, north=36.285`（WGS84）；nominal bounds 与站点外接范围完全覆盖。
- 原始 DEM：Copernicus DEM GLO-30（COP30，ESA/Airbus），`Copernicus_DSM_COG_10_N36_00_E117_00_DEM.tif`，46546418 B，SHA-256 `33bed0881c0f065a3e82c699ab72872f0a8b97cc341c055eb8e19dbb11323e31`；只读缓存于 `_cache_D8/terrain_raw/`，**不修改、不再分发**。
- 许可与署名：`Copernicus DEM free licence (ESA/Airbus), attribution required`；站点参考坐标含 © OpenStreetMap contributors (ODbL)。

### 4.2 处理步骤（`manifest.json.processing`）

1. 校验原始 DEM SHA-256 与大小（46546418 B）。
2. 按研究区裁剪：`srcWin=[216, 2574, 361, 433]`，输出 Float32（不做 D8 的 Int16 取整），保留原始格网与垂直基准 EGM2008；裁剪窗口向外取整到整像元，实际像元范围 `[117.059861111, 36.164861111, 117.160138889, 36.285138889]`，名义研究区被完全覆盖且未平移格网。
3. 生成 EPSG:32650 米制 30 m 副本（双线性，对齐 30 m 倍数）供后续距离/坡度/流域分析。
4. 逐瓦片 `gdal.Warp` 双线性重采样到 EPSG:3857 256×256，编码为 Mapbox terrain-RGB RGBA PNG（`height_m = -10000 + (R*65536 + G*256 + B)*0.1`；`alpha=0` 表示 NoData 且 RGB=0），z11–z14 共 81 张。
5. 校验瓦片与 DEM 在 111 个站点处高程吻合（`validation.site_fit`）。

NoData 处理：原始瓦片无 NoData，裁剪窗口完全落在有效像元内（有效 156313、NoData 0）；UTM 副本源范围外有 286 个 NoData；瓦片范围外以 `alpha=0, RGB=0` 编码，不作为高程读取。编码值域 `[-10000.0, 1667721.5] m`（= −10000 + 0xFFFFFF×0.1），`height_range_check=PASS`。

### 4.3 资源文件与校验和

| 资源 | 路径 | 字节 | SHA-256 |
|---|---|---:|---|
| WGS84 裁剪 DEM | `assets/terrain/taishan_dem_30m_wgs84.tif` | 423592 | `6a943f310ad9fb9a3954d8303ef8d19c6bc730453ba292c18cc89e2b04e0fc3e` |
| UTM50N 30 m DEM | `assets/terrain/taishan_dem_30m_utm50n.tif` | 364656 | `d5666dba935b731175b3bd693ac813e3ba0b73b073aefe34b5cf38962bc6176a` |
| terrain-RGB 瓦片包（81 张） | `assets/terrain/web_terrain_rgb/{z}/{x}/{y}.png` | 4126421 | `44c320208b0dd6bf8492974a53b9f8a90ac9737f9b2b0dfcd5e28ee5c870d6fc`（package_sha256） |
| 地形清单 | `data/spatial/terrain/manifest.json` | 48331 | `2322ff158540e6c7b0dc01aaca3c40bb126676e7b2b7878e239e467359ddfe39` |

- **WGS84 DEM**：361×433，Float32，EPSG:4326，像元 1″（约 24.9 m 经向 × 30.7 m 纬向）；有效 156313、NoData 0；min 121.759 / max 1531.931 / mean 470.525 m。
- **UTM50N DEM**：301×445，Float32，EPSG:32650，30 m；geotransform `[505380, 30, 0, 4015590, 0, -30]`，bounds `[505380, 4002240, 514410, 4015590]`；有效 133659、NoData 286；min 124.382 / max 1529.274 / mean 470.458 m。
- **瓦片**：XYZ / Web Mercator，y 自北向南；z11 4 张、z12 9 张、z13 20 张、z14 48 张；逐张 256×256 8-bit RGBA PNG，CRC 校验通过、filter 0、alpha 二值；合计有效像元 2697336；解码高程 min 122.20 / max 1531.30 m（manifest 中 122.22–1531.29 为 0.1 m 编码前 float 值）。`package_sha256` 计算法：按 `z/x/y.png <sha256> <bytes>\n` 排序后整体 SHA-256。
- **manifest**：`version=B_D10_terrain_v1.0`，`release=B_D10_v1.0`，`owner=B`；字段含 `scheme / url_template / encoding / tile_size=256 / minzoom=11 / maxzoom=14 / bounds / crs=EPSG:4326 / resolution=30 / resolution_unit=m / vertical_datum=EGM2008 / source / license / attribution / raw_source / processing / files / zoom_summary / tiles / validation / resources`。`resources` 4 项（2 个 DEM、1 组 terrain_tiles、1 个 sites.geojson），全部通过 `docs/contracts/resource_manifest.schema.json`（V01）。
- **贴合校验**（`manifest.validation`）：
  - `site_fit`：z14 瓦片像素中心双线性解码 vs Float32 DEM 双线性采样，111/111 站点，max 0.40 m，mean 0.046 m，≤2 m 111，≤3 m 111；逐站点明细 `evidence/terrain_site_fit.csv`（111 行，前 10 条样本写入 manifest）。
  - 瓦片解码 vs `sites.csv.elevation_m`：max 0.497 m，mean 0.182 m，≤2 m 111（浏览器 `tile_fit` 报告 0.5 / 0.182 / 111，独立校验 V08 复算一致）。
  - `coordinate_order_check`：sites 111 / lon≈117 且 lat≈36 的 111 / 研究区内 111，PASS。
  - `height_range_check`：PASS。
- **MapLibre 5.24.2 采样口径说明**：`queryTerrainElevation` 按当前视图缩放取 `clamp(floor(viewZoom)−1, 11, 14)` 的瓦片并以像素角点双线性取样，返回值含垂直夸张系数。浏览器在 viewZoom 13.15 时取到 z12：与 z12 瓦片解码 111/111 一致（最大差 0），与 30 m DEM 双线性相比 max 20.2 m、mean 4.66 m（粗网格在陡坡的采样差，随放大收敛）。这是采样分辨率差异，不是数据错误；贴合判定以 z14 瓦片 vs DEM 为准。
- **构建缺陷与修复**：首版 manifest 由构建脚本写出的 `encoding_range_m` 上界误算为 `1677721.5`（正确值 `-10000 + 0xFFFFFF×0.1 = 1667721.5`）；地形校验 V10 发现后修正 `scripts/spatial/build_terrain.py` 并重建。重建后仅 `manifest.json` 哈希变化（`122be7f2…` → `2322ff15…`），其余 84 个资产/证据文件逐字节不变，证明构建确定性；修复后校验 12/12。

---

## 5 模块契约与三维原型

### 5.1 `modules/spatial/terrain/index.js`（23962 B）

- 常量：`MODULE_ID=d10b-terrain-module`、`MODULE_VERSION=1.0.0-d10`、`CONTRACT_VERSION=1.0.0-draft`、`TERRAIN_SOURCE_ID=d10bTerrain`、`HILLSHADE_SOURCE_ID=d10bTerrainHillshade`、`STUDY_BOUNDS`。
- 纯函数导出：`decodeTerrainRgb / encodeTerrainRgb / decodeTerrainRgba / getTerrainResource / joinUrl / resolveTileUrlTemplate / buildTerrainSource / validateSitesFeatureCollection / buildAggregationPoints / summarizeSites / buildTerrainStyle`。
- **`mount(container, context)`**：`container` 为 DOM 元素或 id；`context` 支持 `data.sitesGeojson`、`resources.terrainManifest`、`resources.terrainBaseUrl`（或 `context.terrainManifest` / `terrainBaseUrl`）、`state`（如 `selectedSiteId`）、`dispatch`、`maplibregl`（缺省取 `globalThis.maplibregl`）、`options.exaggeration`。返回 `{ map, ready, update, destroy, aggregation, validation, getSelection, getMap }`；`ready` 为 Promise，resolve `{ ok, loaded, validation, siteCount, aggregationPoints, style, terrainSource }`。缺 MapLibre、缺站点 GeoJSON、缺 manifest 或资源校验失败时不抛未捕获异常，返回带 `error` 的同形对象并安全 `destroy()`。模块内不建第二份全局状态，站点选择通过 `context.state` / `update()` / `dispatch` 与宿主同步。
- 样式层：`background`、`terrain-hillshade`、`site-dots`（真实站点 111）、`aggregation-bubbles`（111 站点按同参照坐标合并为 74 个聚合点，默认计数取 `linked_central_stone_mapped`，另带 `mapped_count / reliable_count / site_count`）、`selected-site-halo`；source：`d10bTerrain`（raster-dem，tileSize 256，minzoom 11，maxzoom 14，encoding mapbox，bounds）、`d10bTerrainHillshade`、`d10bSites`、`d10bAggregation`；不依赖在线 glyphs/字体，可离线运行。

### 5.2 `demo.html`（27027 B）与 vendor

- 用法：以包根为静态服务器根目录，打开 `modules/spatial/terrain/demo.html`；页面自行 `fetch` `data/spatial/sites.geojson` 与 `data/spatial/terrain/manifest.json`，`baseUrl` 为包根，瓦片按 manifest `url_template` 请求 `assets/terrain/web_terrain_rgb/{z}/{x}/{y}.png`。
- 功能：3D/2D 切换、地形夸张 1.00–2.00×（默认 1.25×）、站点列表与气泡点击（`SITE_SELECTED`，`origin` 标明来源）、聚合点显示、山体阴影、实时贴合面板（`tile_fit` 与 `queryTerrainElevation` 两项）。
- `vendor/`：`maplibre-gl.js`（1060736 B，SHA-256 `e9981d3455ab05bc493f11b7ec16148d4445335722dc1f48effb8abccf896db9`）、`maplibre-gl.css`（70024 B，`ab1e70d59ec40465bae7e7030da2f3ccf28133fd502e62bd598eefbadfd7a732`）、`maplibre-gl.LICENSE.txt`（5984 B，`ee5fc05a0677eaf69601d2c7db0d9ecd6cc27c3abc1d0733bc9ed34707cf8ef2`）。

### 5.3 浏览器实测（`evidence/browser_prototype_check.json`，2026-12-15T08:40:12Z）

| 项目 | 实测 |
|---|---|
| `ready` | ok=true，loaded=true，siteCount=111，aggregationPoints=74，validation.ok=true，error=null；terrain source：raster-dem，minzoom 11，maxzoom 14，encoding mapbox，bounds 与 manifest 一致 |
| 首屏 HUD | “三维地形已挂载 · 站点 111 · 聚合点 74 · 可制图记录 890 条”；摘要 record_count=890、mapped_record_count=891、reliable_elevation_record_count=671、reliable_site_count=68、elevation 139.5–1527.8 |
| 层/源/terrain | 层 background、terrain-hillshade、site-dots、aggregation-bubbles、selected-site-halo；源 d10bTerrain、d10bTerrainHillshade、d10bSites、d10bAggregation；terrain=d10bTerrain，exaggeration=1.25；zoom 13.15，pitch 55，bearing −18 |
| `fit.tile_fit` | zoom 14，111/111 站点解码，missing 0，max_abs_diff 0.5 m，mean 0.182 m，≤2 m 111，≤3 m 111，pass=true |
| `fit.maplibre_query` | map_zoom 13.15 → sampled zoom 12；111/111 站点，与瓦片解码一致 111/111（max 0 m），与 DEM max 20.2 m / mean 4.66 m，pass=true |
| 2D / 3D / 夸张 | 2D：pitch 0、terrain=null；3D：pitch 55；夸张 1.60× 时 terrain.exaggeration=1.6 |
| 站点点击 | 点击聚合列表 G003：selectedSiteId=G003，zoom 14.87，pitch 55 |
| 网络/控制台 | 响应总数 106（瓦片 100：z11 5 / z12 17 / z13 26 / z14 52），non200=[]，console.errors=[]，pageErrors=[]；仅视图切换期间出现 `net::ERR_ABORTED` 的取消请求 |
| 截图 | `evidence/screenshots/01_demo_3d_overview.png`（1261380 B）、`02_demo_2d_view.png`（1426407 B）、`03_demo_3d_site_focus.png`（599603 B）、`04_demo_3d_reset.png`（1385136 B） |

注：无头 SwiftShader 软件渲染下首屏就绪约 32 s，证据记录脚本已放宽等待超时；真实 GPU 浏览器会明显更快。

---

## 6 测试与验收结论

| 套件 | 命令 | 结果 | 证据 |
|---|---|---|---|
| 构建内建检查 C01–C17 | `PYTHONIOENCODING=utf-8 python scripts/spatial/build_d10_spatial.py`（QGIS 环境亦可） | **17/17 PASS** | `evidence/B_D10_build_spatial_terminal.txt`；`docs/B_D10_quality.json.checks` |
| 空间独立校验 S01–S16 | `PYTHONIOENCODING=utf-8 python scripts/spatial/validate_d10_spatial.py` | **16/16 PASS**，exit 0 | `evidence/B_D10_spatial_validation.json`、`evidence/B_D10_validate_spatial_terminal.txt` |
| 地形构建 | `"<QGIS>/apps/Python312/python.exe" scripts/spatial/build_terrain.py` | 成功，原始哈希 ok，瓦片 81，贴合 0.40/0.046，坐标顺序/高度范围 PASS | `evidence/B_D10_build_terrain_terminal.txt` |
| 地形独立校验 V01–V12 | `"<QGIS>/apps/Python312/python.exe" scripts/spatial/check_terrain_fit.py` | **12/12 PASS**，exit 0 | `evidence/B_D10_terrain_validation.json`、`evidence/B_D10_validate_terrain_terminal.txt` |
| 模块测试 T01–T13 | `node --test tests/B_D10_module_check.mjs` | **13/13 PASS**（329.8 ms） | `evidence/B_D10_module_test_terminal.txt` |
| 浏览器三维原型 | `_d10_work/browser_check/run.mjs`（工作区辅助脚本，不随包） | ready/fit/2D/3D/夸张/点击/控制台/网络全部 PASS，4 张截图 | `evidence/browser_prototype_check.json`、`evidence/screenshots/` |
| 构建确定性 | 修复 manifest 缺陷后重建并比对哈希 | 仅 `manifest.json` 变化，其余 84 个资产/证据 CSV 字节不变 | 见 4.3 节与第 9 节哈希表 |
| 资源包校验 | 解压后逐文件 SHA-256 与清单比对 | 见 `.zip.sha256` 与 `README.md` | `泰山V3_D10_B端空间与地形_v1.0.zip.sha256` |

逐用例明细见 `tests/B_D10_results.csv`（C01–C17、S01–S16、V01–V12、T01–T13、P01–P09、K01–K03）。

校验脚本依赖的工作区同级材料（`D8_B_EXPANSION/`、`_d10_work/A_D10/`、`_cache_D8/terrain_raw/`、`Taishan_V3_D9_test/docs/contracts/`）均只读使用、不在资源包内；在独立副本中复跑时需保持同样的工作区布局。

---

## 7 问题台账

完整字段见 `docs/B_D10_issues.csv`。

| 编号 | 级别 | 责任 | 问题 | 状态 | 下一步 |
|---|---|---|---|---|---|
| I10 | MEDIUM | B | A1463/A1462/A1459 在玉皇庙（G044）与丈人峰（G045）之间；G045 为 `osm_adjacent` 代理点且两点相距约 200.9 m，D10 未改判 | OPEN | A 核对志书原文或 C 组织现场/影像核实丈人峰位置后改判 |
| I11 | MEDIUM | B/A | G013 泰山烈士纪念碑无可靠坐标，改判 8 条后仍有 18 条中路记录挂 G013 保持 D 级 | OPEN | 取得可核实坐标后补入 gazetteer 并重算；不套用近似点或偏移 |
| I12 | LOW | B/A | A1968 “象鼻峰崖壁”不在 116 站点辞典，维持 G086 岱顶区域级 D 级 | OPEN | 确认象鼻峰能否作为新站点（需权威坐标）或与白云洞 G037 的关系 |
| I13 | MEDIUM | C/B | 地形瓦片与 DEM（约 4.9 MB）入库方式与托管位置待定 | OPEN | C 确认独立资源包/Release 或 Git LFS；仓库只保留 manifest 与校验和 |
| I14 | LOW | A/C | 8 条 D10 改判需 A/C 复核确认（依据原文站点名 + OSM 节点，未野外核查） | OPEN | 对照 `location_review.csv` 与原文复核；如有异议可在保留 `d8_*` 前提下回退单条 |
| I15 | LOW | B/C | 高程为 Copernicus GLO-30 DSM 站点参照点采样（EGM2008），非碑刻实测海拔 | OPEN | 前端与三维原型标注“参考高程 / EGM2008 / DSM” |

---

## 8 边界与限制

- 记录级 `coord_grade` 沿用 B 的 C/D 分级（C=站点参照点/相对定位，D=区域级或未定位）；`sites.csv` 的 `coord_grade` 为站点参照点等级 B/C/D（B=直接参考点/OSM 节点/way 中心 68，C=父级/相邻/代理 43，D=区域/无坐标 5），两套等级含义不同，不可混用。
- 所有坐标是站点参照点，不是碑刻单体实测坐标；`offset_text` 仅保留溯源，未套用方向距离偏移。
- 高程为 Copernicus GLO-30 DSM 双线性采样（EGM2008），DSM 含植被/构筑物；站点高程可靠性不代表碑刻单体可信海拔。
- 8 条改判基于 `location_raw` 原文与 gazetteer 中 OSM 节点坐标的交叉核对，未做野外核查（I14）。
- 非中路 301 条仅在 `location_links.csv` 中随表保留，D10 未复核、未改判。
- 本报告只验证本地数据与本地静态服务的一致性，不验证 OSM 坐标在线可用性。
- 原始 DEM 与 A 的文化数据不随资源包再分发；资源包只含 B 的派生产物与证据。

---

## 9 交付物、证据与资源包

### 9.1 专属交付物

| 路径 | 字节 | SHA-256 |
|---|---:|---|
| `data/spatial/sites.csv` | 29537 | `20e9674394da735f86b0460f5d0bb5596a7fb8d5161a040d6a32370ad20b9b5a` |
| `data/spatial/location_links.csv` | 776814 | `1814bc187f60a5b33ac1cfd7e35bf66ef287e8d894bbde666a506098ca4d2723` |
| `data/spatial/location_quality.csv` | 440240 | `e183d4f57aebc343b8ed9e8e892dbacac323f3a3cefc4e797dedbb8b0acb212c` |
| `data/spatial/sites.geojson` | 130201 | `750d9d6866d30fa3732bb81f7ec630eaeeaa018c25ccee5f6f472575d14a5ee6` |
| `data/spatial/terrain/manifest.json` | 48331 | `2322ff158540e6c7b0dc01aaca3c40bb126676e7b2b7878e239e467359ddfe39` |
| `modules/spatial/terrain/index.js` | 23962 | `dcfabe3efe0c502d2031986000ad132702c754ae2c1a812e22e8bab0551496d4` |
| `modules/spatial/terrain/demo.html` | 27027 | `2d96b5d6d945822179477ad76443281d21fd29820652f044fd413c40ede0c7c3` |
| `docs/B_D10_quality.json` | 43159 | `0879c54a8375b4fb63127faa36b0b39bedecd48a04ab80af062adfc6fcf8d4cd` |

### 9.2 公共交付物

`docs/B_D10_handover.md`、`docs/B_D10_issues.csv`、`tests/B_D10_results.csv`；另在仓库 `docs/handover/B/` 留有同一份回执、问题台账、质量报告与 `README.md` 副本。

### 9.3 脚本、测试与证据

| 路径 | 说明 |
|---|---|
| `scripts/spatial/build_d10_spatial.py`（62074 B，`0cd9e48f…`） | 空间表构建 + C01–C17 内建检查 |
| `scripts/spatial/build_terrain.py`（33614 B，`ee058233…`） | 地形裁剪、重投影、瓦片、manifest 生成（需 QGIS Python/GDAL） |
| `scripts/spatial/validate_d10_spatial.py`（41937 B，`968f8f5b…`） | S01–S16 空间独立校验（仅标准库） |
| `scripts/spatial/check_terrain_fit.py`（36167 B，`ec116629…`） | V01–V12 地形独立校验（GDAL/numpy，自解码 PNG 与 schema 校验） |
| `tests/B_D10_module_check.mjs`（11308 B，`b114a0f0…`） | T01–T13 模块测试（node:test） |
| `evidence/B_D10_build_spatial_terminal.txt` | 空间构建输出 |
| `evidence/B_D10_build_terrain_terminal.txt` | 地形构建输出 |
| `evidence/B_D10_spatial_validation.json` | S01–S16 结构化结果（12287 B） |
| `evidence/B_D10_validate_spatial_terminal.txt` | 空间校验终端输出 |
| `evidence/B_D10_terrain_validation.json` | V01–V12 结构化结果（6609 B） |
| `evidence/B_D10_validate_terrain_terminal.txt` | 地形校验终端输出 |
| `evidence/B_D10_module_test_terminal.txt` | 模块测试 TAP 输出 |
| `evidence/terrain_site_fit.csv` | 111 站点 z14 瓦片解码 vs DEM 双线性逐点差值（8997 B） |
| `evidence/browser_prototype_check.json` | 浏览器原型实测证据（14320 B） |
| `evidence/screenshots/01–04_*.png` | 3D 总览、2D 视图、选中 G003 三维聚焦、重置三维视图 |
| `modules/spatial/terrain/vendor/*` | MapLibre GL JS 5.24.2 及许可 |
| `package.json` | 交接包元信息（`type: module`，非仓库运行时 package.json） |

### 9.4 资源包

- 文件：`泰山V3_D10_B端空间与地形_v1.0.zip`（顶层目录 `D10_B/`，含 `assets/terrain/**` 全部 DEM 与 81 张瓦片、数据表、模块、脚本、文档、测试、证据与截图、`README.md`；不含原始 DEM、A 文化数据、`node_modules`）。
- 校验和：`泰山V3_D10_B端空间与地形_v1.0.zip.sha256`（`sha256sum` 格式，与 zip 同目录）。
- 仓库 Git 提交**不包含** `assets/terrain/` 下的 GeoTIFF/PNG 二进制与截图、证据图片（见 I13）；仓库保留 manifest、脚本、代码、小型结构化数据与文本/JSON 证据，C 拿到资源包按第 11 节放置即可。

---

## 10 提交与推送

- 仓库副本：`C:\Users\12592\Desktop\泰山可视化\Taishan_V3_D10_test`（从 `Taishan_V3_D9_test` 复制，不含 `node_modules`/`dist`/`local_resources`）。
- 基点：`c7e147de4c9164f8c2c849e1018f8e289192b95a`；在本地新建并切换到 `dev-b-spatial` 分支；提交作者沿用仓库既有身份 `zhouzhou07142022-dotcom <zhouzhou07142022@gmail.com>`（仅仓库本地配置）。
- 交付提交：`D10-B: complete spatial revisions, terrain resources, module and 3D prototype`（SHA 见本节末尾“交付提交”）。
- 文档补记提交：记录交付提交 SHA 与最终校验结果。
- 字节一致性提交：`D10-B: preserve exact package bytes for manifest, scripts and logs`（仓库本地设 `core.autocrlf=false`，按资源包原字节重放 10 个含 CRLF 的文本文件：manifest、2 个地形校验/构建脚本与 7 个证据日志/JSON，使仓库 blob SHA-256 与本回执/资源包所列一致）。
- 推送状态：经用户确认后已执行 `git push -u origin dev-b-spatial`（本机经代理 `127.0.0.1:7890` 连接 GitHub），结果为 `e0eb1ba..8609d2b  dev-b-spatial -> dev-b-spatial`，`origin/dev-b-spatial` 现指向 `8609d2bb9ee57ac9af494d75bfcb42cec8859100`（`git ls-remote` 复核），已设置 upstream；`main` 未改动（仍为 `e0eb1ba`）。推送命令：

```bash
cd "C:/Users/12592/Desktop/泰山可视化/Taishan_V3_D10_test"
git push -u origin dev-b-spatial    # 直连超时时加 -c http.proxy=http://127.0.0.1:7890 -c https.proxy=http://127.0.0.1:7890
```

推送后由 C 协调发起 PR（base `main`，compare `dev-b-spatial`）。

**交付提交**：`928b4b5c248e6c6592a4a2dc773e34f667b7b5ca`（`D10-B: complete spatial revisions, terrain resources, module and 3D prototype`，分支 `dev-b-spatial`，32 个文件，已推送）。
**文档补记提交**：`D10-B: record delivery commit sha in handover`（紧随交付提交，仅补记本 SHA 与说明；其自身 SHA 见仓库 `git log`）。
**字节一致性提交**：`8609d2bb9ee57ac9af494d75bfcb42cec8859100`（`D10-B: preserve exact package bytes for manifest, scripts and logs`，位于文档补记提交之后；提交后 32 个交付文件与资源包逐字节一致，SHA-256 可直接对照；已推送）。
**推送状态补记提交**：`D10-B: record push status in handover`（更新回执、README 与结果表 K03 为已推送状态；其 SHA 见 `git log`）。

---

## 11 给 C 的交接

1. **放置资源包**：解压 `泰山V3_D10_B端空间与地形_v1.0.zip`，将其中的 `D10_B/` 目录内容按相对路径合并到仓库根目录（或直接用本回执随附的仓库提交 + 资源包覆盖 `assets/terrain/`）。需要落到仓库的路径：
   - `assets/terrain/taishan_dem_30m_wgs84.tif`、`assets/terrain/taishan_dem_30m_utm50n.tif`、`assets/terrain/web_terrain_rgb/{z}/{x}/{y}.png`（81 张）
   - `data/spatial/sites.csv`、`location_links.csv`、`location_quality.csv`、`sites.geojson`、`terrain/manifest.json`
   - `modules/spatial/terrain/index.js`、`demo.html`、`vendor/`
   - 说明：仓库提交不含 `assets/terrain/` 下的 GeoTIFF/PNG 与截图（I13），仅检出分支时请先把资源包的 `assets/terrain/` 放回；未放置前 `node --test tests/B_D10_module_check.mjs` 的 T13 与 demo 页面会因缺少瓦片而失败，属预期。
2. **消费数据**：`sites.geojson` 为 WGS84 `[longitude, latitude]` 点要素（111 个），属性含 `site_id / coord_grade / coord_quality / map_eligible / proxy_point / reliable_for_elevation / linked_central_* / elevation_m` 等；`location_links.csv` 的 `map_eligible / stone_map_eligible / reliable_elevation` 为激活列，`d8_*` 为 D8 原值快照；`d10_revision_status` 标明 8 条 `resolved_d10`。首屏/统计口径：中路 913 / 可制图 891 / 石刻可制图 890 / 可靠高程记录 672（石刻 671）/ 可制图站点 63 / 可靠高程站点 42 / 关联站点 65。
3. **消费地形**：读取 `data/spatial/terrain/manifest.json`；瓦片 URL 模板 `assets/terrain/web_terrain_rgb/{z}/{x}/{y}.png`（相对包/站点根），`minzoom 11 / maxzoom 14`，`encoding mapbox`（terrain-RGB，`alpha=0` 为 NoData），`bounds [117.06, 36.165, 117.16, 36.285]`。仓库中的 `manifest.resources` 可直接用于资源校验与登记；I13 的入库/托管方案（普通文件、Release 或 LFS）请 C 确认。
4. **接入模块**：`import { mount } from './modules/spatial/terrain/index.js'`；页面需先加载 MapLibre GL JS（可复用 `modules/spatial/terrain/vendor/maplibre-gl.js` 与 `.css`，随附许可）。调用示例：

```js
const controller = mount(document.getElementById('map'), {
  data: { sitesGeojson, terrainManifest: manifest },
  resources: { terrainManifest: manifest, terrainBaseUrl: '/' }, // 站点根，用于拼接瓦片相对路径
  state: { selectedSiteId: null },
  dispatch,                       // 可选：站点选择事件回传宿主
  options: { exaggeration: 1.25 },
});
const info = await controller.ready;   // { ok, loaded, siteCount: 111, aggregationPoints: 74, ... }
// 宿主更新状态：controller.update({ state: { selectedSiteId: 'G003' } });
// 卸载：controller.destroy();
```

   不要在宿主再维护一份地形源/站点源状态；模块不依赖在线字体与 glyphs。若宿主地图已有自己的 terrain 源，可只用其导出的纯函数（`buildTerrainSource / buildTerrainStyle / buildAggregationPoints / validateSitesFeatureCollection / summarizeSites`）。
5. **本地验证**：以包根为静态服务器根目录（如 `python -m http.server 8765 --bind 127.0.0.1`），浏览器打开 `http://127.0.0.1:8765/modules/spatial/terrain/demo.html`；页面贴合面板应显示 `tile_fit` 111/111、≤2 m 111，2D/3D 切换与站点点击正常。若单独放置到仓库，请确认 `sites.geojson` 与 `manifest.json` 相对包根路径不变（`data/spatial/...`）；demo 以 `../../../` 解析包根。
6. **验收建议**：对照 `tests/B_D10_results.csv` 与 `evidence/` 复核；A/C 对 8 条改判（I14）与高程口径标注（I15）给出意见；高程展示文案建议写“参考高程（EGM2008 / Copernicus GLO-30 DSM 站点参照点采样）”。
