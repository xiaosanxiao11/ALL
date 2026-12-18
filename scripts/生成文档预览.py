# -*- coding: utf-8 -*-
"""M1.5 文档预览：版式系统（目录页／章隔页／正文母版族）＋ M1 正文页。

用法：
    python 生成文档预览.py <页规格.json> <目录大纲.md> <输出目录>

输出：
    文档预览.html   （?guides=1 显辅助线）
    文档预览.pdf    （Edge headless 打印）
    版式系统.json   生成的母版族、页序、页数与一致性自检结果
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from aal import docdoc, pagespec, preview, theme  # noqa: E402

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"


def to_pdf(html_path, pdf_path):
    if not os.path.exists(EDGE):
        return False
    subprocess.run([EDGE, "--headless", "--disable-gpu", "--no-pdf-header-footer",
                    "--print-to-pdf=" + pdf_path,
                    "file:///" + html_path.replace("\\", "/")], capture_output=True, timeout=180)
    return os.path.exists(pdf_path)


def main():
    spec_path, outline_path, out_dir = sys.argv[1], sys.argv[2], sys.argv[3]
    with_pagenum = len(sys.argv) > 4 and sys.argv[4] == "pagenum"
    os.makedirs(out_dir, exist_ok=True)
    theme.load_tokens()
    spec = pagespec.load(spec_path)
    outline = docdoc.parse_outline(outline_path)

    built = docdoc.build(spec, outline, with_page_numbers=with_pagenum)
    check = docdoc.audit(built, outline)

    resolved = pagespec.resolve(spec)
    by_id = {pg["id"]: pg for pg in resolved}
    # 用页规格解出的正文块替换 built 里 content 页的 blocks
    for pg in built["pages"]:
        if pg.get("page_type") == "content":
            pg["resolved"] = by_id.get(pg["id"])

    html_path = os.path.join(out_dir, "文档预览.html")
    html = preview.render_document(spec, built,
                                   title="%s · 版式系统预览 %s" % (
                                       spec["meta"]["项目"], spec["meta"]["版本"]))
    open(html_path, "w", encoding="utf-8").write(html)
    print("HTML:", html_path)

    pdf_path = os.path.join(out_dir, "文档预览.pdf")
    print("PDF:", pdf_path, "ok" if to_pdf(html_path, pdf_path) else "跳过")

    system = {
        "version": spec["meta"]["版本"],
        "page_size_mm": built["page_size_mm"],
        "margin_mm": built["margin_mm"],
        "masters": built.get("master_names", []),
        "master_defs": built.get("masters", {}),
        "page_count": len(built["pages"]),
        "pages": [{"seq": p.get("seq"), "id": p["id"], "page_type": p.get("page_type"),
                   "master": p.get("master"), "chapter": p.get("chapter")}
                  for p in built["pages"]],
        "audit": check,
    }
    with open(os.path.join(out_dir, "版式系统.json"), "w", encoding="utf-8") as f:
        json.dump(system, f, ensure_ascii=False, indent=1)

    print("版式系统：页 %d（目录 %d、章隔页 %d、正文 %d）"
          % (len(built["pages"]),
             sum(1 for p in built["pages"] if p.get("page_type") == "toc"),
             sum(1 for p in built["pages"] if p.get("page_type") == "chapter_page"),
             sum(1 for p in built["pages"] if p.get("page_type") == "content")))
    print("章数:", len(outline["chapters"]),
          "二级节:", sum(len(c["sections"]) for c in outline["chapters"]))
    print("一致性自检:", "通过" if check["ok"] else "不通过")
    for f_ in check["fail"]:
        print("  ! " + f_)
    print("大纲: 一级章 %d、二级节 %d（目录大纲 md 一/二节）"
          % (len(outline["chapters"]), sum(len(c["sections"]) for c in outline["chapters"])))


if __name__ == "__main__":
    main()
