# -*- coding: utf-8 -*-
"""M4 单章验收校验：页规格/版式系统 vs InDesign 回读 vs PDF。

用法：
    python 校验M4.py <出件数据.json> <回读.json> <目录大纲-第1章.md> <PDF> <输出报告.md>

判据：
    1. 页数 10（目录 1＋章隔页 1＋正文 8）
    2. 每页文本项逐项一致（文字/样式名/字号/几何，容差 0.2 mm）
    3. 溢出 0
    4. 链接 0（无置入图）
    5. 目录页码与正文实际页序一致（节号→页序）
    6. 章隔页：章号 01、章名、主色线
    7. PDF 10 页、A3 420×297（±1 mm）
    8. 样式：全部为 AAL/* 命名样式
ERR 清零才通过。
"""
import json
import os
import re
import sys

TOL = 0.2


def norm(s):
    return (s or "").replace("\r", "\n").replace("\u2028", "\n").strip()


def _parse_outline_titles(path):
    """从章大纲 md 取本章章号与章名，避免把 M4 的章写死在校验里。

    大纲格式（outputs\\M4验收\\目录大纲-第1章.md）：
        ## 一级目录
        1　总体认识与建设定位
    """
    no, name = None, None
    if not os.path.exists(path):
        return {"chapter_no": None, "chapter_name": None}
    zone = None
    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if line.startswith("## "):
                zone = "ch" if "一级目录" in line else None
                continue
            if zone != "ch" or not line or line.startswith(("|", ">", "**", "#")):
                continue
            m = re.match(r"^(\d+)[\u3000\s]+(.+)$", line)
            if m:
                no = "%02d" % int(m.group(1))
                name = m.group(2).strip()
                break
    return {"chapter_no": no, "chapter_name": name}


def main():
    data_path, back_path, outline_md, pdf_path, report = sys.argv[1:6]
    data = json.load(open(data_path, encoding="utf-8"))
    back = json.load(open(back_path, encoding="utf-8"))
    errs, rows = [], []

    want_pages = data["pages"]
    got_pages = back.get("pages", [])
    ok_count = len(got_pages) == len(want_pages)
    rows.append(("页数", "%d（期望 %d）" % (len(got_pages), len(want_pages)),
                 "通过" if ok_count else "ERR"))
    if not ok_count:
        errs.append("页数 %d ≠ 期望 %d" % (len(got_pages), len(want_pages)))

    total_items = 0
    for pi, wp in enumerate(want_pages):
        if pi >= len(got_pages):
            break
        gp = got_pages[pi]
        # 文本按 label 末段序号配对
        got_by_key = {}
        for t in gp["texts"]:
            parts = t["label"].split("|")
            if len(parts) >= 4:
                got_by_key[parts[2] + "|" + parts[3]] = t
        if len(gp["texts"]) != len(wp["items"]):
            errs.append("%s 文本项数 %d ≠ 期望 %d"
                        % (wp["id"], len(gp["texts"]), len(wp["items"])))
        for ti, it in enumerate(wp["items"]):
            t = got_by_key.get(it["role"] + "|" + str(ti))
            if t is None:
                errs.append("%s 缺项 %s#%d" % (wp["id"], it["role"], ti))
                continue
            total_items += 1
            if norm(t["contents"]) != norm(it["text"]):
                errs.append("%s %s#%d 文字不一致：%r vs %r"
                            % (wp["id"], it["role"], ti, norm(it["text"])[:24],
                               norm(t["contents"])[:24]))
            b = t["bounds"]
            if (abs(b[0] - it["box"][0]) > TOL or abs(b[1] - it["box"][1]) > TOL
                    or abs(b[2] - it["box"][2]) > TOL or abs(b[3] - it["box"][3]) > TOL):
                errs.append("%s %s#%d 几何不一致" % (wp["id"], it["role"], ti))
            # 空文本框（如未填页码的目录项）取不到字号，回读为 None；
            # 这类项没有文字，跳过字号比对，不按缺陷计。
            if t.get("size") is not None:
                if abs(t["size"] - [s for s in data["styles"] if s["key"] == it["style"]][0]["size"]) > 0.01:
                    errs.append("%s %s#%d 字号不一致" % (wp["id"], it["role"], ti))
            if t["overflows"]:
                errs.append("%s %s#%d 溢出" % (wp["id"], it["role"], ti))

    # 溢出 / 链接
    ov = sum(1 for g in got_pages for t in g["texts"] if t["overflows"])
    rows.append(("溢出", str(ov), "通过" if ov == 0 else "ERR"))
    if ov:
        errs.append("溢出 %d 处" % ov)
    # 图框为 A 档占位（只画框、不置图），链接数必须为 0；
    # 若将来置入真实图片，此处须按图框数量改判据。
    links = back.get("linkCount", None)
    rows.append(("链接", "linkCount=%s（图框为占位，不置图）" % links,
                 "通过" if links in (0, None) else "ERR"))
    if links not in (0, None):
        errs.append("存在链接 %s（图框为占位，应为 0）" % links)

    # 图框：页规格里声明的图框必须在回读中存在，且几何一致
    want_figs = []
    for wp in want_pages:
        for ri, r in enumerate(wp.get("rects", [])):
            if r.get("kind") == "figure-frame":
                want_figs.append((wp["id"], ri, r))
    if want_figs:
        got_fig = {}
        for gp in got_pages:
            for r in gp.get("rects", []):
                parts = r.get("label", "").split("|")
                if len(parts) >= 3 and parts[2] == "figure-frame":
                    got_fig.setdefault(parts[1], []).append(r)
        fig_bad = []
        for pid, _ri, wr in want_figs:
            cands = got_fig.get(pid, [])
            hit = None
            for c in cands:
                b = c["bounds"]
                if all(abs(b[i] - wr["box"][i]) <= TOL for i in range(4)):
                    hit = c
                    break
            if hit is None:
                fig_bad.append("%s 图框缺失或几何不符" % pid)
        rows.append(("图框", "期望 %d 个；回读 %d 个%s"
                     % (len(want_figs), sum(len(v) for v in got_fig.values()),
                        "" if not fig_bad else "；不符 %d" % len(fig_bad)),
                     "通过" if not fig_bad else "ERR"))
        errs.extend(fig_bad)

        # 文字压图：图框区域内的正文／标题／图注一律算错位。
        # 回读 bounds 是 InDesign 的 geometricBounds，顺序为 [y0, x0, y1, x1]。
        # 角标与页脚在版心外，不参与比对。
        overlap = []
        for gp in got_pages:
            figs = [r for r in gp.get("rects", [])
                    if len(r.get("label", "").split("|")) >= 3
                    and r["label"].split("|")[2] == "figure-frame"]
            if not figs:
                continue
            for f in figs:
                fy0, fx0, fy1, fx1 = f["bounds"]
                for t in gp.get("texts", []):
                    lab = t.get("label", "")
                    if "corner" in lab or "footer" in lab:
                        continue
                    y0, x0, y1, x1 = t["bounds"]
                    if (x0 < fx1 - TOL and fx0 < x1 - TOL
                            and y0 < fy1 - TOL and fy0 < y1 - TOL):
                        overlap.append("%s 第 %d 页 %s 压在图框上（x %.1f–%.1f）"
                                       % (lab.split("|")[1], gp["index"] + 1,
                                          lab.split("|")[2], max(x0, fx0), min(x1, fx1)))
        rows.append(("文字压图", "重叠 %d 处" % len(overlap),
                     "通过" if not overlap else "ERR"))
        errs.extend(overlap[:6])

    # 样式：全部 AAL 命名
    st_names = [s["name"] for s in back.get("styles", [])]
    builtin = ("[无段落样式]", "[基本段落]", "[No paragraph style]", "[Basic Paragraph]")
    bad_st = [n for n in st_names if not n.startswith("AAL/") and n not in builtin]
    rows.append(("样式命名", "AAL 样式 %d 个；非 AAL %d 个"
                 % (len([n for n in st_names if n.startswith("AAL/")]), len(bad_st)),
                 "通过" if not bad_st else "ERR"))
    if bad_st:
        errs.append("出现非 AAL 样式：%s" % bad_st)

    # 目录页码与正文实际页序一致
    want_toc = [it["text"] for it in want_pages[0]["items"] if it["role"] == "toc_page_no"]
    got_toc = []
    for t in got_pages[0]["texts"]:
        parts = t["label"].split("|")
        if len(parts) >= 3 and parts[2] == "toc_page_no":
            got_toc.append((int(parts[3]), norm(t["contents"])))
    got_toc = [v for _, v in sorted(got_toc)]
    rows.append(("目录页码", "期望 %s；回读 %s" % (want_toc, got_toc),
                 "通过" if want_toc == got_toc else "ERR"))
    if want_toc != got_toc:
        errs.append("目录页码与正文页序不一致")

    # 章隔页：从出件数据的 page_type 定位，不假定它必在索引 1（旧数据无 page_type 时回退）。
    if any("page_type" in wp for wp in want_pages):
        chapter_idx = [i for i, wp in enumerate(want_pages)
                       if wp.get("page_type") == "chapter_page"]
    else:
        chapter_idx = [1] if len(want_pages) > 1 else []
    ch_page = [got_pages[i] for i in chapter_idx[:1] if i < len(got_pages)]
    ch_ok = False
    want_no = want_name = None
    if ch_page:
        texts = {t["contents"].strip() for t in ch_page[0]["texts"]}
        # 章号与章名取自目录大纲，不写死具体章（M6 换样本后仍可用）
        outline = _parse_outline_titles(outline_md)
        want_no, want_name = outline["chapter_no"], outline["chapter_name"]
        if want_no and want_name:
            ch_ok = (want_no in texts) and any(want_name in x for x in texts)
        else:
            errs.append("大纲未解析出章号/章名，无法校验章隔页")
        if not ch_page[0]["lines"]:
            errs.append("章隔页缺主色线")
    rows.append(("章隔页", "章号 %s＋章名＋线" % (want_no or "?"),
                 "通过" if ch_ok else "ERR"))
    if not ch_ok:
        errs.append("章隔页内容不完整")

    # 正文页数＝页规格里 content 型页数（不写死 8，也不假定只有 1 个章隔页）
    # 正文页判据：文本框数超过章隔页（章隔页固定 2 项：章号＋章名）。
    want_content = sum(1 for p in want_pages if p.get("page_type") == "content")
    content_n = sum(1 for g in got_pages[1:] if len(g["texts"]) > 2)
    rows.append(("正文页", "%d 页（期望 %d）" % (content_n, want_content),
                 "通过" if content_n == want_content else "ERR"))
    if content_n != want_content:
        errs.append("正文页 %d ≠ %d" % (content_n, want_content))

    # PDF
    pdf_ok = False
    if os.path.exists(pdf_path):
        try:
            from pypdf import PdfReader
            r = PdfReader(pdf_path)
            n = len(r.pages)
            w = float(r.pages[0].mediabox.width) * 25.4 / 72
            h = float(r.pages[0].mediabox.height) * 25.4 / 72
            pdf_ok = (n == len(want_pages)) and abs(w - 420) < 1 and abs(h - 297) < 1
            rows.append(("PDF", "%d 页，%.1f×%.1f mm" % (n, w, h),
                         "通过" if pdf_ok else "ERR"))
            if not pdf_ok:
                errs.append("PDF 页数或尺寸不符")
        except Exception as e:
            errs.append("PDF 读取失败：%s" % e)
    else:
        errs.append("缺 PDF")

    lines = ["# 出件回读校验", "",
             "> 页数 %d；文本项比对 %d；ERR %d 条。" % (len(got_pages), total_items, len(errs)),
             "", "| 项 | 值 | 结果 |", "| :-- | :-- | :-- |"]
    for r in rows:
        lines.append("| %s | %s | %s |" % r)
    if errs:
        lines += ["", "## ERR"] + ["- " + e for e in errs]
    open(report, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("ERR:", len(errs))
    for r in rows:
        print("  %-10s %-42s %s" % r)
    for e in errs[:20]:
        print("  ! " + e)
    return 0 if not errs else 1


if __name__ == "__main__":
    sys.exit(main())
