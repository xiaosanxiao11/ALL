# -*- coding: utf-8 -*-
"""S3-R1 审阅主链路：单页翻页、右栏随页重排、高级入口显性化、大纲覆盖缺口、只冻结预览区。"""
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "src" / "aal_ui"


def _html():
    return (UI / "index.html").read_text(encoding="utf-8")


def _js():
    return (UI / "app.js").read_text(encoding="utf-8")


def _css():
    return (UI / "app.css").read_text(encoding="utf-8")


def test_index_has_pager_structure_and_preview_only_mask():
    html = _html()
    for needle in (
        'id="tbPager"', 'id="btnFirstPage"', 'id="btnPrevPage"',
        'id="btnNextPage"', 'id="pageIndicator"', 'id="btnZoomFitPage"',
        'id="previewMask"', 'id="previewMaskText"',
        'id="structTabs"', 'data-struct="pages"', 'data-struct="outline"',
        'id="leftOutlinePane"', 'id="leftOutline"', 'id="outlineCoverage"',
        'id="btnOutlineEdit"', 'id="pageInfo"', 'id="specMetaBox"',
        'id="btnPreviewGrid"', 'id="pageMenu"',
    ):
        assert needle in html, needle


def test_preview_uses_preview_mask_and_request_sequence():
    js = _js()
    block = js[js.index("async function doPreview()"):js.index("function renderMetrics()")]
    assert "busyPreview(true" in block
    assert "busy(true" not in block
    assert "S.previewSeq" in block
    assert "seq !== S.previewSeq" in block
    assert "applyPageView();" in block


def test_single_page_view_and_wheel_navigation_wired():
    js = _js()
    assert "function applyPageView()" in js
    assert ".page.aal-cur" in js
    assert "function stepPage(delta)" in js
    assert "function wheelStep(delta)" in js
    assert "wheelStep(e.deltaY > 0 ? 1 : -1)" in js
    assert "['PageDown', 'PageUp', 'Home', 'End']" in js
    assert "function zoomFitPage()" in js
    assert "function scrollToPage(" in js
    scroll = js[js.index("function scrollToPage("):js.index("/* ============================ 生成：预览")]
    assert "setCurrentPage(pid" in scroll


def test_right_panel_follows_current_page_and_outline_gaps():
    js = _js()
    assert "function renderPagePanel()" in js
    assert "function renderLeftOutline(data)" in js
    assert "function setStructMode(mode)" in js
    assert "尚无页规格" in js
    assert "sectionPageMap" in js
    # 当前页信息由 renderPagePanel 输出到 pageInfo，并在切页时刷新
    block = js[js.index("function setCurrentPage("):js.index("function stepPage(")]
    assert "renderPagePanel();" in block
    assert "renderNotesSummary();" in block
    # 网格编辑入口改到预览模式切换；页计划仍直达抽屉
    assert "$('#btnPreviewGrid').onclick = () => setPreviewMode('grid');" in js
    assert "$('#btnOutlineEdit').onclick = toggleOutlineEdit;" in js
    assert "function toggleOutlineEdit()" in js
    assert "$('#btnDupPage').onclick = () => doPagePlan('duplicate');" in js
    assert "function locateWarning(w, mp)" in js
    assert "locateWarning(w, mp);" in js
    assert "本页" in js


def test_preview_busy_restores_button_titles_and_notes_sort_current_page_first():
    js = _js()
    busy = js[js.index("function syncStageUi()"):js.index("function renderResultView()")]
    assert "el.dataset.baseTitle = el.title || '';" in busy
    assert "el.disabled = pb;" in busy
    notes = js[js.index("function renderNotes()"):js.index("async function saveNotes(")]
    assert "a.n.page === S.curPage ? 0 : 1" in notes
    assert "· 本页" in notes


def test_s3_r1_css_uses_tokens_and_masks_preview():
    css = _css()
    assert ".page.aal-cur" not in css  # 注入 iframe 的样式在 JS 中，避免父文档误伤
    assert ".preview-mask {" in css
    assert ".struct-tab {" in css
    assert ".tb-pager {" in css


def test_node_pager_probe():
    node = shutil.which("node")
    assert node, "需要 node 才能运行前端探针"
    probe = ROOT / "tests" / "js" / "ui_pager_probe.js"
    r = subprocess.run([node, str(probe), str(UI / "app.js")],
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, (r.stdout + r.stderr)[-2000:]
    assert "ui_pager_probe: OK" in r.stdout
