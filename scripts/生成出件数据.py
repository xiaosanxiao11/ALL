# -*- coding: utf-8 -*-
"""M2 出件数据 v2：把页规格 + 版式系统（母版角标、页脚）解析成 InDesign 出件指令表。

用法：
    python 生成出件数据.py <页规格.json> <目录大纲.md> <输出.json>

与 v1 的差别：加入 document 段——正文母版族（角标：节号/节名/章名；页脚页码）
与章隔页/目录页出件所需的数据（本阶段只出正文页的母版元素，章隔页/目录页留 M4）。

结构：
{
  "version": "spec-1.4",
  "page": {...},
  "swatches": [...], "styles": [...],
  "pages": [{"sheet","section","title","items","rects",
             "corner":[{"role","text","box"(y0,x0,y1,x1),"style","align"}],
             "footer":{"text","box","style"}}]
}
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from aal import docdoc, pagespec, theme  # noqa: E402

ROLE_STYLE = {
    "mark": "mark", "title": "title", "note": "note", "subtitle": "subtitle",
    "body": "body", "lead": "body", "label": "label", "conclusion": "conclusion",
    "stat": "stat", "section_name": "mark", "chapter_name": "note", "footer": "note",
}

STYLE_DEF = {
    "mark":       ("AAL/节号",     "mark",       "latin_bold", "primary"),
    "title":      ("AAL/页论题",   "title",      "title",      "primary"),
    "note":       ("AAL/注释",     "note",       "body",       "gray"),
    "subtitle":   ("AAL/栏首小标", "subtitle",   "title",      "ink"),
    "body":       ("AAL/正文",     "body",       "body",       "ink"),
    "label":      ("AAL/标注",     "note",       "body",       "gray"),
    "conclusion": ("AAL/结论",     "conclusion", "title",      "paper"),
    "stat":       ("AAL/数据",     "stat",       "latin_bold", "secondary"),
}


def font_name(tok):
    f = theme.FONT[tok]
    return "%s\t%s" % (f["family"], f["style"])


def color_name(hexv):
    for c in theme.COLOR.values():
        if c["hex"].lower() == (hexv or "").lower():
            return "AAL/%s" % c["name"]
    return None


def style_key_of(role):
    return ROLE_STYLE.get(role, "body")


def yxbox(box):
    """[x0,y0,x1,y1] → InDesign [y0,x0,y1,x1]。"""
    return [round(box[1], 2), round(box[0], 2), round(box[3], 2), round(box[2], 2)]


def main():
    spec_path, outline_path, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
    theme.load_tokens()
    spec = pagespec.load(spec_path)
    resolved = pagespec.resolve(spec)
    outline = docdoc.parse_outline(outline_path)
    chap = {c["no"]: c for c in outline["chapters"]}

    swatches = [{"name": "AAL/%s" % c["name"], "key": k,
                 "cmyk": [round(v, 2) for v in c["cmyk"]]}
                for k, c in theme.COLOR.items()]
    styles = []
    for key, (name, size_key, font_key, color_key) in STYLE_DEF.items():
        styles.append({
            "key": key, "name": name,
            "size": theme.SIZE[size_key],
            "leading": round(theme.SIZE[size_key] * theme.LEADING, 2),
            "font": font_name(font_key),
            "color": "AAL/%s" % theme.COLOR[color_key]["name"],
        })

    pages = []
    for pg in resolved:
        sec = str(pg.get("section") or "")
        ch_no = int(sec.split(".")[0]) if "." in sec else 0
        ch_name = chap[ch_no]["name"] if ch_no in chap else ""
        items, rects = [], []
        for b in pg["blocks"]:
            if b["role"] == "conclusion":
                rects.append({"kind": "conclusion-bg",
                              "box": yxbox(b["box"]), "color": "AAL/墨绿", "stroke": 0})
                for it in b["items"]:
                    items.append({"role": it["role"], "style": style_key_of(it["role"]),
                                  "text": it["text"].replace("\n", "\r"),
                                  "box": yxbox(it["box"]), "align": "left"})
                continue
            for it in b["items"]:
                if it["role"] == "mark":
                    continue      # 节号由母版角标承担
                if it["role"] in ("figure", "table"):
                    rects.append({"kind": "placeholder", "box": yxbox(it["box"]),
                                  "color": "AAL/中灰", "stroke": 1.0})
                    continue
                items.append({"role": it["role"], "style": style_key_of(it["role"]),
                              "text": it["text"].replace("\n", "\r"),
                              "box": yxbox(it["box"]),
                              "align": "center" if it["role"] == "stat" else "left"})
        # 母版族：角标（节号/节名/章名）＋页脚
        corner = docdoc.corner_of(sec, pg.get("title"), ch_no, ch_name)
        corner_items = []
        for key in ("section_no", "section_name", "chapter_name"):
            el = corner[key]
            corner_items.append({
                "role": "corner_" + key, "style": style_key_of(el["type"]),
                "text": el["text"], "box": yxbox(el["box"]), "align": "left",
            })
        pages.append({"sheet": pg["id"], "section": sec, "title": pg.get("title"),
                      "items": items, "rects": rects,
                      "corner": corner_items})

    data = {"version": spec["meta"]["版本"],
            "page": {"w_mm": theme.PAGE_W, "h_mm": theme.PAGE_H,
                     "margin_mm": dict(theme.MARGIN)},
            "swatches": swatches, "styles": styles, "pages": pages}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print("页数:", len(pages),
          "正文项:", sum(len(p["items"]) for p in pages),
          "矩形:", sum(len(p["rects"]) for p in pages),
          "角标项:", sum(len(p["corner"]) for p in pages))
    for p in pages:
        print("  %s 正文%d 矩形%d 角标%d" % (p["sheet"], len(p["items"]), len(p["rects"]), len(p["corner"])))


if __name__ == "__main__":
    main()
