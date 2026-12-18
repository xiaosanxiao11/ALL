# -*- coding: utf-8 -*-
"""可视化大纲编辑：列树、改章名／节名、移序，写副本且原文件不动。"""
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

from aal import theme  # noqa: E402
from aal.project import ProjectContext  # noqa: E402

OUTLINE_JSON = os.path.join(ROOT, "inputs", "样本_滨海新区中试基地", "00_目录大纲.json")
SPEC_M1 = os.path.join(ROOT, "inputs", "页规格", "spec-m1.json")


@pytest.fixture(scope="module", autouse=True)
def load_theme():
    theme.load_tokens()


@pytest.fixture
def workdir():
    p = Path(ROOT) / "outputs" / "_测试临时" / ("ol-" + uuid.uuid4().hex[:10])
    p.mkdir(parents=True)
    try:
        yield p
    finally:
        shutil.rmtree(p, ignore_errors=True)


def _server(workdir):
    mod = _load_server("srv_ol_" + uuid.uuid4().hex[:8])
    mod.STATE = ProjectContext(
        name="大纲编辑测试", spec=SPEC_M1, outline=OUTLINE_JSON,
        tokens=os.path.join(ROOT, "inputs", "令牌", "tokens.json"),
        workdir=str(workdir), notes="", manifest="", workspace_root=ROOT)
    return mod


def _orig_outline():
    return json.loads(Path(OUTLINE_JSON).read_text(encoding="utf-8"))


def test_get_outline_tree(workdir):
    mod = _server(workdir)
    res = mod.get_outline()
    assert res["ok"] is True
    assert res["revision"] == _orig_outline()["revision"]
    chs = res["chapters"]
    assert len(chs) == len(_orig_outline()["chapters"])
    assert chs[0]["id"] == "ch-01"
    assert chs[0]["sections"][0]["id"] == "sec-1.1"
    assert chs[0]["sections"][0]["name"] == "项目概况"


def test_rename_chapter_writes_copy(workdir):
    mod = _server(workdir)
    res = mod.act_outline({"action": "rename_chapter", "chapter_id": "ch-01",
                           "name": "总体认识与建设定位（新）"})
    assert res["ok"] is True
    got = json.loads((workdir / "outline-编辑后.json").read_text(encoding="utf-8"))
    assert got["chapters"][0]["name"] == "总体认识与建设定位（新）"
    assert got["revision"] == _orig_outline()["revision"] + 1
    # 原输入件不得被改
    assert _orig_outline()["chapters"][0]["name"] == "总体认识与建设定位"


def test_rename_section_writes_copy(workdir):
    mod = _server(workdir)
    mod.act_outline({"action": "rename_section", "section_id": "sec-1.2",
                     "name": "行业趋势与格局"})
    got = json.loads((workdir / "outline-编辑后.json").read_text(encoding="utf-8"))
    sec = got["chapters"][0]["sections"][1]
    assert sec["name"] == "行业趋势与格局"
    assert sec["id"] == "sec-1.2", "改名不得改 id"


def test_move_chapter_changes_order(workdir):
    mod = _server(workdir)
    mod.act_outline({"action": "move_chapter", "chapter_id": "ch-02", "to_index": 0})
    got = json.loads((workdir / "outline-编辑后.json").read_text(encoding="utf-8"))
    assert got["chapters"][0]["id"] == "ch-02"
    assert got["chapters"][1]["id"] == "ch-01"


def test_move_section_changes_order(workdir):
    mod = _server(workdir)
    mod.act_outline({"action": "move_section", "section_id": "sec-1.3", "to_index": 0})
    got = json.loads((workdir / "outline-编辑后.json").read_text(encoding="utf-8"))
    secs = [s["id"] for s in got["chapters"][0]["sections"]]
    assert secs[0] == "sec-1.3", secs
    assert secs[1] == "sec-1.1"


def test_edits_accumulate(workdir):
    """连续编辑应基于上一次结果，不丢前一次改动。"""
    mod = _server(workdir)
    mod.act_outline({"action": "rename_chapter", "chapter_id": "ch-01", "name": "甲"})
    mod.act_outline({"action": "rename_section", "section_id": "sec-1.2", "name": "乙"})
    got = json.loads((workdir / "outline-编辑后.json").read_text(encoding="utf-8"))
    assert got["chapters"][0]["name"] == "甲"
    assert got["chapters"][0]["sections"][1]["name"] == "乙"
    assert got["revision"] == _orig_outline()["revision"] + 2


def test_rejects_unknown_chapter(workdir):
    mod = _server(workdir)
    with pytest.raises(ValueError):
        mod.act_outline({"action": "rename_chapter", "chapter_id": "ch-99", "name": "x"})


def test_rejects_unknown_section(workdir):
    mod = _server(workdir)
    with pytest.raises(ValueError):
        mod.act_outline({"action": "rename_section", "section_id": "sec-9.9", "name": "x"})


def test_rejects_empty_name(workdir):
    mod = _server(workdir)
    with pytest.raises(ValueError):
        mod.act_outline({"action": "rename_chapter", "chapter_id": "ch-01", "name": "   "})


def test_rejects_index_out_of_range(workdir):
    mod = _server(workdir)
    with pytest.raises(ValueError):
        mod.act_outline({"action": "move_chapter", "chapter_id": "ch-01", "to_index": 99})


def test_rejects_unknown_action(workdir):
    mod = _server(workdir)
    with pytest.raises(ValueError):
        mod.act_outline({"action": "delete_chapter", "chapter_id": "ch-01"})


def test_markdown_outline_also_editable(workdir):
    """md 大纲：读入后编辑，写出仍为 md，且改名生效。"""
    md_src = os.path.join(ROOT, "inputs", "样本_滨海新区中试基地", "00_目录大纲.md")
    mod = _load_server("srv_ol_md_" + uuid.uuid4().hex[:8])
    mod.STATE = ProjectContext(
        name="md大纲", spec=SPEC_M1, outline=md_src,
        tokens=os.path.join(ROOT, "inputs", "令牌", "tokens.json"),
        workdir=str(workdir), notes="", manifest="", workspace_root=ROOT)
    mod.act_outline({"action": "rename_section", "section_id": "sec-1.2",
                     "name": "行业趋势与格局"})
    out = workdir / "outline-编辑后.md"
    assert out.exists(), "md 大纲应写回 md"
    text = out.read_text(encoding="utf-8")
    assert "行业趋势与格局" in text


def test_reset_outline_restores_original(workdir):
    mod = _server(workdir)
    mod.act_outline({"action": "rename_chapter", "chapter_id": "ch-01", "name": "改过"})
    res = mod.act_outline({"action": "reset"})
    assert res["ok"] is True
    # reset 删掉编辑副本，回到原件；不再有副本文件
    assert not (workdir / "outline-编辑后.json").exists()
    tree = mod.get_outline()
    assert tree["edited"] is False
    assert tree["chapters"][0]["name"] == _orig_outline()["chapters"][0]["name"]


def _load_server(modname):
    p = os.path.join(ROOT, "src", "aal_ui", "server.py")
    spec = importlib.util.spec_from_file_location(modname, p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
