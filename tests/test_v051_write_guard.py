# -*- coding: utf-8 -*-
"""v0.5.1 写接口地基：结构校验、只读目录、修订号乐观并发、审计留痕。

每条用例在修复前代码上须失败：`POST /api/spec` 曾直接落盘、`_safe` 曾放行
`inputs\\`、写接口曾无修订号、审计文件曾不存在。测试只写 outputs 下临时目录，
不改输入件，不调用 InDesign。
"""
import importlib.util
import json
import os
import shutil
import threading
import uuid
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys_path_added = None
import sys  # noqa: E402

sys.path.insert(0, os.path.join(ROOT, "src"))

from aal import theme  # noqa: E402

SPEC_CH2_B = os.path.join(ROOT, "inputs", "页规格", "spec-ch2-B.json")


@pytest.fixture(scope="module", autouse=True)
def load_theme():
    theme.load_tokens()


@pytest.fixture
def workdir():
    p = Path(ROOT) / "outputs" / "_测试临时" / ("write-guard-" + uuid.uuid4().hex[:10])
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


def _get(port, path):
    import http.client
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        return resp.status, json.loads(resp.read().decode("utf-8", "replace"))
    finally:
        conn.close()


def _serve(srv):
    server = srv.make_server(0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def _stop(server, thread):
    server.shutdown()
    server.server_close()
    thread.join(5)


# --------------------------------------------------- 1. POST /api/spec 校验 ----
def test_save_spec_rejects_invalid_structure(workdir):
    """非法页规格曾直接落盘；现须 400，且目标文件保持原内容。"""
    srv = _load_server("aal_ui_server_v051_invalid")
    target = workdir / "spec.json"
    shutil.copyfile(SPEC_CH2_B, target)
    before = target.read_bytes()
    old_state = srv.STATE
    srv.STATE = replace(old_state, spec=str(target))
    server, thread = _serve(srv)
    try:
        port = server.server_address[1]
        status, data = _post(port, "/api/spec", {"spec": {"meta": {"版本": "坏件"}}})
        assert status == 400, (status, data)
        assert "sheets" in data["error"]
        assert target.read_bytes() == before, "非法页规格不得落盘"

        status, data = _post(port, "/api/spec", {"spec": {"sheets": [], "meta": {}}})
        assert status == 400, (status, data)
        assert target.read_bytes() == before
    finally:
        _stop(server, thread)
        srv.STATE = old_state


def test_save_spec_accepts_valid_and_bumps_revision(workdir):
    """合法页规格落盘后须给出修订号，侧车记录同值。"""
    srv = _load_server("aal_ui_server_v051_valid")
    target = workdir / "spec.json"
    shutil.copyfile(SPEC_CH2_B, target)
    spec = json.loads(target.read_text(encoding="utf-8"))
    old_state = srv.STATE
    srv.STATE = replace(old_state, spec=str(target))
    server, thread = _serve(srv)
    try:
        port = server.server_address[1]
        status, data = _post(port, "/api/spec", {"spec": spec})
        assert status == 200, (status, data)
        assert data["revision"] == 1
        side = json.loads((workdir / "spec.json.rev.json").read_text(encoding="utf-8"))
        assert side["revision"] == 1
        assert side["sha"]

        status, got = _get(port, "/api/spec/revision")
        assert status == 200
        assert got["revision"] == 1
    finally:
        _stop(server, thread)
        srv.STATE = old_state


# --------------------------------------------------------- 2. 只读目录拦截 ----
def test_save_spec_refuses_readonly_dirs(workdir):
    """写 inputs\\ 曾放行；现须 400 且原输入件字节不变。"""
    srv = _load_server("aal_ui_server_v051_readonly")
    victim = Path(ROOT) / "inputs" / "页规格" / "spec-m1.json"
    before = victim.read_bytes()
    old_state = srv.STATE
    srv.STATE = replace(old_state, workdir=str(workdir))
    server, thread = _serve(srv)
    try:
        port = server.server_address[1]
        spec = json.loads(victim.read_text(encoding="utf-8"))
        status, data = _post(port, "/api/spec",
                             {"path": "inputs/页规格/spec-m1.json", "spec": spec})
        assert status == 400, (status, data)
        assert "只读目录" in data["error"]
        assert victim.read_bytes() == before, "输入件不得被写接口改动"

        status, data = _post(port, "/api/spec",
                             {"path": "references/外部讲义/docs/zh/index.md", "spec": spec})
        assert status == 400, (status, data)
    finally:
        _stop(server, thread)
        srv.STATE = old_state


def test_create_project_refuses_readonly_workdir(workdir):
    """项目建档的 workdir 曾可指向 inputs\\；现须拒绝且不建清单。"""
    srv = _load_server("aal_ui_server_v051_project")
    old_state = srv.STATE
    srv.STATE = replace(old_state, workdir=str(workdir))
    pid = "guard-" + uuid.uuid4().hex[:8]
    manifest = Path(ROOT) / "projects" / (pid + ".json")
    try:
        with pytest.raises(ValueError) as ei:
            srv.act_create_project({
                "name": "越权建档", "project_id": pid,
                "spec": "inputs/页规格/spec-m1.json",
                "outline": "inputs/样本_滨海新区中试基地/00_目录大纲.json",
                "tokens": "inputs/令牌/tokens.json",
                "workdir": "inputs/页规格",
                "notes": "outputs/M6通用性/批注.json",
            })
        assert "只读目录" in str(ei.value)
        assert not manifest.exists(), "被拒的建档不得留下清单"
    finally:
        if manifest.exists():
            manifest.unlink()
        srv.STATE = old_state


# --------------------------------------------------- 3. 修订号乐观并发 ----
def test_save_spec_rejects_stale_revision(workdir):
    """陈旧 revision 写入曾静默覆盖；现须 409 且文件不动。"""
    srv = _load_server("aal_ui_server_v051_stale")
    target = workdir / "spec.json"
    shutil.copyfile(SPEC_CH2_B, target)
    spec = json.loads(target.read_text(encoding="utf-8"))
    old_state = srv.STATE
    srv.STATE = replace(old_state, spec=str(target))
    server, thread = _serve(srv)
    try:
        port = server.server_address[1]
        status, data = _post(port, "/api/spec", {"spec": spec})
        assert status == 200, (status, data)
        assert data["revision"] == 1

        after_first = target.read_bytes()
        edited = json.loads(json.dumps(spec))
        edited["meta"]["版本"] = "陈旧写入"
        status, data = _post(port, "/api/spec", {"spec": edited, "revision": 0})
        assert status == 409, (status, data)
        assert data["revision"] == 1
        assert target.read_bytes() == after_first, "被拒的陈旧写入不得改文件"

        status, data = _post(port, "/api/spec", {"spec": edited, "revision": 1})
        assert status == 200, (status, data)
        assert data["revision"] == 2
        assert json.loads(target.read_text(encoding="utf-8"))["meta"]["版本"] == "陈旧写入"
    finally:
        _stop(server, thread)
        srv.STATE = old_state


def test_edit_block_bumps_revision_and_rejects_stale(workdir):
    """编辑接口须返回新修订号；带旧修订号再写须被拒。"""
    srv = _load_server("aal_ui_server_v051_edit")
    copy_path = workdir / "spec-编辑后.json"
    shutil.copyfile(SPEC_CH2_B, copy_path)
    old_state = srv.STATE
    srv.STATE = replace(old_state, workdir=str(workdir), spec=str(copy_path))
    try:
        res = srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
        assert res["ok"] is True
        assert res["revision"] == 1

        before = copy_path.read_bytes()
        with pytest.raises(srv.Conflict):
            srv.act_edit_block({"page": "B-01", "block": 0, "span": 4, "revision": 0})
        assert copy_path.read_bytes() == before

        res = srv.act_edit_block({"page": "B-01", "block": 0, "span": 4, "revision": 1})
        assert res["revision"] == 2
        saved = json.loads(copy_path.read_text(encoding="utf-8"))
        assert saved["sheets"][0]["blocks"][0]["span"] == 4
    finally:
        srv.STATE = old_state


def test_edit_endpoint_maps_conflict_to_409(workdir):
    """HTTP 层：陈旧 revision 曾以 500 冒泡；现须 409 且带当前修订号。"""
    srv = _load_server("aal_ui_server_v051_http")
    copy_path = workdir / "spec-编辑后.json"
    shutil.copyfile(SPEC_CH2_B, copy_path)
    old_state = srv.STATE
    srv.STATE = replace(old_state, workdir=str(workdir), spec=str(copy_path))
    server, thread = _serve(srv)
    try:
        port = server.server_address[1]
        status, data = _post(port, "/api/spec/block",
                             {"page": "B-01", "block": 0, "span": 5})
        assert status == 200, (status, data)
        assert data["revision"] == 1

        status, data = _post(port, "/api/spec/block",
                             {"page": "B-01", "block": 0, "span": 4, "revision": 0})
        assert status == 409, (status, data)
        assert "修订号不符" in data["error"]
        assert json.loads(copy_path.read_text(encoding="utf-8")
                          )["sheets"][0]["blocks"][0]["span"] == 5
    finally:
        _stop(server, thread)
        srv.STATE = old_state


# ------------------------------------------------------------- 4. 审计 ----
def test_writes_append_audit_records(workdir, monkeypatch):
    """写操作须留痕：时间、动作、目标、修订号前后值、结果。"""
    srv = _load_server("aal_ui_server_v051_audit")
    log = workdir / "审计.jsonl"
    monkeypatch.setattr(srv, "AUDIT_LOG", str(log))
    copy_path = workdir / "spec-编辑后.json"
    shutil.copyfile(SPEC_CH2_B, copy_path)
    old_state = srv.STATE
    srv.STATE = replace(old_state, workdir=str(workdir), spec=str(copy_path))
    try:
        srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
        srv.act_edit_block_text({"page": "B-01", "block": 0, "item": 0, "text": "测试"})
        lines = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines() if x]
        assert len(lines) == 2, lines
        first = lines[0]
        for key in ("ts", "actor", "action", "target", "revision_before",
                    "revision_after", "ok"):
            assert key in first, sorted(first)
        assert first["action"] == "spec/block"
        assert first["ok"] is True
        assert first["revision_after"] == first["revision_before"] + 1
        assert lines[1]["action"] == "spec/text"
        assert lines[1]["revision_after"] == first["revision_after"] + 1
        assert first["ts"][:2] == "20"
    finally:
        srv.STATE = old_state


def test_audit_records_failed_guard(workdir, monkeypatch):
    """被修订号拦下的写入须在审计里留下 ok=false 与原因。"""
    srv = _load_server("aal_ui_server_v051_audit_fail")
    log = workdir / "审计.jsonl"
    monkeypatch.setattr(srv, "AUDIT_LOG", str(log))
    target = workdir / "spec.json"
    shutil.copyfile(SPEC_CH2_B, target)
    spec = json.loads(target.read_text(encoding="utf-8"))
    old_state = srv.STATE
    srv.STATE = replace(old_state, spec=str(target))
    server, thread = _serve(srv)
    try:
        port = server.server_address[1]
        _post(port, "/api/spec", {"spec": spec})
        status, _ = _post(port, "/api/spec", {"spec": spec, "revision": 0})
        assert status == 409
        recs = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines() if x]
        bad = [r for r in recs if not r["ok"]]
        assert bad, recs
        assert bad[-1]["action"] == "spec/save"
        assert "修订号不符" in bad[-1]["error"]
    finally:
        _stop(server, thread)
        srv.STATE = old_state
