# Taishan V3 三人协作指南

## 仓库

https://github.com/zhouzhou07142022-dotcom/Taishan_V3

Private repository.
Initial tag: v0.1.0-d9-init

## 分支

main：稳定集成分支。
A：dev-a-culture。
B：dev-b-spatial。
C：dev-c-web。

两名协作者已接受邀请，拥有写入权限。
A/B 账号角色对应关系待确认。

## 克隆

    git clone https://github.com/zhouzhou07142022-dotcom/Taishan_V3.git
    cd Taishan_V3

各成员切换至自己的开发分支。

## 启动

根据 .nvmrc 和 package.json 配置 Node。

    npm ci
    npm run dev

## 测试

    node --test tests/state.test.mjs
    npm run build

## 日常开发

开发前检查 git status。
使用 git pull --ff-only 同步。
只暂存经过检查的负责文件。
提交格式：Dxx-MEMBER: description。

禁止直接修改 main。
禁止强制推送共享分支。
通过 Pull Request 审查后合并。

技术分支保护尚未确认。

## 网络异常

HTTP/2 framing error 可尝试：

    git config --local http.version HTTP/1.1

禁止关闭 SSL 验证。

## 每日交付

docs/MEMBER_Dxx_handover.md
docs/MEMBER_Dxx_issues.csv
tests/MEMBER_Dxx_results.csv

记录变更、版本、测试、依赖及提交 SHA。

## 待验收

A/B 独立克隆与启动。
三台电脑真实数据页面运行。
三人成员测试提交。
至少一次审查合并。
ABC 接口及地图技术确认。
