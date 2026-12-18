# -*- coding: utf-8 -*-
"""v0.6.0 子项3：提案审批与写回。

锁定五件事：只有 pending 可批、陈旧基线标 stale 并 409、写回走既有实现、
写回全有或全无（失败即整体回滚）、批准后自动重预览。全部在 outputs 临时目录
进行，不碰 inputs，不调用 InDesign。
"""
import importlib.util
import json
import os
import shutil
import sys
import threading
import uuid
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from aal import proposal, theme  # noqa: E402

SPEC_CH2_B = os.path.join(ROOT, "inputs", "页规格", "spec-ch2-B.json")
OUTLINE_JSON = os.path.join(ROOT, "inputs", "样本_滨海新区中试基地", "00_目录大纲.json")


@pytest.fixture(scope="module", autouse=True)
def load_theme():
    theme.load_tokens()


@pytest.fixture
def workdir():
    p = Path(ROOT) / "outputs" / "_测试临时" / ("decide-" + uuid.uuid4().hex[:10])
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
    """服务模块 + 全部指向临时目录的 STATE；spec 用副本。"""
    mod = _load_server("aal_ui_server_v060_decide_" + uuid.uuid4().hex[:8])
    old = mod.STATE
    spec_copy = workdir / "spec.json"
    shutil.copyfile(SPEC_CH2_B, spec_copy)
    notes_copy = workdir / "notes.json"
    notes_copy.write_text("[]", encoding="utf-8")
    mod.STATE = replace(old, workdir=str(workdir), spec=str(spec_copy),
                        notes=str(notes_copy), outline=OUTLINE_JSON)
    try:
        yield mod
    finally:
        mod.STATE = old


def _save(mod, ops, base_revision=0, pid=None):
    p = proposal.build("dsh-agent", base_revision, ops, pid=pid)
    mod.act_proposal_save({"proposal": p})
    return p


def _text_op(page="B-01", block=0, item=1, text="提案改的字"):
    return {"action": "spec/text",
            "payload": {"page": page, "block": block, "item": item, "text": text}}


# ------------------------------------------------ 1. 拒绝与状态 ----
def test_reject_marks_status_and_keeps_spec(srv):
    """拒绝只改状态，页规格副本一个字节都不动。"""
    p = _save(srv, [_text_op()])
    before = Path(srv.STATE.spec).read_bytes()
    res = srv.act_proposal_decide({"id": p["id"], "decision": "reject", "actor": "tester"})
    assert res["status"] == "rejected"
    assert res["applied"] == []
    assert Path(srv.STATE.spec).read_bytes() == before
    got = proposal.load(srv.STATE.workdir, p["id"])
    assert got["status"] == "rejected"
    assert got["decided_by"] == "tester"
    assert got["decided_at"][:2] == "20"


def test_only_pending_can_be_decided(srv):
    """已批／已拒的提案不再受理。"""
    p = _save(srv, [_text_op()])
    srv.act_proposal_decide({"id": p["id"], "decision": "reject"})
    with pytest.raises(ValueError) as ei:
        srv.act_proposal_decide({"id": p["id"], "decision": "approve"})
    assert "不再受理" in str(ei.value)


def test_bad_decision_rejected(srv):
    p = _save(srv, [_text_op()])
    for bad in ("", "同意", "approve ", None):
        if bad is not None and str(bad).strip().lower() in ("approve", "reject"):
            continue
        with pytest.raises(ValueError):
            srv.act_proposal_decide({"id": p["id"], "decision": bad})


# ------------------------------------------------ 2. 陈旧基线 ----
def test_stale_base_revision_marks_stale(srv):
    """基线已变：标 stale、409、页规格不动。"""
    p = _save(srv, [_text_op()], base_revision=0)
    # 让人先改一次，使 revision 前进到 1。
    srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    before = Path(srv.STATE.spec).read_bytes()

    with pytest.raises(srv.Conflict) as ei:
        srv.act_proposal_decide({"id": p["id"], "decision": "approve"})
    assert "已过期" in str(ei.value)
    assert Path(srv.STATE.spec).read_bytes() == before, "过期提案不得改动页规格"
    got = proposal.load(srv.STATE.workdir, p["id"])
    assert got["status"] == "stale"
    assert "revision=0" in got["stale_reason"]
    assert "当前为 1" in got["stale_reason"]


def test_fresh_base_revision_applies(srv):
    """基线一致时可写回，且修订号前进。"""
    p = _save(srv, [_text_op(text="基线一致")], base_revision=0)
    res = srv.act_proposal_decide({"id": p["id"], "decision": "approve",
                                   "preview": False})
    assert res["status"] == "approved"
    assert len(res["applied"]) == 1
    assert res["revision"] >= 1
    spec = json.loads(Path(srv.STATE.spec).read_text(encoding="utf-8"))
    texts = [it.get("text") for b in spec["sheets"][0]["blocks"]
             for it in (b.get("items") or [])]
    assert "基线一致" in texts


# ------------------------------------------------ 3. 写回走既有实现 ----
def test_apply_uses_existing_actions(srv):
    """多个动作按序生效：块文字 + 页复制 + 大纲改名。"""
    ops = [
        _text_op(text="第一条"),
        {"action": "spec/page", "payload": {"page": "B-01", "action": "duplicate"}},
        {"action": "outline", "payload": {"action": "rename_chapter",
                                          "chapter_id": "ch-01", "name": "提案改章名"}},
    ]
    p = _save(srv, ops, base_revision=0)
    res = srv.act_proposal_decide({"id": p["id"], "decision": "approve",
                                   "preview": False})
    assert res["status"] == "approved"
    assert [x["action"] for x in res["applied"]] == [
        "spec/text", "spec/page", "outline"]

    spec = json.loads(Path(srv.STATE.spec).read_text(encoding="utf-8"))
    assert len(spec["sheets"]) == 4, "复制页应多出一页"
    outline = json.loads(Path(srv.STATE.workdir, "outline-编辑后.json")
                         .read_text(encoding="utf-8"))
    assert outline["chapters"][0]["name"] == "提案改章名"


def test_apply_records_applied_ops(srv):
    """批准后提案里留下 applied 明细与 revision_after，供事后追溯。"""
    p = _save(srv, [_text_op()])
    res = srv.act_proposal_decide({"id": p["id"], "decision": "approve",
                                   "preview": False})
    got = proposal.load(srv.STATE.workdir, p["id"])
    assert got["status"] == "approved"
    assert got["applied"] == res["applied"]
    assert got["revision_after"] == res["revision"]
    assert got["decided_by"] == "workbench"


def test_write_lands_on_copy_not_original(srv):
    """写回落在 <workdir>\\spec-编辑后.json；项目原页规格一个字节都不动。"""
    original = Path(srv.STATE.spec)
    original_bytes = original.read_bytes()
    p = _save(srv, [_text_op(text="只进副本")])
    res = srv.act_proposal_decide({"id": p["id"], "decision": "approve",
                                   "preview": False})
    assert res["status"] == "approved"

    copy_path = Path(srv.STATE.workdir) / "spec-编辑后.json"
    assert Path(srv.STATE.spec) == copy_path, "STATE.spec 须切到副本"
    assert copy_path.is_file()
    assert "只进副本" in copy_path.read_text(encoding="utf-8")
    assert original.read_bytes() == original_bytes, "项目原页规格不得被写"


# ------------------------------------------------ 4. 全有或全无 ----
def test_failure_rolls_back_everything(srv):
    """第二个动作失败时，第一个动作的写入必须被回滚，提案保持 pending。"""
    workdir = Path(srv.STATE.workdir)
    # 先造一份编辑副本，便于验证回滚后字节还原。
    srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    copy_path = workdir / "spec-编辑后.json"
    assert copy_path.is_file()
    before_bytes = copy_path.read_bytes()
    before_rev = srv._rev_state(str(copy_path))["revision"]
    spec_before = Path(srv.STATE.spec).read_bytes()

    ops = [
        _text_op(text="会被回滚的字"),
        _text_op(page="没有这一页", text="必然失败"),
    ]
    # 基线须等于当前修订号，否则会先被 stale 拦下，测不到回滚。
    base = srv._rev_state(srv.STATE.spec)["revision"]
    p = _save(srv, ops, base_revision=base)

    with pytest.raises(ValueError) as ei:
        srv.act_proposal_decide({"id": p["id"], "decision": "approve",
                                 "preview": False})
    assert "已整体回滚" in str(ei.value)
    assert copy_path.read_bytes() == before_bytes, "副本须逐字节还原"
    assert srv._rev_state(str(copy_path))["revision"] == before_rev
    assert Path(srv.STATE.spec).read_bytes() == spec_before, "STATE.spec 须指回原副本"
    got = proposal.load(srv.STATE.workdir, p["id"])
    assert got["status"] == "pending", "失败的提案仍为待审"


def test_failure_removes_newly_created_copy(srv):
    """原本没有副本时，失败后不得留下半成品副本。"""
    workdir = Path(srv.STATE.workdir)
    copy_path = workdir / "spec-编辑后.json"
    assert not copy_path.exists()
    ops = [
        _text_op(text="先成功"),
        {"action": "spec/merge",
         "payload": {"page": "B-01", "with_page": "B-02"}},
    ]
    # 让并页失败：B-02 与 B-01 同节相邻，改用一个不存在的页触发失败。
    ops[1] = {"action": "spec/text",
              "payload": {"page": "不存在", "block": 0, "text": "失败"}}
    p = _save(srv, ops, base_revision=0)
    with pytest.raises(ValueError):
        srv.act_proposal_decide({"id": p["id"], "decision": "approve",
                                 "preview": False})
    assert not copy_path.exists(), "回滚须删掉本次新建的副本"


# ------------------------------------------------ 5. 重预览 ----
def test_preview_skipped_when_asked(srv):
    p = _save(srv, [_text_op()])
    res = srv.act_proposal_decide({"id": p["id"], "decision": "approve",
                                   "preview": False})
    assert res["preview"]["skipped"] is True


def test_preview_failure_does_not_undo_write(srv, monkeypatch):
    """重预览失败不回退已批准的写回：写回是事实，预览可重跑。"""
    p = _save(srv, [_text_op(text="写回优先")])

    def boom(_body):
        raise RuntimeError("预览脚本崩了")

    monkeypatch.setattr(srv, "act_preview", boom)
    res = srv.act_proposal_decide({"id": p["id"], "decision": "approve"})
    assert res["status"] == "approved"
    assert res["preview"]["ok"] is False
    assert "预览脚本崩了" in res["preview"]["error"]
    spec = json.loads(Path(srv.STATE.spec).read_text(encoding="utf-8"))
    texts = [it.get("text") for b in spec["sheets"][0]["blocks"]
             for it in (b.get("items") or [])]
    assert "写回优先" in texts, "预览失败不得回退写回"


# ------------------------------------------------ 6. HTTP 与审计 ----
def _post(port, path, payload):
    import http.client
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        conn.request("POST", path, body=body,
                     headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        return resp.status, json.loads(resp.read().decode("utf-8", "replace"))
    finally:
        conn.close()


def test_stale_returns_409_over_http(srv, workdir):
    p = _save(srv, [_text_op()], base_revision=0)
    srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    server = srv.make_server(0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        status, data = _post(port, "/api/proposal/decide",
                             {"id": p["id"], "decision": "approve"})
        assert status == 409, (status, data)
        assert "已过期" in data["error"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)


def test_audit_trail_covers_lifecycle(srv, workdir, monkeypatch):
    """提案从收到批的轨迹可从审计还原。"""
    log = Path(srv.STATE.workdir) / "审计.jsonl"
    monkeypatch.setattr(srv, "AUDIT_LOG", str(log))
    p = _save(srv, [_text_op()])
    srv.act_proposal_decide({"id": p["id"], "decision": "approve", "preview": False})
    recs = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines() if x]
    actions = [r["action"] for r in recs]
    assert "proposal/save" in actions
    assert "proposal/approve" in actions
    # 写回本身也各自留痕。
    assert "spec/text" in actions
    approve = next(r for r in recs if r["action"] == "proposal/approve")
    assert approve["ok"] is True
    assert approve["revision_after"] > approve["revision_before"]


def test_audit_records_stale(srv, workdir, monkeypatch):
    log = Path(srv.STATE.workdir) / "审计.jsonl"
    monkeypatch.setattr(srv, "AUDIT_LOG", str(log))
    p = _save(srv, [_text_op()], base_revision=0)
    srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    with pytest.raises(srv.Conflict):
        srv.act_proposal_decide({"id": p["id"], "decision": "approve"})
    recs = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines() if x]
    stale = [r for r in recs if r["action"] == "proposal/stale"]
    assert stale, [r["action"] for r in recs]
    assert stale[-1]["ok"] is False
    assert "已过期" in stale[-1]["error"] or "revision" in stale[-1]["error"]


def test_decide_route_registered(srv):
    assert "/api/proposal/decide" in srv.ROUTES
