# 泰山印记 V3 · D9-C 交接说明

## 当前基线

- 分支：dev-c-web
- 技术验收提交：c7e147de4c9164f8c2c849e1018f8e289192b95a
- 接口状态：草案，待 ABC 共同确认

## A 成员

请依据统一数据契约开展文化数据库及历史文化模块开发。

主要目录：

- modules/culture/archive/
- modules/culture/comparison/
- modules/culture/interests/
- modules/culture/timeline/
- data/culture/
- data/inscriptions/

开发分支：dev-a-culture

## B 成员

请依据统一数据及资源契约开展 GIS、地形和空间分析模块开发。

主要目录：

- modules/spatial/
- data/spatial/
- assets/terrain/

开发分支：dev-b-spatial

## C 成员

负责前端工程、可视化组件、共享状态及系统集成。

主要目录：

- src/core/
- src/state/
- modules/visualization/
- styles/
- tests/

开发分支：dev-c-web

## 共同接口文档

- docs/data_contract.md
- docs/component_contract.md
- docs/resource_manifest_schema.md
- docs/contracts/data_contract.v1.json
- docs/contracts/resource_manifest.schema.json
- docs/COLLABORATION.md

## 协作要求

1. 各成员在独立开发分支工作。
2. 接口变更须通知其他成员。
3. 不擅自修改其他成员正式交付的数据。
4. 合并前执行必要测试与代码审查。
5. 不直接提交大型外部资源或敏感配置。
6. D9 联调资源通过单独交付部署。

## 待共同确认

- 契约草案正式确认。
- 三人独立克隆及运行测试。
- PR 审查和合并流程。
- main 分支保护策略。
