# -*- coding: utf-8 -*-
"""版式系统（M1.5）：文档级页型随项目生成。

生成对象（由「项目条件 ＋ 目录大纲」推导，不写死样本值）：
    母版族      「正文母版」：每页左上角标（节号／节名／章名）+ 页脚页码；
                「章隔页」「目录页」：各自母版；无页眉线（规则 04 §二.9）
    章隔页      每章一页：章号、章名、主色横线；一类页面范式
    目录页      由目录大纲 md 生成一级章＋二级节条目；两栏；不标页码（M4 回填）
    页脚        页码居中 14pt，位置引用版心

几何与字号全部引用 theme 令牌；页对象带 page_type/master，块带 role，供一致性
校验与后续 InDesign 母版映射使用。
"""
from . import outline, theme


# ----------------------------------------------------------------- 目录大纲 ----
def parse_outline(path):
    """读 01/02 级目录（Markdown 或结构化 JSON）；底层唯一入口是 aal.outline。"""
    return outline.load(path)


CN_NUM = "一二三四五六七八九十"


def _cn(n):
    """1～40 的中文数字（用于「第N章」）。"""
    if n <= 10:
        return CN_NUM[n - 1]
    if n < 20:
        return "十" + (CN_NUM[n - 11] if n > 10 else "")
    tens, ones = divmod(n, 10)
    return CN_NUM[tens - 1] + "十" + (CN_NUM[ones - 1] if ones else "")


def _box(role, text, box, style, **extra):
    b = {"role": role, "text": text, "type": role,
         "box": [round(v, 2) for v in box], "style": style}
    b.update(extra)
    return b


def _tk(tokens):
    """取令牌：显式传入优先，缺省回落当前令牌（兼容旧调用）。"""
    return tokens if tokens is not None else theme.current()


def _st(size_key, font_key, color_key, tokens=None):
    tk = _tk(tokens)
    return {"size": tk.size[size_key], "font": tk.font[font_key],
            "color": tk.color[color_key]["hex"]}


# ----------------------------------------------------------------- 页面范式 ----
def chapter_page(ch, seq, tokens=None):
    """章隔页：章号大字、章名、主色横线；落版心左半。"""
    tk = _tk(tokens)
    live = tk.live_area()
    x0, x1 = live["x0"], live["x1"]
    y = live["y0"]
    blocks = [
        _box("chapter_no", "%02d" % ch["no"],
             [x0, y + 22, x1, y + 82],
             _st("chapter_no", "latin_bold", "primary", tk)),
        _box("chapter_title", ch["name"],
             [x0, y + 84, x1, y + 104],
             _st("chapter_title", "title", "ink", tk)),
        _box("chapter_rule", "",
             [x0, y + 112, x1, y + 112],
             {"stroke": tk.color["primary"]["hex"], "pt": tk.hairline_pt}),
    ]
    return {"id": "C%02d" % ch["no"], "page_type": "chapter_page", "master": "章隔页",
            "seq": seq, "chapter": ch["no"], "blocks": blocks}


def toc_page(outline, seq, page_numbers=None, tokens=None):
    """目录页：一级章 ＋ 二级节，按高度均衡分 3 栏。

    page_numbers: {节号: 页序}，M4 起回填真实页序；传 None 时不标页码。
    """
    tk = _tk(tokens)
    live = tk.live_area()
    blocks = [
        _box("toc_title", "目　录",
             [live["x0"], live["y0"], live["x1"], live["y0"] + 20],
             _st("toc_title", "title", "primary", tk)),
    ]
    chapters = outline["chapters"]
    cols = 3
    gutter = tk.grid["col_gutter"]
    col_w = (live["w"] - gutter * (cols - 1)) / cols
    top = live["y0"] + 28
    bottom = live["y1"]
    # 高度：章行 8.6、节行 6.2、章后空 2.4
    # 行高按字号算：18pt×1.2≈7.6mm、14pt×1.2≈5.9mm，再留余量，避免裁字
    h_ch = round(tk.size["toc_chapter"] * 0.3528 * 1.25 + 0.6, 1)   # ≈10.6
    h_sec = round(tk.size["toc_section"] * 0.3528 * 1.25 + 0.4, 1)  # ≈7.6
    h_gap = 2.0

    groups = []
    total = 0.0
    for ch in chapters:
        h = h_ch + len(ch["sections"]) * h_sec + h_gap
        total += h
        groups.append((ch, h))
    target = total / cols
    col_groups, cur, acc = [], [], 0.0
    for ch, h in groups:
        if cur and acc + h > target and len(col_groups) < cols - 1:
            col_groups.append(cur)
            cur, acc = [], 0.0
        cur.append(ch)
        acc += h
    col_groups.append(cur)

    warns = []
    for ci, group in enumerate(col_groups):
        x0 = live["x0"] + ci * (col_w + gutter)
        y = top
        for ch in group:
            blocks.append(_box("toc_chapter", "%02d　%s" % (ch["no"], ch["name"]),
                               [x0, y, x0 + col_w, y + h_ch - 0.6],
                               _st("toc_chapter", "title", "ink", tk)))
            y += h_ch
            for s in ch["sections"]:
                blocks.append(_box("toc_section", "%s　%s" % (s["no"], s["name"]),
                                   [x0 + 7, y, x0 + col_w, y + h_sec - 0.4],
                                   _st("toc_section", "body", "gray", tk)))
                if page_numbers is not None:
                    pn = page_numbers.get(s["no"])
                    blocks.append(_box("toc_page_no", "" if pn is None else str(pn),
                                       [x0 + col_w - 12, y, x0 + col_w, y + h_sec - 0.4],
                                       _st("toc_section", "latin_regular", "gray", tk),
                                       align="right"))
                y += h_sec
            y += h_gap
        if y > bottom + 0.5:
            warns.append("目录第 %d 栏高 %.1f mm 超版心 %.1f mm：须减条目字号或增栏"
                         % (ci + 1, y - top, bottom - top))
    return {"id": "TOC", "page_type": "toc", "master": "目录页", "seq": seq,
            "blocks": blocks, "warn": warns}


def corner_of(section_no, section_name, chapter_no, chapter_name, tokens=None):
    """正文母版角标：左上，无页眉线（规则 04 §二.9）。"""
    tk = _tk(tokens)
    live = tk.live_area()
    x0, y0 = live["x0"], live["y0"]
    return {
        "section_no": _box("mark", section_no or "", [x0, y0, x0 + 16, y0 + 6],
                           _st("mark", "latin_bold", "primary", tk)),
        "section_name": _box("section_name", section_name or "", [x0 + 18, y0, x0 + 78, y0 + 6],
                             _st("mark", "title", "primary", tk)),
        "chapter_name": _box("chapter_name", "第%s章　%s" % (_cn(chapter_no), chapter_name or ""),
                             [x0 + 80, y0, live["x1"], y0 + 6],
                             _st("note", "body", "gray", tk)),
    }


def footer(page_no, tokens=None):
    """页脚页码：版心下方居中，14pt（无页眉，规则 04 §二.9）。"""
    tk = _tk(tokens)
    live = tk.live_area()
    cx = (live["x0"] + live["x1"]) / 2.0
    return {"type": "footer", "text": str(page_no),
            "box": [cx - 12, live["y1"] + 3, cx + 12, live["y1"] + 9],
            "style": _st("footer", "latin_regular", "gray", tk)}


def content_master(tokens=None):
    """正文母版：承载角标三格与页脚，框体与样式在此定义一次。

    页脚用 InDesign 自动页码（出件时替换），角标文字按页 override。
    """
    tk = _tk(tokens)
    live = tk.live_area()
    x0, y0 = live["x0"], live["y0"]
    cx = (live["x0"] + live["x1"]) / 2.0
    return {
        "name": "正文母版",
        "items": [
            {"role": "corner_section_no", "text": "",
             "box": [x0, y0, x0 + 16, y0 + 6],
             "style": _st("mark", "latin_bold", "primary", tk)},
            {"role": "corner_section_name", "text": "",
             "box": [x0 + 18, y0, x0 + 78, y0 + 6],
             "style": _st("mark", "title", "primary", tk)},
            {"role": "corner_chapter_name", "text": "",
             "box": [x0 + 80, y0, live["x1"], y0 + 6],
             "style": _st("note", "body", "gray", tk)},
            {"role": "footer", "text": "", "auto_page_number": True,
             "box": [cx - 12, live["y1"] + 3, cx + 12, live["y1"] + 9],
             "style": _st("footer", "latin_regular", "gray", tk)},
        ],
    }


def build(spec, outline, with_page_numbers=False, tokens=None):
    """文档级版式：目录页 → 每章章隔页 → 章内页（页规格 sheets 按大纲章／节顺序落位）。

    with_page_numbers=True 时，先在章内页顺序上算出「节号→页序」，回填到目录页。
    页规格中有章或节不在大纲时显式报错，不得静默丢弃该 sheet。
    节可用 section_id 或旧的 section 编号引用；两者都有时须一致。
    """
    tk = _tk(tokens)
    by_no, by_id = {}, {}
    for ch in outline["chapters"]:
        for sec in ch["sections"]:
            by_no[sec["no"]] = (ch, sec)
            if sec.get("id"):
                by_id[sec["id"]] = (ch, sec)
    sheets_by_sec = {}
    orphan = []
    for sh in spec.get("sheets", []):
        sid = sh.get("section_id")
        no = str(sh.get("section", "")).strip()
        hit = None
        if sid:
            hit = by_id.get(sid)
            if hit is None:
                orphan.append("%s（section_id=%s）" % (sh.get("id", "?"), sid))
                continue
            if no and hit[1]["no"] != no:
                orphan.append("%s（section_id=%s 与 section=%s 不一致）"
                              % (sh.get("id", "?"), sid, no))
                continue
        elif no:
            hit = by_no.get(no)
        if hit is None:
            orphan.append("%s（section=%s）" % (sh.get("id", "?"), no or "空"))
            continue
        sec = hit[1]
        sheets_by_sec.setdefault(sec.get("id", sec["no"]), []).append(sh)
    if orphan:
        raise ValueError("页规格中有不在大纲的 sheet，请补大纲或移出规格：%s"
                         % "、".join(orphan))

    # 按大纲章／节顺序排页面序列；节号→页序取该节首页。
    seq = 2
    page_numbers = {}
    order = []
    for ch in outline["chapters"]:
        order.append(("chapter", ch, seq))
        seq += 1
        for sec in ch["sections"]:
            for sh in sheets_by_sec.get(sec.get("id", sec["no"]), []):
                order.append(("content", (ch, sec, sh), seq))
                page_numbers.setdefault(sec["no"], seq)
                seq += 1

    pages = [toc_page(outline, 1, page_numbers if with_page_numbers else None, tk)]
    for kind, data, sq in order:
        if kind == "chapter":
            pages.append(chapter_page(data, sq, tk))
        else:
            ch, sec, sh = data
            pg = dict(sh)
            pg["seq"] = sq
            pg["page_type"] = "content"
            pg["master"] = "正文母版"
            pg["section"] = sec["no"]
            pg["corner"] = corner_of(sec["no"], sec["name"], ch["no"], ch["name"], tk)
            pg["footer"] = footer(sq, tk)
            # 角标文字按页给出，框体与样式由母版承载。
            pg["masterOverrides"] = {
                "corner_section_no": pg["corner"]["section_no"]["text"],
                "corner_section_name": pg["corner"]["section_name"]["text"],
                "corner_chapter_name": pg["corner"]["chapter_name"]["text"],
            }
            pages.append(pg)
    return {"page_size_mm": [tk.page_w, tk.page_h],
            "margin_mm": dict(tk.margin),
            "masters": {"正文母版": content_master(tk)},
            "master_names": ["正文母版", "章隔页", "目录页"],
            "pages": pages}


# ------------------------------------------------------------------- 一致性 ----
def _signature(el, pos=True):
    """一致性签名。目录条目在不同栏，位置本来就不同，只比字号与色（pos=False）。"""
    st = el.get("style", {})
    if not pos:
        return (st.get("size"), st.get("color"))
    return (round(el["box"][0], 1), round(el["box"][2] - el["box"][0], 1),
            round(el["box"][3] - el["box"][1], 1),
            st.get("size"), st.get("color"))


def audit(built, outline):
    """一致性自检：同角色同几何/字号/色；页 id 唯一；目录条目与大纲一致。"""
    fails = []
    ids = set()
    sig = {}
    for pg in built["pages"]:
        pid = pg["id"]
        if pid in ids:
            fails.append("页 id 重复：%s" % pid)
        ids.add(pid)
        els = []
        if pg.get("page_type") == "content":
            els = list(pg.get("corner", {}).values()) + [pg.get("footer")]
        else:
            els = pg.get("blocks", [])
        for el in els:
            if not el:
                continue
            key = el["type"]
            is_toc = key in ("toc_chapter", "toc_section", "toc_page_no")
            s = _signature(el, pos=not is_toc)
            if key in sig and sig[key] != s:
                fails.append("同角色 %s 几何/字号/色不一致：%s vs %s" % (key, sig[key], s))
            sig.setdefault(key, s)

    # 目录条目与大纲逐条核对
    toc = [p for p in built["pages"] if p.get("page_type") == "toc"]
    if not toc:
        fails.append("缺目录页")
    else:
        want_ch = ["%02d　%s" % (c["no"], c["name"]) for c in outline["chapters"]]
        got_ch = [b["text"] for b in toc[0]["blocks"] if b["role"] == "toc_chapter"]
        if want_ch != got_ch:
            fails.append("目录一级章与大纲不一致")
        want_sec = ["%s　%s" % (s["no"], s["name"]) for c in outline["chapters"]
                    for s in c["sections"]]
        got_sec = [b["text"] for b in toc[0]["blocks"] if b["role"] == "toc_section"]
        if want_sec != got_sec:
            fails.append("目录二级节与大纲不一致（大纲 %d 条，目录 %d 条）"
                         % (len(want_sec), len(got_sec)))
        for w in toc[0].get("warn", []):
            fails.append("目录页：" + w)

    # 章隔页：每章恰一页、顺序与大纲一致
    ch_pages = [p for p in built["pages"] if p.get("page_type") == "chapter_page"]
    want_no = [c["no"] for c in outline["chapters"]]
    got_no = [p.get("chapter") for p in ch_pages]
    if want_no != got_no:
        fails.append("章隔页章号与大纲不一致")
    # 正文页须按大纲的章／节顺序出现（同节多页允许）。
    sec_rank = {}
    for ci, ch in enumerate(outline["chapters"]):
        for si, sec in enumerate(ch["sections"]):
            sec_rank[sec["no"]] = (ci, si)
    last_rank = None
    for p in built["pages"]:
        if p.get("page_type") != "content":
            continue
        rank = sec_rank.get(p.get("section"))
        if rank is None:
            fails.append("正文页 %s 的节 %r 不在大纲" % (p["id"], p.get("section")))
            continue
        if last_rank is not None and rank < last_rank:
            fails.append("正文页顺序与大纲节序不一致：%s 的节 %s" % (p["id"], p.get("section")))
        last_rank = rank
    # 正文页节号唯一：页规格的 mark（独立预览用）在文档级渲染时被母版角标替换，
    # 校验母版角标存在且节号与页规格一致（2026-12-15 修）
    for p in built["pages"]:
        if p.get("page_type") != "content":
            continue
        corner = p.get("corner") or {}
        if not corner.get("section_no"):
            fails.append("%s 缺母版节号角标" % p["id"])
        spec_mark = None
        for b in p.get("blocks", []):
            for it in b.get("items", []):
                if it.get("role") == "mark":
                    spec_mark = it.get("text", "").strip()
        if spec_mark is not None:
            got = corner.get("section_no", {}).get("text", "").strip()
            if spec_mark != got:
                fails.append("%s 页规格节号 %r 与母版角标 %r 不一致" % (p["id"], spec_mark, got))
    return {"ok": not fails, "fail": fails, "roles": {k: list(v) for k, v in sig.items()}}
