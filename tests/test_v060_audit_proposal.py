# -*- coding: utf-8 -*-
"""v0.6.0 子项4：审计补 proposal_id 与生命周期。

判据：一份提案从收到批（或拒、或失效）的完整轨迹，能只凭
`outputs\\_运行日志\\审计.jsonl` 还原——每行带 `proposal_id`，生命周期行带 `phase`，
写回产生的编辑审计也归到同一提案。
"""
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

from aal import proposal, theme  # noqa: E402

SPEC_CH2_B = os.path.join(ROOT, "inputs", "页规格", "spec-ch2-B.json")
OUTLINE_JSON = os.path.join(ROOT, "inputs", "样本_滨海新区中试基地", "00_目录大纲.json")


@pytest.fixture(scope="module", autouse=True)
def load_theme():
    theme.load_tokens()


@pytest.fixture
def workdir():
    p = Path(ROOT) / "outputs" / "_测试临时" / ("audit-pid-" + uuid.uuid4().hex[:10])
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
def srv(workdir, monkeypatch):
    mod = _load_server("aal_ui_server_v060_audit_" + uuid.uuid4().hex[:8])
    old = mod.STATE
    spec_copy = workdir / "spec.json"
    shutil.copyfile(SPEC_CH2_B, spec_copy)
    notes_copy = workdir / "notes.json"
    notes_copy.write_text("[]", encoding="utf-8")
    mod.STATE = replace(old, workdir=str(workdir), spec=str(spec_copy),
                        notes=str(notes_copy), outline=OUTLINE_JSON)
    log = workdir / "审计.jsonl"
    monkeypatch.setattr(mod, "AUDIT_LOG", str(log))
    mod._log_path = str(log)
    try:
        yield mod
    finally:
        mod.STATE = old


def _recs(srv):
    p = Path(srv._log_path)
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x]


def _text_op(text="提案改的字"):
    return {"action": "spec/text",
            "payload": {"page": "B-01", "block": 0, "item": 1, "text": text}}


def _save(srv, ops=None, base_revision=0, pid=None):
    p = proposal.build("dsh-agent", base_revision, ops or [_text_op()], pid=pid)
    srv.act_proposal_save({"proposal": p})
    return p


# ------------------------------------------------ 1. 收到提案 ----
def test_save_records_proposal_id_and_phase(srv):
    p = _save(srv)
    recs = [r for r in _recs(srv) if r["action"] == "proposal/save"]
    assert recs, "收提案须留痕"
    last = recs[-1]
    assert last["proposal_id"] == p["id"]
    assert last["phase"] == "received"
    assert last["ok"] is True


def test_rejected_save_records_proposal_id(srv):
    """非法提案的审计也要带 proposal_id，否则查不到是谁提的什么。"""
    bad = {
        "schema_version": 1, "id": "audit-bad-1", "author": "dsh-agent",
        "created_at": "2026-12-18T16:10:00+0800", "base_revision": 0,
        "reason": "", "status": "pending",
        "ops": [{"action": "/api/spec", "payload": {}}],
    }
    with pytest.raises(ValueError):
        srv.act_proposal_save({"proposal": bad})
    recs = [r for r in _recs(srv) if r["action"] == "proposal/save"]
    assert recs[-1]["proposal_id"] == "audit-bad-1"
    assert recs[-1]["ok"] is False


# ------------------------------------------------ 2. 批准轨迹 ----
def test_approve_trail_includes_edit_audits(srv):
    """批准后：收、批两行带 proposal_id；写回产生的编辑审计也归到同一提案。"""
    p = _save(srv, [_text_op(text="轨迹可见")])
    srv.act_proposal_decide({"id": p["id"], "decision": "approve",
                             "actor": "tester", "preview": False})
    recs = _recs(srv)
    mine = [r for r in recs if r.get("proposal_id") == p["id"]]
    actions = [r["action"] for r in mine]
    assert "proposal/save" in actions
    assert "proposal/approve" in actions
    assert "spec/text" in actions, "写回产生的编辑审计须归到提案：%s" % actions

    approve = next(r for r in mine if r["action"] == "proposal/approve")
    assert approve["phase"] == "approved"
    assert approve["actor"] == "tester"
    assert approve["revision_after"] > approve["revision_before"]

    edit = next(r for r in mine if r["action"] == "spec/text")
    assert edit["ok"] is True
    assert edit["actor"] == "workbench" or edit["actor"] == "tester"


def test_scope_cleared_after_approve(srv):
    """批准结束后提案作用域须清掉，普通编辑不得再被挂上提案 id。"""
    p = _save(srv, [_text_op()])
    srv.act_proposal_decide({"id": p["id"], "decision": "approve", "preview": False})
    srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    recs = _recs(srv)
    edits = [r for r in recs if r["action"] == "spec/block"]
    assert edits, "普通编辑须留痕"
    assert "proposal_id" not in edits[-1], "普通编辑不该带 proposal_id"


def test_scope_cleared_after_failure(srv):
    """写回失败也要清作用域，避免后续编辑被误挂到失败提案上。"""
    ops = [_text_op(), {"action": "spec/text",
                        "payload": {"page": "不存在", "block": 0, "text": "失败"}}]
    p = _save(srv, ops, base_revision=0)
    with pytest.raises(ValueError):
        srv.act_proposal_decide({"id": p["id"], "decision": "approve",
                                 "preview": False})
    srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    recs = _recs(srv)
    edits = [r for r in recs if r["action"] == "spec/block"]
    assert edits
    assert "proposal_id" not in edits[-1]


# ------------------------------------------------ 3. 拒绝与失效 ----
def test_reject_records_phase(srv):
    p = _save(srv)
    srv.act_proposal_decide({"id": p["id"], "decision": "reject", "actor": "tester"})
    recs = [r for r in _recs(srv) if r["action"] == "proposal/reject"]
    assert recs
    last = recs[-1]
    assert last["proposal_id"] == p["id"]
    assert last["phase"] == "rejected"
    assert last["actor"] == "tester"


def test_stale_records_phase(srv):
    p = _save(srv, base_revision=0)
    srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    with pytest.raises(srv.Conflict):
        srv.act_proposal_decide({"id": p["id"], "decision": "approve",
                                 "actor": "tester"})
    recs = [r for r in _recs(srv) if r["action"] == "proposal/stale"]
    assert recs
    last = recs[-1]
    assert last["proposal_id"] == p["id"]
    assert last["phase"] == "stale"
    assert last["ok"] is False


def test_apply_failure_records_phase(srv):
    ops = [_text_op(), {"action": "spec/text",
                        "payload": {"page": "不存在", "block": 0, "text": "失败"}}]
    p = _save(srv, ops, base_revision=0)
    with pytest.raises(ValueError):
        srv.act_proposal_decide({"id": p["id"], "decision": "approve",
                                 "preview": False})
    recs = [r for r in _recs(srv) if r["action"] == "proposal/apply"]
    assert recs
    last = recs[-1]
    assert last["proposal_id"] == p["id"]
    assert last["phase"] == "apply_failed"
    assert last["ok"] is False
    assert "回滚" in last["error"]


# ------------------------------------------------ 4. 轨迹可还原 ----
def test_full_trail_reconstructs_lifecycle(srv):
    """只凭审计即可按序还原一份提案的完整生命周期。"""
    p = _save(srv, [_text_op(text="轨迹还原")])
    srv.act_proposal_decide({"id": p["id"], "decision": "approve",
                             "actor": "tester", "preview": False})
    mine = [r for r in _recs(srv) if r.get("proposal_id") == p["id"]]
    phases = [r.get("phase") for r in mine if r.get("phase")]
    assert phases[0] == "received"
    assert phases[-1] == "approved"
    ts = [r["ts"] for r in mine]
    assert ts == sorted(ts), "审计须按时间递增追加"
    for r in mine:
        assert r["ts"][:2] == "20"
        assert isinstance(r["ok"], bool)


def test_non_proposal_audit_has_no_extra_keys(srv):
    """普通编辑的审计结构不变：不带 proposal_id 与 phase，避免污染既有消费者。"""
    srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    recs = _recs(srv)
    assert recs
    for r in recs:
        assert "proposal_id" not in r
        assert "phase" not in r
        assert set(r) <= {"ts", "actor", "action", "target", "revision_before",
                          "revision_after", "ok", "error", "page"}
    # S3-R4-A 追加的可选 page 字段：页规格编辑按页可定位
    assert recs[-1].get("page") == "B-01"
