# -*- coding: utf-8 -*-
"""提取样本 IDML 的页面清单：每页版面上的对象、几何、样式与首段文字。

用法：
    python 提取页面清单.py <idml目录> <输出json>

坐标：单页跨页（PageCount=1）下，页面左上角即跨页原点；
对象绝对位置 = ItemTransform(2×3 仿射) × PathGeometry 的 Anchor 点；
再减去本页 Page 自身的 ItemTransform 平移量，得到「页左上角为原点、x 向右、y 向下」的页内坐标。
单位换算 1pt = 25.4/72 mm。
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


def parse_transform(t):
    v = [float(x) for x in (t or "1 0 0 1 0 0").split()]
    return v  # a b c d e f


def apply(t, x, y):
    a, b, c, d, e, f = t
    return (a * x + c * y + e, b * x + d * y + f)


def item_bounds(el):
    """返回对象在跨页坐标系下的包围盒 (x0,y0,x1,y1)，单位 pt。"""
    t = parse_transform(el.get("ItemTransform"))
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
    return round(v * PT2MM, 2)


def story_paras(stories, sid):
    root = stories.get(sid)
    if root is None:
        return []
    out = []
    for p in iter_name(root, "ParagraphStyleRange"):
        parts = []
        for c in iter_name(p, "Content"):
            parts.append(c.text or "")
        txt = "".join(parts).strip()
        if txt:
            out.append({"style": p.get("AppliedParagraphStyle"), "text": txt})
    return out


def style_name(el_ref):
    if not el_ref:
        return None
    return el_ref.split("/")[-1]


def load_stories(idml_dir):
    d = os.path.join(idml_dir, "Stories")
    out = {}
    for fn in os.listdir(d):
        if not fn.endswith(".xml"):
            continue
        root = ET.parse(os.path.join(d, fn)).getroot()
        key = os.path.basename(fn)[:-4]
        if key.startswith("Story_"):
            key = key[len("Story_"):]
        out[key] = body(root)
    return out


def load_styles(idml_dir):
    root = ET.parse(os.path.join(idml_dir, "Resources", "Styles.xml")).getroot()
    ps = {}
    for st in iter_name(root, "ParagraphStyle"):
        ps[st.get("Self")] = {
            "name": st.get("Name"),
            "based_on": st.get("BasedOn"),
            "next": st.get("NextStyle"),
        }
    return ps


def main():
    idml_dir = sys.argv[1]
    out_path = sys.argv[2]
    stories = load_stories(idml_dir)
    pstyles = load_styles(idml_dir)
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
        gb = [float(x) for x in pg.get("GeometricBounds").split()]
        pt_ = parse_transform(pg.get("ItemTransform"))
        ox, oy = pt_[4], pt_[5]
        mp = first(pg, "MarginPreference")
        page_w_mm, page_h_mm = mm(gb[3] - gb[1]), mm(gb[2] - gb[0])
        items = []
        for kind in ("TextFrame", "Rectangle", "Polygon", "Oval", "Group"):
            for el in children(sp, kind):
                b = item_bounds(el)
                if b is None:
                    continue
                b = (b[0] - ox, b[1] - oy, b[2] - ox, b[3] - oy)
                rec = {
                    "kind": kind,
                    "self": el.get("Self"),
                    "layer": el.get("ItemLayer"),
                    "obj_style": style_name(el.get("AppliedObjectStyle")),
                    "bounds_mm": [mm(b[0]), mm(b[1]), mm(b[2]), mm(b[3])],
                    "w_mm": mm(b[2] - b[0]),
                    "h_mm": mm(b[3] - b[1]),
                }
                if kind == "TextFrame":
                    st = el.get("ParentStory")
                    rec["story"] = st
                    paras = story_paras(stories, st)
                    rec["para_count"] = len(paras)
                    rec["top_style"] = paras[0]["style"].split("/")[-1] if paras else None
                    rec["first_text"] = paras[0]["text"][:60] if paras else ""
                    rec["styles_used"] = sorted({p["style"].split("/")[-1] for p in paras if p["style"]})
                    rec["text_len"] = sum(len(p["text"]) for p in paras)
                    rec["charset"] = "".join(sorted({c for p in paras for c in p["text"] if ord(c) > 127})[:20])
                items.append(rec)
        guides = []
        for g in iter_name(sp, "Guide"):
            guides.append({
                "ori": g.get("Orientation"),
                "mm": mm(float(g.get("Location"))),
                "page_index": g.get("PageIndex"),
            })
        pages.append({
            "seq": seq,
            "spread": os.path.basename(src),
            "page_name": pg.get("Name"),
            "master": style_name(pg.get("AppliedMaster")),
            "size_mm": [page_w_mm, page_h_mm],
            "margin_mm": {
                "top": mm(float(mp.get("Top"))),
                "bottom": mm(float(mp.get("Bottom"))),
                "left": mm(float(mp.get("Left"))),
                "right": mm(float(mp.get("Right"))),
                "column_count": mp.get("ColumnCount"),
                "gutter": mm(float(mp.get("ColumnGutter"))),
            },
            "guides": guides,
            "items": items,
        })
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"paragraph_styles": pstyles, "pages": pages}, f, ensure_ascii=False, indent=1)
    print("pages:", len(pages))
    n_items = sum(len(p["items"]) for p in pages)
    print("items:", n_items)
    for p in pages[:6]:
        print(p["seq"], p["page_name"], p["master"], p["size_mm"], "items", len(p["items"]),
              [i["kind"] + "@" + str(i["bounds_mm"]) for i in p["items"][:4]])


if __name__ == "__main__":
    main()
