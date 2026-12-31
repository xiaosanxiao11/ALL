# -*- coding: utf-8 -*-
"""S3-R2 网格反馈：硬冲突实时高亮／禁写、非阻塞提示、真实 A3 比例。"""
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


def test_index_has_grid_alert_and_nonblocking_hint():
    html = _html()
    assert 'id="gridAlert"' in html
    assert "硬冲突（块—块占同一格）实时标红并禁止写回" in html


def test_drag_hard_conflict_blocks_write_and_avoids_drawer():
    js = _js()
    assert "function gridCellsOf(b)" in js
    assert "function gridConflicts(sh, bi, cand)" in js
    assert "function paintGridConflict(bi, conf)" in js
    assert "function moveGridBlockEl(bi, cand)" in js
    assert "function showGridAlert(kind, msg)" in js
    drag = js[js.index("function beginDrag("):js.index("/* ============================ 大纲编辑")]
    # 命中硬冲突时直接返回，不调用写接口
    conflict_branch = drag[drag.index("if (lastConf && lastConf.blocks.length)"):]
    assert "return;" in conflict_branch
    assert "/api/spec/drag" in drag
    assert "drawer('拖拽告警'" not in drag
    assert "showGridAlert('soft'" in drag
    assert "grid-alert" in drag or "showGridAlert" in drag


def test_grid_board_uses_real_page_aspect_ratio():
    js = _js()
    assert "function renderSpec()" in js
    assert "S.spec.page.size_mm" in js
    assert "board.style.aspectRatio" in js
    assert "'420 × 297 mm'" not in js
    css = _css()
    assert "padding-top: 33.34%" not in css
    assert "aspect-ratio: 420 / 297;" in css
    assert ".grid-alert" in css
    assert ".grid-alert.hard" in css
    assert ".grid-cell-conflict" in css
    assert ".grid-blk.conflict" in css


def test_no_bare_conflict_colors_in_css():
    css = _css()
    # 冲突样式同样走语义令牌
    block = css[css.index(".grid-alert {"):css.index(".grid-blk {")]
    assert "#" not in block and "rgba(" not in block
    assert "--ui-color-danger" in block


def test_node_grid_conflict_probe():
    node = shutil.which("node")
    assert node, "需要 node 才能运行前端探针"
    probe = ROOT / "tests" / "js" / "grid_conflict_probe.js"
    r = subprocess.run([node, str(probe), str(UI / "app.js")],
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, (r.stdout + r.stderr)[-2000:]
    assert "grid_conflict_probe: OK" in r.stdout
