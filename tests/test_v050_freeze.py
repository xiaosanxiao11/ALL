# -*- coding: utf-8 -*-
"""v0.5.0：冻结版检测——冻结清单记录 SHA-256，事后改动／删除必须报 ERR。"""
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


@pytest.fixture
def workdir():
    p = Path(ROOT) / "outputs" / "_测试临时" / ("freeze-" + uuid.uuid4().hex[:10])
    p.mkdir(parents=True)
    try:
        yield p
    finally:
        shutil.rmtree(p, ignore_errors=True)


def _run(*args):
    return subprocess.run(
        [sys.executable, "-X", "utf8", os.path.join(ROOT, "scripts", "冻结版.py")]
        + [str(a) for a in args],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)


def _deliverable(workdir):
    d = workdir / "交付"
    d.mkdir()
    (d / "方案.indd").write_bytes(b"fake-indd-content")
    (d / "方案.pdf").write_bytes(b"%PDF-1.4 fake")
    (d / "校验报告.md").write_text("# 报告\nERR 0 条\n", encoding="utf-8")
    return d


def test_freeze_then_verify_passes(workdir):
    d = _deliverable(workdir)
    manifest = workdir / "冻结清单.json"
    r = _run("freeze", d, manifest, "--note", "首次定稿")
    assert r.returncode == 0, r.stdout + r.stderr
    data = json.loads(manifest.read_text(encoding="utf-8"))
    assert data["schema_version"] == 1
    assert len(data["files"]) == 3
    assert all(len(f["sha256"]) == 64 for f in data["files"])

    report = workdir / "报告.md"
    r = _run("verify", d, manifest, report)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "ERR 0 条" in report.read_text(encoding="utf-8")


def test_freeze_verify_detects_modified_byte(workdir):
    d = _deliverable(workdir)
    manifest = workdir / "冻结清单.json"
    assert _run("freeze", d, manifest).returncode == 0
    with open(d / "方案.pdf", "ab") as f:
        f.write(b"x")
    report = workdir / "报告-改动.md"
    r = _run("verify", d, manifest, report)
    assert r.returncode != 0, "冻结后被改动仍判通过"
    text = report.read_text(encoding="utf-8")
    # 表头恒含「ERR %d 条」，不能只判 ERR 二字；须判到具体 ERR 条目。
    assert "冻结后被改动：方案.pdf" in text
    assert "> ERR 1 条；警告 0 条。" in text


def test_freeze_verify_detects_missing_file(workdir):
    d = _deliverable(workdir)
    manifest = workdir / "冻结清单.json"
    assert _run("freeze", d, manifest).returncode == 0
    (d / "方案.indd").unlink()
    report = workdir / "报告-缺失.md"
    r = _run("verify", d, manifest, report)
    assert r.returncode != 0, "冻结文件缺失仍判通过"
    text = report.read_text(encoding="utf-8")
    assert "冻结文件缺失：方案.indd" in text
    assert "冻结后被改动" not in text, "只删了文件，不应报改动"


def test_freeze_verify_warns_on_extra_file(workdir):
    d = _deliverable(workdir)
    manifest = workdir / "冻结清单.json"
    assert _run("freeze", d, manifest).returncode == 0
    (d / "后来加的.txt").write_text("x", encoding="utf-8")
    report = workdir / "报告-新增.md"
    r = _run("verify", d, manifest, report)
    assert r.returncode == 0, "新增文件不应判 ERR"
    text = report.read_text(encoding="utf-8")
    # 表头恒含「警告 %d 条」，须判到具体警告条目。
    assert "存在未纳入冻结清单的文件：后来加的.txt" in text
    assert "> ERR 0 条；警告 1 条。" in text


def test_freeze_refuses_to_overwrite_existing_manifest(workdir):
    d = _deliverable(workdir)
    manifest = workdir / "冻结清单.json"
    assert _run("freeze", d, manifest).returncode == 0
    before = manifest.read_bytes()
    r = _run("freeze", d, manifest)
    assert r.returncode != 0, "已存在的冻结清单被覆盖"
    assert manifest.read_bytes() == before


def test_freeze_verify_reports_missing_manifest(workdir):
    d = _deliverable(workdir)
    report = workdir / "报告-无清单.md"
    r = _run("verify", d, workdir / "不存在.json", report)
    assert r.returncode != 0
    text = report.read_text(encoding="utf-8")
    assert "冻结清单不可读或格式不符：%s" % (workdir / "不存在.json") in text
