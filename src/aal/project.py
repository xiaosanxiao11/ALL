# -*- coding: utf-8 -*-
"""显式项目上下文：项目入口路径、令牌与工作目录的唯一读取处。

清单为工作区根目录的 `project.json`（可用环境变量 `AAL_PROJECT` 指定别的清单）。
清单内路径一律相对工作区根，禁止绝对路径或越出工作区。

    {
      "schema_version": 1,
      "name": "项目名",
      "spec": "inputs\\页规格\\spec-....json",
      "outline": "inputs\\...\\00_目录大纲.md",
      "tokens": "inputs\\令牌\\tokens.json",
      "workdir": "outputs\\...",
      "notes": "outputs\\...\\批注.json"
    }
"""
from dataclasses import dataclass
import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PATH_FIELDS = ("spec", "outline", "tokens", "workdir", "notes")
FILE_FIELDS = ("spec", "outline", "tokens")


class ProjectError(ValueError):
    pass


def _inside(root, path):
    try:
        return os.path.commonpath([root, path]) == root
    except ValueError:
        return False


@dataclass(frozen=True)
class ProjectContext:
    """一份已校验的项目上下文；字段为工作区内绝对路径。"""

    name: str
    spec: str
    outline: str
    tokens: str
    workdir: str
    notes: str
    manifest: str
    workspace_root: str = PROJECT_ROOT

    @classmethod
    def load(cls, path=None, workspace_root=None):
        root = os.path.abspath(workspace_root or PROJECT_ROOT)
        raw_path = path or os.environ.get("AAL_PROJECT") or "project.json"
        manifest = os.path.abspath(
            raw_path if os.path.isabs(raw_path) else os.path.join(root, raw_path))
        if not _inside(root, manifest):
            raise ProjectError("项目上下文清单越出工作区：%s" % raw_path)
        try:
            with open(manifest, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError) as e:
            raise ProjectError("读项目上下文清单失败：%s（%s）" % (raw_path, e)) from None
        if not isinstance(data, dict):
            raise ProjectError("项目上下文清单必须是对象：%s" % raw_path)
        if data.get("schema_version") != 1:
            raise ProjectError("项目上下文 schema_version 只支持 1，得到 %r"
                               % data.get("schema_version"))
        name = data.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ProjectError("项目上下文缺 name")
        resolved = {}
        for key in PATH_FIELDS:
            raw = data.get(key)
            if not isinstance(raw, str) or not raw.strip():
                raise ProjectError("项目上下文缺字段：%s" % key)
            if os.path.isabs(raw):
                raise ProjectError("%s 必须为工作区相对路径：%s" % (key, raw))
            p = os.path.abspath(os.path.join(root, raw))
            if not _inside(root, p):
                raise ProjectError("%s 越出工作区：%s" % (key, raw))
            resolved[key] = p
        for key in FILE_FIELDS:
            if not os.path.isfile(resolved[key]):
                raise ProjectError("%s 文件不存在：%s" % (key, resolved[key]))
        if os.path.exists(resolved["workdir"]) and not os.path.isdir(resolved["workdir"]):
            raise ProjectError("workdir 不是目录：%s" % resolved["workdir"])
        if os.path.isdir(resolved["notes"]):
            raise ProjectError("notes 不能是目录：%s" % resolved["notes"])
        return cls(name=name.strip(), manifest=manifest, workspace_root=root,
                   **resolved)


def create_manifest(manifest_path, data, workspace_root=None):
    """新建项目清单：不覆盖既有文件；先校验再原子落盘，返回已校验上下文。"""
    root = os.path.abspath(workspace_root or PROJECT_ROOT)
    raw = os.fspath(manifest_path)
    p = os.path.abspath(raw if os.path.isabs(raw) else os.path.join(root, raw))
    if not _inside(root, p):
        raise ProjectError("项目清单越出工作区：%s" % raw)
    if os.path.splitext(p)[1].lower() != ".json":
        raise ProjectError("项目清单必须是 .json：%s" % raw)
    if os.path.exists(p):
        raise ProjectError("项目清单已存在，拒绝覆盖：%s" % raw)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        ProjectContext.load(tmp, workspace_root=root)
        os.replace(tmp, p)
    except Exception:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    return ProjectContext.load(p, workspace_root=root)
