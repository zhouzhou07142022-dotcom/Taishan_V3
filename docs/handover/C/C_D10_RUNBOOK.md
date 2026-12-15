# 石刻千年 · 泰山印记 V3

## D10-C 工程运行及资源恢复指南

- 指南版本：C_D10_recovery_v1.0
- 开发分支：dev-c-web
- 建议冻结标签：v0.1.0-d10-c-complete
- 自动化验收：304/304 PASS
- 独立成员环境恢复：待验收
- 发布状态：仅限本地预览

## 1. 获取源码

从小组GitHub私有仓库取得C端开发分支。

在拥有仓库访问权限的终端中执行：

    git clone -b dev-c-web https://github.com/zhouzhou07142022-dotcom/Taishan_V3.git

    cd Taishan_V3

正式版本冻结后，优先依据已验证的D10标签获取源码。

在标签尚未创建前，不得假定该标签已经可用。

不得覆盖其他成员已有开发工程。

## 2. 开发环境

本次已验证的依赖环境：

- Node.js 24系列。
- Vite 8.4.2。
- MapLibre GL JS 6.22.0。
- Python 3.13.11为C端已测试版本。

检查环境：

    node -v
    npm -v
    python3 --version

安装锁定依赖：

    npm ci

    npm ls --depth=0

不得直接升级MapLibre或Vite依赖版本。

## 3. 本地资源恢复等级

R1用于正常打开D10探索网页与人工验收。

需要恢复：

    local_resources/d10/runtime/

共6份运行数据库文件。

R2用于完整自动化回归及后续工程开发。

除R1文件外，还需恢复：

    local_resources/d10/normalized/

    local_resources/d10/audit/C_D10_normalized_audit.json

    local_resources/d9-fixtures.json

规范化数据库共12份文件。

原始交付包、地形资源、历史日志与源码备份另行管理。

R2资源不等同于完整历史归档。

## 4. 恢复资源包

取得经过小组授权的本地资源包。

按照资源包中的相对路径恢复至项目根目录。

解压前必须检查文件路径、文件大小和SHA256。

禁止覆盖已有但内容不一致的本地资源。

不得解压来源不明的资源包。

资源包及恢复工具将在Step 10.10.4C提供。

## 5. 恢复后的完整性检查

在项目根目录执行：

    python3 - <<'PY'
    from pathlib import Path
    import hashlib
    import json

    plan = json.loads(Path(
        "docs/handover/C/C_D10_RECOVERY_PLAN.json"
    ).read_text(encoding="utf-8"))

    # R1仅验证运行资源。
    # 完整工程回归前改为R2。
    profile = "R1"

    for item in plan["resource_profiles"][profile]["files"]:
        p = Path(item["path"])
        assert p.is_file() and not p.is_symlink(), p
        assert p.stat().st_size == item["bytes"], p
        assert hashlib.sha256(p.read_bytes()).hexdigest() == item["sha256"], p
        print("VERIFIED:", p)

    print("RESOURCE RECOVERY: PASS")
    PY

所有文件校验通过后再启动开发服务器。

## 6. 启动本地开发服务

执行：

    npm run dev -- --host 127.0.0.1 --port 5174 --strictPort

保持该终端运行。

探索页面：

    http://127.0.0.1:5174/explore.html

D10数据库联调控制台：

    http://127.0.0.1:5174/d10-test.html

运行数据清单：

    http://127.0.0.1:5174/__d10_runtime/manifest.json

正确的数据清单应返回JSON，而不是HTML。

如果5174端口已被占用，先确认是否为正确的开发服务。

不要同时启动多个相互冲突的Vite服务。

## 7. 默认运行结果

| 指标 | 全域目录 | 专题目录 | 原刻候选 |
|---|---:|---:|---:|
| 目录记录 | 1214 | 913 | 859 |
| 地图资格 | 1167 | 890 | 838 |
| 关联景点 | 103 | 63 | 62 |
| 坐标组 | 70 | 46 | 45 |
| 可靠参照高程 | 882 | 671 | 632 |

初始研究范围为专题目录central。

统计复核前应重置所有筛选条件。

地图位置为景点参照位置，并非单体实测坐标。

## 8. 自动化回归测试

恢复R2资源，并完成资源完整性检查。

在另一个终端执行：

    node --test tests/*.test.mjs

预期结果：

    tests 304
    pass 304
    fail 0
    cancelled 0
    skipped 0
    todo 0

不得通过删除测试或吞掉异常获得通过结果。

新运行的测试日志应另行保存，
不得覆盖历史技术基线所引用的日志。

## 9. 数据库重新构建

仅在需要更新或完整重建数据时执行。

先依据原始交付文件清单、
数据来源审计及数据转换脚本准备全部上游输入。

原始交付包必须通过SHA256验证。

保留旧数据库及审计证据。

在独立工作副本中执行：

    python3 scripts/integration/build_d10_dataset.py

完成规范化数据库审计后，再执行：

    python3 scripts/integration/build_d10_runtime.py

必须使用经过验证的输入目录及审计文件。

单纯获得R1或R2资源不保证具备完整上游重建条件。

不要在已经通过验收的冻结环境中直接覆盖数据。

## 10. 生产构建与预览隔离

执行：

    npm run build

当前正式首页构建结果位于：

    dist/

Explorer仍属于独立本地开发预览。

正常生产构建不包含Explorer和D9/D10联调测试页。

不得将local_resources直接复制到dist或public。

不得将生产首页构建通过解释为正式网站已发布。

## 11. 常见问题排查

### 11.1 数据加载返回HTML

若出现UNEXPECTED_HTML或Unexpected token '<'：

- 检查是否打开正确的5174端口。
- 检查vite.config.mjs是否存在。
- 检查runtime/manifest.json是否存在。
- 检查/__d10_runtime/manifest.json是否返回JSON。
- 必要时停止旧服务后重新启动正确的Vite服务。

### 11.2 数据哈希不一致

停止使用对应资源。

依据资源清单恢复正确版本。

不得通过修改清单哈希掩盖文件损坏。

### 11.3 自动化测试失败

记录完整终端输出。

检查是否恢复R2资源、
依赖版本是否正确以及是否存在源码修改。

### 11.4 二维地图无法显示

检查浏览器WebGL支持、Worker加载及控制台错误。

保留浏览器版本、错误日志与截图。

三维工作区尚未接入真实三维地形。

### 11.5 构建文件体积警告

目前存在超过500 kB的构建体积警告。

该警告已记录为后续性能优化事项。

不得仅通过提高告警阈值宣称优化完成。

## 12. 小组人工验收

根据以下交付文件执行：

    docs/handover/C/C_D10_UAT_CHECKLIST.md

    docs/handover/C/C_D10_UAT_MAP_CASES.json

    docs/handover/C/C_D10_UAT_EXECUTION_GUIDE.md

共规划96项人工验收任务。

当前人工验收仍为PENDING。

A、B成员独立恢复环境并提交验收记录。

C成员提供工程支持及缺陷修复。

## 13. 安全与数据发布边界

当前仅允许本地预览。

开发服务器默认绑定127.0.0.1。

原始交付资源、内部审计、运行数据库、
未经授权的主题及媒体不得擅自公开。

不得使用git add -f将受保护资源强制纳入Git。

不得未经小组确认合并main或发布游客端网站。

## 14. 恢复验收标准

R1通过条件：

- 源码与依赖正确。
- 六份运行资源完整。
- D10数据清单正确返回JSON。
- Explorer及联调控制台正常打开。
- 默认专题统计正确。

R2通过条件：

- R1全部条件满足。
- 完整回归所需资源恢复。
- 304项持久化测试全部通过。
- 正式首页构建成功。
- 发布资源隔离规则保持有效。

独立成员恢复尚未执行。

实际验收结果由小组成员记录，
不得提前将恢复状态标记为PASS。
