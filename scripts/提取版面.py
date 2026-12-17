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
"""
import os
import re
import sys
import json
import xml.etree.ElementTree as ET

PT2MM = 25.4 / 72.0
KINDS = ("TextFrame", "Rectangle", "Polygon", "Oval", "GraphicLine", "Group")
LEAF = ("TextFrame", "Rectangle", "Polygon", "Oval", "GraphicLine")


def local(tag):
    return re.sub(r"^\{.*\}", "", tag)


def kids(el, name):
    return [c for c in el if local(c.tag) == name]


def first(el, name):
    for c in el:
        if local(c.tag) == name:
            return c
    return None


def iter_name(el, name):
    for c in el.iter():
        if isinstance(c.tag, str) and local(c.tag) == name:
            yield c


def body(root):
    k = list(root)
    if len(k) == 1 and isinstance(k[0].tag, str):
        return k[0]
    return root


def mat(txt):
    return [float(x) for x in (txt or "1 0 0 1 0 0").split()]


def mul(p, c):
    a1, b1, c1, d1, e1, f1 = p
    a2, b2, c2, d2, e2, f2 = c
    return [a1 * a2 + c1 * b2, b1 * a2 + d1 * b2,
            a1 * c2 + c1 * d2, b1 * c2 + d1 * d2,
            a1 * e2 + c1 * f2 + e1, b1 * e2 + d1 * f2 + f1]


def tp(m, x, y):
    a, b, c, d, e, f = m
    return (a * x + c * y + e, b * x + d * y + f)


def own_points(el):
    """只取本对象自身 PathGeometry 的锚点，不递归进子对象。"""
    pts = []
    props = first(el, "Properties")
    if props is None:
        return pts
    g = first(props, "PathGeometry")
    if g is None:
        return pts
    for gp in kids(g, "GeometryPathType"):
        for pa in kids(gp, "PathPointArray"):
            for q in kids(pa, "PathPointType"):
                a = q.get("Anchor", "").split()
                if len(a) == 2:
                    pts.append((float(a[0]), float(a[1])))
        for q in kids(gp, "PathPointType"):
            a = q.get("Anchor", "").split()
            if len(a) == 2:
                pts.append((float(a[0]), float(a[1])))
    return pts


def mm(v):
    return round(v * PT2MM, 1)


def story_paras(stories, sid):
    root = stories.get(sid)
    if root is None:
        return []
    out = []
    for p in iter_name(root, "ParagraphStyleRange"):
        runs = []
        for csr in kids(p, "CharacterStyleRange"):
            txt = "".join(text_with_breaks(csr))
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


def text_with_breaks(el):
    """把 Content 与 Br/Tab 还原成带 \\n 与 \\t 的纯文本。"""
    parts = []
    for c in el:
        t = local(c.tag)
        if t == "Content":
            parts.append(c.text or "")
        elif t == "Br":
            parts.append("\n")
        elif t == "Tab":
            parts.append("\t")
        else:
            parts.extend(text_with_breaks(c))
    return parts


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
                    for sp in kids(inset, "InsetSpacing"):
                        for li in kids(sp, "ListItem"):
                            ins.append(li.text)
                    rec["inset"] = ins
        out.append(rec)
        if tag == "Group":
            walk(el, T, stories, depth + 1, group_stack + [el.get("Self")], out, pageno)


def main():
    idml_dir, out_dir = sys.argv[1], sys.argv[2]
    os.makedirs(out_dir, exist_ok=True)

    stories = {}
    sd = os.path.join(idml_dir, "Stories")
    for fn in os.listdir(sd):
        if fn.endswith(".xml"):
            stories[fn[len("Story_"):-4]] = body(ET.parse(os.path.join(sd, fn)).getroot())

    designmap = ET.parse(os.path.join(idml_dir, "designmap.xml")).getroot()
    order = [s.get("src") for s in iter_name(designmap, "Spread")]

    pages = []
    pageno = 0
    for src in order:
        root = ET.parse(os.path.join(idml_dir, src.replace("/", os.sep))).getroot()
        sp = body(root)
        pg = first(sp, "Page")
        if pg is None:
            continue
        pageno += 1
        pt = mat(pg.get("ItemTransform"))
        ox, oy = pt[4], pt[5]
        raw = []
        walk(sp, [1.0, 0.0, 0.0, 1.0, 0.0, 0.0], stories, 0, [], raw, pageno)
        items = []
        for r in raw:
            if "abs" in r:
                b = r.pop("abs")
                r.pop("matrix", None)
                r["box_mm"] = [mm(b[0] - ox), mm(b[1] - oy), mm(b[2] - ox), mm(b[3] - oy)]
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
                "top": mm(float(gm.get("Top"))), "bottom": mm(float(gm.get("Bottom"))),
                "left": mm(float(gm.get("Left"))), "right": mm(float(gm.get("Right"))),
                "columns": gm.get("ColumnCount"), "gutter": mm(float(gm.get("ColumnGutter"))),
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
