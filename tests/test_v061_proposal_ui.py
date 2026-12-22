# -*- coding: utf-8 -*-
"""v0.6.1：提案审批界面（最简工程展示）。

判据：界面结构存在、按钮接线正确、接口可用；真实 HTTP 走通
列表→批准/拒绝→陈旧 409；不新增接口、不改后端语义。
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


@pytest.fixture(scope="module", autouse=True)
def load_theme():
    theme.load_tokens()


@pytest.fixture
def workdir():
    p = Path(ROOT) / "outputs" / "_测试临时" / ("propui-" + uuid.uuid4().hex[:10])
    p.mkdir(parents=True)
    try:
        yield p
    finally:
        shutil.rmtree(p, ignore_errors=True)


def _text():
    return (UI / "app.js").read_text(encoding="utf-8")


def _load_server(modname):
    p = os.path.join(ROOT, "src", "aal_ui", "server.py")
    spec = importlib.util.spec_from_file_location(modname, p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------ 1. 界面结构 ----
def test_index_has_proposal_block():
    html = (UI / "index.html").read_text(encoding="utf-8")
    for needle in ('id="secProposal"', 'id="proposalList"',
                   'id="proposalCount"', 'id="btnRefreshProposal"'):
        assert needle in html, needle


def test_appjs_has_proposal_functions():
    src = _text()
    for fn in ("function renderProposals(", "async function loadProposals(",
               "async function decideProposal(", "function proposalOpBrief("):
        assert fn in src, fn


def test_appjs_wires_buttons_and_init():
    src = _text()
    assert "$('#btnRefreshProposal').onclick = loadProposals;" in src
    assert "await loadProposals();" in src
    # 决策后刷新页规格（批准）与提案列表。
    assert "await loadProposals();" in src
    assert "await loadSpec();" in src


def test_appjs_calls_existing_endpoints_only():
    """界面只应调既有接口：不得出现新的写通道或未定义的后端路由。"""
    src = _text()
    for ep in ("api('/api/proposal/list')", "post('/api/proposal/decide'"):
        assert ep in src, ep
    assert "/api/proposal" in src and "/api/proposal/decide" in src
    # 面板函数内不得出现被禁止的整份覆盖写接口（读取 /api/spec 另有 tranche）。
    a = src.index("const PROPOSAL_STATUS")
    b = src.index("async function loadStatus()")
    panel = src[a:b]
    assert "post('/api/spec'" not in panel


def test_css_has_proposal_styles():
    css = (UI / "app.css").read_text(encoding="utf-8")
    for cls in (".prop-item", ".prop-head", ".prop-tag", ".prop-op",
                ".prop-approved", ".prop-pending"):
        assert cls in css, cls


# ------------------------------------------------ 2. 前端探针 ----
def test_node_proposal_probe():
    node = shutil.which("node")
    assert node, "Node.js 不在 PATH"
    probe = os.path.join(ROOT, "tests", "js", "ui_proposal_probe.js")
    app = os.path.join(UI, "app.js")
    r = subprocess.run([node, probe, app], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=60)
    assert r.returncode == 0, (r.stdout + "\n" + r.stderr)[-1200:]


# ------------------------------------------------ 3. 后端接口 ----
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


def _get(port, path):
    import http.client
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        return resp.status, json.loads(resp.read().decode("utf-8", "replace"))
    finally:
        conn.close()


@pytest.fixture
def srv(workdir):
    mod = _load_server("aal_ui_server_v061_ui_" + uuid.uuid4().hex[:8])
    old = mod.STATE
    spec_copy = workdir / "spec.json"
    shutil.copyfile(SPEC_CH2_B, spec_copy)
    notes_copy = workdir / "notes.json"
    notes_copy.write_text("[]", encoding="utf-8")
    mod.STATE = replace(old, workdir=str(workdir), spec=str(spec_copy),
                        notes=str(notes_copy), outline=mod.STATE.outline)
    server = mod.make_server(0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield mod, server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)
        mod.STATE = old


def test_list_then_approve_flows_through(srv):
    """列表能列出待审提案；批准后状态变 approved、页规格副本变化。"""
    mod, port = srv
    p = proposal.build("dsh-agent", 0, [
        {"action": "spec/text",
         "payload": {"page": "B-01", "block": 0, "item": 1, "text": "界面审批改的字"}}
    ])
    mod.act_proposal_save({"proposal": p})

    status, listed = _get(port, "/api/proposal/list")
    assert status == 200
    assert listed["count"] == 1
    assert listed["items"][0]["id"] == p["id"]
    assert listed["items"][0]["status"] == "pending"

    status, res = _post(port, "/api/proposal/decide",
                        {"id": p["id"], "decision": "approve", "preview": False,
                         "actor": "ui-tester"})
    assert status == 200, (status, res)
    assert res["status"] == "approved"

    status, listed = _get(port, "/api/proposal/list")
    assert listed["items"][0]["status"] == "approved"

    copy_path = Path(mod.STATE.workdir) / "spec-编辑后.json"
    assert copy_path.is_file()
    assert "界面审批改的字" in copy_path.read_text(encoding="utf-8")
    # 项目原副本（审批前 STATE.spec 指的那份）不得被写。
    original = Path(mod.STATE.workdir) / "spec.json"
    assert "界面审批改的字" not in original.read_text(encoding="utf-8")


def test_reject_keeps_spec_unchanged(srv):
    mod, port = srv
    p = proposal.build("dsh-agent", 0, [
        {"action": "spec/text",
         "payload": {"page": "B-01", "block": 0, "item": 1, "text": "不该出现"}}])
    mod.act_proposal_save({"proposal": p})
    before = Path(mod.STATE.spec).read_bytes()
    status, res = _post(port, "/api/proposal/decide",
                        {"id": p["id"], "decision": "reject", "actor": "ui-tester"})
    assert status == 200
    assert res["status"] == "rejected"
    assert Path(mod.STATE.spec).read_bytes() == before
    assert not (Path(mod.STATE.workdir) / "spec-编辑后.json").exists()


def test_stale_returns_409_for_ui(srv):
    mod, port = srv
    p = proposal.build("dsh-agent", 0, [
        {"action": "spec/text",
         "payload": {"page": "B-01", "block": 0, "item": 1, "text": "旧基线"}}])
    mod.act_proposal_save({"proposal": p})
    # 模拟人先改了一次，revision 前进。
    mod.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    status, res = _post(port, "/api/proposal/decide",
                        {"id": p["id"], "decision": "approve", "preview": False})
    assert status == 409, (status, res)
    assert "已过期" in res["error"]


def test_proposal_endpoints_unchanged():
    """v0.6.1 不改后端：既有提案路由仍在 ROUTES。"""
    mod = _load_server("aal_ui_server_v061_routes")
    for path in ("/api/proposal", "/api/proposal/get", "/api/proposal/list",
                 "/api/proposal/decide"):
        assert path in mod.ROUTES, path


def test_ui_does_not_skip_approval():
    """界面不得出现自动批准或绕过 decide 直接调编辑接口的字样。"""
    src = _text()
    # 提案面板的函数（PROPOSAL_STATUS 到 decideProposal）不得直接调编辑接口。
    a = src.index("const PROPOSAL_STATUS")
    b = src.index("async function loadStatus()")
    panel = src[a:b]
    for bad in ("/api/spec/block", "/api/spec/text", "/api/spec/page"):
        assert bad not in panel, bad
    for bad in ("autoApprove", "自动批准"):
        assert bad not in panel, bad
