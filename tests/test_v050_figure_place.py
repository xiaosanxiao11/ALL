# -*- coding: utf-8 -*-
"""v0.5.0：图框真实置图（B 档）——src 校验、布局透传、出件数据、链接数判据。"""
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

from aal import layout, pagespec, theme  # noqa: E402

SPEC_CH2_B = os.path.join(ROOT, "inputs", "页规格", "spec-ch2-B.json")


@pytest.fixture(scope="module", autouse=True)
def load_theme():
    theme.load_tokens()


@pytest.fixture
def workdir():
    p = Path(ROOT) / "outputs" / "_测试临时" / ("fig-" + uuid.uuid4().hex[:10])
    p.mkdir(parents=True)
    try:
        yield p
    finally:
        shutil.rmtree(p, ignore_errors=True)


def _make_png(path, w=64, h=48, color=(200, 60, 60)):
    from PIL import Image
    Image.new("RGB", (w, h), color).save(str(path), "PNG")
    return path


def _spec_with_figure(src=None, fit=None):
    spec = json.loads(Path(SPEC_CH2_B).read_text(encoding="utf-8"))
    fig = next(b for sh in spec["sheets"] for b in sh["blocks"] if b["role"] == "figure")
    if src is not None:
        fig["src"] = src
    if fit is not None:
        fig["fit"] = fit
    return spec


def test_validate_accepts_src_and_fit(workdir):
    img = _make_png(workdir / "示意图.png")
    rel = os.path.relpath(str(img), ROOT).replace("\\", "/")
    spec = _spec_with_figure(src=rel, fit="cover")
    pagespec.validate(spec)
    layout.grid_layout(spec["sheets"][0])


@pytest.mark.parametrize("bad", [
    {"src": 123},
    {"src": "C:/绝对路径/图.png"},
    {"fit": "stretch"},
])
def test_validate_rejects_bad_figure_fields(workdir, bad):
    spec = _spec_with_figure()
    fig = next(b for sh in spec["sheets"] for b in sh["blocks"] if b["role"] == "figure")
    fig.update(bad)
    with pytest.raises(pagespec.SpecError):
        pagespec.validate(spec)


def test_layout_carries_src_and_fit_into_frame(workdir):
    img = _make_png(workdir / "示意图.png")
    rel = os.path.relpath(str(img), ROOT).replace("\\", "/")
    spec = _spec_with_figure(src=rel, fit="contain")
    out = layout.grid_layout(spec["sheets"][0])
    fig = next(b for b in out["blocks"] if b["role"] == "figure")
    assert fig["frame"]["src"] == rel
    assert fig["frame"]["fit"] == "contain"


def test_build_data_emits_src_and_expected_links(workdir):
    img = _make_png(workdir / "示意图.png")
    rel = os.path.relpath(str(img), ROOT).replace("\\", "/")
    spec_path = workdir / "spec-带图.json"
    spec_path.write_text(json.dumps(_spec_with_figure(src=rel), ensure_ascii=False,
                                    indent=2), encoding="utf-8")
    outline = os.path.join(ROOT, "inputs", "样本_滨海新区中试基地", "00_目录大纲.json")
    data_path = workdir / "出件数据.json"
    r = _run_script("生成M4出件数据.py", spec_path, outline, data_path)
    assert r.returncode == 0, r.stdout + r.stderr
    data = json.loads(data_path.read_text(encoding="utf-8"))
    figs = [r for p in data["pages"] for r in p["rects"] if r["kind"] == "figure-frame"]
    assert figs, "应至少有一个图框"
    placed = [f for f in figs if f.get("place")]
    assert len(placed) == 1, "只有声明 src 的那个图框应置图"
    assert placed[0]["src"].endswith("示意图.png")
    assert os.path.isabs(placed[0]["src"]), "出件数据须给绝对路径"
    assert placed[0]["src_rel"].endswith("示意图.png")
    assert all(f.get("place") is False for f in figs if f is not placed[0])
    assert all(f.get("place_reason") for f in figs if f is not placed[0])


def test_build_data_marks_missing_src_as_placeholder(workdir):
    """src 指向不存在的图：不静默置空，出件数据标 place=False 且给出原因。"""
    rel = "outputs/_测试临时/不存在的图.png"
    spec_path = workdir / "spec-缺图.json"
    spec_path.write_text(json.dumps(_spec_with_figure(src=rel), ensure_ascii=False,
                                    indent=2), encoding="utf-8")
    outline = os.path.join(ROOT, "inputs", "样本_滨海新区中试基地", "00_目录大纲.json")
    data_path = workdir / "出件数据.json"
    r = _run_script("生成M4出件数据.py", spec_path, outline, data_path)
    assert r.returncode == 0, r.stdout + r.stderr
    data = json.loads(data_path.read_text(encoding="utf-8"))
    figs = [x for p in data["pages"] for x in p["rects"] if x["kind"] == "figure-frame"]
    assert figs and all(f.get("place") is False for f in figs)
    assert all(f.get("place_reason") for f in figs)


def test_m4_expected_link_count_counts_figures_with_src():
    mod = _load_script("校验M4.py", "aal_check_m4_links")
    pages = [
        {"id": "P1", "rects": [
            {"kind": "figure-frame", "src": "/a/b.png"},
            {"kind": "conclusion-bg"},
        ]},
        {"id": "P2", "rects": [
            {"kind": "figure-frame", "src": ""},
            {"kind": "figure-frame", "src": "/c/d.png"},
        ]},
    ]
    assert mod.expected_link_count(pages) == 2


def _run_script(script, *args):
    import subprocess
    return subprocess.run(
        [sys.executable, "-X", "utf8", os.path.join(ROOT, "scripts", script)]
        + [str(a) for a in args],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)


def _load_script(name, modname):
    p = os.path.join(ROOT, "scripts", name)
    spec = importlib.util.spec_from_file_location(modname, p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
