# -*- coding: utf-8 -*-
"""跨节页序重排：页可移入相邻节，section 随之更新，文档页序保持一致。"""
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

from aal import docdoc, pagespec, theme  # noqa: E402
from aal.project import ProjectContext  # noqa: E402

OUTLINE_JSON = os.path.join(ROOT, "inputs", "样本_滨海新区中试基地", "00_目录大纲.json")


@pytest.fixture(scope="module", autouse=True)
def load_theme():
    theme.load_tokens()


@pytest.fixture
def workdir():
    p = Path(ROOT) / "outputs" / "_测试临时" / ("xsec-" + uuid.uuid4().hex[:10])
    p.mkdir(parents=True)
    try:
        yield p
    finally:
        shutil.rmtree(p, ignore_errors=True)


def _spec():
    """三页两节：S1／S2 在 2.1，S3 在 2.2，便于跨节移动。"""
    return {
        "meta": {"项目": "跨节测试", "版本": "spec-x"},
        "sheets": [
            {"id": "S1", "section": "2.1", "title": "第一节甲", "blocks": [
                {"role": "band", "col": 0, "row": 0, "span": 12,
                 "items": [{"role": "title", "text": "甲"}]},
            ]},
            {"id": "S2", "section": "2.1", "title": "第一节乙", "blocks": [
                {"role": "band", "col": 0, "row": 0, "span": 12,
                 "items": [{"role": "title", "text": "乙"}]},
            ]},
            {"id": "S3", "section": "2.2", "title": "第二节丙", "blocks": [
                {"role": "band", "col": 0, "row": 0, "span": 12,
                 "items": [{"role": "title", "text": "丙"}]},
            ]},
        ],
    }


def _server(workdir, spec):
    mod = _load_server("srv_xsec_" + uuid.uuid4().hex[:8])
    spec_path = workdir / "spec.json"
    spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    mod.STATE = ProjectContext(
        name="跨节测试", spec=str(spec_path), outline=OUTLINE_JSON,
        tokens=os.path.join(ROOT, "inputs", "令牌", "tokens.json"),
        workdir=str(workdir), notes="", manifest="",
        workspace_root=ROOT)
    return mod, spec_path


def test_move_page_into_previous_section(workdir):
    """S3 在 2.2，上移跨入 2.1 后 section 应改为 2.1。"""
    mod, spec_path = _server(workdir, _spec())
    res = mod.act_page_edit({"action": "move", "page": "S3", "direction": "up",
                             "allow_section": True})
    assert res["ok"] is True
    new = json.loads((workdir / "spec-编辑后.json").read_text(encoding="utf-8"))
    s3 = next(sh for sh in new["sheets"] if sh["id"] == "S3")
    assert s3["section"] == "2.1", "跨节上移后节号应改为目标节"
    ids = [sh["id"] for sh in new["sheets"]]
    assert ids == ["S1", "S2", "S3"], "跨节上移应成为目标节末页，实际 %s" % ids


def test_move_page_into_next_section(workdir):
    """S2 在 2.1 末页，下移跨入 2.2 后 section 应改为 2.2。"""
    mod, _ = _server(workdir, _spec())
    res = mod.act_page_edit({"action": "move", "page": "S2", "direction": "down",
                             "allow_section": True})
    assert res["ok"] is True
    new = json.loads((workdir / "spec-编辑后.json").read_text(encoding="utf-8"))
    s2 = next(sh for sh in new["sheets"] if sh["id"] == "S2")
    assert s2["section"] == "2.2"
    ids = [sh["id"] for sh in new["sheets"]]
    assert ids == ["S1", "S2", "S3"], "跨节下移应成为目标节首页，实际 %s" % ids


def test_cross_section_move_updates_title_from_outline(workdir):
    """跨节后 title 应跟随目标节的节名，否则角标与页论题会不一致。"""
    mod, _ = _server(workdir, _spec())
    mod.act_page_edit({"action": "move", "page": "S3", "direction": "up",
                       "allow_section": True})
    new = json.loads((workdir / "spec-编辑后.json").read_text(encoding="utf-8"))
    s3 = next(sh for sh in new["sheets"] if sh["id"] == "S3")
    outline = docdoc.parse_outline(OUTLINE_JSON)
    names = {s["no"]: s["name"] for ch in outline["chapters"] for s in ch["sections"]}
    assert s3["title"] == names["2.1"], "title 未跟随目标节名"


def test_same_section_move_still_works(workdir):
    mod, _ = _server(workdir, _spec())
    res = mod.act_page_edit({"action": "move", "page": "S2", "direction": "up"})
    assert res["ok"] is True
    new = json.loads((workdir / "spec-编辑后.json").read_text(encoding="utf-8"))
    assert [sh["id"] for sh in new["sheets"]][:2] == ["S2", "S1"]


def test_move_without_allow_section_stays_inside_section(workdir):
    """未显式允许跨节时，行为保持 v0.4.0：到节边界即报错。"""
    mod, _ = _server(workdir, _spec())
    with pytest.raises(ValueError):
        mod.act_page_edit({"action": "move", "page": "S3", "direction": "up"})


def test_cross_section_move_at_document_edge_is_rejected(workdir):
    mod, _ = _server(workdir, _spec())
    with pytest.raises(ValueError):
        mod.act_page_edit({"action": "move", "page": "S1", "direction": "up",
                           "allow_section": True})


def test_document_order_follows_section_after_cross_move(workdir):
    """跨节移动后，按大纲构建的文档页序应把 S3 排到 2.1 节内。"""
    mod, _ = _server(workdir, _spec())
    mod.act_page_edit({"action": "move", "page": "S3", "direction": "up",
                       "allow_section": True})
    new = json.loads((workdir / "spec-编辑后.json").read_text(encoding="utf-8"))
    pagespec.validate(new)
    outline = docdoc.parse_outline(OUTLINE_JSON)
    built = docdoc.build(new, outline)
    ids = [p["id"] for p in built["pages"] if p.get("page_type") == "content"]
    assert ids == ["S1", "S2", "S3"], "文档页序未按新节归属落位，实际 %s" % ids


def _load_server(modname):
    p = os.path.join(ROOT, "src", "aal_ui", "server.py")
    spec = importlib.util.spec_from_file_location(modname, p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
