# -*- coding: utf-8 -*-
"""拆页与并页：按网格行分界把一页拆成两页，把相邻同节两页并回一页。"""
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

from aal import pagespec, theme  # noqa: E402
from aal.project import ProjectContext  # noqa: E402

OUTLINE_JSON = os.path.join(ROOT, "inputs", "样本_滨海新区中试基地", "00_目录大纲.json")


@pytest.fixture(scope="module", autouse=True)
def load_theme():
    theme.load_tokens()


@pytest.fixture
def workdir():
    p = Path(ROOT) / "outputs" / "_测试临时" / ("split-" + uuid.uuid4().hex[:10])
    p.mkdir(parents=True)
    try:
        yield p
    finally:
        shutil.rmtree(p, ignore_errors=True)


def _spec():
    """单页 A 型，四行：band(0)／panel(1-2)／conclusion(3)。"""
    return {
        "meta": {"项目": "拆并页测试", "版本": "spec-sm"},
        "sheets": [{
            "id": "P1", "section": "2.1", "title": "结构选型条件", "page_type": "A",
            "blocks": [
                {"role": "band", "col": 0, "row": 0, "span": 12,
                 "items": [{"role": "title", "text": "结构选型条件"}]},
                {"role": "panel", "col": 0, "row": 1, "span": 4, "rows": 2,
                 "items": [{"role": "subtitle", "text": "甲"},
                           {"role": "body", "text": "甲正文"}]},
                {"role": "panel", "col": 4, "row": 1, "span": 4, "rows": 2,
                 "items": [{"role": "subtitle", "text": "乙"},
                           {"role": "body", "text": "乙正文"}]},
                {"role": "panel", "col": 8, "row": 1, "span": 4, "rows": 2,
                 "items": [{"role": "subtitle", "text": "丙"},
                           {"role": "body", "text": "丙正文"}]},
                {"role": "conclusion", "col": 0, "row": 3, "span": 12,
                 "text": "原结论"},
            ],
        }],
    }


def _server(workdir, spec):
    mod = _load_server("srv_split_" + uuid.uuid4().hex[:8])
    spec_path = workdir / "spec.json"
    spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    mod.STATE = ProjectContext(
        name="拆并页测试", spec=str(spec_path), outline=OUTLINE_JSON,
        tokens=os.path.join(ROOT, "inputs", "令牌", "tokens.json"),
        workdir=str(workdir), notes="", manifest="", workspace_root=ROOT)
    return mod, spec_path


def _all_text(spec):
    return json.dumps(spec, ensure_ascii=False)


def test_split_page_into_two(workdir):
    """在第 3 行前拆开：conclusion 落到新页，其余留在原页。"""
    mod, _ = _server(workdir, _spec())
    res = mod.act_page_split({"page": "P1", "at_row": 3})
    assert res["ok"] is True
    new = json.loads((workdir / "spec-编辑后.json").read_text(encoding="utf-8"))
    assert len(new["sheets"]) == 2, "拆页后应为两页"
    first, second = new["sheets"]
    assert first["id"] == "P1"
    assert second["id"] != "P1"
    assert second["section"] == "2.1", "拆出的页应同节"
    assert "conclusion" not in [b["role"] for b in first["blocks"]]
    assert "conclusion" in [b["role"] for b in second["blocks"]]
    pagespec.validate(new)


def test_split_keeps_all_text(workdir):
    mod, _ = _server(workdir, _spec())
    mod.act_page_split({"page": "P1", "at_row": 3})
    new = json.loads((workdir / "spec-编辑后.json").read_text(encoding="utf-8"))
    text = _all_text(new)
    for want in ("甲正文", "乙正文", "丙正文", "原结论", "结构选型条件"):
        assert want in text, "拆页丢了文字：%s" % want


def test_split_normalizes_rows(workdir):
    """拆到新页的块应从第 0 行重新排，而不是保留原行号。"""
    mod, _ = _server(workdir, _spec())
    mod.act_page_split({"page": "P1", "at_row": 3})
    new = json.loads((workdir / "spec-编辑后.json").read_text(encoding="utf-8"))
    second = new["sheets"][1]
    rows = [b.get("row") for b in second["blocks"] if b.get("row") is not None]
    assert min(rows) == 0, "新页块应从第 0 行开始，实际 %s" % rows


def test_split_rejects_empty_part(workdir):
    """在第 0 行拆会把整页都推走，应拒绝。"""
    mod, _ = _server(workdir, _spec())
    with pytest.raises(ValueError):
        mod.act_page_split({"page": "P1", "at_row": 0})


def test_split_rejects_row_beyond_blocks(workdir):
    mod, _ = _server(workdir, _spec())
    with pytest.raises(ValueError):
        mod.act_page_split({"page": "P1", "at_row": 9})


def test_merge_two_pages_into_one(workdir):
    spec = _spec()
    spec["sheets"].append({
        "id": "P2", "section": "2.1", "title": "结构选型条件", "page_type": "A",
        "blocks": [
            {"role": "band", "col": 0, "row": 0, "span": 12,
             "items": [{"role": "title", "text": "续页标题"}]},
            {"role": "conclusion", "col": 0, "row": 1, "span": 12, "text": "续页结论"},
        ],
    })
    mod, _ = _server(workdir, spec)
    res = mod.act_page_merge({"page": "P1", "with_page": "P2"})
    assert res["ok"] is True
    new = json.loads((workdir / "spec-编辑后.json").read_text(encoding="utf-8"))
    assert len(new["sheets"]) == 1, "并页后应只剩一页"
    text = _all_text(new)
    for want in ("甲正文", "原结论", "续页结论"):
        assert want in text, "并页丢了文字：%s" % want
    pagespec.validate(new)


def test_merge_rejects_different_section(workdir):
    spec = _spec()
    spec["sheets"].append({
        "id": "P2", "section": "2.2", "title": "另一节", "page_type": "A",
        "blocks": [{"role": "band", "col": 0, "row": 0, "span": 12,
                    "items": [{"role": "title", "text": "另一节"}]}],
    })
    mod, _ = _server(workdir, spec)
    with pytest.raises(ValueError):
        mod.act_page_merge({"page": "P1", "with_page": "P2"})


def test_merge_rejects_non_adjacent(workdir):
    spec = _spec()
    for pid, sec in (("P2", "2.1"), ("P3", "2.1")):
        spec["sheets"].append({
            "id": pid, "section": sec, "title": "页", "page_type": "A",
            "blocks": [{"role": "band", "col": 0, "row": 0, "span": 12,
                        "items": [{"role": "title", "text": pid}]}],
        })
    mod, _ = _server(workdir, spec)
    with pytest.raises(ValueError):
        mod.act_page_merge({"page": "P1", "with_page": "P3"})


def _load_server(modname):
    p = os.path.join(ROOT, "src", "aal_ui", "server.py")
    spec = importlib.util.spec_from_file_location(modname, p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
