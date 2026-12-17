# -*- coding: utf-8 -*-
"""归纳样本页型：只看「落在版心内」的叶子对象，按版面骨架打标签。

输入：提取版面.py 产出的 layout.json
用法：python 归纳页型.py <layout.json> <输出json>
"""
import json
import sys

PAGE_W, PAGE_H = 420.0, 297.0
M = {"top": 15.0, "bottom": 15.0, "left": 20.0, "right": 15.0}
LIVE_W = PAGE_W - M["left"] - M["right"]
LIVE_H = PAGE_H - M["top"] - M["bottom"]
LIVE = LIVE_W * LIVE_H
TOL = 2.0


def area(b):
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def on_page(b):
    """对象至少有一半落在页面内才算在页上。"""
    x0, y0 = max(0.0, b[0]), max(0.0, b[1])
    x1, y1 = min(PAGE_W, b[2]), min(PAGE_H, b[3])
    vis = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    return area(b) > 0 and vis / area(b) >= 0.5


def classify(page):
    leaves = [i for i in page["items"]
              if i["kind"] in ("TextFrame", "Rectangle", "Polygon", "Oval", "GraphicLine")
              and "box_mm" in i and on_page(i["box_mm"])]
    tblocks = [i for i in leaves if i["kind"] == "TextFrame" and i.get("chars")]
    chars = sum(i.get("chars", 0) for i in tblocks)
    big = max([area(i["box_mm"]) for i in leaves] or [0])
    ratio = big / LIVE
    thin = sum(1 for i in leaves
               if i["kind"] in ("Rectangle", "Polygon", "GraphicLine")
               and 0 < i["h_mm"] <= 6 and i["w_mm"] >= 30)
    if not tblocks and not leaves:
        return "空白页"
    if not tblocks and len(leaves) <= 2:
        return "空白页/底图"
    if thin >= 3 and chars > 40:
        return "表格页"
    if ratio >= 0.55 and len(tblocks) <= 5:
        return "满版图页"
    if 0.20 <= ratio < 0.55 and 3 <= len(tblocks) <= 10:
        return "图文页"
    if len(tblocks) > 10:
        return "多块页"
    if ratio < 0.20 and len(tblocks) >= 3:
        return "纯文字页"
    return "小字/图注页"


def main():
    src, out = sys.argv[1], sys.argv[2]
    data = json.load(open(src, encoding="utf-8"))
    tags = []
    for p in data["pages"]:
        leaves = [i for i in p["items"]
                  if i["kind"] in ("TextFrame", "Rectangle", "Polygon", "Oval", "GraphicLine")
                  and "box_mm" in i]
        tags.append({
            "seq": p["seq"], "page_name": p["page_name"], "master": p["master"],
            "type": classify(p),
            "text_blocks": sum(1 for i in leaves if i["kind"] == "TextFrame" and i.get("chars")),
            "chars": sum(i.get("chars", 0) for i in leaves),
            "leaves": len(leaves),
            "offpage": sum(1 for i in leaves if not on_page(i["box_mm"])),
        })
    dist = {}
    for t in tags:
        dist[t["type"]] = dist.get(t["type"], 0) + 1
    json.dump({"distribution": dist, "pages": tags}, open(out, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("页型分布：")
    for k, v in sorted(dist.items(), key=lambda x: -x[1]):
        print("  %-10s %d 页" % (k, v))
    print("\n按页序（只列有文字或有对象的）：")
    for t in tags:
        if t["leaves"] or t["chars"]:
            print("%3d %-5s %-10s 文字块%2d 字%4d 对象%3d 越页%2d"
                  % (t["seq"], t["page_name"], t["type"], t["text_blocks"], t["chars"],
                     t["leaves"], t["offpage"]))


if __name__ == "__main__":
    main()
