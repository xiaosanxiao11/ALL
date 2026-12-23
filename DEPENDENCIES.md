# AAL 工作区依赖清单（2026-12-23）

> 适用：把本工作区带回另一台 Windows 电脑继续 UI 设计／试皮／测试。
> 本清单只列工作区**之外**需要准备的环境；代码、文档、测试、输入、输出与 `.git` 均在归档内。
> 本机实测环境来自 2026-12-23 16:43 归档机。

## 一、最短清单（继续 UI 阶段必装）

| 组件 | 本机实测版本 | 本机路径／说明 | 是否必需 |
| :-- | :-- | :-- | :-- |
| Windows | Windows 10 企业版 LTSC，10.0.17763 x64 | 需要 Windows x64；路径、Edge、PowerShell、COM 均为 Windows 口径 | 是 |
| Python | 3.14.10 x64（`D:\Python\python.exe`）；`pyproject.toml` ruff 目标为 py312；启动器内置 runtime 为 3.12.14 | 建议 Python 3.12～3.14 x64；本机 3.14.10 跑出 343 passed | 是 |
| pytest | 9.2.0 | `python -m pytest tests` | 是（质量门） |
| ruff | 0.17.8 | `python -m ruff check src scripts tests` | 是（质量门） |
| Pillow | 13.0.0 | `import PIL`；图像相关测试／脚本 | 是（全量 pytest） |
| pypdf | 7.2.0 | `import pypdf`；PDF 校验与测试 | 是（PDF 校验／全量 pytest） |
| Node.js | v24.22.3 | `node --check src\aal_ui\app.js`；无 `package.json`／npm 依赖 | 是（质量门） |
| Microsoft Edge | 159.0.4402.55 | `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`；预览生成与无头验证 | 是（预览／UI 验证） |
| Git | 2.55.0.windows.5 | 同步远端用；远端为 HTTPS，回家推送需要登录凭据 | 建议 |

一条命令安装 Python 依赖（已随包提供 `requirements-dev.txt`）：

```powershell
python -m pip install -r requirements-dev.txt
```

本机实测包版本见 `requirements-dev.txt`；Python 3.12 兼容性按 `pyproject.toml` 的 `target-version = "py312"`，但本机全量测试实际在 3.14.10 下通过。不要用只有标准库的 DSH runtime 直接跑 pytest／ruff（本机 `C:\Users\Administrator\.dsh\...\python.exe` 没有这两个包）。

## 二、按用途细分

| 用途 | 还需要准备 | 说明 |
| :-- | :-- | :-- |
| 只读文档／看 UI 证据 | 无（浏览器即可） | `docs\ui-redesign\`、PNG 与 `wireframes.html` 均在工作区 |
| 启动工作台 UI | Python＋Edge；可选 pywebview | 标准库服务器；预览生成调用 Edge；桌面窗口用 pywebview，缺失时自动回退默认浏览器 |
| UI 试皮／质量门 | 上述最短清单 | `pytest` 343 passed、`ruff`、`node --check`；试皮前另做对比度实测 |
| 生成预览／改批注 | Python＋Edge | `scripts\浏览器.py` 固定 Edge 路径；预览页面字体见 §四 |
| 出件到 InDesign | 上述＋Adobe InDesign＋字体＋Windows PowerShell | InDesign CC 2019 14.0.1，COM `InDesign.Application`；本机 `D:\ID\ID2019\Adobe InDesign CC 2019\InDesign.exe` |
| 校验 PDF／回读 | 上述＋pypdf | `scripts\校验PDF.py`、`scripts\校验M4.py` 等 |
| DSH 提案／Skill 作者 | DSH 本体与 `.agents\skills\aal-propose`（工作区已含 skill） | 仅用 DSH 时；运行工作台和跑测试不依赖 DSH |
| 独立窗口（可选） | `pywebview==6.2.1`＋WebView2 Runtime | 本机 `D:\Python` 未安装 pywebview；`启动工作台.py` 缺包会回退默认浏览器。6.2.1 为代码注释中的验证版本 |

不需要：Node 的 npm 包（无 `package.json`）、数据库、消息队列、外部网络服务（除 pip／Git 外）、pywin32（COM 由 PowerShell 调）、CUA（不属验收路线）。

## 三、路径与本机专用配置（回家必须改或确认）

| 位置 | 现状 | 回家处理 |
| :-- | :-- | :-- |
| `启动AAL工作台.cmd` | 写死 `C:\Users\Administrator\.dsh\dsh-runtimes\...\python.exe` 与 `D:\ZHULEIYANG\AAL\src\aal_ui\启动工作台.py` | 改为本机 Python 与工作区路径；或直接运行 `python -X utf8 src\aal_ui\启动工作台.py` |
| `scripts\浏览器.py:24` | 写死 `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe` | 若 Edge 不在默认位置，改为本机 `msedge.exe` 绝对路径 |
| `scripts\aal.py:274` 附近 | 写死 `D:\ID\ID2019\Adobe InDesign CC 2019\InDesign.exe` | 若 InDesign 安装位置／版本不同，改该路径；先手动启动一次并确认 `InDesign.Application` COM 可用 |
| `project.json` | 工作区相对路径 | 保持从 AAL 根目录启动即可；要换项目上下文设 `AAL_PROJECT=<相对清单>` |
| 远端 `origin` | `https://github.com/xiaosanxiao11/ALL.git`（HTTPS） | 需要 GitHub 登录凭据／PAT；无凭据仍可本地运行与测试 |
| `C:\Windows\Fonts` | 本机已装思源黑体 CN、Source Sans 3 等字体 | 字体不在工作区归档内；要还原预览／出件版式，从原机或官方渠道安装 §四 的字体 |
| `C:\Users\Administrator\.dsh\...` 等 | 本机 DSH runtime 与配置 | 不随工作区迁移；工作台可用普通 Python 运行 |

## 四、字体依赖（预览／InDesign 出件；工作台 UI 用系统字体）

`inputs\令牌\tokens.json` 的排版字体角色：

| 角色 | family | postscript／style | 本机 Windows Fonts 文件 |
| :-- | :-- | :-- | :-- |
| 标题／加粗 | 思源黑体 CN | `SourceHanSansCN-Bold` / Bold | `SourceHanSansCN-Bold.otf` |
| 正文 | 思源黑体 CN | `SourceHanSansCN-Light` / Light | `SourceHanSansCN-Light.otf` |
| 拉丁加粗 | Source Sans 3 | `SourceSans3-Bold` / Bold | `SourceSans3-Bold.otf` |
| 拉丁正文 | Source Sans 3 | `SourceSans3-Regular` / Regular | `SourceSans3-Regular.otf` |

- 本机 `C:\Windows\Fonts` 还有思源黑体／思源宋体／Source Sans 3 的其他字重，但项目 `tokens.json` 当前只引用上表四款；出件前确认 InDesign 能找到这些字体名。
- 工作台外壳 CSS 使用系统字体栈（`Segoe UI`、`Microsoft YaHei`、`PingFang SC` 等），不依赖上述字体；缺字体影响的是文档预览／InDesign 排版，不是 UI 试皮。
- 字体文件没有放进 zip；如需完全离线，建议另外从原机复制 `SourceHanSansCN-Bold.otf`、`SourceHanSansCN-Light.otf`、`SourceSans3-Bold.otf`、`SourceSans3-Regular.otf` 到新机 `C:\Windows\Fonts`。

## 五、PowerShell 与 InDesign（只有出件链需要）

| 组件 | 本机 | 用途 |
| :-- | :-- | :-- |
| Windows PowerShell | `C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe`（10.0.17763.3286） | `scripts\aal.py` 优先找它；`运行出件.ps1`／`关闭目标文档.ps1` 走 COM |
| PowerShell 7 | `C:\Program Files\PowerShell\7\pwsh.exe`（7.6.11） | 本机也有；脚本可回退使用 |
| Adobe InDesign | CC 2019，14.0.1，`D:\ID\ID2019\Adobe InDesign CC 2019\InDesign.exe` | 只在 `aal.py build`／出件链需要；UI 试皮与 pytest 不需要 |
| PDF 工具 | pypdf 7.2.0 | `校验PDF.py` 等读取 PDF |

## 六、到新机的自检顺序

```powershell
# 在 AAL 根目录执行
python -X utf8 -m pip install -r requirements-dev.txt
python -X utf8 -m pytest tests
python -X utf8 -m ruff check src scripts tests
node --check src\aal_ui\app.js
```

本机期望结果（2026-12-23，令牌层 A 阶段后）：

| 命令 | 期望 |
| :-- | :-- |
| `pytest tests` | `343 passed`（Python 3.14.10 实测） |
| `ruff check src scripts tests` | `All checks passed!` |
| `node --check src\aal_ui\app.js` | 退出码 0，无输出 |
| 启动工作台 | `python -X utf8 src\aal_ui\启动工作台.py` 或 `python -X utf8 src\aal_ui\server.py --port 8770`；浏览器打开打印的地址 |

> 若只做 UI 试皮，不需要装 InDesign 或字体即可跑质量门；只有继续做文档预览／InDesign 出件时才需要 §四、§五。
