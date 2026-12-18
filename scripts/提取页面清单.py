# -*- coding: utf-8 -*-
"""提取样本 IDML 的页面清单：每页版面上的对象、几何、样式与首段文字。

用法：
    python 提取页面清单.py <idml目录> <输出json>

坐标：单页跨页（PageCount=1）下，页面左上角即跨页原点；
对象绝对位置 = ItemTransform(2×3 仿射) × PathGeometry 的 Anchor 点；
再减去本页 Page 自身的 ItemTransform 平移量，得到「页左上角为原点、x 向右、y 向下」的页内坐标。
单位换算 1pt = 25.4/72 mm。命名空间、仿射与故事读取统一走 `idml.py`；本脚本沿用 2 位小数。
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import idml  # noqa: E402
from idml import bounds_all_points, children, first, iter_name, mm  # noqa: E402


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


def load_styles(idml_dir):
    root = idml.read_tree(os.path.join(idml_dir, "Resources", "Styles.xml"))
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
    stories = idml.load_stories(idml_dir)
    pstyles = load_styles(idml_dir)
    pages = []
    seq = 0
    for src in idml.spread_order(idml_dir):
        sp, ox, oy = idml.load_spread(idml_dir, src)
        pg = first(sp, "Page")
        if pg is None:
            continue
        seq += 1
        gb = [float(x) for x in pg.get("GeometricBounds").split()]
        page_w_mm, page_h_mm = mm(gb[3] - gb[1], 2), mm(gb[2] - gb[0], 2)
        mp = first(pg, "MarginPreference")
        items = []
        for kind in ("TextFrame", "Rectangle", "Polygon", "Oval", "Group"):
            for el in children(sp, kind):
                b = bounds_all_points(el)
                if b is None:
                    continue
                b = (b[0] - ox, b[1] - oy, b[2] - ox, b[3] - oy)
                rec = {
                    "kind": kind,
                    "self": el.get("Self"),
                    "layer": el.get("ItemLayer"),
                    "obj_style": style_name(el.get("AppliedObjectStyle")),
                    "bounds_mm": [mm(b[0], 2), mm(b[1], 2), mm(b[2], 2), mm(b[3], 2)],
                    "w_mm": mm(b[2] - b[0], 2),
                    "h_mm": mm(b[3] - b[1], 2),
                }
                if kind == "TextFrame":
                    st = el.get("ParentStory")
                    rec["story"] = st
                    paras = story_paras(stories, st)
                    rec["para_count"] = len(paras)
                    rec["top_style"] = paras[0]["style"].split("/")[-1] if paras else None
                    rec["first_text"] = paras[0]["text"][:60] if paras else ""
                    rec["styles_used"] = sorted({p["style"].split("/")[-1]
                                                 for p in paras if p["style"]})
                    rec["text_len"] = sum(len(p["text"]) for p in paras)
                    rec["charset"] = "".join(sorted({c for p in paras for c in p["text"]
                                                     if ord(c) > 127})[:20])
                items.append(rec)
        guides = []
        for g in iter_name(sp, "Guide"):
            guides.append({
                "ori": g.get("Orientation"),
                "mm": mm(float(g.get("Location")), 2),
                "page_index": g.get("PageIndex"),
            })
        pages.append({
            "seq": seq,
            "spread": os.path.basename(src),
            "page_name": pg.get("Name"),
            "master": style_name(pg.get("AppliedMaster")),
            "size_mm": [page_w_mm, page_h_mm],
            "margin_mm": {
                "top": mm(float(mp.get("Top")), 2),
                "bottom": mm(float(mp.get("Bottom")), 2),
                "left": mm(float(mp.get("Left")), 2),
                "right": mm(float(mp.get("Right")), 2),
                "column_count": mp.get("ColumnCount"),
                "gutter": mm(float(mp.get("ColumnGutter")), 2),
            },
            "guides": guides,
            "items": items,
        })
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"paragraph_styles": pstyles, "pages": pages}, f,
                  ensure_ascii=False, indent=1)
    print("pages:", len(pages))
    n_items = sum(len(p["items"]) for p in pages)
    print("items:", n_items)
    for p in pages[:6]:
        print(p["seq"], p["page_name"], p["master"], p["size_mm"], "items", len(p["items"]),
              [i["kind"] + "@" + str(i["bounds_mm"]) for i in p["items"][:4]])


if __name__ == "__main__":
    main()
