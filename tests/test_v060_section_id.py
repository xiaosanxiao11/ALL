# -*- coding: utf-8 -*-
"""页规格迁移 section_id：批量迁移、页序不变、错误引用可判。"""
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

from aal import docdoc, pagespec, theme  # noqa: E402

OUTLINE_JSON = os.path.join(ROOT, "inputs", "样本_滨海新区中试基地", "00_目录大纲.json")
SPEC_M1 = os.path.join(ROOT, "inputs", "页规格", "spec-m1.json")


@pytest.fixture(scope="module", autouse=True)
def load_theme():
    theme.load_tokens()


@pytest.fixture
def workdir():
    p = Path(ROOT) / "outputs" / "_测试临时" / ("secid-" + uuid.uuid4().hex[:10])
    p.mkdir(parents=True)
    try:
        yield p
    finally:
        shutil.rmtree(p, ignore_errors=True)


def _migrate():
    return _load("迁移节引用.py", "aal_migrate_secid")


def test_migrate_adds_section_id(workdir):
    mod = _migrate()
    spec = pagespec.load(SPEC_M1)
    out, report = mod.migrate(spec, docdoc.parse_outline(OUTLINE_JSON))
    for sh in out["sheets"]:
        assert sh.get("section_id"), "%s 缺 section_id" % sh["id"]
        assert sh["section_id"].startswith("sec-")
    assert report["migrated"] == len(out["sheets"])


def test_migrate_keeps_section_number(workdir):
    """迁移是加法：保留原 section 编号，便于回查与过渡期并存校验。"""
    mod = _migrate()
    spec = pagespec.load(SPEC_M1)
    out, _ = mod.migrate(spec, docdoc.parse_outline(OUTLINE_JSON))
    for sh in out["sheets"]:
        assert sh.get("section"), "%s 丢了 section 编号" % sh["id"]


def test_migrate_keeps_document_order(workdir):
    mod = _migrate()
    spec = pagespec.load(SPEC_M1)
    outline = docdoc.parse_outline(OUTLINE_JSON)
    before = [p["id"] for p in docdoc.build(spec, outline)["pages"]]
    out, _ = mod.migrate(spec, outline)
    pagespec.validate(out)
    after = [p["id"] for p in docdoc.build(out, outline)["pages"]]
    assert before == after, "迁移后文档页序变化：%s → %s" % (before, after)


def test_migrate_is_idempotent(workdir):
    mod = _migrate()
    spec = pagespec.load(SPEC_M1)
    outline = docdoc.parse_outline(OUTLINE_JSON)
    once, _ = mod.migrate(spec, outline)
    twice, report = mod.migrate(once, outline)
    assert report["migrated"] == 0, "二次迁移不应再改"
    assert once["sheets"] == twice["sheets"]


def test_migrate_rejects_unknown_section(workdir):
    mod = _migrate()
    spec = pagespec.load(SPEC_M1)
    spec["sheets"][0]["section"] = "9.99"
    with pytest.raises(ValueError):
        mod.migrate(spec, docdoc.parse_outline(OUTLINE_JSON))


def test_migrate_cli_writes_new_file(workdir):
    out = workdir / "spec-迁移.json"
    r = subprocess.run(
        [sys.executable, "-X", "utf8", os.path.join(ROOT, "scripts", "迁移节引用.py"),
         SPEC_M1, OUTLINE_JSON, str(out)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    got = json.loads(out.read_text(encoding="utf-8"))
    assert all(sh.get("section_id") for sh in got["sheets"])
    # 原文件不得被改动
    orig = json.loads(Path(SPEC_M1).read_text(encoding="utf-8"))
    assert all("section_id" not in sh for sh in orig["sheets"]), "原输入件被改写"


def test_build_rejects_inconsistent_section_id(workdir):
    spec = pagespec.load(SPEC_M1)
    spec["sheets"][0]["section_id"] = "sec-9.99"
    with pytest.raises(ValueError):
        docdoc.build(spec, docdoc.parse_outline(OUTLINE_JSON))


def test_build_accepts_section_id_only(workdir):
    """只写 section_id、不写编号，也应能落位。"""
    spec = pagespec.load(SPEC_M1)
    outline = docdoc.parse_outline(OUTLINE_JSON)
    for sh in spec["sheets"]:
        for ch in outline["chapters"]:
            for sec in ch["sections"]:
                if sec["no"] == sh.get("section"):
                    sh["section_id"] = sec["id"]
        sh.pop("section", None)
    built = docdoc.build(spec, outline)
    ids = [p["id"] for p in built["pages"] if p.get("page_type") == "content"]
    assert ids == ["A-01", "A-02"], ids


def _server(workdir, spec):
    mod = _load("..\\src\\aal_ui\\server.py", "srv_sec_" + uuid.uuid4().hex[:8])
    spec_path = workdir / "spec.json"
    spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    from aal.project import ProjectContext
    mod.STATE = ProjectContext(
        name="节引用测试", spec=str(spec_path), outline=OUTLINE_JSON,
        tokens=os.path.join(ROOT, "inputs", "令牌", "tokens.json"),
        workdir=str(workdir), notes="", manifest="", workspace_root=ROOT)
    return mod


def test_set_section_by_id(workdir):
    spec = pagespec.load(SPEC_M1)
    mod = _server(workdir, spec)
    res = mod.act_set_section({"page": "A-01", "section_id": "sec-1.3"})
    assert res["ok"] is True
    new = json.loads((workdir / "spec-编辑后.json").read_text(encoding="utf-8"))
    sh = next(x for x in new["sheets"] if x["id"] == "A-01")
    assert sh["section_id"] == "sec-1.3"
    assert sh["section"] == "1.3"
    assert sh["title"] == "产业基础"


def test_set_section_rejects_unknown_id(workdir):
    mod = _server(workdir, pagespec.load(SPEC_M1))
    with pytest.raises(ValueError):
        mod.act_set_section({"page": "A-01", "section_id": "sec-9.99"})


def test_set_section_rejects_mismatch(workdir):
    mod = _server(workdir, pagespec.load(SPEC_M1))
    with pytest.raises(ValueError):
        mod.act_set_section({"page": "A-01", "section_id": "sec-1.3", "section": "1.2"})


def _load(name, modname):
    p = os.path.join(ROOT, "scripts", name)
    spec = importlib.util.spec_from_file_location(modname, p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
