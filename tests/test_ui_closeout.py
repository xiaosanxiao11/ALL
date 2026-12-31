# -*- coding: utf-8 -*-
"""S2 UI 收尾补测：键盘激活、抽屉 Esc、按钮焦点环与 favicon 的静态守卫。"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "src" / "aal_ui"


def _js():
    return (UI / "app.js").read_text(encoding="utf-8")


def _css():
    css = (UI / "app.css").read_text(encoding="utf-8")
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def test_view_buttons_switch_edit_and_export():
    js = _js()
    assert "function setView(v)" in js
    assert "function setCleanPreview(on)" in js
    assert "$$('.view-btn').forEach((b) => {" in js
    assert "b.onclick = () => setView(b.dataset.view);" in js
    html = (UI / "index.html").read_text(encoding="utf-8")
    assert 'data-view="edit"' in html and 'data-view="export"' in html
    assert 'id="btnCleanPreview"' in html and 'id="btnExitClean"' in html


def test_drawers_focus_management_and_escape_close():
    js = _js()
    assert "if (e.key !== 'Escape') return;" in js
    assert "function openProposalDrawer()" in js and "close.focus();" in js
    assert "function closeProposalDrawer()" in js
    assert "const opener = $('#btnProposals');" in js
    assert "toolsOpener = document.activeElement" in js
    assert "function closeToolsDrawer()" in js
    assert "const back = toolsOpener && document.contains(toolsOpener) ? toolsOpener : $('#btnSpecTools');" in js
    esc_block = js[js.index("/* 键盘：Esc 关闭当前打开的抽屉"):]
    esc_block = esc_block[:esc_block.index("$('#btnApprovePage')")]
    assert "closeProposalDrawer();" in esc_block
    assert "closeToolsDrawer();" in esc_block


def test_antd_buttons_have_visible_focus_ring():
    css = _css()
    m = re.search(r"\.ant-btn:focus-visible\s*\{([^}]*)\}", css)
    assert m, ".ant-btn:focus-visible rule not found"
    body = m.group(1)
    assert "outline: var(--ui-stroke-medium) solid var(--ui-color-accent);" in body
    assert "outline-offset: 2px;" in body


def test_index_declares_inline_favicon_to_avoid_404():
    html = (UI / "index.html").read_text(encoding="utf-8")
    assert '<link rel="icon" href="data:,">' in html
