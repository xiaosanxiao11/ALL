# -*- coding: utf-8 -*-
"""把 layout.json 的正文块整理成「节 → 页 → 块 → 行」的纯文本，
供页规格生成与重排使用。

用法：
    python 导出正文.py <layout.json> <输出目录>

规则：
- 排除右上角标（节号/节名/章名），角标单独记录成 section 元信息
- 每块保留坐标、字号、加粗、颜色、对齐
- \u2028 为分行符，还原成换行
"""
import json
import os
import sys

CORNER_Y = 38.0
CORNER_X = 300.0


def is_corner(b):
    return b[1] < CORNER_Y and b[0] > CORNER_X


def clean(t):
    return t.replace("\u2028", "\n").replace("\u2029", "\n")


def main():
    src, out_dir = sys.argv[1], sys.argv[2]
    os.makedirs(out_dir, exist_ok=True)
    data = json.load(open(src, encoding="utf-8"))

    pages = []
    for p in data["pages"]:
        corner = {"no": None, "name": None, "chapter": None}
        blocks = []
        for it in p["items"]:
            if "box_mm" not in it:
                continue
            b = it["box_mm"]
            if it["kind"] == "TextFrame" and is_corner(b) and it.get("paragraphs"):
                txt = clean("".join(pa["text"] for pa in it["paragraphs"])).strip()
                if not txt:
                    continue
                if b[1] < 15.5:
                    corner["no"] = txt
                elif b[1] < 21.0:
                    corner["name"] = txt
                else:
                    corner["chapter"] = txt
                continue
            if it["kind"] != "TextFrame" or not it.get("paragraphs"):
                continue
            paras = []
            for pa in it["paragraphs"]:
                r = pa["runs"][0] if pa["runs"] else {}
                paras.append({
                    "text": clean(pa["text"]),
                    "size": r.get("size"),
                    "font": r.get("font"),
                    "bold": (r.get("font_style") or "").lower() == "bold",
                    "color": r.get("color"),
                    "just": pa.get("justification"),
                })
            blocks.append({
                "box": b, "w": it.get("w_mm"), "h": it.get("h_mm"),
                "fill": it.get("fill"), "stroke": it.get("stroke"),
                "chars": it.get("chars", 0), "paras": paras,
            })
        blocks.sort(key=lambda x: (round(x["box"][1] / 4.0), x["box"][0]))
        pages.append({"seq": p["seq"], "page_name": p["page_name"],
                      "master": p["master"], "corner": corner, "blocks": blocks})

    json.dump({"pages": pages}, open(os.path.join(out_dir, "正文.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    lines = ["# 样本正文（角标已剥离）", ""]
    for p in pages:
        c = p["corner"]
        lines.append("## 第 %d 页 %s ｜ %s %s ｜ %s"
                     % (p["seq"], p["page_name"], c["no"] or "—",
                        c["name"] or "—", c["chapter"] or "—"))
        for b in p["blocks"]:
            bb = b["box"]
            lines.append("- 块 [%s,%s→%s,%s] %s×%s 填充=%s"
                         % (bb[0], bb[1], bb[2], bb[3], b["w"], b["h"], b["fill"] or "无"))
            for pa in b["paras"]:
                tag = "粗" if pa["bold"] else "常"
                lines.append("    · %spt/%s %s" % (pa["size"], tag, pa["text"]))
        lines.append("")
    open(os.path.join(out_dir, "正文.md"), "w", encoding="utf-8").write("\n".join(lines))
    print("pages", len(pages),
          "blocks", sum(len(p["blocks"]) for p in pages))


if __name__ == "__main__":
    main()
