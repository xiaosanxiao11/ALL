# -*- coding: utf-8 -*-
"""M4 单章出件数据：目录页＋章隔页＋8 页正文，一次出件。

用法：
    python 生成M4出件数据.py <页规格.json> <目录大纲.md> <输出.json>

产出结构（JSX 只按表执行）：
{
  "version": "...",
  "page": {"w_mm":420,"h_mm":297,"margin_mm":{...}},
  "swatches": [...],
  "styles": [{"key","name","size","leading","font","color"}, ...],
  "pages": [
    {"id":"TOC","page_type":"toc","items":[...],"rects":[],"lines":[]},
    {"id":"C01","page_type":"chapter_page","items":[...],"rects":[],"lines":[...]},
    {"id":"A-01","page_type":"content","items":[...],"rects":[...],"lines":[]},
    ...
  ]
}
每页 items 的 label 为 AAL|<页id>|<role>|<序号>；box 为 InDesign [y0,x0,y1,x1] mm。
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from aal import docdoc, pagespec, theme  # noqa: E402

STYLE_DEF = {
    # key: (name, size_key, font_key, color_key, leading_factor)
    "mark":          ("AAL/节号",     "mark",          "latin_bold",    "primary",   1.7),
    "title":         ("AAL/页论题",   "title",         "title",         "primary",   1.7),
    "note":          ("AAL/注释",     "note",          "body",          "gray",      1.7),
    "subtitle":      ("AAL/栏首小标", "subtitle",      "title",         "ink",       1.7),
    "body":          ("AAL/正文",     "body",          "body",          "ink",       1.7),
    "label":         ("AAL/标注",     "note",          "body",          "gray",      1.7),
    "conclusion":    ("AAL/结论",     "conclusion",    "title",         "paper",     1.7),
    "stat":          ("AAL/数据",     "stat",          "latin_bold",    "secondary", 1.7),
    "section_name":  ("AAL/角标节名", "mark",          "title",         "primary",   1.15),
    "chapter_name":  ("AAL/角标章名", "note",          "body",          "gray",      1.15),
    "footer":        ("AAL/页码",     "footer",        "latin_regular", "gray",      1.15),
    "toc_title":     ("AAL/目录标题", "toc_title",     "title",         "primary",   1.15),
    "toc_chapter":   ("AAL/目录章",   "toc_chapter",   "title",         "ink",       1.25),
    "toc_section":   ("AAL/目录节",   "toc_section",   "body",          "gray",      1.25),
    "toc_page_no":   ("AAL/目录页码", "toc_section",   "latin_regular", "gray",      1.25),
    "chapter_no":    ("AAL/章号",     "chapter_no",    "latin_bold",    "primary",   1.10),
    "chapter_title": ("AAL/章标题",   "chapter_title", "title",         "ink",       1.20),
    "figure":        ("AAL/图注",     "note",          "body",          "gray",      1.25),
}


def font_name(tok):
    f = theme.FONT[tok]
    return "%s\t%s" % (f["family"], f["style"])


def yxbox(box):
    return [round(box[1], 2), round(box[0], 2), round(box[3], 2), round(box[2], 2)]


def align_of(role):
    if role == "toc_page_no":
        return "right"
    if role == "stat":
        return "center"
    return "left"


def style_key_of_role(role):
    """页规格角色 → 样式键。"""
    return {
        "mark": "mark", "title": "title", "note": "note", "subtitle": "subtitle",
        "body": "body", "lead": "body", "label": "label", "conclusion": "conclusion",
        "stat": "stat", "figure": "figure", "figure_caption": "figure",
    }.get(role, "body")


def resolve_src(src, workspace_root):
    """图框 src 相对工作区解析；存在则返回绝对路径，否则返回 (None, 原因)。"""
    if not src:
        return None, "未指定 src（A 档占位）"
    raw = src.replace("\\", "/")
    full = os.path.abspath(os.path.join(workspace_root, raw))
    root = os.path.abspath(workspace_root)
    if not (full == root or full.startswith(root + os.sep)):
        return None, "src 越出工作区：%s" % src
    if not os.path.isfile(full):
        return None, "图片不存在：%s" % src
    return full, ""


def main():
    spec_path, outline_path, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
    theme.load_tokens()
    spec = pagespec.load(spec_path)
    resolved_cache = {pg["id"]: pg for pg in pagespec.resolve(spec)}
    outline = docdoc.parse_outline(outline_path)
    built = docdoc.build(spec, outline, with_page_numbers=True)

    swatches = [{"name": "AAL/%s" % c["name"], "key": k,
                 "cmyk": [round(v, 2) for v in c["cmyk"]]}
                for k, c in theme.COLOR.items()]
    styles = []
    for key, (name, size_key, font_key, color_key, lf) in STYLE_DEF.items():
        size = theme.SIZE[size_key]
        styles.append({"key": key, "name": name, "size": size,
                       "leading": round(size * lf, 2),
                       "font": font_name(font_key),
                       "color": "AAL/%s" % theme.COLOR[color_key]["name"]})

    pages = []
    for bp in built["pages"]:
        ptype = bp.get("page_type")
        items, rects, lines = [], [], []
        if ptype in ("toc", "chapter_page"):
            for b in bp.get("blocks", []):
                role = b.get("role")
                if role == "chapter_rule":
                    x0, y0, x1, y1 = b["box"]
                    lines.append({"kind": "chapter_rule", "box": [round(y0, 2), round(x0, 2),
                                                                  round(y0, 2), round(x1, 2)],
                                  "color": "AAL/%s" % theme.COLOR["primary"]["name"],
                                  "pt": theme.HAIRLINE_PT})
                    continue
                items.append({"role": role, "style": role,
                              "text": b.get("text", ""),
                              "box": yxbox(b["box"]),
                              "align": "right" if b.get("align") == "right" else "left"})
        else:
            rpg = resolved_cache.get(bp["id"])
            if rpg is None:
                raise RuntimeError("页规格里找不到页 %s" % bp["id"])
            for b in rpg["blocks"]:
                if b["role"] == "conclusion":
                    rects.append({"kind": "conclusion-bg", "box": yxbox(b["box"]),
                                  "color": "AAL/%s" % theme.COLOR["secondary"]["name"],
                                  "stroke": 0})
                    for it in b["items"]:
                        items.append({"role": it["role"],
                                      "style": style_key_of_role(it["role"]),
                                      "text": it["text"].replace("\n", "\r"),
                                      "box": yxbox(it["box"]), "align": "left"})
                    continue
                if b["role"] == "figure":
                    # 图框：有 src 且文件存在则真实置图（B 档）；否则保留占位并写明原因。
                    fr = b["frame"]
                    abs_src, reason = resolve_src(fr.get("src", ""), ROOT)
                    rects.append({"kind": "figure-frame", "box": yxbox(fr["box"]),
                                  "color": "AAL/%s" % theme.COLOR["hair"]["name"],
                                  "stroke": 0.3, "stroke_dashed": abs_src is None,
                                  "src": abs_src or fr.get("src", ""),
                                  "src_rel": fr.get("src", ""),
                                  "place": abs_src is not None,
                                  "place_reason": reason,
                                  "fit": fr.get("fit", "cover"),
                                  "caption": fr.get("caption", ""),
                                  "vband": fr.get("vband", "main")})
                    for it in b["items"]:
                        items.append({"role": it["role"],
                                      "style": style_key_of_role(it["role"]),
                                      "text": it["text"].replace("\n", "\r"),
                                      "box": yxbox(it["box"]), "align": "center"})
                    continue
                for it in b["items"]:
                    if it["role"] == "mark":
                        continue
                    if it["role"] in ("figure", "table"):
                        rects.append({"kind": "placeholder", "box": yxbox(it["box"]),
                                      "color": "AAL/%s" % theme.COLOR["gray"]["name"],
                                      "stroke": 1.0})
                        continue
                    items.append({"role": it["role"],
                                  "style": style_key_of_role(it["role"]),
                                  "text": it["text"].replace("\n", "\r"),
                                  "box": yxbox(it["box"]),
                                  "align": align_of(it["role"])})
        # 角标与页脚改由母版承载：页面只给覆盖文字，不再出页面级文本框。
        overrides = []
        for key, text in (bp.get("masterOverrides") or {}).items():
            if text:
                overrides.append({"role": key, "text": text})
        pages.append({"id": bp["id"], "page_type": ptype, "items": items,
                      "rects": rects, "lines": lines,
                      "master": bp.get("master") or "正文母版",
                      "master_overrides": overrides,
                      "page_numbers": (bp.get("page_type") == "toc")})

    masters = {}
    for name, m in (built.get("masters") or {}).items():
        mitems = []
        for it in m.get("items", []):
            entry = {"role": it["role"], "style": style_key_of_role(it["role"]),
                     "text": (it.get("text") or "").replace("\n", "\r"),
                     "box": yxbox(it["box"]),
                     "align": "center" if it["role"] == "footer" else "left"}
            if it.get("auto_page_number"):
                entry["auto_page_number"] = True
            mitems.append(entry)
        masters[name] = {"name": name, "items": mitems}

    data = {"version": spec["meta"]["版本"],
            "page": {"w_mm": theme.PAGE_W, "h_mm": theme.PAGE_H,
                     "margin_mm": dict(theme.MARGIN)},
            "swatches": swatches, "styles": styles,
            "masters": masters, "pages": pages}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    json.dump(data, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("页数:", len(pages),
          "项:", sum(len(p["items"]) for p in pages),
          "矩形:", sum(len(p["rects"]) for p in pages),
          "线:", sum(len(p["lines"]) for p in pages))
    for p in pages:
        print("  %s %s 项%d 矩形%d 线%d" % (p["id"], p["page_type"], len(p["items"]),
                                          len(p["rects"]), len(p["lines"])))


if __name__ == "__main__":
    main()
