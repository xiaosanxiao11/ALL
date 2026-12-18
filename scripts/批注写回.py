# -*- coding: utf-8 -*-
"""批注写回：读批注 JSON → 改页规格 → 出差异 → 重生成预览。

批注格式（人工编写或预览点击后记录）：
[
  {"page":"A-01","block":1,"item":1,"action":"set_text","value":"……"},
  {"page":"A-01","block":1,"item":1,"action":"replace","old":"……","new":"……"},
  {"page":"A-01","action":"approve"},
  {"page":"A-01","block":2,"action":"move","col":4,"span":4},
  {"page":"A-01","action":"note","value":"……"}
]

约定：
    写回只改页规格副本（不覆盖输入件）；差异写 diff 文件；未识别的 action 报错不跳过。
    行内定位：block 为 sheets[].blocks 下标，item 为 panel/band 内 items 下标
    （非 panel 的块 item 可省或为 0）；figure 图注读写块上的 caption 字段。

用法：
    python 批注写回.py <页规格.json> <批注.json> <输出规格.json> [差异.md]
    产出规格后，再跑 生成预览.py 出图。
"""
import copy
import json
import os
import sys


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def find_block(spec, page_id, block_idx):
    for sh in spec["sheets"]:
        if sh["id"] == page_id:
            if block_idx is None:
                return sh, None
            if not (0 <= block_idx < len(sh["blocks"])):
                raise IndexError("页 %s 无块 %s（共 %d）" % (page_id, block_idx, len(sh["blocks"])))
            return sh, sh["blocks"][block_idx]
    raise KeyError("无此页：%s" % page_id)


def find_item(block, item_idx):
    if "items" in block:
        if item_idx is None or not (0 <= item_idx < len(block["items"])):
            raise IndexError("块无项 %s（共 %d）" % (item_idx, len(block.get("items", []))))
        return block["items"][item_idx]
    if item_idx not in (None, 0):
        raise IndexError("单文本块不接受 item=%s" % item_idx)
    return block


def _text_field(block):
    return "caption" if block.get("role") == "figure" else "text"


def slice_text(text, start, end):
    """取字符区间并校验：闭开区间 [start, end)，越界或倒序一律拒绝。"""
    try:
        s, e = int(start), int(end)
    except (TypeError, ValueError):
        raise ValueError("字符区间 start／end 必须是整数") from None
    n = len(text)
    if s < 0 or e < 0:
        raise ValueError("字符区间不能为负：%s..%s" % (s, e))
    if e < s:
        raise ValueError("字符区间倒序：%s..%s" % (s, e))
    if e > n:
        raise ValueError("字符区间越界：%s..%s（文本长 %d）" % (s, e, n))
    return text[s:e]


def _range_of(note, text):
    """取出并校验区间；声明了 quote 时比对区间文字，防止错位改字。"""
    start, end = note.get("start"), note.get("end")
    if start is None or end is None:
        raise ValueError("字符级批注须同时给出 start 与 end")
    got = slice_text(text, start, end)
    quote = note.get("quote")
    if quote is not None and got != quote:
        raise ValueError("区间文字与 quote 不符：区间是 %r，声明是 %r"
                         % (got, quote))
    return int(start), int(end), got


def _reorder_range_edits(notes):
    """同一项上的多条字符替换按 start 降序处理。

    为什么必须这样：改字会改变后续字符的下标，若从前往后改，
    后一条批注记的 start/end 就指向了错位文字，quote 校验会失败或改错字。
    从后往前改，前面批注的偏移不受影响。非区间批注保持原顺序。
    """
    indexed = list(enumerate(notes))
    # 同项的「字符批注」也参与排序：它们虽不改字，但引用的偏移
    # 会被同项上的改字操作破坏，必须一起按 start 降序处理。
    ranged = [(i, n) for i, n in indexed
              if n.get("action") in ("replace_range", "note")
              and n.get("start") is not None]
    if len(ranged) <= 1:
        return notes
    keys = {}
    for i, n in ranged:
        keys[i] = (n.get("page"), n.get("block"), n.get("item"))
    out = list(notes)
    for key in set(keys.values()):
        idxs = [i for i in keys if keys[i] == key]
        ordered = sorted(idxs, key=lambda i: -int(notes[i].get("start") or 0))
        slots = sorted(idxs)
        for slot, src in zip(slots, ordered):
            out[slot] = notes[src]
    return out


def apply(spec, notes):
    log = []
    for n in _reorder_range_edits(notes):
        pid = n.get("page")
        sh, blk = find_block(spec, pid, n.get("block"))
        act = n.get("action")
        if act == "approve":
            sh["approved"] = True
            log.append((pid, "批准页 %s" % pid, "approved=true"))
        elif act == "note":
            if n.get("start") is None and n.get("end") is None:
                sh.setdefault("page_notes", []).append(n.get("value", ""))
                log.append((pid, "页批注", n.get("value", "")))
            else:
                # 字符级批注：记录区间与原文，供界面高亮与回查。
                it = find_item(blk, n.get("item"))
                text = it.get(_text_field(blk), "")
                start, end, quote = _range_of(n, text)
                sh.setdefault("page_notes", []).append({
                    "value": n.get("value", ""),
                    "block": n.get("block"),
                    "item": n.get("item"),
                    "start": start, "end": end, "quote": quote,
                })
                log.append((pid, "字符批注 %d..%d" % (start, end),
                            "%s：%s" % (quote, n.get("value", ""))))
        elif act == "replace_range":
            it = find_item(blk, n.get("item"))
            field = _text_field(blk)
            text = it.get(field, "")
            start, end, quote = _range_of(n, text)
            new = n.get("new", "")
            it[field] = text[:start] + new + text[end:]
            log.append((pid, "块%s 项%s 字符替换 %d..%d"
                        % (n.get("block"), n.get("item"), start, end),
                        "%s → %s" % (quote[:30], new[:30])))
        elif act == "set_text":
            it = find_item(blk, n.get("item"))
            field = _text_field(blk)
            old = it.get(field, "")
            it[field] = n.get("value", "")
            log.append((pid, "块%s 项%s 全文替换" % (n.get("block"), n.get("item")),
                        "%s → %s" % (old[:40], it[field][:40])))
        elif act == "replace":
            it = find_item(blk, n.get("item"))
            field = _text_field(blk)
            old, new = n.get("old", ""), n.get("new", "")
            if old not in it.get(field, ""):
                raise ValueError("页 %s 块 %s：找不到待替换文字 %r"
                                 % (pid, n.get("block"), old[:30]))
            it[field] = it.get(field, "").replace(old, new, 1)
            log.append((pid, "块%s 项%s 局部替换" % (n.get("block"), n.get("item")),
                        "%s → %s" % (old[:30], new[:30])))
        elif act == "move":
            for k in ("col", "span", "row", "rows"):
                if k in n:
                    blk[k] = n[k]
            log.append((pid, "块%s 移位" % n.get("block"), json.dumps(
                {k: blk.get(k) for k in ("col", "span", "row", "rows")}, ensure_ascii=False)))
        else:
            raise ValueError("未识别 action：%r" % act)
    return log


def diff_lines(before, after):
    lines = []
    for sb, sa in zip(before["sheets"], after["sheets"]):
        for bi, (bb, ba) in enumerate(zip(sb["blocks"], sa["blocks"])):
            if bb.get("text") != ba.get("text"):
                lines.append("| %s | 块%d | text | 改 | %s → %s |"
                             % (sb["id"], bi, (bb.get("text") or "")[:24],
                                (ba.get("text") or "")[:24]))
            if bb.get("caption") != ba.get("caption"):
                lines.append("| %s | 块%d | caption | 改 | %s → %s |"
                             % (sb["id"], bi, (bb.get("caption") or "")[:24],
                                (ba.get("caption") or "")[:24]))
            for ii, (ib, ia) in enumerate(zip(bb.get("items", []), ba.get("items", []))):
                if ib.get("text") != ia.get("text"):
                    lines.append("| %s | 块%d.项%d | text | 改 | %s → %s |"
                                 % (sb["id"], bi, ii, ib.get("text", "")[:24],
                                    ia.get("text", "")[:24]))
            for k in ("col", "span", "row", "rows"):
                if bb.get(k) != ba.get(k):
                    lines.append("| %s | 块%d | %s | 改 | %s → %s |"
                                 % (sb["id"], bi, k, bb.get(k), ba.get(k)))
        if sb.get("approved") != sa.get("approved"):
            lines.append("| %s | — | approved | 改 | %s → %s |"
                         % (sb["id"], sb.get("approved"), sa.get("approved")))
    return lines


def main():
    src, notes_path, out_spec = sys.argv[1], sys.argv[2], sys.argv[3]
    diff_path = sys.argv[4] if len(sys.argv) > 4 else os.path.splitext(out_spec)[0] + ".diff.md"
    spec = load(src)
    before = copy.deepcopy(spec)
    notes = load(notes_path)
    log = apply(spec, notes)
    with open(out_spec, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False, indent=2)
    lines = diff_lines(before, spec)
    with open(diff_path, "w", encoding="utf-8") as f:
        f.write("# 批注写回差异\n\n| 页 | 位置 | 字段 | 类 | 前 → 后 |\n| :-- | :-- | :-- | :-- | :-- |\n")
        f.write("\n".join(lines) + "\n")
    print("应用批注 %d 条，变更 %d 处" % (len(log), len(lines)))
    for pid, what, detail in log:
        print("  [%s] %s：%s" % (pid, what, detail))
    print("规格:", out_spec)
    print("差异:", diff_path)


if __name__ == "__main__":
    main()
