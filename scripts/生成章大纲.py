# -*- coding: utf-8 -*-
"""从总目录大纲提取第 1 章（含其二级节）为单章大纲 md，供 M4 单章验收使用。"""
import os
import sys

ROOT = r"D:\ZHULEIYANG\AAL"
sys.path.insert(0, os.path.join(ROOT, "src"))
from aal import docdoc  # noqa: E402

src = os.path.join(ROOT, "inputs", "样本_滨海新区中试基地", "00_目录大纲.md")
out = os.path.join(ROOT, "outputs", "M4验收", "目录大纲-第1章.md")
o = docdoc.parse_outline(src)
ch = [c for c in o["chapters"] if c["no"] == 1][0]
lines = ["# 目录大纲 · 第 1 章（M4 单章验收用）", "",
         "## 一、一级目录", "", "%d\u3000%s" % (ch["no"], ch["name"]), "",
         "## 二、二级目录", ""]
for s in ch["sections"]:
    lines.append("%s\u3000%s" % (s["no"], s["name"]))
    lines.append("")
open(out, "w", encoding="utf-8").write("\n".join(lines))
print("wrote", out, "sections", len(ch["sections"]))
