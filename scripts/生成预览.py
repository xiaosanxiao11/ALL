# -*- coding: utf-8 -*-
"""生成 M1 预览：页规格 → HTML、PDF、排布指标表。

用法：
    python 生成预览.py <页规格.json> <输出目录> [--no-pdf]
    --no-pdf 仅出 HTML＋排布指标（工作台交互预览快速路径）；默认仍出 PDF。
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
# scripts 目录放末尾：放前面会让 scripts\aal.py 遮蔽 src\aal 包。
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from aal import pagespec, preview, theme  # noqa: E402
from 浏览器 import print_pdf  # noqa: E402


def to_pdf(html_path, pdf_path):
    return print_pdf(html_path, pdf_path)


def main():
    args = [a for a in sys.argv[1:] if a != "--no-pdf"]
    no_pdf = "--no-pdf" in sys.argv[1:]
    if len(args) < 2:
        raise SystemExit("用法：生成预览.py <页规格.json> <输出目录> [--no-pdf]")
    spec_path, out_dir = args[0], args[1]
    os.makedirs(out_dir, exist_ok=True)
    tk = theme.Tokens.load()
    spec = pagespec.load(spec_path)

    html_path = os.path.join(out_dir, "预览.html")
    preview.write(spec, html_path,
                  title="%s · 预览 %s" % (spec["meta"]["项目"], spec["meta"]["版本"]),
                  tokens=tk)
    print("HTML:", html_path)

    if no_pdf:
        print("PDF: 跳过（--no-pdf，工作台交互预览快速路径）")
    else:
        pdf_path = os.path.join(out_dir, "预览.pdf")
        ok, err = to_pdf(html_path, pdf_path)
        print("PDF:", pdf_path, "ok" if ok else ("跳过/" + err))

    pages = pagespec.resolve(spec, tk)
    metrics = []
    print("页数:", len(pages))
    for pg in pages:
        panels = pg["panels"]
        print("  页 %s ［%s %s］ 块 %d（分块 %d） 空格 %d"
              % (pg["id"], pg["section"], pg["title"], len(pg["blocks"]), panels,
                 len(pg["free_cells"])))
        for b in pg["blocks"]:
            info = "  块[%s,%s,%s,%s] %s 高格%.1f" % (
                b["grid"][0], b["grid"][1], b["grid"][2], b["grid"][3],
                b["role"], b["box"][3] - b["box"][1])
            if b["role"] == "panel":
                info += " 项%d 用高%.1f" % (len(b["items"]), b["used_h"])
                body_chars = sum(it["chars"] for it in b["items"] if it["role"] == "body")
                info += " 正文字%d" % body_chars
            print(info)
        for w in pg["warn"]:
            print("     ! " + w)
        metrics.append({"id": pg["id"], "section": pg["section"], "title": pg["title"],
                        "panels": panels, "blocks": len(pg["blocks"]),
                        "free_cells": pg["free_cells"], "warn": pg["warn"],
                        "detail": [{"role": b["role"], "grid": b["grid"], "box": b["box"],
                                    "used_h": b.get("used_h")} for b in pg["blocks"]]})
    with open(os.path.join(out_dir, "排布指标.json"), "w", encoding="utf-8") as f:
        json.dump({"version": spec["meta"]["版本"], "pages": metrics},
                  f, ensure_ascii=False, indent=1)
    if any(pg["warn"] for pg in pages):
        print("存在告警，见上")


if __name__ == "__main__":
    main()
