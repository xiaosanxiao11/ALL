# AAL 品牌图标

> 状态（2026-12-18）：D2c「墨底加粗收窄」已定稿。应用图标在 `assets\brand\final\`：SVG＋1024／256…16 PNG＋7 帧 ICO；D2c 外沿加 56 px 明黄亮框（`#F2C230`）供任务栏辨识。窗口标题为 `AutoAtlasLayout`，标题栏／任务栏图标已接入；桌面快捷方式 `AutoAtlasLayout` 已创建（快捷键 `Ctrl+Alt+Shift+A`）。明亮配色（纸底原色）变体保留在 Git 分支 `variant/light`。

## 方向

- 用户偏好：现代；包豪斯几何；参考 [style-atlas](https://weepwood.github.io/style-atlas/) 的「包豪斯几何」（Bauhaus）主题；图标取 **AAL 字母组合形式**。
- 配色（2026-12-17 查 `weepwood/style-atlas` `src/data/extraStyles.ts` 的 Bauhaus 条目）：

| 名称 | 色值 | 概念稿中的用法 |
| :-- | :-- | :-- |
| 纸底 | `#F5F0E5` | A／C 背景 |
| 墨 | `#161616` | 字色／B 背景／基线 |
| 朱红 | `#E63B2E` | 字母 A／第二 A |
| 靛蓝 | `#1E55A5` | 字母 A／L／基线 |
| 明黄 | `#F2C230` | 字母 L／C 的圆场 |

字形为自绘几何大写：A 为梯形外廓挖去三角字怀与下部开口；L 为两个垂直矩形；均为平头笔画，无外部字体依赖。

## 首轮：AAL 字母并列

文件在 `assets\brand\concepts\`；每套有 1024×1024 PNG 与同几何 SVG；总览为 `对比预览.png`（含 128→16 px 小尺寸检验）。

| 代号 | 名称 | 构成 | 适用倾向 |
| :-- | :-- | :-- | :-- |
| A | 原色字组 | 纸底；朱红 A、靛蓝 A、墨黑 L | 最简；浅色界面／文档标识 |
| B | 墨底原色 | 墨底；纸白 A、朱红 A、明黄 L、靛蓝细基线 | 对比最强；建议作 Windows 应用／任务栏图标首选 |
| C | 圆场构成 | 纸底；明黄大圆在第二 A 后；墨黑 A、朱红 A、靛蓝 L、墨线 | 包豪斯构成感最强；品牌物料的图形母题 |

小尺寸由 Pillow 抗锯齿缩放；16～24 px 下三字母仅作轮廓识别。B 的深底在浅色与深色任务栏上都保有边界。

## 第二轮：共享横线（用户 2026-12-17 草图演化）

草图结构：L 的横脚向右延伸，穿过两个 A 的腿并同时充当两个 A 的短横；两个 A 只保留斜腿（无自带横笔），整组字母由一条连续横线连通。评价与风险见交付说明；总览为 `对比预览-共享横线.png`。

| 代号 | 文件名 | 风格 | 横线（L）颜色 | 两 A 颜色 |
| :-- | :-- | :-- | :-- | :-- |
| D1 | `D1_纸底共享横线` | 纸底原色 | 墨黑 | 朱红、靛蓝 |
| D2 | `D2_墨底共享横线` | 墨底原色 | 明黄 | 纸白、朱红 |
| D3 | `D3_圆场共享横线` | 纸底圆场（明黄圆在右后方） | 靛蓝 | 墨黑、朱红 |

几何参数（1024 画布）：A 宽 340、高 520、顶平宽 64、腿水平厚 66；两 A 中心距 374；L 竖笔 x=106、宽 74、顶 y=212；横线 y=620～694、右端 x=920。全部在 `scripts\生成品牌图标.py` 的共享横线常量区，可整体调参重出。

**结构说明**：草图从左到右按字形读作 **L A A（LAA）**，与项目名 AAL 的字母顺序不同；D1～D3 严格按草图排成 L 在左、两 A 在右。用户 2026-12-17 反馈「深底的好看」并按 D2 方向继续修订，D2b 保持该顺序；如日后要求严格 AAL 顺序，则需另改结构。

## 第三轮：D2 压窄与层级修订（用户 2026-12-17 反馈）

用户反馈：D2 墨底原色方向保留；整组视觉偏宽、AA 可压窄；L 改为被 AA 盖在下面，不再从 A 腿上面穿过。D2 原稿保留，新增 D2b：

| 项 | D2（原） | D2b（修订） |
| :-- | :-- | :-- |
| 文件 | `D2_墨底共享横线`（保留） | `D2b_墨底压窄` |
| 配色 | 墨底；纸白 A、朱红 A、明黄 L | 同 D2 |
| A 宽／顶平宽／腿水平厚（px） | 340／64／66 | 300／58／60 |
| 两 A 中心距／净间隙（px） | 374／34 | 330／30 |
| AA 占宽／整组宽（px） | 714／814 | 630／724（约 −11%） |
| 高度（px） | A 高 520；整组高 606 | 同 D2 |
| 层级与横脚 | 明黄 L 画在 A 上，横脚穿过两 A，右端 x=920 | L 先画、两 A 压住横脚；右端 x≈806.5，收在第二 A 右腿内 |

对比预览：[对比预览-D2修订.png](D:/ZHULEIYANG/AAL/assets/brand/concepts/对比预览-D2修订.png)（含 128→16 px 小尺寸）；修订稿：[D2b_墨底压窄.svg](D:/ZHULEIYANG/AAL/assets/brand/concepts/D2b_墨底压窄.svg)／[D2b_墨底压窄.png](D:/ZHULEIYANG/AAL/assets/brand/concepts/D2b_墨底压窄.png)。A 压在 L 上后，明黄横脚在白 A、朱红 A 的腿处被截断；几何常量在 `scripts\生成品牌图标.py` 的 D2b 区。

三字母顺序保持 D2 的 L 在左、两 A 在右（LAA 的图形读法）；本轮只改压窄与层级，未改结构。用户 2026-12-17 确认 D2b 方向并继续提出 D2c 细调，见下节。

## 第四轮：D2c 加粗与再收窄（用户 2026-12-17 反馈）

用户确认 D2b「第二个好」，继续要求：L 加粗约 15%，A 加粗约 8%，整组再收窄约 15%，L 横脚从右侧 A 稍微出头。D2b 原稿保留，新增 D2c：

| 项 | D2b | D2c |
| :-- | :-- | :-- |
| 文件 | `D2b_墨底压窄`（保留） | `D2c_墨底加粗收窄` |
| 配色／层级 | 墨底；纸白 A、朱红 A、明黄 L；L 在 A 后 | 同 D2b |
| A 外廓宽／顶平宽／腿水平厚（px） | 300／58／60 | 248.5／63／65（顶宽 +8.6%、腿厚 +8.3%） |
| L 竖笔／横脚厚度（px） | 74／74 | 85／85（约 +15%） |
| 两 A 中心距／净间隙（px） | 330／30 | 270.5／22 |
| L 竖笔至第一 A 净距（px） | 20 | 12 |
| AA 占宽／整组宽（px） | 630／724 | 519／616（约 −15%） |
| 高度（px） | A 高 520；整组高 606 | 不变 |
| 横脚右端 | x≈806.5，收在第二 A 右腿内 | x≈813.86；横脚下缘超出第二 A 右腿外沿 15 px |

对比预览：[对比预览-D2c修订.png](D:/ZHULEIYANG/AAL/assets/brand/concepts/对比预览-D2c修订.png)（含 128→16 px 小尺寸）；修订稿：[D2c_墨底加粗收窄.svg](D:/ZHULEIYANG/AAL/assets/brand/concepts/D2c_墨底加粗收窄.svg)／[D2c_墨底加粗收窄.png](D:/ZHULEIYANG/AAL/assets/brand/concepts/D2c_墨底加粗收窄.png)。横脚上缘由右腿内倾，露出约 30 px；几何常量在 `scripts\生成品牌图标.py` 的 D2c 区。

三字母顺序保持 D2 的 L 在左、两 A 在右（LAA 的图形读法）；D2c 保持 D2b 的明黄 L 在下、两 A 在上的层级。用户 2026-12-18 确认 D2c 定稿，见下节。

## 定稿：D2c + 应用亮框（2026-12-18 用户确认）

用户「就定第二个吧」确认 `对比预览-D2c修订.png` 右侧 D2c。应用图标采用 D2c 图形，并在方形外沿加 56 px 明黄框（`#F2C230`），使深色图标在深色任务栏上仍可辨。D2c 无框原稿仍保留在 `concepts\` 与选定前对比图中。

| 物 | 位置／结果 |
| :-- | :-- |
| 主 SVG | [AAL.svg](D:/ZHULEIYANG/AAL/assets/brand/final/AAL.svg) |
| 多尺寸 PNG | [AAL-256.png](D:/ZHULEIYANG/AAL/assets/brand/final/AAL-256.png)，另含 1024／128／64／48／32／24／16 |
| Windows ICO | [AAL.ico](D:/ZHULEIYANG/AAL/assets/brand/final/AAL.ico)：16／24／32／48／64／128／256，共 7 帧（32 位 BMP 帧，wPlanes=1） |
| 窗口标题 | `AutoAtlasLayout`（`src\aal_ui\启动工作台.py`、`server.py`、`index.html`、`启动AAL工作台.cmd`） |
| 窗口与任务栏图标 | `启动工作台.py` 与 `server.py --window` 调用 `webview.start(icon=...)`；启动时设 `AppUserModelID=AAL.Workbench`；标题栏与任务栏已目检为 AAL 亮框图 |
| 桌面快捷方式 | [AutoAtlasLayout.lnk](C:/Users/Administrator/Desktop/AutoAtlasLayout.lnk)（安装脚本生成）；图标指向 `%LOCALAPPDATA%\AAL\AAL.ico`（由安装脚本从 `final\` 复制，实测可正常显示） |
| 快捷键 | `Ctrl+Alt+Shift+A`（快捷方式 Hotkey 属性；已实测可拉起窗口） |
| 安装脚本 | [安装工作台快捷方式.ps1](D:/ZHULEIYANG/AAL/scripts/安装工作台快捷方式.ps1) |
| 明亮配色 | Git 分支 `variant/light`：纸底原色（纸 `#F5F0E5`、L 墨 `#161616`、A1 朱红 `#E63B2E`、A2 靛蓝 `#1E55A5`），D2c 同几何，供其他适配 |

## 明亮配色适配（本分支 `variant/light`）

D2c 定稿几何不变，配色换为第一轮 D1 的纸底原色，专供浅色文档、浅色界面或其他适配；不改主分支墨底应用图标。

| 部位 | 色值 |
| :-- | :-- |
| 背景 | 纸底 `#F5F0E5` |
| L | 墨 `#161616` |
| 第一 A | 朱红 `#E63B2E` |
| 第二 A | 靛蓝 `#1E55A5` |

资产在 `assets\brand\light\`：[AAL-light.svg](D:/ZHULEIYANG/AAL/assets/brand/light/AAL-light.svg)、[AAL-light-1024.png](D:/ZHULEIYANG/AAL/assets/brand/light/AAL-light-1024.png)、256／128／64／48／32／24／16 PNG、7 帧 [AAL-light.ico](D:/ZHULEIYANG/AAL/assets/brand/light/AAL-light.ico)。本分支生成器用 `scene_d2c_light()` 与 `export_icon_set()` 导出；主分支 `release/v0.2.0` 不包含这些资产。

## 生成

```powershell
$py = "C:\Users\Administrator\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
& $py -X utf8 "D:\ZHULEIYANG\AAL\scripts\生成品牌图标.py"
```

脚本只依赖 Pillow（DSH 运行时已装）。SVG 为矢量母版来源；PNG 与总览由同一组场景函数重绘，修改形状只需改一处定义。`final\` 中的 ICO 使用 32 位 BMP 帧，另供窗口与快捷方式使用。

## 定稿交付核对

| 项 | 结果 |
| :-- | :-- |
| 主 SVG、多尺寸 PNG、多帧 `.ico` | 已生成在 `assets\brand\final\` |
| 窗口标题、标题栏与任务栏图标 | 已接入并实看 |
| 桌面快捷方式与快捷键 | 已生成；双击与 `Ctrl+Alt+Shift+A` 均实测可启动（测试进程已关闭） |
| 明亮配色适配 | 保留在 `variant/light` 分支，不占用主分支图标位置 |
| 前端整体风格迁移 | 不在本任务内，后续另立版本评估 |
