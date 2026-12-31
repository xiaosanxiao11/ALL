# -*- coding: utf-8 -*-
"""S3-R4-A 操作日志只读面板：GET /api/audit/log、只读约束、按页／来源／结果筛选、
里程碑留痕（预览／应用／出件／校验）与页面入口。"""
import importlib.util
import json
import os
import shutil
import subprocess
import threading
import uuid
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "src" / "aal_ui"
SPEC_CH2_B = ROOT / "inputs" / "页规格" / "spec-ch2-B.json"
OUTLINE_JSON = ROOT / "inputs" / "样本_滨海新区中试基地" / "00_目录大纲.json"

SAMPLE = [
    {"ts": "2026-12-31T10:00:01+0800", "actor": "workbench", "action": "spec/block",
     "target": "outputs/w/spec-编辑后.json", "revision_before": 0, "revision_after": 1,
     "ok": True, "page": "B-01"},
    {"ts": "2026-12-31T10:00:02+0800", "actor": "dsh-agent", "action": "proposal/save",
     "target": "outputs/w/提案/提案-p1.json", "revision_before": 0, "revision_after": 0,
     "ok": True, "proposal_id": "p1", "phase": "received", "page": "B-02"},
    {"ts": "2026-12-31T10:00:03+0800", "actor": "workbench", "action": "spec/text",
     "target": "outputs/w/spec-编辑后.json", "revision_before": 1, "revision_after": 1,
     "ok": False, "page": "B-01", "error": "revision 不符"},
    {"ts": "2026-12-31T10:00:04+0800", "actor": "workbench", "action": "preview/generate",
     "target": "outputs/w/预览B", "revision_before": None, "revision_after": None,
     "ok": True},
]


def _load_server(name):
    p = os.path.join(ROOT, "src", "aal_ui", "server.py")
    spec = importlib.util.spec_from_file_location(name, str(p))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def workdir():
    p = ROOT / "outputs" / "_测试临时" / ("audit-ui-" + uuid.uuid4().hex[:10])
    p.mkdir(parents=True)
    try:
        yield p
    finally:
        shutil.rmtree(p, ignore_errors=True)


@pytest.fixture
def srv(workdir, monkeypatch):
    mod = _load_server("aal_ui_server_s3r4_" + uuid.uuid4().hex[:8])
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


def _write_log(mod, rows):
    with open(mod.AUDIT_LOG, "w", encoding="utf-8") as f:
        for r in rows:
            if isinstance(r, str):
                f.write(r if r.endswith("\n") else r + "\n")
            else:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")


def _recs(mod):
    p = Path(mod.AUDIT_LOG)
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x]


# ------------------------------------------------------------ 1. 读取与筛选 ----
def test_reads_newest_first_and_respects_limit(srv):
    _write_log(srv, SAMPLE)
    r = srv.act_audit_log({"limit": 2})
    assert r["ok"] is True
    assert r["total"] == 4 and r["scanned"] == 4 and r["skipped"] == 0
    assert len(r["items"]) == 2
    assert r["items"][0]["action"] == "preview/generate", "新的在前"
    assert r["items"][1]["action"] == "spec/text"
    assert "B-01" in r["facets"]["pages"] and "B-02" in r["facets"]["pages"]
    assert "dsh-agent" in r["facets"]["actors"]


def test_filters_by_page_actor_action_result_and_keyword(srv):
    _write_log(srv, SAMPLE)
    r = srv.act_audit_log({"page": "B-01"})
    assert r["total"] == 2 and all(x["page"] == "B-01" for x in r["items"])
    r = srv.act_audit_log({"actor": "dsh-agent"})
    assert r["total"] == 1 and r["items"][0]["action"] == "proposal/save"
    r = srv.act_audit_log({"action": "spec/"})
    assert r["total"] == 2 and all(x["action"].startswith("spec/") for x in r["items"])
    r = srv.act_audit_log({"ok": "false"})
    assert r["total"] == 1 and r["items"][0]["action"] == "spec/text"
    r = srv.act_audit_log({"ok": "true"})
    assert r["total"] == 3
    r = srv.act_audit_log({"q": "revision"})
    assert r["total"] == 1 and r["items"][0]["action"] == "spec/text"
    r = srv.act_audit_log({"page": "B-01", "ok": "true", "action": "spec/"})
    assert r["total"] == 1 and r["items"][0]["action"] == "spec/block"


def test_audit_log_missing_file_returns_empty(srv):
    r = srv.act_audit_log({})
    assert r["ok"] is True and r["items"] == [] and r["total"] == 0


def test_bad_lines_skipped_and_read_is_readonly(srv):
    _write_log(srv, SAMPLE[:1] + ["不是 JSON", "[1, 2]", ""] + SAMPLE[1:2])
    before = Path(srv.AUDIT_LOG).read_bytes()
    r = srv.act_audit_log({"limit": 10})
    after = Path(srv.AUDIT_LOG).read_bytes()
    assert r["skipped"] == 2 and r["scanned"] == 2 and r["total"] == 2
    assert after == before, "只读读取不得改动审计文件"


@pytest.mark.parametrize("bad", [{"limit": 0}, {"limit": 501}, {"limit": "abc"}])
def test_limit_validation(srv, bad):
    with pytest.raises(ValueError):
        srv.act_audit_log(bad)


# ------------------------------------------------------------ 2. HTTP 路由 ----
def test_http_get_route_returns_records_and_400(srv):
    import http.client
    _write_log(srv, SAMPLE)
    before = Path(srv.AUDIT_LOG).read_bytes()
    server = srv.make_server(0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
        conn.request("GET", "/api/audit/log?page=B-01&limit=1")
        resp = conn.getresponse()
        data = json.loads(resp.read().decode("utf-8"))
        conn.close()
        assert resp.status == 200
        assert data["ok"] is True and data["total"] == 2
        assert len(data["items"]) == 1
        assert data["items"][0]["page"] == "B-01"

        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
        conn.request("GET", "/api/audit/log?limit=0")
        resp = conn.getresponse()
        data = json.loads(resp.read().decode("utf-8"))
        conn.close()
        assert resp.status == 400 and data["ok"] is False
        assert "limit" in data["error"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)
    assert Path(srv.AUDIT_LOG).read_bytes() == before


# ------------------------------------------------ 3. 页字段与里程碑留痕 ----
def test_edit_records_page_field(srv):
    srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
    recs = [r for r in _recs(srv) if r["action"] == "spec/block"]
    assert recs and recs[-1]["page"] == "B-01"
    assert recs[-1]["ok"] is True


def test_preview_build_verify_milestones_audited(srv, monkeypatch):
    calls = []

    def fake_run(script, args, timeout=120):
        calls.append(script)
        return 0, "ok"

    monkeypatch.setattr(srv, "_run", fake_run)
    srv.act_preview({})
    srv.act_build({})
    (Path(srv.STATE.workdir) / "出件数据.json").write_text("{}", encoding="utf-8")
    srv.act_verify({})
    recs = _recs(srv)
    actions = [r["action"] for r in recs]
    assert "preview/generate" in actions
    assert "build" in actions
    assert "verify" in actions
    for r in recs:
        if r["action"] in ("preview/generate", "build", "verify"):
            assert r["ok"] is True


def test_preview_failure_is_audited(srv, monkeypatch):
    monkeypatch.setattr(srv, "_run", lambda *a, **k: (1, "boom"))
    res = srv.act_preview({})
    assert res["ok"] is False
    rec = [r for r in _recs(srv) if r["action"] == "preview/generate"][-1]
    assert rec["ok"] is False and "退出码 1" in rec["error"]


# ------------------------------------------------------------ 4. 页面入口 ----
def _html():
    return (UI / "index.html").read_text(encoding="utf-8")


def _js():
    return (UI / "app.js").read_text(encoding="utf-8")


def _css():
    return (UI / "app.css").read_text(encoding="utf-8")


def test_index_has_audit_in_history_tab_with_filters():
    html = _html()
    for needle in (
        'id="tabHistory"', 'id="auditBox"',
        'id="auditPage"', 'id="auditActor"', 'id="auditAction"', 'id="auditResult"',
        'id="btnAuditRefresh"', 'id="auditList"', '只读',
    ):
        assert needle in html, needle
    assert 'id="auditDrawer"' not in html and 'id="btnAuditLog"' not in html, "操作日志改为右栏历史页签内的二级入口"
    seg = html[html.index('id="auditBox"'):html.index('id="tabProposal"')]
    for forbidden in ('<form', 'method="post"', '/api/spec', '/api/notes', '/api/proposal'):
        assert forbidden not in seg


def test_appjs_audit_ui_reads_only():
    js = _js()
    for fn in ("function auditActionLabel(", "function auditTime(",
               "function auditItemHtml(", "function renderAuditLog(",
               "function loadAuditLog("):
        assert fn in js, fn
    assert "openAuditDrawer" not in js and "auditDrawer" not in js
    assert "/api/audit/log?" in js
    assert "$('#btnAuditRefresh').onclick = loadAuditLog;" in js
    assert "q.set('page', page);" in js and "q.set('actor', actor);" in js
    assert "q.set('action', action);" in js and "q.set('ok', ok);" in js
    assert "if (tab === 'history') { loadHistory(); loadAuditLog(); }" in js
    seg = js[js.index('/* ============================ 操作日志'):js.index('/* ============================ 右栏页签')]
    assert "/api/audit/log" in seg
    for forbidden in ("/api/spec", "/api/notes", "/api/proposal", "method: 'POST'"):
        assert forbidden not in seg, "操作日志面板不得调用写接口：" + forbidden


def test_css_audit_styles_use_tokens():
    css = _css()
    seg = css[css.index('/* 操作日志抽屉'):css.index('.vtable {')]
    assert "#" not in seg and "rgba(" not in seg
    assert "--success" in seg and "--error" in seg


def test_node_audit_probe():
    node = shutil.which("node")
    assert node, "需要 node 才能运行前端探针"
    probe = ROOT / "tests" / "js" / "ui_audit_probe.js"
    r = subprocess.run([node, str(probe), str(UI / "app.js")],
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, (r.stdout + r.stderr)[-2000:]
    assert "ui_audit_probe: OK" in r.stdout
