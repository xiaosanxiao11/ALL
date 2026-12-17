# -*- coding: utf-8 -*-
"""解析样本 IDML：版心、辅助线、母版、样式、色板、页面清单与页型。

用法：
    python 解析IDML.py <idml目录> <输出目录>

只读；不修改 IDML。
"""
import os
import re
import sys
import json
import xml.etree.ElementTree as ET

PT2MM = 25.4 / 72.0


def mm(v):
    try:
        return round(float(v) * PT2MM, 2)
    except (TypeError, ValueError):
        return None


def attrs(el):
    return dict(el.attrib)


def parse_guide(el):
    return {
        "orientation": el.get("Orientation"),
        "mm": mm(el.get("Location")),
        "page": el.get("PageIndex"),
        "zone": el.get("GuideZone"),
    }


def read_tree(root):
    return ET.parse(root).getroot()


def local(tag):
    return re.sub(r"^\{.*\}", "", tag)


def child(el, name):
    """按本地名找第一个直接子元素，忽略命名空间前缀。"""
    for c in el:
        if local(c.tag) == name:
            return c
    return None


def children(el, name):
    return [c for c in el if local(c.tag) == name]


def iter_name(el, name):
    for c in el.iter():
        if local(c.tag) == name:
            yield c


def root_of(el):
    """返回命名空间根的包元素里的业务根（idPkg:Spread → Spread）。"""
    kids = list(el)
    if len(kids) == 1 and isinstance(kids[0].tag, str):
        return kids[0]
    return el


def q(tag):
    return tag


def collect_masters(idml_dir):
    out = []
    d = os.path.join(idml_dir, "MasterSpreads")
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".xml"):
            continue
        root = read_tree(os.path.join(d, fn))
        sp = root_of(root)
        pages = []
        for p in children(sp, "Page"):
            mp = child(p, "MarginPreference")
            pages.append({
                "self": p.get("Self"),
                "name": p.get("Name"),
                "master": p.get("AppliedMaster"),
                "size_mm": [mm(p.get("GeometricBounds", "0 0 0 0").split()[3]),
                            mm(p.get("GeometricBounds", "0 0 0 0").split()[2])],
                "margin_mm": margin_of(mp),
                "cols": cols_of(mp),
            })
        guides = [parse_guide(g) for g in iter_name(sp, "Guide")]
        frames = []
        for tf in iter_name(sp, "TextFrame"):
            gb = tf.get("GeometricBounds", "").split()
            if len(gb) != 4:
                continue
            frames.append({
                "self": tf.get("Self"),
                "parent_story": tf.get("ParentStory"),
                "bounds_mm": [mm(gb[0]), mm(gb[1]), mm(gb[2]), mm(gb[3])],
                "w_mm": round(mm(gb[3]) - mm(gb[1]), 2) if len(gb) == 4 else None,
                "h_mm": round(mm(gb[2]) - mm(gb[0]), 2) if len(gb) == 4 else None,
                "obj_style": tf.get("AppliedObjectStyle"),
            })
        out.append({
            "file": fn,
            "self": sp.get("Self"),
            "name": sp.get("Name"),
            "pages": pages,
            "guides": guides,
            "text_frames": frames,
        })
    return out


def margin_of(mp):
    if mp is None:
        return None
    return {
        "top": mm(mp.get("Top")),
        "bottom": mm(mp.get("Bottom")),
        "left": mm(mp.get("Left")),
        "right": mm(mp.get("Right")),
        "column_count": mp.get("ColumnCount"),
        "gutter": mm(mp.get("ColumnGutter")),
        "columns_positions": mp.get("ColumnsPositions"),
    }


def cols_of(mp):
    return None


def collect_styles(idml_dir):
    root = read_tree(os.path.join(idml_dir, "Resources", "Styles.xml"))
    ps = []
    for st in iter_name(root, "ParagraphStyle"):
        props = {}
        p = child(st, "Properties")
        if p is not None:
            for c in p:
                tag = local(c.tag)
                props[tag] = (c.text or "").strip() or c.get("type", "")
        for c in st:
            tag = local(c.tag)
            if c is p:
                continue
            props[tag] = dict((k, v) for k, v in c.attrib.items() if k != "Self")
            t = (c.text or "").strip()
            if t:
                props[tag]["_text"] = t
        ps.append({
            "self": st.get("Self"),
            "name": st.get("Name"),
            "based_on": st.get("BasedOn"),
            "next": st.get("NextStyle"),
            "props": props,
        })
    cs = []
    for st in iter_name(root, "CharacterStyle"):
        cs.append({"self": st.get("Self"), "name": st.get("Name")})
    os_ = []
    for st in iter_name(root, "ObjectStyle"):
        os_.append({"self": st.get("Self"), "name": st.get("Name")})
    return {"paragraph": ps, "character": cs, "object": os_}


def collect_colors(idml_dir):
    root = read_tree(os.path.join(idml_dir, "Resources", "Graphic.xml"))
    out = []
    for c in iter_name(root, "Color"):
        space = c.get("Space")
        out.append({
            "self": c.get("Self"),
            "name": c.get("Name"),
            "model": c.get("Model"),
            "space": space,
            "value": c.get("ColorValue"),
            "swatch": c.get("SwatchName"),
        })
    return out


def collect_fonts(idml_dir):
    root = read_tree(os.path.join(idml_dir, "Resources", "Fonts.xml"))
    out = []
    for f in iter_name(root, "Font"):
        out.append({
            "family": f.get("Family"),
            "style": f.get("StyleName"),
            "postscript": f.get("PostScriptName"),
            "status": f.get("Status"),
        })
    return out


def collect_document(idml_dir):
    root = read_tree(os.path.join(idml_dir, "designmap.xml"))
    doc = root
    dpref = child(doc, "DocumentPreference")
    pref = {}
    if dpref is not None:
        pref = {
            "page_width_mm": mm(dpref.get("PageWidth")),
            "page_height_mm": mm(dpref.get("PageHeight")),
            "facing_pages": dpref.get("FacingPages"),
            "pages_per_document": dpref.get("PagesPerDocument"),
            "column_gutter_mm": mm(dpref.get("ColumnGutter")),
            "document_bleed_top_mm": mm(dpref.get("DocumentBleedTopOffset")),
            "document_bleed_bottom_mm": mm(dpref.get("DocumentBleedBottomOffset")),
            "document_bleed_inside_mm": mm(dpref.get("DocumentBleedInsideOrLeftOffset")),
            "document_bleed_outside_mm": mm(dpref.get("DocumentBleedOutsideOrRightOffset")),
            "slug_top_mm": mm(dpref.get("SlugTopOffset")),
            "page_margin_top_mm": mm(dpref.get("PageMarginTop")),
            "page_margin_bottom_mm": mm(dpref.get("PageMarginBottom")),
            "page_margin_left_mm": mm(dpref.get("PageMarginLeft")),
            "page_margin_right_mm": mm(dpref.get("PageMarginRight")),
            "custom_page_size": dpref.get("CustomPageSize"),
        }
    spreads = [s.get("src") for s in iter_name(root, "Spread")]
    masters = [s.get("src") for s in iter_name(root, "MasterSpread")]
    stories = [s.get("src") for s in iter_name(root, "Story")]
    return {"pref": pref, "spreads": spreads, "masters": masters, "stories": stories}


def story_text(root):
    paras = []
    for p in iter_name(root, "ParagraphStyleRange"):
        parts = []
        for c in iter_name(p, "Content"):
            parts.append(c.text or "")
        txt = "".join(parts).strip()
        if txt:
            paras.append({"style": p.get("AppliedParagraphStyle"), "text": txt})
    return paras


def collect_pages(idml_dir, order):
    pages = []
    page_seq = 0
    for src in order:
        path = os.path.join(idml_dir, src.replace("/", os.sep))
        root = read_tree(path)
        sp = root_of(root)
        page_list = children(sp, "Page")
        for p in page_list:
            page_seq += 1
            mp = child(p, "MarginPreference")
            pages.append({
                "seq": page_seq,
                "spread": os.path.basename(src),
                "page_self": p.get("Self"),
                "page_name": p.get("Name"),
                "size_mm": [mm(p.get("GeometricBounds", "0 0 0 0").split()[3]),
                            mm(p.get("GeometricBounds", "0 0 0 0").split()[2])],
                "master": p.get("AppliedMaster"),
                "margin": margin_of(mp),
                "guides": [parse_guide(g) for g in iter_name(sp, "Guide")],
                "text_frames": [
                    {
                        "self": tf.get("Self"),
                        "story": tf.get("ParentStory"),
                        "bounds_mm": [mm(x) for x in tf.get("GeometricBounds", "").split()],
                        "obj_style": tf.get("AppliedObjectStyle"),
                        "layer": tf.get("ItemLayer"),
                    }
                    for tf in iter_name(sp, "TextFrame")
                    if tf.get("ParentStory") and len(tf.get("GeometricBounds", "").split()) == 4
                ],
                "rects": len(list(iter_name(sp, "Rectangle"))),
                "graphic_frames": len(list(iter_name(sp, "Rectangle"))) + len(list(iter_name(sp, "Polygon"))) + len(list(iter_name(sp, "Oval"))),
                "groups": len(list(iter_name(sp, "Group"))),
            })
    return pages


def main():
    idml_dir = sys.argv[1]
    out_dir = sys.argv[2]
    os.makedirs(out_dir, exist_ok=True)
    doc = collect_document(idml_dir)
    report = {
        "document": doc,
        "masters": collect_masters(idml_dir),
        "pages": collect_pages(idml_dir, doc["spreads"]),
        "styles": collect_styles(idml_dir),
        "colors": collect_colors(idml_dir),
        "fonts": collect_fonts(idml_dir),
    }
    with open(os.path.join(out_dir, "report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print("spreads:", len(doc["spreads"]))
    print("stories:", len(doc["stories"]))
    print("pages:", len(report["pages"]))
    print("pref:", json.dumps(doc["pref"], ensure_ascii=False))
    for m in report["masters"]:
        first = m["pages"][0] if m["pages"] else {}
        print("master", m["file"], m["name"], "pages", [p.get("name") for p in m["pages"]],
              "margin", json.dumps(first.get("margin"), ensure_ascii=False),
              "guides", len(m["guides"]), "frames", len(m["text_frames"]))


if __name__ == "__main__":
    main()
