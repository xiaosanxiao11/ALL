# -*- coding: utf-8 -*-
"""v0.4.0 页计划基础：复制／删除页写副本，文档页序与校验保持一致。"""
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

from aal import docdoc, theme  # noqa: E402

OUTLINE_JSON = os.path.join(ROOT, "inputs", "样本_滨海新区中试基地", "00_目录大纲.json")


@pytest.fixture(scope="module", autouse=True)
def load_theme():
    theme.load_tokens()


@pytest.fixture
def workdir():
    p = Path(ROOT) / "outputs" / "_测试临时" / ("page-plan-" + uuid.uuid4().hex[:10])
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


def test_duplicate_and_remove_page_roundtrip(workdir):
    srv = _load_server("aal_ui_server_page_plan")
    old_state = srv.STATE
    source = Path(old_state.spec)
    source_bytes = source.read_bytes()
    srv.STATE = replace(old_state, workdir=str(workdir))
    try:
        res = srv.act_page_edit({"page": "B-01", "action": "duplicate"})
        assert res["ok"] is True
        assert res["page"] == "B-01-2"
        copy_path = Path(srv.STATE.spec)
        assert copy_path == workdir / "spec-编辑后.json"
        data = json.loads(copy_path.read_text(encoding="utf-8"))
        assert [sh["id"] for sh in data["sheets"]] == ["B-01", "B-01-2", "B-02", "B-03"]
        assert data["sheets"][1]["blocks"] == data["sheets"][0]["blocks"]
        assert source.read_bytes() == source_bytes
        assert "/api/spec/page" in srv.ROUTES

        outline = docdoc.parse_outline(OUTLINE_JSON)
        built = docdoc.build(data, outline, with_page_numbers=True)
        ids = [p["id"] for p in built["pages"] if p.get("page_type") == "content"]
        assert ids == ["B-01", "B-01-2", "B-02", "B-03"]
        check = docdoc.audit(built, outline)
        assert check["ok"], check["fail"]

        res = srv.act_page_edit({"page": "B-01-2", "action": "remove"})
        assert res["ok"] is True
        data = json.loads(copy_path.read_text(encoding="utf-8"))
        assert [sh["id"] for sh in data["sheets"]] == ["B-01", "B-02", "B-03"]
        assert srv.STATE.spec == str(copy_path)
        assert source.read_bytes() == source_bytes
    finally:
        srv.STATE = old_state


def test_page_plan_rejects_bad_operation(workdir):
    srv = _load_server("aal_ui_server_page_plan_bad")
    old_state = srv.STATE
    srv.STATE = replace(old_state, workdir=str(workdir))
    try:
        with pytest.raises(ValueError):
            srv.act_page_edit({"page": "B-01", "action": "merge"})
        with pytest.raises(ValueError):
            srv.act_page_edit({"page": "没有这页", "action": "duplicate"})
        with pytest.raises(ValueError):
            srv.act_page_edit({"page": "B-01"})
        assert not (workdir / "spec-编辑后.json").exists()
    finally:
        srv.STATE = old_state


def test_move_page_within_same_section(workdir):
    srv = _load_server("aal_ui_server_page_order")
    old_state = srv.STATE
    srv.STATE = replace(old_state, workdir=str(workdir))
    try:
        srv.act_page_edit({"page": "B-01", "action": "duplicate"})
        res = srv.act_page_edit({"page": "B-01", "action": "move", "direction": "down"})
        assert res["ok"] is True
        data = json.loads(Path(srv.STATE.spec).read_text(encoding="utf-8"))
        assert [sh["id"] for sh in data["sheets"]] == ["B-01-2", "B-01", "B-02", "B-03"]

        outline = docdoc.parse_outline(OUTLINE_JSON)
        built = docdoc.build(data, outline, with_page_numbers=True)
        ids = [p["id"] for p in built["pages"] if p.get("page_type") == "content"]
        assert ids == ["B-01-2", "B-01", "B-02", "B-03"]
        check = docdoc.audit(built, outline)
        assert check["ok"], check["fail"]

        res = srv.act_page_edit({"page": "B-01", "action": "move", "direction": "up"})
        assert res["ok"] is True
        data = json.loads(Path(srv.STATE.spec).read_text(encoding="utf-8"))
        assert [sh["id"] for sh in data["sheets"]] == ["B-01", "B-01-2", "B-02", "B-03"]

        with pytest.raises(ValueError):
            srv.act_page_edit({"page": "B-01", "action": "move", "direction": "up"})
        with pytest.raises(ValueError):
            srv.act_page_edit({"page": "B-01", "action": "move", "direction": "left"})
    finally:
        srv.STATE = old_state
