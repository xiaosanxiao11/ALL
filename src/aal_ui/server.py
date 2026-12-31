# -*- coding: utf-8 -*-
r"""AAL 工作台后端：为独立窗口提供「生成 → 修改 → 并入」三段式接口。

设计
    只做编排，不重复实现排版逻辑：页规格解析、预览渲染、出件、校验全部复用
    `src\aal\` 与 `scripts\` 的既有实现，本模块只做 HTTP 包装与状态管理。

阶段与接口
    生成  POST /api/generate/preview   页规格 → 预览 HTML＋排布指标
          GET  /api/spec               读页规格
          POST /api/spec               存页规格
    修改  GET/POST /api/notes          批注读写
          POST /api/notes/apply       批注应用到页规格（复用 批注写回.py）
    并入  POST /api/build            出件（复用 aal.py build）
          POST /api/verify           校验（复用 aal.py verify）
          GET  /api/status           产物与日志状态
    操作日志 GET /api/audit/log        只读读取 outputs\_运行日志\审计.jsonl（S3-R4-A）
    历史     GET /api/history ＋ POST /api/spec/undo／redo／revert（S3-R4-C，快照栈）
    上下文 默认读工作区根 `project.json`（AAL_PROJECT 可覆盖）；POST /api/context
          {"manifest": "工作区相对路径"} 可切换项目上下文。

安全
    只绑 127.0.0.1；所有路径经 `_safe()` 限制在工作区内；不提供任意路径读写。
    `_safe(write=True)` 另拒 `inputs\`、`references\` 等只进不改目录。

并发与留痕
    页规格带 `revision`（同目录 `.rev.json` 侧车，外部改动按内容哈希自增）；
    写入方带上 `revision` 时，不符即 409，避免基于陈旧内容的覆盖。
    每次写操作追加一行到 `outputs\_运行日志\审计.jsonl`：时间、操作、目标、
    修订号前后值、结果。
"""
import copy
import difflib
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import traceback
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

# 本文件位于 src\aal_ui\，向上两级才是工作区根（只上一级会得到 src）。
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from 批注服务 import validate as validate_notes  # noqa: E402
from aal import docdoc, pagespec, proposal as proposal_mod, theme  # noqa: E402
from aal import outline as outline_mod
from aal.project import ProjectContext, create_manifest  # noqa: E402

PY = sys.executable
UI_DIR = os.path.join(ROOT, "src", "aal_ui")
OUTPUTS = os.path.join(ROOT, "outputs")
LOGS = os.path.join(OUTPUTS, "_运行日志")
ICON_PATH = os.path.join(ROOT, "assets", "brand", "final", "AAL.ico")
WINDOW_TITLE = "AutoAtlasLayout"
REV_SUFFIX = ".rev.json"
AUDIT_LOG = os.path.join(LOGS, "审计.jsonl")
AUDIT_LOCK = threading.Lock()
# 只进不改的目录：写接口一律拒绝（AGENTS.md 硬约束 4、9）。
NO_WRITE_DIRS = ("inputs", "references")

# 工作台状态：显式项目上下文；默认读项目根 project.json，可用 AAL_PROJECT 换清单。
STATE = ProjectContext.load(workspace_root=ROOT)
LOCK = threading.Lock()


_TOKEN_CACHE = {}


def tokens_of(manifest=None):
    """取指定项目清单的令牌对象（带缓存）。

    显式传参的入口：排版与校验一律用它，不再依赖 theme 的进程全局值，
    这样同一进程切换项目时不会把上一个项目的字号／网格带到下一个。
    """
    path = os.path.abspath(manifest or STATE.tokens)
    hit = _TOKEN_CACHE.get(path)
    if hit is None:
        hit = theme.Tokens.load(path)
        _TOKEN_CACHE[path] = hit
    return hit


def _safe(path, must_exist=False, write=False):
    """限定在工作区内，防目录穿越；write=True 时另拒只进不改的目录。"""
    if not path:
        raise ValueError("空路径")
    p = os.path.abspath(path if os.path.isabs(path) else os.path.join(ROOT, path))
    if not (p == ROOT or p.startswith(ROOT + os.sep)):
        raise ValueError("越出工作区：%s" % path)
    if write:
        for name in NO_WRITE_DIRS:
            base = os.path.join(ROOT, name)
            if p == base or p.startswith(base + os.sep):
                raise ValueError("只读目录，拒绝写入：%s" % _rel(p))
    if must_exist and not os.path.exists(p):
        raise ValueError("不存在：%s" % path)
    return p


def _rel(p):
    try:
        return os.path.relpath(p, ROOT)
    except ValueError:
        return p


def _context_state():
    return {
        "project": STATE.name,
        "manifest": _rel(STATE.manifest),
        "spec": _rel(STATE.spec),
        "outline": _rel(STATE.outline),
        "tokens": _rel(STATE.tokens),
        "workdir": _rel(STATE.workdir),
        "notes": _rel(STATE.notes),
    }


def _run(script, args, timeout=600):
    """跑 scripts 下的脚本，返回 (code, out)。"""
    cmd = [PY, "-X", "utf8", os.path.join(ROOT, "scripts", script)] + args
    env = os.environ.copy()
    env["AAL_TOKENS"] = STATE.tokens
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, timeout=timeout, env=env)
    out = (r.stdout or b"").decode("utf-8", "replace")
    err = (r.stderr or b"").decode("utf-8", "replace")
    return r.returncode, (out + ("\n" + err if err.strip() else "")).strip()


def _read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default if default is not None else {}


def _write_json(path, obj):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


class Conflict(Exception):
    """修订号不符：客户端基于陈旧内容写入。"""


def _file_sha(path):
    """文件内容哈希前 16 位；读不到返回空串。"""
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()[:16]
    except OSError:
        return ""


def _rev_state(path, detect_external=True):
    """读某文件的修订状态 {revision, sha}。

    detect_external=True 时，内容哈希与侧车记录不符即视为外部改动，修订号 +1；
    刚写完文件、侧车尚未更新时须传 False，否则会重复计数。
    """
    meta = _read_json(path + REV_SUFFIX, {})
    rev = meta.get("revision")
    if not isinstance(rev, int) or isinstance(rev, bool) or rev < 0:
        rev = 0
    sha = _file_sha(path)
    if detect_external and meta.get("sha") and sha and meta["sha"] != sha:
        rev += 1
    return {"revision": rev, "sha": sha}


def _rev_bump(path):
    """写入后递增修订号并记下新内容哈希，返回新修订号。"""
    new = _rev_state(path, detect_external=False)["revision"] + 1
    _write_json(path + REV_SUFFIX, {"revision": new, "sha": _file_sha(path)})
    return new


def _guard_revision(body, path, current=None):
    """请求体带 revision 时校验；不带则放行（编辑接口在锁内读改写，不产生陈旧）。"""
    if not isinstance(body, dict) or "revision" not in body:
        return None
    want = body.get("revision")
    if not isinstance(want, int) or isinstance(want, bool):
        raise ValueError("revision 必须是整数")
    cur = _rev_state(path)["revision"] if current is None else current
    if want != cur:
        raise Conflict("修订号不符：请求基于 revision=%s，当前为 %s；请重新读取后再写"
                       % (want, cur))
    return cur


_AUDIT_CTX = threading.local()


def _proposal_scope(pid):
    """把提案 id 绑到当前线程的审计上下文。

    提案写回时会调既有 `act_*`，那些函数各自 `_audit` 却不认识提案；
    用线程局部作用域把 id 传下去，写回产生的每一行审计都能归到同一提案。
    返回 (old, new) 供调用方复原。
    """
    old = getattr(_AUDIT_CTX, "proposal_id", None)
    _AUDIT_CTX.proposal_id = pid
    return old, pid


def _proposal_unscope(old):
    _AUDIT_CTX.proposal_id = old


def _audit(action, target=None, rev_before=None, rev_after=None,
           ok=True, error=None, actor=None, proposal_id=None, phase=None,
           page=None):
    """追加一行审计记录；审计自身失败只告警，不反转已完成的写入。

    `proposal_id` 显式给出时用它，否则取当前线程的提案作用域；
    两者都没有则该字段不出现（普通编辑不挂提案）。
    `page` 给出时写入页号（S3-R4-A，仅页规格编辑等可按页定位的操作带）。
    """
    pid = proposal_id or getattr(_AUDIT_CTX, "proposal_id", None)
    rec = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "actor": actor or "workbench",
        "action": action,
        "target": target,
        "revision_before": rev_before,
        "revision_after": rev_after,
        "ok": bool(ok),
    }
    if pid:
        rec["proposal_id"] = pid
    if phase:
        rec["phase"] = phase
    if page:
        rec["page"] = str(page)
    if error:
        rec["error"] = str(error)[:500]
    try:
        os.makedirs(LOGS, exist_ok=True)
        with AUDIT_LOCK:
            with open(AUDIT_LOG, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError as e:
        print("审计写入失败：%s" % e, file=sys.stderr)


def _spec_copy_path():
    """页规格编辑副本路径；workdir 落在只读目录时直接拒绝。"""
    p = _safe(os.path.join(STATE.workdir, "spec-编辑后.json"), write=True)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return p


def _save_spec_copy(new_spec, action, body=None, page=None):
    """写页规格编辑副本：先校验修订号，再落盘、递增、切换 STATE 并留痕。"""
    global STATE
    src = STATE.spec
    if body is not None:
        cur = _rev_state(src)["revision"]
        try:
            _guard_revision(body, src, cur)
        except (Conflict, ValueError) as e:
            _audit(action, target=_rel(src), rev_before=cur, ok=False, error=e,
                   page=page)
            raise
    out_path = _spec_copy_path()
    before = _rev_state(out_path)["revision"] if os.path.exists(out_path) else 0
    prev_spec = STATE.spec
    prev_content = _read_text(prev_spec)
    prev_rev = _rev_state(prev_spec)["revision"]
    _write_json(out_path, new_spec)
    after = _rev_bump(out_path)
    STATE = replace(STATE, spec=out_path)
    _history_record(action, page, body, prev_content, prev_rev, _rel(prev_spec),
                    out_path, after, _read_text(out_path))
    _audit(action, target=_rel(out_path), rev_before=before, rev_after=after,
           page=page)
    return out_path, after


HISTORY_LIMIT = 50          # 撤销栈最多保留的操作步数（S3-R4-C）


def _history_dir(write=False):
    """历史快照目录：项目 workdir\\历史（不写 inputs／references）。"""
    return _safe(os.path.join(STATE.workdir, "历史"), write=write)


def _history_index_path():
    return os.path.join(_history_dir(), "索引.json")


def _load_history():
    data = _read_json(_history_index_path(), None)
    if not isinstance(data, dict):
        return None
    if not isinstance(data.get("states"), list) or not isinstance(data.get("ops"), list):
        return None
    if not data["states"]:
        return None
    return data


def _save_history(idx):
    d = _history_dir(write=True)
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "索引.json")
    tmp = path + ".tmp"
    _write_json(tmp, idx)
    os.replace(tmp, path)


def _history_content(idx, state_index):
    st = idx["states"][state_index]
    fn = st.get("file") if isinstance(st, dict) else None
    p = os.path.join(_history_dir(), fn or "")
    if not fn or not os.path.isfile(p):
        raise ValueError("历史快照缺失：状态 %s" % state_index)
    return _read_text(p)


def _history_write_state(idx, content):
    d = _history_dir(write=True)
    os.makedirs(d, exist_ok=True)
    nid = int(idx.get("next_id", 0)) + 1
    idx["next_id"] = nid
    name = "状态-%04d.json" % nid
    with open(os.path.join(d, name), "w", encoding="utf-8") as f:
        f.write(content)
    return {"file": name,
            "sha": hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]}


def _read_json_text(text):
    try:
        val = json.loads(text) if text else {}
    except ValueError:
        return {}
    return val if isinstance(val, dict) else {}


_HISTORY_KIND = {
    "spec/block": "geometry", "spec/drag": "geometry", "spec/text": "text",
    "spec/page": "page", "spec/page_type": "page", "spec/split": "page",
    "spec/merge": "page", "spec/section": "page", "spec/reset": "reset",
    "notes/apply": "notes",
}


def _hs_sheet(spec, page_id):
    for sh in (spec or {}).get("sheets", []):
        if sh.get("id") == page_id:
            return sh
    return None


def _hs_cut(s, n=60):
    s = str(s if s is not None else "").replace("\n", " ").strip()
    return s if len(s) <= n else s[:n] + "…"


def _hs_text_of_block(blk, item=None):
    if not isinstance(blk, dict):
        return ""
    items = blk.get("items")
    if isinstance(items, list) and items:
        i = item if isinstance(item, int) and 0 <= item < len(items) else 0
        return str((items[i] or {}).get("text") or "")
    if blk.get("caption") is not None:
        return str(blk.get("caption") or "")
    return str(blk.get("text") or "")


def _history_op(action, page, body, before, after):
    """由写前／写后规格生成用户可读摘要与 Agents 可读 detail（S3-R4-C）。"""
    body = body if isinstance(body, dict) else {}
    kind = _HISTORY_KIND.get(action, "other")
    detail = {"page": page}
    summary = action
    hints = {}
    if action in ("spec/block", "spec/drag"):
        page = page or str(body.get("page") or "")
        detail["page"] = page
        bi = body.get("block")
        sh_b, sh_a = _hs_sheet(before, page), _hs_sheet(after, page)
        blocks_b = (sh_b or {}).get("blocks") or []
        blocks_a = (sh_a or {}).get("blocks") or []
        verb = "移动块" if action == "spec/drag" else "改块网格"
        summary = "%s %s" % (verb, page)
        if isinstance(bi, int) and 0 <= bi < len(blocks_a):
            bb = blocks_b[bi] if bi < len(blocks_b) else {}
            ba = blocks_a[bi]
            changed = {}
            for k in ("col", "span", "row", "rows", "vband"):
                if bb.get(k) != ba.get(k):
                    changed[k] = [bb.get(k), ba.get(k)]
            detail.update({"block": bi, "role": ba.get("role"), "changed": changed,
                           "changed_fields": sorted(changed)})
            if ba.get("role") == "figure":
                if "vband" in changed and len(changed) == 1:
                    summary = "改图框 %s·块%s（vband %s→%s）" % (
                        page, bi, changed["vband"][0], changed["vband"][1])
                elif changed:
                    summary = "改图框 %s·块%s（c%s+%s → c%s+%s）" % (
                        page, bi, bb.get("col"), bb.get("span"), ba.get("col"), ba.get("span"))
            elif changed:
                def _fmt(b):
                    g = "c%s+%s" % (b.get("col"), b.get("span"))
                    if b.get("row") is not None:
                        g += " r%s+%s" % (b.get("row"), b.get("rows", 1))
                    return g
                summary = "%s %s·块%s（%s → %s）" % (verb, page, bi, _fmt(bb), _fmt(ba))
        hints["content_untouched"] = True
    elif action == "spec/text":
        page = page or str(body.get("page") or "")
        detail["page"] = page
        sh_b, sh_a = _hs_sheet(before, page), _hs_sheet(after, page)
        blocks_b = (sh_b or {}).get("blocks") or []
        blocks_a = (sh_a or {}).get("blocks") or []
        bi = body.get("block")
        item = body.get("item") if isinstance(body.get("item"), int) else None
        old_t = new_t = ""
        if isinstance(bi, int) and 0 <= bi < len(blocks_a):
            bb = blocks_b[bi] if bi < len(blocks_b) else {}
            ba = blocks_a[bi]
            old_t = _hs_text_of_block(bb, item)
            new_t = _hs_text_of_block(ba, item)
            detail.update({"block": bi, "item": item, "role": ba.get("role"),
                           "before": _hs_cut(old_t), "after": _hs_cut(new_t)})
        summary = "改字 %s·块%s%s（“%s”→“%s”）" % (
            page, bi, ("·项%s" % item) if item is not None else "",
            _hs_cut(old_t, 24), _hs_cut(new_t, 24))
    elif action == "spec/page":
        page = page or str(body.get("page") or "")
        detail["page"] = page
        pa = str(body.get("action") or "")
        verb = {"duplicate": "复制页", "remove": "删除页", "move": "移动页"}.get(pa, "页计划")
        if pa == "move" and body.get("direction") in ("up", "down"):
            verb = "上移页" if body.get("direction") == "up" else "下移页"
        detail["page_action"] = pa
        summary = "%s %s" % (verb, page)
        if pa == "duplicate":
            ids_b = [s.get("id") for s in (before or {}).get("sheets", [])]
            ids_a = [s.get("id") for s in (after or {}).get("sheets", [])]
            new_ids = [i for i in ids_a if i not in ids_b]
            if new_ids:
                detail["result_page"] = new_ids[0]
                summary = "复制页 %s → %s" % (page, new_ids[0])
    elif action == "spec/page_type":
        page = page or str(body.get("page") or "")
        detail["page"] = page
        b = (_hs_sheet(before, page) or {}).get("page_type")
        a = (_hs_sheet(after, page) or {}).get("page_type")
        detail.update({"from": b, "to": a})
        summary = "换页型 %s %s→%s" % (page, b, a)
    elif action == "spec/split":
        page = page or str(body.get("page") or "")
        detail["page"] = page
        summary = "拆页 %s" % page
    elif action == "spec/merge":
        page = page or str(body.get("page") or "")
        detail["page"] = page
        if body.get("with_page"):
            detail["with_page"] = body.get("with_page")
        summary = "并页 %s%s" % (
            page, ("+" + str(body.get("with_page"))) if body.get("with_page") else "")
    elif action == "spec/section":
        page = page or str(body.get("page") or "")
        detail["page"] = page
        b = (_hs_sheet(before, page) or {}).get("section")
        a = (_hs_sheet(after, page) or {}).get("section")
        detail.update({"from": b, "to": a})
        if body.get("section_id"):
            detail["section_id"] = body.get("section_id")
        summary = "改节 %s %s→%s" % (page, b, a)
    elif action == "spec/reset":
        summary = "恢复原规格"
        detail = {}
    elif action == "notes/apply":
        pages_changed = []
        blocks_changed = 0
        for sh_a in (after or {}).get("sheets", []):
            sh_b = _hs_sheet(before, sh_a.get("id"))
            if sh_b != sh_a:
                pages_changed.append(sh_a.get("id"))
                if sh_b:
                    for x, y in zip(sh_b.get("blocks", []), sh_a.get("blocks", [])):
                        if x != y:
                            blocks_changed += 1
        detail = {"pages_changed": pages_changed, "blocks_changed": blocks_changed}
        summary = "应用批注（%s 页，%s 块变动）" % (len(pages_changed), blocks_changed)
    return kind, summary, detail, hints


def _history_record(action, page, body, prev_content, prev_rev, prev_spec_rel,
                    after_path, after_rev, after_content):
    """写成功后追加历史：状态快照＋操作摘要；失败只告警，不反转已完成的写入。"""
    try:
        idx = _load_history()
        if idx is not None:
            same = (idx.get("spec") == _rel(after_path)
                    and idx.get("current_revision") == prev_rev)
            if not same:
                idx = None
        if idx is None:
            d = _history_dir(write=True)
            os.makedirs(d, exist_ok=True)
            try:
                for fn in os.listdir(d):
                    if fn.startswith("状态-") and fn.endswith(".json"):
                        os.remove(os.path.join(d, fn))
            except OSError:
                pass
            idx = {"schema": 1, "next_id": 0, "spec": _rel(after_path),
                   "current_revision": prev_rev, "cursor": 0,
                   "states": [], "ops": []}
            idx["states"].append(_history_write_state(idx, prev_content))
        else:
            # 新编辑截断游标之后的 redo 分支
            for st in idx["states"][idx["cursor"] + 1:]:
                try:
                    os.remove(os.path.join(_history_dir(), st.get("file", "")))
                except OSError:
                    pass
            idx["states"] = idx["states"][:idx["cursor"] + 1]
            idx["ops"] = idx["ops"][:idx["cursor"]]
        kind, summary, detail, hints = _history_op(
            action, page, body, _read_json_text(prev_content),
            _read_json_text(after_content))
        after_state = _history_write_state(idx, after_content)
        idx["states"].append(after_state)
        op = {"id": after_state["file"].replace("状态-", "op-").replace(".json", ""),
              "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
              "action": action, "kind": kind, "page": page,
              "summary": summary, "detail": detail, "hints": hints,
              "revision_before": prev_rev, "revision_after": after_rev,
              "state_before": len(idx["states"]) - 2,
              "state_after": len(idx["states"]) - 1}
        pid = getattr(_AUDIT_CTX, "proposal_id", None)
        if pid:
            op["proposal_id"] = pid
        idx["ops"].append(op)
        idx["cursor"] = len(idx["ops"])
        idx["spec"] = _rel(after_path)
        idx["current_revision"] = after_rev
        overflow = len(idx["ops"]) - int(HISTORY_LIMIT)
        if overflow > 0:
            for st in idx["states"][:overflow]:
                try:
                    os.remove(os.path.join(_history_dir(), st.get("file", "")))
                except OSError:
                    pass
            idx["states"] = idx["states"][overflow:]
            idx["ops"] = idx["ops"][overflow:]
            idx["cursor"] = max(0, idx["cursor"] - overflow)
            for i, op in enumerate(idx["ops"]):
                op["state_before"] = i
                op["state_after"] = i + 1
        _save_history(idx)
    except Exception as e:  # noqa: BLE001
        print("历史记录失败：%s" % e, file=sys.stderr)


def _history_guard(idx, body, label):
    """恢复前守卫：请求 revision 与当前修订号、历史记录一致，且规格路径未切换。"""
    cur_path = STATE.spec
    cur_rev = _rev_state(cur_path)["revision"]
    if "revision" in body:
        want = body.get("revision")
        if not isinstance(want, int) or isinstance(want, bool):
            raise ValueError("revision 必须是整数")
        if want != cur_rev:
            raise Conflict("修订号不符：请求基于 revision=%s，当前为 %s；请重新读取后再写"
                           % (want, cur_rev))
    if _rel(cur_path) != idx.get("spec"):
        raise Conflict("历史对应当前页规格已切换，不能%s" % label)
    if cur_rev != idx.get("current_revision"):
        raise Conflict("修订号已变化（当前 %s，历史记录为 %s），可能有其他操作或协作者写入"
                       % (cur_rev, idx.get("current_revision")))
    return cur_path, cur_rev


def _history_restore(idx, target):
    """把状态 target 的快照写回当前生效规格并递增修订号；调用方已做守卫。"""
    cur_path = STATE.spec
    content = _history_content(idx, target)
    try:
        restored = json.loads(content)
    except ValueError:
        raise ValueError("历史快照不是有效 JSON") from None
    if not isinstance(restored, dict) or not restored.get("sheets"):
        raise ValueError("历史快照缺少 sheets")
    pagespec.validate(restored, tokens_of())
    cur_rev = _rev_state(cur_path)["revision"]
    _write_json(cur_path, restored)
    new_rev = _rev_bump(cur_path)
    idx["cursor"] = target
    idx["current_revision"] = new_rev
    _save_history(idx)
    resolved = pagespec.resolve(restored, tokens_of())
    warns = [w for pg in resolved for w in pg.get("warn", [])]
    return cur_path, cur_rev, new_rev, warns


def act_undo_spec(body):
    """历史栈撤销一步：仅当当前修订号仍等于历史当前修订号才允许；撤销后可重做。"""
    global STATE
    if body is not None and not isinstance(body, dict):
        raise ValueError("请求体必须是对象")
    body = body or {}
    idx = _load_history()
    if idx is None or idx.get("cursor", 0) <= 0:
        raise ValueError("没有可撤销的操作")
    cur_path, cur_rev = _history_guard(idx, body, "撤销")
    op = idx["ops"][idx["cursor"] - 1]
    cur_path, before, after, warns = _history_restore(idx, idx["cursor"] - 1)
    _audit("spec/undo", target=_rel(cur_path), rev_before=before, rev_after=after,
           page=op.get("page"))
    return {"ok": True, "undone": op.get("action"), "summary": op.get("summary"),
            "page": op.get("page"), "spec": _rel(cur_path), "revision": after,
            "cursor": idx["cursor"],
            "can_redo": idx["cursor"] < len(idx["ops"]), "warnings": warns}


def act_redo_spec(body):
    """历史栈重做一步：仅当当前修订号仍等于历史当前修订号才允许。"""
    global STATE
    if body is not None and not isinstance(body, dict):
        raise ValueError("请求体必须是对象")
    body = body or {}
    idx = _load_history()
    if idx is None or idx.get("cursor", 0) >= len(idx.get("ops", [])):
        raise ValueError("没有可重做的操作")
    cur_path, cur_rev = _history_guard(idx, body, "重做")
    cursor = idx["cursor"]
    op = idx["ops"][cursor]
    cur_path, before, after, warns = _history_restore(idx, cursor + 1)
    _audit("spec/redo", target=_rel(cur_path), rev_before=before, rev_after=after,
           page=op.get("page"))
    return {"ok": True, "redone": op.get("action"), "summary": op.get("summary"),
            "page": op.get("page"), "spec": _rel(cur_path), "revision": after,
            "cursor": idx["cursor"],
            "can_undo": idx["cursor"] > 0, "warnings": warns}


def act_revert_spec(body):
    """回到历史某一步（状态下标）：to=0 为初始态；守卫与撤销相同。"""
    global STATE
    if body is not None and not isinstance(body, dict):
        raise ValueError("请求体必须是对象")
    body = body or {}
    if "to" not in body:
        raise ValueError("缺 to（目标状态下标，0＝初始）")
    to = body.get("to")
    if not isinstance(to, int) or isinstance(to, bool):
        raise ValueError("to 必须是整数")
    idx = _load_history()
    if idx is None:
        raise ValueError("没有历史，不能回退")
    if to < 0 or to >= len(idx["states"]):
        raise ValueError("to 超出历史范围：0～%s" % (len(idx["states"]) - 1))
    old_cursor = idx.get("cursor", 0)
    if to == old_cursor:
        raise ValueError("已在该步，无需回退")
    cur_path, cur_rev = _history_guard(idx, body, "回退")
    if to < old_cursor:
        page = idx["ops"][to].get("page")
    else:
        page = idx["ops"][to - 1].get("page")
    cur_path, before, after, warns = _history_restore(idx, to)
    _audit("spec/revert", target=_rel(cur_path), rev_before=before, rev_after=after,
           page=page)
    return {"ok": True, "reverted_to": to, "from": old_cursor, "page": page,
            "spec": _rel(cur_path), "revision": after, "cursor": to,
            "can_undo": to > 0, "can_redo": to < len(idx["ops"]), "warnings": warns}


def act_history(params):
    """只读：历史摘要（用户语言 summary＋Agents detail）；新的在前。"""
    if params is not None and not isinstance(params, dict):
        raise ValueError("参数必须是对象")
    params = params or {}
    try:
        limit = int(params.get("limit", 50))
    except (TypeError, ValueError):
        raise ValueError("limit 必须是整数") from None
    if limit < 1 or limit > 200:
        raise ValueError("limit 须在 1～200 之间")
    idx = _load_history()
    if idx is None:
        return {"ok": True, "cursor": 0, "total": 0, "can_undo": False,
                "can_redo": False, "items": []}
    cursor = idx.get("cursor", 0)
    items = []
    for i, op in enumerate(idx["ops"]):
        it = dict(op)
        it["state_before"] = i
        it["state_after"] = i + 1
        it["undone"] = i >= cursor
        items.append(it)
    items = items[::-1][:limit]
    return {"ok": True, "cursor": cursor, "total": len(idx["ops"]),
            "can_undo": cursor > 0, "can_redo": cursor < len(idx["ops"]),
            "items": items}


# ---------------------------------------------------------------- 业务动作 --
def act_preview(body):
    """生成阶段：页规格 → 预览 HTML，返回指标。"""
    spec_path = _safe(body.get("spec") or STATE.spec, must_exist=True)
    out_dir = _safe(body.get("outdir") or os.path.join(STATE.workdir, "预览B"), write=True)
    os.makedirs(out_dir, exist_ok=True)
    # 交互预览默认只出 HTML＋排布指标（快速路径）；PDF 仅在显式 pdf=true 时生成。
    want_pdf = bool(body.get("pdf"))
    cmd_args = [spec_path, out_dir]
    if not want_pdf:
        cmd_args.append("--no-pdf")
    code, out = _run("生成预览.py", cmd_args)
    metrics = _read_json(os.path.join(out_dir, "排布指标.json"), {"pages": []})
    ok = code == 0
    _audit("preview/generate", target=_rel(out_dir), ok=ok,
           error=None if ok else "生成预览失败（退出码 %s）" % code)
    return {"ok": code == 0, "code": code, "log": out[-3000:],
            "html": _rel(os.path.join(out_dir, "预览.html")),
            "metrics": metrics, "pdf": want_pdf}


def act_notes_apply(body):
    """修改阶段：批注 → 应用到页规格副本并设为当前生效规格（不覆盖原输入）。"""
    global STATE
    spec_path = _safe(body.get("spec") or STATE.spec, must_exist=True)
    notes_path = _safe(body.get("notes") or STATE.notes, must_exist=True)
    out_spec = _safe(body.get("out") or os.path.join(STATE.workdir, "spec-批注后.json"),
                     write=True)
    diff_md = _safe(os.path.join(STATE.workdir, "批注差异.md"), write=True)
    code, out = _run("批注写回.py", [spec_path, notes_path, out_spec, diff_md])
    if code != 0:
        _audit("notes/apply", target=_rel(out_spec), ok=False,
               error="批注写回失败（退出码 %s）" % code)
        return {"ok": False, "code": code, "log": out[-3000:],
                "spec": _rel(out_spec), "applied": False,
                "diff": _read_text(diff_md) if os.path.exists(diff_md) else ""}
    try:
        applied = _read_json(out_spec, None)
        if not isinstance(applied, dict) or not applied.get("sheets"):
            raise ValueError("批注写回未生成有效页规格")
        pagespec.validate(applied, tokens_of())
    except Exception as e:  # noqa: BLE001
        _audit("notes/apply", target=_rel(out_spec), ok=False,
               error="批注写回结果校验失败：%s" % e)
        return {"ok": False, "code": 1, "log": (out[-2500:] + "\n" + str(e)).strip(),
                "spec": _rel(out_spec), "applied": False,
                "diff": _read_text(diff_md) if os.path.exists(diff_md) else ""}
    before = _rev_state(spec_path)["revision"]
    prev_content = _read_text(spec_path)
    after = _rev_bump(out_spec)
    STATE = replace(STATE, spec=out_spec)
    _history_record("notes/apply", None, body, prev_content, before,
                    _rel(spec_path), out_spec, after, _read_text(out_spec))
    _audit("notes/apply", target=_rel(out_spec), rev_before=before, rev_after=after)
    return {"ok": True, "code": 0, "log": out[-3000:],
            "spec": _rel(out_spec), "revision": after, "applied": True,
            "diff": _read_text(diff_md) if os.path.exists(diff_md) else ""}


def _open_directory(path):
    """用系统文件管理器打开目录；单独成函数便于测试替换。"""
    starter = getattr(os, "startfile", None)
    if starter is not None:
        starter(path)
        return
    subprocess.Popen(["xdg-open", path])


def act_open_output(body):
    """打开当前项目的产物目录：只允许 STATE.workdir\\出件，不接受任意路径。"""
    if body is not None and not isinstance(body, dict):
        raise ValueError("请求体必须是对象")
    outdir = _safe(os.path.join(STATE.workdir, "出件"), must_exist=True, write=True)
    if not os.path.isdir(outdir):
        raise ValueError("产物路径不是目录：%s" % _rel(outdir))
    try:
        _open_directory(outdir)
    except OSError as e:
        raise ValueError("打开产物目录失败：%s" % e) from None
    return {"ok": True, "path": _rel(outdir)}


def _read_text(p):
    try:
        with open(p, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def act_build(body):
    """并入阶段：出件。"""
    spec_path = _safe(body.get("spec") or STATE.spec, must_exist=True)
    outdir = _safe(body.get("outdir") or os.path.join(STATE.workdir, "出件"), write=True)
    name = body.get("name") or "AAL_出件"
    os.makedirs(outdir, exist_ok=True)
    data = _safe(body.get("data") or os.path.join(STATE.workdir, "出件数据.json"),
                 write=True)
    outline = _safe(body.get("outline") or STATE.outline, must_exist=True)
    # 先由页规格生成出件数据
    c1, o1 = _run("生成M4出件数据.py", [spec_path, outline, data])
    if c1 != 0:
        _audit("build", target=_rel(outdir), ok=False,
               error="生成出件数据失败（退出码 %s）" % c1)
        return {"ok": False, "stage": "data", "code": c1, "log": o1[-3000:]}
    c2, o2 = _run("aal.py", ["build", data, outdir, name], timeout=900)
    ok = c2 == 0
    _audit("build", target=_rel(outdir), ok=ok,
           error=None if ok else "InDesign 出件失败（退出码 %s）" % c2)
    return {"ok": ok, "stage": "build", "code": c2,
            "log": (o1[-800:] + "\n" + o2[-3000:]).strip(),
            "data": _rel(data), "outdir": _rel(outdir)}


def act_verify(body):
    """并入阶段：校验。"""
    outdir = _safe(body.get("outdir") or os.path.join(STATE.workdir, "出件"), write=True)
    data = _safe(body.get("data") or os.path.join(STATE.workdir, "出件数据.json"),
                 must_exist=True)
    outline = _safe(body.get("outline") or STATE.outline, must_exist=True)
    name = body.get("name") or _guess_name(outdir)
    readback = _safe(os.path.join(outdir, "回读.json"), write=True)
    pdf = _safe(os.path.join(outdir, name + ".pdf"), write=True)
    report = _safe(os.path.join(outdir, "校验报告.md"), write=True)
    code, out = _run("aal.py", ["verify", data, readback, outline, pdf, report])
    ok = code == 0
    _audit("verify", target=_rel(outdir), ok=ok,
           error=None if ok else "校验失败（退出码 %s）" % code)
    return {"ok": ok, "code": code, "log": out[-4000:],
            "report": _read_text(report) if os.path.exists(report) else ""}


def _guess_name(outdir):
    """出件名未知时，按产物目录里的 .pdf 反推（取最新一个）。"""
    best, best_t = "", -1.0
    if os.path.isdir(outdir):
        for n in os.listdir(outdir):
            if not n.lower().endswith(".pdf"):
                continue
            t = os.path.getmtime(os.path.join(outdir, n))
            if t > best_t:
                best, best_t = n[:-4], t
    return best or "AAL_出件"


def act_audit_log(params):
    """只读：读取审计.jsonl 并按页／来源／动作前缀／结果／关键词筛选。

    不写任何文件。返回 {ok, log, total, scanned, skipped, items, facets}；
    items 为最近 limit 条（新的在前），坏行跳过并计入 skipped。
    """
    if params is not None and not isinstance(params, dict):
        raise ValueError("参数必须是对象")
    params = params or {}
    try:
        limit = int(params.get("limit", 100))
    except (TypeError, ValueError):
        raise ValueError("limit 必须是整数") from None
    if limit < 1 or limit > 500:
        raise ValueError("limit 须在 1～500 之间")
    page = str(params.get("page") or "").strip()
    actor = str(params.get("actor") or "").strip()
    action = str(params.get("action") or "").strip()
    keyword = str(params.get("q") or "").strip().lower()
    ok_raw = str(params.get("ok") or "").strip().lower()
    ok_filter = None
    if ok_raw in ("true", "1", "yes"):
        ok_filter = True
    elif ok_raw in ("false", "0", "no"):
        ok_filter = False
    recs, skipped = [], 0
    try:
        with open(AUDIT_LOG, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    skipped += 1
                    continue
                if isinstance(rec, dict):
                    recs.append(rec)
                else:
                    skipped += 1
    except OSError:
        pass
    pages = sorted({str(r["page"]) for r in recs if r.get("page")})
    actors = sorted({str(r["actor"]) for r in recs if r.get("actor")})
    actions = sorted({str(r["action"]) for r in recs if r.get("action")})
    matched = []
    for r in recs:
        if page and str(r.get("page") or "") != page:
            continue
        if actor and str(r.get("actor") or "") != actor:
            continue
        if action and not str(r.get("action") or "").startswith(action):
            continue
        if ok_filter is not None and bool(r.get("ok")) is not ok_filter:
            continue
        if keyword:
            hay = " ".join(str(r.get(k) or "") for k in
                           ("ts", "actor", "action", "target", "page",
                            "proposal_id", "phase", "error")).lower()
            if keyword not in hay:
                continue
        matched.append(r)
    return {"ok": True, "log": _rel(AUDIT_LOG), "total": len(matched),
            "scanned": len(recs), "skipped": skipped,
            "items": matched[-limit:][::-1],
            "facets": {"pages": pages, "actors": actors, "actions": actions}}


def act_status(_body):
    """工作台状态：产物、批注数、规格摘要。"""
    spec = _read_json(STATE.spec, {})
    notes = _read_json(STATE.notes, [])
    outdir = os.path.join(STATE.workdir, "出件")
    arts = []
    if os.path.isdir(outdir):
        for n in sorted(os.listdir(outdir)):
            p = os.path.join(outdir, n)
            if os.path.isfile(p):
                arts.append({"name": n, "size": os.path.getsize(p),
                             "mtime": time.strftime("%Y-%m-%d %H:%M:%S",
                                                    time.localtime(os.path.getmtime(p)))})
    return {
        **_context_state(),
        "spec_meta": spec.get("meta", {}),
        "sheet_count": len(spec.get("sheets", [])),
        "notes_count": len(notes) if isinstance(notes, list) else 0,
        "artifacts": arts,
    }


def act_list_projects(_body):
    """列出根清单与 projects/ 下的项目清单。"""
    items = []
    paths = [os.path.join(ROOT, "project.json")]
    pdir = os.path.join(ROOT, "projects")
    if os.path.isdir(pdir):
        paths += [os.path.join(pdir, n) for n in sorted(os.listdir(pdir))
                  if n.lower().endswith(".json")]
    for p in paths:
        if not os.path.isfile(p):
            continue
        try:
            ctx = ProjectContext.load(p, workspace_root=ROOT)
            items.append({"manifest": _rel(p), "name": ctx.name,
                          "current": os.path.abspath(p) == os.path.abspath(STATE.manifest)})
        except (OSError, ValueError) as e:
            items.append({"manifest": _rel(p), "error": str(e)})
    return {"ok": True, "current": _context_state(), "projects": items}


def act_create_project(body):
    """工作台项目建档：在 projects/<project_id>.json 新建清单、校验并切换。"""
    global STATE
    if not isinstance(body, dict):
        raise ValueError("请求体必须是对象")
    name = str(body.get("name") or "").strip()
    if not name:
        raise ValueError("缺项目名称")
    pid = str(body.get("project_id") or body.get("id") or "").strip()
    if not pid:
        pid = "project-" + time.strftime("%Y%m%d-%H%M%S")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", pid):
        raise ValueError("project_id 只允许字母、数字、下划线和连接号，且不超过 64 位")
    fields = {}
    for key in ("spec", "outline", "tokens", "workdir", "notes"):
        raw = body.get(key)
        if not isinstance(raw, str) or not raw.strip():
            raise ValueError("缺字段：%s" % key)
        # workdir 与 notes 是写入目标，必须落在可写目录；spec／outline／tokens 可读输入。
        p = _safe(raw.strip(), write=key in ("workdir", "notes"))
        fields[key] = _rel(p).replace("\\", "/")
    manifest = os.path.join(ROOT, "projects", pid + ".json")
    ctx = create_manifest(manifest, {"schema_version": 1, "name": name, **fields},
                          workspace_root=ROOT)
    os.makedirs(ctx.workdir, exist_ok=True)
    STATE = ctx
    return {"ok": True, "state": _context_state(),
            "projects": act_list_projects({})["projects"]}


def act_edit_block(body):
    """页规格块网格编辑：写副本并切换 STATE.spec，非法网格/越界在写入前拦截。"""
    global STATE
    if not isinstance(body, dict):
        raise ValueError("请求体必须是对象")
    page_id = str(body.get("page") or "").strip()
    if not page_id:
        raise ValueError("缺 page")
    try:
        block_i = int(body.get("block"))
    except (TypeError, ValueError):
        raise ValueError("block 必须是整数下标") from None
    edits = {k: body.get(k) for k in ("col", "span", "row", "rows") if k in body}
    vband = body.get("vband") if "vband" in body else None
    if not edits and vband is None:
        raise ValueError("没有可编辑字段（col／span／row／rows／vband）")
    if any(not isinstance(v, int) or isinstance(v, bool) for v in edits.values()):
        raise ValueError("col／span／row／rows 必须为整数")
    if vband is not None:
        if not isinstance(vband, str) or vband not in ("top", "main", "bottom"):
            raise ValueError("vband 只支持 top／main／bottom")
    spec = _read_json(STATE.spec, {})
    if not spec:
        raise ValueError("读不到当前页规格：%s" % _rel(STATE.spec))
    new_spec = copy.deepcopy(spec)
    sheet = next((sh for sh in new_spec.get("sheets", []) if sh.get("id") == page_id), None)
    if sheet is None:
        raise ValueError("无此页：%s" % page_id)
    blocks = sheet.get("blocks", [])
    if not 0 <= block_i < len(blocks):
        raise ValueError("页 %s 无块 %s" % (page_id, block_i))
    blk = blocks[block_i]
    if blk.get("role") == "figure" and any(k in edits for k in ("row", "rows")):
        raise ValueError("figure 块不支持修改 row／rows")
    if vband is not None:
        if blk.get("role") != "figure":
            raise ValueError("vband 只属于 figure 块")
        edits["vband"] = vband
    blk.update(edits)
    tk = tokens_of()
    pagespec.validate(new_spec, tk)
    before_spec = STATE.spec
    out_path, rev = _save_spec_copy(new_spec, "spec/block", body, page=page_id)
    resolved = pagespec.resolve(new_spec, tk)
    warns = [w for pg in resolved for w in pg.get("warn", [])]
    return {"ok": True, "spec": _rel(out_path), "revision": rev, "page": page_id,
            "block": block_i, "warnings": warns, "before": _rel(before_spec)}


OUTLINE_ACTIONS = ("rename_chapter", "rename_section", "move_chapter",
                   "move_section", "reset")


def _outline_path():
    """当前生效的大纲路径：有编辑副本用副本，否则用项目清单里的原件。"""
    edited = os.path.join(STATE.workdir, "outline-编辑后.json")
    if os.path.exists(edited):
        return edited
    ext = os.path.splitext(STATE.outline)[1].lower()
    if ext != ".json":
        edited = os.path.join(STATE.workdir, "outline-编辑后.md")
        if os.path.exists(edited):
            return edited
    return _safe(STATE.outline, must_exist=True)


def get_outline():
    """返回大纲树：章／节含 id、编号、名称，供界面渲染与编辑。"""
    try:
        data = outline_mod.load(_outline_path())
    except Exception as e:
        raise ValueError("读大纲失败：%s" % e) from None
    chapters = []
    for ch in data.get("chapters", []):
        chapters.append({
            "id": ch.get("id"), "no": ch.get("no"), "name": ch.get("name"),
            "sections": [{"id": s.get("id"), "no": s.get("no"),
                          "name": s.get("name")}
                         for s in ch.get("sections", [])],
        })
    return {"ok": True, "revision": data.get("revision", 0),
            "path": _rel(_outline_path()), "chapters": chapters,
            "edited": os.path.exists(os.path.join(STATE.workdir, "outline-编辑后.json"))
            or os.path.exists(os.path.join(STATE.workdir, "outline-编辑后.md"))}


def act_outline(body):
    """可视化大纲编辑：改名／移序，写副本并递增 revision；reset 恢复原件。"""
    if not isinstance(body, dict):
        raise ValueError("请求体必须是对象")
    action = str(body.get("action") or "").strip()
    if action not in OUTLINE_ACTIONS:
        raise ValueError("未识别动作 %r（可用 %s）"
                         % (action, "／".join(OUTLINE_ACTIONS)))
    src = _outline_path()
    if action == "reset":
        out_dir = _safe(STATE.workdir, write=True)
        for name in ("outline-编辑后.json", "outline-编辑后.md"):
            p = os.path.join(out_dir, name)
            if os.path.exists(p):
                os.remove(p)
        _audit("outline/reset", target=_rel(out_dir))
        return {"ok": True, "action": "reset", "path": _rel(src),
                "outline": get_outline()}
    try:
        data = outline_mod.load(src)
    except Exception as e:
        raise ValueError("读大纲失败：%s" % e) from None
    try:
        if action == "rename_chapter":
            cid = str(body.get("chapter_id") or "").strip()
            if not cid:
                raise ValueError("缺 chapter_id")
            new = outline_mod.rename_chapter(data, cid, body.get("name"))
        elif action == "rename_section":
            sid = str(body.get("section_id") or "").strip()
            if not sid:
                raise ValueError("缺 section_id")
            new = outline_mod.rename_section(data, sid, body.get("name"))
        elif action == "move_chapter":
            cid = str(body.get("chapter_id") or "").strip()
            if not cid:
                raise ValueError("缺 chapter_id")
            new = outline_mod.move_chapter(data, cid, body.get("to_index"))
        else:
            sid = str(body.get("section_id") or "").strip()
            if not sid:
                raise ValueError("缺 section_id")
            new = outline_mod.move_section(data, sid, body.get("to_index"))
    except ValueError as e:
        raise ValueError(str(e)) from None
    ext = os.path.splitext(src)[1].lower() or ".json"
    out_path = os.path.join(_safe(STATE.workdir, write=True), "outline-编辑后" + ext)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    before = _rev_state(out_path)["revision"] if os.path.exists(out_path) else 0
    outline_mod.save(new, out_path)
    _rev_bump(out_path)
    _audit("outline/" + action, target=_rel(out_path), rev_before=before,
           rev_after=new.get("revision"))
    return {"ok": True, "action": action, "revision": new.get("revision"),
            "path": _rel(out_path), "outline": get_outline()}


def act_set_section(body):
    """把某页改挂到另一节：接受 section_id（推荐）或 section 编号，二者一致时以 id 为准。"""
    global STATE
    if not isinstance(body, dict):
        raise ValueError("请求体必须是对象")
    page_id = str(body.get("page") or "").strip()
    if not page_id:
        raise ValueError("缺 page")
    sid = str(body.get("section_id") or "").strip()
    no = str(body.get("section") or "").strip()
    if not sid and not no:
        raise ValueError("需给出 section_id 或 section")
    spec = _read_json(STATE.spec, {})
    if not spec:
        raise ValueError("读不到当前页规格：%s" % _rel(STATE.spec))
    try:
        outline = docdoc.parse_outline(_safe(STATE.outline, must_exist=True))
    except Exception as e:
        raise ValueError("读大纲失败：%s" % e) from None
    by_id, by_no = {}, {}
    for ch in outline.get("chapters", []):
        for sec in ch.get("sections", []):
            if sec.get("id"):
                by_id[sec["id"]] = sec
            by_no[str(sec.get("no"))] = sec
    hit = by_id.get(sid) if sid else None
    if sid and hit is None:
        raise ValueError("大纲无此节 id：%s" % sid)
    if not sid:
        hit = by_no.get(no)
        if hit is None:
            raise ValueError("大纲无此节编号：%s" % no)
    if sid and no and str(hit.get("no")) != no:
        raise ValueError("section_id=%s 与 section=%s 不一致" % (sid, no))
    new_spec = copy.deepcopy(spec)
    sheets = new_spec.get("sheets", [])
    idx = next((i for i, sh in enumerate(sheets) if sh.get("id") == page_id), None)
    if idx is None:
        raise ValueError("无此页：%s" % page_id)
    sheet = sheets[idx]
    sheet["section_id"] = hit["id"]
    sheet["section"] = str(hit["no"])
    sheet["title"] = str(hit.get("name") or sheet.get("title") or "")
    tk = tokens_of()
    pagespec.validate(new_spec, tk)
    out_path, rev = _save_spec_copy(new_spec, "spec/section", body, page=page_id)
    resolved = pagespec.resolve(new_spec, tk)
    warns = [w for pg in resolved for w in pg.get("warn", [])]
    return {"ok": True, "page": page_id, "section_id": hit["id"],
            "section": str(hit["no"]), "title": sheet["title"],
            "spec": _rel(out_path), "revision": rev, "warnings": warns}


def _section_name(section_no):
    """从项目大纲取节名；取不到返回空串（跨节移动时用于同步 title）。"""
    try:
        outline = docdoc.parse_outline(_safe(STATE.outline, must_exist=True))
    except Exception:
        return ""
    for ch in outline.get("chapters", []):
        for sec in ch.get("sections", []):
            if str(sec.get("no")) == str(section_no):
                return str(sec.get("name") or "")
    return ""


def act_page_edit(body):
    """页计划：duplicate 复制相邻页 / remove 删除页 / move 上下移。

    move 默认只在同节内移动（v0.4.0 行为）；显式传 allow_section=true 时
    允许跨越节边界，移入后 section 改为目标节、title 跟随该节节名。
    """
    global STATE
    if not isinstance(body, dict):
        raise ValueError("请求体必须是对象")
    action = str(body.get("action") or "").strip()
    page_id = str(body.get("page") or "").strip()
    if not page_id:
        raise ValueError("缺 page")
    if action not in ("duplicate", "remove", "move"):
        raise ValueError("action 只支持 duplicate／remove／move")
    allow_section = bool(body.get("allow_section"))
    spec = _read_json(STATE.spec, {})
    if not spec:
        raise ValueError("读不到当前页规格：%s" % _rel(STATE.spec))
    new_spec = copy.deepcopy(spec)
    sheets = new_spec.get("sheets", [])
    idx = next((i for i, sh in enumerate(sheets) if sh.get("id") == page_id), None)
    if idx is None:
        raise ValueError("无此页：%s" % page_id)
    if action == "duplicate":
        ids = {sh.get("id") for sh in sheets}
        n = 2
        new_id = "%s-%d" % (page_id, n)
        while new_id in ids:
            n += 1
            new_id = "%s-%d" % (page_id, n)
        dup = copy.deepcopy(sheets[idx])
        dup["id"] = new_id
        sheets.insert(idx + 1, dup)
        result_page = new_id
    elif action == "move":
        direction = str(body.get("direction") or "").strip()
        if direction not in ("up", "down"):
            raise ValueError("move 需 direction=up／down")
        sec = sheets[idx].get("section")
        siblings = [i for i, sh in enumerate(sheets) if sh.get("section") == sec]
        pos = siblings.index(idx)
        target = pos - 1 if direction == "up" else pos + 1
        if 0 <= target < len(siblings):
            other = siblings[target]
            sheets[idx], sheets[other] = sheets[other], sheets[idx]
        elif allow_section:
            # 跨节：与相邻节的首／末页交换，并把 section 改为目标节。
            adj = idx - 1 if direction == "up" else idx + 1
            if adj < 0 or adj >= len(sheets):
                raise ValueError("已在文档%s，无法继续%s"
                                 % ("首" if direction == "up" else "末",
                                    "上移" if direction == "up" else "下移"))
            target_sec = sheets[adj].get("section")
            if not target_sec or target_sec == sec:
                raise ValueError("相邻页无有效节，无法跨节移动")
            moved = sheets.pop(idx)
            moved["section"] = target_sec
            new_name = _section_name(target_sec)
            if new_name:
                moved["title"] = new_name
            # 上移跨节：成为目标节末页（插在该节最后一页之后）；
            # 下移跨节：成为目标节首页（插在该节第一页之前）。
            same = [i for i, sh in enumerate(sheets) if sh.get("section") == target_sec]
            insert_at = same[-1] + 1 if direction == "up" else same[0]
            sheets.insert(insert_at, moved)
        else:
            raise ValueError("同节内已无法继续%s（如需跨节请传 allow_section）"
                             % ("上移" if direction == "up" else "下移"))
        result_page = page_id
    else:
        if len(sheets) <= 1:
            raise ValueError("至少保留一页，不能删除最后一页")
        sheets.pop(idx)
        result_page = None
    tk = tokens_of()
    pagespec.validate(new_spec, tk)
    out_path, rev = _save_spec_copy(new_spec, "spec/page", body, page=page_id)
    resolved = pagespec.resolve(new_spec, tk)
    warns = [w for pg in resolved for w in pg.get("warn", [])]
    return {"ok": True, "action": action, "page": result_page if action == "duplicate" else page_id,
            "removed": page_id if action == "remove" else None,
            "spec": _rel(out_path), "revision": rev, "warnings": warns}


# ---------------------------------------------------------------- 换页型 ----
def detect_page_type(sheet):
    """推断页型：显式 page_type 优先；否则按块结构判断（旧规格未声明该字段）。

    含 figure 块视为 B（图文分栏），否则视为 A（三段式）。
    """
    declared = str(sheet.get("page_type") or "").strip().upper()
    if declared in pagespec.PAGE_TYPES:
        return declared
    for b in sheet.get("blocks", []):
        if b.get("role") == "figure":
            return "B"
    return "A"


def _collect_texts(sheet):
    """按出现顺序收集页内文字：标题、栏小标／正文、结论、图注。"""
    out = {"title": "", "subtitle": [], "body": [], "conclusion": "", "caption": ""}
    for b in sheet.get("blocks", []):
        role = b.get("role")
        if role == "band":
            for it in b.get("items", []):
                if it.get("role") == "title" and not out["title"]:
                    out["title"] = str(it.get("text") or "")
        elif role == "panel":
            for it in b.get("items", []):
                if it.get("role") == "subtitle":
                    out["subtitle"].append(str(it.get("text") or ""))
                else:
                    out["body"].append(str(it.get("text") or ""))
        elif role == "conclusion":
            out["conclusion"] = str(b.get("text") or "")
        elif role == "figure":
            out["caption"] = str(b.get("caption") or "")
    return out


def _blocks_type_a(sheet, texts):
    """页型 A：band（标题）＋三栏 panel＋结论条。文字按序填入，缺则留空。"""
    title = texts["title"] or sheet.get("title") or ""
    subs = texts["subtitle"] + ["", "", ""]
    bodies = texts["body"] + ["", "", ""]
    panels = []
    for i, col in enumerate((0, 4, 8)):
        items = []
        if subs[i]:
            items.append({"role": "subtitle", "text": subs[i]})
        items.append({"role": "body", "text": bodies[i]})
        panels.append({"role": "panel", "col": col, "row": 1, "span": 4, "rows": 2,
                       "items": items})
    conclusion = texts["conclusion"] or texts["caption"] or ""
    return [{"role": "band", "col": 0, "row": 0, "span": 12,
             "items": [{"role": "title", "text": title}]}] + panels + [
        {"role": "conclusion", "col": 0, "row": 3, "span": 12, "text": conclusion}]


def _blocks_type_b(sheet, texts):
    """页型 B：band（标题）＋左侧文字栏＋右侧图框（图注保留）。"""
    title = texts["title"] or sheet.get("title") or ""
    merged = [t for t in texts["body"] if t]
    if texts["conclusion"]:
        merged.append(texts["conclusion"])
    panel_items = []
    if texts["subtitle"]:
        panel_items.append({"role": "subtitle", "text": texts["subtitle"][0]})
    panel_items.append({"role": "body", "text": "".join(merged)})
    return [
        {"role": "band", "col": 0, "row": 0, "span": 6, "rows": 2,
         "items": [{"role": "title", "text": title}]},
        {"role": "panel", "col": 0, "row": 2, "span": 6, "rows": 1,
         "items": panel_items},
        {"role": "panel", "col": 0, "row": 3, "span": 6, "rows": 1,
         "items": [{"role": "note", "text": ""}]},
        {"role": "figure", "col": 6, "span": 6, "vband": "main",
         "caption": texts["caption"] or ""},
    ]


def ratio_to_grid(x, y):
    """把拖拽落点（0..1 的比例）换算成网格 (col, row)。

    唯一实现放在这里：前端只传比例，不重复写换算，避免预览与写回两套规则。
    """
    try:
        fx, fy = float(x), float(y)
    except (TypeError, ValueError):
        raise ValueError("x／y 必须是 0..1 的比例数值") from None
    tk = tokens_of()
    cols, rows = tk.grid["cols"], tk.grid["rows"]
    col = int(round(fx * cols))
    row = int(round(fy * rows))
    # 落在右／下边界时夹回最后一格，避免换算出越界坐标。
    col = max(0, min(cols - 1, col))
    row = max(0, min(rows - 1, row))
    return col, row


def act_drag_block(body):
    """块拖拽：按比例定位块左上角，可选同时改 span／rows；越界自动夹紧。"""
    global STATE
    if not isinstance(body, dict):
        raise ValueError("请求体必须是对象")
    page_id = str(body.get("page") or "").strip()
    if not page_id:
        raise ValueError("缺 page")
    try:
        bi = int(body.get("block"))
    except (TypeError, ValueError):
        raise ValueError("block 必须是整数下标") from None
    spec = _read_json(STATE.spec, {})
    if not spec:
        raise ValueError("读不到当前页规格：%s" % _rel(STATE.spec))
    new_spec = copy.deepcopy(spec)
    sheets = new_spec.get("sheets", [])
    idx = next((i for i, sh in enumerate(sheets) if sh.get("id") == page_id), None)
    if idx is None:
        raise ValueError("无此页：%s" % page_id)
    blocks = sheets[idx].get("blocks", [])
    if bi < 0 or bi >= len(blocks):
        raise ValueError("块下标越界：%d（共 %d 块）" % (bi, len(blocks)))
    blk = blocks[bi]
    if blk.get("role") == "figure":
        raise ValueError("图框按 vband 纵向定位，不支持网格拖拽；请改用块编辑")
    col, row = ratio_to_grid(body.get("x"), body.get("y"))
    tk = tokens_of()
    cols, rows_total = tk.grid["cols"], tk.grid["rows"]
    span = blk.get("span", 1)
    rows = blk.get("rows", 1)
    if body.get("span") is not None:
        try:
            span = int(body["span"])
        except (TypeError, ValueError):
            raise ValueError("span 必须是整数") from None
    if body.get("rows") is not None:
        try:
            rows = int(body["rows"])
        except (TypeError, ValueError):
            raise ValueError("rows 必须是整数") from None
    span = max(1, min(cols, span))
    rows = max(1, min(rows_total, rows))
    # 夹紧：块必须完整落在网格内。
    clamped = False
    if col + span > cols:
        col = max(0, cols - span)
        clamped = True
    if row + rows > rows_total:
        row = max(0, rows_total - rows)
        clamped = True
    blk["col"], blk["row"], blk["span"], blk["rows"] = col, row, span, rows
    tk = tokens_of()
    pagespec.validate(new_spec, tk)
    out_path, rev = _save_spec_copy(new_spec, "spec/drag", body, page=page_id)
    resolved = pagespec.resolve(new_spec, tk)
    warns = [w for pg in resolved for w in pg.get("warn", [])]
    return {"ok": True, "page": page_id, "block": bi, "clamped": clamped,
            "grid": {"col": col, "row": row, "span": span, "rows": rows},
            "spec": _rel(out_path), "revision": rev, "warnings": warns}


def _norm_rows(blocks):
    """把块的 row 按最小行归零，避免拆页后新页从第 3 行开始留白。"""
    rows = [b.get("row") for b in blocks if isinstance(b.get("row"), int)]
    if not rows:
        return
    shift = min(rows)
    if shift <= 0:
        return
    for b in blocks:
        if isinstance(b.get("row"), int):
            b["row"] = b["row"] - shift


def act_page_split(body):
    """拆页：按 at_row 把一页的块分成前后两组，后组成为新页（同节，紧随其后）。"""
    global STATE
    if not isinstance(body, dict):
        raise ValueError("请求体必须是对象")
    page_id = str(body.get("page") or "").strip()
    if not page_id:
        raise ValueError("缺 page")
    try:
        at_row = int(body.get("at_row"))
    except (TypeError, ValueError):
        raise ValueError("at_row 必须是整数（0..网格行数）") from None
    spec = _read_json(STATE.spec, {})
    if not spec:
        raise ValueError("读不到当前页规格：%s" % _rel(STATE.spec))
    new_spec = copy.deepcopy(spec)
    sheets = new_spec.get("sheets", [])
    idx = next((i for i, sh in enumerate(sheets) if sh.get("id") == page_id), None)
    if idx is None:
        raise ValueError("无此页：%s" % page_id)
    sheet = sheets[idx]
    blocks = sheet.get("blocks", [])
    rows = [b.get("row") for b in blocks if isinstance(b.get("row"), int)]
    if not rows:
        raise ValueError("该页没有可分行定位的块，无法拆页")
    if at_row <= min(rows):
        raise ValueError("拆分位置 %d 会把整页都推到新页，请选更大的行号" % at_row)
    if at_row > max(rows):
        raise ValueError("拆分位置 %d 超过最大行号 %d" % (at_row, max(rows)))
    head, tail = [], []
    for b in blocks:
        r = b.get("row")
        # 无 row 的块（如图框，用 vband 纵向定位）跟随前一组，避免丢块。
        (tail if isinstance(r, int) and r >= at_row else head).append(b)
    if not head or not tail:
        raise ValueError("拆分位置 %d 会造成空页，已拒绝" % at_row)
    sheet["blocks"] = head
    _norm_rows(head)
    ids = {sh.get("id") for sh in sheets}
    n = 2
    new_id = "%s-%d" % (page_id, n)
    while new_id in ids:
        n += 1
        new_id = "%s-%d" % (page_id, n)
    tail_sheet = copy.deepcopy(sheet)
    tail_sheet["id"] = new_id
    tail_sheet["blocks"] = tail
    _norm_rows(tail_sheet["blocks"])
    tail_sheet["split_from"] = page_id
    sheets.insert(idx + 1, tail_sheet)
    tk = tokens_of()
    pagespec.validate(new_spec, tk)
    out_path, rev = _save_spec_copy(new_spec, "spec/split", body, page=page_id)
    resolved = pagespec.resolve(new_spec, tk)
    warns = [w for pg in resolved for w in pg.get("warn", [])]
    return {"ok": True, "page": page_id, "new_page": new_id, "at_row": at_row,
            "spec": _rel(out_path), "revision": rev, "warnings": warns}


def act_page_merge(body):
    """并页：把相邻同节两页的块合成一页，页数减一。"""
    global STATE
    if not isinstance(body, dict):
        raise ValueError("请求体必须是对象")
    page_id = str(body.get("page") or "").strip()
    other_id = str(body.get("with_page") or "").strip()
    if not page_id or not other_id:
        raise ValueError("需同时给出 page 与 with_page")
    if page_id == other_id:
        raise ValueError("不能与自己并页")
    spec = _read_json(STATE.spec, {})
    if not spec:
        raise ValueError("读不到当前页规格：%s" % _rel(STATE.spec))
    new_spec = copy.deepcopy(spec)
    sheets = new_spec.get("sheets", [])
    ids = [sh.get("id") for sh in sheets]
    if page_id not in ids or other_id not in ids:
        raise ValueError("页不存在：%s" % (page_id if page_id not in ids else other_id))
    i, j = ids.index(page_id), ids.index(other_id)
    if abs(i - j) != 1:
        raise ValueError("只能合并相邻两页（%s 与 %s 不相邻）" % (page_id, other_id))
    keep, drop = (i, j) if i < j else (j, i)
    a, b = sheets[keep], sheets[drop]
    if a.get("section") != b.get("section"):
        raise ValueError("只能合并同节两页（%s 与 %s 不同节）"
                         % (a.get("id"), b.get("id")))
    merged = copy.deepcopy(a.get("blocks", []))
    extra = copy.deepcopy(b.get("blocks", []))
    _norm_rows(extra)
    # 网格只有固定行数：两页块相加可能超行，需按可用行压缩。
    total_rows = tokens_of().grid["rows"]
    used = max([x.get("row", 0) + x.get("rows", 1) for x in merged
                if isinstance(x.get("row"), int)] or [0])
    room = max(1, total_rows - used)
    extra_rows = max([x.get("row", 0) + x.get("rows", 1) for x in extra
                      if isinstance(x.get("row"), int)] or [1])
    # 后页内容整体压进剩余行；行数不够时按比例收缩每块的行数（至少 1 行）。
    scale = min(1.0, float(room) / extra_rows) if extra_rows > 0 else 1.0
    for x in extra:
        if isinstance(x.get("row"), int):
            x["row"] = used + int(round(x["row"] * scale))
            if x["row"] >= total_rows:
                x["row"] = total_rows - 1
            if isinstance(x.get("rows"), int) and scale < 1.0:
                x["rows"] = max(1, int(round(x["rows"] * scale)))
            if x["row"] + x.get("rows", 1) > total_rows:
                x["rows"] = max(1, total_rows - x["row"])
        merged.append(x)
    a["blocks"] = merged
    a["merged_from"] = (a.get("merged_from") or []) + [b.get("id")]
    sheets.pop(drop)
    tk = tokens_of()
    pagespec.validate(new_spec, tk)
    out_path, rev = _save_spec_copy(new_spec, "spec/merge", body, page=page_id)
    resolved = pagespec.resolve(new_spec, tk)
    warns = [w for pg in resolved for w in pg.get("warn", [])]
    return {"ok": True, "page": a.get("id"), "removed": b.get("id"),
            "spec": _rel(out_path), "revision": rev, "warnings": warns}


def act_page_type(body):
    """换页型：把页在 A（三段式）与 B（图文分栏）之间转换，文字按序保留。"""
    global STATE
    if not isinstance(body, dict):
        raise ValueError("请求体必须是对象")
    page_id = str(body.get("page") or "").strip()
    target = str(body.get("page_type") or "").strip().upper()
    if not page_id:
        raise ValueError("缺 page")
    if target not in pagespec.PAGE_TYPES:
        raise ValueError("page_type 只支持 %s" % "／".join(pagespec.PAGE_TYPES))
    spec = _read_json(STATE.spec, {})
    if not spec:
        raise ValueError("读不到当前页规格：%s" % _rel(STATE.spec))
    new_spec = copy.deepcopy(spec)
    sheets = new_spec.get("sheets", [])
    idx = next((i for i, sh in enumerate(sheets) if sh.get("id") == page_id), None)
    if idx is None:
        raise ValueError("无此页：%s" % page_id)
    sheet = sheets[idx]
    current = detect_page_type(sheet)
    if current == target:
        sheet["page_type"] = target
        return {"ok": True, "changed": False, "page": page_id, "page_type": target,
                "from": current, "spec": _rel(STATE.spec), "warnings": []}
    texts = _collect_texts(sheet)
    sheet["blocks"] = (_blocks_type_b(sheet, texts) if target == "B"
                       else _blocks_type_a(sheet, texts))
    sheet["page_type"] = target
    tk = tokens_of()
    pagespec.validate(new_spec, tk)
    out_path, rev = _save_spec_copy(new_spec, "spec/page_type", body, page=page_id)
    resolved = pagespec.resolve(new_spec, tk)
    warns = [w for pg in resolved for w in pg.get("warn", [])]
    return {"ok": True, "changed": True, "page": page_id, "page_type": target,
            "from": current, "spec": _rel(out_path), "revision": rev,
            "warnings": warns}


def act_edit_block_text(body):
    """块文字编辑：items[].text、图框 caption 或块级 text；写副本并校验。"""
    global STATE
    if not isinstance(body, dict):
        raise ValueError("请求体必须是对象")
    page_id = str(body.get("page") or "").strip()
    if not page_id:
        raise ValueError("缺 page")
    try:
        block_i = int(body.get("block"))
    except (TypeError, ValueError):
        raise ValueError("block 必须是整数下标") from None
    text = body.get("text")
    if not isinstance(text, str):
        raise ValueError("text 必须是字符串")
    spec = _read_json(STATE.spec, {})
    if not spec:
        raise ValueError("读不到当前页规格：%s" % _rel(STATE.spec))
    new_spec = copy.deepcopy(spec)
    sheet = next((sh for sh in new_spec.get("sheets", []) if sh.get("id") == page_id), None)
    if sheet is None:
        raise ValueError("无此页：%s" % page_id)
    blocks = sheet.get("blocks", [])
    if not 0 <= block_i < len(blocks):
        raise ValueError("页 %s 无块 %s" % (page_id, block_i))
    blk = blocks[block_i]
    items = blk.get("items")
    if isinstance(items, list) and items:
        if "item" not in body:
            raise ValueError("该块含 items，需提供 item 下标")
        try:
            item_i = int(body.get("item"))
        except (TypeError, ValueError):
            raise ValueError("item 必须是整数下标") from None
        if not 0 <= item_i < len(items):
            raise ValueError("页 %s 块 %s 无 item %s" % (page_id, block_i, item_i))
        item = items[item_i]
        if not isinstance(item, dict) or "text" not in item:
            raise ValueError("该 item 没有 text 字段")
        item["text"] = text
    else:
        if "item" in body and body.get("item") not in (None, ""):
            raise ValueError("该块没有 items，不能指定 item")
        if "caption" in blk:
            blk["caption"] = text
        elif "text" in blk:
            blk["text"] = text
        else:
            raise ValueError("该块没有可编辑的文字字段")
    tk = tokens_of()
    pagespec.validate(new_spec, tk)
    out_path, rev = _save_spec_copy(new_spec, "spec/text", body, page=page_id)
    resolved = pagespec.resolve(new_spec, tk)
    warns = [w for pg in resolved for w in pg.get("warn", [])]
    return {"ok": True, "spec": _rel(out_path), "revision": rev, "page": page_id,
            "block": block_i, "warnings": warns}


def act_reset_spec(body):
    """丢弃页规格副本编辑，恢复当前项目清单指定的原始页规格并刷新 STATE.spec。"""
    global STATE
    if body is not None and not isinstance(body, dict):
        raise ValueError("请求体必须是对象")
    base_ctx = ProjectContext.load(STATE.manifest, workspace_root=ROOT)
    original = _read_json(base_ctx.spec, {})
    if not original:
        raise ValueError("读不到项目原始页规格：%s" % _rel(base_ctx.spec))
    pagespec.validate(original, tokens_of())
    out_path, rev = _save_spec_copy(original, "spec/reset", body)
    return {"ok": True, "spec": _rel(out_path), "revision": rev,
            "restored_from": _rel(base_ctx.spec)}


def act_spec_diff(body):
    """当前页规格副本与项目原始规格的文本差异（供审校／恢复前确认）。"""
    if body is not None and not isinstance(body, dict):
        raise ValueError("请求体必须是对象")
    base_ctx = ProjectContext.load(STATE.manifest, workspace_root=ROOT)
    original = _read_json(base_ctx.spec, {})
    current = _read_json(STATE.spec, {})
    if original == current:
        return {"ok": True, "same": True, "added": 0, "removed": 0, "diff": ""}
    a = json.dumps(original, ensure_ascii=False, indent=2, sort_keys=True).splitlines()
    b = json.dumps(current, ensure_ascii=False, indent=2, sort_keys=True).splitlines()
    lines = list(difflib.unified_diff(
        a, b, fromfile=_rel(base_ctx.spec), tofile=_rel(STATE.spec), lineterm=""))
    added = sum(1 for line in lines if line.startswith("+") and not line.startswith("+++"))
    removed = sum(1 for line in lines if line.startswith("-") and not line.startswith("---"))
    if len(lines) > 400:
        lines = lines[:400] + ["…（差异过长，已截断）"]
    return {"ok": True, "same": False, "added": added, "removed": removed,
            "diff": "\n".join(lines)}


def act_set_context(body):
    """切换当前项目上下文：body.manifest 为工作区内的上下文清单路径。"""
    global STATE
    manifest = body.get("manifest") if isinstance(body, dict) else None
    if not manifest:
        raise ValueError("缺 manifest：项目上下文清单的工作区相对路径")
    STATE = ProjectContext.load(_safe(manifest, must_exist=True), workspace_root=ROOT)
    return {"ok": True, "state": _context_state()}


def _sheet_brief(sh):
    """页的只读摘要：给协作方看结构，不给整份正文。"""
    blocks = sh.get("blocks") or []
    return {
        "id": sh.get("id"),
        "section": sh.get("section"),
        "section_id": sh.get("section_id"),
        "title": sh.get("title"),
        "page_type": detect_page_type(sh),
        "block_count": len(blocks),
        "roles": [b.get("role") for b in blocks if isinstance(b, dict)],
    }


def act_snapshot(_body):
    """只读快照：协作方（DSH agent 或人）据此写变更提案，不得直接改文件。

    返回当前项目的修订号、内容哈希、大纲树、页规格摘要、预览与批注位置。
    不含正文推断，不含出件产物，不做任何写入。
    """
    spec = _read_json(STATE.spec, {})
    notes = _read_json(STATE.notes, [])
    outline_path = _outline_path()
    try:
        outline = outline_mod.load(outline_path)
        outline_err = None
    except Exception as e:                                       # noqa: BLE001
        outline, outline_err = {}, str(e)
    chapters = []
    for ch in outline.get("chapters", []):
        chapters.append({
            "id": ch.get("id"), "no": ch.get("no"), "name": ch.get("name"),
            "sections": [{"id": s.get("id"), "no": s.get("no"), "name": s.get("name")}
                         for s in ch.get("sections", [])],
        })
    preview = os.path.join(STATE.workdir, "预览B", "预览.html")
    files = {}
    for key, p in (("spec", STATE.spec), ("notes", STATE.notes),
                   ("outline", outline_path)):
        files[key] = {"path": _rel(p), "sha": _file_sha(p),
                      "exists": os.path.exists(p)}
    return {
        "ok": True,
        "project": STATE.name,
        "manifest": _rel(STATE.manifest),
        "revision": _rev_state(STATE.spec)["revision"],
        "notes_revision": _rev_state(STATE.notes)["revision"],
        "outline_revision": outline.get("revision", 0),
        "outline_error": outline_err,
        "files": files,
        "spec": {
            "meta": spec.get("meta", {}),
            "sheet_count": len(spec.get("sheets", [])),
            "sheets": [_sheet_brief(sh) for sh in spec.get("sheets", [])],
        },
        "outline": {"path": _rel(outline_path), "chapters": chapters,
                    "edited": os.path.exists(
                        os.path.join(STATE.workdir, "outline-编辑后.json"))},
        "notes": {"path": _rel(STATE.notes), "count":
                  len(notes) if isinstance(notes, list) else 0},
        "preview": {"path": _rel(preview), "exists": os.path.exists(preview)},
        "workdir": _rel(STATE.workdir),
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }


def act_proposal_save(body):
    """收提案：只校验结构并落盘到 <workdir>\\提案\\，不改任何正式文件。

    同一 id 已存在且状态不是 pending 时拒绝覆盖，避免把已批／已拒的提案
    改头换面重新提交。
    """
    if not isinstance(body, dict):
        raise ValueError("请求体必须是对象")
    raw = body.get("proposal")
    if not isinstance(raw, dict):
        raise ValueError("缺 proposal 对象")
    try:
        proposal_mod.validate(raw)
    except proposal_mod.ProposalError as e:
        _audit("proposal/save", target=raw.get("id"), ok=False, error=e,
               proposal_id=raw.get("id") if isinstance(raw.get("id"), str) else None,
               phase="received")
        raise ValueError("提案校验失败：%s" % e) from None
    path = _safe(proposal_mod.proposal_path(STATE.workdir, raw["id"]), write=True)
    if os.path.exists(path):
        try:
            old = proposal_mod.load(STATE.workdir, raw["id"])
        except proposal_mod.ProposalError:
            old = None
        if old and old.get("status") != "pending":
            raise ValueError("提案 %s 已是 %s 状态，不得覆盖"
                             % (raw["id"], old.get("status")))
    proposal_mod.save(STATE.workdir, raw)
    _audit("proposal/save", target=_rel(path), rev_before=raw.get("base_revision"),
           rev_after=raw.get("base_revision"), proposal_id=raw["id"],
           phase="received")
    return {"ok": True, "id": raw["id"], "path": _rel(path),
            "status": raw.get("status", "pending"), "ops": len(raw["ops"])}


def act_proposal_list(_body):
    """列提案：按时间倒序；坏件单列，不打断整表。"""
    got = proposal_mod.list_all(STATE.workdir)
    return {"ok": True, "dir": _rel(proposal_mod.proposal_dir(STATE.workdir)),
            "count": len(got["items"]), "items": got["items"], "bad": got["bad"]}


def act_proposal_get(body):
    """读一份提案。"""
    if not isinstance(body, dict):
        raise ValueError("请求体必须是对象")
    pid = body.get("id")
    try:
        data = proposal_mod.load(STATE.workdir, pid)
    except proposal_mod.ProposalError as e:
        raise ValueError(str(e)) from None
    return {"ok": True, "proposal": data,
            "path": _rel(proposal_mod.proposal_path(STATE.workdir, pid))}


def _proposal_load(pid):
    try:
        return proposal_mod.load(STATE.workdir, pid)
    except proposal_mod.ProposalError as e:
        raise ValueError(str(e)) from None


def act_proposal_diff(params):
    """只读：逐动作给出「当前规格／大纲 → 提案载荷」的差异；不写任何文件。"""
    if params is not None and not isinstance(params, dict):
        raise ValueError("参数必须是对象")
    params = params or {}
    pid = str(params.get("id") or "").strip()
    if not pid:
        raise ValueError("缺 id")
    prop = _proposal_load(pid)
    spec = _read_json(STATE.spec, {})
    outline = get_outline()
    items = []
    for i, op in enumerate(prop.get("ops") or []):
        action = str(op.get("action") or "")
        p = op.get("payload") if isinstance(op.get("payload"), dict) else {}
        row = {"index": i, "action": action, "kind": _HISTORY_KIND.get(action, "other"),
               "warnings": []}
        if action in ("spec/block", "spec/drag", "spec/text", "spec/page_type",
                      "spec/split", "spec/merge", "spec/section", "spec/page"):
            page = str(p.get("page") or "")
            row["page"] = page
            sh = _hs_sheet(spec, page)
            if sh is None:
                row["warnings"].append("当前规格无此页：%s" % page)
                items.append(row)
                continue
            blocks = sh.get("blocks") or []
            if action == "spec/block":
                bi = p.get("block")
                if isinstance(bi, int) and 0 <= bi < len(blocks):
                    b = blocks[bi]
                    row.update({"block": bi, "role": b.get("role")})
                    keys = ("col", "span", "row", "rows", "vband")
                    row["from"] = {k: b.get(k) for k in keys if k in p}
                    row["to"] = {k: p.get(k) for k in keys if k in p}
                    if b.get("role") == "figure" and any(k in row["to"] for k in ("row", "rows")):
                        row["warnings"].append("figure 不支持 row／rows")
                else:
                    row["warnings"].append("当前规格无块：%s" % bi)
            elif action == "spec/drag":
                bi = p.get("block")
                if isinstance(bi, int) and 0 <= bi < len(blocks):
                    b = blocks[bi]
                    row.update({"block": bi, "role": b.get("role")})
                    row["from"] = {"col": b.get("col"), "row": b.get("row"),
                                   "span": b.get("span"), "rows": b.get("rows")}
                    try:
                        col, rr = ratio_to_grid(p.get("x"), p.get("y"))
                        row["to"] = {"col": col, "row": rr,
                                     "span": int(p["span"]) if p.get("span") is not None else b.get("span"),
                                     "rows": int(p["rows"]) if p.get("rows") is not None else b.get("rows")}
                    except (TypeError, ValueError):
                        row["warnings"].append("x／y 或 span／rows 非法")
                    if b.get("role") == "figure":
                        row["warnings"].append("figure 不支持网格拖拽（请走 spec/block 的 col／span／vband）")
                else:
                    row["warnings"].append("当前规格无块：%s" % bi)
            elif action == "spec/text":
                bi = p.get("block")
                if isinstance(bi, int) and 0 <= bi < len(blocks):
                    b = blocks[bi]
                    row.update({"block": bi, "role": b.get("role")})
                    item = p.get("item") if isinstance(p.get("item"), int) else None
                    if item is not None:
                        row["item"] = item
                    row["before"] = _hs_cut(_hs_text_of_block(b, item), 120)
                    row["after"] = _hs_cut(p.get("text"), 120)
                else:
                    row["warnings"].append("当前规格无块：%s" % bi)
            elif action == "spec/page_type":
                row["before"] = sh.get("page_type") or "A"
                row["after"] = str(p.get("page_type") or "").upper()
            elif action == "spec/split":
                row["at_row"] = p.get("at_row")
                rs = [b.get("row") for b in blocks if isinstance(b.get("row"), int)]
                if rs and isinstance(p.get("at_row"), int) and not (min(rs) < p.get("at_row") <= max(rs)):
                    row["warnings"].append("at_row 不在可拆分范围")
            elif action == "spec/merge":
                row["with_page"] = p.get("with_page")
                if _hs_sheet(spec, str(p.get("with_page") or "")) is None:
                    row["warnings"].append("当前规格无并入页：%s" % p.get("with_page"))
            elif action == "spec/section":
                row["before"] = {"section": sh.get("section"), "section_id": sh.get("section_id")}
                row["after"] = {"section": p.get("section"), "section_id": p.get("section_id")}
            elif action == "spec/page":
                pa = str(p.get("action") or "")
                row["page_action"] = pa
                if pa == "move":
                    row["direction"] = p.get("direction")
                if pa == "remove" and len(spec.get("sheets") or []) <= 1:
                    row["warnings"].append("至少保留一页，删除将失败")
        elif action == "outline":
            sub = str(p.get("action") or "")
            row["action"] = sub
            row["kind"] = "outline"
            if sub in ("rename_chapter", "move_chapter", "rename_section", "move_section"):
                key = "chapter_id" if sub.endswith("chapter") else "section_id"
                oid = str(p.get(key) or "")
                found = None
                if oid:
                    for ch in (outline.get("chapters") or []):
                        if sub.endswith("chapter") and ch.get("id") == oid:
                            found = ch
                        for sec in ch.get("sections") or []:
                            if sub.endswith("section") and sec.get("id") == oid:
                                found = sec
                if found is None:
                    row["warnings"].append("当前大纲无此%s：%s"
                                           % ("章" if sub.endswith("chapter") else "节", oid))
                else:
                    row["id"] = oid
                    if sub.startswith("rename"):
                        row["before"] = found.get("name")
                        row["after"] = p.get("name")
                    else:
                        row["before"] = found.get("no")
                        row["after"] = p.get("to_index")
        items.append(row)
    return {"ok": True, "id": prop.get("id"), "status": prop.get("status"),
            "base_revision": prop.get("base_revision"), "items": items}


def act_proposal_note(body):
    """给提案追加审阅意见（只追加、不改状态、不写规格）；审计 proposal/note。"""
    if not isinstance(body, dict):
        raise ValueError("请求体必须是对象")
    pid = str(body.get("id") or "").strip()
    if not pid:
        raise ValueError("缺 id")
    text = str(body.get("text") or "").strip()
    if not text:
        raise ValueError("意见不能为空")
    if len(text) > 500:
        raise ValueError("意见过长（最多 500 字）")
    actor = str(body.get("actor") or "workbench").strip() or "workbench"
    prop = _proposal_load(pid)
    path = proposal_mod.proposal_path(STATE.workdir, pid)
    notes = prop.get("review_notes")
    if not isinstance(notes, list):
        notes = []
    note = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "actor": actor, "text": text}
    notes.append(note)
    prop["review_notes"] = notes
    _write_json(path, prop)
    _audit("proposal/note", target=_rel(path), proposal_id=pid, phase="review_note", actor=actor)
    return {"ok": True, "id": pid, "note": note, "notes": notes, "proposal": prop}


def _edited_copies():
    """提案可能改到的副本，含其修订号侧车——侧车不回滚，修订号就会停在
    失败那次的数值，下次审批会拿错误的基线去比对。"""
    bases = [os.path.join(STATE.workdir, "spec-编辑后.json"),
             os.path.join(STATE.workdir, "outline-编辑后.json"),
             os.path.join(STATE.workdir, "outline-编辑后.md")]
    return bases + [p + REV_SUFFIX for p in bases]


def _snapshot_copies():
    """记下副本现状（字节＋是否存在），供整体回滚用。"""
    got = {}
    for p in _edited_copies():
        got[p] = (True, open(p, "rb").read()) if os.path.exists(p) else (False, b"")
    return got


def _restore_copies(saved):
    """回滚副本；被删的补回，被改的写回原字节。"""
    for p, (existed, data) in saved.items():
        if existed:
            os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
            with open(p, "wb") as f:
                f.write(data)
        elif os.path.exists(p):
            os.remove(p)


def _apply_ops(ops):
    """按序执行提案动作；任一失败即抛出，由调用方整体回滚。

    动作只走 ROUTES 里已有的实现，不另开写通道；payload 原样作为请求体。
    """
    results = []
    for i, op in enumerate(ops):
        action = op["action"]
        spec = proposal_mod.OPS.get(action)
        if not spec:
            raise ValueError("ops[%d] 动作不在白名单：%r" % (i, action))
        fn = ROUTES.get(spec["route"])
        if not fn:
            raise ValueError("ops[%d] 动作 %s 无对应实现（%s）" % (i, action, spec["route"]))
        payload = dict(op.get("payload") or {})
        try:
            res = fn(payload)
        except (ValueError, pagespec.SpecError) as e:
            raise ValueError("ops[%d]（%s）执行失败：%s" % (i, action, e)) from None
        results.append({"action": action, "ok": bool(res.get("ok", True)),
                        "revision": res.get("revision")})
        if not res.get("ok", True):
            raise ValueError("ops[%d]（%s）未成功：%s"
                             % (i, action, res.get("error") or res.get("log") or ""))
    return results


def act_proposal_decide(body):
    """审批提案：approve 写回副本并重预览；reject 只改状态。

    三条判据：
      1. 只有 pending 可批，已决提案不再动；
      2. 基线已变（当前页规格 revision ≠ base_revision）即标 stale 并 409，
         不拿旧提案套新规格；
      3. 写回全有或全无——任一动作失败即回滚副本，提案保持 pending。
    """
    global STATE
    if not isinstance(body, dict):
        raise ValueError("请求体必须是对象")
    pid = body.get("id")
    decision = str(body.get("decision") or "").strip().lower()
    if decision not in ("approve", "reject"):
        raise ValueError("decision 只支持 approve／reject，得到 %r" % (body.get("decision"),))
    actor = str(body.get("actor") or "workbench").strip() or "workbench"
    try:
        proposal = proposal_mod.load(STATE.workdir, pid)
    except proposal_mod.ProposalError as e:
        raise ValueError(str(e)) from None

    if proposal.get("status") != "pending":
        raise ValueError("提案 %s 已是 %s 状态，不再受理" % (pid, proposal.get("status")))

    path = proposal_mod.proposal_path(STATE.workdir, pid)

    if decision == "reject":
        proposal["status"] = "rejected"
        proposal["decided_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        proposal["decided_by"] = actor
        proposal_mod.save(STATE.workdir, proposal)
        _audit("proposal/reject", target=_rel(path), rev_before=proposal["base_revision"],
               rev_after=_rev_state(STATE.spec)["revision"], actor=actor,
               proposal_id=pid, phase="rejected")
        return {"ok": True, "id": pid, "status": "rejected",
                "applied": [], "path": _rel(path)}

    current = _rev_state(STATE.spec)["revision"]
    if proposal["base_revision"] != current:
        proposal["status"] = "stale"
        proposal["stale_reason"] = ("提案基于 revision=%s，当前为 %s"
                                    % (proposal["base_revision"], current))
        proposal_mod.save(STATE.workdir, proposal)
        _audit("proposal/stale", target=_rel(path),
               rev_before=proposal["base_revision"], rev_after=current, ok=False,
               error=proposal["stale_reason"], actor=actor, proposal_id=pid,
               phase="stale")
        raise Conflict("提案已过期：%s；请重新取快照后再提" % proposal["stale_reason"])

    saved = _snapshot_copies()
    old_spec = STATE.spec
    scope_old, _ = _proposal_scope(pid)
    try:
        applied = _apply_ops(proposal["ops"])
    except Exception as e:
        _proposal_unscope(scope_old)
        _restore_copies(saved)
        STATE = replace(STATE, spec=old_spec)
        _audit("proposal/apply", target=_rel(path),
               rev_before=proposal["base_revision"], ok=False,
               error="已整体回滚：%s" % e,
               actor=actor, proposal_id=pid, phase="apply_failed")
        raise ValueError("提案写回失败，已整体回滚：%s" % e) from None
    _proposal_unscope(scope_old)

    after = _rev_state(STATE.spec)["revision"]
    proposal["status"] = "approved"
    proposal["decided_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    proposal["decided_by"] = actor
    proposal["applied"] = applied
    proposal["revision_after"] = after
    proposal_mod.save(STATE.workdir, proposal)
    _audit("proposal/approve", target=_rel(path),
           rev_before=proposal["base_revision"], rev_after=after, actor=actor,
           proposal_id=pid, phase="approved")

    preview = {"ok": False, "skipped": True}
    if body.get("preview", True):
        try:
            got = act_preview({})
            preview = {"ok": bool(got.get("ok")), "code": got.get("code"),
                       "html": got.get("html")}
        except Exception as e:                                   # noqa: BLE001
            # 重预览失败不回退已批准的写回：写回是事实，预览可重跑。
            preview = {"ok": False, "error": str(e)[:300]}
    return {"ok": True, "id": pid, "status": "approved", "applied": applied,
            "revision": after, "path": _rel(path), "preview": preview}


MAX_BATCH = 100


def act_proposal_batch(body):
    """批量审批：按 ids 顺序逐份走 act_proposal_decide，逐条记结果。

    语义与单条一致，不另开写通道：
      - 每份提案各自按 base_revision 校验；批准一份会推进 revision，
        同基线的后续提案随之判 stale——乐观并发下这是应有结果；
      - 部分成功是正常结果：返回逐条 results 与计数，HTTP 仍 200；
        请求本身不合法（空 ids、重复 id、非法 decision、超上限）才 400；
      - 全部处理完只重预览一次（仅当有成功批准且 preview 未关闭）；
      - 每份提案的审批各自由 act_proposal_decide 记审计，另加一行
        proposal/batch 汇总（成功数、失败数、revision 前后值）。
    """
    if not isinstance(body, dict):
        raise ValueError("请求体必须是对象")
    decision = str(body.get("decision") or "").strip().lower()
    if decision not in ("approve", "reject"):
        raise ValueError("decision 只支持 approve／reject，得到 %r" % (body.get("decision"),))
    ids = body.get("ids")
    if not isinstance(ids, list) or not ids:
        raise ValueError("ids 必须是非空数组")
    if len(ids) > MAX_BATCH:
        raise ValueError("一次最多审批 %d 份提案，得到 %d 份" % (MAX_BATCH, len(ids)))
    seen = set()
    for pid in ids:
        if not isinstance(pid, str) or not pid.strip():
            raise ValueError("ids 每项必须是非空字符串")
        if pid in seen:
            raise ValueError("ids 有重复：%s" % pid)
        seen.add(pid)
    actor = str(body.get("actor") or "workbench").strip() or "workbench"
    rev_before = _rev_state(STATE.spec)["revision"]
    results = []
    for pid in ids:
        item = {"id": pid}
        try:
            got = act_proposal_decide({
                "id": pid, "decision": decision, "actor": actor, "preview": False})
            item.update({"ok": True, "status": got.get("status"),
                         "revision": got.get("revision"),
                         "applied": got.get("applied")})
        except Conflict as e:
            item.update({"ok": False, "status": "stale", "error": str(e)})
        except ValueError as e:
            # 失败原因已由单条审批写审计；读回当前状态（可能仍是 pending）。
            item.update({"ok": False, "error": str(e)})
            try:
                item["status"] = proposal_mod.load(STATE.workdir, pid).get("status")
            except proposal_mod.ProposalError:
                item["status"] = "missing"
        results.append(item)

    rev_after = _rev_state(STATE.spec)["revision"]
    ok_n = sum(1 for x in results if x["ok"])
    fail_n = len(results) - ok_n
    all_ok = fail_n == 0
    preview = {"skipped": True}
    if (decision == "approve" and ok_n > 0 and body.get("preview", True)):
        try:
            got = act_preview({})
            preview = {"ok": bool(got.get("ok")), "code": got.get("code"),
                       "html": got.get("html")}
        except Exception as e:                                   # noqa: BLE001
            # 与单条一致：预览失败不回退已批准的写回。
            preview = {"ok": False, "error": str(e)[:300]}
    label = "批准" if decision == "approve" else "拒绝"
    detail = "；".join("%s（%s）" % (x["id"], x.get("error") or x.get("status"))
                      for x in results if not x["ok"])[:400]
    _audit("proposal/batch",
           target=_rel(proposal_mod.proposal_dir(STATE.workdir)),
           rev_before=rev_before, rev_after=rev_after, ok=all_ok,
           error=None if all_ok else "%s %d 成功，%d 失败：%s"
           % (label, ok_n, fail_n, detail), actor=actor)
    return {"ok": all_ok, "decision": decision, "total": len(results),
            "ok_count": ok_n, "failed_count": fail_n, "results": results,
            "revision_before": rev_before, "revision_after": rev_after,
            "preview": preview}


ROUTES = {
    "/api/generate/preview": act_preview,
    "/api/notes/apply": act_notes_apply,
    "/api/build": act_build,
    "/api/verify": act_verify,
    "/api/open-output": act_open_output,
    "/api/status": act_status,
    "/api/context": act_set_context,
    "/api/snapshot": act_snapshot,
    "/api/proposal": act_proposal_save,
    "/api/proposal/get": act_proposal_get,
    "/api/proposal/list": act_proposal_list,
    "/api/proposal/note": act_proposal_note,
    "/api/proposal/decide": act_proposal_decide,
    "/api/proposal/batch": act_proposal_batch,
    "/api/projects/create": act_create_project,
    "/api/spec/block": act_edit_block,
    "/api/spec/page": act_page_edit,
    "/api/spec/text": act_edit_block_text,
    "/api/spec/page_type": act_page_type,
    "/api/spec/split": act_page_split,
    "/api/spec/drag": act_drag_block,
    "/api/spec/section": act_set_section,
    "/api/outline": act_outline,
    "/api/spec/merge": act_page_merge,
    "/api/spec/reset": act_reset_spec,
    "/api/spec/undo": act_undo_spec,
    "/api/spec/redo": act_redo_spec,
    "/api/spec/revert": act_revert_spec,
    "/api/spec/diff": act_spec_diff,
}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False))

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            n = 0
        if not n:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return {}

    def do_GET(self):
        path = self.path.split("?")[0]
        try:
            if path in ("/", "/index.html"):
                with open(os.path.join(UI_DIR, "index.html"), encoding="utf-8") as f:
                    self._send(200, f.read(), "text/html; charset=utf-8")
                return
            if path.startswith("/static/"):
                rel = path[len("/static/"):]
                p = _safe(os.path.join(UI_DIR, rel), must_exist=True)
                ext = os.path.splitext(p)[1].lower()
                ctype = {".js": "text/javascript; charset=utf-8",
                         ".css": "text/css; charset=utf-8",
                         ".html": "text/html; charset=utf-8",
                         ".svg": "image/svg+xml", ".png": "image/png",
                         ".json": "application/json; charset=utf-8"}.get(
                             ext, "application/octet-stream")
                with open(p, "rb") as f:
                    self._send(200, f.read(), ctype)
                return
            if path == "/api/spec":
                self._json(200, _read_json(STATE.spec, {}))
                return
            if path == "/api/spec/revision":
                self._json(200, {"ok": True, "spec": _rel(STATE.spec),
                                 **_rev_state(STATE.spec)})
                return
            if path == "/api/notes":
                self._json(200, _read_json(STATE.notes, []))
                return
            if path == "/api/notes/revision":
                self._json(200, {"ok": True, "notes": _rel(STATE.notes),
                                 **_rev_state(STATE.notes)})
                return
            if path == "/api/snapshot":
                self._json(200, act_snapshot({}))
                return
            if path == "/api/proposal/list":
                self._json(200, act_proposal_list({}))
                return
            if path == "/api/proposal/diff":
                qs = {k: v[-1] for k, v in parse_qs(urlsplit(self.path).query).items()}
                try:
                    self._json(200, act_proposal_diff(qs))
                except ValueError as e:
                    self._json(400, {"ok": False, "error": str(e)})
                return
            if path == "/api/status":
                self._json(200, act_status({}))
                return
            if path == "/api/projects":
                self._json(200, act_list_projects({}))
                return
            if path == "/api/outline/tree":
                self._json(200, get_outline())
                return
            if path == "/api/preview-file":
                # 预览页本体（供 iframe 嵌入）
                p = _safe(os.path.join(STATE.workdir, "预览B", "预览.html"),
                          must_exist=True)
                with open(p, encoding="utf-8") as f:
                    self._send(200, f.read(), "text/html; charset=utf-8")
                return
            if path == "/api/audit/log":
                # 只读操作日志：按页／来源／动作前缀／结果／关键词筛选
                qs = {k: v[-1] for k, v in parse_qs(urlsplit(self.path).query).items()}
                try:
                    self._json(200, act_audit_log(qs))
                except ValueError as e:
                    self._json(400, {"ok": False, "error": str(e)})
                return
            if path == "/api/history":
                # 只读历史摘要：用户语言 summary＋Agents detail（S3-R4-C）
                qs = {k: v[-1] for k, v in parse_qs(urlsplit(self.path).query).items()}
                try:
                    self._json(200, act_history(qs))
                except ValueError as e:
                    self._json(400, {"ok": False, "error": str(e)})
                return
            self._send(404, "not found", "text/plain; charset=utf-8")
        except Exception as e:                                  # noqa: BLE001
            self._json(500, {"ok": False, "error": str(e),
                             "trace": traceback.format_exc()[-1500:]})

    def do_POST(self):
        path = self.path.split("?")[0]
        try:
            if path == "/api/spec":
                body = self._body()
                if not isinstance(body, dict):
                    self._json(400, {"ok": False, "error": "请求体必须是对象"})
                    return
                spec = body.get("spec")
                if not isinstance(spec, dict):
                    self._json(400, {"ok": False, "error": "缺 spec 对象"})
                    return
                try:
                    p = _safe(body.get("path") or STATE.spec, write=True)
                    before = _rev_state(p)["revision"]
                    _guard_revision(body, p, before)
                except ValueError as e:
                    _audit("spec/save", target=body.get("path") or STATE.spec,
                           ok=False, error=e)
                    self._json(400, {"ok": False, "error": str(e)})
                    return
                except Conflict as e:
                    _audit("spec/save", target=_rel(p), rev_before=before,
                           ok=False, error=e)
                    self._json(409, {"ok": False, "error": str(e), "revision": before})
                    return
                try:
                    pagespec.validate(spec, tokens_of())
                except pagespec.SpecError as e:
                    _audit("spec/save", target=_rel(p), rev_before=before,
                           ok=False, error=e)
                    self._json(400, {"ok": False, "error": "页规格校验失败：%s" % e})
                    return
                _write_json(p, spec)
                after = _rev_bump(p)
                _audit("spec/save", target=_rel(p), rev_before=before, rev_after=after)
                self._json(200, {"ok": True, "path": _rel(p), "revision": after})
                return
            if path == "/api/notes":
                body = self._body()
                notes = body if isinstance(body, list) else body.get("notes", [])
                errs = validate_notes(notes)
                if errs:
                    self._json(400, {"ok": False, "error": "批注校验失败", "errors": errs})
                    return
                try:
                    p = _safe(STATE.notes, write=True)
                    before = _rev_state(p)["revision"]
                    _guard_revision(body if isinstance(body, dict) else {}, p, before)
                except ValueError as e:
                    self._json(400, {"ok": False, "error": str(e)})
                    return
                except Conflict as e:
                    self._json(409, {"ok": False, "error": str(e), "revision": before})
                    return
                _write_json(p, notes)
                after = _rev_bump(p)
                _audit("notes/save", target=_rel(p), rev_before=before, rev_after=after)
                self._json(200, {"ok": True, "count": len(notes), "path": _rel(p),
                                 "revision": after})
                return
            fn = ROUTES.get(path)
            if not fn:
                self._send(404, "not found", "text/plain; charset=utf-8")
                return
            with LOCK:
                result = fn(self._body())
            self._json(200, result)
        except Conflict as e:
            self._json(409, {"ok": False, "error": str(e)})
        except ValueError as e:
            # 各 act_* 的输入校验一律抛 ValueError（缺字段、无此页、非法动作…），
            # 属请求错误而非服务端故障，须回 400；SpecError 等不在此列。
            self._json(400, {"ok": False, "error": str(e)})
        except subprocess.TimeoutExpired:
            self._json(504, {"ok": False, "error": "脚本超时"})
        except Exception as e:                                  # noqa: BLE001
            self._json(500, {"ok": False, "error": str(e),
                             "trace": traceback.format_exc()[-1500:]})


def make_server(port=0):
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    return srv


def main():
    import argparse
    ap = argparse.ArgumentParser(description="AutoAtlasLayout 后端")
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--window", action="store_true", help="以独立窗口打开（pywebview）")
    a = ap.parse_args()
    os.makedirs(LOGS, exist_ok=True)
    srv = make_server(a.port)
    port = srv.server_address[1]
    url = "http://127.0.0.1:%d/" % port
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    print(WINDOW_TITLE + ":", url)
    if a.window:
        try:
            import webview
            webview.create_window(WINDOW_TITLE, url,
                                  width=1440, height=920, min_size=(1100, 700))
            webview.start(icon=ICON_PATH)
        except ImportError:
            print("未装 pywebview，改用默认浏览器")
            import webbrowser
            webbrowser.open(url)
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                pass
    else:
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            print("\n已停止")
    srv.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
