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
    assert "if (S.view !== 'edit' || S.cleanPreview) return;" in js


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
    assert "await loadNotes({ silent: true });" in init
