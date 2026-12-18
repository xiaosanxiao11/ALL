# -*- coding: utf-8 -*-
"""PDF 交付前深查：页数、页面尺寸、字体嵌入、图像与链接。

用法：
    python 校验PDF.py <PDF> <输出报告.md> [--pages N] [--size 420x297] [--json 结果.json]

判定：
  页数     指定 --pages 时必须相等，否则 ERR。
  尺寸     指定 --size 时按毫米比对（±1 mm），否则只报告首页尺寸。
  字体     非标准 14 字体且未嵌入 → ERR（印厂会掉字）；
           标准 14 字体未嵌入 → 警告，不判错；
           已嵌入 → 通过。
  图像     统计 XObject 图像数并报告，不作为错误。
  链接     统计 URI 动作数并报告，不作为错误。

退出码：0 无 ERR；1 有 ERR；2 参数不足或读不了 PDF。
"""
import json
import os
import sys

STANDARD_14 = {
    "Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Helvetica-BoldOblique",
    "Times-Roman", "Times-Bold", "Times-Italic", "Times-BoldItalic",
    "Courier", "Courier-Bold", "Courier-Oblique", "Courier-BoldOblique",
    "Symbol", "ZapfDingbats",
}
MM_PER_PT = 25.4 / 72.0


def mm(pt):
    return float(pt) * MM_PER_PT


def norm_font_name(raw):
    """去掉子集前缀（ABCDEF+）与变体后缀，得到可比较的基础名。"""
    name = str(raw or "").lstrip("/")
    if "+" in name:
        name = name.split("+", 1)[1]
    for suffix in (",Bold", ",Italic", ",BoldItalic"):
        if name.endswith(suffix):
            name = name[: -len(suffix)]
    return name


def collect_fonts(reader):
    """遍历页面资源里的字体，返回 [{name, embedded, standard, subset}]。"""
    seen = {}
    for page in reader.pages:
        try:
            res = page.get("/Resources")
            if res is None:
                continue
            fonts = res.get("/Font")
            if fonts is None:
                continue
            fonts = fonts.get_object()
        except Exception:
            continue
        for key in list(fonts.keys()):
            try:
                font = fonts[key].get_object()
                base = str(font.get("/BaseFont", "")) or str(key)
                descriptor = font.get("/FontDescriptor")
                embedded = False
                if descriptor is not None:
                    descriptor = descriptor.get_object()
                    embedded = any(k in descriptor for k in (
                        "/FontFile", "/FontFile2", "/FontFile3"))
                if not embedded and font.get("/Subtype") == "/Type0":
                    descendants = font.get("/DescendantFonts")
                    if descendants is not None:
                        try:
                            desc = descendants.get_object()[0].get_object()
                            d2 = desc.get("/FontDescriptor")
                            if d2 is not None:
                                d2 = d2.get_object()
                                embedded = any(k in d2 for k in (
                                    "/FontFile", "/FontFile2", "/FontFile3"))
                        except Exception:
                            pass
                base_name = norm_font_name(base)
                entry = seen.setdefault(base, {
                    "name": base_name,
                    "raw": base,
                    "embedded": False,
                    "standard": base_name in STANDARD_14,
                    "subset": "+" in str(base),
                })
                entry["embedded"] = entry["embedded"] or embedded
            except Exception:
                continue
    return sorted(seen.values(), key=lambda x: x["name"])


def count_images(reader):
    total = 0
    for page in reader.pages:
        try:
            res = page.get("/Resources")
            if res is None:
                continue
            xobj = res.get("/XObject")
            if xobj is None:
                continue
            xobj = xobj.get_object()
            for key in list(xobj.keys()):
                try:
                    if xobj[key].get_object().get("/Subtype") == "/Image":
                        total += 1
                except Exception:
                    continue
        except Exception:
            continue
    return total


def count_links(reader):
    total = 0
    for page in reader.pages:
        try:
            annots = page.get("/Annots")
            if annots is None:
                continue
            for a in annots.get_object():
                try:
                    obj = a.get_object()
                    if obj.get("/Subtype") == "/Link":
                        total += 1
                except Exception:
                    continue
        except Exception:
            continue
    return total


def parse_args(argv):
    if len(argv) < 2:
        return None
    pdf_path, report = argv[0], argv[1]
    want_pages = None
    want_size = None
    json_path = None
    i = 2
    while i < len(argv):
        a = argv[i]
        if a == "--pages" and i + 1 < len(argv):
            want_pages = int(argv[i + 1])
            i += 2
        elif a == "--size" and i + 1 < len(argv):
            w, h = argv[i + 1].lower().split("x")
            want_size = (float(w), float(h))
            i += 2
        elif a == "--json" and i + 1 < len(argv):
            json_path = argv[i + 1]
            i += 2
        else:
            raise SystemExit("未知参数：%s\n%s" % (a, __doc__))
    return pdf_path, report, want_pages, want_size, json_path


def write_report(report, rows, errs, warns):
    lines = ["# PDF 深查", "", "> ERR %d 条；警告 %d 条。" % (len(errs), len(warns)), "",
             "| 项 | 值 | 结果 |", "| :-- | :-- | :-- |"]
    for r in rows:
        lines.append("| %s | %s | %s |" % r)
    if errs:
        lines += ["", "## ERR"] + ["- " + e for e in errs]
    if warns:
        lines += ["", "## 警告"] + ["- " + w for w in warns]
    os.makedirs(os.path.dirname(os.path.abspath(report)), exist_ok=True)
    with open(report, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main():
    parsed = parse_args(sys.argv[1:])
    if parsed is None:
        print(__doc__)
        return 2
    pdf_path, report, want_pages, want_size, json_path = parsed
    rows, errs, warns = [], [], []
    result = {"pdf": pdf_path, "pages": 0, "size_mm": None, "fonts": [],
              "images": 0, "links": 0, "ok": False}

    if not os.path.isfile(pdf_path):
        errs.append("PDF 不存在：%s" % pdf_path)
        write_report(report, rows, errs, warns)
        print("ERR:", len(errs))
        for e in errs:
            print("  ! " + e)
        return 1

    try:
        from pypdf import PdfReader
        reader = PdfReader(pdf_path)
    except Exception as e:
        errs.append("PDF 读取失败：%s" % e)
        write_report(report, rows, errs, warns)
        print("ERR:", len(errs))
        for e in errs:
            print("  ! " + e)
        return 2

    n = len(reader.pages)
    result["pages"] = n
    if want_pages is None:
        rows.append(("页数", str(n), "通过"))
    elif n == want_pages:
        rows.append(("页数", "%d（期望 %d）" % (n, want_pages), "通过"))
    else:
        rows.append(("页数", "%d（期望 %d）" % (n, want_pages), "ERR"))
        errs.append("页数不符：%d ≠ %d" % (n, want_pages))

    if n:
        box = reader.pages[0].mediabox
        w_mm, h_mm = mm(box.width), mm(box.height)
        result["size_mm"] = [round(w_mm, 1), round(h_mm, 1)]
        if want_size is None:
            rows.append(("尺寸", "%.1f×%.1f mm" % (w_mm, h_mm), "通过"))
        else:
            ok = abs(w_mm - want_size[0]) <= 1 and abs(h_mm - want_size[1]) <= 1
            rows.append(("尺寸", "%.1f×%.1f mm（期望 %.0f×%.0f）"
                         % (w_mm, h_mm, want_size[0], want_size[1]),
                         "通过" if ok else "ERR"))
            if not ok:
                errs.append("尺寸不符：%.1f×%.1f ≠ %.0f×%.0f mm"
                            % (w_mm, h_mm, want_size[0], want_size[1]))

    fonts = collect_fonts(reader)
    result["fonts"] = fonts
    missing = [f for f in fonts if not f["embedded"] and not f["standard"]]
    std_missing = [f for f in fonts if not f["embedded"] and f["standard"]]
    if not fonts:
        rows.append(("字体", "未检出字体", "通过"))
    else:
        rows.append(("字体", "检出 %d 个；未嵌入非标准 %d 个"
                     % (len(fonts), len(missing)),
                     "ERR" if missing else "通过"))
        for f in missing:
            errs.append("字体未嵌入且非标准 14：%s" % f["raw"])
        for f in std_missing:
            warns.append("标准 14 字体未嵌入（允许）：%s" % f["raw"])

    images = count_images(reader)
    links = count_links(reader)
    result["images"] = images
    result["links"] = links
    rows.append(("图像", "%d 个" % images, "通过"))
    rows.append(("链接", "%d 个" % links, "通过"))

    result["ok"] = not errs
    result["errs"] = errs
    result["warns"] = warns
    write_report(report, rows, errs, warns)
    if json_path:
        os.makedirs(os.path.dirname(os.path.abspath(json_path)), exist_ok=True)
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)

    print("ERR:", len(errs), "警告:", len(warns))
    for r in rows:
        print("  %-10s %-40s %s" % r)
    for e in errs:
        print("  ! " + e)
    for w in warns:
        print("  ~ " + w)
    return 0 if not errs else 1


if __name__ == "__main__":
    sys.exit(main())
