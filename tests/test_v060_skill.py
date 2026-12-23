# -*- coding: utf-8 -*-
"""v0.6.0 子项5：DSH 侧 skill。

DSH 项目级 skill 约定（读自安装包 dsh-skill-filesystem 的文档）：
 扫描根 `<项目根>/.dsh/skills` 与 `<项目根>/.agents/skills`；
 2026-12-23：.dsh/skills 在本机被 Windows 权限拒绝访问，skill 迁至 .agents/skills（同一扫描约定，rank 200）；
  只认 `<root>/<name>/SKILL.md` 或 `<root>/<name>.md`，不认嵌套树；
  YAML frontmatter 必填 `name`（kebab-case）与 `description`。

本组用例锁定：skill 文件存在且位于被发现的路径、frontmatter 合法、
动作表与 `aal.proposal.OPS`／`FORBIDDEN` 一致（防止文档漂移）。
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from aal import proposal  # noqa: E402

SKILL = os.path.join(ROOT, ".agents", "skills", "aal-propose", "SKILL.md")


def _read():
    with open(SKILL, encoding="utf-8") as f:
        return f.read()


def _frontmatter(text):
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    assert m, "SKILL.md 必须以 YAML frontmatter 开头"
    got = {}
    for line in m.group(1).splitlines():
        if not line.strip():
            continue
        key, _, value = line.partition(":")
        got[key.strip()] = value.strip()
    return got


def test_skill_at_discovered_path():
    """项目级扫描根下，目录包形态 <root>/<name>/SKILL.md 存在。"""
    assert os.path.isfile(SKILL)
    rel = os.path.relpath(SKILL, ROOT).replace("\\", "/")
    assert rel == ".agents/skills/aal-propose/SKILL.md"


def test_frontmatter_valid():
    fm = _frontmatter(_read())
    name = fm.get("name", "")
    assert name == "aal-propose"
    assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name), name
    desc = fm.get("description", "")
    assert len(desc) >= 20, "description 须能说明何时用"
    assert "whenToUse" in fm or "whenToUse" in fm.keys()


def test_skill_lists_the_three_endpoints():
    text = _read()
    for ep in ("/api/snapshot", "/api/proposal", "/api/proposal/decide"):
        assert ep in text, ep


def test_skill_action_table_matches_module():
    """skill 里列出的白名单动作须与 proposal.OPS 完全一致。"""
    text = _read()
    listed = set(re.findall(r"^\|\s*`(spec/[a-z_]+|outline)`\s*\|", text, re.M))
    assert listed == set(proposal.OPS), (
        "skill 与 OPS 不一致：缺 %s，多 %s"
        % (sorted(set(proposal.OPS) - listed), sorted(listed - set(proposal.OPS))))


def test_skill_forbidden_list_matches_module():
    """被禁止的动作名须在 skill 中逐条点名（防绕过提示）。"""
    text = _read()
    for action in proposal.FORBIDDEN:
        assert action in text, "skill 未点名禁止动作：%s" % action


def test_skill_forbids_bypass_and_autonomy():
    text = _read()
    assert "人工审批" in text
    assert "不直接调编辑接口" in text
    assert "不调用 InDesign" in text
    assert "不生成正文" in text


def test_skill_allowed_to_reference_checker():
    """保护：skill 内不得出现自动批准或绕过审计的说明。"""
    text = _read()
    for bad in ("自动批准提案", "跳过审批", "直接覆盖 inputs"):
        assert bad not in text, bad
