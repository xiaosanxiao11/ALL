# -*- coding: utf-8 -*-
"""v0.6.0 子项2：变更提案契约。

锁定四件事：结构校验会失败、动作白名单挡住越权、落盘只写提案目录、
已批／已拒的提案不得覆盖。全部在 outputs 临时目录进行，不碰 inputs。
"""
import importlib.util
import json
import os
import shutil
import sys
import uuid
from pathlib import Path

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from aal import proposal, theme  # noqa: E402

SPEC_CH2_B = os.path.join(ROOT, "inputs", "页规格", "spec-ch2-B.json")


@pytest.fixture(scope="module", autouse=True)
def load_theme():
    theme.load_tokens()


@pytest.fixture
def workdir():
    p = Path(ROOT) / "outputs" / "_测试临时" / ("proposal-" + uuid.uuid4().hex[:10])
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


def _op(action="spec/text", **payload):
    base = {"page": "B-01", "block": 0, "item": 1, "text": "改后"}
    base.update(payload)
    return {"action": action, "payload": base}


def _good(pid=None, ops=None, base_revision=0):
    return proposal.build("dsh-agent", base_revision, ops or [_op()], pid=pid)


# ------------------------------------------------------- 1. 结构校验 ----
def test_build_requires_core_fields():
    """缺 author／created_at／ops 或 revision 非法时构造即失败。"""
    with pytest.raises(proposal.ProposalError):
        proposal.build("", 0, [_op()])
    with pytest.raises(proposal.ProposalError):
        proposal.build("dsh-agent", -1, [_op()])
    with pytest.raises(proposal.ProposalError):
        proposal.build("dsh-agent", True, [_op()])
    with pytest.raises(proposal.ProposalError):
        proposal.build("dsh-agent", 0, [])
    with pytest.raises(proposal.ProposalError):
        proposal.build("dsh-agent", 0, "不是数组")


def test_validate_rejects_bad_schema_version_and_status():
    p = _good()
    bad = json.loads(json.dumps(p))
    bad["schema_version"] = 2
    with pytest.raises(proposal.ProposalError):
        proposal.validate(bad)
    bad = json.loads(json.dumps(p))
    bad["status"] = "随便"
    with pytest.raises(proposal.ProposalError):
        proposal.validate(bad)


def test_validate_rejects_bad_id():
    """提案 id 进文件名，必须挡目录穿越与非法字符。"""
    for bad in ("../逃逸", "a/b", "", "带 空格", "x" * 65):
        with pytest.raises(proposal.ProposalError):
            proposal.proposal_path("out", bad)


# ------------------------------------------------ 2. 动作白名单 ----
def test_rejects_forbidden_actions():
    """整份覆盖、切上下文、出件等动作不在白名单，且拒绝信息给出理由。"""
    for action in ("/api/spec", "/api/context", "/api/build", "/api/notes"):
        with pytest.raises(proposal.ProposalError) as ei:
            proposal.validate(_good(ops=[{"action": action, "payload": {}}]))
        assert "禁止" in str(ei.value), action


def test_rejects_unknown_action():
    with pytest.raises(proposal.ProposalError) as ei:
        proposal.validate(_good(ops=[{"action": "spec/随便改", "payload": {}}]))
    assert "白名单" in str(ei.value)


def test_rejects_missing_required_payload_fields():
    """各动作的必填字段缺一即拒，避免把残缺动作留到审批时才炸。"""
    with pytest.raises(proposal.ProposalError):
        proposal.validate(_good(ops=[{"action": "spec/block", "payload": {"page": "B-01"}}]))
    with pytest.raises(proposal.ProposalError):
        proposal.validate(_good(ops=[{"action": "spec/split", "payload": {"page": "B-01"}}]))
    with pytest.raises(proposal.ProposalError):
        proposal.validate(_good(ops=[{"action": "spec/merge",
                                      "payload": {"page": "B-01"}}]))
    with pytest.raises(proposal.ProposalError):
        proposal.validate(_good(ops=[{"action": "spec/section",
                                      "payload": {"page": "B-01"}}]))


def test_rejects_bad_sub_action():
    """spec/page 与 outline 的子动作各有白名单。"""
    with pytest.raises(proposal.ProposalError):
        proposal.validate(_good(ops=[{"action": "spec/page",
                                      "payload": {"page": "B-01", "action": "乱来"}}]))
    with pytest.raises(proposal.ProposalError):
        proposal.validate(_good(ops=[{"action": "outline",
                                      "payload": {"action": "删除整章"}}]))


def test_accepts_every_whitelisted_action():
    """白名单内每个动作都能构造出合法提案——防白名单与必填字段写反。"""
    samples = {
        "spec/block": {"page": "B-01", "block": 0, "span": 4},
        "spec/text": {"page": "B-01", "block": 0, "text": "x"},
        "spec/page": {"page": "B-01", "action": "duplicate"},
        "spec/page_type": {"page": "B-01", "page_type": "A"},
        "spec/split": {"page": "B-01", "at_row": 2},
        "spec/merge": {"page": "B-01", "with_page": "B-02"},
        "spec/drag": {"page": "B-01", "block": 0, "x": 0.2, "y": 0.3},
        "spec/section": {"page": "B-01", "section_id": "sec-2.1"},
        "outline": {"action": "rename_chapter", "chapter_id": "ch-01", "name": "新章名"},
    }
    assert set(samples) == set(proposal.OPS)
    for action, payload in samples.items():
        p = _good(ops=[{"action": action, "payload": payload}])
        assert p["ops"][0]["action"] == action


def test_rejects_too_many_ops():
    ops = [_op() for _ in range(proposal.MAX_OPS + 1)]
    with pytest.raises(proposal.ProposalError) as ei:
        proposal.build("dsh-agent", 0, ops)
    assert "最多" in str(ei.value)


# ------------------------------------------------- 3. 落盘与读取 ----
def test_save_and_load_roundtrip(workdir):
    p = _good()
    path = proposal.save(str(workdir), p)
    assert path == os.path.join(str(workdir), "提案", "提案-%s.json" % p["id"])
    got = proposal.load(str(workdir), p["id"])
    assert got == p
    assert got["status"] == "pending"


def test_list_all_sorts_and_reports_bad(workdir):
    """列表按时间倒序；坏件单列，不打断整表。"""
    old = _good(pid="a-old")
    old["created_at"] = "2026-12-18T10:00:00+0800"
    new = _good(pid="b-new")
    new["created_at"] = "2026-12-18T11:00:00+0800"
    proposal.save(str(workdir), old)
    proposal.save(str(workdir), new)
    d = Path(workdir) / "提案"
    (d / "提案-坏件.json").write_text("{ 不是 JSON", encoding="utf-8")

    got = proposal.list_all(str(workdir))
    assert [x["id"] for x in got["items"]] == ["b-new", "a-old"]
    assert len(got["bad"]) == 1
    assert "坏件" in got["bad"][0]["file"]


def test_list_all_empty_when_no_dir(workdir):
    got = proposal.list_all(str(workdir / "没有这个目录"))
    assert got == {"items": [], "bad": []}


# ------------------------------------------------- 4. 工作台接口 ----
def test_save_endpoint_writes_only_proposal_dir(workdir):
    """收提案只写 <workdir>\\提案\\，不动页规格、批注、大纲。"""
    srv = _load_server("aal_ui_server_v060_prop_save")
    from dataclasses import replace
    old_state = srv.STATE
    spec_copy = workdir / "spec.json"
    shutil.copyfile(SPEC_CH2_B, spec_copy)
    srv.STATE = replace(old_state, workdir=str(workdir), spec=str(spec_copy))
    spec_before = spec_copy.read_bytes()
    try:
        p = _good()
        res = srv.act_proposal_save({"proposal": p})
        assert res["ok"] is True
        assert res["status"] == "pending"
        assert res["ops"] == 1
        assert (workdir / "提案" / ("提案-%s.json" % p["id"])).is_file()
        assert spec_copy.read_bytes() == spec_before, "收提案不得改页规格"
    finally:
        srv.STATE = old_state


def test_save_endpoint_rejects_bad_proposal(workdir):
    """非法提案 400 且不落盘。"""
    srv = _load_server("aal_ui_server_v060_prop_bad")
    from dataclasses import replace
    old_state = srv.STATE
    srv.STATE = replace(old_state, workdir=str(workdir))
    try:
        with pytest.raises(ValueError) as ei:
            srv.act_proposal_save({"proposal": _good(ops=[
                {"action": "/api/spec", "payload": {}}])})
        assert "禁止" in str(ei.value)
        assert not (workdir / "提案").exists() or not any(
            (workdir / "提案").iterdir()), "非法提案不得落盘"
    finally:
        srv.STATE = old_state


def test_save_endpoint_refuses_overwrite_of_decided(workdir):
    """已批／已拒的提案不得被覆盖重提。"""
    srv = _load_server("aal_ui_server_v060_prop_decided")
    from dataclasses import replace
    old_state = srv.STATE
    srv.STATE = replace(old_state, workdir=str(workdir))
    try:
        p = _good(pid="decided-1")
        srv.act_proposal_save({"proposal": p})
        approved = json.loads(json.dumps(p))
        approved["status"] = "approved"
        proposal.save(str(workdir), approved)

        with pytest.raises(ValueError) as ei:
            srv.act_proposal_save({"proposal": p})
        assert "不得覆盖" in str(ei.value)

        # pending 状态允许改写（人还没批，改提案是正常的）。
        pending = _good(pid="pending-1")
        srv.act_proposal_save({"proposal": pending})
        again = json.loads(json.dumps(pending))
        again["reason"] = "补充理由"
        srv.act_proposal_save({"proposal": again})
        assert proposal.load(str(workdir), "pending-1")["reason"] == "补充理由"
    finally:
        srv.STATE = old_state


def test_get_and_list_endpoints(workdir):
    srv = _load_server("aal_ui_server_v060_prop_get")
    from dataclasses import replace
    old_state = srv.STATE
    srv.STATE = replace(old_state, workdir=str(workdir))
    try:
        p = _good(pid="get-1")
        srv.act_proposal_save({"proposal": p})
        got = srv.act_proposal_get({"id": "get-1"})
        assert got["proposal"]["id"] == "get-1"
        assert got["path"].endswith("提案-get-1.json")

        listed = srv.act_proposal_list({})
        assert listed["count"] == 1
        assert listed["items"][0]["id"] == "get-1"
        assert listed["bad"] == []

        with pytest.raises(ValueError):
            srv.act_proposal_get({"id": "不存在"})
    finally:
        srv.STATE = old_state


def test_proposal_routes_registered():
    srv = _load_server("aal_ui_server_v060_prop_routes")
    for path in ("/api/proposal", "/api/proposal/get", "/api/proposal/list"):
        assert path in srv.ROUTES, path


# --------------------------------------------- 5. HTTP 状态码映射 ----
def _post(port, path, payload):
    import http.client
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        conn.request("POST", path, body=body,
                     headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        return resp.status, json.loads(resp.read().decode("utf-8", "replace"))
    finally:
        conn.close()


def test_illegal_action_returns_400_not_500(workdir):
    """非法提案曾以 500 冒泡（服务端故障）；判据要求「非法动作被拒」，须 400。"""
    srv = _load_server("aal_ui_server_v060_prop_400")
    from dataclasses import replace
    old_state = srv.STATE
    srv.STATE = replace(old_state, workdir=str(workdir))
    server = srv.make_server(0)
    import threading
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        # 手工构造：build() 自带校验，非法提案只能绕过它造出来。
        bad = {
            "schema_version": 1, "id": "http-bad-1", "author": "dsh-agent",
            "created_at": "2026-12-18T15:30:00+0800", "base_revision": 0,
            "reason": "", "status": "pending",
            "ops": [{"action": "/api/spec", "payload": {}}],
        }
        status, data = _post(port, "/api/proposal", {"proposal": bad})
        assert status == 400, (status, data)
        assert "禁止" in data["error"]
        assert "trace" not in data, "请求错误不得回带堆栈"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)
        srv.STATE = old_state


def test_edit_input_errors_return_400(workdir):
    """编辑接口的输入校验错误（无此页、缺字段）曾回 500；现须 400。"""
    srv = _load_server("aal_ui_server_v060_edit_400")
    from dataclasses import replace
    old_state = srv.STATE
    spec_copy = workdir / "spec.json"
    shutil.copyfile(SPEC_CH2_B, spec_copy)
    srv.STATE = replace(old_state, workdir=str(workdir), spec=str(spec_copy))
    server = srv.make_server(0)
    import threading
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        status, data = _post(port, "/api/spec/text",
                             {"page": "没有这一页", "block": 0, "text": "x"})
        assert status == 400, (status, data)
        assert "无此页" in data["error"]

        status, data = _post(port, "/api/spec/block", {"block": 0, "span": 4})
        assert status == 400, (status, data)
        assert "缺 page" in data["error"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)
        srv.STATE = old_state
