# -*- coding: utf-8 -*-
"""把样本 IDML 逐页导出为可读清单：页序、页名、对象几何、每块文字全文。

用法：
    python 导出逐页文本.py <idml目录> <输出目录>

产出：
    逐页文本.json   机器可读，供页规格生成
    逐页文本.md     人工核对用

命名空间、仿射与故事读取统一走 `idml.py`；本脚本沿用 1 位小数。
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import idml  # noqa: E402
from idml import children, first, iter_name, local, mm  # noqa: E402
from idml import bounds_all_points  # noqa: E402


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
            "runs": chunks if len(chunks) > 1 else [{"text": plain,
                                                     "char": chunks[0]["char"]}],
        })
    return out


def main():
    idml_dir = sys.argv[1]
    out_dir = sys.argv[2]
    os.makedirs(out_dir, exist_ok=True)

    stories = idml.load_stories(idml_dir)

    pages = []
    seq = 0
    for src in idml.spread_order(idml_dir):
        sp, ox, oy = idml.load_spread(idml_dir, src)
        pg = first(sp, "Page")
        if pg is None:
            continue
        seq += 1
        items = []
        for kind in ("TextFrame", "Rectangle", "Polygon", "Oval", "Group", "GraphicLine"):
            for el in children(sp, kind):
                b = bounds_all_points(el)
                if b is None:
                    continue
                b = (b[0] - ox, b[1] - oy, b[2] - ox, b[3] - oy)
                rec = {
                    "kind": kind,
                    "self": el.get("Self"),
                    "box_mm": [mm(b[0], 1), mm(b[1], 1), mm(b[2], 1), mm(b[3], 1)],
                    "w_mm": mm(b[2] - b[0], 1),
                    "h_mm": mm(b[3] - b[1], 1),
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
