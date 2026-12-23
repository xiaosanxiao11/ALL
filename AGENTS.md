# AAL

本目录为 `D:\ZHULEIYANG\AAL`。

> 建筑方案文本编排工具：页规格 → 预览 → 人工干预 → InDesign 原生出件 → 回读校验。文档以中文为主；目录按一般工程项目组织，不沿用强排脚本的 `00_`、`规则\`、`台账\` 约定。上级约定见 `..\AGENTS.md`，本区只做编排、不做正文创作。

## 先读哪里

| 要什么 | 读 |
| :-- | :-- |
| 项目总览（用户入口） | `README.md` |
| 新会话开工第一步 | `docs\交接-2026-12-23.md` → `docs\当前版本.md` → `docs\目标基线.md` → `docs\工作台账.md` §一 |
| 当前版本、怎么用、如何验收 | `docs\当前版本.md` |
| 现在做到哪、待定事项、待修项 | `docs\工作台账.md`（v0.x 历史在 `docs\archive\工作台账-v0.x-至2026-12-22.md`） |
| 目标基线（定位、北极星、非目标、单线阶段门） | `docs\目标基线.md`；旧重整方案在 `docs\archive\重整方案-2026-12-17.md` |
| 历史阶段文档（M1～M6、旧交接） | `docs\archive\` |
| 外部产品、开源项目、工程案例 | `docs\方案与工程实例.md` |
| 技术路线、页规格、预览与干预 | `docs\技术路线与可行性.md` |
| Harness 讲义要点（历史） | `docs\archive\讲义要点.md` |
| UI 设计／设计令牌资料 | `references\设计令牌试点手册\解包\design-tokens-pilot-handbook-v1.1\00_README.md` |
| 变更与教训 | `CHANGELOG.md`、`docs\经验沉淀.md` |
| 外部讲义原文 | `references\外部讲义\docs\zh\index.md` |

## 目录

| 路径 | 放什么 |
| :-- | :-- |
| `docs\` | 入口：当前版本、目标基线、台账、交接；参考：技术路线、契约清单、经验、方案实例、项目简报；历史在 `docs\archive\` |
| `docs\archive\` | 历史阶段文档，只作追溯 |
| `project.json` | 默认项目上下文清单（`AAL_PROJECT` 可换） |
| `references\` | 外部资料；`外部讲义\` 为只读快照 |
| `scripts\` | 可复现的辅助脚本，如 `更新讲义.py`；旧 M2 链在 `scripts\archive\m2\` |
| `src\aal\` | 编排核心（theme／pagespec／layout／preview／docdoc／annotate／project） |
| `src\aal_ui\` | 图形工作台（index.html／app.css／app.js／server.py／启动工作台.py） |
| `tests\` | 后续测试与校验脚本 |
| `inputs\` | 项目输入，按项目代号分目录，只进不改 |
| `outputs\` | 预览、页规格、产物、验收报告 |
| `CHANGELOG.md` | 逐次变更记录 |
| `README.md` | 用户入口与文档导航 |

## 硬约束

1. 主路线为页规格驱动的双后端：同一页规格先出 HTML／SVG 预览，人工审批后由 InDesign ExtendScript 出原生对象。
2. CUA 不作主路线或验收前提：本机 Windows 10 LTSC 2019 build 17763，CUA 需要 19041；改用 COM／ExtendScript。
3. 不在已打开的 `.indd` 上跑自动化，也不覆盖既有工作文件；一律在副本上操作，另存新件。
4. 不让 AI 写正文、补造数据或伪造依据；正文与数据来自项目输入，AI 只编排、报缺口。
5. 预览与最终 InDesign 共用同一份页规格与规则，不各写一套；差异按缺陷处理。
6. PPT／PDF／Univer 置入只作底稿；最终交付必须是可编辑 `.indd`＋PDF＋校验报告。
7. 输出到本区以外（项目 `05_文本文件\` 等）须经用户逐次明确同意。
8. 未跑通不标「已验证」；以命令结果、回读记录、预览截图为准。
9. 不手改 `references\外部讲义\`；用 `scripts\更新讲义.py` 整体更新。

## 常用命令

```powershell
$py = "D:\Python\python.exe"   # 装有 pytest／ruff／Pillow；dsh-runtimes 内置 python 无 pytest
& $py "AAL\scripts\更新讲义.py"           # 只查上游，有更新退出码 2
& $py "AAL\scripts\更新讲义.py" --apply   # 有更新则整体替换快照

# 图形工作台（须独立进程，挂 job 会随任务结束被杀）
Start-Process -FilePath $py -ArgumentList @("-X","utf8","src\aal_ui\启动工作台.py")

# 质量门
& $py -X utf8 -m ruff check src scripts tests
& $py -X utf8 -m pytest tests -q
```

## 工作方式

1. 手动驱动：一次只推进一个目标，做完即停交验收单；不自动进入下一目标、不自动重试；定时任务仅限用户明确指定的。
2. 改规则性文档前，先说明改哪几个文件、改什么，获准再动。
3. 每次收尾：`CHANGELOG.md` 加一行、`docs\工作台账.md` 更新；长会话另存一份会话记录到 `docs\`。
4. 结论先于依据；只报差异与异常；外部结论注出处与日期，未核实写「待核」。
5. 提交、分支与合并（2026-12-23 晚用户同意补入；取代 16:40 定时收账及旧“阶段内固定当前分支”口径）：
   - 分支命名：`<阶段>/<批次>-<主题>`，小写与连字符，如 `s3/r1-review-mainline`、`s3/r2-grid-feedback`、`s4/whole-book-dry-run`；每批开工先 `git switch main` → `git pull --ff-only origin main` → `git switch -c <分支>`；同一时段只一条活跃代码分支；阶段门与批次对应关系见 `docs\目标基线.md` §五。
   - 分支内提交：按可独立回退的逻辑单元提交（如 `feat(ui): …`、`test(ui): …`、`docs(…)`）；不按天随意提交，不把整批压成一笔；代码、测试、证据与对应文档同笔或相邻提交；开工先拉取，开发中 `git push -u origin <分支>` 供另一台机器接力。
   - 验收与合并：用户确认该批通过后，`git switch main` → `git pull --ff-only origin main` → `git merge --no-ff <分支> -m "merge: …"`；合并前 `ruff check src scripts tests`、`pytest tests -q`、`node --check src\aal_ui\app.js`、对比度审计通过（UI 类批次另经用户实际点击验收）；合并后在 `main` 重跑四项质量门，并以一笔 `docs(governance): …` 回填合并 hash、时间与测试结果到 `CHANGELOG.md` 与 `docs\工作台账.md`，再 `git push origin main`。
   - 回滚与清理：已推送的合并用 `git revert -m 1 <merge-hash>`；历史分支保留到阶段关闭，不 force-push；不在 `main` 直接改代码（纯文档规划／台账／反馈归档在没有活跃代码批次时可直接提交 `main`，有活跃批次时跟随该批分支提交）。
   - 历史分支不改名：`feature/ui-redesign`、`chore/ui-s2-closeout`、`variant/light` 保留原名备查；新阶段一律使用新命名。原机下班即关机，原 16:40 定时任务不再触发提交、不反复提交，也不再作为提交方式（旧任务 id 仅备查：`schedule-a2ceb713-13a0-4c2a-a660-5c0cd5ea8904`）。本机（`qq402`）DSH 默认 `git` 为 niugit（无凭据管理器，`git push` 会报 `could not read Username`）；推送改用标准 Git `D:\Git\Git\cmd\git.exe`（Git Credential Manager 已登录 GitHub 并存凭据，2026-12-23 晚实测推送成功）。
6. `v1.0.0` 及此前阶段以功能打通为准，不以美观度验收（2026-12-23 用户提醒）；版面只查有无重大错误。S2 后的 v1.x 强化阶段新增“美观”北极星，视觉风格与主题化（包豪斯方向）在 S3-R5 做（见 `docs\目标基线.md` §三／§五）。
7. 单线推进（2026-12-23 用户定）：同一时段只允许一条活跃工作分支、一个目标；本阶段收尾后再开下一阶段，不并行多条。阶段门见 `docs\目标基线.md` §五；当前进度见 `docs\工作台账.md` §一 与 `docs\交接-2026-12-23-本机.md`。

## 上下文与输出

> 2026-12-18 用户同意「只做不降智的操作」后落为规则。属工作方式，不改 DSH 配置；不得以省 token 为由省略复核、回读或验收判据。

| 项 | 约定 |
| :-- | :-- |
| 压缩 | 维持 save-token 现状；不主动开启自动摘要联动，不手动 `/compact`，不新增压缩或记忆插件。 |
| 读文件 | 新会话仍先读当前版本与台账；同一会话内同一文档、代码只整读一次，重读先检索定位再用 `offset`／`limit`；`read` 输出不经 save-token 压缩。 |
| 图与日志 | 同一截图不重复读，只为必须目检的版本出图；工具返回只取汇总、统计与失败项，大 JSON、pytest、InDesign 日志不整段回显，需明细时按字段或行号取。目检、回读、校验的规格不降。 |
| 会话边界 | 在可独立验收的交付边界换会话，不按固定步数切。每个 v0.2.0 子项开工先立一屏锚点：目标一句话、验收标准、硬约束（含禁止项）、已定决策、关键文件路径、未决问题；收尾写回 `docs\工作台账.md` 与 `CHANGELOG.md`。 |
| 推理档位 | 仅台账、`CHANGELOG.md`、格式类机械收尾可降 effort；缺陷修复、判据校验、出件回读保持高。 |
| 输出 | 结论先行，只报差异与异常，不重述已贴内容。 |
