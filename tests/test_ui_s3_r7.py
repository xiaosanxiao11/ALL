# -*- coding: utf-8 -*-
"""S3-R7 协作可审性（界面部分）：受影响页定位、当前规格→提案差异（只读）、
审阅意见追加；审批仍走既有接口。"""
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
    p = ROOT / "outputs" / "_测试临时" / ("r7-ui-" + uuid.uuid4().hex[:10])
    p.mkdir(parents=True)
    try:
        yield p
    finally:
        shutil.rmtree(p, ignore_errors=True)


@pytest.fixture
def srv(workdir, monkeypatch):
    mod = _load_server("aal_ui_server_s3r7_" + uuid.uuid4().hex[:8])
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


def _save(srv, ops, reason="测试"):
    p = srv.proposal_mod.build("dsh-agent", 0, ops, reason=reason)
    srv.act_proposal_save({"proposal": p})
    return p


def _recs(srv):
    p = Path(srv.AUDIT_LOG)
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x]


# ------------------------------------------------------------ 1. 差异 ----
def test_diff_text_readonly_and_missing_page(srv):
    p = _save(srv, [
        {"action": "spec/text", "payload": {"page": "B-01", "block": 0, "item": 0, "text": "新文字"}},
        {"action": "spec/text", "payload": {"page": "不存在", "block": 0, "text": "x"}},
    ])
    before_bytes = Path(srv.STATE.spec).read_bytes()
    n_audit = len(_recs(srv))
    r = srv.act_proposal_diff({"id": p["id"]})
    assert r["ok"] is True and len(r["items"]) == 2
    it = r["items"][0]
    assert it["action"] == "spec/text" and it["page"] == "B-01" and it["block"] == 0
    assert it["after"] == "新文字" and it["before"]
    assert any("当前规格无此页" in w for w in r["items"][1]["warnings"])
    assert Path(srv.STATE.spec).read_bytes() == before_bytes, "差异只读"
    assert len(_recs(srv)) == n_audit, "差异不写审计"


def test_diff_block_drag_page_type_outline(srv):
    outl = srv.get_outline()
    sec = outl["chapters"][0]["sections"][0]
    p = _save(srv, [
        {"action": "spec/block", "payload": {"page": "B-01", "block": 3, "col": 5, "span": 5, "vband": "top"}},
        {"action": "spec/drag", "payload": {"page": "B-01", "block": 0, "x": 0.1, "y": 0.1}},
        {"action": "spec/page_type", "payload": {"page": "B-01", "page_type": "A"}},
        {"action": "outline", "payload": {"action": "rename_section", "section_id": sec["id"], "name": "新节名"}},
        {"action": "spec/merge", "payload": {"page": "B-01", "with_page": "B-99"}},
    ])
    r = srv.act_proposal_diff({"id": p["id"]})
    items = r["items"]
    assert items[0]["from"]["col"] == 6 and items[0]["to"]["col"] == 5
    assert items[0]["to"]["vband"] == "top"
    assert items[1]["from"]["col"] == 0 and "to" in items[1]
    assert items[2]["before"] in ("A", "B") and items[2]["after"] == "A"
    assert items[3]["kind"] == "outline" and items[3]["before"] == sec["name"] and items[3]["after"] == "新节名"
    assert any("当前规格无并入页" in w for w in items[4]["warnings"])


def test_diff_bad_input(srv):
    with pytest.raises(ValueError):
        srv.act_proposal_diff({})
    with pytest.raises(ValueError):
        srv.act_proposal_diff({"id": "不存在"})


# ------------------------------------------------------------ 2. 审阅意见 ----
def test_note_append_and_audit(srv):
    p = _save(srv, [{"action": "spec/text",
                     "payload": {"page": "B-01", "block": 0, "item": 0, "text": "新文字"}}])
    n_audit = len(_recs(srv))
    r1 = srv.act_proposal_note({"id": p["id"], "text": "这一段请再核对依据", "actor": "human"})
    assert r1["ok"] is True and len(r1["notes"]) == 1
    assert r1["notes"][0]["actor"] == "human" and r1["notes"][0]["text"] == "这一段请再核对依据"
    r2 = srv.act_proposal_note({"id": p["id"], "text": "第二条意见"})
    assert len(r2["notes"]) == 2
    saved = srv.proposal_mod.load(srv.STATE.workdir, p["id"])
    assert saved["status"] == "pending", "加意见不改变提案状态"
    assert len(saved["review_notes"]) == 2
    recs = [x for x in _recs(srv)[n_audit:] if x["action"] == "proposal/note"]
    assert len(recs) == 2
    assert recs[0]["proposal_id"] == p["id"] and recs[0]["phase"] == "review_note"
    assert recs[0]["actor"] == "human"


def test_note_validation(srv):
    p = _save(srv, [{"action": "spec/text",
                     "payload": {"page": "B-01", "block": 0, "item": 0, "text": "新文字"}}])
    with pytest.raises(ValueError):
        srv.act_proposal_note({"id": p["id"], "text": "   "})
    with pytest.raises(ValueError):
        srv.act_proposal_note({"id": p["id"], "text": "x" * 501})
    with pytest.raises(ValueError):
        srv.act_proposal_note({"id": "不存在", "text": "x"})
    with pytest.raises(ValueError):
        srv.act_proposal_note({"text": "x"})


# ------------------------------------------------------------ 3. HTTP ----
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


def _get(port, path):
    import http.client
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        return resp.status, json.loads(resp.read().decode("utf-8", "replace"))
    finally:
        conn.close()


def test_http_proposal_diff_and_note(srv):
    p = _save(srv, [{"action": "spec/text",
                     "payload": {"page": "B-01", "block": 0, "item": 0, "text": "新文字"}}])
    server = srv.make_server(0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        status, data = _get(port, "/api/proposal/diff?id=" + p["id"])
        assert status == 200 and data["ok"] is True and data["items"][0]["after"] == "新文字"
        status, data = _get(port, "/api/proposal/diff")
        assert status == 400 and data["ok"] is False
        status, data = _post(port, "/api/proposal/note", {"id": p["id"], "text": "界面意见"})
        assert status == 200 and data["notes"][-1]["text"] == "界面意见"
        status, data = _post(port, "/api/proposal/note", {"id": p["id"], "text": ""})
        assert status == 400 and data["ok"] is False
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)


# ------------------------------------------------------------ 4. 界面 ----
def _js():
    return (UI / "app.js").read_text(encoding="utf-8")


def _html():
    return (UI / "index.html").read_text(encoding="utf-8")


def test_proposal_card_ui_hooks():
    js = _js()
    assert "function proposalAffectedPages(x)" in js
    assert "data-goto-page=" in js and "data-prop-diff=" in js
    assert "data-prop-note=" in js and "propDiff-" in js
    assert "async function loadProposalDiff(id)" in js
    assert "api('/api/proposal/diff?id=' + encodeURIComponent(id))" in js
    assert "function locateProposalPage(page)" in js
    assert "async function addProposalNote(id)" in js
    assert "post('/api/proposal/note', { id, text, actor: 'workbench' })" in js
    assert "review_notes" in js
    assert "协作提案 · " in js
    # 审批仍走既有接口，不自动批准
    render = js[js.index("function renderProposals(items)"):js.index("function proposalAffectedPages")]
    assert "data-prop-act=\"approve\"" in render or "data-prop-act=" in render
    assert "/api/proposal/approve" not in js
    assert "/api/proposal/decide" in js
    assert 'id="tabProposal"' in _html()


def test_no_auto_approve_in_r7_code():
    js = _js()
    seg = js[js.index("/* S3-R7 协作可审性"):js.index("function selectedProposalIds()")]
    for forbidden in ("/api/proposal/decide", "/api/proposal/batch", "'approve'"):
        assert forbidden not in seg
