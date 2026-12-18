# -*- coding: utf-8 -*-
"""统计样本 IDML 的「实况」：真正被用到的色板、字号、字体、行距、对齐。

用法：
    python 统计实况.py <idml目录> <输出json>

只读。用于区分「色板里存了什么」与「版面里真正用了什么」。
命名空间遍历统一走 `idml.py`。
"""
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import idml  # noqa: E402
from idml import iter_name, local  # noqa: E402


def scan_colors(idml_dir):
    fills = Counter()
    strokes = Counter()
    d = os.path.join(idml_dir, "Spreads")
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".xml"):
            continue
        root = idml.read_tree(os.path.join(d, fn))
        for el in root.iter():
            if not isinstance(el.tag, str):
                continue
            t = local(el.tag)
            if t in ("TextFrame", "Rectangle", "Polygon", "Oval",
                     "GraphicLine", "Group", "PathGeometry"):
                f = el.get("FillColor")
                if f:
                    fills[f] += 1
                s = el.get("StrokeColor")
                if s:
                    strokes[s] += 1
    return fills, strokes


def scan_typography(idml_dir):
    sizes = Counter()
    fonts = Counter()
    leadings = Counter()
    just = Counter()
    tints = Counter()
    fills = Counter()
    d = os.path.join(idml_dir, "Stories")
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".xml"):
            continue
        root = idml.read_tree(os.path.join(d, fn))
        for csr in iter_name(root, "CharacterStyleRange"):
            ps = csr.get("PointSize")
            if ps:
                sizes[round(float(ps), 1)] += 1
            ld = csr.get("Leading")
            if ld:
                leadings[round(float(ld), 1)] += 1
            fc = csr.get("FillColor")
            if fc:
                fills[fc] += 1
            ft = csr.get("FillTint")
            if ft:
                tints[ft] += 1
            af = None
            for c in csr.iter():
                if local(c.tag) == "AppliedFont":
                    af = (c.text or "").strip()
                    break
            if af:
                fonts[af] += 1
        for psr in iter_name(root, "ParagraphStyleRange"):
            j = psr.get("Justification")
            if j:
                just[j] += 1
    return sizes, fonts, leadings, just, fills, tints


def main():
    idml_dir = sys.argv[1]
    out = sys.argv[2]
    fills, strokes = scan_colors(idml_dir)
    sizes, fonts, leadings, just, tfill, tints = scan_typography(idml_dir)
    rep = {
        "item_fill_colors": fills.most_common(),
        "item_stroke_colors": strokes.most_common(),
        "char_point_sizes": sizes.most_common(),
        "char_fonts": fonts.most_common(),
        "char_leadings": leadings.most_common(),
        "para_justification": just.most_common(),
        "char_fill_colors": tfill.most_common(),
        "char_fill_tints": tints.most_common(),
    }
    with open(out, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)
    print("== 字号（pt，出现次数）==")
    print(rep["char_point_sizes"][:20])
    print("== 字体 ==")
    print(rep["char_fonts"][:10])
    print("== 行距 ==")
    print(rep["char_leadings"][:12])
    print("== 对齐 ==")
    print(rep["para_justification"][:8])
    print("== 物件填充色 ==")
    print(rep["item_fill_colors"][:15])
    print("== 文字色 ==")
    print(rep["char_fill_colors"][:15])


if __name__ == "__main__":
    main()
