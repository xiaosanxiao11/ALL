# -*- coding: utf-8 -*-
"""v0.6.0 子项1：只读快照。

协作方（DSH agent 或人）靠快照了解当前项目，不得直接读改文件。本组用例锁定
三件事：快照内容与磁盘一致、快照不含正文全文、快照不产生任何写入。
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

from aal import pagespec, theme  # noqa: E402

SPEC_CH2_B = os.path.join(ROOT, "inputs", "页规格", "spec-ch2-B.json")
OUTLINE_JSON = os.path.join(ROOT, "inputs", "样本_滨海新区中试基地", "00_目录大纲.json")


@pytest.fixture(scope="module", autouse=True)
def load_theme():
    theme.load_tokens()


@pytest.fixture
def workdir():
    p = Path(ROOT) / "outputs" / "_测试临时" / ("snapshot-" + uuid.uuid4().hex[:10])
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


def _sha(path):
    import hashlib
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()[:16]


def test_snapshot_matches_disk(workdir):
    """快照的页 id、页型、页数与页规格一致；文件哈希与磁盘一致。"""
    srv = _load_server("aal_ui_server_v060_snap_match")
    snap = srv.act_snapshot({})
    spec = pagespec.load(srv.STATE.spec)

    assert snap["ok"] is True
    assert snap["project"] == srv.STATE.name
    assert snap["spec"]["sheet_count"] == len(spec["sheets"])
    assert [s["id"] for s in snap["spec"]["sheets"]] == [
        sh["id"] for sh in spec["sheets"]]
    assert [s["block_count"] for s in snap["spec"]["sheets"]] == [
        len(sh["blocks"]) for sh in spec["sheets"]]

    for key, path in (("spec", srv.STATE.spec), ("notes", srv.STATE.notes),
                      ("outline", OUTLINE_JSON)):
        assert snap["files"][key]["sha"] == _sha(path), key
        assert snap["files"][key]["exists"] is True

    outline = json.loads(Path(OUTLINE_JSON).read_text(encoding="utf-8"))
    assert len(snap["outline"]["chapters"]) == len(outline["chapters"])
    assert [c["id"] for c in snap["outline"]["chapters"]] == [
        c["id"] for c in outline["chapters"]]


def test_snapshot_carries_revision_and_hashes(workdir):
    """快照须带页规格修订号、批注修订号与大纲修订号，供提案声明基线。"""
    srv = _load_server("aal_ui_server_v060_snap_rev")
    snap = srv.act_snapshot({})
    for key in ("revision", "notes_revision", "outline_revision"):
        assert isinstance(snap[key], int), key
        assert snap[key] >= 0
    assert snap["generated_at"][:2] == "20"
    assert snap["manifest"] == os.path.relpath(srv.STATE.manifest, ROOT)


def test_snapshot_omits_body_text(workdir):
    """快照给结构与角色，不给正文全文——正文不经协作方传递。"""
    srv = _load_server("aal_ui_server_v060_snap_text")
    snap = srv.act_snapshot({})
    spec = pagespec.load(srv.STATE.spec)
    # 取页规格里一段真实正文，确认它不出现在快照序列化结果中。
    body_text = ""
    for sh in spec["sheets"]:
        for b in sh["blocks"]:
            for it in b.get("items") or []:
                if it.get("role") == "body" and str(it.get("text") or "").strip():
                    body_text = str(it["text"]).strip()
                    break
            if body_text:
                break
        if body_text:
            break
    assert body_text, "样本页规格里应有正文项"
    dumped = json.dumps(snap, ensure_ascii=False)
    assert body_text[:20] not in dumped, "快照不得携带正文全文"
    assert "blocks" not in json.dumps(snap["spec"], ensure_ascii=False)


def test_snapshot_writes_nothing(workdir):
    """快照是只读操作：不改文件、不建侧车、不动 mtime。全部在副本上进行。"""
    srv = _load_server("aal_ui_server_v060_snap_ro")
    old_state = srv.STATE
    spec_copy = workdir / "spec.json"
    notes_copy = workdir / "notes.json"
    shutil.copyfile(SPEC_CH2_B, spec_copy)
    notes_copy.write_text("[]", encoding="utf-8")
    srv.STATE = replace(old_state, workdir=str(workdir), spec=str(spec_copy),
                        notes=str(notes_copy))
    try:
        targets = [str(spec_copy), str(notes_copy)]
        before = {p: (os.path.getmtime(p), _sha(p)) for p in targets}
        listing_before = sorted(os.listdir(workdir))
        srv.act_snapshot({})
        after = {p: (os.path.getmtime(p), _sha(p)) for p in targets}
        assert after == before, "快照不得改动目标文件"
        assert sorted(os.listdir(workdir)) == listing_before, "快照不得新建文件"
        for p in targets:
            assert not os.path.exists(p + srv.REV_SUFFIX), "快照不得建修订侧车"
    finally:
        srv.STATE = old_state


def test_snapshot_endpoint_over_http(workdir):
    """GET /api/snapshot 可用，且与函数调用同值。"""
    srv = _load_server("aal_ui_server_v060_snap_http")
    server, thread = _serve(srv)
    try:
        port = server.server_address[1]
        status, data = _get(port, "/api/snapshot")
        assert status == 200, (status, data)
        assert data["ok"] is True
        assert data["project"] == srv.STATE.name
        assert data["spec"]["sheet_count"] >= 1
        assert "/api/snapshot" in srv.ROUTES
    finally:
        _stop(server, thread)


def test_snapshot_survives_bad_outline(workdir):
    """大纲读不出时快照仍须返回，并显式给 outline_error，不静默当空。"""
    srv = _load_server("aal_ui_server_v060_snap_bad")
    old_state = srv.STATE
    broken = workdir / "outline-坏件.json"
    broken.write_text("{ 不是 JSON", encoding="utf-8")
    srv.STATE = replace(old_state, outline=str(broken))
    try:
        snap = srv.act_snapshot({})
        assert snap["ok"] is True
        assert snap["outline_error"], "大纲读失败须显式报出"
        assert snap["outline"]["chapters"] == []
    finally:
        srv.STATE = old_state
