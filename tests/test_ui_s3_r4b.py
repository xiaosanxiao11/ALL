# -*- coding: utf-8 -*-
"""S3-R4-B 写前快照与单步撤回：POST /api/spec/undo、修订号守卫、快照覆盖写路径、页面入口。"""
import importlib.util
import json
import os
import shutil
import threading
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
    p = ROOT / "outputs" / "_测试临时" / ("undo-ui-" + uuid.uuid4().hex[:10])
    p.mkdir(parents=True)
    try:
        yield p
    finally:
        shutil.rmtree(p, ignore_errors=True)


@pytest.fixture
def srv(workdir, monkeypatch):
    mod = _load_server("aal_ui_server_s3r4b_" + uuid.uuid4().hex[:8])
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


def _recs(mod):
    p = Path(mod.AUDIT_LOG)
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x]


def _content(mod):
    return Path(mod.STATE.spec).read_text(encoding="utf-8")


# ------------------------------------------------------------ 1. 单步撤回 ----
def test_edit_then_undo_restores_previous_content(srv):
    before = _content(srv)
    res = srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    rev = res["revision"]
    assert _content(srv) != before
    undo = srv.act_undo_spec({"revision": rev})
    assert undo["ok"] is True and undo["undone"] == "spec/block"
    assert _content(srv) == before, "撤回后内容须回到写前"
    assert undo["revision"] == rev + 1, "撤回自身递增修订号"
    recs = [r for r in _recs(srv) if r["action"] == "spec/undo"]
    assert recs and recs[-1]["page"] == "B-01"
    assert recs[-1]["revision_before"] == rev
    assert recs[-1]["revision_after"] == rev + 1
    assert recs[-1]["ok"] is True
    # 单步：撤回后索引清除，不可再撤
    with pytest.raises(ValueError):
        srv.act_undo_spec({})


def test_no_snapshot_no_undo(srv):
    with pytest.raises(ValueError):
        srv.act_undo_spec({})


def test_stale_revision_rejected_and_snapshot_kept(srv):
    res = srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    with pytest.raises(srv.Conflict):
        srv.act_undo_spec({"revision": res["revision"] - 1})
    assert _content(srv) != ""
    undo = srv.act_undo_spec({"revision": res["revision"]})
    assert undo["ok"] is True, "错误修订号被拒后，正确修订号仍可撤回"


def test_external_change_blocks_undo(srv):
    """修订号被外部改动推进后，旧快照不得覆盖新内容。"""
    res = srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    p = Path(srv.STATE.spec)
    data = json.loads(p.read_text(encoding="utf-8"))
    data["meta"]["版本"] = "外部改动"
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(srv.Conflict):
        srv.act_undo_spec({"revision": res["revision"]})


def test_second_edit_undo_steps_back_to_first_edit(srv):
    srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    first = _content(srv)
    r2 = srv.act_edit_block({"page": "B-01", "block": 0, "span": 4})
    assert _content(srv) != first
    undo = srv.act_undo_spec({"revision": r2["revision"]})
    assert undo["ok"] is True
    assert _content(srv) == first, "单步撤回回到上一次编辑后的状态"


def test_reset_then_undo_restores_edited_state(srv):
    srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    edited = _content(srv)
    r2 = srv.act_reset_spec({})
    assert _content(srv) != edited
    undo = srv.act_undo_spec({"revision": r2["revision"]})
    assert undo["ok"] is True and undo["undone"] == "spec/reset"
    assert _content(srv) == edited


def test_proposal_approve_then_undo(srv):
    p = srv.proposal_mod.build("dsh-agent", 0, [{
        "action": "spec/text",
        "payload": {"page": "B-01", "block": 0, "item": 1, "text": "提案改的字"},
    }])
    srv.act_proposal_save({"proposal": p})
    before = _content(srv)
    srv.act_proposal_decide({"id": p["id"], "decision": "approve", "preview": False})
    assert "提案改的字" in _content(srv)
    rev = srv._rev_state(srv.STATE.spec)["revision"]
    undo = srv.act_undo_spec({"revision": rev})
    assert undo["ok"] is True and undo["undone"] == "spec/text"
    assert _content(srv) == before


def test_invalid_revision_type_rejected(srv):
    srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    with pytest.raises(ValueError):
        srv.act_undo_spec({"revision": "abc"})


# ------------------------------------------------------------ 2. HTTP 路由 ----
def _post(port, path, body):
    import http.client
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        conn.request("POST", path, body=json.dumps(body),
                     headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        return resp.status, json.loads(resp.read().decode("utf-8", "replace"))
    finally:
        conn.close()


def test_http_undo_route_200_400_409(srv):
    res = srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    rev = res["revision"]
    server = srv.make_server(0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        status, data = _post(port, "/api/spec/undo", {"revision": rev - 1})
        assert status == 409 and data["ok"] is False
        status, data = _post(port, "/api/spec/undo", {"revision": rev})
        assert status == 200 and data["ok"] is True
        assert data["undone"] == "spec/block" and data["revision"] == rev + 1
        status, data = _post(port, "/api/spec/undo", {"revision": rev + 1})
        assert status == 400 and "没有可撤销" in data["error"], "撤销栈到底后不可再撤销"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)


# ------------------------------------------------------------ 3. 页面入口 ----
def _html():
    return (UI / "index.html").read_text(encoding="utf-8")


def _js():
    return (UI / "app.js").read_text(encoding="utf-8")


def test_undo_redo_in_toolbar_and_wired():
    html = _html()
    toolbar = html[html.index('class="toolbar"'):html.index('class="app-body"')]
    assert 'id="btnUndo"' in toolbar and 'id="btnRedo"' in toolbar
    assert 'id="btnUndoSpec"' not in html, "撤回从「更多」菜单移到工具条编辑组"
    js = _js()
    assert "async function undoSpec()" in js
    assert "async function redoSpec()" in js
    assert "/api/spec/undo" in js and "/api/spec/redo" in js
    assert "revision: S.rev.spec" in js
    assert "$('#btnUndo').onclick = undoSpec;" in js
    assert "$('#btnRedo').onclick = redoSpec;" in js
    fn = js[js.index("async function undoSpec()"):js.index("async function redoSpec()")]
    assert "await loadSpec();" in fn and "await doPreview();" in fn
