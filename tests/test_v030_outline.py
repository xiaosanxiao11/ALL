# -*- coding: utf-8 -*-
"""v0.3.0 起步：结构化目录模型、Markdown 适配、双向对账与待排报告。"""
import copy
import importlib.util
import os
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from aal import docdoc, outline, pagespec, project, theme  # noqa: E402

OUTLINE_MD = os.path.join(ROOT, "inputs", "样本_滨海新区中试基地", "00_目录大纲.md")
OUTLINE_JSON = os.path.join(ROOT, "inputs", "样本_滨海新区中试基地", "00_目录大纲.json")
SPEC_CH2_B = os.path.join(ROOT, "inputs", "页规格", "spec-ch2-B.json")


@pytest.fixture(scope="module", autouse=True)
def load_theme():
    theme.load_tokens()


@pytest.fixture
def workdir():
    p = Path(ROOT) / "outputs" / "_测试临时" / ("outline-" + uuid.uuid4().hex[:10])
    p.mkdir(parents=True)
    try:
        yield p
    finally:
        shutil.rmtree(p, ignore_errors=True)


def _run_script(script, *args):
    return subprocess.run(
        [sys.executable, "-X", "utf8", os.path.join(ROOT, "scripts", script)]
        + [str(a) for a in args],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)


def test_outline_from_markdown_has_stable_structure():
    data = outline.from_markdown(OUTLINE_MD)
    assert data["schema_version"] == 1
    assert isinstance(data["revision"], int)
    assert len(data["chapters"]) == 13
    sections = [s for ch in data["chapters"] for s in ch["sections"]]
    assert len(sections) == 66
    assert data["chapters"][0]["id"] == "ch-01"
    assert data["chapters"][0]["sections"][0] == {
        "id": "sec-1.1", "no": "1.1", "name": "项目概况"}
    ids = [data["chapters"][0]["id"]] + [ch["id"] for ch in data["chapters"][1:]]
    ids += [s["id"] for s in sections]
    assert len(ids) == len(set(ids))


def test_outline_markdown_roundtrip():
    data = outline.from_markdown(OUTLINE_MD)
    again = outline.parse_markdown(outline.to_markdown(data))
    assert again == data


@pytest.mark.parametrize("kind", ["dup_section_id", "bad_section_prefix", "dup_chapter_no"])
def test_outline_validate_rejects_bad_structure(kind):
    data = outline.from_markdown(OUTLINE_MD)
    bad = copy.deepcopy(data)
    if kind == "dup_section_id":
        secs = bad["chapters"][0]["sections"]
        secs[1]["id"] = secs[0]["id"]
    elif kind == "bad_section_prefix":
        bad["chapters"][0]["sections"][0]["no"] = "2.1"
    else:
        bad["chapters"][1]["no"] = bad["chapters"][0]["no"]
    with pytest.raises(outline.OutlineError):
        outline.validate(bad)


def test_outline_audit_reports_pending_without_error():
    data = outline.from_markdown(OUTLINE_MD)
    spec = pagespec.load(SPEC_CH2_B)
    res = outline.audit(data, spec)
    assert res["ok"] is True
    assert res["errors"] == []
    assert res["matched"] == ["sec-2.1", "sec-2.2", "sec-2.3"]
    assert len(res["pending_chapters"]) == 12
    assert len(res["pending_sections"]) == 63


def test_outline_audit_reports_unmatched_sheet_and_accepts_section_id():
    data = outline.from_markdown(OUTLINE_MD)
    spec = pagespec.load(SPEC_CH2_B)
    bad = copy.deepcopy(spec)
    bad["sheets"][0]["section"] = "99.1"
    res = outline.audit(data, bad)
    assert res["ok"] is False
    assert any(bad["sheets"][0]["id"] in e for e in res["errors"])
    by_id = copy.deepcopy(spec)
    for sh in by_id["sheets"]:
        sh["section_id"] = "sec-" + sh["section"]
        del sh["section"]
    res2 = outline.audit(data, by_id)
    assert res2["ok"] is True
    assert res2["matched"] == ["sec-2.1", "sec-2.2", "sec-2.3"]


def test_docdoc_parse_outline_uses_structured_parser():
    data = docdoc.parse_outline(OUTLINE_MD)
    assert len(data["chapters"]) == 13
    assert sum(len(c["sections"]) for c in data["chapters"]) == 66
    assert data["chapters"][0]["sections"][0]["name"] == "项目概况"


def test_outline_rename_and_move_increment_revision():
    data = outline.from_markdown(OUTLINE_MD)
    renamed = outline.rename_section(data, "sec-2.1", "任务书解读（改）")
    assert renamed["revision"] == data["revision"] + 1
    assert renamed["chapters"][1]["sections"][0]["id"] == "sec-2.1"
    assert renamed["chapters"][1]["sections"][0]["name"] == "任务书解读（改）"
    assert data["chapters"][1]["sections"][0]["name"] == "任务书解读"
    moved = outline.move_section(renamed, "sec-2.3", 0)
    assert [s["id"] for s in moved["chapters"][1]["sections"][:3]] == [
        "sec-2.3", "sec-2.1", "sec-2.2"]
    assert moved["revision"] == renamed["revision"] + 1
    moved_ch = outline.move_chapter(data, "ch-03", 0)
    assert [c["id"] for c in moved_ch["chapters"][:3]] == ["ch-03", "ch-01", "ch-02"]


def test_docdoc_build_follows_outline_section_order():
    data = outline.from_markdown(OUTLINE_MD)
    spec = pagespec.load(SPEC_CH2_B)
    reordered = outline.move_section(data, "sec-2.3", 0)
    built = docdoc.build(spec, reordered, with_page_numbers=True)
    content = [p for p in built["pages"] if p.get("page_type") == "content"]
    assert [p["id"] for p in content] == ["B-03", "B-01", "B-02"]
    check = docdoc.audit(built, reordered)
    assert check["ok"], check["fail"]
    old_built = docdoc.build(spec, data, with_page_numbers=True)
    bad = docdoc.audit(old_built, reordered)
    assert bad["ok"] is False
    assert any("正文页顺序" in f for f in bad["fail"])


def test_docdoc_build_uses_outline_section_name():
    data = outline.from_markdown(OUTLINE_MD)
    spec = pagespec.load(SPEC_CH2_B)
    renamed = outline.rename_section(data, "sec-2.1", "任务书解读（改）")
    built = docdoc.build(spec, renamed, with_page_numbers=True)
    page = next(p for p in built["pages"] if p.get("id") == "B-01")
    assert page["corner"]["section_name"]["text"] == "任务书解读（改）"
    check = docdoc.audit(built, renamed)
    assert check["ok"], check["fail"]


def test_docdoc_build_accepts_section_id_only_reference():
    data = outline.from_markdown(OUTLINE_MD)
    spec = pagespec.load(SPEC_CH2_B)
    by_id = copy.deepcopy(spec)
    for sh in by_id["sheets"]:
        sh["section_id"] = "sec-" + sh["section"]
        del sh["section"]
    built = docdoc.build(by_id, data, with_page_numbers=True)
    content = [p for p in built["pages"] if p.get("page_type") == "content"]
    assert [p["id"] for p in content] == ["B-01", "B-02", "B-03"]
    assert content[0]["corner"]["section_no"]["text"] == "2.1"
    check = docdoc.audit(built, data)
    assert check["ok"], check["fail"]


def test_outline_save_json_roundtrip(workdir):
    data = outline.rename_section(outline.from_markdown(OUTLINE_MD), "sec-2.1", "持久化测试")
    target = workdir / "outline.json"
    outline.save(data, target)
    assert outline.load(str(target)) == data


def test_outline_edit_cli_convert_rename_move(workdir):
    target = workdir / "outline.json"
    r = _run_script("大纲编辑.py", "convert", OUTLINE_MD, target)
    assert r.returncode == 0, r.stdout + r.stderr
    data = outline.load(str(target))
    assert len(data["chapters"]) == 13
    r = _run_script("大纲编辑.py", "rename-section", target, "sec-2.1", "CLI 改题")
    assert r.returncode == 0, r.stdout + r.stderr
    data = outline.load(str(target))
    assert data["chapters"][1]["sections"][0]["name"] == "CLI 改题"
    assert data["revision"] == 1
    r = _run_script("大纲编辑.py", "move-section", target, "sec-2.3", "0")
    assert r.returncode == 0, r.stdout + r.stderr
    data = outline.load(str(target))
    assert data["chapters"][1]["sections"][0]["id"] == "sec-2.3"
    assert data["revision"] == 2
    r = _run_script("大纲编辑.py", "rename-section", target, "sec-99.99", "不存在")
    assert r.returncode != 0


def test_structured_json_is_canonical_outline():
    assert os.path.isfile(OUTLINE_JSON)
    data = outline.load(OUTLINE_JSON)
    assert data == outline.from_markdown(OUTLINE_MD)
    parsed = docdoc.parse_outline(OUTLINE_JSON)
    assert parsed == data
    assert len(parsed["chapters"]) == 13
    assert sum(len(ch["sections"]) for ch in parsed["chapters"]) == 66


def test_project_context_defaults_to_structured_outline_json(monkeypatch):
    monkeypatch.delenv("AAL_PROJECT", raising=False)
    ctx = project.ProjectContext.load(workspace_root=ROOT)
    assert ctx.outline == OUTLINE_JSON


def test_m4_validator_outline_titles_accepts_json():
    p = os.path.join(ROOT, "scripts", "校验M4.py")
    spec = importlib.util.spec_from_file_location("aal_check_m4_outline_json", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    from_md = mod._parse_outline_titles(OUTLINE_MD)
    from_json = mod._parse_outline_titles(OUTLINE_JSON)
    assert from_json == from_md
    assert from_json["chapter_no"] == "01"
