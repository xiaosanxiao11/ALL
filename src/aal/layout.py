# -*- coding: utf-8 -*-
"""确定性排布引擎：12×4 网格落格 + 块内项排布（规则 04 §一.①、§二.11/14）。

几何取自样本 `2026年12月6日_中试基地.idml` 实测（见 theme.py）：
    版心 385×267；12 栏 × 27.5 ＋ 11 缝 × 5；4 行 × 63 ＋ 3 缝 × 5
    y=38／259 两条分界横线

块模型（规则 04 §二.11、§二.14）：
    块 ≤ 4；块内可放多个文字项（项＝小标、正文、注释…）。
    节号/标题带、结论带属「大字、口号、结论」，不参与分块。
    每个块用 col/span/row/rows 落格，几何由网格反算。
"""
from . import theme

PT2MM = 25.4 / 72.0
CJK_ADVANCE = 1.0
LATIN_ADVANCE = 0.52
ITEM_GAP = 3.0          # 块内项间间距 mm
OVERFLOW_TOL = 0.5      # 高差容差 mm
CAPTION_GAP = 2.0       # 图框与图注间距 mm


def _tk(tokens):
    """取令牌：显式传入优先，缺省回落当前令牌（兼容旧调用）。"""
    return tokens if tokens is not None else theme.current()


def _style(role, tokens=None):
    from . import pagespec
    return pagespec.style_of(role, tokens)


def char_width_mm(size_pt, ch):
    adv = CJK_ADVANCE if ord(ch) > 0x2E7F else LATIN_ADVANCE
    return size_pt * PT2MM * adv


def _tokens(seg):
    """把一段切成断行单位：CJK 单字可断；连续 ASCII 词（含数字、GB/T、2400+）整体不断。"""
    tok = []
    buf = ""
    for ch in seg:
        if ord(ch) < 0x2E7F and ch not in " \u3000":
            buf += ch
        else:
            if buf:
                tok.append(buf)
                buf = ""
            tok.append(ch)
    if buf:
        tok.append(buf)
    return tok


def _tok_w(tok, size_pt):
    return sum(char_width_mm(size_pt, ch) for ch in tok)


def line_count(text, width_mm, size_pt):
    """浏览器折行近似：空格／CJK 处可断，ASCII 词整体换行，词宽超栏才按字断。"""
    if not text:
        return 0
    lines = 0
    for seg in text.split("\n"):
        if seg == "":
            lines += 1
            continue
        used = 0.0
        n = 1
        for tok in _tokens(seg):
            w = _tok_w(tok, size_pt)
            if w > width_mm:                      # 词本身超栏：按字断
                for ch in tok:
                    cw = char_width_mm(size_pt, ch)
                    if used + cw > width_mm:
                        n += 1
                        used = cw
                    else:
                        used += cw
                continue
            if used + w > width_mm:
                n += 1
                used = w
            else:
                used += w
        lines += n
    return max(1, lines)


def item_height(it, width_mm, tokens=None):
    st = it["style"]
    return line_count(it["text"], width_mm, st["size"]) * st["size"] * PT2MM * _tk(tokens).leading


def block_lines(block, width_mm, tokens=None):
    """块内各项自上而下，返回 [(item, [x0,y0,x1,y1])] 相对块左上角。"""
    out = []
    y = 0.0
    for it in block["items"]:
        h = item_height(it, width_mm, tokens)
        out.append((it, [0.0, y, width_mm, y + h]))
        y += h + ITEM_GAP
    return out, max(0.0, y - ITEM_GAP)


def render_items(block, width_mm, height_mm, tokens=None):
    """把块内项排进块框：顶对齐，padding 取 CELL_PAD。"""
    pad = _tk(tokens).cell_pad
    inner_w = width_mm - 2 * pad["x"]
    lines, used = block_lines(block, inner_w, tokens)
    placed = []
    for it, box in lines:
        placed.append((it, [box[0], box[1], box[2], box[3]]))
    return placed, used, inner_w


def _figure_block(sheet, bi, b, col, span, warns, tokens=None):
    """图框块：横向按栏网格、纵向按 GUIDE_Y 分带；图注贴图框底边下方。

    页规格写法：
        {"role":"figure", "col":6, "span":6, "vband":"main",
         "caption":"桩基础示意图", "src":"...", "alt":"..."}
    vband 缺省 main（上分界线→下分界线，样本实测 38→259）。
    """
    tk = _tk(tokens)
    sid = sheet.get("id")
    vband = b.get("vband", "main")
    try:
        y0, y1 = tk.vband_range(vband)
    except ValueError as e:
        raise ValueError("%s.blocks[%d]: %s" % (sid, bi, e)) from e
    x0 = tk.col_x(col)
    x1 = x0 + tk.col_span_w(span)

    caption = b.get("caption", "")
    items = []
    cap_h = 0.0
    if caption:
        st = _style("figure", tk)
        cap_w = x1 - x0
        cap_h = item_height({"role": "figure", "text": caption, "style": st}, cap_w, tk)
        cap_y = y1 + CAPTION_GAP
        items.append({"role": "figure_caption", "text": caption, "style": st,
                      "box": [round(x0, 2), round(cap_y, 2),
                              round(x1, 2), round(cap_y + cap_h, 2)],
                      "need_h": round(cap_h, 1)})
        live = tk.live_area()
        if cap_y + cap_h > live["y1"] + OVERFLOW_TOL:
            warns.append("%s.blocks[%d] 图注底边 %.1f mm 超版心 %.1f mm"
                         % (sid, bi, cap_y + cap_h, live["y1"]))

    # 图框本体：占满分带，不预留给图注（图注在图框外下方，与样本一致）
    frame = {"role": "figure_frame",
             "box": [round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)],
             "src": b.get("src", ""), "alt": b.get("alt", ""),
             "fit": b.get("fit", "cover"),
             "vband": vband, "caption": caption}
    return {"role": "figure", "box": [round(v, 2) for v in (x0, y0, x1, y1)],
            "pad": {"x": 0.0, "y": 0.0}, "grid": [col, span, 0, 0],
            "vband": vband, "frame": frame, "items": items,
            "used_h": round(y1 - y0, 1)}


def grid_layout(sheet, tokens=None):
    """按网格落块；块内项排布；返回绝对坐标与告警列表。"""
    tk = _tk(tokens)
    warns = []
    out_blocks = []
    occupied = {}

    for bi, b in enumerate(sheet["blocks"]):
        col = int(b["col"])
        span = int(b.get("span", 1))

        # 图框块：横向按栏网格，纵向按 GUIDE_Y 分带（样本实测主带 38→259），
        # 图注从图框底边向下反算，两者都不写死坐标。图框不占行网格，先于行校验处理。
        if b["role"] == "figure":
            if col < 0 or col + span > tk.grid["cols"]:
                raise ValueError("%s.blocks[%d]: 图框越出 12 栏" % (sheet.get("id"), bi))
            # 纵向覆盖整条分带：登记其横向栏覆盖的全部行，避免误报「整行空置」。
            vband = b.get("vband", "main")
            if vband == "top":
                covered = (0, 1)
            elif vband == "bottom":
                covered = (3,)
            else:
                covered = (1, 2, 3)
            for c in range(col, col + span):
                for r in covered:
                    if (c, r) in occupied:
                        warns.append("%s.blocks[%d] 与 blocks[%d] 在格 (%d,%d) 重叠"
                                     % (sheet.get("id"), bi, occupied[(c, r)], c, r))
                    occupied[(c, r)] = bi
            out_blocks.append(_figure_block(sheet, bi, b, col, span, warns, tk))
            continue

        row = int(b["row"])
        rows = int(b.get("rows", 1))
        if (col < 0 or row < 0 or col + span > tk.grid["cols"]
                or row + rows > tk.grid["rows"]):
            raise ValueError("%s.blocks[%d]: 越出 12×4 网格" % (sheet.get("id"), bi))
        for c in range(col, col + span):
            for r in range(row, row + rows):
                if (c, r) in occupied:
                    warns.append("%s.blocks[%d] 与 blocks[%d] 在格 (%d,%d) 重叠"
                                 % (sheet.get("id"), bi, occupied[(c, r)], c, r))
                occupied[(c, r)] = bi

        box = tk.cell_box(col, span, row, rows)
        if b.get("h_mm"):
            # 块可在格内取更矮的固定高度（如结论条 40 mm，贴行顶）
            box = [box[0], box[1], box[2], box[1] + float(b["h_mm"])]
        bw, bh = box[2] - box[0], box[3] - box[1]
        pad = tk.cell_pad

        # 结论带：整块作为形状，文字离边留 10/5 mm
        if b["role"] == "conclusion":
            cpad = tk.conclusion_pad
            item = {"role": "conclusion", "text": b.get("text", ""),
                    "style": _style("conclusion", tk)}
            inner_w = bw - 2 * cpad["x"]
            need = item_height(item, inner_w, tk) + 2 * cpad["y"]
            if need > bh + OVERFLOW_TOL:
                warns.append("%s.blocks[%d] 结论带需 %.1f mm，格高 %.1f mm"
                             % (sheet.get("id"), bi, need, bh))
            out_blocks.append({
                "role": "conclusion", "box": [round(v, 2) for v in box],
                "pad": cpad, "grid": [col, span, row, rows],
                "items": [{**item,
                           # 页内绝对坐标（与其余项统一）；原先是相对块左上角
                           "box": [round(box[0] + cpad["x"], 2), round(box[1] + cpad["y"], 2),
                                   round(box[2] - cpad["x"], 2), round(box[3] - cpad["y"], 2)],
                           "need_h": round(need, 1)}],
            })
            continue

        # 其余块：块内项
        items = []
        y = pad["y"]
        inner_w = bw - 2 * pad["x"]
        for it_raw in b.get("items", []):
            it = {"role": it_raw["role"], "text": it_raw.get("text", ""),
                  "style": _style(it_raw["role"], tk)}
            h = item_height(it, inner_w, tk)
            # 项 box 用相对块的 [x0, y0, x1, y1]；x1 是右边界，不是宽度。
            items.append({**it, "box": [pad["x"], round(y, 2),
                                         round(pad["x"] + inner_w, 2), round(y + h, 2)],
                          "need_h": round(h, 1)})
            y += h + ITEM_GAP
        used = y - ITEM_GAP
        if b.get("valign") == "bottom":
            shift = max(0.0, (bh - pad["y"]) - used)
            for it in items:
                it["box"][1] = round(it["box"][1] + shift, 2)
                it["box"][3] = round(it["box"][3] + shift, 2)
        if b.get("valign") == "middle":
            shift = max(0.0, (bh - used) / 2.0)
            for it in items:
                it["box"][1] = round(it["box"][1] + shift, 2)
                it["box"][3] = round(it["box"][3] + shift, 2)
        if used > bh - pad["y"] + OVERFLOW_TOL:
            warns.append("%s.blocks[%d]（%s）需 %.1f mm，格高 %.1f mm：内容超出，须删字或跨行"
                         % (sheet.get("id"), bi, b["role"], used, bh))
        chars = sum(len(it["text"].replace("\n", "")) for it in items
                    if it["role"] == "body")
        if chars > tk.max_chars_per_block:
            warns.append("%s.blocks[%d] 正文合计 %d 字 > %d 字／块"
                         % (sheet.get("id"), bi, chars, tk.max_chars_per_block))
        out_blocks.append({
            "role": b["role"], "box": [round(v, 2) for v in box],
            "pad": pad, "grid": [col, span, row, rows],
            "items": [{"role": it["role"], "text": it["text"], "style": it["style"],
                       "box": [round(box[0] + it["box"][0], 2), round(box[1] + it["box"][1], 2),
                               round(box[0] + it["box"][2], 2), round(box[1] + it["box"][3], 2)],
                       "need_h": it["need_h"], "chars": len(it["text"].replace("\n", ""))}
                      for it in items],
            "used_h": round(used, 1),
        })

    free = [(c, r) for c in range(tk.grid["cols"]) for r in range(tk.grid["rows"])
            if (c, r) not in occupied]
    # 几何重叠：图框不占行网格，仅靠格坐标登记查不出「band 铺满 12 栏压到图框」。
    # 这里按实际矩形两两比对（图框 vs 其余块），压图即告警。
    figs = [b for b in out_blocks if b["role"] == "figure"]
    others = [b for b in out_blocks if b["role"] != "figure"]
    for f in figs:
        fx0, fy0, fx1, fy1 = f["box"]
        for o in others:
            ox0, oy0, ox1, oy1 = o["box"]
            if ox0 < fx1 - 0.01 and fx0 < ox1 - 0.01 and \
                    oy0 < fy1 - 0.01 and fy0 < oy1 - 0.01:
                warns.append("%s: 块 %s[%s] 与图框重叠（x %.0f–%.0f / y %.0f–%.0f）"
                             % (sheet.get("id"), o["role"], o["grid"],
                                max(ox0, fx0), min(ox1, fx1), max(oy0, fy0), min(oy1, fy1)))
    panels = sum(1 for b in out_blocks if b["role"] == "panel")
    if panels > 4:
        warns.append("%s: 分块 %d 个 > 4（规则 04 §二.11）" % (sheet.get("id"), panels))
    zero_rows = [r for r in range(tk.grid["rows"])
                 if all((c, r) not in occupied for c in range(tk.grid["cols"]))]
    if zero_rows:
        warns.append("%s: 第 %s 行整行空置（留图/留白需注明）"
                     % (sheet.get("id"), ",".join(str(r + 1) for r in zero_rows)))
    return {"blocks": out_blocks, "free_cells": free, "panels": panels, "warns": warns}
