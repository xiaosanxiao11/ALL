# 变更日志

> 追加式，只增不改。

| 日期 | 变更 | 依据／产出 |
| :-- | :-- | :-- |
| 2026-12-15 | 新建 `自动化文本插件\` 子工作区：目录页、交接文档、目标清单、工作台账、参考资料与讲义镜像；更新讲义脚本 `scripts\更新讲义.py` | 用户要求单开工作区；讲义参考 `learn-harness-engineering` |
| 2026-12-15 | 讲义整库拉取到 `references\外部讲义\`（commit `fe2c4ebd...`）；根 `AGENTS.md` 增路由与目录行；`00_Rules\00_Index.md` L3b 说明补本区 | 用户要求本区作为与 `强排脚本\` 同级的特殊区域 |
| 2026-12-15 | 目录改为常规工程结构：`docs\`、`references\`、`scripts\`、`src\`、`tests\`、`inputs\`、`outputs\`，根目录只留 `AGENTS.md`、`CHANGELOG.md` | 用户要求内部文件架构按一般工程项目，不照搬 `强排脚本\` |
| 2026-12-15 | 增根 `README.md` 作为用户入口（中文）；`AGENTS.md` 指向 README；`references\README.md` 只留外部资料索引 | 用户要求交付使用的文档以中文为主 |
| 2026-12-15 | 工作区改名：`自动化文本插件\` → `自动化图册排版\`；英文名 Auto Atlas Layout（AAL）；根 `AGENTS.md` 与 `00_Rules\00_Index.md` 同步改引用 | 用户要求改名 |
| 2026-12-15 | 用户定样本与重排要求：样本 `2026年12月6日_中试基地.idml`（用户自编）、几何沿用样本、主题色／风格／文字均改；复制样本与目录大纲到 `inputs\样本_滨海新区中试基地\` | 用户指令 |
| 2026-12-15 | InDesign 2019 COM 最小实测通过：`New-Object -ComObject InDesign.Application` 可连（v14.0.1.209），`DoScript` 可用，新建文档／读数／关闭不保存成功；`outputs\实测\indesign_probe.txt`、`com_probe.log` | 交接计划第二步；只新建文档，未开已有文件 |
| 2026-12-15 | 样本 IDML 解析脚本与产出：`scripts\解析IDML.py`、`提取版面.py`、`导出正文.py`；实测页面 121、对象 1495、正文 453 块；边距 15/15/20/15、版心 385×267、12 栏×4 行、y=38/259 分界与规则 04 一致 | 为页规格与页型取实测口径 |
| 2026-12-15 | M1 最小闭环：`src\aal\{theme,pagespec,layout,preview}.py`，`inputs\页规格\spec-m1.json`（2 页，12×4 网格三段式），`scripts\生成预览.py`、`回测预览.py`、`批注写回.py`；产出 `outputs\M1预览\预览.html`、`预览.pdf`、`排布指标.json`、`回测.json`（溢出 0）；批注写回差异 `spec-m1-修订.diff.md` | 用户同意按计划推进；规则 04 §一／§二 |
| 2026-12-15 | 全局约定增链接写法一条：本地文件与图片链接目标写盘符绝对路径（`D:/...`），盘符前不加 `/`；禁用 `/D:/...`、`file:///D:/...`；发送前逐条检查 | 用户纠正：`</D:/...>` 导致“文件不存在” |
| 2026-12-15 | 用户同意新增 **M1.5 版式系统**（在 M1 与 M2 之间，编号 M2～M6 不动）：主题色提升为项目级令牌；页眉页脚、角标形式、章隔页、目录页由 AI 随项目生成；一致性校验 | 用户补充排版统一性要求；建议获准 |
| 2026-12-15 | M1.5 实现：`inputs\令牌\tokens.json`；`src\aal\theme.py` 加 `load_tokens()/hue_audit()`；`src\aal\docdoc.py`（目录大纲解析、目录页、章隔页、角标、页脚、audit）；`preview.py` 加 `render_document`；脚本 `生成文档预览.py`、`校验版式系统.py`、`回测文档预览.py` | 令牌＋版式系统落盘 |
| 2026-12-15 | M1.5 验收：文档 16 页（目录 1＋章隔页 13＋正文 2）；一致性 ERR 0（色相 3 族、角色 10 种统一、目录 13 章/66 节勾稽、页 id 唯一）；回测元素 147、溢出 0 | `outputs\M1.5版式系统\一致性校验.md`、`文档回测.json` |
| 2026-12-15 | 修 M1.5 角标重叠：页规格 `mark` 与母版角标同位置。定为「页规格含 mark 供独立预览；文档级渲染跳过块内 mark、由母版角标绘制」，标题带高度仍由 mark 占位；审计增「页规格节号与母版角标一致」；spec-m1 升 v1.4 | 用户截图指出左侧两个 1.2 重叠 |
| 2026-12-15 | 用户确认开始 M2；目录页 3 栏保留、角标左上暂定（第一遍测试少考虑美观） | 用户指令 |
| 2026-12-15 | M2 出件：`scripts\生成出件数据.py`、`出件M2.jsx`、`生成出件脚本.py`、`校验M2.py`；InDesign 2019 副本 `outputs\M2实测\中试基地_M2.indd`（2 页、8 个 AAL 段落样式、6 个 AAL 色板、18 正文项、2 结论矩形、6 角标项）；回读 `回读.json`；校验 **ERR 0**、溢出 0 | 同一页规格驱动 InDesign 原生出件 |
| 2026-12-15 | M2 重跑一致性：同规格重跑两次对比回读，diff 字段 0；`.indd` 可重开；InDesign 导出 `M2_p1.png`、`M2_p2.png` | 验收判据 10、11 |
| 2026-12-15 | 用户同意进入 M3；新增 `scripts\干预写回.py`（目录层/页计划层/块层写回，只改副本）、`校验M3.py`、`校验M3重跑.py`；输入 `inputs\干预\m3-干预.json` | 三层干预闭环 |
| 2026-12-15 | M3 验收：5 条干预（目录 2、页计划 1、块 2）生效，目录改名联动页规格 title，重跑两次与首次逐字节一致；产出 `outputs\M3干预\spec-干预.json`、`目录大纲-干预.md`、`干预差异.md`、`校验报告.md`、`重跑校验.md`；干预后预览与出件数据可再生成 | 判据 ERR 0 |
| 2026-12-15 | 用户同意进入 M4；新增第 1 章规格 `inputs\页规格\spec-ch1.json`（8 节 8 页）；`docdoc.build` 增 `with_page_numbers` 回填目录页码，`toc_page` 增页码块，预览支持右对齐 | 单章验收 |
| 2026-12-15 | M4 出件：`scripts\生成M4出件数据.py`、`出件M4.jsx`、`校验M4.py`；InDesign 副本 `outputs\M4验收\中试基地_M4_第1章.indd`（10 页：目录＋章隔页＋8 正文页）；PDF 10 页 420×297 mm；回读 **ERR 0**、溢出 0、链接 0 | 一章全页出件 |
| 2026-12-15 | M4 验收：目录页码 3～10 与正文页序一致；章隔页（01＋章名＋主色线）；17 个 AAL 样式；`.indd` 可重开；浏览器回测 80 项＋文档 125 元素溢出 0 | 判据 10 条全部通过 |
| 2026-12-15 | M4 独立复核：重跑 `校验M4.py` ERR 0；`.indd` 重开 10 页/124 故事/0 溢出/420×297；样式 15 个全部实际使用；PDF 4 字体子集全嵌入（此前记为「未做」，已补核） | 会话切源后核对 M4 真实性 |
| 2026-12-15 | M5 工具化开工：新增 `scripts\aal.py`（统一 CLI，10 个子命令）、`scripts\运行出件.ps1`；运行日志落 `outputs\_运行日志\` | M5 目标 |
| 2026-12-15 | M5 卡点：`build` 报 `WinError 2`；查实本机**仅 PowerShell 5.1、无 pwsh 7**，而 `aal.py` 写死 `"pwsh"`；`-ExecutionPolicy Bypass` 可绕过 Restricted（已实测） | 待新会话修复 |
| 2026-12-15 | 上下文将满，新增 `docs\交接文档-2026-12-15.md`（阶段状态、M5 根因、踩坑 10 条、环境硬事实、下一步）；台账与原交接文档加续接入口 | 会话交接 |
| 2026-12-15 | 工具链补齐：pip 装 fonttools／pikepdf／pdfplumber／pytest／ruff（中科大镜像，31 秒）；pip 默认源配为 USTC（装包从 78 秒降到 1.1 秒） | 用户要求配镜像源 |
| 2026-12-15 | 新增 `pyproject.toml`（ruff 规则集＋pytest 配置）、`.vscode\settings.json`（解释器／JSX 关联／排除 outputs）；VS Code 装 Python＋Pylance＋Ruff 扩展 | 开发环境 |
| 2026-12-15 | 新增 `tests\test_regression.py`（16 项回归用例，锁定 M1～M4 判据）；全绿 | 回归保护 |
| 2026-12-15 | ruff 清零：修 4 处未用导入、3 处非法转义、2 处未用变量（`preview.py` 的 `n_text`、`cx`）；B905 因涉及 zip 截断语义，配置豁免不改代码；修后 M4 校验回归 ERR 0、预览与回测正常 | 静态检查 |
| 2026-12-15 | 更正：M4 的 PDF 字体**4 个子集全部嵌入**（此前用 pikepdf 顶层查 FontDescriptor 误判为未嵌入，实为 Type0/CIDFontType0 的 FontFile3 在 DescendantFonts 上） | pikepdf 深度核查 |
| 2026-12-15 | 修 M5 `build`：`aal.py` 改用 PowerShell 绝对路径（`%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe`）＋`-ExecutionPolicy Bypass`；新增 `ps_exe()` 兜底查找 | 交接文档 §九 第 1 步 |
| 2026-12-15 | 修 M5 冷启动假成功：新增 `com_ready()`／`wait_com_ready()`，进程出现后再等 COM 可建对象（此前 DoScript 报「模态对话框或警告启用」） | 冷启动实测 |
| 2026-12-15 | 修 M5 失败误报成功：`do_build()` 改以出件日志含 `RESULT=OK` 判定，替代「回读文件是否存在」（目录残留旧 `回读.json` 会误判） | 构造失败场景实测 |
| 2026-12-15 | 新增 `scripts\关闭目标文档.ps1`；`do_build()` 出件前释放上次占用的目标 `.indd`（路径精确匹配；有未保存改动则返回 3 并停止，不丢弃改动） | 连跑两轮实测 |
| 2026-12-15 | M5 验收通过：冷启动 `build`＋`verify` 31 秒 ERR 0；连跑两轮 49 秒两轮均 0；回归 16 项全绿、ruff 0 告警；补 `docs\目标清单.md` §八 M5 判据 8 条 | `outputs\_运行日志\m5_acceptance.txt` |
| 2026-12-17 | M6 开工：定第二页型为「图文分栏页（左文右图）」，取自样本 seq 42/43/46/47 实测；M6 做 A 档（图框占位，不置真实图片）；批注 UI 定为 B 方案（本地服务），排在第二页型全流程之后 | 用户 2026-12-17 三项决定 |
| 2026-12-17 | 新增图框页型链路：`theme.vband_range()`（按 GUIDE_Y 分界带取纵向范围）；`layout._figure_block()`（横向栏网格＋纵向分带＋图注反算）；`pagespec` 增 figure 校验；`preview` 渲染图框占位与图注；`生成M4出件数据.py` 增 figure-frame 矩形与 `AAL/图注` 样式；`出件M4.jsx` 出无填充描边图框 | 页型 B 全链路 |
| 2026-12-17 | 修 `build` 相对路径静默失败：ExtendScript `new File()` 不认相对路径，DoScript 无异常、无文档、无日志；`aal.py` 与 `生成出件脚本.py` 一律转绝对路径 | 页型 B 首次 build 实测 |
| 2026-12-17 | `校验M4.py` 参数化：章号/章名改从大纲解析、正文页数按页规格 sheets 数，不再写死「01」「8 页」；新增图框数量与几何校验 | M6 换章后可复用 |
| 2026-12-17 | 修图注位置与漏测：图注改为 `.blk` 同级元素（否则被 overflow 裁掉或偏移进框内）；`回测预览.py` 补测页面级 `.item`，图注纳入溢出回测 | 预览截图核验 |
| 2026-12-17 | M6 第二页型验收：冷启动 `build`＋`verify` 25 秒 ERR 0；5 页（目录＋章隔页＋3 正文）；图框 3 个回读几何一致；溢出 0、链接 0；预览回测 24 项溢出 0；回归 22 项全绿（新增 6 项）、ruff 0 告警；M4 复核仍 ERR 0 | `outputs\M6通用性\` |
| 2026-12-17 | 批注 UI（B 方案）落地：新增 `src\aal\annotate.py`（面板 CSS/HTML/JS，字符串替换注入）、`scripts\批注服务.py`（127.0.0.1 本地服务，GET/POST `/api/notes`、`/api/spec`）、`aal.py annotate` 子命令 | 用户定 B 方案 |
| 2026-12-17 | 批注 UI 实测：页面注入、读/写批注、规格查询四端点正常；非法 action 返回 400 拦截；服务写出的 `notes.json` 可被 `批注写回.py` 直接消费（replace 生效）；浏览器交互实测点选→加批注→批准→保存 POST 全通 | `outputs\M6通用性\UI_批注界面.png` |
| 2026-12-17 | 修批注面板两处缺陷：①「批准本页」无块坐标导致无角标，改为页面级角标；②选中提示多一个闭合 `</div>` 导致结构错乱 | 浏览器实测 |
| 2026-12-17 | 回归补 4 项批注用例（注入不破坏预览、% 号不走格式化、动作与写回白名单一致、校验规则），共 26 项全绿 | `tests\test_regression.py` |
| 2026-12-17 | 修「图与字叠加」：页规格 B-01～B-03 的 band 块 `span=12` 铺满全宽，压到右侧图框（x 215–405）。样本 seq 43 实测标题栏为 x 20→210（宽 190 mm＝6 栏），改为 `span=6` | 用户截图报告 |
| 2026-12-17 | 加两道防漏：① `layout.grid_layout()` 增图框与其余块的实际矩形重叠检测（原检测只比格坐标，图框登记行 (1,2,3) 与 band 的 row 0 不相交故漏过）；② `校验M4.py` 增「文字压图」判据，按回读几何比对 | 同类缺陷复发 |
| 2026-12-17 | 修 band 格高不足：改 `span=6` 后 B-02 标题栏需 66.8 mm 超格高 63 mm，`note` 末行被裁。band 改占 2 行（格高 131 mm），两个 panel 下移至 3、4 行 | 预览告警 |
| 2026-12-17 | 回归补 2 项（左文块不得伸进图框、band 撑满 12 栏必须报重叠），共 28 项全绿；`build`＋`verify` ERR 0（新增「文字压图 重叠 0 处」），M4 复核 ERR 0 | 实测 |
| 2026-12-17 | 检索 DSH 插件社区 UI 方案：`dsh-custom-style`／`dsh-theme-atlas`／`dsh-apple-liquid-glass`／`dsh-client-ui-skin-jarvis` 均为 DSH Web GUI 皮肤，不适用于 AAL 独立窗口；`dsh-oil-ui` 是 UI 设计工作流而非组件库。结论：无插件可直接套用，改用 Fluent UI（Office 同源设计语言） | 用户要求检索 |
| 2026-12-17 | 新增 AAL 独立工作台：`src\aal_ui\`（index.html／app.css／app.js／server.py／启动工作台.py）＋本地 Fluent UI bundle 303 KB；Office 风格标题栏＋Ribbon 页签＋三栏工作区＋状态栏 | 用户三项要求 |
| 2026-12-17 | 三段式流程落地：生成（页规格→预览＋排布指标）、修改（批注清单＋应用）、并入（出件＋校验＋产物）；后端复用 `生成预览.py`／`批注写回.py`／`aal.py build`／`aal.py verify`，不重复实现排版逻辑 | 参照 univer 生成-修改-并入 |
| 2026-12-17 | 修三处：① `server.py` 的 `ROOT` 只上溯一级得到 `src`，静态资源 500；② `[hidden]` 被组件 `display:flex` 覆盖导致遮罩关不掉；③ 校验默认出件名 `AAL_出件` 与实产不符报「缺 PDF」，改为按产物目录反推 | 实测发现 |
| 2026-12-17 | 工作台实测：生成阶段 3 页 0 告警、预览 iframe 正常、指标渲染；修改阶段 4 条批注显示与删除；并入阶段校验 10 项全通过（ERR 0）；pywebview 独立窗口可正常启停；回归 28 项全绿、ruff 0 告警 | `outputs\M6通用性\UI_*.png` |
| 2026-12-17 | **UI 组件库由 Fluent UI 改为 Ant Design 4.24.16**：新增 `src\aal_ui\vendor\antd.min.css`（558 KB）；`index.html`／`app.css`／`app.js` 全部重写为 Ant 风格（主色 `#1677ff`）；`vendor\fluent.min.js` 停止引用（文件待删） | 用户明确要求不要 Fluent |
| 2026-12-17 | **窗口改回 Windows 原生**：试过 `frameless=True` 自绘标题栏，因拖动失效（pywebview `easy_drag` 监听整窗 `mousedown`，点按钮后状态错乱）、最大化遮挡任务栏、双击标题栏无响应、最大化后无法复原（`w.state` 是通用字典非窗口状态）而全部回退；删除页面自绘标题栏与窗口按钮，改为 30px 文档信息条 | 用户判定「无边框是错的，问题太多」 |
| 2026-12-17 | 修 Ctrl+滚轮缩放整窗：pywebview 的 `zoomable` 参数只在 Android 后端生效，Windows 后端硬编码 `IsZoomControlEnabled=True`；试改 `CoreWebView2.Settings` 导致进程死锁（`Responding=False`、HTTP 全超时），改由页面侧在 `window` 捕获阶段与 iframe 内部**各挂一层** `wheel` 拦截 | CDP 实测：iframe 内滚轮不冒泡到父窗口，单层必漏 |
| 2026-12-17 | 缩放改为 iframe 内部 `documentElement.style.zoom` 并同步 stage 尺寸（原外层 `transform: scale` 导致滚动与居中全错）；上限 250%、下限 25%，超限会被 WebView2 接管整页缩放 | 实测：连点 40 次放大后标题栏 38px、左右栏宽度不变 |
| 2026-12-17 | 修出件失败：目录页码为空时 `出件M4.jsx` 用 `contents:""` 建文本框，InDesign 对象失效，回读报 `Object is invalid`；改为空文本不传 `contents`，回读逐字段 `try` 保护 | 17 页出件 `RESULT=OK` |
| 2026-12-17 | 修 `校验M4.py` 两处：① 回读 `size=null` 时 `TypeError`；② 正文页数按 `len(pages)-2` 算，多章隔页时误判，改按 `page_type=="content"` 计数 | 校验 ERR 0（10 项全通过） |
| 2026-12-17 | 全项目重审：`ruff` 0 告警、回归 28 项全绿；端到端实测（预览 3 页 → 文档 17 页 → 出件 → 校验 ERR 0）；M6 链路用修改后 JSX 复核 5 页 ERR 0 未回退；发现待修项 11 条已入册 `docs\工作台账.md` §9.3 | 本次重审 |
| 2026-12-17 | 新增会话交接件 `docs\交接文档-2026-12-17.md`；`工作台账.md` §一／§七之四／§九～§十 更新；`交接文档-2026-12-15.md` 降为历史存档 | 上下文将满，用户要求交接 |
| 2026-12-17 | 新增重整方案 `docs\重整方案-2026-12-17.md`（工程规范、Git、版本号、更名、三段式复核、结构化目录、DSH 联动、案例借用表、CUA 候选）；用户同意判断与顺序，偏好现代／包豪斯几何、AAL 字母组合图标 | 用户反馈 2026-12-17 16:04、16:29 |
| 2026-12-17 | 工作区更名 `自动化图册排版` → `AAL`（`D:\ZHULEIYANG\AAL`）；停遗留批注服务；更新活跃文档／启动器／脚本绝对路径与父级 `AGENTS.md`、`00_Rules\00_Index.md`；窗口标题改「AAL 工作台」；`aal.__version__ = "0.1.0"`；历史文档保留旧称 | 用户批准重整方案步骤 1 |
| 2026-12-17 | 初始化 Git（`main`），`.gitignore` 忽略 `outputs/`、`references/`、缓存；基线提交 `b7a37a2`（74 文件）、带注释标签 `v0.1.0`；切分支 `release/v0.2.0`；不推远程 | 用户批准重整方案步骤 2；本机 git 2.55.0 |
| 2026-12-17 | 品牌图标三套概念稿：A 原色字组、B 墨底原色、C 圆场构成；`scripts\生成品牌图标.py` 同几何输出 `assets\brand\concepts\*.svg`＋1024 PNG＋`对比预览.png`；配色借 style-atlas Bauhaus；说明 `assets\brand\README.md`；待用户选定后出 ICO 并接入窗口 | 用户偏好现代、包豪斯几何、AAL 字母组合；ruff 通过、pytest 28 绿、图已目检 |
| 2026-12-17 | 按用户手绘草图增出共享横线结构：L 的横脚穿过两个 A 的腿并兼作两 A 短横，A 只保留斜腿；三种风格 D1 纸底原色／D2 墨底原色／D3 纸底圆场；`生成品牌图标.py` 增 `a_legs_shapes()`、`l_shared_shapes()` 与三场景，输出 SVG／PNG／`对比预览-共享横线.png`；标明读作 LAA 的顺序风险待用户定 | 用户 2026-12-17 草图（附件）；脚本实跑、ruff 通过、图已目检 |
| 2026-12-17 | 按 D2 反馈增出压窄修订 D2b：A 宽 340→300、顶宽 64→58、腿厚 66→60、中心距 374→330、整组宽 814→724（约 −11%）；绘制顺序改为 L→A→A，明黄横脚被两 A 覆盖，右端收在第二 A 右腿内；新增 `D2b_墨底压窄` SVG／PNG 与 `对比预览-D2修订.png`；更新品牌说明／台账 | 用户反馈「深底的好看……AA 可以压窄一点，L 被 AA 盖在下面」；脚本实跑、图已目检 |
| 2026-12-17 | 按 D2b 反馈增出 D2c：L 竖笔与横脚 74→85（约 +15%），A 顶宽 58→63、腿厚 60→65（约 +8%）、A 外宽 300→248.5，两 A 中心距 330→270.5，整组宽 724→616（约 −15%）；横脚仍被 A 覆盖，右端 x≈813.86 并在下缘超出右 A 腿外沿 15 px；新增 `D2c_墨底加粗收窄` SVG／PNG 与 `对比预览-D2c修订.png` | 用户反馈「第二个好……L 再稍微粗一点 15……A 也稍微加粗一点 8%……整组再稍微压窄一点 15……横脚稍出头」；百分比经用户确认；脚本实跑、图已目检 |
| 2026-12-18 | 用户定稿 D2c；导出 `assets\brand\final\`（AAL.svg、1024／256…16 PNG、7 帧 AAL.ico）；应用图标外沿加 56 px 明黄亮框；窗口标题改 `AutoAtlasLayout`，启动器与 `server.py --window` 接入窗口图标并设 AppUserModelID；生成桌面快捷方式 `AutoAtlasLayout.lnk`（图标缓存 `%LOCALAPPDATA%\AAL\AAL.ico`，快捷键 `Ctrl+Alt+Shift+A`），新增安装脚本 | 用户 2026-12-18 指示；双击与快捷键实测启动，标题栏／任务栏／桌面快捷方式图标已核对，ruff、pytest 28 项全绿 |
| 2026-12-18 | 明亮配色（纸底原色、D2c 同几何）另存 Git 分支 `variant/light`，不并入主分支 | 用户要求留作其他适配 |
| 2026-12-18 | 新增「上下文与输出」规则（`AGENTS.md`）：维持 save-token 现状，不主动开自动摘要／不手动 `/compact`／不新增压缩或记忆插件；同一文档代码整读一次、重读定位；只取汇总与失败项、不重复读图；在可独立验收边界换会话并先立一屏锚点；仅机械收尾降 effort；不得以省 token 省略复核、回读或验收判据。台账补记实测与落实状态 | 用户 2026-12-18「同意，只做不降智的操作，可以落到规则」；本区上一会话实测 248 次请求、60,970,675 tokens（cacheRead 60,388,352，占合计 99.0%）、176.86 credits |
| 2026-12-18 | 重整方案新增 §3.10「可失败校验与缺陷用例」并引用入 `v0.2.0` 范围／验收：外部编码规范插件不安装；修复项补旧行为失败、修后通过的用例；新增／修改校验项补反例；清理本版触及测试的弱断言与静默 skip；`v0.5.0` 全量校验器治理不提前 | 用户 2026-12-18 同意建议并授权记入方案；工作台账 §九之四 |
| 2026-12-18 | **v0.2.0 子项1：修 §9.3 四项高危并补 6 条可失败缺陷用例**——`layout.py` 块内项右边界改为 `pad.x+inner_w`；`docdoc.build` 对不在大纲的章／节 sheet 抛 `ValueError` 并点名；`干预写回.py` 写回前落 `原始哈希.json`，`校验M3.py` 比对原规格／原大纲哈希（缺失或不符 ERR）；`annotate.py` 页面级 `.item` 可选中，`批注写回.py` 对 figure 图注读写 `caption` 并输出差异；新增 `tests\test_high_risk.py`＋`tests\js\annotate_click_probe.js` | 修复前在 `bcb12be` 干净 worktree 中 **6 failed**、修复后 **6 passed**；`ruff` 通过、`pytest` **34 passed**；无 InDesign 冒烟 preview 3 页告警 0、doc 17 页自检通过、build-data exit 0；输出 `outputs\_v020验收\` |
| 2026-12-18 | **v0.2.0 子项2：InDesign 端到端复验通过**——修复后代码对 `spec-ch2-B`＋全章大纲在新目录 `outputs\_v020验收\e2e_复验\` 重新出件；`build` 返回 `RESULT=OK`、17 页、溢出 0、链接 0；`verify` `ERR 0`（文字压图 0、PDF 17 页 420×297 mm）；复验文档已关闭、空 InDesign 实例已退出 | 首次受限沙箱启动报「权限不足以访问首选项文件夹」，会话策略改为 full-access 后重试成功；用户 2026-12-18 批准调用 InDesign；台账 §九之六 |
| 2026-12-18 | **v0.2.0 子项3：四条契约类中危修复**——`aal.py build-data` 移除旧 `[single]` M2 入口（第 4 个参数返回 2、不落盘）；`POST /api/notes` 复用 `批注服务.validate`，非法返回 400 且不落盘；`pagespec.validate` 在加载时检查块与 figure 的 12×4 网格边界；`校验M4.py` 按 `page_type` 定位章隔页；新增 `tests\test_v020_contracts.py` 9 条 | 修复前 **8 failed、1 passed**，修复后 **9 passed**；全量 `ruff` 通过、`pytest` **43 passed**；已验收 E2E 数据重校验 exit 0、`ERR 0`；证据 `outputs\_v020验收\中危_修复前_失败.txt`、`中危_修复后_通过.txt`、`质量门_子项3.txt`；台账 §九之七 |
| 2026-12-18 | **v0.2.0 子项4：显式项目上下文对象**——新增 `src\aal\project.py`＋根 `project.json`（`schema_version=1`、路径相对工作区根、越界拒绝）；`server.STATE` 改为 `ProjectContext`，`AAL_PROJECT` 可换清单，`/api/context` 只接受 `manifest`，派生子进程继承 `AAL_TOKENS`；`theme.load_tokens` 支持 `AAL_TOKENS`；`README` 补用法；新增 `tests\test_v020_project_context.py` 6 条 | 旧代码 `8aff441` 上因缺 `aal.project` 收集失败；修复后 **6 passed**；全量 `ruff` 通过、`pytest` **49 passed**；证据 `outputs\_v020验收\项目上下文_修复前_失败.txt`、`项目上下文_修复后_通过.txt`、`质量门_子项4.txt`；台账 §九之八 |
| 2026-12-18 | **v0.2.0 子项5：M2 旧链归档**——5 个 M2 文件（`生成出件数据.py`、`校验M2.py`、`出件M2.jsx`、`出件M2.ps1`、`probe_indesign_m2.jsx`）从 `scripts\` 移至 `scripts\archive\m2\` 并加归档说明；当前活跃脚本只保留 M4 链；新增 `tests\test_v020_legacy_archive.py` 10 条 | 修复前 10 failed、归档后 10 passed；全量 `ruff` 通过、`pytest` **59 passed**；证据 `outputs\_v020验收\旧链归档_修复前_失败.txt`、`旧链归档_修复后_通过.txt`、`质量门_子项5.txt`；台账 §九之九 |
| 2026-12-18 | **v0.2.0 子项6：清理弱断言／静默跳过＋Edge 回测**——`tests\test_regression.py` 四处 `skipif` 改显式缺产物失败；CSS 百分比与 5 个批注动作改为真实行为断言；`回测预览.py` 24 项溢出 0、`回测文档预览.py` 152 元素溢出 0 | 全量 `ruff` 通过、`pytest` **59 passed**（无 skip）；证据 `质量门_子项6.txt`、`预览B\回测.json`、`文档预览B\回测文档.json`；台账 §九之十 |
| 2026-12-18 | **v0.2.0 子项7：现行文档去阶段化**——四份 M1～M6 阶段文档移入 `docs\archive\`（加 archive README），新增 `docs\当前版本.md`，`README`／`AGENTS`／台账指针与技术路线、重整方案的旧路径改为新入口或 archive；工作台账保留为现行台账与证据 | 活跃文档旧路径引用检查归零；`ruff`、`pytest` **59 passed**；台账 §九之十一 |
| 2026-12-18 | **v0.2.0 收尾：最终复验与版本发布**——经工作台默认项目上下文调用 InDesign：17 页、`RESULT=OK`、`verify ERR 0`（`outputs\_v020验收\final_e2e\`）；`__version__` 由 `0.1.0` 升为 `0.2.0`；`release/v0.2.0` 上本地带注释标签 `v0.2.0`（未推送）；文档／台账同步到收尾状态 | 最终 `ruff` 通过、`pytest` **59 passed**、Edge 回测 24 项／152 元素溢出 0；证据 `质量门_最终.txt`、`final_e2e\校验报告.md`；台账 §九之十二 |
| 2026-12-18 | **v0.3.0 子项1：结构化目录模型与双向对账**——新增 `src\aal\outline.py`（`validate`／Markdown 往返／`audit` 双向对账与待排报告）、`scripts\校验大纲.py`；`docdoc.parse_outline` 改用统一解析器；新增 `tests\test_v030_outline.py` 8 条 | 8 passed；全量 `ruff` 通过、`pytest` **67 passed**；CLI 对 spec-ch2-B：匹配 3 节、待排 12 章／63 节、错误 0；证据 `质量门_v030-1.txt`、`大纲对账-ch2B.json`；台账 §九之十三 |
| 2026-12-18 | **v0.3.0 子项2：目录改题移序与文档预览按大纲节序**——`outline.py` 增 `rename_chapter`／`rename_section`／`move_chapter`／`move_section`（稳定 id、校验、`revision+1`）；`docdoc.parse_outline` 返回结构化；`docdoc.build` 按大纲章／节顺序落位并支持 `section_id`；`docdoc.audit` 增正文页顺序检查 | 修复前 4 failed、修复后 12 passed；全量 `ruff` 通过、`pytest` **71 passed**；证据 `v030_改题移序_修复前_失败.txt`、`v030_改题移序_修复后_通过.txt`、`质量门_v030-2.txt`；台账 §九之十四 |
| 2026-12-18 | **v0.3.0 子项3：大纲持久化与命令行编辑入口**——`outline.save` 原子写回 JSON／Markdown；新增 `scripts\大纲编辑.py` 的 `convert`／`rename-chapter`／`rename-section`／`move-chapter`／`move-section`；编辑只接受 JSON 并递增 revision | 新增 2 条用例（修复前 2 failed、修复后 14 passed）；全量 `ruff` 通过、`pytest` **73 passed**；证据 `v030_持久化编辑_修复前_失败.txt`、`v030_持久化编辑_修复后_通过.txt`、`质量门_v030-3.txt`；台账 §九之十五 |
| 2026-12-18 | 新增本次长会话收尾记录 `docs\会话记录-2026-12-18.md`：汇总 v0.2.0 发布（标签 `v0.2.0`、`411965e`）与 v0.3.0 结构化目录起步（`release/v0.3.0`、`224ba2c`）、证据与未做项 | 用户离开期间委托推进；台账补指针 |
| 2026-12-18 | **v0.3.0 子项4：结构化 JSON 成为默认大纲事实源**——生成 `inputs\样本_滨海新区中试基地\00_目录大纲.json`；`project.json` 的 outline 改指 JSON；`docdoc.parse_outline` 与 `校验M4._parse_outline_titles` 改用 `outline.load` 兼容 md／json；README 补转换编辑说明 | 新增 3 条用例并同步默认断言；定向 23 passed、全量 `ruff` 通过、`pytest` **76 passed**；`aal.py doc`／`build-data`／`verify` 用 JSON 大纲均通过（verify `ERR 0`）；证据 `质量门_v030-4.txt`、`校验报告-JSON大纲.md`；台账 §九之十六 |
| 2026-12-18 | **v0.3.0 子项5：工作台项目建档**——`ProjectContext.create_manifest` 原子写清单并拒绝覆盖；新增 `/api/projects` 列表与 `/api/projects/create` 建档切换接口；工作台信息条「项目」按钮加建档／切换对话框（已有项目下拉，字段含 spec／outline／tokens／workdir／notes）；README 补用法；新增 `tests\test_v030_workbench_project.py` 2 条 | 全部 `pytest` **78 passed**、`ruff` 通过、`node --check app.js` 通过；Edge headless 页面探针见 `projectName=滨海新区中试基地`、`已加载页规格`；台账 §九之十七 |
| 2026-12-18 | **v0.3.0 收尾：最终复验与版本发布**——默认 JSON 大纲上下文经工作台调用 InDesign：`v030_final_e2e` 17 页、`RESULT=OK`、`verify ERR 0`；`__version__` 升为 `0.3.0`；`release/v0.3.0` 上本地带注释标签 `v0.3.0`（未推送）；`docs\当前版本.md` 更新为 v0.3.0 验收 | 最终 `ruff` 通过、`pytest` **78 passed**、`node --check app.js` 通过；证据 `outputs\_v020验收\质量门_v030-5.txt`、`v030_final_e2e\校验报告.md`；台账 §九之十八 |
| 2026-12-18 | **v0.4.0 子项1：页规格块网格编辑**——`POST /api/spec/block` 校验整数字段与 figure 限制、写 `workdir\spec-编辑后.json`、切换 `STATE.spec`、返回 resolve 告警；前端页面结构双击块弹出网格输入，成功后刷新页规格／预览；非法网格在写入前由 `pagespec.validate` 拦截 | 新增 `tests\test_v040_spec_edit.py` 2 条；修复前 failed、修复后 2 passed；全量 `ruff` 通过、`pytest` **80 passed**、`node --check app.js` 通过；台账 §九之十九 |
| 2026-12-18 | **v0.4.0 子项2：工作台适应宽度模式修复**——`zoomFit()` 置 `S.fitMode=true`；手动缩放 `applyZoom()` 时退出适应；重新生成预览后在适应模式下自动重算 | 新增 `tests\js\ui_zoom_probe.js`＋`tests\test_v040_ui_zoom.py`；修复前 1 failed、修复后 1 passed；`ruff` 通过、全量 `pytest` **81 passed**、`node --check app.js` 通过；台账 §九之二十 |
| 2026-12-18 | **v0.4.0 子项3：页计划基础（复制页／删除页）**——新增 `POST /api/spec/page`（duplicate 生成相邻副本并避免 id 重复，remove 至少保留一页）；写 `workdir\spec-编辑后.json` 并切换 STATE，返回告警；工作台工具栏加「复制页」「删除页」按钮及 `S.selPage` 选中状态，成功后刷新预览 | 新增 `tests\test_v040_page_plan.py` 2 条；修复前 2 failed、修复后 2 passed；全量 `ruff` 通过、`pytest` **83 passed**、`node --check app.js` 通过；台账 §九之二十一 |
| 2026-12-18 | **v0.4.0 子项4：页规格块文字编辑**——新增 `POST /api/spec/text`（items 逐项、图框 caption、块级 text），校验后写 `workdir\spec-编辑后.json` 并切换 STATE；工作台「改字」按钮＋ `S.selBlock` 选中状态，按提示编辑后刷新预览 | 新增 2 条用例；修复前 2 failed、修复后 2 passed；全量 `ruff` 通过、`pytest` **85 passed**、`node --check app.js` 通过；台账 §九之二十二 |
| 2026-12-18 | **v0.4.0 子项5：同节内页序上移／下移**——`/api/spec/page` 增 `action="move"`＋`direction`，仅在同节页之间交换；前端加「上移页」「下移页」；`docdoc.build`／`audit` 跟随新顺序通过 | 新增 1 条用例（复制→下移→上移、边界与坏方向拒绝）；修复前 failed、修复后 3 passed（该文件）；全量 `ruff` 通过、`pytest` **86 passed**、`node --check app.js` 通过；台账 §九之二十三 |
| 2026-12-18 | **v0.4.0 子项6：恢复页规格到项目原规格**——新增 `POST /api/spec/reset`，按 `STATE.manifest` 原规格重写 `workdir\spec-编辑后.json` 并切换 `STATE.spec`；前端「恢复原规格」按钮确认后刷新预览 | 新增 1 条用例；修复前 failed、修复后该文件 5 passed；全量 `ruff` 通过、`pytest` **87 passed**、`node --check app.js` 通过；台账 §九之二十四 |
| 2026-12-18 | **v0.4.0 子项7：页规格差异对比**——新增 `POST /api/spec/diff`（原始规格 vs 当前副本的 unified diff、added/removed 行数）；前端工具栏「差异」按钮在日志抽屉显示差异 | 新增 1 条用例：改前一致、改后差异含 `span`、恢复后清空；全量 `ruff` 通过、`pytest` **88 passed**、`node --check app.js` 通过；台账 §九之二十五 |
| 2026-12-18 | **v0.4.0 收尾：最终复验与版本发布**——默认上下文重跑 InDesign：`v040_final_e2e` 17 页、`RESULT=OK`、`verify ERR 0`；`__version__` 升为 `0.4.0`；`release/v0.4.0` 上本地带注释标签 `v0.4.0`（未推送）；`docs\当前版本.md` 更新为 v0.4.0 验收与已知未做 | 最终 `ruff` 通过、`pytest` **88 passed**、`node --check app.js` 通过；证据 `outputs\_v020验收\质量门_v040-最终.txt`、`v040_final_e2e\校验报告.md`；台账 §九之二十六 |
| 2026-12-18 | **v0.5.0 子项1：校验M3 去样本常量**——`scripts\校验M3.py` 改为从实参推导：目录变化、仅改名节的 title 联动、页规格节归属与同节页连续、可选第 7 参数按干预清单核对块层与页计划、原输入 SHA-256、重跑一致；旧版写死章名／页号／文字，换第二样本即 `IndexError` | 新增 `tests\test_v050_m3_generic.py` 5 条（含合成第二样本 S-01／S-02）；旧版在第二样本 2 failed、新版全通过；全量 `ruff` 通过、`pytest` **93 passed**；CLI 带／不带清单均 `ERR 0`，篡改 `section=9.99` 返回 1；台账 §九之二十七 |
| 2026-12-18 | 定时推进到点收尾：新增 `docs\交接记录-2026-12-18-1230.md`（当前分支与标签、v0.4.0 七子项、v0.5.0 子项1、下一步顺序与续接须知）；`docs\当前版本.md` 更新为 v0.4.0 已发布、v0.5.0 进行中 | 最终 `ruff` 通过、`pytest` **93 passed**、`node --check app.js` 通过；证据 `outputs\_v020验收\质量门_1230收尾.txt`；未开新代码子项，未推远程 |
| 2026-12-18 | **v0.5.0 子项2：PDF 字体与链接深查**——新增 `scripts\校验PDF.py`：页数／尺寸比对、字体嵌入判定（标准 14 未嵌入仅告警、非标准未嵌入 ERR）、图像与链接计数、Markdown 报告与可选 JSON；退出码 0／1／2 | 新增 `tests\test_v050_pdf_fonts.py` 7 条（合成 PDF 造未嵌入字体反例）；修复前 7 条全失败、修复后全通过；全量 `ruff` 通过、`pytest` **100 passed**；真实 `v040最终复验.pdf` 17 页 420×297、4 字体均嵌入、`ERR 0`；台账 §九之二十八 |
| 2026-12-18 | **v0.5.0 子项3：冻结版检测**——新增 `scripts\冻结版.py`（`freeze` 记录 SHA-256 并拒绝覆盖；`verify` 判改动／缺失为 ERR、新增为警告，可出 JSON）；对 `v040_final_e2e` 冻结 8 个文件并验证 | 新增 `tests\test_v050_freeze.py` 6 条；修复前 6 条全失败、修复后全通过；全量 `ruff` 通过、`pytest` **106 passed**；真实目录校验 `ERR 0`，副本追加 1 字节后返回 1 并点名文件；台账 §九之二十九 |
| 2026-12-18 | **v0.5.0 子项4：图框真实置图**——图框块新增 `src`（工作区相对路径）与 `fit`（cover／contain／fill）；`生成M4出件数据.py` 解析绝对路径并标 `place`／`place_reason`；`出件M4.jsx` 执行 `place()` 与 `fit()` 并回读 `images`／`ppi`；`校验M4.py` 链接数改按数据推导、新增「置图」判据（1 张图、PPI ≥ 150） | 新增 `tests\test_v050_figure_place.py` 8 条；全量 `ruff` 通过、`pytest` **114 passed**；InDesign E2E `v050_figure_e2e` 17 页、`RESULT=OK`、`linkCount=3`、`ERR 0`、PDF 420×297、图像 3；台账 §九之三十 |
| 2026-12-18 | **v0.5.0 子项5：母版承载角标／页脚**——`docdoc.content_master()` 定义正文母版四项，`build()` 输出 `masters` 与每页 `masterOverrides`；`生成M4出件数据.py` 出 `masters`／`master`／`master_overrides`；`出件M4.jsx` 建母版、页脚插自动页码、按页 `override()` 填角标并回读 `masterNameMap`；`校验M4.check_masters` 核对定义、应用与覆盖 | 探针确认 InDesign 2019 母版名只读、须用 `lastItem()`；新增 `tests\test_v050_master.py` 7 条；全量 `ruff` 通过、`pytest` **121 passed**；E2E `v050_master_e2e` 17 页、`RESULT=OK`、母版应用 14 页、`ERR 0`；台账 §九之三十一 |
