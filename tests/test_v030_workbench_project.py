# -*- coding: utf-8 -*-
"""v0.3.0 工作台项目建档：新建清单、切换上下文、列表与不覆盖。"""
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


@pytest.fixture
def workdir():
    p = Path(ROOT) / "outputs" / "_测试临时" / ("workbench-" + uuid.uuid4().hex[:10])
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


def test_create_project_api_persists_manifest_and_switches(workdir):
    srv = _load_server("aal_ui_server_create_project")
    old_state = srv.STATE
    pid = "testproj-" + uuid.uuid4().hex[:8]
    manifest_path = Path(ROOT) / "projects" / (pid + ".json")
    work = workdir / "work"
    rel = lambda p: os.path.relpath(str(p), ROOT).replace("\\", "/")  # noqa: E731
    body = {
        "name": "接口建档测试项目",
        "project_id": pid,
        "spec": "inputs/页规格/spec-ch2-B.json",
        "outline": "inputs/样本_滨海新区中试基地/00_目录大纲.json",
        "tokens": "inputs/令牌/tokens.json",
        "workdir": rel(work),
        "notes": rel(work / "批注.json"),
    }
    try:
        res = srv.act_create_project(body)
        assert res["ok"] is True
        assert srv.STATE.name == "接口建档测试项目"
        assert srv.STATE.manifest == str(manifest_path)
        assert manifest_path.is_file()
        assert work.is_dir()
        saved = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert saved["outline"] == "inputs/样本_滨海新区中试基地/00_目录大纲.json"
        assert saved["workdir"] == rel(work)

        listed = srv.act_list_projects({})
        hit = [p for p in listed["projects"] if p.get("name") == "接口建档测试项目"]
        assert len(hit) == 1 and hit[0]["current"] is True
        assert "/api/projects/create" in srv.ROUTES

        with pytest.raises(ValueError):
            srv.act_create_project(body)
    finally:
        srv.STATE = old_state
        if manifest_path.exists():
            manifest_path.unlink()
        if manifest_path.parent.exists():
            try:
                manifest_path.parent.rmdir()
            except OSError:
                pass


def test_create_project_rejects_missing_field_and_bad_id(workdir):
    srv = _load_server("aal_ui_server_create_project_bad")
    old_state = srv.STATE
    try:
        with pytest.raises(ValueError):
            srv.act_create_project({"name": "缺字段"})
        with pytest.raises(ValueError):
            srv.act_create_project({"name": "坏 id", "project_id": "../逃逸"})
    finally:
        srv.STATE = old_state
