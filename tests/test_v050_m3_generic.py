# -*- coding: utf-8 -*-
"""v0.5.0：校验M3 去样本常量后仍能判定通过／失败（不调用 InDesign）。"""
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

SPEC_M1 = os.path.join(ROOT, "inputs", "页规格", "spec-m1.json")
OUTLINE_MD = os.path.join(ROOT, "inputs", "样本_滨海新区中试基地", "00_目录大纲.md")
NOTES = os.path.join(ROOT, "inputs", "干预", "m3-干预.json")


@pytest.fixture
def workdir():
    p = Path(ROOT) / "outputs" / "_测试临时" / ("m3-" + uuid.uuid4().hex[:10])
    p.mkdir(parents=True)
    try:
        yield p
    finally:
        shutil.rmtree(p, ignore_errors=True)


def _run(script, *args):
    return subprocess.run(
        [sys.executable, "-X", "utf8", os.path.join(ROOT, "scripts", script)]
        + [str(a) for a in args],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)


def _apply(workdir):
    out = workdir / "out"
    r = _run("干预写回.py", SPEC_M1, OUTLINE_MD, NOTES, out)
    assert r.returncode == 0, r.stdout + r.stderr
    (workdir / "重跑校验.md").write_text("一致\n", encoding="utf-8")
    return out


def test_m3_generic_accepts_real_intervention(workdir):
    out = _apply(workdir)
    report = workdir / "报告.md"
    r = _run("校验M3.py", SPEC_M1, OUTLINE_MD, out / "spec-干预.json",
             out / "目录大纲-干预.md", workdir / "重跑校验.md", report)
    assert r.returncode == 0, r.stdout + r.stderr
    text = report.read_text(encoding="utf-8")
    assert "ERR 0 条" in text
    assert "目录→页规格联动" in text
    assert "块层" in text


def test_m3_generic_detects_unsynced_section_title(workdir):
    """改节名后不同步页规格 title：必须 ERR，而不是靠样本常量碰巧通过。"""
    out = _apply(workdir)
    spec = json.loads((out / "spec-干预.json").read_text(encoding="utf-8"))
    for sh in spec["sheets"]:
        if sh.get("section") == "1.2":
            sh["title"] = "旧节名未同步"
            synced_page = sh["id"]
    # 篡改件须与 原始哈希.json 同目录，否则「基线缺失」的 ERR 会掩盖真实缺陷。
    bad = out / "spec-未同步.json"
    bad.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    report = workdir / "报告-未同步.md"
    r = _run("校验M3.py", SPEC_M1, OUTLINE_MD, bad,
             out / "目录大纲-干预.md", workdir / "重跑校验.md", report)
    assert r.returncode != 0, "节名未同步仍判通过"
    text = report.read_text(encoding="utf-8")
    # 页 id 取实际值：干预含页计划重排，写死 A-01 会随重排失效。
    assert "节名未同步到页规格 title：%s（1.2）" % synced_page in text
    assert "> ERR 1 条。" in text
    assert "原输入件哈希与写回前基线不符或基线缺失" not in text, "基线缺失属噪声"


def test_m3_generic_detects_section_missing_from_outline(workdir):
    """页规格引用了干预后大纲里不存在的节：必须 ERR。"""
    out = _apply(workdir)
    spec = json.loads((out / "spec-干预.json").read_text(encoding="utf-8"))
    spec["sheets"][0]["section"] = "9.99"
    bad_page = spec["sheets"][0]["id"]
    bad = out / "spec-越界节.json"
    bad.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    report = workdir / "报告-越界节.md"
    r = _run("校验M3.py", SPEC_M1, OUTLINE_MD, bad,
             out / "目录大纲-干预.md", workdir / "重跑校验.md", report)
    assert r.returncode != 0, "页规格节不在大纲仍判通过"
    text = report.read_text(encoding="utf-8")
    assert "页 %s 的节 9.99 不在大纲" % bad_page in text
    assert "> ERR 1 条。" in text
    assert "原输入件哈希与写回前基线不符或基线缺失" not in text, "基线缺失属噪声"


def _synth_second_sample(workdir):
    """造一套与滨海样本完全不同的规格／大纲／干预：旧校验器写死的常量全部落空。"""
    spec = {
        "meta": {"项目": "合成第二样本", "版本": "spec-s2"},
        "sheets": [
            {"id": "S-01", "section": "3.1", "title": "现状评估", "blocks": [
                {"role": "band", "items": [{"role": "title", "text": "现状评估"}]},
                {"role": "panel", "items": [{"role": "body", "text": "旧描述"}]},
                {"role": "conclusion", "text": "原结论"},
            ]},
            {"id": "S-02", "section": "3.2", "title": "需求分析", "blocks": [
                {"role": "band", "items": [{"role": "title", "text": "需求分析"}]},
            ]},
        ],
    }
    md = "\n".join([
        "# 合成大纲", "",
        "## 一级目录", "3　合成第三章", "",
        "## 二级目录", "3.1　现状评估", "3.2　需求分析", "",
    ])
    notes = [
        {"layer": "目录", "action": "rename_chapter", "chapter": 3, "to": "合成第三章（改）"},
        {"layer": "目录", "action": "rename_section", "from": "3.2", "to": "需求分析（改）"},
        {"layer": "页计划", "action": "reorder", "page": "S-02", "before": "S-01"},
        {"layer": "块", "action": "replace", "page": "S-01", "block": 1, "item": 0,
         "old": "旧描述", "new": "新描述"},
        {"layer": "块", "action": "set_text", "page": "S-01", "block": 2,
         "value": "合成结论：通过"},
    ]
    spec_path = workdir / "原规格.json"
    md_path = workdir / "原大纲.md"
    notes_path = workdir / "干预.json"
    spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(md, encoding="utf-8")
    notes_path.write_text(json.dumps(notes, ensure_ascii=False, indent=2), encoding="utf-8")
    return spec_path, md_path, notes_path


def test_m3_generic_works_on_second_sample(workdir):
    """换一套样本：写死章名／页号／文字的旧校验必须失败，通用校验应通过。"""
    spec_path, md_path, notes_path = _synth_second_sample(workdir)
    out = workdir / "out"
    r = _run("干预写回.py", spec_path, md_path, notes_path, out)
    assert r.returncode == 0, r.stdout + r.stderr
    (workdir / "重跑校验.md").write_text("一致\n", encoding="utf-8")
    report = workdir / "报告.md"
    r = _run("校验M3.py", spec_path, md_path, out / "spec-干预.json",
             out / "目录大纲-干预.md", workdir / "重跑校验.md", report)
    assert r.returncode == 0, r.stdout + r.stderr
    text = report.read_text(encoding="utf-8")
    assert "ERR 0 条" in text


def test_m3_generic_second_sample_detects_regression(workdir):
    """第二样本上篡改：块文字回退与页序回退都必须 ERR。"""
    spec_path, md_path, notes_path = _synth_second_sample(workdir)
    out = workdir / "out"
    r = _run("干预写回.py", spec_path, md_path, notes_path, out)
    assert r.returncode == 0, r.stdout + r.stderr
    (workdir / "重跑校验.md").write_text("一致\n", encoding="utf-8")
    spec = json.loads((out / "spec-干预.json").read_text(encoding="utf-8"))
    for sh in spec["sheets"]:
        if sh["id"] == "S-01":
            sh["blocks"][1]["items"][0]["text"] = "旧描述"
    spec["sheets"] = [sh for sh in spec["sheets"] if sh["id"] != "S-02"] + \
        [sh for sh in spec["sheets"] if sh["id"] == "S-02"]
    # 篡改件须与 原始哈希.json 同目录，否则「基线缺失」的 ERR 会掩盖真实回退。
    bad = out / "spec-回退.json"
    bad.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    report = workdir / "报告-回退.md"
    # 必须传干预清单（第 7 参数）：不传时页序回退只做结构核对，查不出「未按声明排序」。
    r = _run("校验M3.py", spec_path, md_path, bad,
             out / "目录大纲-干预.md", workdir / "重跑校验.md", report, notes_path)
    assert r.returncode != 0, "块文字与页序已回退仍判通过"
    text = report.read_text(encoding="utf-8")
    assert "块层 replace：新描述 未出现在页 S-01 块 1" in text, text
    assert "页计划：S-02 未按声明移到 S-01 之前" in text, text
    assert "原输入件哈希与写回前基线不符或基线缺失" not in text, "基线缺失属噪声"
