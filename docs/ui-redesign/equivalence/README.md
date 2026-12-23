# 等价收口证据（A 阶段）

> 2026-12-23；`feature/ui-redesign`；1440×920、DPR 1、Edge 无头；隔离副本 `outputs\_ui-token-e2e`（验证后清理）。
> 判读与验收对照见 `..\07-界面令牌层与等价收口.md`。

| 文件 | 内容 |
| :-- | :-- |
| `before\`、`after\` | 同一脚本、同一状态、令牌化前后各 7 张 PNG：01 初始、02 预览、03 修改、04 批注编辑、05 工具抽屉、06 提案抽屉、07 并入 |
| `before\meta.json`、`after\meta.json` | 捕获时间、视口、状态序列、JS 错误（均为空） |
| `summary.json` | 机器可读结论：每状态 PNG 是否一致、像素差异、元素数、计算样式差异元素数、前后计算样式 JSON 的 SHA-256、瞬态说明 |
| `quality-gates.txt` | `ruff`、`pytest 343 passed`、`node --check app.js` |

说明：每状态原始计算样式 JSON（约 1.4 MB）在记录 SHA-256 后已从库内删除；结论是 7 状态 PNG 逐字节一致、每状态 905–916 元素的计算样式 0 差异。重复捕获中 02 预览的提案徽标圆点曾出现 13–14 像素抗锯齿瞬态差异，同代码再复跑逐字节一致，`summary.json` 有记录。
