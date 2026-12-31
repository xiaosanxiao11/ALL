# AAL

目录：`D:\ZHULEIYANG\AAL`。

建筑方案文本自动编排工具：**页规格 → 预览 → 人工干预 → InDesign 原生出件 → 回读校验**。只做编排，不做正文内容创作；正文与数据来自项目输入。

本目录是 D:\ZHULEIYANG 下的独立子项目，内部按一般工程项目组织：`docs\` 放中文文档，`references\` 放外部资料，`src\` 放源码，`scripts\` 放辅助脚本，`tests\` 放测试，`inputs\`／`outputs\` 放项目输入与产物。

## 从这里开始

| 想了解什么 | 打开 |
| :-- | :-- |
| **图形工作台（当前主要交付）** | 桌面快捷方式「AutoAtlasLayout」或双击 `启动AAL工作台.cmd` |
| 新会话开工第一步 | `docs\交接-2026-12-23.md`（再读 `docs\当前版本.md`、`docs\目标基线.md`、`docs\工作台账.md` §一） |
| 当前进度、待定事项、待修项 | `docs\工作台账.md`（现行；v0.x 历史在 `docs\archive\工作台账-v0.x-至2026-12-22.md`） |
| 目标基线与版本路线（定位、北极星、单线阶段门） | `docs\目标基线.md`；旧重整方案在 `docs\archive\重整方案-2026-12-17.md` |
| 历史归档（M1～M6 判据、旧交接） | `docs\archive\` |
| 外部产品、开源项目与工程实例 | `docs\方案与工程实例.md` |
| 技术路线、页规格、预览与干预设计 | `docs\技术路线与可行性.md` |
| Harness 讲义要点（历史） | `docs\archive\讲义要点.md` |
| UI 设计／设计令牌资料 | `references\设计令牌试点手册\解包\design-tokens-pilot-handbook-v1.1\00_README.md` |
| UI 重设计前置评审包（S2，2026-12-23） | `docs\ui-redesign\README.md` |
| 新机依赖与环境清单（2026-12-23） | `DEPENDENCIES.md`、`requirements-dev.txt` |
| 变更记录与踩坑经验 | `CHANGELOG.md`、`docs\经验沉淀.md` |
| 外部讲义原文（中文） | `references\外部讲义\docs\zh\index.md` |

## 图形工作台

独立桌面窗口（pywebview ＋ WebView2），Ant Design 界面，三段式：**生成 → 修改 → 并入**。

| 项 | 内容 |
| :-- | :-- |
| 启动 | 桌面「AutoAtlasLayout」快捷方式（`Ctrl+Alt+Shift+A`）、`启动AAL工作台.cmd` 或 `python src\aal_ui\启动工作台.py`；界面测试用 `启动AAL工作台.cmd --browser`（默认浏览器打开 `http://127.0.0.1:8770/`，改 `app.css`／`app.js` 后刷新即生效，刷新不保留当前页） |
| 窗口 | Windows 原生标题栏，标题 `AutoAtlasLayout`（英文全写、无空格） |
| 图标 | `assets\brand\final\AAL.ico`（D2c 墨底 + 56 px 明黄亮框）；明亮配色变体在 `variant/light` 分支 |
| 后端 | `src\aal_ui\server.py`，只绑 `127.0.0.1`，路径限制在工作区内 |
| 复用 | 生成预览、批注写回、`aal.py build`／`verify`，不重复实现排版逻辑 |
| 块网格编辑 | 左侧页面结构双击块，按提示输入 `col,span,row,rows`；服务端校验后写 `workdir\spec-编辑后.json`，非法网格不落盘，并自动刷新预览与指标 |
| 页计划基础 | 左侧选中页后可用「复制页」「删除页」「上移页」「下移页」；复制页在相邻位置生成 `B-01-2` 等新页，删除页至少保留一页；移动只限同节内相邻页；只改页规格副本，成功后自动刷新预览 |
| 块文字编辑 | 左侧单击选中块后点「改字」；含 `items` 的块按序号选择文字项，图框改 `caption`，含块级 `text` 的块（如 conclusion）直接改；写副本并刷新预览 |
| 恢复原规格 | 工具栏「恢复原规格」经确认后丢弃页规格副本编辑，按当前项目清单重新写出原始页规格副本并刷新预览；原输入件不改 |
| 差异对比 | 工具栏「差异」查看当前页规格副本与项目原规格的 unified diff 及 ＋／− 行数，只做文本展示，不修改文件 |
| 源码 | `src\aal_ui\`（`index.html`／`app.css`／`app.js`／`server.py`／`启动工作台.py`） |

## 项目上下文

默认读根目录 `project.json`（`schema_version: 1`）：`name`、`spec`、`outline`、`tokens`、`workdir`、`notes`，路径一律相对工作区根。换项目不改代码：复制清单并改路径；启动工作台前用环境变量 `AAL_PROJECT` 指定其他清单，或运行时提交 `POST /api/context {"manifest": "<清单的相对路径>"}`。工作台派生的脚本子进程通过 `AAL_TOKENS` 使用当前上下文令牌。

默认 `outline` 指向结构化 `inputs\样本_滨海新区中试基地\00_目录大纲.json`（唯一事实源）；同名 Markdown 保留为可读原稿／适配格式。转换与编辑用 `scripts\大纲编辑.py`：`convert <md> <json>`、`rename-chapter`／`rename-section`、`move-chapter`／`move-section`；编辑只接受 JSON，成功后 `revision+1`。

工作台文档信息条右上角的「项目」按钮打开项目建档／切换对话框：可把当前页规格、大纲、令牌与工作目录保存为 `projects\<项目 ID>.json` 并立即切换，也可从下拉列表切换已有项目。建档只写清单并创建 `workdir`，不复制输入件。

## 项目边界

- 最终交付必须是可编辑 `.indd` ＋ PDF ＋ 校验报告；PPT／PDF 置入只作底稿。
- 预览与最终 InDesign 共用同一份页规格与规则，不各写一套。
- 本机 CUA 不可用（Windows 10 LTSC 2019 build 17763 低于 19041 门槛），主路线用 InDesign COM／ExtendScript。
- 不在已打开的 `.indd` 上跑自动化，也不覆盖既有工作文件。
- 输出到本目录以外须经用户同意。

以上仅为摘要；完整约束以 `AGENTS.md`、`docs\当前版本.md` 为准。

## 讲义更新

```powershell
$py = "C:\Users\Administrator\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
& $py "AAL\scripts\更新讲义.py"           # 只查上游，有更新退出码 2
& $py "AAL\scripts\更新讲义.py" --apply   # 有更新则整体替换快照
```

讲义快照放在 `references\外部讲义\`，只读，不手改。
