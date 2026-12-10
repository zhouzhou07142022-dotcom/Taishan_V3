# Taishan V3 统一组件接口契约

版本：1.0.0-draft
负责人：C
状态：待 ABC 共同确认

## 1. 职责与目录

A：文化档案、主题标签、时间轴、文化比较。
目录：modules/culture、data/culture、scripts/culture。

B：三维地形、坡度、等高线、高程、
热点、可视域、空间质量。
目录：modules/spatial、data/spatial、scripts/spatial。

C：主入口、统一数据适配、共享状态、
二维地图、统计图表及跨模块集成。
目录：src、modules/visualization、styles。

跨成员目录修改须提前沟通。

## 2. 组件生命周期

统一组件入口：

    export function mount(container, context) {
      return {
        update(nextContext) {},
        destroy() {}
      };
    }

mount 初始化组件。
update 接收新数据及状态。
destroy 释放监听器、地图及图表资源。

context 包含：
data、state、dispatch、resources、contractVersion。

A/B 组件不得直接修改共享状态，
不得建立第二套全局状态。

## 3. 共享状态

实现文件：
src/state/stateContract.js
src/state/store.js

主要字段：
datasetScope、selectedSourceId、
selectedInscriptionId、selectedSiteId、
viewMode、filters。

筛选字段：
search、periods、themes、regions、
objectTypes、scripts、contentTypes、
coordGrades、elevationRange。

periods 对应原始 dynasty。
dynasties 仅作为兼容输入别名。
elevationRange 为 null 或 [min,max]，单位为米。

## 4. 事件协议

实现文件：src/core/events.js

| Event | Payload | Action |
|---|---|---|
| select:record | source_id | SELECT_SOURCE |
| select:site | site_id | SELECT_SITE |
| selection:clear | empty | CLEAR_SELECTION |
| filters:change | patch | SET_FILTERS |
| filters:reset | empty | RESET_FILTERS |
| scope:change | scope | SET_SCOPE |
| view:change | mode | SET_VIEW_MODE |

layer:toggle 和 resource:error 已声明，
但尚未接入状态处理器。

## 5. 选择与筛选

source_id 是目录记录唯一主键。
inscription_id 是可为空的永久碑刻身份。
site_id 是景点关联标识。

切换范围清除旧选择。
切换二维三维模式保留选择和筛选。

同一维度多选采用 OR。
不同维度采用 AND。
空数组表示不限制。

地图展示资格由 dataPolicy.js 判断。
不能仅凭 selectedSiteId 绘制碑刻点位。
真实筛选计算安排在 D10。

## 6. A 文化接口

主题关系：
source_id、inscription_id、theme_id、
review_status、evidence_source_id、evidence_note。

唯一键：(source_id, theme_id)。

文化文本：
source_id、inscription_id、original_text、
transcription、interpretation、
evidence_source_id、review_status。

媒体：
media_id、source_id、inscription_id、
media_type、path、evidence_source_id、
rights_status、credit。

具体枚举与内容接口待 A 确认。

## 7. B 空间接口

source_id、site_id、lon、lat、
coord_grade、coord_quality、coord_accuracy_m、
coord_source、map_eligible、
elevation_m、reliable_for_elevation。

WGS84 经纬度，GeoJSON 顺序为 lon,lat。

景点坐标及高程均为参照数据，
不是单件碑刻实测数据。

## 8. 技术选型

现有基础：Vite、JavaScript ES modules、CSS。
候选：MapLibre GL JS、ECharts。

地图技术及具体版本待 B 确认。

## 9. 异常处理

支持 loading、empty、error。
缺失地形保留二维功能。
缺失媒体提供真实缺失说明。
缺失坐标不得绘制虚假点位。

## 10. 验收

状态测试：22/22 PASS。
事件测试：4/4 PASS。
Vite 构建：PASS。
真实数据页面及 ABC 联合验收：待完成。
