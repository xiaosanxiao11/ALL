# -*- coding: utf-8 -*-
"""干预清单结构化：用 section_id／page_id 引用，格式错误与冲突显式报错。"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from aal import docdoc, pagespec, theme  # noqa: E402

SPEC_M1 = os.path.join(ROOT, "inputs", "页规格", "spec-m1.json")
OUTLINE_JSON = os.path.join(ROOT, "inputs", "样本_滨海新区中试基地", "00_目录大纲.json")
OUTLINE_MD = os.path.join(ROOT, "inputs", "样本_滨海新区中试基地", "00_目录大纲.md")


@pytest.fixture(scope="module", autouse=True)
def load_theme():
    theme.load_tokens()


@pytest.fixture
def workdir():
    p = Path(ROOT) / "outputs" / "_测试临时" / ("ivj-" + uuid.uuid4().hex[:10])
    p.mkdir(parents=True)
    try:
        yield p
    finally:
        shutil.rmtree(p, ignore_errors=True)


def _mod():
    return _load("干预写回.py", "aal_ivj_" + uuid.uuid4().hex[:8])


def _outline():
    return docdoc.parse_outline(OUTLINE_JSON)


def test_resolve_section_id_to_number():
    mod = _mod()
    got = mod.resolve_section(_outline(), {"section_id": "sec-1.2"})
    assert got == "1.2"


def test_resolve_section_accepts_plain_number():
    """旧写法（只给 from）继续可用。"""
    mod = _mod()
    assert mod.resolve_section(_outline(), {"from": "1.2"}) == "1.2"


def test_resolve_section_rejects_unknown_id():
    mod = _mod()
    with pytest.raises(mod.InterventionError):
        mod.resolve_section(_outline(), {"section_id": "sec-9.99"})


def test_resolve_section_rejects_conflict():
    """section_id 与 from 指向不同节时拒绝，避免歧义。"""
    mod = _mod()
    with pytest.raises(mod.InterventionError):
        mod.resolve_section(_outline(), {"section_id": "sec-1.3", "from": "1.2"})


def test_resolve_section_requires_one_reference():
    mod = _mod()
    with pytest.raises(mod.InterventionError):
        mod.resolve_section(_outline(), {})


def test_rename_section_by_id_changes_outline(workdir):
    mod = _mod()
    text = Path(OUTLINE_MD).read_text(encoding="utf-8")
    item = {"layer": "目录", "action": "rename_section",
            "section_id": "sec-1.2", "to": "行业趋势与格局"}
    out = mod.apply_outline(text, item, _outline())
    assert "1.2\u3000行业趋势与格局" in out
    assert "1.2\u3000行业趋势\n" not in out


def test_move_section_by_id(workdir):
    mod = _mod()
    text = Path(OUTLINE_MD).read_text(encoding="utf-8")
    item = {"layer": "目录", "action": "move_section",
            "section_id": "sec-1.3", "before_section_id": "sec-1.1"}
    out = mod.apply_outline(text, item, _outline())
    lines = [ln for ln in out.split("\n") if ln.strip().startswith("1.")]
    nos = [ln.strip().split("\u3000")[0] for ln in lines]
    assert nos.index("1.3") < nos.index("1.1"), nos


def test_page_reference_accepts_page_id():
    mod = _mod()
    spec = pagespec.load(SPEC_M1)
    assert mod.sheet_index(spec, {"page_id": "A-01"}) == 0


def test_page_reference_rejects_conflict():
    mod = _mod()
    spec = pagespec.load(SPEC_M1)
    with pytest.raises(mod.InterventionError):
        mod.sheet_index(spec, {"page_id": "A-01", "page": "A-02"})


def test_validate_rejects_unknown_layer():
    mod = _mod()
    with pytest.raises(mod.InterventionError):
        mod.validate_notes([{"layer": "未知", "action": "x"}])


def test_validate_rejects_missing_action():
    mod = _mod()
    with pytest.raises(mod.InterventionError):
        mod.validate_notes([{"layer": "目录"}])


def test_validate_rejects_non_array():
    mod = _mod()
    with pytest.raises(mod.InterventionError):
        mod.validate_notes({"layer": "目录", "action": "rename_chapter"})


def test_structured_notes_run_end_to_end(workdir):
    """结构化清单跑通：目录改名＋页计划重排＋块替换，输出与旧写法等价。"""
    out = workdir / "out"
    notes = [
        {"layer": "目录", "action": "rename_section",
         "section_id": "sec-1.2", "to": "行业趋势与格局"},
        {"layer": "页计划", "action": "reorder",
         "page_id": "A-02", "before_page_id": "A-01"},
        {"layer": "块", "action": "replace", "page_id": "A-01",
         "block": 2, "item": 1, "old": "重点培育 352 家",
         "new": "重点培育平台 352 家"},
    ]
    notes_path = workdir / "notes.json"
    notes_path.write_text(json.dumps(notes, ensure_ascii=False, indent=2), encoding="utf-8")
    r = subprocess.run(
        [sys.executable, "-X", "utf8", os.path.join(ROOT, "scripts", "干预写回.py"),
         SPEC_M1, OUTLINE_MD, str(notes_path), str(out)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    assert r.returncode == 0, r.stdout + r.stderr
    spec = json.loads((out / "spec-干预.json").read_text(encoding="utf-8"))
    ids = [sh["id"] for sh in spec["sheets"]]
    assert ids.index("A-02") < ids.index("A-01"), ids
    text = json.dumps(spec, ensure_ascii=False)
    assert "重点培育平台 352 家" in text
    md = (out / "目录大纲-干预.md").read_text(encoding="utf-8")
    assert "行业趋势与格局" in md


def _load(name, modname):
    p = os.path.join(ROOT, "scripts", name)
    spec = importlib.util.spec_from_file_location(modname, p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
