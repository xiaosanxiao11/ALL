# -*- coding: utf-8 -*-
"""S2 界面对比度实测（只读，不改任何样式）。

按设计令牌手册 01 §4.1：只测关键色对，不把色对通过当作 WCAG 认证。

口径：
- 工作台自有样式：读 ``src/aal_ui/tokens.css`` 的令牌，按 ``app.css`` 中实际消费的
  前景／背景组合登记；半透明色按真实衬底（默认白底）合成后再算。
- 第三方 AntD：B 阶段按 ``vendor/antd.min.css`` 硬编码字面值登记；C 试皮在 ``app.css``
  用语义令牌覆盖按钮与输入框后，按覆盖后的有效色登记；未覆盖的 disabled 状态仍按字面值标「参考」。
- 阈值：WCAG 2.2 AA；常规文字 4.5:1；大字（≥24px，或 ≥18.66px 且字重 ≥700）3:1；
  非文本图形／控件边界 3:1；禁用控件豁免，仅记录比值，标「参考」。
- 结果来自声明的 CSS 颜色；未在浏览器中强制伪状态截图。

用法（在仓库根执行）：
    D:\\Python\\python.exe -X utf8 scripts\\审计界面对比度.py \\
        --out docs\\ui-redesign\\tokens\\08-对比度实测.csv
"""
from __future__ import annotations

import argparse
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOKENS_CSS = ROOT / "src" / "aal_ui" / "tokens.css"

TEXT_NORMAL = 4.5
TEXT_LARGE = 3.0
NON_TEXT = 3.0
WHITE = (255.0, 255.0, 255.0)

BASIS_NORMAL = "WCAG 2.2 AA 1.4.3 常规文字 4.5:1"
BASIS_LARGE = "WCAG 2.2 AA 1.4.3 大字 3:1"
BASIS_NON_TEXT = "WCAG 2.2 AA 1.4.11 非文本图形／控件边界 3:1"
BASIS_REFERENCE = "禁用／仅记录（不判）"


def row(rid, category, use, selector, fg, bg, font, kind, opacity=1.0, note=""):
    """一行实测定义；kind ∈ {text, nontext, reference}。"""
    return {
        "id": rid,
        "category": category,
        "use": use,
        "selector": selector,
        "fg": fg,
        "bg": bg,
        "font": font,
        "kind": kind,
        "opacity": opacity,
        "note": note,
    }


ROWS = [
    # ------------------------------------------------------------------ 正文
    row("TX-01", "正文", "主文字／白底", ".kv dd；.note-txt；.prop-item；.vtable td",
        "--ui-color-fg", "--ui-color-surface", "12px/400", "text",
        note="--text-1 经别名指向 --ui-color-fg"),
    row("TX-02", "正文", "主文字／浅表面", ".rp-head",
        "--ui-color-fg", "--ui-color-surface-subtle", "12px/600", "text",
        note="结果面板标题；底为 --bg-2（#fafafa）"),
    row("TX-03", "正文", "主文字／页面底（顶栏按钮悬停）", ".top-btn:hover",
        "--ui-color-fg", "--ui-color-bg", "12px/400", "text",
        note="悬停声明 .top-btn:hover{background:var(--bg-3);color:var(--text-1)}"),
    row("TX-04", "正文", "次文字／白底", ".sb-title；.tree-ptitle；.doc-bar .db-proj；.proj-field",
        "--ui-color-fg-soft", "--ui-color-surface", "12px/400", "text",
        note="部分为 600 字重，仍属常规字号"),
    row("TX-05", "正文", "次文字／浅表面", ".sel-text；.tool-tab；.log-body",
        "--ui-color-fg-soft", "--ui-color-surface-subtle", "12px/400", "text",
        note="选中文本摘要、工具页签、日志正文"),
    row("TX-06", "正文", "次文字／页面底", ".zoom-val（底 .tb-zoom）",
        "--ui-color-fg-soft", "--ui-color-bg", "12px/400", "text"),
    row("TX-07", "正文", "次文字／下沉底", ".tree-pid；.blk-role；.metric-row .mid；.step-no",
        "--ui-color-fg-soft", "--ui-color-surface-sunken", "11px/400", "text",
        note="底为 --bg-4（#f0f0f0）"),
    row("TX-08", "正文", "弱文字／白底", ".kv dt；.prop-id；.prop-op；.tool-note；.app-footer；.rb-sub",
        "--ui-color-fg-muted", "--ui-color-surface", "12px/400", "text",
        note="--text-3 经别名指向 --ui-color-fg-muted"),
    row("TX-09", "正文", "弱文字／浅表面", ".vtable th",
        "--ui-color-fg-muted", "--ui-color-surface-subtle", "12px/600", "text",
        note="校验表表头底为 --bg-2"),
    row("TX-10", "正文", "弱文字／页面底", ".doc-bar .db-doc；.pe-title",
        "--ui-color-fg-muted", "--ui-color-bg", "12px/400", "text",
        note="文档标签 12px；空预览标题 15px"),
    row("TX-11", "正文", "弱化文字／白底", ".step-desc；.tree-caret；.blk-meta；.note-meta；.metric-card .mk/.mn",
        "--ui-color-fg-disabled", "--ui-color-surface", "10px/400", "text",
        note="名为 disabled，实际用于说明／元信息等非禁用内容"),
    row("TX-12", "正文", "弱化文字／浅表面", ".rp-head span",
        "--ui-color-fg-disabled", "--ui-color-surface-subtle", "11px/400", "text"),
    row("TX-13", "正文", "弱化文字／页面底", ".preview-empty；.pe-hint",
        "--ui-color-fg-disabled", "--ui-color-bg", "12px/400", "text"),
    row("TX-14", "正文", "弱文字／下沉底（零计数徽标）", ".top-badge.zero",
        "--ui-color-fg-muted", "--ui-color-surface-sunken", "10px/600", "text"),
    row("TX-15", "正文", "实色弱化文字／白底", ".grid-tip；.ol-no",
        "--ui-color-fg-muted-solid", "--ui-color-surface", "11px/400", "text",
        note="旧 #8c8c8c 实色，不等同半透明弱文字"),
    row("TX-16", "正文", "强调色文字／白底", ".sb-cnt",
        "--ui-color-accent", "--ui-color-surface", "12px/600", "text",
        note="计数强调，12px 粗体仍按常规文字 4.5:1"),
    row("TX-17", "正文", "强调色文字／浅表面", ".tool-tab.active",
        "--ui-color-accent", "--ui-color-surface-subtle", "12px/600", "text"),
    row("TX-18", "正文", "强调色文字／强调浅底", ".step-item.active .step-txt；.note-tag；.prop-tag",
        "--ui-color-accent", "--ui-color-accent-subtle", "13px/600", "text",
        note="步骤名 13px/600；标签 10px/400，阈值为常规文字"),
    row("TX-19", "正文", "强调深色文字／强调 100 底", ".tree-head.sel .tree-pid；.tree-blk.sel .blk-role",
        "--ui-color-accent-pressed", "--ui-color-accent-subtle-strong", "11px/400", "text"),
    row("TX-20", "正文", "强调底上白字（步骤圆标）", ".step-item.active .step-no",
        "--ui-color-on-accent", "--ui-color-accent", "11px/600", "text"),
    row("TX-21", "正文", "强调底上白字（顶栏徽标）", ".top-badge",
        "--ui-color-on-accent", "--ui-color-accent", "10px/600", "text"),
    row("TX-22", "正文", "强调墨色文字／网格块底（未选）", ".grid-blk",
        "--ui-color-accent-ink", "--ui-color-accent-soft", "11px/400", "text",
        note="底色 rgba(24,144,255,.14) 按白底合成"),
    row("TX-23", "正文", "强调墨色文字／网格块底（选中）", ".grid-blk.sel",
        "--ui-color-accent-ink", "--ui-color-accent-selected", "11px/400", "text",
        note="底色 rgba(24,144,255,.28) 按白底合成"),
    row("TX-24", "正文", "主文字／强调浅底（选中树块）", ".tree-blk.sel",
        "--ui-color-fg", "--ui-color-accent-subtle", "12px/400", "text"),
    row("TX-25", "正文", "品牌字／深色底", ".brand",
        "--ui-color-on-accent", "--ui-color-inverse-surface", "11px/700", "text"),
    row("TX-26", "正文", "选中步骤说明（C：移除 opacity）", ".step-item.active .step-desc",
        "--ui-color-accent", "--ui-color-accent-subtle", "11px/400", "text",
        note="C 覆盖：移除 .step-desc 的 opacity:.7；accent on accent-subtle"),
    row("TX-27", "正文", "输入文字／白底", ".ne-field input；.ne-field textarea；.proj-field input/select",
        "--ui-color-fg", "--ui-color-surface", "12px/400", "text"),
    row("TX-28", "正文", "主文字／强调幽灵底", ".ol-ch-head",
        "--ui-color-fg", "--ui-color-accent-ghost", "12px/600", "text",
        note="底色 rgba(24,144,255,.07) 按白底合成"),
    row("TX-29", "正文", "主文字／强调柔底（悬停）", ".ol-sec:hover；.ol-ch-head:hover",
        "--ui-color-fg", "--ui-color-accent-soft", "12px/400", "text"),

    # --------------------------------------------------------------- 按钮控件
    row("BT-01", "按钮／控件", "主按钮文字（AntD 默认）", ".ant-btn-primary",
        "--ui-color-on-accent", "--ui-color-accent", "14px/400", "text",
        note="C 覆盖：.ant-btn-primary 使用 --ui-color-accent"),
    row("BT-02", "按钮／控件", "主按钮文字（AntD hover／focus）", ".ant-btn-primary:hover,:focus",
        "--ui-color-on-accent", "--ui-color-accent-pressed", "14px/400", "text",
        note="C 覆盖：hover／focus 用 --ui-color-accent-pressed"),
    row("BT-03", "按钮／控件", "主按钮文字（AntD active）", ".ant-btn-primary:active",
        "--ui-color-on-accent", "--ui-color-accent-pressed", "14px/400", "text",
        note="C 覆盖：active 用 --ui-color-accent-pressed"),
    row("BT-04", "按钮／控件", "主按钮文字（AntD disabled）", ".ant-btn-primary[disabled]",
        "rgba(0,0,0,.25)", "#f5f5f5", "14px/400", "reference",
        note="vendor [disabled] 未被覆盖；禁用控件豁免"),
    row("BT-05", "按钮／控件", "默认按钮文字（AntD）", ".ant-btn",
        "--ui-color-fg", "--ui-color-surface", "14px/400", "text",
        note="C 覆盖：.ant-btn 使用 --ui-color-fg"),
    row("BT-06", "按钮／控件", "默认按钮文字（AntD hover／focus）", ".ant-btn:hover,:focus",
        "--ui-color-accent", "--ui-color-surface", "14px/400", "text",
        note="C 覆盖：.ant-btn:hover／:focus 使用 --ui-color-accent"),
    row("BT-07", "按钮／控件", "默认按钮文字（AntD active）", ".ant-btn:active",
        "--ui-color-accent-pressed", "--ui-color-surface", "14px/400", "text",
        note="C 覆盖：.ant-btn:active 使用 --ui-color-accent-pressed"),
    row("BT-08", "按钮／控件", "默认按钮文字（AntD disabled）", ".ant-btn[disabled]",
        "rgba(0,0,0,.25)", "#f5f5f5", "14px/400", "reference",
        note="vendor [disabled] 未被覆盖；禁用控件豁免"),
    row("BT-09", "按钮／控件", "危险按钮文字（AntD 默认）", ".ant-btn-dangerous",
        "--ui-color-danger", "--ui-color-surface", "14px/400", "text",
        note="C 覆盖：.ant-btn-dangerous 使用 --ui-color-danger"),
    row("BT-10", "按钮／控件", "危险按钮文字（AntD hover／focus）", ".ant-btn-dangerous:hover,:focus",
        "--ui-color-danger", "--ui-color-surface-subtle", "14px/400", "text",
        note="C 覆盖：hover／focus 用 --ui-color-danger，底 --ui-color-surface-subtle"),
    row("BT-11", "按钮／控件", "危险按钮文字（AntD active）", ".ant-btn-dangerous:active",
        "--ui-color-danger", "--ui-color-surface-subtle", "14px/400", "text",
        note="C 覆盖：active 用 --ui-color-danger，底 --ui-color-surface-subtle"),
    row("BT-12", "按钮／控件", "文字按钮（AntD 默认）", ".ant-btn-text",
        "--ui-color-fg", "--ui-color-surface", "14px/400", "text",
        note="C 覆盖：.ant-btn-text 使用 --ui-color-fg"),
    row("BT-13", "按钮／控件", "文字按钮（AntD hover／focus）", ".ant-btn-text:hover,:focus",
        "--ui-color-fg", "--ui-color-surface-subtle", "14px/400", "text",
        note="C 覆盖：hover／focus 底 --ui-color-surface-subtle"),
    row("BT-14", "按钮／控件", "文字按钮（AntD active）", ".ant-btn-text:active",
        "--ui-color-fg", "--ui-color-bg", "14px/400", "text",
        note="C 覆盖：active 底 --ui-color-bg"),
    row("BT-15", "按钮／控件", "默认按钮边框（AntD）", ".ant-btn",
        "--ui-color-line-subtle", "--ui-color-surface", "-", "nontext",
        note="C 覆盖：.ant-btn 边框 --ui-color-line-subtle"),
    row("BT-16", "按钮／控件", "默认按钮边框（AntD hover／focus）", ".ant-btn:hover,:focus",
        "--ui-color-accent", "--ui-color-surface", "-", "nontext",
        note="C 覆盖：hover／focus 边框 --ui-color-accent"),
    row("BT-17", "按钮／控件", "默认按钮边框（AntD active）", ".ant-btn:active",
        "--ui-color-accent-pressed", "--ui-color-surface", "-", "nontext",
        note="C 覆盖：active 边框 --ui-color-accent-pressed"),
    row("BT-18", "按钮／控件", "默认按钮边框（AntD disabled）", ".ant-btn[disabled]",
        "#d9d9d9", "#f5f5f5", "-", "reference", note="vendor [disabled] 未被覆盖；禁用豁免"),
    row("BT-19", "按钮／控件", "主按钮填充对白底（AntD）", ".ant-btn-primary",
        "--ui-color-accent", "--ui-color-surface", "-", "nontext",
        note="C 覆盖：主按钮填充 --ui-color-accent 对白底"),
    row("BT-20", "按钮／控件", "输入框边框（AntD 默认）", ".ant-input",
        "--ui-color-line-subtle", "--ui-color-surface", "-", "nontext",
        note="C 覆盖：.ant-input 边框 --ui-color-line-subtle"),
    row("BT-21", "按钮／控件", "输入框边框（AntD hover）", ".ant-input:hover",
        "--ui-color-accent", "--ui-color-surface", "-", "nontext",
        note="C 覆盖：hover 边框 --ui-color-accent"),
    row("BT-22", "按钮／控件", "输入框边框（AntD focus）", ".ant-input:focus",
        "--ui-color-accent", "--ui-color-surface", "-", "nontext",
        note="C 覆盖：focus 边框 --ui-color-accent"),
    row("BT-23", "按钮／控件", "输入框占位文字（AntD）", ".ant-input::placeholder",
        "--ui-color-fg-muted", "--ui-color-surface", "14px/400", "text",
        note="C 覆盖：placeholder 用 --ui-color-fg-muted"),
    row("BT-24", "按钮／控件", "输入框已输入文字（AntD）", ".ant-input",
        "rgba(0,0,0,.85)", "#ffffff", "14px/400", "text", note="vendor 文字色未覆盖"),
    row("BT-25", "按钮／控件", "输入框文字（AntD disabled）", ".ant-input[disabled]",
        "rgba(0,0,0,.25)", "#f5f5f5", "14px/400", "reference",
        note="vendor [disabled] 未被覆盖；禁用豁免"),
    row("BT-26", "按钮／控件", "输入框边框（AntD disabled）", ".ant-input[disabled]",
        "#d9d9d9", "#f5f5f5", "-", "reference",
        note="vendor [disabled] 未被覆盖；禁用豁免"),
    row("BT-27", "按钮／控件", "表单输入／下拉边框", ".proj-field input, .proj-field select",
        "--ui-color-line-subtle", "--ui-color-surface", "-", "nontext",
        note="border:var(--ui-color-line-subtle)；UI 控件边界"),
    row("BT-28", "按钮／控件", "批注编辑输入／文本域边框", ".ne-field input, .ne-field textarea",
        "--ui-color-line", "--ui-color-surface", "-", "nontext",
        note="border:var(--ui-color-line)；UI 控件边界"),
    row("BT-29", "按钮／控件", "大纲移动按钮边框", ".ol-btn",
        "--ui-color-control-border", "--ui-color-surface", "-", "nontext",
        note="var(--ui-color-control-border)→#8c8c8c；UI 控件边界"),
    row("BT-30", "按钮／控件", "大纲移动按钮文字（opacity .75）", ".ol-mv .ol-btn",
        "--ui-color-fg", "--ui-color-surface", "10px/400", "text", opacity=0.75,
        note="C 覆盖：.ol-mv opacity .45→.75；悬停恢复为 1"),
    row("BT-31", "按钮／控件", "步骤菜单键盘焦点环", ".step-item:focus-visible",
        "--ui-color-accent", "--ui-color-surface", "-", "nontext",
        note="outline:2px solid var(--primary)；非文本 3:1"),
    row("BT-32", "按钮／控件", "工具页签激活下划线", ".tool-tab.active",
        "--ui-color-accent", "--ui-color-surface-subtle", "-", "nontext"),
    row("BT-33", "按钮／控件", "大纲移动按钮文字（disabled opacity .3）", ".ol-btn:disabled",
        "--ui-color-fg", "--ui-color-surface", "10px/400", "reference", opacity=0.3,
        note="禁用控件豁免（未改）"),
    row("BT-34", "按钮／控件", "危险按钮边框（AntD 默认）", ".ant-btn-dangerous",
        "--ui-color-danger", "--ui-color-surface", "-", "nontext",
        note="C 覆盖：危险按钮边框 --ui-color-danger"),
    row("BT-35", "按钮／控件", "危险按钮边框（AntD hover／focus）", ".ant-btn-dangerous:hover,:focus",
        "--ui-color-danger", "--ui-color-surface-subtle", "-", "nontext",
        note="C 覆盖：hover／focus 边框 --ui-color-danger"),
    row("BT-36", "按钮／控件", "危险按钮边框（AntD active）", ".ant-btn-dangerous:active",
        "--ui-color-danger", "--ui-color-surface-subtle", "-", "nontext",
        note="C 覆盖：active 边框 --ui-color-danger"),
    row("BT-37", "按钮／控件", "输入框焦点外圈阴影（AntD）", ".ant-input:focus",
        "--ui-color-accent", "--ui-color-surface", "-", "nontext",
        note="C 覆盖：box-shadow 用 --ui-color-accent（原 vendor alpha .2）"),

    # ------------------------------------------------------------------ 状态
    row("ST-01", "状态", "校验通过文字", ".vpass",
        "--ui-color-success", "--ui-color-surface", "12px/600", "text",
        note="--success 经别名指向 --ui-color-success"),
    row("ST-02", "状态", "校验失败文字", ".vfail",
        "--ui-color-danger", "--ui-color-surface", "12px/600", "text",
        note="--error 经别名指向 --ui-color-danger"),
    row("ST-03", "状态", "告警标签文字／底", ".warn-tag",
        "--ui-color-warning-text", "--ui-color-warning-subtle", "10px/400", "text"),
    row("ST-04", "状态", "已批准批注标签文字／底", ".note-item.is-approve .note-tag",
        "--ui-color-success-text", "--ui-color-success-subtle", "10px/400", "text"),
    row("ST-05", "状态", "建档错误提示文字", ".proj-msg",
        "--ui-color-danger-text", "--ui-color-surface", "12px/400", "text"),
    row("ST-06", "状态", "结果图标：成功底白字", ".rb-icon.ok",
        "--ui-color-on-accent", "--ui-color-success", "22px/700", "text",
        note="22px 粗体按大字 3:1"),
    row("ST-07", "状态", "结果图标：失败底白字", ".rb-icon.err",
        "--ui-color-on-accent", "--ui-color-danger", "22px/700", "text"),
    row("ST-08", "状态", "结果图标：进行中底白字", ".rb-icon.busy",
        "--ui-color-on-accent", "--ui-color-accent", "22px/700", "text"),
    row("ST-09", "状态", "结果图标：中性底", ".rb-icon",
        "--ui-color-fg-soft", "--ui-color-surface-sunken", "22px/700", "text"),
    row("ST-10", "状态", "状态栏成功圆点", ".ft-dot.ok",
        "--ui-color-success", "--ui-color-surface", "-", "nontext"),
    row("ST-11", "状态", "状态栏失败圆点", ".ft-dot.err",
        "--ui-color-danger", "--ui-color-surface", "-", "nontext"),
    row("ST-12", "状态", "状态栏告警圆点", ".ft-dot.warn",
        "--ui-color-warning", "--ui-color-surface", "-", "nontext"),
    row("ST-13", "状态", "状态栏进行中圆点", ".ft-dot.busy",
        "--ui-color-accent", "--ui-color-surface", "-", "nontext"),
    row("ST-14", "状态", "状态栏中性圆点", ".ft-dot",
        "--ui-color-fg-disabled", "--ui-color-surface", "-", "nontext"),
    row("ST-15", "状态", "已批准批注左边条", ".note-item.is-approve",
        "--ui-color-success", "--ui-color-surface", "-", "nontext",
        note="状态另有批准标签文字承载，颜色非唯一载体"),
    row("ST-16", "状态", "已批准提案左边条", ".prop-item.prop-approved",
        "--ui-color-success", "--ui-color-surface", "-", "nontext",
        note="状态另有标签／文字承载，颜色非唯一载体"),
    row("ST-17", "状态", "待处理批注左边条", ".note-item:not(.is-approve)",
        "--ui-color-accent", "--ui-color-surface", "-", "nontext"),
    row("ST-18", "状态", "待审提案左边条", ".prop-item.prop-pending",
        "--ui-color-accent", "--ui-color-surface", "-", "nontext"),
    row("ST-19", "状态", "已拒绝／已过期提案左边条", ".prop-item.prop-rejected, .prop-item.prop-stale",
        "--ui-color-line-muted", "--ui-color-surface", "-", "nontext"),
    row("ST-20", "状态", "已拒绝／已过期提案正文（C：移除容器 opacity）",
        ".prop-item.prop-rejected, .prop-item.prop-stale",
        "--ui-color-fg", "--ui-color-surface-subtle", "12px/400", "text",
        note="C 覆盖：移除整卡 opacity:.72，改用 --ui-color-surface-subtle 底"),
    row("ST-21", "状态", "已拒绝／已过期提案编号（C：移除容器 opacity）",
        ".prop-item.prop-rejected .prop-id, .prop-item.prop-stale .prop-id",
        "--ui-color-fg-muted", "--ui-color-surface-subtle", "11px/400", "text",
        note="C 覆盖：移除整卡 opacity:.72，弱文字色 on surface-subtle"),

    # ------------------------------------------------------------- 图形／非文本
    row("GR-01", "图形", "浅分隔线／卡片描边", "--ui-color-line-subtle（--border-1）",
        "--ui-color-line-subtle", "--ui-color-surface", "-", "nontext",
        note="#f0f0f0；用于卡片、分区、工具栏底边等，非全部属控件边界"),
    row("GR-02", "图形", "分隔线／容器描边", "--ui-color-line（--border-2）",
        "--ui-color-line", "--ui-color-surface", "-", "nontext",
        note="#d9d9d9；用于 .more-list、.result-banner、.db-div 等"),
    row("GR-03", "图形", "网格线", "--ui-color-grid-line",
        "--ui-color-grid-line", "--ui-color-surface", "-", "nontext",
        note="rgba(0,0,0,.08) 按白底合成；装饰性网格线"),
    row("GR-04", "图形", "网格画板边框", "--ui-color-grid-border",
        "--ui-color-grid-border", "--ui-color-surface", "-", "nontext",
        note="rgba(0,0,0,.14) 按白底合成"),
    row("GR-05", "图形", "网格块边框（未选）", ".grid-blk",
        "--ui-color-accent-border", "--ui-color-surface", "-", "nontext",
        note="rgba(24,144,255,.55) 按白底合成；实际贴邻强调柔底"),
    row("GR-06", "图形", "网格块边框（选中）", ".grid-blk.sel",
        "--ui-color-accent-vivid", "--ui-color-accent-selected", "-", "nontext",
        note="选中底色按白底合成"),
    row("GR-07", "图形", "网格拖拽手柄", ".grid-handle",
        "--ui-color-accent-vivid", "--ui-color-surface", "-", "nontext"),
    row("GR-08", "图形", "滚动条滑块", "::-webkit-scrollbar-thumb",
        "--ui-color-scrollbar-thumb", "--ui-color-surface", "-", "reference",
        note="rgba(0,0,0,.15) 按白底合成；仅记录"),
    row("GR-09", "图形", "加载指示环", ".ant-spin",
        "--ui-color-accent", "--ui-color-surface", "-", "nontext",
        note="border-top-color:var(--primary)"),
    row("GR-10", "图形", "选中树块左边条", ".tree-blk.sel",
        "--ui-color-accent", "--ui-color-accent-subtle", "-", "nontext"),
]


def _strip_comments(text: str) -> str:
    return re.sub(r"/\*.*?\*/", "", text, flags=re.S)


def parse_tokens(text: str) -> dict[str, str]:
    """读 tokens.css :root 内的自定义属性。"""
    out: dict[str, str] = {}
    for name, value in re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", _strip_comments(text)):
        out[name] = value.strip()
    return out


def resolve(expr: str, tokens: dict[str, str], depth: int = 0) -> str:
    """把 var(--x) 或令牌名解析为字面色；最多 10 层。"""
    if depth > 10:
        raise ValueError("令牌引用过深：%s" % expr)
    expr = expr.strip()
    if expr.startswith("var(") and expr.endswith(")"):
        name = expr[4:-1].strip()
    elif expr.startswith("--"):
        name = expr
    else:
        return expr
    if name not in tokens:
        raise KeyError("未定义的令牌：%s" % name)
    return resolve(tokens[name], tokens, depth + 1)


def parse_color(value: str) -> tuple[float, float, float, float]:
    """解析 #rgb、#rrggbb、#rrggbbaa、rgb()/rgba()、transparent。"""
    v = value.strip().lower()
    if v == "transparent":
        return (0.0, 0.0, 0.0, 0.0)
    if v.startswith("#"):
        h = v[1:]
        if len(h) in (3, 4):
            h = "".join(c * 2 for c in h)
        if len(h) not in (6, 8):
            raise ValueError("无法解析颜色：%s" % value)
        r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
        a = int(h[6:8], 16) / 255.0 if len(h) == 8 else 1.0
        return (float(r), float(g), float(b), a)
    m = re.fullmatch(r"rgba?\(([^)]+)\)", v)
    if m:
        parts = [p.strip() for p in m.group(1).split(",")]
        if len(parts) not in (3, 4):
            raise ValueError("无法解析颜色：%s" % value)
        r, g, b = (float(p) for p in parts[:3])
        a = float(parts[3]) if len(parts) == 4 else 1.0
        return (r, g, b, a)
    raise ValueError("无法解析颜色：%s" % value)


def composite(fg: tuple[float, float, float, float],
              bg: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    """把半透明 fg 叠在不透明 bg 上（bg 的 alpha 必须为 1）。"""
    a = fg[3]
    return (fg[0] * a + bg[0] * (1 - a), fg[1] * a + bg[1] * (1 - a),
            fg[2] * a + bg[2] * (1 - a), 1.0)


def channel_linear(c: float) -> float:
    s = c / 255.0
    if s <= 0.04045:
        return s / 12.92
    return ((s + 0.055) / 1.055) ** 2.4


def luminance(rgb: tuple[float, float, float, float]) -> float:
    return (0.2126 * channel_linear(rgb[0]) + 0.7152 * channel_linear(rgb[1])
            + 0.0722 * channel_linear(rgb[2]))


def contrast_ratio(fg: tuple[float, float, float, float],
                   bg: tuple[float, float, float, float]) -> float:
    l1, l2 = luminance(fg), luminance(bg)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def to_hex(rgb: tuple[float, float, float, float]) -> str:
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(c))) for c in rgb[:3])


def parse_font(font: str) -> tuple[float, int] | None:
    m = re.fullmatch(r"(\d+(?:\.\d+)?)px/(\d+)", font.strip())
    if not m:
        return None
    return float(m.group(1)), int(m.group(2))


def _quantize(rgb: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    """按浏览器 8 位通道取整；与手册样本脚本对 #RRGGBB 的复算口径一致。"""
    return (float(round(rgb[0])), float(round(rgb[1])), float(round(rgb[2])), 1.0)


def measure(spec: dict, tokens: dict[str, str]) -> dict:
    bg = parse_color(resolve(spec["bg"], tokens))
    if bg[3] < 1.0:
        bg = composite(bg, (*WHITE, 1.0))
    bg = _quantize(bg)
    fg = parse_color(resolve(spec["fg"], tokens))
    fg = composite(fg, bg)
    if spec["opacity"] < 1.0:
        fg = composite((fg[0], fg[1], fg[2], spec["opacity"]), bg)
    fg = _quantize(fg)
    ratio = contrast_ratio(fg, bg)

    kind = spec["kind"]
    if kind == "text":
        parsed = parse_font(spec["font"])
        if parsed is None:
            raise ValueError("%s：文字行缺少 字号px/字重" % spec["id"])
        px, weight = parsed
        if px >= 24 or (weight >= 700 and px >= 18.66):
            threshold, basis = TEXT_LARGE, BASIS_LARGE
        else:
            threshold, basis = TEXT_NORMAL, BASIS_NORMAL
    elif kind == "nontext":
        threshold, basis = NON_TEXT, BASIS_NON_TEXT
    elif kind == "reference":
        threshold, basis = None, BASIS_REFERENCE
    else:
        raise ValueError("%s：未知 kind %s" % (spec["id"], kind))

    if threshold is None:
        result = "参考"
    else:
        result = "PASS" if ratio >= threshold else "FAIL"
    return {
        "id": spec["id"],
        "category": spec["category"],
        "use": spec["use"],
        "selector": spec["selector"],
        "foreground": spec["fg"],
        "background": spec["bg"],
        "fg_resolved": to_hex(fg),
        "bg_resolved": to_hex(bg),
        "font": spec["font"],
        "threshold": "" if threshold is None else "%.1f" % threshold,
        "ratio": "%.2f" % ratio,
        "result": result,
        "basis": basis,
        "note": spec["note"],
    }


COLUMNS = [
    "id", "category", "use", "selector", "foreground", "background",
    "fg_resolved", "bg_resolved", "font", "threshold", "ratio", "result", "basis", "note",
]


def main() -> int:
    parser = argparse.ArgumentParser(description="S2 界面对比度实测（只读）")
    parser.add_argument("--tokens", default=str(TOKENS_CSS), help="界面令牌 CSS 路径")
    parser.add_argument("--out", default="", help="输出 CSV 路径；省略则只打印汇总")
    args = parser.parse_args()

    tokens = parse_tokens(Path(args.tokens).read_text(encoding="utf-8"))
    ids = [spec["id"] for spec in ROWS]
    if len(ids) != len(set(ids)):
        raise SystemExit("审计表 ID 重复")
    results = [measure(spec, tokens) for spec in ROWS]

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=COLUMNS)
            writer.writeheader()
            writer.writerows(results)
        print("已写入 %s（%d 行）" % (out, len(results)))

    counts: dict[str, dict[str, int]] = {}
    for r in results:
        c = counts.setdefault(r["category"], {"PASS": 0, "FAIL": 0, "参考": 0})
        c[r["result"]] += 1
    total = {k: sum(v[k] for v in counts.values()) for k in ("PASS", "FAIL", "参考")}
    print("总览：%d 对；PASS %d；FAIL %d；参考 %d"
          % (len(results), total["PASS"], total["FAIL"], total["参考"]))
    for cat, c in counts.items():
        print("  %s：PASS %d／FAIL %d／参考 %d" % (cat, c["PASS"], c["FAIL"], c["参考"]))
    print("不达标：")
    for r in results:
        if r["result"] == "FAIL":
            print("  %s %s/%s：%s（需 %s）%s"
                  % (r["id"], r["ratio"], r["threshold"], r["use"], r["threshold"], r["selector"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
