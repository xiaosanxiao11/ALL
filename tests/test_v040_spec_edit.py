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


def test_edit_block_text_items_caption_and_block_text(workdir):
    srv = _load_server("aal_ui_server_text_edit")
    old_state = srv.STATE
    source = Path(old_state.spec)
    source_bytes = source.read_bytes()
    srv.STATE = replace(old_state, workdir=str(workdir))
    try:
        res = srv.act_edit_block_text(
            {"page": "B-01", "block": 0, "item": 1, "text": "改过的节标题"})
        assert res["ok"] is True
        copy_path = Path(srv.STATE.spec)
        data = json.loads(copy_path.read_text(encoding="utf-8"))
        assert data["sheets"][0]["blocks"][0]["items"][1]["text"] == "改过的节标题"
        assert source.read_bytes() == source_bytes
        assert isinstance(res["warnings"], list)
        assert "/api/spec/text" in srv.ROUTES

        res = srv.act_edit_block_text({"page": "B-01", "block": 3, "text": "新的图注"})
        assert res["ok"] is True
        data = json.loads(copy_path.read_text(encoding="utf-8"))
        assert data["sheets"][0]["blocks"][3]["caption"] == "新的图注"

        ch1 = Path(ROOT) / "inputs" / "页规格" / "spec-ch1.json"
        ch1_bytes = ch1.read_bytes()
        ch1_data = json.loads(ch1.read_text(encoding="utf-8"))
        sheet = next(sh for sh in ch1_data["sheets"]
                     if any(b.get("role") == "conclusion" for b in sh["blocks"]))
        bi = next(i for i, b in enumerate(sheet["blocks"]) if b.get("role") == "conclusion")
        srv.STATE = replace(old_state, spec=str(ch1), workdir=str(workdir / "ch1"))
        res = srv.act_edit_block_text(
            {"page": sheet["id"], "block": bi, "text": "改过的结论"})
        assert res["ok"] is True
        edited = json.loads(Path(srv.STATE.spec).read_text(encoding="utf-8"))
        assert edited["sheets"][0]["blocks"][bi]["text"] == "改过的结论"
        assert ch1.read_bytes() == ch1_bytes
    finally:
        srv.STATE = old_state


def test_edit_block_text_rejects_bad_arguments(workdir):
    srv = _load_server("aal_ui_server_text_edit_bad")
    old_state = srv.STATE
    srv.STATE = replace(old_state, workdir=str(workdir))
    try:
        with pytest.raises(ValueError):
            srv.act_edit_block_text({"page": "B-01", "block": 0, "text": "缺 item"})
        with pytest.raises(ValueError):
            srv.act_edit_block_text({"page": "B-01", "block": 0, "item": 99, "text": "越界"})
        with pytest.raises(ValueError):
            srv.act_edit_block_text({"page": "B-01", "block": 0, "item": 1, "text": 123})
        with pytest.raises(ValueError):
            srv.act_edit_block_text({"page": "没有这页", "block": 0, "item": 1, "text": "无页"})
        with pytest.raises(ValueError):
            srv.act_edit_block_text(
                {"page": "B-01", "block": 3, "item": 0, "text": "图框没有 items"})
        assert not (workdir / "spec-编辑后.json").exists()
    finally:
        srv.STATE = old_state


def test_reset_spec_restores_project_original(workdir):
    srv = _load_server("aal_ui_server_spec_reset")
    old_state = srv.STATE
    source = Path(old_state.spec)
    source_bytes = source.read_bytes()
    original = json.loads(source.read_text(encoding="utf-8"))
    srv.STATE = replace(old_state, workdir=str(workdir))
    try:
        srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
        edited = json.loads(Path(srv.STATE.spec).read_text(encoding="utf-8"))
        assert edited["sheets"][0]["blocks"][0]["span"] == 5

        res = srv.act_reset_spec({})
        assert res["ok"] is True
        assert Path(srv.STATE.spec) == workdir / "spec-编辑后.json"
        restored = json.loads(Path(srv.STATE.spec).read_text(encoding="utf-8"))
        assert restored == original
        assert source.read_bytes() == source_bytes
        assert "/api/spec/reset" in srv.ROUTES
    finally:
        srv.STATE = old_state


def test_spec_diff_reports_changes_and_reset_clears(workdir):
    srv = _load_server("aal_ui_server_spec_diff")
    old_state = srv.STATE
    srv.STATE = replace(old_state, workdir=str(workdir))
    try:
        same = srv.act_spec_diff({})
        assert same["same"] is True
        assert same["added"] == 0 and same["removed"] == 0

        srv.act_edit_block({"page": "B-01", "block": 0, "span": 5})
        diff = srv.act_spec_diff({})
        assert diff["same"] is False
        assert diff["added"] > 0 and diff["removed"] > 0
        assert "span" in diff["diff"]
        assert "/api/spec/diff" in srv.ROUTES

        srv.act_reset_spec({})
        same_again = srv.act_spec_diff({})
        assert same_again["same"] is True
        assert same_again["diff"] == ""
    finally:
        srv.STATE = old_state
