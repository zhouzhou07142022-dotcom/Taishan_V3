# 泰山印记 V3 · 工程运行指南

## 1. 开发环境

- Node.js：24.x
- npm
- Git
- Vite

## 2. 安装依赖

```bash
npm ci
```

## 3. 启动开发服务器

```bash
npm run dev
```

访问终端显示的本地地址。

## 4. D9 联调资源

从 C 成员获取真实测试样本：

d9-fixtures.json

放置到工程根目录下：

local_resources/d9-fixtures.json

该目录受 .gitignore 管理，不随仓库自动下载。

联调资源缺失时，Vite 可能返回 HTML，
进而导致 JSON 解析失败。

## 5. D9 联调控制台

开发服务器默认端口为 5173 时：

http://localhost:5173/d9-test.html

实际端口以 Vite 终端输出为准。

## 6. 状态测试

```bash
node --test tests/state.test.mjs
```

D9 验收基线：22 项通过。

## 7. 生产构建

```bash
npm run build
```

构建输出目录：

dist/

D9 测试控制台不属于正式首页生产构建入口。

## 8. 版本协作

A：dev-a-culture

B：dev-b-spatial

C：dev-c-web

集成主分支：main

## 9. 数据原则

以正式数据交付为准，不虚构历史资料、
碑刻身份、空间位置或高程。

参照景点位置与碑刻精确位置必须严格区分。
