# -*- coding: utf-8 -*-
"""v0.6.2：提案批量审批。

判据：一次请求可批多份；每份仍按自己的 base_revision 校验；部分成功可报告；
单份失败不连累其他提案；汇总审计可查；界面勾选＋批量按钮接线正确。
全部在 outputs 临时目录进行，不碰 inputs，不调用 InDesign。
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import threading
import uuid
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from aal import proposal, theme  # noqa: E402

UI = Path(ROOT) / "src" / "aal_ui"
SPEC_CH2_B = os.path.join(ROOT, "inputs", "页规格", "spec-ch2-B.json")
OUTLINE_JSON = os.path.join(ROOT, "inputs", "样本_滨海新区中试基地", "00_目录大纲.json")


@pytest.fixture(scope="module", autouse=True)
def load_theme():
    theme.load_tokens()


@pytest.fixture
def workdir():
    p = Path(ROOT) / "outputs" / "_测试临时" / ("batch-" + uuid.uuid4().hex[:10])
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


def _text_op(text, page="B-01", block=0, item=1):
    return {"action": "spec/text",
            "payload": {"page": page, "block": block, "item": item, "text": text}}


def _save(mod, ops, base_revision=0, pid=None):
    p = proposal.build("dsh-agent", base_revision, ops, pid=pid)
    mod.act_proposal_save({"proposal": p})
    return p


@pytest.fixture
def srv(workdir):
    mod = _load_server("aal_ui_server_v062_batch_" + uuid.uuid4().hex[:8])
    old = mod.STATE
    spec_copy = workdir / "spec.json"
    shutil.copyfile(SPEC_CH2_B, spec_copy)
    notes_copy = workdir / "notes.json"
    notes_copy.write_text("[]", encoding="utf-8")
    mod.STATE = replace(old, workdir=str(workdir), spec=str(spec_copy),
                        notes=str(notes_copy), outline=OUTLINE_JSON)
    yield mod
    mod.STATE = old


def _spec_texts(mod):
    spec = json.loads(Path(mod.STATE.spec).read_text(encoding="utf-8"))
    return [it.get("text") for b in spec["sheets"][0]["blocks"]
            for it in (b.get("items") or [])]


def _audit_recs(mod, path):
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x]


# ------------------------------------------------ 1. 批量拒绝 ----
def test_batch_reject_all_pending(srv):
    p1 = _save(srv, [_text_op("甲")], pid="b-rej-1")
    p2 = _save(srv, [_text_op("乙")], pid="b-rej-2")
    before = Path(srv.STATE.spec).read_bytes()

    res = srv.act_proposal_batch({"ids": [p1["id"], p2["id"]], "decision": "reject"})
    assert res["ok"] is True
    assert res["ok_count"] == 2 and res["failed_count"] == 0
    assert [x["id"] for x in res["results"]] == [p1["id"], p2["id"]]
    assert all(x["status"] == "rejected" for x in res["results"])
    assert Path(srv.STATE.spec).read_bytes() == before
    assert proposal.load(srv.STATE.workdir, p1["id"])["status"] == "rejected"
    assert proposal.load(srv.STATE.workdir, p2["id"])["status"] == "rejected"
    assert res["preview"]["skipped"] is True


# ------------------------------------------------ 2. 批量批准 ----
def test_batch_approve_same_base_marks_rest_stale(srv):
    """同基线的两份提案批量批准：第一份推进 revision，第二份随之 stale。"""
    p1 = _save(srv, [_text_op("同基线先到")], base_revision=0, pid="b-same-1")
    p2 = _save(srv, [_text_op("同基线后到")], base_revision=0, pid="b-same-2")

    res = srv.act_proposal_batch({"ids": [p1["id"], p2["id"]],
                                  "decision": "approve", "preview": False})
    assert res["ok"] is False, "有一份失败，整体 ok 应为 False"
    assert res["ok_count"] == 1 and res["failed_count"] == 1
    assert res["results"][0]["ok"] is True
    assert res["results"][0]["status"] == "approved"
    assert res["results"][1]["ok"] is False
    assert res["results"][1]["status"] == "stale"
    assert "已过期" in res["results"][1]["error"]

    texts = _spec_texts(srv)
    assert "同基线先到" in texts
    assert "同基线后到" not in texts, "过期提案不得写回"
    assert proposal.load(srv.STATE.workdir, p2["id"])["status"] == "stale"
    assert res["revision_after"] == res["revision_before"] + 1


def test_batch_approve_chain_stale_then_fresh(srv):
    """旧提案 stale、新基线提案批准：批处理逐条校验，互不连坐。"""
    p_old = _save(srv, [_text_op("旧基线")], base_revision=0, pid="b-chain-old")
    srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    now = srv._rev_state(srv.STATE.spec)["revision"]
    assert now >= 1
    p_new = _save(srv, [_text_op("新基线")], base_revision=now, pid="b-chain-new")

    res = srv.act_proposal_batch({"ids": [p_old["id"], p_new["id"]],
                                  "decision": "approve", "preview": False})
    assert res["ok_count"] == 1 and res["failed_count"] == 1
    by_id = {x["id"]: x for x in res["results"]}
    assert by_id[p_old["id"]]["status"] == "stale"
    assert by_id[p_new["id"]]["status"] == "approved"
    assert "新基线" in _spec_texts(srv)
    assert "旧基线" not in _spec_texts(srv)


def test_batch_approve_single_failure_does_not_block_others(srv):
    """中间一份写回失败整体回滚，其余提案照常处理。"""
    good = _save(srv, [_text_op("好提案")], base_revision=0, pid="b-good")
    bad_ops = [_text_op("坏提案先写"), _text_op("失败", page="不存在")]
    bad = _save(srv, bad_ops, base_revision=0, pid="b-bad")

    # 坏提案排在前：它失败且回滚后 revision 不变，后面的好提案仍可批准。
    res = srv.act_proposal_batch({"ids": [bad["id"], good["id"]],
                                  "decision": "approve", "preview": False})
    assert res["ok_count"] == 1 and res["failed_count"] == 1
    by_id = {x["id"]: x for x in res["results"]}
    assert by_id[good["id"]]["status"] == "approved"
    assert by_id[bad["id"]]["ok"] is False
    assert by_id[bad["id"]]["status"] == "pending", "失败提案保持待审"
    assert "已整体回滚" in by_id[bad["id"]]["error"]
    texts = _spec_texts(srv)
    assert "好提案" in texts
    assert "坏提案先写" not in texts, "失败提案的写入必须回滚"


def test_batch_unknown_id_reported_not_fatal(srv):
    good = _save(srv, [_text_op("存在的")], base_revision=0, pid="b-exists")
    res = srv.act_proposal_batch({"ids": ["no-such-id", good["id"]],
                                  "decision": "approve", "preview": False})
    assert res["ok_count"] == 1 and res["failed_count"] == 1
    assert res["results"][0]["status"] == "missing"
    assert res["results"][1]["status"] == "approved"


def test_batch_already_decided_is_failure_not_skipped(srv):
    p = _save(srv, [_text_op("已决")], base_revision=0, pid="b-done")
    srv.act_proposal_batch({"ids": [p["id"]], "decision": "reject"})
    res = srv.act_proposal_batch({"ids": [p["id"]], "decision": "approve",
                                  "preview": False})
    assert res["ok_count"] == 0 and res["failed_count"] == 1
    assert res["results"][0]["status"] == "rejected"
    assert "不再受理" in res["results"][0]["error"]


# ------------------------------------------------ 3. 请求校验 ----
def test_batch_rejects_bad_requests(srv):
    p = _save(srv, [_text_op("校验用")], pid="b-valid")
    for body in (
        {"ids": [], "decision": "approve"},
        {"ids": "b-valid", "decision": "approve"},
        {"ids": [p["id"], p["id"]], "decision": "approve"},
        {"ids": [123], "decision": "approve"},
        {"ids": [p["id"]], "decision": "同意"},
        {"ids": ["x" * 3 for _ in range(srv.MAX_BATCH + 1)], "decision": "approve"},
    ):
        with pytest.raises(ValueError):
            srv.act_proposal_batch(body)
    # 校验失败不得动提案状态。
    assert proposal.load(srv.STATE.workdir, p["id"])["status"] == "pending"


# ------------------------------------------------ 4. 预览与审计 ----
def test_batch_previews_once_for_successful_approve(srv, monkeypatch):
    calls = []
    monkeypatch.setattr(srv, "act_preview",
                        lambda body: (calls.append(body) or
                                      {"ok": True, "code": 0, "html": "x.html"}))
    p = _save(srv, [_text_op("预览一次")], base_revision=0, pid="b-prev")
    res = srv.act_proposal_batch({"ids": [p["id"]], "decision": "approve"})
    assert res["ok"] is True
    assert len(calls) == 1, "批量只重预览一次"
    assert res["preview"]["ok"] is True


def test_batch_skips_preview_when_disabled_or_rejected(srv, monkeypatch):
    calls = []
    monkeypatch.setattr(srv, "act_preview", lambda body: calls.append(body) or {"ok": True})
    p1 = _save(srv, [_text_op("关预览")], base_revision=0, pid="b-noprev")
    srv.act_proposal_batch({"ids": [p1["id"]], "decision": "approve", "preview": False})
    p2 = _save(srv, [_text_op("拒")], base_revision=1, pid="b-rejonly")
    srv.act_proposal_batch({"ids": [p2["id"]], "decision": "reject"})
    assert calls == []


def test_batch_audit_summary(srv, workdir, monkeypatch):
    log = workdir / "审计.jsonl"
    monkeypatch.setattr(srv, "AUDIT_LOG", str(log))
    p1 = _save(srv, [_text_op("审1")], base_revision=0, pid="b-aud-1")
    p2 = _save(srv, [_text_op("审2")], base_revision=0, pid="b-aud-2")
    srv.act_proposal_batch({"ids": [p1["id"], p2["id"]], "decision": "approve",
                            "preview": False})
    recs = _audit_recs(srv, log)
    batches = [r for r in recs if r["action"] == "proposal/batch"]
    assert batches, [r["action"] for r in recs]
    last = batches[-1]
    assert last["ok"] is False, "1 成功 1 失败，汇总 ok=False"
    assert "1 成功" in last["error"] and "1 失败" in last["error"]
    assert last["revision_after"] == last["revision_before"] + 1
    # 逐条审计照旧存在。
    assert any(r["action"] == "proposal/approve" for r in recs)
    assert any(r["action"] == "proposal/stale" for r in recs)


# ------------------------------------------------ 5. HTTP ----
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


def test_batch_over_http_partial_and_bad_request(srv):
    p1 = _save(srv, [_text_op("接口1")], base_revision=0, pid="b-http-1")
    p2 = _save(srv, [_text_op("接口2")], base_revision=0, pid="b-http-2")
    server = srv.make_server(0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        status, data = _post(port, "/api/proposal/batch",
                             {"ids": [p1["id"], p2["id"]], "decision": "approve",
                              "preview": False})
        assert status == 200, (status, data)
        assert data["ok_count"] == 1 and data["failed_count"] == 1
        assert data["ok"] is False

        status, data = _post(port, "/api/proposal/batch",
                             {"ids": [], "decision": "approve"})
        assert status == 400, (status, data)
        assert "ids" in data["error"]
        assert "trace" not in data

        status, data = _post(port, "/api/proposal/batch",
                             {"ids": ["x"], "decision": "乱来"})
        assert status == 400, (status, data)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)


def test_batch_route_registered():
    mod = _load_server("aal_ui_server_v062_routes")
    assert "/api/proposal/batch" in mod.ROUTES


# ------------------------------------------------ 6. 界面接线 ----
def test_index_has_batch_controls():
    html = (UI / "index.html").read_text(encoding="utf-8")
    for needle in ('id="btnBatchApprove"', 'id="btnBatchReject"',
                   'id="propSelCount"'):
        assert needle in html, needle


def test_appjs_batch_functions_and_wiring():
    src = (UI / "app.js").read_text(encoding="utf-8")
    for needle in ("function selectedProposalIds(", "function updatePropSelCount(",
                   "async function decideProposals(", "post('/api/proposal/batch'",
                   "$('#btnBatchApprove').onclick = () => decideProposals('approve');",
                   "$('#btnBatchReject').onclick = () => decideProposals('reject');",
                   'class="prop-chk"'):
        assert needle in src, needle


def test_appjs_pending_only_get_checkbox():
    """已决提案不应出现勾选框；待审才有。由 Node 探针验证渲染输出。"""
    src = (UI / "app.js").read_text(encoding="utf-8")
    assert "const chk = st === 'pending'" in src


def test_node_proposal_probe_still_passes():
    node = shutil.which("node")
    assert node, "Node.js 不在 PATH"
    r = subprocess.run([node, os.path.join(ROOT, "tests", "js", "ui_proposal_probe.js"),
                        str(UI / "app.js")], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=60)
    assert r.returncode == 0, (r.stdout + "\n" + r.stderr)[-1200:]
