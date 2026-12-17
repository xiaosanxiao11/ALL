# -*- coding: utf-8 -*-
"""把样本 IDML 逐页导出为可读清单：页序、页名、对象几何、每块文字全文。

用法：
    python 导出逐页文本.py <idml目录> <输出目录>

产出：
    逐页文本.json   机器可读，供页规格生成
    逐页文本.md     人工核对用
"""
import os
import re
import sys
import json
import xml.etree.ElementTree as ET

PT2MM = 25.4 / 72.0


def local(tag):
    return re.sub(r"^\{.*\}", "", tag)


def children(el, name):
    return [c for c in el if local(c.tag) == name]


def first(el, name):
    for c in el:
        if local(c.tag) == name:
            return c
    return None


def iter_name(el, name):
    for c in el.iter():
        if local(c.tag) == name:
            yield c


def body(root):
    kids = list(root)
    if len(kids) == 1 and isinstance(kids[0].tag, str):
        return kids[0]
    return root


def tf(txt):
    return [float(x) for x in (txt or "1 0 0 1 0 0").split()]


def apply(t, x, y):
    a, b, c, d, e, f = t
    return (a * x + c * y + e, b * x + d * y + f)


def bounds_of(el):
    t = tf(el.get("ItemTransform"))
    pts = []
    for pt in iter_name(el, "PathPointType"):
        a = pt.get("Anchor", "").split()
        if len(a) == 2:
            pts.append((float(a[0]), float(a[1])))
    if not pts:
        return None
    xs = [apply(t, x, y)[0] for x, y in pts]
    ys = [apply(t, x, y)[1] for x, y in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def mm(v):
    return round(v * PT2MM, 1)


def story_paras(stories, sid):
    root = stories.get(sid)
    if root is None:
        return []
    out = []
    for p in iter_name(root, "ParagraphStyleRange"):
        chunks = []
        for csr in children(p, "CharacterStyleRange"):
            txt = "".join((c.text or "") for c in iter_name(csr, "Content"))
            if not txt:
                continue
            props = {
                "font": None,
                "size": csr.get("PointSize"),
                "style": csr.get("FontStyle"),
                "color": csr.get("FillColor"),
                "tint": csr.get("FillTint"),
                "tracking": csr.get("Tracking"),
                "hscale": csr.get("HorizontalScale"),
            }
            for c in csr.iter():
                if local(c.tag) == "AppliedFont":
                    props["font"] = (c.text or "").strip()
                    break
            chunks.append({"text": txt, "char": props})
        if not chunks:
            continue
        plain = "".join(c["text"] for c in chunks).strip()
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
            "runs": chunks if len(chunks) > 1 else [{"text": plain, "char": chunks[0]["char"]}],
        })
    return out


def main():
    idml_dir = sys.argv[1]
    out_dir = sys.argv[2]
    os.makedirs(out_dir, exist_ok=True)

    stories = {}
    sd = os.path.join(idml_dir, "Stories")
    for fn in os.listdir(sd):
        if fn.endswith(".xml"):
            stories[fn[len("Story_"):-4]] = body(ET.parse(os.path.join(sd, fn)).getroot())

    designmap = ET.parse(os.path.join(idml_dir, "designmap.xml")).getroot()
    order = [s.get("src") for s in iter_name(designmap, "Spread")]

    pages = []
    seq = 0
    for src in order:
        root = ET.parse(os.path.join(idml_dir, src.replace("/", os.sep))).getroot()
        sp = body(root)
        pg = first(sp, "Page")
        if pg is None:
            continue
        seq += 1
        og = tf(pg.get("ItemTransform"))
        ox, oy = og[4], og[5]
        items = []
        for kind in ("TextFrame", "Rectangle", "Polygon", "Oval", "Group", "GraphicLine"):
            for el in children(sp, kind):
                b = bounds_of(el)
                if b is None:
                    continue
                b = (b[0] - ox, b[1] - oy, b[2] - ox, b[3] - oy)
                rec = {
                    "kind": kind,
                    "self": el.get("Self"),
                    "box_mm": [mm(b[0]), mm(b[1]), mm(b[2]), mm(b[3])],
                    "w_mm": mm(b[2] - b[0]),
                    "h_mm": mm(b[3] - b[1]),
                    "fill": el.get("FillColor"),
                    "stroke": el.get("StrokeColor"),
                    "obj_style": (el.get("AppliedObjectStyle") or "").split("/")[-1],
                }
                if kind == "TextFrame":
                    sid = el.get("ParentStory")
                    rec["story"] = sid
                    rec["paragraphs"] = story_paras(stories, sid)
                    rec["chars"] = sum(len(p["text"]) for p in rec["paragraphs"])
                items.append(rec)
        pages.append({
            "seq": seq,
            "page_name": pg.get("Name"),
            "spread": os.path.basename(src),
            "master": (pg.get("AppliedMaster") or "").split("/")[-1],
            "items": items,
        })

    with open(os.path.join(out_dir, "逐页文本.json"), "w", encoding="utf-8") as f:
        json.dump({"pages": pages}, f, ensure_ascii=False, indent=1)

    lines = ["# 样本逐页文本清单", ""]
    for p in pages:
        txt = sum(it.get("chars", 0) for it in p["items"])
        lines.append("## 第 %d 页 · 页名 %s · 母版 %s · 文字 %d 字 · 对象 %d"
                     % (p["seq"], p["page_name"], p["master"], txt, len(p["items"])))
        for it in p["items"]:
            box = it["box_mm"]
            head = "- %s [%s,%s → %s,%s] %s×%s%s" % (
                it["kind"], box[0], box[1], box[2], box[3], it["w_mm"], it["h_mm"],
                (" fill=" + it["fill"]) if it["fill"] else "")
            lines.append(head)
            for para in it.get("paragraphs", []):
                size = para["runs"][0]["char"]["size"]
                lines.append("    · [%s %s] %s" % (para["style"], size, para["text"][:120]))
        lines.append("")
    with open(os.path.join(out_dir, "逐页文本.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print("pages:", len(pages))
    print("chars total:", sum(sum(it.get("chars", 0) for it in p["items"]) for p in pages))
    print("wrote:", os.path.join(out_dir, "逐页文本.md"))


if __name__ == "__main__":
    main()
