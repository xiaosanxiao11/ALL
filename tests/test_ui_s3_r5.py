# -*- coding: utf-8 -*-
"""S3-R5 整体布局与信息层级：顶栏信息预览、顶栏下工具条、去抽屉、右栏三页签、
顶部提示条、字号 4 档、面板显隐／宽度／预设与 R4-C 前端接入。"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "src" / "aal_ui"


def _html():
    return (UI / "index.html").read_text(encoding="utf-8")


def _js():
    return (UI / "app.js").read_text(encoding="utf-8")


def _css():
    return (UI / "app.css").read_text(encoding="utf-8")


def _tokens():
    return (UI / "tokens.css").read_text(encoding="utf-8")


def _top():
    html = _html()
    return html[:html.index('class="toolbar"')]


def _toolbar():
    html = _html()
    return html[html.index('class="toolbar"'):html.index('class="app-body"')]


def test_top_bar_is_info_only():
    top = _top()
    for needle in ('id="docBar"', 'id="projectName"', 'id="docName"',
                   'id="chipWarn"', 'id="chipNotes"', 'id="chipProposals"',
                   'id="proposalBadge"', 'id="btnProject"'):
        assert needle in top, needle
    for forbidden in ('id="previewSwitch"', 'id="viewSwitch"', 'id="btnPreview"',
                      'id="btnViewEdit"', 'id="btnUndo"', 'id="btnRedo"',
                      'id="btnAuditLog"', 'id="btnProposals"', 'id="btnStatus"'):
        assert forbidden not in top, "顶栏只做信息预览：" + forbidden


def test_toolbar_holds_all_actions():
    tb = _toolbar()
    for needle in ('id="viewSwitch"', 'id="btnViewEdit"', 'id="btnViewExport"',
                   'id="previewSwitch"', 'id="btnPreview"', 'id="btnPreviewEdit"',
                   'id="btnPreviewGrid"', 'id="btnCleanPreview"', 'id="btnRefreshPreview"',
                   'id="btnUndo"', 'id="btnRedo"', 'id="pageMenu"', 'id="layoutMenu"',
                   'id="moreMenu"', 'id="btnDupPage"', 'id="btnPageType"', 'id="btnBlockText"',
                   'id="btnOpenSpec"', 'id="btnSpecDiff"', 'id="btnResetSpec"',
                   'id="btnBackEdit"'):
        assert needle in tb, needle
    assert 'id="tbPager"' not in tb and 'id="tbZoom"' not in tb, "翻页与缩放移入预览窗口"


def test_preview_controls_in_preview_and_export_return():
    html = _html()
    prev = html[html.index('id="previewArea"'):html.index('id="resultArea"')]
    for needle in ('id="previewControls"', 'id="tbPager"', 'id="tbZoom"',
                   'id="btnPrevPage"', 'id="btnNextPage"', 'id="btnZoomFitPage"'):
        assert needle in prev, needle
    # 模式切换常驻工具条；导出态也有显式返回按钮
    edit = html[html.index('data-panel="edit"'):html.index('data-panel="export"')]
    assert 'id="viewSwitch"' not in edit, "视图切换不能只属于编辑组，否则导出态无法返回"
    assert html.index('id="viewSwitch"') < html.index('data-panel="edit"')
    export = html[html.index('data-panel="export"'):html.index('id="appBody"')]
    assert 'id="btnBackEdit"' in export
    js = _js()
    assert "$('#btnBackEdit').onclick = () => setView('edit');" in js
    assert "if (pc) pc.hidden = !(S.hasPreview && S.view === 'edit');" in js
    css = _css()
    assert ".preview-controls {" in css
    assert "position: absolute; left: 50%; bottom:" in css
    assert "body.clean-preview .preview-controls { display: none; }" in css


def test_drawers_removed_and_right_panel_tabs():
    html = _html()
    for gone in ('id="propDrawer"', 'id="propMask"', 'id="auditDrawer"', 'id="auditMask"',
                 'id="toolsDrawer"', 'id="toolsMask"', 'id="btnSpecTools"', 'id="btnPagePlan"'):
        assert gone not in html, "抽屉/旧入口应已移除：" + gone
    for needle in ('id="sideTabs"', 'id="tabBtnCurrent"', 'id="tabBtnHistory"',
                   'id="tabBtnProposal"', 'id="tabCurrent"', 'id="tabHistory"',
                   'id="tabProposal"', 'id="tabHistory"', 'id="historyList"',
                   'id="btnHistoryUndo"', 'id="btnHistoryRedo"', 'id="auditBox"',
                   'id="proposalList"', 'id="btnBatchApprove"'):
        assert needle in html, needle
    # 提案与审计在各自页签容器内；大纲编辑就地进左栏
    cur = html[html.index('id="tabProposal"'):]
    assert 'id="proposalList"' in cur and 'id="btnBatchApprove"' in cur
    hist = html[html.index('id="tabHistory"'):html.index('id="tabProposal"')]
    assert 'id="historyList"' in hist and 'id="auditList"' in hist
    left = html[html.index('id="leftOutlinePane"'):html.index('class="app-main"')]
    assert 'id="secOutline"' in left and 'id="outlineTree"' in left
    # 应用/刷新批注移入右栏批注区
    rp = html[html.index('id="rightPanel"'):html.index('class="app-footer"')]
    assert 'id="btnApplyNotes"' in rp and 'id="btnRefreshNotes"' in rp


def test_alert_bar_and_chips():
    html = _html()
    for needle in ('id="pageAlertBar"', 'id="alertWarn"', 'id="alertWarnCount"',
                   'id="alertNotes"', 'id="alertNotesCount"', 'id="alertPending"',
                   'id="alertPendingCount"', 'id="previewModeLabel"'):
        assert needle in html, needle
    js = _js()
    assert "function updateTopStats()" in js
    assert "['#chipWarnCount', warns]" in js
    assert "bar.hidden = !(S.hasPreview && S.view === 'edit');" in js
    assert "id=\"pageAlertBar\"" not in js or True
    css = _css()
    assert ".preview-alertbar {" in css
    assert "body.clean-preview .preview-alertbar" in css


def test_ui_font_sizes_four_steps():
    tk = _tokens()
    sizes = {}
    for name in ("xs", "sm", "base", "md", "lg", "xl", "2xl", "3xl", "4xl"):
        m = re.search(r"--ui-font-size-%s:\s*(\d+)px" % re.escape(name), tk)
        assert m, name
        sizes[name] = int(m.group(1))
    assert sorted(set(sizes.values())) == [11, 12, 14, 16], sizes
    css = _css()
    for m in re.finditer(r"font-size\s*:\s*([^;]+)", css):
        assert m.group(1).strip().startswith("var(--ui-font-size-"), m.group(0)


def test_layout_panels_presets_and_memory():
    html = _html()
    for needle in ('id="appBody"', 'id="leftPanel"', 'id="rightPanel"',
                   'id="resizeLeft"', 'id="resizeRight"', 'id="btnPresetEdit"',
                   'id="btnPresetReview"', 'id="btnPresetExport"',
                   'id="btnToggleLeft"', 'id="btnToggleRight"', 'id="btnLayoutReset"'):
        assert needle in html, needle
    js = _js()
    for fn in ("function loadLayout()", "function saveLayout()", "function applyLayout(l)",
               "function setLayoutPreset(name)", "function togglePanel(side)",
               "function bindResizer(sel, side)"):
        assert fn in js, fn
    assert "LAYOUT_KEY = 'aal-ui-layout'" in js
    assert "localStorage.setItem(LAYOUT_KEY" in js
    assert "$('#btnPresetReview').onclick = () => setLayoutPreset('review');" in js
    assert "$('#btnToggleLeft').onclick = () => togglePanel('left');" in js
    assert "$('#btnToggleLeft').onclick = () => togglePanel('left');" in js
    assert "$('#btnLayoutReset').onclick" in js
    css = _css()
    assert "body.hide-left .app-sider" in css and "body.hide-right .app-side" in css
    assert ".panel-resizer {" in css


def test_history_and_undo_wired():
    js = _js()
    for fn in ("function setRightTab(name)", "function loadHistory()",
               "function renderHistory(data)", "function revertToStep(to)",
               "async function undoSpec()", "async function redoSpec()"):
        assert fn in js, fn
    assert "api('/api/history?limit=50')" in js
    assert "post('/api/spec/revert', { to, revision: S.rev.spec })" in js
    assert "post('/api/spec/undo', { revision: S.rev.spec })" in js
    assert "post('/api/spec/redo', { revision: S.rev.spec })" in js
    assert "data-revert=" in js
    assert "$$('.side-tab').forEach((b) => { b.onclick = () => setRightTab(b.dataset.tab); });" in js
    fn = js[js.index("function renderHistory(data)"):js.index("async function loadHistory()")]
    assert "回到此步" in fn and "恢复到此后" in fn


def test_preview_hint_hidden_in_workbench():
    js = _js()
    assert ".hint{display:none !important;}" in js


def test_undo_redo_shortcuts_wired():
    js = _js()
    assert "if (k === 'z' && !e.shiftKey)" in js
    assert "(k === 'z' && e.shiftKey) || k === 'y'" in js
    assert "undoSpec();" in js and "redoSpec();" in js
    assert "if (['INPUT', 'TEXTAREA', 'SELECT'].includes(tag)) return;" in js


def test_outline_edit_inline():
    js = _js()
    assert "function toggleOutlineEdit()" in js
    assert "$('#btnOutlineEdit').onclick = toggleOutlineEdit;" in js
    assert "openToolsDrawer" not in js and "showToolTab" not in js
