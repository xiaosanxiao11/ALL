# -*- coding: utf-8 -*-
"""S3-R3 工作流与阶段模型：编辑／导出与并入双视图＋干净预览，取消 1-2-3 强制阶段。"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "src" / "aal_ui"


def _html():
    return (UI / "index.html").read_text(encoding="utf-8")


def _js():
    return (UI / "app.js").read_text(encoding="utf-8")


def _css():
    return (UI / "app.css").read_text(encoding="utf-8")


def test_index_has_two_views_and_clean_preview_no_step_menu():
    html = _html()
    for needle in (
        'id="btnViewEdit"', 'data-view="edit"', 'id="btnViewExport"',
        'data-view="export"', 'data-panel="edit"', 'data-panel="export"',
        'id="btnCleanPreview"', 'id="btnExitClean"', 'id="resultArea"',
    ):
        assert needle in html, needle
    assert 'id="stepMenu"' not in html
    assert 'id="btnToModify"' not in html
    assert 'class="step-item' not in html


def test_appjs_uses_view_state_and_clean_preview():
    js = _js()
    assert "view: 'edit'" in js and "cleanPreview: false" in js
    assert "function viewText()" in js
    assert "function setView(v)" in js
    assert "function setCleanPreview(on)" in js
    assert "S.phase" not in js
    assert "setPhase" not in js
    assert "document.body.classList.toggle('view-edit', edit);" in js
    assert "document.body.classList.toggle('clean-preview', S.cleanPreview);" in js
    assert "S.view !== 'edit' || !S.notesLoaded" in js
    assert "if (S.cleanPreview)" in js
    # 选择/批注在编辑视图直接可用，不再需要切到“修改”阶段
    assert "if (S.view !== 'edit' || S.cleanPreview || S.gridEdit) return;" in js


def test_css_has_view_and_clean_preview_rules():
    css = _css()
    assert ".view-switch {" in css
    assert ".view-btn {" in css
    assert "body.view-export .app-sider" in css
    assert "body.clean-preview .doc-bar" in css
    assert ".clean-exit {" in css


def test_init_loads_notes_and_edit_view_by_default():
    js = _js()
    init = js[js.index("(async function init()"):]
    assert "setView('edit');" in init
    assert "setPreviewMode('edit');" in init
    assert "await loadNotes({ silent: true });" in init
    assert "if (S.spec) await doPreview();" in init


def test_toolbar_regrouped_and_preview_mode_in_toolbar():
    html = _html()
    top = html[:html.index('class="toolbar"')]
    toolbar = html[html.index('class="toolbar"'):html.index('class="app-body"')]
    assert 'id="previewSwitch"' not in top, "顶栏只做信息预览，不放预览模式"
    assert 'id="viewSwitch"' not in top, "视图切换移入工具条"
    assert 'id="previewSwitch"' in toolbar
    assert 'id="btnPreviewEdit"' in toolbar
    assert 'id="btnCleanPreview"' in toolbar
    assert html.count('class="tb-cluster"') >= 3
    edit = html[html.index('data-panel="edit"'):html.index('data-panel="export"')]
    assert 'id="btnRefreshPreview"' in edit
    assert 'id="btnPreview"' in edit and 'id="btnApplyNotes"' not in edit
    assert 'id="btnApplyNotes"' in html, "应用批注移入右栏批注区"
    assert 'id="pageMenu"' in edit and 'id="btnPagePlan"' not in html
    assert 'id="btnPreviewGrid"' in toolbar
    js = _js()
    assert "$('#btnPreviewEdit').onclick = () => setPreviewMode('edit');" in js
    assert "$('#btnPreviewGrid').onclick = () => setPreviewMode('grid');" in js


def test_edit_preview_shows_block_borders_and_info_in_frame():
    js = _js()
    assert "function syncPreviewBlockInfo()" in js
    assert "function syncPreviewChrome()" in js
    assert "data-aal-info" in js
    assert "aal-edit-overlay" in js
    assert ".aal-edit-overlay .blk{" in js
    assert ".aal-edit-overlay .blk::after{" in js
    assert "outline:0.35mm dashed" in js


def test_toolbar_is_full_width_and_panel_boundaries_aligned():
    html = _html()
    assert html.index('</header>') < html.index('class="toolbar"') < html.index('class="app-body"')
    css = _css()
    # 左栏旧步骤菜单的顶部残留线已移除，改为与右栏头同高的栏头
    assert "border-top: var(--ui-stroke-thin) solid var(--border-1); margin-top: var(--ui-space-2); padding-top: var(--ui-space-10);" not in css
    assert "height: 44px; padding: 0 var(--ui-space-16);" in css
    # 顶栏与面板分隔线统一使用同一细线令牌
    assert ".doc-bar { gap: var(--ui-space-10); padding: 0 var(--ui-space-14); background: var(--bg-1); border-bottom: var(--ui-stroke-thin) solid var(--border-1); }" in css
    assert "border-bottom: var(--ui-stroke-thin) solid var(--ui-color-surface-sunken);" in css
