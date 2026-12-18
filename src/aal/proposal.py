# -*- coding: utf-8 -*-
"""变更提案：外部协作方（DSH agent 或人）表达修改意图的唯一入口。

为什么要有提案
    agent 不得裸写页规格，也不得直接调编辑接口。它只能写一份提案文件，
    声明「基于哪个 revision、要改哪些对象、做什么动作」；由 AAL 校验、
    由人审批后，才落到副本上。

提案文件
    <workdir>\\提案\\提案-<id>.json

        {
          "schema_version": 1,
          "id": "20261218-a1b2c3d4",
          "author": "dsh-agent",
          "created_at": "2026-12-18T15:20:00+0800",
          "base_revision": 3,
          "reason": "第二节标题与大纲不一致",
          "ops": [
            {"action": "spec/text", "payload": {"page": "B-01", "block": 0,
                                                "item": 1, "text": "新标题"}}
          ],
          "status": "pending"
        }

动作白名单
    只允许映射到既有编辑能力的动作（`OPS`）。整份覆盖（`POST /api/spec`）、
    切换项目、建档、出件、校验一律不在白名单内——这些不是「改动内容」，
    而是「改变上下文或产物」，必须由人在工作台里做。

状态机
    pending → approved（已写回）／rejected（人拒）／stale（基线已变，须重算）
"""
import json
import os
import re
import time
import uuid

SCHEMA_VERSION = 1

STATUSES = ("pending", "approved", "rejected", "stale")

# 允许的动作 → 目标路由与必填字段。payload 直接就是该路由的请求体。
OPS = {
    "spec/block": {
        "route": "/api/spec/block",
        "required": ("page", "block"),
        "note": "块网格：col／span／row／rows 至少一项",
    },
    "spec/text": {
        "route": "/api/spec/text",
        "required": ("page", "block", "text"),
        "note": "块文字：items[].text 或 caption",
    },
    "spec/page": {
        "route": "/api/spec/page",
        "required": ("page", "action"),
        "note": "页计划：duplicate／remove／move",
    },
    "spec/page_type": {
        "route": "/api/spec/page_type",
        "required": ("page", "page_type"),
        "note": "换页型：A↔B",
    },
    "spec/split": {
        "route": "/api/spec/split",
        "required": ("page", "at_row"),
        "note": "拆页：按行号分界",
    },
    "spec/merge": {
        "route": "/api/spec/merge",
        "required": ("page", "with_page"),
        "note": "并页：仅相邻同节",
    },
    "spec/drag": {
        "route": "/api/spec/drag",
        "required": ("page", "block", "x", "y"),
        "note": "块拖拽：位置与尺寸",
    },
    "spec/section": {
        "route": "/api/spec/section",
        "required": ("page",),
        "note": "改挂节：需 section_id 或 section",
    },
    "outline": {
        "route": "/api/outline",
        "required": ("action",),
        "note": "大纲：rename_chapter／rename_section／move_chapter／move_section",
    },
}

# 明确禁止的动作及理由：给拒绝信息用，避免协作方反复试探。
FORBIDDEN = {
    "/api/spec": "整份覆盖页规格，绕过逐项校验与审批粒度",
    "/api/context": "切换项目上下文，会改变后续所有写入的目标",
    "/api/projects/create": "新建项目清单，属上下文变更",
    "/api/build": "出件，须人工在审批后执行",
    "/api/verify": "校验，须人工在出件后执行",
    "/api/notes": "整份覆盖批注，会丢失他人未提交的意见",
    "/api/spec/reset": "丢弃当前编辑副本，属破坏性操作",
}

ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
MAX_OPS = 50


class ProposalError(ValueError):
    pass


def proposal_dir(workdir):
    return os.path.join(workdir, "提案")


def proposal_path(workdir, pid):
    if not isinstance(pid, str) or not ID_RE.fullmatch(pid):
        raise ProposalError("提案 id 非法：%r（只允许字母、数字、点、下划线、连接号）" % pid)
    return os.path.join(proposal_dir(workdir), "提案-%s.json" % pid)


def new_id():
    return time.strftime("%Y%m%d") + "-" + uuid.uuid4().hex[:8]


def _require_str(obj, key, where, allow_empty=False):
    v = obj.get(key)
    if not isinstance(v, str):
        raise ProposalError("%s 的 %s 必须是字符串" % (where, key))
    if not allow_empty and not v.strip():
        raise ProposalError("%s 缺 %s" % (where, key))
    return v.strip()


def validate(proposal):
    """校验提案结构。只查结构与动作白名单，不查目标是否存在于页规格。

    目标是否存在要等审批时按当前页规格判——提案可能先于页规格变化写就。
    """
    if not isinstance(proposal, dict):
        raise ProposalError("提案必须是对象")
    if proposal.get("schema_version") != SCHEMA_VERSION:
        raise ProposalError("schema_version 只支持 %d，得到 %r"
                            % (SCHEMA_VERSION, proposal.get("schema_version")))
    pid = proposal.get("id")
    if not isinstance(pid, str) or not ID_RE.fullmatch(pid):
        raise ProposalError("提案 id 非法：%r" % (pid,))
    _require_str(proposal, "author", "提案")
    _require_str(proposal, "created_at", "提案")
    rev = proposal.get("base_revision")
    if not isinstance(rev, int) or isinstance(rev, bool) or rev < 0:
        raise ProposalError("base_revision 必须是非负整数，得到 %r" % (rev,))
    status = proposal.get("status", "pending")
    if status not in STATUSES:
        raise ProposalError("status 非法：%r（%s）" % (status, "／".join(STATUSES)))
    ops = proposal.get("ops")
    if not isinstance(ops, list) or not ops:
        raise ProposalError("ops 必须是非空数组")
    if len(ops) > MAX_OPS:
        raise ProposalError("ops 最多 %d 条，得到 %d 条" % (MAX_OPS, len(ops)))
    for i, op in enumerate(ops):
        _check_op(i, op)
    return True


def _check_op(i, op):
    where = "ops[%d]" % i
    if not isinstance(op, dict):
        raise ProposalError("%s 必须是对象" % where)
    action = op.get("action")
    if not isinstance(action, str) or not action.strip():
        raise ProposalError("%s 缺 action" % where)
    action = action.strip()
    if action in FORBIDDEN:
        raise ProposalError("%s 动作被禁止：%s（%s）" % (where, action, FORBIDDEN[action]))
    if action not in OPS:
        raise ProposalError("%s 动作不在白名单：%r（可用 %s）"
                            % (where, action, "／".join(sorted(OPS))))
    payload = op.get("payload")
    if not isinstance(payload, dict):
        raise ProposalError("%s 的 payload 必须是对象" % where)
    for key in OPS[action]["required"]:
        if key not in payload or payload[key] in (None, ""):
            raise ProposalError("%s（%s）缺字段 %s" % (where, action, key))
    if action == "spec/section" and not (payload.get("section_id") or payload.get("section")):
        raise ProposalError("%s（spec/section）需 section_id 或 section" % where)
    if action == "spec/page":
        act = str(payload.get("action") or "").strip()
        if act not in ("duplicate", "remove", "move"):
            raise ProposalError("%s（spec/page）action 只支持 duplicate／remove／move，得到 %r"
                                % (where, act))
    if action == "outline":
        act = str(payload.get("action") or "").strip()
        allowed = ("rename_chapter", "rename_section", "move_chapter", "move_section")
        if act not in allowed:
            raise ProposalError("%s（outline）action 只支持 %s，得到 %r"
                                % (where, "／".join(allowed), act))
    return True


def build(author, base_revision, ops, reason="", pid=None, created_at=None):
    """构造一份待审提案；不落盘。"""
    proposal = {
        "schema_version": SCHEMA_VERSION,
        "id": pid or new_id(),
        "author": author,
        "created_at": created_at or time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "base_revision": base_revision,
        "reason": reason or "",
        "ops": ops,
        "status": "pending",
    }
    validate(proposal)
    return proposal


def load(workdir, pid):
    path = proposal_path(workdir, pid)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except OSError as e:
        raise ProposalError("读提案失败：%s" % e) from None
    except ValueError as e:
        raise ProposalError("提案不是合法 JSON：%s" % e) from None
    validate(data)
    return data


def save(workdir, proposal):
    """原子写提案；不覆盖不同 id 的既有文件。"""
    validate(proposal)
    path = proposal_path(workdir, proposal["id"])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(proposal, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    return path


def list_all(workdir):
    """列出全部提案，按 created_at 倒序；坏件单独报出，不打断整表。"""
    d = proposal_dir(workdir)
    items, bad = [], []
    if not os.path.isdir(d):
        return {"items": items, "bad": bad}
    for name in sorted(os.listdir(d)):
        if not name.startswith("提案-") or not name.endswith(".json"):
            continue
        p = os.path.join(d, name)
        try:
            with open(p, encoding="utf-8") as f:
                data = json.load(f)
            validate(data)
        except (OSError, ValueError, ProposalError) as e:
            bad.append({"file": name, "error": str(e)})
            continue
        items.append(data)
    items.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
    return {"items": items, "bad": bad}
