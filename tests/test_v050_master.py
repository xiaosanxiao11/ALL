# -*- coding: utf-8 -*-
"""v0.5.0：母版承载角标与页脚——出件数据按母版分组，回读按母版核对。

本组用例全部离线：不启动 InDesign，只验数据与判据。
"""
import importlib.util
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from aal import docdoc, pagespec, theme  # noqa: E402

SPEC_CH2_B = os.path.join(ROOT, "inputs", "页规格", "spec-ch2-B.json")
OUTLINE_JSON = os.path.join(ROOT, "inputs", "样本_滨海新区中试基地", "00_目录大纲.json")


@pytest.fixture(scope="module", autouse=True)
def load_theme():
    theme.load_tokens()


@pytest.fixture
def workdir():
    p = Path(ROOT) / "outputs" / "_测试临时" / ("mst-" + uuid.uuid4().hex[:10])
    p.mkdir(parents=True)
    try:
        yield p
    finally:
        import shutil
        shutil.rmtree(p, ignore_errors=True)


def _build():
    spec = pagespec.load(SPEC_CH2_B)
    outline = docdoc.parse_outline(OUTLINE_JSON)
    return docdoc.build(spec, outline, with_page_numbers=True)


def test_build_assigns_master_per_page():
    built = _build()
    assert "masters" in built, "构建结果须给出母版定义"
    for p in built["pages"]:
        assert "master" in p, "每页须指明所用母版：%s" % p["id"]


def test_content_pages_share_one_master():
    built = _build()
    names = {p["master"] for p in built["pages"] if p.get("page_type") == "content"}
    assert len(names) == 1, "正文页应共用同一母版，实际 %s" % names


def test_master_carries_corner_and_footer_boxes():
    built = _build()
    content_master = next(p["master"] for p in built["pages"]
                          if p.get("page_type") == "content")
    m = built["masters"][content_master]
    roles = {it["role"] for it in m["items"]}
    assert "corner_section_no" in roles
    assert "corner_section_name" in roles
    assert "corner_chapter_name" in roles
    assert "footer" in roles


def test_page_data_no_longer_repeats_corner_items():
    """角标与页脚改由母版承载，页面级 items 里不应再重复。"""
    built = _build()
    for p in built["pages"]:
        if p.get("page_type") != "content":
            continue
        roles = {it["role"] for it in p.get("items", [])}
        assert not (roles & {"corner_section_no", "corner_section_name",
                             "corner_chapter_name", "footer"}), \
            "%s 仍在页面级重复角标／页脚" % p["id"]
        # 页面只保留文字值，框体与样式来自母版
        assert p.get("masterOverrides"), "%s 缺母版角标文字" % p["id"]


def test_build_data_emits_masters_and_master_ref(workdir):
    spec_path = workdir / "spec.json"
    spec_path.write_text(json.dumps(pagespec.load(SPEC_CH2_B), ensure_ascii=False,
                                    indent=2), encoding="utf-8")
    data_path = workdir / "出件数据.json"
    r = subprocess.run(
        [sys.executable, "-X", "utf8", os.path.join(ROOT, "scripts", "生成M4出件数据.py"),
         str(spec_path), OUTLINE_JSON, str(data_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    assert r.returncode == 0, r.stdout + r.stderr
    data = json.loads(data_path.read_text(encoding="utf-8"))
    assert "masters" in data and data["masters"], "出件数据须含母版定义"
    for p in data["pages"]:
        assert "master" in p, "出件数据每页须指明母版"
    content = next(p for p in data["pages"] if p.get("page_type") == "content")
    roles = {it["role"] for it in content["items"]}
    assert not (roles & {"corner_section_no", "footer"}), "页面级不应重复角标／页脚"
    master = data["masters"][content["master"]]
    mroles = {it["role"] for it in master["items"]}
    assert {"corner_section_no", "corner_section_name",
            "corner_chapter_name", "footer"} <= mroles


def test_validator_has_master_check():
    mod = _load("校验M4.py", "aal_m4_master")
    assert hasattr(mod, "check_masters"), "校验M4 须提供母版核对"
    want = {"masters": {"M-正文": {"items": [
        {"role": "footer", "text": "1", "box": [0, 0, 1, 1]},
    ]}}, "pages": [{"id": "P1", "master": "M-正文"}]}
    got = {"masters": {"M-正文": {"itemCount": 1, "appliedPages": [0]}},
           "pages": [{"index": 0, "appliedMaster": "M-正文",
                      "masterPageItems": 1}]}
    errs, rows = mod.check_masters(want, got)
    assert errs == [], errs
    assert rows


def test_validator_master_check_detects_missing_apply():
    mod = _load("校验M4.py", "aal_m4_master2")
    want = {"masters": {"M-正文": {"items": [{"role": "footer"}]}},
            "pages": [{"id": "P1", "master": "M-正文"}]}
    got = {"masters": {}, "pages": [{"index": 0, "appliedMaster": "A-主页",
                                     "masterPageItems": 0}]}
    errs, _rows = mod.check_masters(want, got)
    assert errs, "母版未应用却判通过"


def _load(name, modname):
    p = os.path.join(ROOT, "scripts", name)
    spec = importlib.util.spec_from_file_location(modname, p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
