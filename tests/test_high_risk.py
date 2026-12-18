# -*- coding: utf-8 -*-
"""v0.2.0 工程基线：台账 §9.3 四条高危的缺陷用例。

每条用例在修复前代码上须失败、修复后通过。测试只写临时目录，不改输入件，不调用 InDesign。
"""
import copy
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

from aal import annotate, docdoc, pagespec, preview, theme  # noqa: E402

SPEC_M1 = os.path.join(ROOT, "inputs", "页规格", "spec-m1.json")
SPEC_CH1 = os.path.join(ROOT, "inputs", "页规格", "spec-ch1.json")
SPEC_CH2_B = os.path.join(ROOT, "inputs", "页规格", "spec-ch2-B.json")
OUTLINE_FULL = os.path.join(ROOT, "inputs", "样本_滨海新区中试基地", "00_目录大纲.md")
NOTES_M3 = os.path.join(ROOT, "inputs", "干预", "m3-干预.json")


@pytest.fixture(scope="module", autouse=True)
def load_theme():
    theme.load_tokens()


@pytest.fixture
def workdir():
    """工作区 outputs 下的临时目录。

    Python 的 tempfile 在 Windows 上创建 0700 目录会触发本机 DSH 沙箱的 ACL 拒绝，
    故用普通 mkdir（outputs 已被 .gitignore 忽略）并负责清理。
    """
    p = Path(ROOT) / "outputs" / "_测试临时" / ("high-risk-" + uuid.uuid4().hex[:10])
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


def _load_script(filename, modname):
    p = os.path.join(ROOT, "scripts", filename)
    spec = importlib.util.spec_from_file_location(modname, p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------- 1. layout 右边界 ----
def test_block_item_right_edge_matches_padding():
    """块内项右边界应为块右边界减 pad.x；旧值少一个 pad.x（右缩进翻倍）。"""
    resolved = pagespec.resolve(pagespec.load(SPEC_M1))
    checked = 0
    for pg in resolved:
        for b in pg["blocks"]:
            if b["role"] in ("figure", "conclusion"):
                continue
            pad = b["pad"]["x"]
            for it in b["items"]:
                assert it["box"][0] == pytest.approx(b["box"][0] + pad, abs=0.01)
                assert it["box"][2] == pytest.approx(b["box"][2] - pad, abs=0.01), (
                    "%s %s 项右边界 %.2f，应为 %.2f（块右边 %.2f，pad.x %.2f）"
                    % (pg["id"], b["role"], it["box"][2], b["box"][2] - pad,
                       b["box"][2], pad))
                checked += 1
    # 「checked > 0」只证明查过至少一项；须锁定 spec-m1 的实际覆盖量（2 页 × 9 项）。
    assert len(resolved) == 2
    assert checked == 18, "应检查 2 页共 18 项，实际 %d" % checked


# --------------------------------------------------- 2. docdoc 静默丢弃 sheet ----
def test_doc_build_rejects_orphan_chapter_sheet():
    """页规格中有大纲不存在的章：旧实现静默丢弃，现须显式报错并点名 sheet。"""
    outline = docdoc.parse_outline(OUTLINE_FULL)
    spec = pagespec.load(SPEC_CH1)
    bad = copy.deepcopy(spec)
    extra = copy.deepcopy(bad["sheets"][0])
    extra["id"] = "X-99"
    extra["section"] = "99.1"
    bad["sheets"].append(extra)
    with pytest.raises(ValueError, match="X-99"):
        docdoc.build(bad, outline, with_page_numbers=True)


def test_doc_build_rejects_section_outside_outline():
    """章存在但节不在大纲：不得混入正文页而目录无此条。"""
    outline = docdoc.parse_outline(OUTLINE_FULL)
    spec = pagespec.load(SPEC_CH1)
    bad = copy.deepcopy(spec)
    bad["sheets"][0]["section"] = "1.99"
    with pytest.raises(ValueError, match="A-01"):
        docdoc.build(bad, outline, with_page_numbers=True)


# ------------------------------------------------------ 3. 校验M3 假阳性 ----
def test_m3_validator_rejects_changed_original(workdir):
    """原规格在记录基线后被改动：旧校验仍写「通过」，现须返回非 0 并列 ERR。"""
    orig_spec = workdir / "原规格.json"
    orig_md = workdir / "原大纲.md"
    shutil.copyfile(SPEC_M1, orig_spec)
    shutil.copyfile(OUTLINE_FULL, orig_md)
    out = workdir / "out"

    r = _run_script("干预写回.py", orig_spec, orig_md, NOTES_M3, out)
    assert r.returncode == 0, r.stdout + "\n" + r.stderr

    rerun = workdir / "重跑校验.md"
    rerun.write_text("一致\n", encoding="utf-8")
    report = workdir / "校验报告.md"
    r = _run_script("校验M3.py", orig_spec, orig_md, out / "spec-干预.json",
                    out / "目录大纲-干预.md", rerun, report)
    assert r.returncode == 0, r.stdout + "\n" + r.stderr

    # 基线已由干预写回记录；此后原规格被改动 1 字节，校验必须失败。
    with open(orig_spec, "a", encoding="utf-8") as f:
        f.write("\n")
    report2 = workdir / "校验报告-篡改后.md"
    r = _run_script("校验M3.py", orig_spec, orig_md, out / "spec-干预.json",
                    out / "目录大纲-干预.md", rerun, report2)
    assert r.returncode != 0, "原规格已被改，校验仍返回 0（假阳性）"
    text = report2.read_text(encoding="utf-8")
    assert "原输入件" in text and "ERR" in text
    baseline = json.loads((out / "原始哈希.json").read_text(encoding="utf-8"))
    assert len(baseline.get("spec", "")) == 64
    assert len(baseline.get("outline", "")) == 64


# ------------------------------------------------- 4a. 图注批注写回 ----
def test_figure_caption_annotation_writes_caption():
    """图注是 figure 块的 caption 字段，set_text/replace 与差异不得写到 text。"""
    wb = _load_script("批注写回.py", "aal_writeback_high_risk")
    spec = pagespec.load(SPEC_CH2_B)
    fig_i = next(i for i, b in enumerate(spec["sheets"][0]["blocks"])
                 if b["role"] == "figure")
    before = copy.deepcopy(spec)
    new_caption = "中试车间标准层剖面示意（修订）"
    wb.apply(spec, [{"page": "B-01", "block": fig_i, "item": 0,
                     "action": "set_text", "value": new_caption}])
    fig = spec["sheets"][0]["blocks"][fig_i]
    assert fig["caption"] == new_caption
    assert "text" not in fig, "图注写到了错误的 text 字段"
    assert new_caption in preview.render(spec)
    lines = wb.diff_lines(before, spec)
    assert any("caption" in line for line in lines), lines
    wb.apply(spec, [{"page": "B-01", "block": fig_i, "item": 0,
                     "action": "replace", "old": "（修订）", "new": ""}])
    assert fig["caption"] == "中试车间标准层剖面示意"


# ------------------------------------------------- 4b. 图注页面级项可点选 ----
def test_page_level_caption_click_selects_item(workdir):
    """用 Node 小 DOM 桩执行真实面板 JS：点击页面级图注须选中并可编辑，旧代码直接 return。"""
    node = shutil.which("node")
    assert node, "Node.js 不在 PATH，无法执行面板 JS 回归"
    raw = annotate.PANEL_JS.strip()
    assert raw.startswith("<script>") and raw.endswith("</script>")
    body = raw[len("<script>"):-len("</script>")]
    panel = workdir / "panel.js"
    panel.write_text(body, encoding="utf-8")
    harness = os.path.join(ROOT, "tests", "js", "annotate_click_probe.js")
    r = subprocess.run([node, harness, str(panel)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=60)
    assert r.returncode == 0, (r.stdout + "\n" + r.stderr)[-1500:]
    data = json.loads(r.stdout.strip().splitlines()[-1])
    assert data["replaceDisabled"] is False, data
    assert data["setTextDisabled"] is False, data
    assert data["hasTarget"] is True, data
    assert "figure_caption" in data["current"], data
