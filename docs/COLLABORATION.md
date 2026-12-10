# Taishan V3 Git Collaboration

## 分支管理

- main：正式稳定版本，由C负责集成。
- dev-a-culture：A成员文化模块开发。
- dev-b-spatial：B成员空间模块开发。
- dev-c-web：C成员前端及可视化开发。

## 目录职责

A成员：
- modules/culture/
- data/culture/
- data/inscriptions/
- assets/images/
- assets/rubbings/
- docs/handover/A/

B成员：
- modules/spatial/
- data/spatial/
- assets/terrain/
- docs/handover/B/

C成员：
- src/
- styles/
- modules/visualization/
- docs/contracts/
- docs/handover/C/
- index.html
- package.json
- vite.config.js

公共目录及跨模块修改需要提前沟通。

## 日常开发流程

1. 在自己的开发分支工作。
2. 同步主分支的最新稳定成果。
3. 完成开发并进行本地测试。
4. 提交代码和对应交接文档。
5. 推送到远程仓库。
6. 创建Pull Request。
7. 由C负责检查、测试和合并。

## 提交消息格式

D阶段-成员: 修改内容

例如：

- D9-C: initialize project
- D10-A: add cultural metadata
- D10-B: add terrain resources

## 注意事项

- 不直接修改远程main分支。
- 不提交node_modules和dist。
- 不提交密码、Token及其他密钥。
- 大型地形及高清媒体资源单独管理。
- 不强制推送覆盖其他成员成果。
- 不修改或删除历史冻结工程。
- 未经核实的数据不得作为正式成果发布。
