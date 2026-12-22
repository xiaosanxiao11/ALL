# -*- coding: utf-8 -*-
"""v1.0.0 子项2：章隔页不得并入上一小节（提取章节结构.py）。

原缺陷：没有右上角标的章隔页（如第 25 页「03 建筑设计」）被当作续页并进
上一小节 1.8；实测 1.8 多出 1 页、第三章 3.7 多出 1 页。修正后章隔页单列
`chapter_pages`，空白页／整页图仍跟随当前小节。
"""
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "提取章节结构.py")
REAL_LAYOUT = os.path.join(ROOT, "outputs", "样本解析", "layout.json")


@pytest.fixture
def workdir():
    p = Path(ROOT) / "outputs" / "_测试临时" / ("chparse-" + uuid.uuid4().hex[:10])
    p.mkdir(parents=True)
    try:
        yield p
    finally:
        import shutil
        shutil.rmtree(p, ignore_errors=True)


def _tf(box, text):
    return {
        "kind": "TextFrame", "box_mm": list(box), "w_mm": box[2] - box[0],
        "h_mm": box[3] - box[1], "chars": len(text),
        "paragraphs": [{
            "text": text, "style": "body",
            "runs": [{"size": 9, "font": "X", "font_style": "Regular", "color": "Black"}],
            "justification": "Left",
        }],
    }


def _page(seq, items):
    return {"seq": seq, "page_name": "%03d" % seq, "master": "m", "items": items}


def _corners(no, name, chap):
    return [
        _tf([350, 10, 390, 14], no),
        _tf([350, 17, 390, 20], name),
        _tf([350, 23, 390, 28], chap),
    ]


def _run(layout_path, out_dir):
    r = subprocess.run([sys.executable, "-X", "utf8", SCRIPT,
                        str(layout_path), str(out_dir)],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=120)
    assert r.returncode == 0, (r.stdout + "\n" + r.stderr)[-1200:]
    return json.loads((Path(out_dir) / "content.json").read_text(encoding="utf-8"))


def test_chapter_separator_not_attached_to_previous_section(workdir):
    pages = [
        _page(1, _corners("1.1", "项目概况", "第一章前期分析")
              + [_tf([20, 60, 200, 100], "正文甲")]),
        _page(2, _corners("1.1", "项目概况", "第一章前期分析")
              + [_tf([20, 60, 200, 100], "正文乙")]),
        # 章隔页：无角标，页内 03 / 建筑设计 / 章节号列表
        _page(3, [_tf([85, 103, 137, 146], "03"),
                  _tf([85, 145, 137, 188], "03"),
                  _tf([145, 151, 227, 159], "建筑设计"),
                  _tf([150, 167, 223, 221], "3.1\t设计思路 3.2\t建筑造型 3.3\t设计选材")]),
        _page(4, _corners("1.8", "建设运营机制", "第一章前期分析")
              + [_tf([20, 60, 200, 100], "正文丙")]),
        # 空白页：无角标无文字，仍跟随当前小节
        _page(5, []),
    ]
    src = workdir / "layout.json"
    src.write_text(json.dumps({"pages": pages}, ensure_ascii=False), encoding="utf-8")
    data = _run(src, workdir / "out")
    secs = [(s["section_no"], [p["seq"] for p in s["pages"]]) for s in data["sections"]]
    assert secs == [("1.1", [1, 2]), ("1.8", [4, 5])], secs
    assert [(c["seq"], c["chapter_no"], c["chapter_name"]) for c in data["chapter_pages"]] == [
        (3, "03", "建筑设计")]


def test_real_sample_chapter1_boundary(workdir):
    """真实 1206 解析：第一章 8 节 20 页；1.8 只含 seq 24；第 25 页归章隔页。"""
    if not os.path.exists(REAL_LAYOUT):
        pytest.skip("缺少 outputs\\样本解析\\layout.json（解析产物不入库）")
    data = _run(REAL_LAYOUT, workdir / "out")
    ch1 = [s for s in data["sections"]
           if s.get("chapter") == "第一章前期分析"]
    assert len(ch1) == 8
    assert [(s["section_no"], len(s["pages"])) for s in ch1] == [
        ("1.1", 6), ("1.2", 3), ("1.3", 1), ("1.4", 2),
        ("1.5", 2), ("1.6", 3), ("1.7", 2), ("1.8", 1)]
    assert sum(len(s["pages"]) for s in ch1) == 20
    assert [p["seq"] for p in ch1[-1]["pages"]] == [24]

    chapter_pages = data["chapter_pages"]
    assert len(chapter_pages) == 8
    seqs = [c["seq"] for c in chapter_pages]
    assert 25 in seqs, "第 25 页（03 建筑设计）应是章隔页"
    assert all(p["seq"] != 25 for s in data["sections"] for p in s["pages"])

    total = (sum(len(s["pages"]) for s in data["sections"])
             + len(chapter_pages))
    assert total == 121, "sections 113 页 + chapter_pages 8 页 = 121"
