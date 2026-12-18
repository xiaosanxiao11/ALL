# -*- coding: utf-8 -*-
"""v0.5.0：PDF 字体与链接深查（不需要 InDesign，用合成 PDF 造可失败用例）。"""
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

pdf = pytest.importorskip("pypdf")
from pypdf import PdfWriter  # noqa: E402
from pypdf.generic import (  # noqa: E402
    DecodedStreamObject, DictionaryObject, NameObject, NumberObject)


@pytest.fixture
def workdir():
    p = Path(ROOT) / "outputs" / "_测试临时" / ("pdf-" + uuid.uuid4().hex[:10])
    p.mkdir(parents=True)
    try:
        yield p
    finally:
        shutil.rmtree(p, ignore_errors=True)


def _run(*args):
    return subprocess.run(
        [sys.executable, "-X", "utf8", os.path.join(ROOT, "scripts", "校验PDF.py")]
        + [str(a) for a in args],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)


def _blank_pdf(path, pages=1, w=1190.55, h=841.89, with_font=None):
    """合成 PDF：页面尺寸单位为 pt；默认 420×297 mm。"""
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=w, height=h)
    if with_font:
        font = DictionaryObject()
        font.update({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject(with_font),
        })
        if with_font != "/Helvetica":
            descriptor = DictionaryObject()
            descriptor.update({
                NameObject("/Type"): NameObject("/FontDescriptor"),
                NameObject("/FontName"): NameObject(with_font),
                NameObject("/Flags"): NumberObject(4),
            })
            font[NameObject("/FontDescriptor")] = writer._add_object(descriptor)
        font_ref = writer._add_object(font)
        res = DictionaryObject()
        fonts = DictionaryObject()
        fonts[NameObject("/F1")] = font_ref
        res[NameObject("/Font")] = fonts
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F1 12 Tf 10 10 Td (AAL) Tj ET")
        writer.pages[0][NameObject("/Resources")] = res
        writer.pages[0][NameObject("/Contents")] = writer._add_object(stream)
    with open(path, "wb") as f:
        writer.write(f)
    return path


def test_pdf_check_passes_on_matching_size(workdir):
    p = _blank_pdf(workdir / "ok.pdf", pages=2)
    report = workdir / "报告.md"
    r = _run(p, report, "--pages", "2", "--size", "420x297")
    assert r.returncode == 0, r.stdout + r.stderr
    text = report.read_text(encoding="utf-8")
    assert "ERR 0 条" in text
    assert "页数" in text and "尺寸" in text


def test_pdf_check_detects_wrong_page_count(workdir):
    p = _blank_pdf(workdir / "pages.pdf", pages=1)
    report = workdir / "报告-页数.md"
    r = _run(p, report, "--pages", "3")
    assert r.returncode != 0, "页数不符仍判通过"
    text = report.read_text(encoding="utf-8")
    # 表头恒含「ERR %d 条」、表格恒含「页数」行，不能只判这两个词；须判到 ERR 条目。
    assert "页数不符：1 ≠ 3" in text


def test_pdf_check_detects_wrong_size(workdir):
    p = _blank_pdf(workdir / "size.pdf", pages=1, w=595.28, h=841.89)  # A4 纵向
    report = workdir / "报告-尺寸.md"
    r = _run(p, report, "--size", "420x297")
    assert r.returncode != 0, "尺寸不符仍判通过"
    text = report.read_text(encoding="utf-8")
    assert "尺寸不符：210.0×297.0 ≠ 420×297 mm" in text
    assert "页数不符" not in text, "页数未指定，不应报页数"


def test_pdf_check_reports_missing_file(workdir):
    report = workdir / "报告-缺文件.md"
    r = _run(workdir / "不存在.pdf", report)
    assert r.returncode != 0
    text = report.read_text(encoding="utf-8")
    assert "PDF 不存在：%s" % (workdir / "不存在.pdf") in text


def test_pdf_check_flags_non_embedded_non_standard_font(workdir):
    """非标准字体且无嵌入：必须 ERR（交给印厂会掉字）。"""
    p = _blank_pdf(workdir / "font.pdf", pages=1, with_font="/AALNotEmbeddedSans")
    report = workdir / "报告-字体.md"
    r = _run(p, report)
    assert r.returncode != 0, "未嵌入非标准字体仍判通过"
    text = report.read_text(encoding="utf-8")
    assert "字体未嵌入且非标准 14：/AALNotEmbeddedSans" in text


def test_pdf_check_accepts_standard_14_without_embedding(workdir):
    """标准 14 字体允许不嵌入，只能告警不能判 ERR。"""
    p = _blank_pdf(workdir / "std.pdf", pages=1, with_font="/Helvetica")
    report = workdir / "报告-标准字体.md"
    r = _run(p, report)
    assert r.returncode == 0, r.stdout + r.stderr
    text = report.read_text(encoding="utf-8")
    assert "ERR 0 条" in text


def test_pdf_check_writes_json_when_asked(workdir):
    p = _blank_pdf(workdir / "json.pdf", pages=1)
    report = workdir / "报告.md"
    data = workdir / "结果.json"
    r = _run(p, report, "--json", data)
    assert r.returncode == 0, r.stdout + r.stderr
    got = json.loads(data.read_text(encoding="utf-8"))
    assert got["pages"] == 1
    assert got["ok"] is True
    assert isinstance(got["fonts"], list)
