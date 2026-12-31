# -*- coding: utf-8 -*-
"""S3-R4-C 历史与撤回：快照栈（撤销／重做／回到某步）、摘要与 Agents 字段、
历史接口与 HTTP 状态码、容量裁剪、修订号守卫。"""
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
    p = ROOT / "outputs" / "_测试临时" / ("hist-ui-" + uuid.uuid4().hex[:10])
    p.mkdir(parents=True)
    try:
        yield p
    finally:
        shutil.rmtree(p, ignore_errors=True)


@pytest.fixture
def srv(workdir, monkeypatch):
    mod = _load_server("aal_ui_server_s3r4c_" + uuid.uuid4().hex[:8])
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


def _content(mod):
    return Path(mod.STATE.spec).read_text(encoding="utf-8")


def _recs(mod):
    p = Path(mod.AUDIT_LOG)
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x]


# ---------------------------------------------------------- 1. 撤销／重做 ----
def test_stack_undo_redo_sequence(srv):
    orig = _content(srv)
    srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    s1 = _content(srv)
    r2 = srv.act_edit_block({"page": "B-01", "block": 0, "span": 4})
    s2 = _content(srv)
    h = srv.act_history({})
    assert h["total"] == 2 and h["cursor"] == 2
    assert h["can_undo"] is True and h["can_redo"] is False
    assert h["items"][0]["action"] == "spec/block"

    u1 = srv.act_undo_spec({"revision": r2["revision"]})
    assert u1["ok"] and u1["cursor"] == 1 and u1["can_redo"] is True
    assert _content(srv) == s1
    u2 = srv.act_undo_spec({"revision": u1["revision"]})
    assert u2["ok"] and u2["cursor"] == 0
    assert _content(srv) == orig
    with pytest.raises(ValueError):
        srv.act_undo_spec({})

    rd1 = srv.act_redo_spec({"revision": u2["revision"]})
    assert rd1["ok"] and rd1["cursor"] == 1 and rd1["can_undo"] is True
    assert _content(srv) == s1
    rd2 = srv.act_redo_spec({"revision": rd1["revision"]})
    assert rd2["ok"] and rd2["cursor"] == 2
    assert _content(srv) == s2
    with pytest.raises(ValueError):
        srv.act_redo_spec({})

    acts = [r["action"] for r in _recs(srv)]
    assert acts.count("spec/undo") == 2 and acts.count("spec/redo") == 2


def test_undo_audit_records_page_and_revisions(srv):
    r = srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    u = srv.act_undo_spec({"revision": r["revision"]})
    rec = [x for x in _recs(srv) if x["action"] == "spec/undo"][-1]
    assert rec["page"] == "B-01"
    assert rec["revision_before"] == r["revision"]
    assert rec["revision_after"] == u["revision"] == r["revision"] + 1
    rr = srv.act_redo_spec({"revision": u["revision"]})
    rec2 = [x for x in _recs(srv) if x["action"] == "spec/redo"][-1]
    assert rec2["page"] == "B-01" and rec2["revision_before"] == u["revision"]
    assert rec2["revision_after"] == rr["revision"]


# ---------------------------------------------------------- 2. 回到某步 ----
def test_revert_to_step_and_new_edit_truncates_redo(srv):
    orig = _content(srv)
    srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    s1 = _content(srv)
    srv.act_edit_block({"page": "B-01", "block": 0, "span": 4})
    s2 = _content(srv)
    r3 = srv.act_edit_block({"page": "B-01", "block": 0, "span": 3})
    assert _content(srv) not in (orig, s1, s2)
    rv = srv.act_revert_spec({"revision": r3["revision"], "to": 1})
    assert rv["ok"] and rv["cursor"] == 1 and rv["from"] == 3
    assert _content(srv) == s1
    assert rv["can_redo"] is True
    h = srv.act_history({})
    assert h["cursor"] == 1 and h["total"] == 3
    assert len([x for x in h["items"] if x["undone"]]) == 2
    assert [x for x in _recs(srv) if x["action"] == "spec/revert"][-1]["page"] == "B-01"

    r4 = srv.act_edit_block({"page": "B-01", "block": 0, "span": 2,
                             "revision": rv["revision"]})
    assert r4["ok"] is True
    h2 = srv.act_history({})
    assert h2["total"] == 2 and h2["cursor"] == 2 and h2["can_redo"] is False
    with pytest.raises(ValueError):
        srv.act_redo_spec({})


def test_revert_to_initial_and_bounds(srv):
    orig = _content(srv)
    srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    rv = srv.act_revert_spec({"to": 0})
    assert rv["ok"] and rv["cursor"] == 0 and _content(srv) == orig
    assert srv.act_history({})["can_undo"] is False
    with pytest.raises(ValueError):
        srv.act_revert_spec({"to": 0})
    with pytest.raises(ValueError):
        srv.act_revert_spec({"to": 99})
    with pytest.raises(ValueError):
        srv.act_revert_spec({"to": "1"})
    with pytest.raises(ValueError):
        srv.act_revert_spec({})


# ---------------------------------------------------------- 3. 守卫与容量 ----
def test_external_change_blocks_undo_redo_revert(srv):
    r = srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    p = Path(srv.STATE.spec)
    data = json.loads(p.read_text(encoding="utf-8"))
    data["meta"]["版本"] = "外部改动"
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(srv.Conflict):
        srv.act_undo_spec({"revision": r["revision"]})
    with pytest.raises(srv.Conflict):
        srv.act_revert_spec({"revision": r["revision"], "to": 0})


def test_external_change_blocks_redo(srv):
    r = srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    u = srv.act_undo_spec({"revision": r["revision"]})
    p = Path(srv.STATE.spec)
    data = json.loads(p.read_text(encoding="utf-8"))
    data["meta"]["版本"] = "外部改动"
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(srv.Conflict):
        srv.act_redo_spec({"revision": u["revision"]})


def test_stale_request_revision_rejected(srv):
    r = srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    with pytest.raises(srv.Conflict):
        srv.act_undo_spec({"revision": r["revision"] - 1})
    assert srv.act_undo_spec({"revision": r["revision"]})["ok"] is True


def test_history_prunes_to_limit(srv, monkeypatch):
    monkeypatch.setattr(srv, "HISTORY_LIMIT", 2)
    srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    srv.act_edit_block({"page": "B-01", "block": 0, "span": 4})
    srv.act_edit_block({"page": "B-01", "block": 0, "span": 3})
    h = srv.act_history({})
    assert h["total"] == 2 and h["cursor"] == 2
    srv.act_undo_spec({})
    u2 = srv.act_undo_spec({})
    assert u2["cursor"] == 0
    with pytest.raises(ValueError):
        srv.act_undo_spec({})
    files = list((Path(srv.STATE.workdir) / "历史").glob("状态-*.json"))
    assert len(files) == 3, "保留 2 步操作 = 3 个状态快照"


def test_no_history_returns_empty(srv):
    h = srv.act_history({})
    assert h["ok"] is True and h["total"] == 0 and h["items"] == []
    with pytest.raises(ValueError):
        srv.act_undo_spec({})
    with pytest.raises(ValueError):
        srv.act_redo_spec({})


# ------------------------------------------------- 4. 摘要与 Agents 字段 ----
def test_geometry_summary_detail_and_hints(srv):
    srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    item = srv.act_history({})["items"][0]
    assert item["kind"] == "geometry"
    assert "B-01" in item["summary"] and "块0" in item["summary"]
    assert item["detail"]["page"] == "B-01" and item["detail"]["block"] == 0
    assert item["detail"]["changed"]["span"] == [6, 5]
    assert item["hints"].get("content_untouched") is True
    assert item["revision_before"] == 0 and item["revision_after"] == 1
    assert item["state_before"] == 0 and item["state_after"] == 1


def test_text_summary_detail(srv):
    srv.act_edit_block_text({"page": "B-01", "block": 3,
                             "text": "中试车间标准层剖面示意（改）"})
    item = srv.act_history({})["items"][0]
    assert item["kind"] == "text" and item["action"] == "spec/text"
    assert "改字" in item["summary"] and "B-01" in item["summary"]
    assert item["detail"]["before"] == "中试车间标准层剖面示意"
    assert item["detail"]["after"] == "中试车间标准层剖面示意（改）"
    assert "content_untouched" not in item["hints"]


def test_page_reset_notes_summaries(srv):
    srv.act_page_edit({"page": "B-01", "action": "duplicate"})
    item = srv.act_history({})["items"][0]
    assert item["kind"] == "page" and "复制页" in item["summary"]
    assert srv.act_reset_spec({})["ok"] is True
    item2 = srv.act_history({})["items"][0]
    assert item2["kind"] == "reset" and "恢复原规格" in item2["summary"]


def test_history_limit_validation(srv):
    for bad in ({"limit": 0}, {"limit": 201}, {"limit": "x"}):
        with pytest.raises(ValueError):
            srv.act_history(bad)


# ------------------------------------------------------------ 5. HTTP ----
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


def test_http_history_redo_revert(srv):
    orig = _content(srv)
    r = srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    rev = r["revision"]
    server = srv.make_server(0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        status, data = _get(port, "/api/history?limit=1")
        assert status == 200 and data["ok"] is True
        assert data["total"] == 1 and len(data["items"]) == 1
        assert data["items"][0]["summary"] and data["can_undo"] is True

        status, data = _get(port, "/api/history?limit=0")
        assert status == 400 and data["ok"] is False

        status, data = _post(port, "/api/spec/undo", {"revision": rev})
        assert status == 200 and data["revision"] == rev + 1
        status, data = _post(port, "/api/spec/redo", {"revision": rev + 1})
        assert status == 200 and data["redone"] == "spec/block"

        status, data = _post(port, "/api/spec/revert", {"to": 0})
        assert status == 200 and data["cursor"] == 0
        assert _content(srv) == orig

        status, data = _post(port, "/api/spec/redo", {"revision": "bad"})
        assert status == 400
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)


def test_history_survives_reload(srv):
    srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    mod2 = _load_server("aal_ui_server_s3r4c_reload_" + uuid.uuid4().hex[:8])
    old = mod2.STATE
    mod2.STATE = srv.STATE
    try:
        h = mod2.act_history({})
        assert h["total"] == 1 and h["items"][0]["action"] == "spec/block"
    finally:
        mod2.STATE = old
