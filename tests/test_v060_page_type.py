# -*- coding: utf-8 -*-
"""换页型：sheet 声明 page_type，可在 A（三段式）与 B（图文分栏）间切换。"""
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
    p = Path(ROOT) / "outputs" / "_测试临时" / ("ptype-" + uuid.uuid4().hex[:10])
    p.mkdir(parents=True)
    try:
        yield p
    finally:
        shutil.rmtree(p, ignore_errors=True)


def _spec_a():
    """页型 A：band＋三栏 panel＋conclusion。"""
    return {
        "meta": {"项目": "换页型测试", "版本": "spec-pt"},
        "sheets": [{
            "id": "P1", "section": "2.1", "title": "结构选型条件", "page_type": "A",
            "blocks": [
                {"role": "band", "col": 0, "row": 0, "span": 12,
                 "items": [{"role": "title", "text": "结构选型条件"}]},
                {"role": "panel", "col": 0, "row": 1, "span": 4, "rows": 2,
                 "items": [{"role": "subtitle", "text": "甲栏"},
                           {"role": "body", "text": "甲栏正文"}]},
                {"role": "panel", "col": 4, "row": 1, "span": 4, "rows": 2,
                 "items": [{"role": "subtitle", "text": "乙栏"},
                           {"role": "body", "text": "乙栏正文"}]},
                {"role": "panel", "col": 8, "row": 1, "span": 4, "rows": 2,
                 "items": [{"role": "subtitle", "text": "丙栏"},
                           {"role": "body", "text": "丙栏正文"}]},
                {"role": "conclusion", "col": 0, "row": 3, "span": 12,
                 "text": "原结论"},
            ],
        }],
    }


def _server(workdir, spec):
    mod = _load_server("srv_ptype_" + uuid.uuid4().hex[:8])
    spec_path = workdir / "spec.json"
    spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    mod.STATE = ProjectContext(
        name="换页型测试", spec=str(spec_path), outline=OUTLINE_JSON,
        tokens=os.path.join(ROOT, "inputs", "令牌", "tokens.json"),
        workdir=str(workdir), notes="", manifest="", workspace_root=ROOT)
    return mod, spec_path


def test_validate_accepts_page_type_field():
    spec = _spec_a()
    pagespec.validate(spec)


def test_validate_rejects_unknown_page_type():
    spec = _spec_a()
    spec["sheets"][0]["page_type"] = "Z"
    with pytest.raises(pagespec.SpecError):
        pagespec.validate(spec)


def test_switch_a_to_b_keeps_text(workdir):
    mod, _ = _server(workdir, _spec_a())
    res = mod.act_page_type({"page": "P1", "page_type": "B"})
    assert res["ok"] is True
    new = json.loads((workdir / "spec-编辑后.json").read_text(encoding="utf-8"))
    sh = new["sheets"][0]
    assert sh["page_type"] == "B"
    roles = [b["role"] for b in sh["blocks"]]
    assert "figure" in roles, "页型 B 须含图框"
    text = json.dumps(sh, ensure_ascii=False)
    for want in ("甲栏正文", "乙栏正文", "丙栏正文", "原结论"):
        assert want in text, "换页型丢了文字：%s" % want
    pagespec.validate(new)


def test_switch_b_to_a_keeps_text(workdir):
    spec = _spec_a()
    spec["sheets"][0]["page_type"] = "B"
    spec["sheets"][0]["blocks"] = [
        {"role": "band", "col": 0, "row": 0, "span": 6, "rows": 2,
         "items": [{"role": "title", "text": "结构选型条件"}]},
        {"role": "panel", "col": 0, "row": 2, "span": 6, "rows": 1,
         "items": [{"role": "body", "text": "左栏正文"}]},
        {"role": "figure", "col": 6, "span": 6, "vband": "main",
         "caption": "示意图"},
    ]
    mod, _ = _server(workdir, spec)
    res = mod.act_page_type({"page": "P1", "page_type": "A"})
    assert res["ok"] is True
    new = json.loads((workdir / "spec-编辑后.json").read_text(encoding="utf-8"))
    sh = new["sheets"][0]
    assert sh["page_type"] == "A"
    roles = [b["role"] for b in sh["blocks"]]
    assert "conclusion" in roles, "页型 A 须含结论条"
    assert "figure" not in roles, "页型 A 不应保留图框"
    assert "左栏正文" in json.dumps(sh, ensure_ascii=False)
    assert "示意图" in json.dumps(sh, ensure_ascii=False), "图注文字应转入正文"
    pagespec.validate(new)


def test_switch_to_same_type_is_noop(workdir):
    mod, _ = _server(workdir, _spec_a())
    res = mod.act_page_type({"page": "P1", "page_type": "A"})
    assert res["ok"] is True
    assert res.get("changed") is False


def test_detect_page_type_by_structure():
    """旧规格未声明 page_type 时按块结构推断，避免把 B 页误判成 A。"""
    mod = _load_server("srv_detect_" + uuid.uuid4().hex[:8])
    assert mod.detect_page_type({"blocks": [{"role": "figure"}]}) == "B"
    assert mod.detect_page_type({"blocks": [{"role": "band"}]}) == "A"
    assert mod.detect_page_type({"page_type": "A",
                                 "blocks": [{"role": "figure"}]}) == "A"


def test_undeclared_b_page_switches_to_a(workdir):
    """未声明 page_type 但含图框的页，换型时应识别为 B 并真的转换。"""
    spec = _spec_a()
    spec["sheets"][0].pop("page_type", None)
    spec["sheets"][0]["blocks"] = [
        {"role": "band", "col": 0, "row": 0, "span": 6, "rows": 2,
         "items": [{"role": "title", "text": "结构选型条件"}]},
        {"role": "panel", "col": 0, "row": 2, "span": 6, "rows": 1,
         "items": [{"role": "body", "text": "左栏正文"}]},
        {"role": "figure", "col": 6, "span": 6, "vband": "main",
         "caption": "示意图"},
    ]
    mod, _ = _server(workdir, spec)
    res = mod.act_page_type({"page": "P1", "page_type": "A"})
    assert res["changed"] is True, "含图框的页应识别为 B 并转换"
    new = json.loads((workdir / "spec-编辑后.json").read_text(encoding="utf-8"))
    assert new["sheets"][0]["page_type"] == "A"
    assert "conclusion" in [b["role"] for b in new["sheets"][0]["blocks"]]


def test_switch_rejects_unknown_type(workdir):
    mod, _ = _server(workdir, _spec_a())
    with pytest.raises(ValueError):
        mod.act_page_type({"page": "P1", "page_type": "Z"})


def test_switch_rejects_missing_page(workdir):
    mod, _ = _server(workdir, _spec_a())
    with pytest.raises(ValueError):
        mod.act_page_type({"page": "NOPE", "page_type": "B"})


def _load_server(modname):
    p = os.path.join(ROOT, "src", "aal_ui", "server.py")
    spec = importlib.util.spec_from_file_location(modname, p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
