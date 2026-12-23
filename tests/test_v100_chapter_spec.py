# -*- coding: utf-8 -*-
"""v1.0.0 子项3：第一章页规格（1206 原文编排、不置图）。

判据：
  - 20 张 sheet 对应 1206 第一章 20 页（seq 5–24），节序 1.1…1.8；
  - pagespec.validate 通过、resolve 无任何告警（含溢出、空行、字数上限）；
  - 每页文字与 1206 解析原文逐字覆盖（仅去掉同页完全重复块与空白）；
  - 不置图：没有任何 figure 块；页型均为 A。
"""
import collections
import importlib.util
import json
import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from aal import docdoc, outline, pagespec, theme  # noqa: E402

SPEC = os.path.join(ROOT, "inputs", "页规格", "spec-ch1-1206.json")
OUTLINE = os.path.join(ROOT, "inputs", "页规格", "outline-ch1-1206.json")
CONTENT = os.path.join(ROOT, "outputs", "_v100验收", "整本解析", "content.json")
SCRIPT = os.path.join(ROOT, "scripts", "生成整本章规格.py")


def _load_gen():
    spec = importlib.util.spec_from_file_location("gen_c1_spec", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _nows(t):
    return re.sub(r"\s+", "", t)


def test_real_spec_structure_and_section_order():
    spec = pagespec.load(SPEC)
    sheets = spec["sheets"]
    assert len(sheets) == 20
    assert [s["section"] for s in sheets] == (
        ["1.1"] * 6 + ["1.2"] * 3 + ["1.3"] + ["1.4"] * 2 + ["1.5"] * 2
        + ["1.6"] * 3 + ["1.7"] * 2 + ["1.8"])
    assert [s["source_seq"] for s in sheets] == list(range(5, 25))
    assert [s["id"] for s in sheets] == ["A-%02d" % i for i in range(1, 21)]
    assert all(s.get("page_type") == "A" for s in sheets)
    for sh in sheets:
        assert sh["blocks"][0]["role"] == "band"
        band = sh["blocks"][0]
        assert band["items"][0]["text"] == sh["section"]
        assert band["items"][1]["text"] == sh["title"]


def test_real_spec_has_no_figures():
    """暂不处理素材：没有任何 figure 块。"""
    spec = pagespec.load(SPEC)
    for sh in spec["sheets"]:
        for b in sh["blocks"]:
            assert b.get("role") != "figure", sh["id"]
            for it in b.get("items", []):
                assert it.get("role") != "figure", sh["id"]


def test_real_spec_resolve_has_no_warnings():
    tk = theme.Tokens.load()
    spec = pagespec.load(SPEC)
    resolved = pagespec.resolve(spec, tk)
    assert len(resolved) == 20
    warns = [(pg["id"], w) for pg in resolved for w in pg["warn"]]
    assert warns == [], warns
    for pg in resolved:
        roles = [b["role"] for b in pg["blocks"]]
        assert roles[0] == "band"
        assert roles.count("panel") <= 4


def test_real_outline_from_1206():
    data = json.load(open(OUTLINE, encoding="utf-8"))
    assert outline.validate(data) is True
    assert len(data["chapters"]) == 1
    ch = data["chapters"][0]
    assert ch["no"] == 1 and ch["name"] == "前期分析"
    assert [(s["no"], s["name"]) for s in ch["sections"]] == [
        ("1.1", "项目概况"), ("1.2", "行业趋势"), ("1.3", "产业基础"),
        ("1.4", "政策与规划"), ("1.5", "中试引进方向"), ("1.6", "功能定位"),
        ("1.7", "建设可行性与意义"), ("1.8", "建设运营机制")]


def test_doc_level_build_and_audit():
    """第一章规格 ＋ 1206 章大纲 → 目录 1＋章隔页 1＋正文 20＝22 页，一致性自检通过。"""
    tk = theme.Tokens.load()
    spec = pagespec.load(SPEC)
    outl = outline.load(OUTLINE)
    built = docdoc.build(spec, outl, with_page_numbers=True, tokens=tk)
    kinds = collections.Counter(p["page_type"] for p in built["pages"])
    assert kinds == {"toc": 1, "chapter_page": 1, "content": 20}
    assert len(built["pages"]) == 22
    check = docdoc.audit(built, outl)
    assert check["ok"] is True, check["fail"]


def test_real_spec_text_covers_source_exactly():
    """逐页字符多重集与去重后的 1206 原文一致：不丢字、不加字。"""
    if not os.path.exists(CONTENT):
        pytest.skip("缺 outputs\\_v100验收\\整本解析\\content.json（解析产物不入库）")
    spec = pagespec.load(SPEC)
    content = json.load(open(CONTENT, encoding="utf-8"))
    ch1 = [s for s in content["sections"] if s.get("chapter") == "第一章前期分析"]
    src = {p["seq"]: p for s in ch1 for p in s["pages"]}
    for sh in spec["sheets"]:
        p = src[sh["source_seq"]]
        seen, src_chars = set(), []
        for b in p["blocks"]:
            t = _nows("\n".join(x["text"] for x in b["paragraphs"]))
            if t in seen:
                continue
            seen.add(t)
            src_chars.append(t)
        out = []
        for b in sh["blocks"]:
            if b["role"] == "band":
                out += [it["text"] for it in b["items"] if it["role"] not in ("mark", "title")]
            elif b["role"] == "panel":
                out += [it["text"] for it in b["items"]]
            elif b["role"] == "conclusion":
                out.append(b["text"])
        assert collections.Counter("".join(src_chars)) == collections.Counter(
            "".join(_nows(x) for x in out)), sh["id"]


def test_chunk_text_keeps_all_characters():
    g = _load_gen()
    text = "甲乙丙丁戊己庚辛壬癸" * 30
    chunks = g.chunk_text(text)
    assert all(len(c) <= g.CHUNK_MAX for c in chunks)
    assert "".join(chunks) == text


def test_build_spec_from_synthetic_content():
    """用最小合成样料验证生成器：页数、去重、结论、校验与零告警。"""
    g = _load_gen()
    sentence = "这一段是叙述内容，包含一些足够长的文字，让它成为正文块而不是小标签，共三十字以上。"
    content = {"sections": [{
        "chapter": "第一章前期分析", "section_no": "1.1", "section_name": "测试节",
        "pages": [{"seq": 101, "page_name": "001", "blocks": [
            {"paragraphs": [{"text": "测试标题\n\t这是正文第一句。这是正文第二句，内容足够长一些。",
                             "size": 24, "bold": True}]},
            {"paragraphs": [{"text": "另一小标", "size": 18, "bold": True}]},
            {"paragraphs": [{"text": sentence, "size": 14, "bold": False}]},
            {"paragraphs": [{"text": sentence, "size": 14, "bold": False}]},
        ]}]}]}
    spec, stats, ch_name = g.build_spec(content, "第一章前期分析")
    assert ch_name == "前期分析"
    assert len(spec["sheets"]) == 1
    assert stats[0]["dedup"] == 1
    pagespec.validate(spec, theme.Tokens.load())
    resolved = pagespec.resolve(spec, theme.Tokens.load())
    assert resolved[0]["warn"] == []
    sh = spec["sheets"][0]
    assert sh["id"] == "A-01" and sh["source_seq"] == 101
    assert any(b["role"] == "conclusion" for b in sh["blocks"])
    texts = [it["text"] for b in sh["blocks"] for it in b.get("items", [])]
    assert "测试标题" in texts
