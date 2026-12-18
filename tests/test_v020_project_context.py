# -*- coding: utf-8 -*-
"""v0.2.0 项目上下文对象：清单载入、路径边界、令牌环境与工作台切换。"""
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

from aal import project, theme  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def load_theme():
    theme.load_tokens()
    yield
    theme.load_tokens()


@pytest.fixture
def workdir():
    p = Path(ROOT) / "outputs" / "_测试临时" / ("project-" + uuid.uuid4().hex[:10])
    p.mkdir(parents=True)
    try:
        yield p
    finally:
        shutil.rmtree(p, ignore_errors=True)


def _rel(path):
    return os.path.relpath(str(path), ROOT).replace("\\", "/")


def _write_manifest(workdir, name="另一个项目", tokens=None):
    work = workdir / "work"
    work.mkdir(exist_ok=True)
    manifest = workdir / "project.json"
    data = {
        "schema_version": 1,
        "name": name,
        "spec": "inputs/页规格/spec-ch2-B.json",
        "outline": "inputs/样本_滨海新区中试基地/00_目录大纲.md",
        "tokens": tokens or "inputs/令牌/tokens.json",
        "workdir": _rel(work),
        "notes": _rel(work / "批注.json"),
    }
    manifest.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest, work


def _load_server(modname):
    p = os.path.join(ROOT, "src", "aal_ui", "server.py")
    spec = importlib.util.spec_from_file_location(modname, p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------- 1. 清单载入 ----
def test_default_context_loads_from_project_json(monkeypatch):
    monkeypatch.delenv("AAL_PROJECT", raising=False)
    ctx = project.ProjectContext.load(workspace_root=ROOT)
    assert ctx.name == "滨海新区中试基地"
    assert ctx.manifest == os.path.join(ROOT, "project.json")
    assert ctx.spec == os.path.join(ROOT, "inputs", "页规格", "spec-ch2-B.json")
    assert ctx.outline == os.path.join(ROOT, "inputs", "样本_滨海新区中试基地", "00_目录大纲.json")
    assert ctx.tokens == os.path.join(ROOT, "inputs", "令牌", "tokens.json")


def test_new_project_manifest_loads_without_code_change(workdir):
    manifest, work = _write_manifest(workdir, name="另一个项目")
    ctx = project.ProjectContext.load(manifest, workspace_root=ROOT)
    assert ctx.name == "另一个项目"
    assert ctx.workdir == str(work)
    assert ctx.notes == str(work / "批注.json")
    assert ctx.manifest == str(manifest)


def test_context_rejects_path_escape_and_missing_file(workdir):
    manifest, _work = _write_manifest(workdir)
    data = json.loads(manifest.read_text(encoding="utf-8"))
    bad = dict(data, tokens="../越出工作区.json")
    manifest.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(project.ProjectError, match="越出工作区"):
        project.ProjectContext.load(manifest, workspace_root=ROOT)
    bad = dict(data, spec="inputs/页规格/不存在.json")
    manifest.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(project.ProjectError, match="不存在"):
        project.ProjectContext.load(manifest, workspace_root=ROOT)


# ---------------------------------------------------------- 2. 令牌环境 ----
def test_theme_load_tokens_honors_aal_tokens_env(workdir, monkeypatch):
    orig_body = theme.Tokens.load().size["body"]
    tokens = json.loads(Path(ROOT, "inputs", "令牌", "tokens.json").read_text(encoding="utf-8"))
    tokens["size"]["body"] = orig_body + 2.5
    alt = workdir / "tokens.json"
    alt.write_text(json.dumps(tokens, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv("AAL_TOKENS", str(alt))
    try:
        # 显式对象：路径由环境变量决定，不再依赖模块全局状态。
        assert theme.Tokens.load().size["body"] == pytest.approx(orig_body + 2.5)
        # 兼容层：load_tokens() 仍会把当前令牌指向该文件。
        theme.load_tokens()
        assert theme.SIZE["body"] == pytest.approx(orig_body + 2.5)
    finally:
        monkeypatch.delenv("AAL_TOKENS", raising=False)
        theme.load_tokens()
    assert theme.SIZE["body"] == pytest.approx(orig_body)


# ---------------------------------------------------------- 3. 工作台接入 ----
def test_server_loads_manifest_from_env_and_passes_tokens(workdir, monkeypatch):
    manifest, work = _write_manifest(workdir, name="环境清单项目")
    monkeypatch.setenv("AAL_PROJECT", _rel(manifest))
    srv = _load_server("aal_ui_server_context_env")
    assert srv.STATE.name == "环境清单项目"
    assert srv.STATE.workdir == str(work)
    assert srv.act_status({})["project"] == "环境清单项目"

    seen = {}

    class _Done:
        returncode = 0
        stdout = b"ok"
        stderr = b""

    def fake_run(cmd, **kwargs):
        seen["cmd"] = cmd
        seen["env"] = kwargs.get("env")
        return _Done()

    monkeypatch.setattr(srv.subprocess, "run", fake_run)
    code, out = srv._run("noop.py", [])
    assert (code, out) == (0, "ok")
    assert seen["env"]["AAL_TOKENS"] == srv.STATE.tokens


def test_server_act_set_context_loads_manifest(workdir, monkeypatch):
    monkeypatch.delenv("AAL_PROJECT", raising=False)
    srv = _load_server("aal_ui_server_context_switch")
    old_state = srv.STATE
    manifest, _work = _write_manifest(workdir, name="切换后的项目")
    try:
        res = srv.act_set_context({"manifest": _rel(manifest)})
        assert res["ok"] is True
        assert srv.STATE.name == "切换后的项目"
        assert res["state"]["project"] == "切换后的项目"
        with pytest.raises(ValueError):
            srv.act_set_context({})
    finally:
        srv.STATE = old_state
