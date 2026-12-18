# -*- coding: utf-8 -*-
"""v0.4.0 起步：页规格块网格编辑写副本、校验拦截与 STATE 联动。"""
import importlib.util
import json
import os
import sys
import uuid
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from aal import pagespec, theme  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def load_theme():
    theme.load_tokens()


@pytest.fixture
def workdir():
    p = Path(ROOT) / "outputs" / "_测试临时" / ("spec-edit-" + uuid.uuid4().hex[:10])
    p.mkdir(parents=True)
    try:
        yield p
    finally:
        import shutil
        shutil.rmtree(p, ignore_errors=True)


def _load_server(modname):
    p = os.path.join(ROOT, "src", "aal_ui", "server.py")
    spec = importlib.util.spec_from_file_location(modname, p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_edit_block_writes_copy_and_rejects_invalid_grid(workdir):
    srv = _load_server("aal_ui_server_spec_edit")
    old_state = srv.STATE
    source = Path(old_state.spec)
    source_bytes = source.read_bytes()
    srv.STATE = replace(old_state, workdir=str(workdir))
    try:
        res = srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
        assert res["ok"] is True
        copy_path = Path(srv.STATE.spec)
        assert copy_path == workdir / "spec-编辑后.json"
        assert copy_path.is_file()
        edited = json.loads(copy_path.read_text(encoding="utf-8"))
        assert edited["sheets"][0]["blocks"][0]["span"] == 5
        assert source.read_bytes() == source_bytes
        assert isinstance(res["warnings"], list)
        assert "/api/spec/block" in srv.ROUTES

        before = copy_path.read_bytes()
        with pytest.raises(pagespec.SpecError):
            srv.act_edit_block({"page": "B-01", "block": 0, "span": 99})
        assert copy_path.read_bytes() == before
        assert srv.STATE.spec == str(copy_path)
    finally:
        srv.STATE = old_state


def test_edit_block_rejects_figure_row_and_bad_arguments(workdir):
    srv = _load_server("aal_ui_server_spec_edit_bad")
    old_state = srv.STATE
    srv.STATE = replace(old_state, workdir=str(workdir))
    try:
        with pytest.raises(ValueError):
            srv.act_edit_block({"page": "B-01", "block": 3, "row": 0})
        with pytest.raises(ValueError):
            srv.act_edit_block({"page": "没有这页", "block": 0, "span": 5})
        with pytest.raises(ValueError):
            srv.act_edit_block({"page": "B-01", "block": 0, "span": "5"})
        with pytest.raises(ValueError):
            srv.act_edit_block({"page": "B-01", "block": 0})
    finally:
        srv.STATE = old_state
