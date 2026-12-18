# -*- coding: utf-8 -*-
"""IDML 版面提取：把每个对象摊平成「页内坐标 + 内容」。

坐标
----
IDML 用 2×3 仿射矩阵（line-format：a b c d e f）。
对象的绝对位置 = 祖先矩阵逐级左乘；跨页坐标减去本页 Page 的平移量，即得页内坐标：
原点在页面左上角，x 向右、y 向下，单位 mm。已在本样本 121 页 / 1495 个对象上全量核对。

用法
----
    python 提取版面.py <idml目录> <输出目录>

产出
----
    layout.json   扁平化对象表（含 depth、组归属、几何、文字、字体字号色）
    逐页版面.md   人工核对用

命名空间、仿射与故事读取统一走 `idml.py`；本脚本沿用 1 位小数。
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import idml  # noqa: E402
from idml import children, first, iter_name, local, mm, mul, own_points  # noqa: E402
from idml import apply as tp  # noqa: E402
from idml import parse_transform as mat  # noqa: E402

KINDS = ("TextFrame", "Rectangle", "Polygon", "Oval", "GraphicLine", "Group")
LEAF = ("TextFrame", "Rectangle", "Polygon", "Oval", "GraphicLine")


def story_paras(stories, sid):
    root = stories.get(sid)
    if root is None:
        return []
    out = []
    for p in iter_name(root, "ParagraphStyleRange"):
        runs = []
        for csr in children(p, "CharacterStyleRange"):
            txt = "".join(idml.text_with_breaks(csr))
            if not txt:
                continue
            font = None
            for c in csr.iter():
                if local(c.tag) == "AppliedFont":
                    font = (c.text or "").strip()
                    break
            runs.append({
                "text": txt,
                "font": font,
                "size": float(csr.get("PointSize")) if csr.get("PointSize") else None,
                "font_style": csr.get("FontStyle"),
                "color": (csr.get("FillColor") or "").split("/")[-1] or None,
                "tint": csr.get("FillTint"),
                "tracking": csr.get("Tracking"),
            })
        if not runs:
            continue
        plain = "".join(r["text"] for r in runs).strip()
        if not plain:
            continue
        out.append({
            "style": (p.get("AppliedParagraphStyle") or "").split("/")[-1],
            "justification": p.get("Justification"),
            "left_indent": p.get("LeftIndent"),
            "first_indent": p.get("FirstLineIndent"),
            "space_before": p.get("SpaceBefore"),
            "space_after": p.get("SpaceAfter"),
            "text": plain,
            "runs": runs,
        })
    return out


def walk(container, base, stories, depth, group_stack, out, pageno):
    for el in container:
        tag = local(el.tag)
        if tag not in KINDS:
            continue
        T = mul(base, mat(el.get("ItemTransform")))
        rec = {
            "seq": len(out),
            "page": pageno,
            "kind": tag,
            "self": el.get("Self"),
            "depth": depth,
            "group": group_stack[-1] if group_stack else None,
            "fill": (el.get("FillColor") or "").split("/")[-1] or None,
            "stroke": (el.get("StrokeColor") or "").split("/")[-1] or None,
            "obj_style": (el.get("AppliedObjectStyle") or "").split("/")[-1],
            "matrix": T,
        }
        pts = own_points(el) if tag != "Group" else []
        if pts:
            xs = [tp(T, x, y)[0] for x, y in pts]
            ys = [tp(T, x, y)[1] for x, y in pts]
            rec["abs"] = [min(xs), min(ys), max(xs), max(ys)]
        if tag == "TextFrame":
            sid = el.get("ParentStory")
            rec["story"] = sid
            rec["paragraphs"] = story_paras(stories, sid)
            rec["chars"] = sum(len(p["text"]) for p in rec["paragraphs"])
            tfp = first(el, "TextFramePreference")
            if tfp is not None:
                rec["columns"] = tfp.get("TextColumnCount")
                inset = first(tfp, "Properties")
                if inset is not None:
                    ins = []
                    for sp in children(inset, "InsetSpacing"):
                        for li in children(sp, "ListItem"):
                            ins.append(li.text)
                    rec["inset"] = ins
        out.append(rec)
        if tag == "Group":
            walk(el, T, stories, depth + 1, group_stack + [el.get("Self")], out, pageno)


def main():
    idml_dir, out_dir = sys.argv[1], sys.argv[2]
    os.makedirs(out_dir, exist_ok=True)

    stories = idml.load_stories(idml_dir)

    pages = []
    pageno = 0
    for src in idml.spread_order(idml_dir):
        sp, ox, oy = idml.load_spread(idml_dir, src)
        pg = first(sp, "Page")
        if pg is None:
            continue
        pageno += 1
        raw = []
        walk(sp, idml.IDENTITY, stories, 0, [], raw, pageno)
        items = []
        for r in raw:
            if "abs" in r:
                b = r.pop("abs")
                r.pop("matrix", None)
                r["box_mm"] = [mm(b[0] - ox, 1), mm(b[1] - oy, 1),
                               mm(b[2] - ox, 1), mm(b[3] - oy, 1)]
                r["w_mm"] = round(r["box_mm"][2] - r["box_mm"][0], 1)
                r["h_mm"] = round(r["box_mm"][3] - r["box_mm"][1], 1)
            r.pop("matrix", None)
            items.append(r)
        gm = first(pg, "MarginPreference")
        pages.append({
            "seq": pageno,
            "page_name": pg.get("Name"),
            "spread": os.path.basename(src),
            "master": (pg.get("AppliedMaster") or "").split("/")[-1],
            "margin_mm": {
                "top": mm(gm.get("Top"), 1), "bottom": mm(gm.get("Bottom"), 1),
                "left": mm(gm.get("Left"), 1), "right": mm(gm.get("Right"), 1),
                "columns": gm.get("ColumnCount"),
                "gutter": mm(gm.get("ColumnGutter"), 1),
            } if gm is not None else None,
            "items": items,
        })

    with open(os.path.join(out_dir, "layout.json"), "w", encoding="utf-8") as f:
        json.dump({"pages": pages}, f, ensure_ascii=False, indent=1)

    lines = ["# 样本版面清单（页内坐标，单位 mm）", ""]
    for p in pages:
        leaves = [i for i in p["items"] if i["kind"] in LEAF and "box_mm" in i]
        lines.append("## 第 %d 页 · 页名 %s · 母版 %s · 对象 %d · 文字 %d 字"
                     % (p["seq"], p["page_name"], p["master"], len(leaves),
                        sum(i.get("chars", 0) for i in leaves)))
        for i in leaves:
            b = i["box_mm"]
            extra = (" 文字%d" % i.get("chars", 0)) if i["kind"] == "TextFrame" else ""
            fill = (" fill=%s" % i["fill"]) if i["fill"] else ""
            lines.append("- %s%s [%s,%s→%s,%s] %s×%s%s%s"
                         % ("  " * i["depth"], i["kind"], b[0], b[1], b[2], b[3],
                            i["w_mm"], i["h_mm"], extra, fill))
            for para in i.get("paragraphs", []):
                sz = para["runs"][0]["size"] if para["runs"] else None
                lines.append("    · [%s %spt] %s" % (para["style"], sz, para["text"][:160]))
        lines.append("")
    with open(os.path.join(out_dir, "逐页版面.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print("pages:", len(pages), "leaves:",
          sum(1 for p in pages for i in p["items"] if i["kind"] in LEAF))


if __name__ == "__main__":
    main()
