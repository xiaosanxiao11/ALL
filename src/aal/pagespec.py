# -*- coding: utf-8 -*-
"""页规格：块（面板）＋块内项，几何由 12×4 网格反算。

页型（M1 唯一页型）：**样本页型 · 12×4 网格三段式**
    第 1 行：节号（1 栏）＋页论题（11 栏）
    第 2 行：数据条带四格（各 3 栏）＋导语（可与第 1 行合并）
    第 2～3 行：分块 ≤4，每块由 col/span/row/rows 落格，块内放小标与正文
    第 4 行：结论带（跨 12 栏，不计分块——规则 04 §二.14）

块结构：
    {"role":"panel", "col":0, "span":4, "row":2, "rows":2,
     "items":[ {"role":"subtitle","text":"..."}, {"role":"body","text":"..."} ]}
    裸项（不行进 panel）也可：由 role 决定，等价单块。

不写坐标：坐标由 col/span/row/rows 在 12×4 网格上反算。
"""
import json
import os

from . import layout, theme


class SpecError(Exception):
    pass


ROLES = ("mark", "title", "note", "subtitle", "body", "lead",
         "conclusion", "figure", "table", "label", "stat", "panel", "band")

# 页型：A 三段式（band＋三栏 panel＋结论条）、B 图文分栏（band＋文字栏＋图框）。
# 缺省视为 A，兼容既有规格（旧规格未声明 page_type）。
PAGE_TYPES = ("A", "B")


def load(path):
    with open(path, encoding="utf-8") as f:
        spec = json.load(f)
    validate(spec)
    return spec


def validate(spec, tokens=None):
    tk = tokens if tokens is not None else theme.current()
    if not isinstance(spec.get("sheets"), list):
        raise SpecError("缺 sheets 数组")
    meta = spec.get("meta", {})
    if not meta.get("版本"):
        raise SpecError("meta.版本 必填")
    page = spec.get("page", {})
    for k in ("top", "bottom", "left", "right"):
        if float(page.get("margin_mm", {}).get(k, tk.margin[k])) != tk.margin[k]:
            raise SpecError("page.margin_mm.%s 与已定几何不一致（M1 不许改页型几何）" % k)
    ids = set()
    for sh in spec["sheets"]:
        sid = sh.get("id")
        if not sid:
            raise SpecError("sheet 缺 id")
        if sid in ids:
            raise SpecError("重复 id：%s" % sid)
        ids.add(sid)
        if sh.get("layout", "grid") != "grid":
            raise SpecError("%s: M1 只实现 layout=grid" % sid)
        ptype = sh.get("page_type", "A")
        if ptype not in PAGE_TYPES:
            raise SpecError("%s: page_type 非法 %r（%s）"
                            % (sid, ptype, "／".join(PAGE_TYPES)))
        blocks = sh.get("blocks")
        if not isinstance(blocks, list) or not blocks:
            raise SpecError("%s: blocks 必须是非空数组" % sid)
        for i, b in enumerate(blocks):
            _check_block(sid, i, b, tk)
    return True


def _check_block(sid, i, b, tokens=None):
    tk = tokens if tokens is not None else theme.current()
    role = b.get("role")
    if role not in ROLES:
        raise SpecError("%s.blocks[%d]: role 非法 %r" % (sid, i, role))
    if role == "figure":
        # 图框：横向落栏网格，纵向落 GUIDE_Y 分带；不需要 row/rows。
        if "col" not in b:
            raise SpecError("%s.blocks[%d]: figure 缺 col" % (sid, i))
        try:
            col = int(b["col"])
            span = int(b.get("span", 0))
        except (TypeError, ValueError):
            raise SpecError("%s.blocks[%d]: figure col/span 必须整数" % (sid, i)) from None
        if span < 1:
            raise SpecError("%s.blocks[%d]: figure 需 span ≥ 1" % (sid, i))
        if col < 0 or col + span > tk.grid["cols"]:
            raise SpecError("%s.blocks[%d]: figure 横向越界（col=%d，span=%d，共 %d 栏）"
                            % (sid, i, col, span, tk.grid["cols"]))
        vband = b.get("vband", "main")
        if vband not in ("top", "main", "bottom"):
            raise SpecError("%s.blocks[%d]: figure.vband 非法 %r（top/main/bottom）"
                            % (sid, i, vband))
        if not isinstance(b.get("caption", ""), str):
            raise SpecError("%s.blocks[%d]: figure.caption 必须字符串" % (sid, i))
        src = b.get("src", "")
        if not isinstance(src, str):
            raise SpecError("%s.blocks[%d]: figure.src 必须字符串" % (sid, i))
        if src and os.path.isabs(src):
            raise SpecError("%s.blocks[%d]: figure.src 须为工作区相对路径：%s"
                            % (sid, i, src))
        fit = b.get("fit", "cover")
        if fit not in ("cover", "contain", "fill"):
            raise SpecError("%s.blocks[%d]: figure.fit 非法 %r（cover/contain/fill）"
                            % (sid, i, fit))
        return
    for k in ("col", "row"):
        if k not in b:
            raise SpecError("%s.blocks[%d]: 缺 %s" % (sid, i, k))
    try:
        col = int(b["col"])
        row = int(b["row"])
        span = int(b.get("span", 1))
        rows = int(b.get("rows", 1))
    except (TypeError, ValueError):
        raise SpecError("%s.blocks[%d]: col/span/row/rows 必须整数" % (sid, i)) from None
    if (col < 0 or row < 0 or span < 1 or rows < 1
            or col + span > tk.grid["cols"] or row + rows > tk.grid["rows"]):
        raise SpecError("%s.blocks[%d]: 越出 %d×%d 网格（col=%d span=%d row=%d rows=%d）"
                        % (sid, i, tk.grid["cols"], tk.grid["rows"],
                           col, span, row, rows))
    if role in ("panel", "band"):
        items = b.get("items")
        if not isinstance(items, list) or not items:
            raise SpecError("%s.blocks[%d]: panel 需 items 非空" % (sid, i))
        for j, it in enumerate(items):
            if it.get("role") not in ("subtitle", "body", "note", "lead", "label",
                                      "mark", "title", "stat", "figure", "table"):
                raise SpecError("%s.blocks[%d].items[%d]: role 非法 %r"
                                % (sid, i, j, it.get("role")))
            if not isinstance(it.get("text", ""), str):
                raise SpecError("%s.blocks[%d].items[%d]: text 必须字符串" % (sid, i, j))
    else:
        if not isinstance(b.get("text", ""), str):
            raise SpecError("%s.blocks[%d]: text 必须字符串" % (sid, i))


def style_of(role, tokens=None):
    tk = tokens if tokens is not None else theme.current()
    S = tk.size
    F = tk.font
    C = tk.color
    if role == "mark":
        return {"size": S["mark"], "font": F["latin_bold"], "color": C["primary"]["hex"]}
    if role == "title":
        return {"size": S["title"], "font": F["title"], "color": C["primary"]["hex"]}
    if role == "subtitle":
        return {"size": S["subtitle"], "font": F["title"], "color": C["ink"]["hex"]}
    if role == "conclusion":
        return {"size": S["conclusion"], "font": F["title"], "color": C["paper"]["hex"],
                "bg": "secondary"}
    if role == "note":
        return {"size": S["note"], "font": F["body"], "color": C["gray"]["hex"]}
    if role == "label":
        return {"size": S["note"], "font": F["body"], "color": C["gray"]["hex"]}
    if role == "stat":
        return {"size": S["stat"], "font": F["latin_bold"], "color": C["secondary"]["hex"]}
    if role == "figure":
        return {"size": S["note"], "font": F["body"], "color": C["gray"]["hex"],
                "dashed": True}
    if role == "table":
        return {"size": S["note"], "font": F["body"], "color": C["gray"]["hex"],
                "dashed": True}
    return {"size": S["body"], "font": F["body"], "color": C["ink"]["hex"]}


def resolve(spec, tokens=None):
    tk = tokens if tokens is not None else theme.current()
    out = []
    for sh in spec["sheets"]:
        res = layout.grid_layout(sh, tk)
        out.append({
            "id": sh["id"], "section": sh.get("section"), "title": sh.get("title"),
            "layout": "grid",
            "blocks": res["blocks"],
            "free_cells": res["free_cells"],
            "panels": res["panels"],
            "rules": sh.get("rules", []),
            "warn": res["warns"],
        })
    return out


def iter_texts(pg):
    """遍历页面所有文字项（含块内项）。"""
    for b in pg["blocks"]:
        for it in b["items"]:
            yield it
