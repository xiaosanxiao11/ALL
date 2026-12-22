# -*- coding: utf-8 -*-
"""从 layout.json 还原「章 → 节 → 页 → 块 → 段落」三层内容结构。

依据：每页右上角有角标三件套（节号 18pt、节名 18pt、章名 10pt），
      角标在 93 页上位置完全一致，可作分节锚点。

用法：
    python 提取章节结构.py <layout.json> <输出目录>

产出：
    content.json  结构化正文（供页规格与重排使用）
    content.md    人工核对用

章隔页：没有右上角标、但页内带两位章号（如 03）与章名的页面（如第 25 页
「03 建筑设计」）。它们不是正文页，归入 content.json 的 `chapter_pages`，
不得并入上一小节。空白页／整页图（无文字块）仍跟随当前小节。
"""
import json
import os
import sys

# 角标区域：y < 38 且 x > 300，且不是页眉横线
CORNER = {"y_max": 38.0, "x_min": 300.0}
CN_NUM = "一二三四五六七八九十"


def read_order(items):
    """按 上→下、左→右 排块序。同一行容差 4 mm。"""
    blocks = [i for i in items
              if i["kind"] == "TextFrame" and i.get("chars") and "box_mm" in i
              and not is_corner(i)]
    blocks.sort(key=lambda i: (round(i["box_mm"][1] / 4.0), i["box_mm"][0]))
    return blocks


def is_corner(item):
    b = item["box_mm"]
    return b[1] < CORNER["y_max"] and b[0] > CORNER["x_min"]


def page_marker(page):
    """从角标取 (节号, 节名, 章名)。"""
    sec_no = sec_name = chap = None
    for i in page["items"]:
        if i["kind"] != "TextFrame" or "box_mm" not in i or not i.get("paragraphs"):
            continue
        b = i["box_mm"]
        if not (b[1] < CORNER["y_max"] and b[0] > CORNER["x_min"]):
            continue
        txt = "".join(p["text"] for p in i["paragraphs"]).strip()
        if not txt:
            continue
        if b[1] < 15.0 or (b[1] < 15.5 and b[3] < 16.0):
            sec_no = txt
        elif b[1] < 21.0:
            sec_name = txt
        else:
            chap = txt
    return sec_no, sec_name, chap


def chapter_marker(blocks):
    """识别无角标的章隔页：返回 (两位章号, 章名)；不是章隔页返回 None。

    章隔页版式为：两位章号（重复两次）、章名、该章节号列表。
    目录页的章号带前缀（如「2 06」），不是纯两位数字，不会误判。
    """
    texts = ["".join(pa.get("text", "") for pa in b.get("paragraphs", [])).strip()
             for b in blocks]
    nums = [t for t in texts if t.isdigit() and len(t) == 2]
    if not nums:
        return None
    names = [t for t in texts if t and not t.isdigit() and len(t) <= 20
             and "\t" not in t]
    return nums[0], (names[0] if names else None)


def main():
    src, out_dir = sys.argv[1], sys.argv[2]
    os.makedirs(out_dir, exist_ok=True)
    data = json.load(open(src, encoding="utf-8"))

    sections = []
    chapter_pages = []
    cur = None
    for p in data["pages"]:
        no, name, chap = page_marker(p)
        blocks = read_order(p["items"])
        chap_hint = chapter_marker(blocks) if not (no or chap) else None
        body = [{
            "box_mm": b["box_mm"],
            "w_mm": b["w_mm"],
            "h_mm": b["h_mm"],
            "chars": b.get("chars", 0),
            "paragraphs": [{
                "text": pa["text"],
                "style": pa["style"],
                "size": pa["runs"][0]["size"] if pa["runs"] else None,
                "font": pa["runs"][0]["font"] if pa["runs"] else None,
                "bold": (pa["runs"][0]["font_style"] or "").lower() == "bold" if pa["runs"] else False,
                "color": pa["runs"][0]["color"] if pa["runs"] else None,
                "justification": pa["justification"],
            } for pa in b.get("paragraphs", [])],
        } for b in blocks]

        rec = {
            "seq": p["seq"], "page_name": p["page_name"], "master": p["master"],
            "section_no": no, "section_name": name, "chapter": chap,
            "blocks": body,
            "chars": sum(b["chars"] for b in body),
        }
        if chap_hint:
            # 章隔页不并入上一小节；单独留档，供出件时作章隔页。
            chapter_pages.append({
                "seq": p["seq"], "page_name": p["page_name"], "master": p["master"],
                "chapter_no": chap_hint[0], "chapter_name": chap_hint[1],
                "chars": rec["chars"], "blocks": body,
            })
            cur = None
            continue
        if cur is None or (no and no != cur["section_no"]) or (chap and chap != cur["chapter"]):
            cur = {"section_no": no, "section_name": name, "chapter": chap, "pages": []}
            sections.append(cur)
        cur["pages"].append(rec)

    with open(os.path.join(out_dir, "content.json"), "w", encoding="utf-8") as f:
        json.dump({"sections": sections, "chapter_pages": chapter_pages}, f,
                  ensure_ascii=False, indent=1)

    lines = ["# 样本内容结构（章 → 节 → 页 → 块）", ""]
    for s in sections:
        chars = sum(pg["chars"] for pg in s["pages"])
        lines.append("## %s %s ｜ %s ｜ %d 页 ｜ %d 字"
                     % (s["section_no"] or "?", s["section_name"] or "（无节名）",
                        s["chapter"] or "（无章名）", len(s["pages"]), chars))
        for pg in s["pages"]:
            lines.append("### 第 %d 页（%s）" % (pg["seq"], pg["page_name"]))
            for bi, b in enumerate(pg["blocks"]):
                lines.append("- 块%d [%s,%s→%s,%s] %s×%s"
                             % (bi + 1, b["box_mm"][0], b["box_mm"][1],
                                b["box_mm"][2], b["box_mm"][3], b["w_mm"], b["h_mm"]))
                for pa in b["paragraphs"]:
                    flag = "B" if pa["bold"] else " "
                    lines.append("    · %s %spt %s" % (flag, pa["size"], pa["text"][:200]))
        lines.append("")
    with open(os.path.join(out_dir, "content.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print("sections:", len(sections))
    print("pages:", sum(len(s["pages"]) for s in sections))
    print("chapter_pages:", len(chapter_pages),
          [(c["chapter_no"], c["chapter_name"]) for c in chapter_pages])
    print("chars:", sum(pg["chars"] for s in sections for pg in s["pages"]))
    for s in sections[:8]:
        print(" ", s["chapter"], "|", s["section_no"], s["section_name"],
              "|", len(s["pages"]), "页")


if __name__ == "__main__":
    main()
