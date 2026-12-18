# -*- coding: utf-8 -*-
"""块拖拽调网格：比例→网格换算、越界夹紧、写回与拒绝非法请求。"""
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
    p = Path(ROOT) / "outputs" / "_测试临时" / ("drag-" + uuid.uuid4().hex[:10])
    p.mkdir(parents=True)
    try:
        yield p
    finally:
        shutil.rmtree(p, ignore_errors=True)


def _spec():
    return {
        "meta": {"项目": "拖拽测试", "版本": "spec-drag"},
        "sheets": [{
            "id": "P1", "section": "2.1", "title": "结构选型条件", "page_type": "A",
            "blocks": [
                {"role": "band", "col": 0, "row": 0, "span": 12,
                 "items": [{"role": "title", "text": "标题"}]},
                {"role": "panel", "col": 0, "row": 1, "span": 4, "rows": 2,
                 "items": [{"role": "body", "text": "甲"}]},
                {"role": "conclusion", "col": 0, "row": 3, "span": 12, "text": "结论"},
            ],
        }],
    }


def _server(workdir, spec):
    mod = _load_server("srv_drag_" + uuid.uuid4().hex[:8])
    spec_path = workdir / "spec.json"
    spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    mod.STATE = ProjectContext(
        name="拖拽测试", spec=str(spec_path), outline=OUTLINE_JSON,
        tokens=os.path.join(ROOT, "inputs", "令牌", "tokens.json"),
        workdir=str(workdir), notes="", manifest="", workspace_root=ROOT)
    return mod, spec_path


def test_ratio_to_grid_center():
    mod = _load_server("srv_conv_" + uuid.uuid4().hex[:8])
    # 12 栏 4 行：横向 0.0→col0，0.5→col6；纵向 0.25→row1
    assert mod.ratio_to_grid(0.0, 0.0) == (0, 0)
    assert mod.ratio_to_grid(0.5, 0.25) == (6, 1)
    assert mod.ratio_to_grid(1.0, 1.0) == (11, 3), "右下角应夹到最后一栏最后一行"


def test_ratio_to_grid_clamps_out_of_range():
    mod = _load_server("srv_conv2_" + uuid.uuid4().hex[:8])
    assert mod.ratio_to_grid(-0.5, -2.0) == (0, 0)
    assert mod.ratio_to_grid(2.0, 5.0) == (11, 3)


def test_ratio_to_grid_rejects_bad_input():
    mod = _load_server("srv_conv3_" + uuid.uuid4().hex[:8])
    with pytest.raises(ValueError):
        mod.ratio_to_grid("x", 0.5)


def test_drag_moves_block(workdir):
    mod, _ = _server(workdir, _spec())
    res = mod.act_drag_block({"page": "P1", "block": 1, "x": 0.5, "y": 0.25})
    assert res["ok"] is True
    new = json.loads((workdir / "spec-编辑后.json").read_text(encoding="utf-8"))
    blk = new["sheets"][0]["blocks"][1]
    assert blk["col"] == 6
    assert blk["row"] == 1
    pagespec.validate(new)


def test_drag_keeps_block_inside_grid(workdir):
    """块宽 4 栏，拖到最右时 col 应夹到 8，不能越界。"""
    mod, _ = _server(workdir, _spec())
    res = mod.act_drag_block({"page": "P1", "block": 1, "x": 1.0, "y": 0.0})
    assert res["ok"] is True
    new = json.loads((workdir / "spec-编辑后.json").read_text(encoding="utf-8"))
    blk = new["sheets"][0]["blocks"][1]
    assert blk["col"] == 8, "宽 4 栏的块最右只能到 col 8，实际 %s" % blk["col"]
    assert res["clamped"] is True


def test_drag_resize_changes_span_and_rows(workdir):
    mod, _ = _server(workdir, _spec())
    res = mod.act_drag_block({"page": "P1", "block": 1, "x": 0.0, "y": 0.0,
                              "span": 6, "rows": 1})
    assert res["ok"] is True
    new = json.loads((workdir / "spec-编辑后.json").read_text(encoding="utf-8"))
    blk = new["sheets"][0]["blocks"][1]
    assert blk["span"] == 6
    assert blk["rows"] == 1
    pagespec.validate(new)


def test_drag_resize_clamped_to_grid(workdir):
    mod, _ = _server(workdir, _spec())
    mod.act_drag_block({"page": "P1", "block": 1, "x": 0.0, "y": 0.0,
                        "span": 99, "rows": 99})
    new = json.loads((workdir / "spec-编辑后.json").read_text(encoding="utf-8"))
    blk = new["sheets"][0]["blocks"][1]
    grid = theme.Tokens.load().grid
    assert blk["span"] <= grid["cols"]
    assert blk["row"] + blk["rows"] <= grid["rows"]


def test_drag_rejects_figure_block(workdir):
    """图框走 vband 纵向定位，不接受网格拖拽。"""
    spec = _spec()
    spec["sheets"][0]["blocks"].append(
        {"role": "figure", "col": 6, "span": 6, "vband": "main", "caption": "图"})
    mod, _ = _server(workdir, spec)
    with pytest.raises(ValueError):
        mod.act_drag_block({"page": "P1", "block": 3, "x": 0.5, "y": 0.5})


def test_drag_rejects_missing_page(workdir):
    mod, _ = _server(workdir, _spec())
    with pytest.raises(ValueError):
        mod.act_drag_block({"page": "NOPE", "block": 0, "x": 0.0, "y": 0.0})


def test_drag_rejects_bad_block_index(workdir):
    mod, _ = _server(workdir, _spec())
    with pytest.raises(ValueError):
        mod.act_drag_block({"page": "P1", "block": 99, "x": 0.0, "y": 0.0})


def _load_server(modname):
    p = os.path.join(ROOT, "src", "aal_ui", "server.py")
    spec = importlib.util.spec_from_file_location(modname, p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
