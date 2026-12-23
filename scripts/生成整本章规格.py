# -*- coding: utf-8 -*-
"""由 1206 整本解析（content.json）生成章页规格——v1.0.0 第一章验证。

只做编排，不写正文、不改原文：
    文字全部逐字取自 content.json（由 inputs\\样本_滨海新区中试基地\\2026年12月6日_中试基地.idml 解析）；
    不置图（图框/原图标注仍作为文字块保留，但不出图）；
    每张 sheets 对应 1206 原文的一页，顺序与原文一致（source_seq 记原页码）。

编排规则（确定性）：
    1. 每页一个 sheet：id = A-01…，section = 原文节号，title = 原文节名。
    2. 同页完全重复的文本块只保留一份（记 dedup）。
    3. 最后一块若为叙述句（≥25 字且含句号或换行）则作为 conclusion 条。
    4. 其余每块：「标题行 + 制表符缩进正文」→ subtitle ＋ body；
       短块（≤20 字）→ subtitle（加粗/字号≥18，或后接长块）或 note（图内小标注）；
       其余 → body。
    5. 网格：band 占第 1 行（节号 + 节名）；正文面板占第 2–3 行（有 conclusion 时）
       或第 2–4 行（无 conclusion 时）；conclusion 占第 4 行。按 3／4／2／1 栏顺序
       试排，取第一种能放下的；每块 body 合计不超过 max_chars_per_block。
       全 18pt 放不下时整页降为 note（14pt）再试，仍放不下则报错，不静默丢字。

用法：
    python scripts\\生成整本章规格.py <content.json> <输出spec.json> [--outline 输出outline.json]
                                       [--chapter 第一章前期分析]
"""
import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from aal import layout, pagespec, theme  # noqa: E402

CONTENT_DEFAULT = os.path.join(ROOT, "outputs", "_v100验收", "整本解析", "content.json")
TITLE_MAX = 26
CHUNK_MAX = 100


def block_text(b):
    return "\n".join(p.get("text", "") for p in b.get("paragraphs", [])).strip()


def norm(text):
    """只做空白规范化：\\u2028 当换行、去行尾空格、压缩多余空行。不改字。

    行首的制表符保留：它是「标题行 → 缩进正文」的分界，split_title 要用。
    """
    t = text.replace("\u2028", "\n").replace("\r", "")
    lines = [ln.rstrip(" \t") for ln in t.split("\n")]
    return "\n".join(lines).strip()


def split_title(text):
    """把块文本切成 (标题, 正文)：第一条以制表符开头的行之后算正文。"""
    lines = text.split("\n")
    head, body, in_body = [], [], False
    for ln in lines:
        if not in_body and ln.startswith("\t"):
            in_body = True
        (body if in_body else head).append(ln)
    title = " ".join(x.strip() for x in head if x.strip())
    rest = "\n".join(ln.strip("\t ") for ln in body if ln.strip())
    return title, rest


def chunk_text(text, limit=CHUNK_MAX):
    """把过长的正文按行／句切成不超过 limit 字的若干段，文字原样保留。"""
    out = []
    for line in text.split("\n"):
        line = line.strip()
        while len(line) > limit:
            cut = max(line.rfind("。", 0, limit), line.rfind("；", 0, limit),
                      line.rfind("，", 0, limit), line.rfind("、", 0, limit))
            if cut < limit // 2:
                cut = limit - 1
            out.append(line[:cut + 1])
            line = line[cut + 1:]
        if line:
            out.append(line)
    # 合并相邻短行，减少条目数
    merged = []
    for piece in out:
        if merged and len(merged[-1]) + 1 + len(piece) <= limit:
            merged[-1] = merged[-1] + "\n" + piece
        else:
            merged.append(piece)
    return merged


def classify_page(page, section_name):
    """解析一页原文 → {title, items[(role,text)], conclusion, dedup}。"""
    blocks = page.get("blocks") or []
    seen, uniq = set(), []
    dedup = 0
    for b in blocks:
        t = norm(block_text(b))
        if not t:
            continue
        # 判重忽略空白：「孵化\n基金」与「孵化基金」是同一块（原页重复排）
        key = re.sub(r"\s+", "", t)
        if key in seen:
            dedup += 1
            continue
        seen.add(key)
        uniq.append((b, t))
    items, conclusion = [], ""
    if uniq:
        last_b, last_t = uniq[-1]
        if len(last_t) >= 25 and ("。" in last_t or "\n" in last_t) and len(uniq) > 1:
            conclusion = last_t
            uniq = uniq[:-1]
    for i, (b, t) in enumerate(uniq):
        paras = b.get("paragraphs") or []
        if len(paras) > 1:
            first = norm(paras[0].get("text", ""))
            rest_text = norm("\n".join(p.get("text", "") for p in paras[1:]))
            if first and rest_text and len(first) <= 20:
                items.append(("subtitle", first))
                for ch in chunk_text(rest_text):
                    items.append(("body", ch))
                continue
        if "\n" in t:
            sub, body = split_title(t)
            if sub and body and len(sub) <= TITLE_MAX and len(body) >= 10:
                items.append(("subtitle", sub))
                for ch in chunk_text(body):
                    items.append(("body", ch))
                continue
        if len(t) <= 20:
            nxt = uniq[i + 1][1] if i + 1 < len(uniq) else ""
            p0 = (b.get("paragraphs") or [{}])[0]
            bold = bool(p0.get("bold"))
            size = p0.get("size") or 0
            if (bold and size >= 18) or len(nxt) >= 25:
                items.append(("subtitle", t.replace("\n", " ")))
            else:
                items.append(("note", t.replace("\n", " ")))
        else:
            for ch in chunk_text(t):
                items.append(("body", ch))
    return {"title": section_name, "items": items, "conclusion": conclusion,
            "dedup": dedup}


def _item(role, text):
    return {"role": role, "text": text}


def _style(role):
    return pagespec.style_of(role, theme.Tokens.load())


def _height(role, text, width, tk):
    it = {"role": role, "text": text, "style": pagespec.style_of(role, tk)}
    return layout.item_height(it, width, tk)


def _body_chars(items):
    return sum(len(t.replace("\n", "")) for r, t in items if r == "body")


def pack(items, ncols, nrows, tk):
    """把 items 依次装进 ncols 列、每列 nrows 高的面板；装不下返回 None。"""
    span = 12 // ncols
    width = span * tk.grid["col_w"] + (span - 1) * tk.grid["col_gutter"]
    inner = width - 2 * tk.cell_pad["x"]
    hmax = nrows * tk.grid["row_h"] + (nrows - 1) * tk.grid["row_gutter"]
    # layout 的判据：used（含起排 pad）> 格高 − pad + 0.5 才告警；
    # 这里累计的是不含起排 pad 的内容高，故可用高度 = 格高 − 2×pad + 0.5。
    avail = hmax - 2 * tk.cell_pad["y"] + 0.5
    maxchars = tk.max_chars_per_block
    cols, cur, used, chars = [], [], 0.0, 0
    for role, text in items:
        h = _height(role, text, inner, tk)
        add = h + (layout.ITEM_GAP if cur else 0.0)
        addc = len(text.replace("\n", "")) if role == "body" else 0
        if cur and (used + add > avail or chars + addc > maxchars):
            cols.append(cur)
            cur, used, chars = [], 0.0, 0
            add = h
            addc = len(text.replace("\n", "")) if role == "body" else 0
        if add > avail or addc > maxchars:
            return None
        cur.append((role, text))
        used += add
        chars += addc
    if cur:
        cols.append(cur)
    if len(cols) > ncols:
        return None
    return {"ncols": ncols, "nrows": nrows, "span": span, "cols": cols}


def plan_page(items, conclusion, tk):
    """选一种排得下的方案：先全字号，排不下再整页降为小字；都不行抛错。"""
    rows = 2 if conclusion else 3
    for compact in (False, True):
        cur = ([("note", t) if r in ("body", "subtitle") else (r, t) for r, t in items]
               if compact else list(items))
        for k in (3, 4, 2, 1):
            got = pack(cur, k, rows, tk)
            if got:
                got["compact"] = compact
                return got
    raise ValueError("页内容放不进网格：items=%d chars=%d"
                     % (len(items), sum(len(t) for _, t in items)))


def make_sheet(n, page, section_no, section_name, tk):
    got = classify_page(page, section_name)
    items, conclusion = got["items"], got["conclusion"]
    if not items and not conclusion:
        raise ValueError("第 %s 页没有可编排的文字" % page.get("seq"))
    plan = plan_page(items, conclusion, tk)
    band = {"role": "band", "col": 0, "span": 12, "row": 0, "rows": 1, "valign": "top",
            "items": [_item("mark", section_no), _item("title", section_name)]}
    blocks = [band]
    for ci, col in enumerate(plan["cols"]):
        if not col:
            continue
        blocks.append({"role": "panel", "col": ci * plan["span"], "span": plan["span"],
                       "row": 1, "rows": plan["nrows"], "valign": "top",
                       "items": [_item(r, t) for r, t in col]})
    if conclusion:
        blocks.append({"role": "conclusion", "col": 0, "span": 12, "row": 3, "rows": 1,
                       "text": conclusion})
    return {"id": "A-%02d" % n, "section": section_no, "title": section_name,
            "layout": "grid", "page_type": "A", "source_seq": page.get("seq"),
            "source_page": page.get("page_name"),
            "rules": [[20, 15, 405, "#C0392B"]], "blocks": blocks}


def build_spec(content, chapter, tk=None, created="2026-12-23"):
    tk = tk or theme.Tokens.load()
    secs = [s for s in content.get("sections", []) if s.get("chapter") == chapter]
    if not secs:
        raise ValueError("content.json 里没有章：%s" % chapter)
    sheets, stats = [], []
    for s in secs:
        for p in s["pages"]:
            n = len(sheets) + 1
            sheets.append(make_sheet(n, p, s["section_no"], s["section_name"], tk))
            got = classify_page(p, s["section_name"])
            stats.append({"seq": p.get("seq"), "id": "A-%02d" % n,
                          "section": s["section_no"], "items": len(got["items"]),
                          "dedup": got["dedup"], "chars": sum(len(t) for _, t in got["items"])
                          + len(got["conclusion"])})
    # content.json 的 chapter 形如「第一章前期分析」；章名取「第X章」之后的部分
    ch_name = re.sub(r"^第[^章]*章", "", chapter).strip() or chapter
    spec = {
        "meta": {
            "项目": "滨海新区高端医药与合成生物中试基地",
            "用途": "v1.0.0 第一章验证 · 以 2026-12-06 IDML 解析原文为唯一文字来源 · 暂不置图",
            "版本": "spec-ch1-1206-1.0",
            "生成": created,
            "说明": "文字逐字取自 outputs\\_v100验收\\整本解析\\content.json（1206 IDML 解析）；"
                    "每张 sheet 对应原文一页，source_seq 记原页码；暂不置图，原图标注作为 note 保留。",
        },
        "page": {"size_mm": [420, 297],
                 "margin_mm": {"top": 15, "bottom": 15, "left": 20, "right": 15}},
        "sheets": sheets,
    }
    return spec, stats, ch_name


def main():
    ap = argparse.ArgumentParser(description="由整本解析生成章页规格")
    ap.add_argument("content", nargs="?", default=CONTENT_DEFAULT)
    ap.add_argument("out", nargs="?", default=None)
    ap.add_argument("--outline", default=None)
    ap.add_argument("--chapter", default="第一章前期分析")
    a = ap.parse_args()
    content = json.load(open(a.content, encoding="utf-8"))
    spec, stats, ch_name = build_spec(content, a.chapter)
    if a.out:
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(spec, f, ensure_ascii=False, indent=1)
        print("spec:", a.out, "sheets", len(spec["sheets"]))
    if a.outline:
        secs = [s for s in content["sections"] if s.get("chapter") == a.chapter]
        outline = {"schema_version": 1, "revision": 0, "chapters": [{
            "id": "ch-01", "no": 1, "name": ch_name,
            "sections": [{"id": "sec-%s" % s["section_no"], "no": s["section_no"],
                          "name": s["section_name"]} for s in secs]}]}
        with open(a.outline, "w", encoding="utf-8") as f:
            json.dump(outline, f, ensure_ascii=False, indent=1)
        print("outline:", a.outline, "sections", len(secs))
    for st in stats:
        print("  A-%02d  seq %s  %s  items %s  dedup %s  chars %s" % (
            int(st["id"][2:]), st["seq"], st["section"], st["items"], st["dedup"], st["chars"]))
    print("total sheets:", len(spec["sheets"]))


if __name__ == "__main__":
    main()
