# S2 P0 验证证据 · 索引（2026-12-23）

> 分支 `feature/ui-redesign`。验证对象：D1～D4 之后的 P0 实现；不是最终视觉验收。
> 所有浏览器截图均为 Edge 159 无头、1440×920 @1x；测试夹具在 `outputs\_ui-redesign-e2e*` 临时副本，验证后已清理。实现与判读见 `..\05-P0实施与验收.md`。

## 文件

| 文件 | 内容 |
| :-- | :-- |
| `p0-01-initial.png` | 初始审阅空态：主按钮「生成预览」在可视区；右栏只有当前规格、排布告警占位、已保存批注、接下来 |
| `p0-02-proposals-drawer.png` | 协作提案抽屉（该副本无提案时的空态；有提案时徽标与条目已另行 CDP 实测） |
| `p0-03-tools-drawer.png` | 页规格工具抽屉 · 页计划标签（页计划按钮／直接改字） |
| `p0-04-preview.png` | 预览已生成：主按钮切「进入修改」，次按钮「重新生成预览」；告警 3 页·0 条 |
| `p0-05-modify.png` | 修改阶段：右栏只剩当前选中/编辑区与待处理批注；旧 4 条批注 |
| `p0-06-note-editor.png` | 预览内选中 B-01 块1 项1，拖选「反应釜」后打开「替换选中文字」编辑区 |
| `p0-07-note-added.png` | 提交后批注数 5、状态「已加入批注（已保存 5 条）」 |
| `p0-08-applied.png` | 应用后批注标「已应用」、主按钮禁用；预览文字已变为「净高按反应器…」 |
| `p0-09-merge.png` | 并入阶段（隔离副本初态）：结果视图替代预览；「已有产物，尚未校验」；主按钮「校验」 |
| `p0-10-verified.png` | 隔离副本（M6 复制品）校验未通过：通过 10、失败 1，逐项列出失败项；界面未误报通过 |
| `p0-11-merge-before-verify.png` | 第一章副本并入阶段、尚未校验 |
| `p0-12-verified-pass.png` | 第一章副本校验通过：标题「校验通过 · ERR 0」，通过项 10、失败项 0、产物 10；主按钮「打开产物目录」 |
| `p0-observations.json` | 主流程 E2E 状态与结果（选择、编辑、应用、状态摘要；无 JS 错误） |
| `layout-probe.json` | 1440×920 与 1100×700 三阶段的工具条/视口溢出测量（全部 0 溢出） |
| `quality-gates.txt` | 2026-12-23 最终质量门：`ruff` 通过、`pytest 336 passed`、`node --check app.js` 退出码 0 |

## 判读提示

1. **主流程 E2E 以隔离副本运行**：`p0-observations.json` 中 `previewContainsNewText=true`，`apiStatusAfterApply.spec` 为 `outputs\_ui-redesign-e2e\spec-批注后.json`，证明应用批注切换了生效规格并重预览。
2. **校验未通过图不是回归失败**：`p0-10` 所用副本把 M6 的产物/回读与另一套大纲拼在一起，出现 1 项「章隔页」ERR；界面正确显示未通过，没有伪造通过。成功态以 `p0-12` 的第一章验证副本为准。
3. **未实点的动作**：`/api/open-output` 的 OS 唤起用替换 `_open_directory` 的单测验证，未在 E2E 点击（避免弹 Explorer）；实际 InDesign 出件、提案批准实点、危险按钮破坏性点击均未执行。
4. **未做**：3～5 人真实走查（用户暂时搁置）、界面令牌审计、令牌层、试皮；见 `..\05-P0实施与验收.md` §五。

## 复现方式（说明）

- 质量门：`D:\Python\python.exe -X utf8 -m ruff check src scripts tests`、`D:\Python\python.exe -X utf8 -m pytest tests`、`node --check src\aal_ui\app.js`。
- E2E：以 `AAL_PROJECT=<隔离副本清单>` 启动 `src\aal_ui\server.py --port 8791`，用 Edge CDP 加载并操作；脚本为一次性临时代码，未写入库内（避免把浏览器自动化依赖带进产品）。若需复跑，按 `05-P0实施与验收.md` §4.1 的夹具说明重建副本。
