# -*- coding: utf-8 -*-
"""v0.2.0 工程基线：台账 §9.3 四条中危（契约类）缺陷用例。

每条用例在修复前代码上须失败、修复后通过。测试只写工作区 outputs 下的临时目录，
不改输入件，不调用 InDesign。
"""
import copy
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import threading
import types
import uuid
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from aal import pagespec, theme  # noqa: E402

SPEC_M1 = os.path.join(ROOT, "inputs", "页规格", "spec-m1.json")
SPEC_CH2_B = os.path.join(ROOT, "inputs", "页规格", "spec-ch2-B.json")
OUTLINE_FULL = os.path.join(ROOT, "inputs", "样本_滨海新区中试基地", "00_目录大纲.md")


@pytest.fixture(scope="module", autouse=True)
def load_theme():
    theme.load_tokens()


@pytest.fixture
def workdir():
    """工作区 outputs 下的临时目录；普通 mkdir 避开临时目录 ACL 问题并可清理。"""
    p = Path(ROOT) / "outputs" / "_测试临时" / ("contracts-" + uuid.uuid4().hex[:10])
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


def _load_server(modname="aal_ui_server_contracts"):
    p = os.path.join(ROOT, "src", "aal_ui", "server.py")
    spec = importlib.util.spec_from_file_location(modname, p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------ 1. build-data 双链契约 ----
def test_build_data_rejects_old_single_chain(workdir):
    """旧 [single] 入口曾产出页键 sheet 的旧 M2 数据；现须拒绝且不落盘。"""
    out = workdir / "old-single.json"
    r = _run_script("aal.py", "build-data", SPEC_M1, OUTLINE_FULL, out, "single")
    assert r.returncode == 2, (r.stdout + r.stderr)[-800:]
    assert not out.exists(), "旧的 single 链仍产出文件"
    # 两个词任一即过的写法会放过任何提示；锁定 aal.py 的实际拒绝文案。
    assert "build-data 不再支持 [single] 旧 M2 链" in (r.stdout + r.stderr)


def test_build_data_default_uses_m4_contract(workdir):
    """默认 build-data 输出 M4 契约：页键为 id，不得是旧链的 sheet。"""
    out = workdir / "new.json"
    r = _run_script("aal.py", "build-data", SPEC_CH2_B, OUTLINE_FULL, out)
    assert r.returncode == 0, (r.stdout + r.stderr)[-800:]
    data = json.loads(out.read_text(encoding="utf-8"))
    page = data["pages"][0]
    assert "id" in page and "sheet" not in page, sorted(page)


# ------------------------------------------ 2. POST /api/notes 校验 ----
def _post_notes(port, payload):
    import http.client
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        conn.request("POST", "/api/notes", body=body,
                     headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        return resp.status, resp.read().decode("utf-8", "replace")
    finally:
        conn.close()


def test_notes_api_rejects_invalid_without_writing(workdir):
    """POST 非法 action 曾先落盘再报错；现须 400 且原 notes 保持不变。"""
    srv = _load_server()
    notes_file = workdir / "notes.json"
    valid = [{"page": "B-01", "action": "approve"}]
    notes_file.write_text(json.dumps(valid, ensure_ascii=False), encoding="utf-8")
    old_state = srv.STATE
    srv.STATE = replace(old_state, notes=str(notes_file))
    server = srv.make_server(0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        status, body = _post_notes(port, valid)
        assert status == 200, body
        bad = valid + [{"page": "B-01", "action": "乱来"}]
        status, body = _post_notes(port, bad)
        assert status == 400, (status, body)
        saved = json.loads(notes_file.read_text(encoding="utf-8"))
        assert saved == valid, "非法批注不应落盘"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)
        srv.STATE = old_state


# ------------------------------------------ 3. pagespec 越界校验 ----
@pytest.mark.parametrize("field,value", [
    ("col", 12),
    ("row", 4),
    ("span", 0),
    ("rows", 0),
])
def test_validate_rejects_block_outside_grid(field, value):
    """块越出 12×4 网格时 validate 就须报 SpecError，不能等 resolve 才抛。"""
    spec = pagespec.load(SPEC_M1)
    bad = copy.deepcopy(spec)
    bad["sheets"][0]["blocks"][0][field] = value
    with pytest.raises(pagespec.SpecError):
        pagespec.validate(bad)


def test_validate_rejects_figure_outside_grid():
    """figure 的 col+span 超 12 栏时 validate 须报 SpecError。"""
    spec = pagespec.load(SPEC_CH2_B)
    bad = copy.deepcopy(spec)
    fig = next(b for sh in bad["sheets"] for b in sh["blocks"] if b["role"] == "figure")
    fig["col"] = 8
    fig["span"] = 6
    with pytest.raises(pagespec.SpecError):
        pagespec.validate(bad)


# ------------------------------------------ 4. 校验M4 章隔页定位 ----
def _text(pid, role, seq, text, box):
    return {
        "label": "AAL|%s|%s|%d" % (pid, role, seq),
        "contents": text,
        "bounds": list(box),
        "size": 12,
        "overflows": False,
    }


def _synthetic_three_pages():
    """两页目录＋一页章隔页，无正文页；章隔页不在索引 1 处。"""
    box_no, box_title = [10, 20, 20, 32], [20, 20, 100, 32]
    items = [
        {"role": "chapter_no", "text": "01", "box": box_no, "style": "s"},
        {"role": "chapter_title", "text": "测试章", "box": box_title, "style": "s"},
    ]
    data = {
        "styles": [{"key": "s", "size": 12}],
        "pages": [
            {"id": "TOC", "page_type": "toc", "items": [], "rects": []},
            {"id": "TOC2", "page_type": "toc", "items": [], "rects": []},
            {"id": "C01", "page_type": "chapter_page", "items": items, "rects": []},
        ],
    }
    back_pages = [
        {"index": 0, "texts": [], "rects": [], "lines": []},
        {"index": 1, "texts": [], "rects": [], "lines": []},
        {"index": 2, "texts": [
            _text("C01", "chapter_no", 0, "01", box_no),
            _text("C01", "chapter_title", 1, "测试章", box_title),
        ], "rects": [], "lines": [{"kind": "chapter_rule"}]},
    ]
    back = {"pages": back_pages, "styles": [{"name": "AAL/正文"}], "linkCount": 0}
    return data, back, "## 一级目录\n1　测试章\n\n## 二级目录\n1.1　测试节\n"


def test_m4_verify_locates_chapter_page_by_type(workdir, monkeypatch):
    """首章隔页不在第 2 页（索引 1）时，旧校验会误报；现须按 page_type 定位。"""
    mod = _load_script("校验M4.py", "aal_check_m4_contracts")
    data, back, outline_text = _synthetic_three_pages()
    data_p, back_p, outline_p = workdir / "data.json", workdir / "back.json", workdir / "outline.md"
    pdf_p, report_p = workdir / "fake.pdf", workdir / "report.md"
    data_p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    back_p.write_text(json.dumps(back, ensure_ascii=False), encoding="utf-8")
    outline_p.write_text(outline_text, encoding="utf-8")
    pdf_p.write_bytes(b"fake-pdf-for-fake-reader")

    class _Page:
        mediabox = types.SimpleNamespace(width=420 * 72 / 25.4, height=297 * 72 / 25.4)

    class _Reader:
        def __init__(self, _path):
            self.pages = [_Page(), _Page(), _Page()]

    fake_pypdf = types.ModuleType("pypdf")
    fake_pypdf.PdfReader = _Reader
    monkeypatch.setitem(sys.modules, "pypdf", fake_pypdf)
    monkeypatch.setattr(sys, "argv", [
        "校验M4.py", str(data_p), str(back_p), str(outline_p), str(pdf_p), str(report_p)])
    rc = mod.main()
    report = report_p.read_text(encoding="utf-8")
    assert rc == 0, report
    assert "ERR 0 条" in report
    assert "章隔页" in report
