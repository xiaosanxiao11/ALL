# -*- coding: utf-8 -*-
"""S2 UI 重设计 P0：批注并入工作台、应用生效、打开产物目录与替换区间校验。"""
import importlib.util
import json
import os
import shutil
import sys
import uuid
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

UI = Path(ROOT) / "src" / "aal_ui"
SPEC_CH2_B = os.path.join(ROOT, "inputs", "页规格", "spec-ch2-B.json")
NOTES_M6 = os.path.join(ROOT, "outputs", "M6通用性", "批注.json")


@pytest.fixture
def workdir():
    p = Path(ROOT) / "outputs" / "_测试临时" / ("ui-p0-" + uuid.uuid4().hex[:10])
    p.mkdir(parents=True)
    try:
        yield p
    finally:
        shutil.rmtree(p, ignore_errors=True)


def _load_server(modname):
    p = os.path.join(ROOT, "src", "aal_ui", "server.py")
    spec = importlib.util.spec_from_file_location(modname, p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def srv(workdir):
    mod = _load_server("aal_ui_server_ui_p0_" + uuid.uuid4().hex[:8])
    old = mod.STATE
    spec_copy = workdir / "spec.json"
    shutil.copyfile(SPEC_CH2_B, spec_copy)
    notes_copy = workdir / "notes.json"
    shutil.copyfile(NOTES_M6, notes_copy)
    mod.STATE = replace(old, workdir=str(workdir), spec=str(spec_copy),
                        notes=str(notes_copy))
    try:
        yield mod, workdir, spec_copy, notes_copy
    finally:
        mod.STATE = old


def test_apply_notes_switches_active_spec_and_returns_revision(srv):
    mod, workdir, spec_copy, _notes = srv
    before = spec_copy.read_text(encoding="utf-8")
    res = mod.act_notes_apply({})
    assert res["ok"] is True, res.get("log")
    assert res["applied"] is True
    out = workdir / "spec-批注后.json"
    assert out.is_file()
    assert Path(mod.STATE.spec).resolve() == out.resolve()
    assert isinstance(res["revision"], int) and res["revision"] >= 1
    assert res["spec"].replace("\\", "/").endswith("spec-批注后.json")
    after = out.read_text(encoding="utf-8")
    assert "净高按反应釜" in after
    assert spec_copy.read_text(encoding="utf-8") == before
    assert (workdir / "spec-批注后.json.rev.json").is_file()
    # 修订号递增：换一条可重放的批注再次应用，当前生效规格仍是同一副本、修订号前进
    (workdir / "notes.json").write_text(
        json.dumps([{"page": "B-01", "action": "approve"}], ensure_ascii=False),
        encoding="utf-8")
    res2 = mod.act_notes_apply({})
    assert res2["ok"] is True
    assert res2["revision"] > res["revision"]
    assert Path(mod.STATE.spec).resolve() == out.resolve()


def test_apply_notes_failure_leaves_active_spec_untouched(srv, monkeypatch):
    mod, _workdir, _spec_copy, _notes = srv
    active = mod.STATE.spec
    monkeypatch.setattr(mod, "_run", lambda *a, **k: (1, "模拟批注写回失败"))
    res = mod.act_notes_apply({})
    assert res["ok"] is False
    assert res["applied"] is False
    assert mod.STATE.spec == active


def test_open_output_opens_only_workdir_outdir(srv, monkeypatch):
    mod, workdir, _spec_copy, _notes = srv
    outdir = workdir / "出件"
    outdir.mkdir()
    (outdir / "示例.txt").write_text("x", encoding="utf-8")
    opened = []
    monkeypatch.setattr(mod, "_open_directory", lambda p: opened.append(str(p)))
    res = mod.act_open_output({"path": "C:/Windows"})
    assert res["ok"] is True
    assert res["path"].replace("\\", "/").endswith("出件")
    assert len(opened) == 1
    assert Path(opened[0]).resolve() == outdir.resolve()
    assert "/api/open-output" in mod.ROUTES


def test_open_output_missing_dir_is_value_error(srv, monkeypatch):
    mod, _workdir, _spec_copy, _notes = srv
    called = []
    monkeypatch.setattr(mod, "_open_directory", lambda p: called.append(p))
    with pytest.raises(ValueError):
        mod.act_open_output({})
    assert called == []


def test_replace_range_note_is_validated():
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    p = os.path.join(ROOT, "scripts", "批注服务.py")
    spec = importlib.util.spec_from_file_location("aal_notesrv_ui_p0", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert "replace_range" in mod.VALID_ACTIONS
    good = {"page": "B-01", "block": 1, "item": 1, "action": "replace_range",
            "start": 0, "end": 2, "quote": "层高", "new": "净高"}
    assert mod.validate([good]) == []
    assert mod.validate([dict(good, start=None)])
    assert mod.validate([dict(good, end=None)])
    assert mod.validate([{k: v for k, v in good.items() if k != "new"}])
    assert mod.validate([dict(good, item=None)])


def test_ui_structure_contains_merged_note_editor_and_result_view():
    html = (UI / "index.html").read_text(encoding="utf-8")
    for needle in ('id="btnAddNote"', 'id="noteEditor"', 'id="btnReplaceText"',
                   'id="btnApprovePage"', 'id="tabProposal"', 'id="tabHistory"',
                   'id="resultArea"', 'id="btnOpenOut"', 'id="btnViewEdit"',
                   'id="btnViewExport"'):
        assert needle in html, needle
    assert 'id="btnNewSpec"' not in html


def test_appjs_guards_notes_and_wires_p0():
    src = (UI / "app.js").read_text(encoding="utf-8")
    assert "notesLoaded" in src and "appliedNotesRev" in src
    assert "function hookFrameSelection(" in src
    assert "async function commitNoteEditor(" in src
    assert "async function openOutputDir(" in src
    assert "post('/api/open-output'" in src
    # Ctrl+S 守卫：不在编辑视图／批注未载入时不得保存
    guard = src[src.index("/* Ctrl+S 保存批注"):src.index("/* 窗口尺寸变化")]
    assert "S.view !== 'edit' || !S.notesLoaded" in guard
    assert "saveNotes();" in guard
    # 应用批注后重新载入规格并重预览
    apply_block = src[src.index("async function applyNotes()"):src.index("/* ============================ 并入")]
    assert "await loadSpec();" in apply_block
    assert "await doPreview();" in apply_block
    # 提案批准后实际重预览（与界面说明一致）
    proposal_block = src[src.index("async function decideProposal("):src.index("async function loadStatus()")]
    assert proposal_block.count("await doPreview();") >= 2
