# -*- coding: utf-8 -*-
"""S3-R6 图片块与图注编辑（不改契约部分）：figure 选中／横向与跨栏／vband 三档／
网格编辑下图注可选可改／历史摘要。"""
import importlib.util
import json
import os
import shutil
import uuid
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "src" / "aal_ui"
SPEC_CH2_B = ROOT / "inputs" / "页规格" / "spec-ch2-B.json"
OUTLINE_JSON = ROOT / "inputs" / "样本_滨海新区中试基地" / "00_目录大纲.json"


def _load_server(name):
    p = os.path.join(ROOT, "src", "aal_ui", "server.py")
    spec = importlib.util.spec_from_file_location(name, str(p))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def workdir():
    p = ROOT / "outputs" / "_测试临时" / ("fig-ui-" + uuid.uuid4().hex[:10])
    p.mkdir(parents=True)
    try:
        yield p
    finally:
        shutil.rmtree(p, ignore_errors=True)


@pytest.fixture
def srv(workdir, monkeypatch):
    mod = _load_server("aal_ui_server_s3r6_" + uuid.uuid4().hex[:8])
    old = mod.STATE
    spec_copy = workdir / "spec.json"
    shutil.copyfile(SPEC_CH2_B, spec_copy)
    notes_copy = workdir / "notes.json"
    notes_copy.write_text("[]", encoding="utf-8")
    mod.STATE = replace(old, workdir=str(workdir), spec=str(spec_copy),
                        notes=str(notes_copy), outline=str(OUTLINE_JSON))
    monkeypatch.setattr(mod, "AUDIT_LOG", str(workdir / "审计.jsonl"))
    try:
        yield mod
    finally:
        mod.STATE = old


def _block3(mod):
    spec = json.loads(Path(mod.STATE.spec).read_text(encoding="utf-8"))
    return spec["sheets"][0]["blocks"][3]


# ------------------------------------------------------------ 1. 后端 ----
def test_figure_vband_three_states(srv):
    for v in ("top", "main", "bottom"):
        r = srv.act_edit_block({"page": "B-01", "block": 3, "vband": v})
        assert r["ok"] is True
        assert _block3(srv).get("vband") == v
        _ = r["revision"]


def test_figure_col_span_edit_allowed(srv):
    r = srv.act_edit_block({"page": "B-01", "block": 3, "col": 5, "span": 4})
    assert r["ok"] is True
    b = _block3(srv)
    assert b["col"] == 5 and b["span"] == 4


def test_figure_rejects_row_rows_and_nonfigure_vband(srv):
    with pytest.raises(ValueError):
        srv.act_edit_block({"page": "B-01", "block": 3, "row": 1})
    with pytest.raises(ValueError):
        srv.act_edit_block({"page": "B-01", "block": 3, "rows": 2})
    with pytest.raises(ValueError):
        srv.act_edit_block({"page": "B-01", "block": 0, "vband": "top"})
    with pytest.raises(ValueError):
        srv.act_edit_block({"page": "B-01", "block": 3, "vband": "left"})
    with pytest.raises(ValueError):
        srv.act_edit_block({"page": "B-01", "block": 3})


def test_figure_history_summary(srv):
    srv.act_edit_block({"page": "B-01", "block": 3, "vband": "top"})
    it = srv.act_history({})["items"][0]
    assert it["kind"] == "geometry"
    assert "改图框" in it["summary"] and "vband" in it["summary"]
    assert it["detail"]["changed"]["vband"][1] == "top"
    srv.act_edit_block({"page": "B-01", "block": 3, "col": 5, "span": 5})
    it2 = srv.act_history({})["items"][0]
    assert "改图框" in it2["summary"] and "c6+6" in it2["summary"] and "c5+5" in it2["summary"]
    # 撤销回退图框横向
    rev = srv._rev_state(srv.STATE.spec)["revision"]
    srv.act_undo_spec({"revision": rev})
    assert _block3(srv)["col"] == 6


# ------------------------------------------------------------ 2. 前端 ----
def _js():
    return (UI / "app.js").read_text(encoding="utf-8")


def test_grid_edit_supports_figure_selection_and_handle():
    js = _js()
    assert "function figureGridPos(el, dim)" in js
    sel = js[js.index("function syncGridSelection()"):js.index("function applyBlockStyle(")]
    assert "b.role === 'figure'" in sel
    assert "positionGridHandle(handle, pos, dim);" in sel
    assert "if (!b || b.role === 'figure' || typeof b.row !== 'number') return;" not in sel
    style = js[js.index("function applyBlockStyle("):js.index("function showPreviewGridAlert(")]
    assert "if (b.role === 'figure') return;" in style


def test_grid_drag_routes_figure_to_block_api():
    js = _js()
    drag = js[js.index("function startPreviewGridDrag("):js.index("function updatePager(")]
    assert "const isFigure = b.role === 'figure';" in drag
    assert "post('/api/spec/block', { page: pid, block: bi, col: lastCand.col, span: lastCand.span })" in drag
    assert "已写回图框 c" in drag
    assert "if (!isFigure) rows =" in drag and "if (!isFigure) row =" in drag


def test_grid_mode_caption_selectable_and_vband_controls():
    js = _js()
    sel = js[js.index("function hookFrameSelection(doc)"):js.index("function renderSelectionPanel()")]
    assert "if (S.gridEdit && !(it && it.dataset.role === 'figure_caption')) return;" in sel
    info = js[js.index("function renderGridInfo()"):js.index("function hookFrameGrid(")]
    assert "data-vband=" in info
    assert "function setFigureVband(page, bi, vband)" in js
    assert "post('/api/spec/block', { page, block: bi, vband })" in js
    assert "图框纵向位置：" in js
