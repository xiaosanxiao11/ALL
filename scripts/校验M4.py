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
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from aal import outline  # noqa: E402

TOL = 0.2
# 置图有效分辨率下限：低于此值在 420 mm 页面上会明显发虚（推断值，可按项目调整）。
MIN_PPI = 150


def norm(s):
    return (s or "").replace("\r", "\n").replace("\u2028", "\n").strip()


def _parse_outline_titles(path):
    """从大纲（md 或结构化 json）取首章章号与章名，避免写死。

    大纲格式（outputs\\M4验收\\目录大纲-第1章.md）：
        ## 一级目录
        1　总体认识与建设定位
    """
    try:
        data = outline.load(path)
    except (OSError, ValueError):
        return {"chapter_no": None, "chapter_name": None}
    chapters = data.get("chapters", [])
    if not chapters:
        return {"chapter_no": None, "chapter_name": None}
    ch = chapters[0]
    return {"chapter_no": "%02d" % int(ch["no"]), "chapter_name": ch["name"]}


def expected_link_count(pages):
    """期望链接数＝声明了可置入图片（src 非空）的图框数。"""
    return sum(1 for p in pages for r in p.get("rects", [])
               if r.get("kind") == "figure-frame" and r.get("src"))


def check_masters(want, got):
    """母版核对：定义是否落地、每页是否应用了应属母版、母版项数是否够。"""
    errs, rows = [], []
    want_masters = want.get("masters") or {}
    got_masters = got.get("masters") or {}
    if not want_masters:
        return errs, rows
    # InDesign 2019 的 masterSpread.name 只读：新建母版会拿到「B-主页」这类自动名，
    # 因此按回读给出的映射把期望名解析成实际名。
    name_map = got.get("masterNameMap") or {}
    actual = {n: name_map.get(n, n) for n in want_masters}
    missing = [n for n in want_masters if actual[n] not in got_masters]
    rows.append(("母版定义", "期望 %d 个；回读 %d 个%s"
                 % (len(want_masters), len(got_masters),
                    "" if not missing else "；缺 %s" % "、".join(missing)),
                 "通过" if not missing else "ERR"))
    for n in missing:
        errs.append("母版未建立：%s" % n)

    for name, wm in want_masters.items():
        gm = got_masters.get(actual[name])
        if not gm:
            continue
        want_n = len(wm.get("items") or [])
        got_n = gm.get("itemCount")
        if got_n is None:
            continue
        if got_n < want_n:
            errs.append("母版 %s 项数不足：%s < %d" % (name, got_n, want_n))

    got_pages = {p.get("index"): p for p in got.get("pages", [])}
    bad_apply, checked = [], 0
    for i, wp in enumerate(want.get("pages", [])):
        want_master = wp.get("master")
        # 只核对本次声明要建母版的页；目录页／章隔页暂不建母版。
        if not want_master or want_master not in want_masters:
            continue
        gp = got_pages.get(i)
        if gp is None:
            continue
        checked += 1
        applied = gp.get("appliedMaster")
        if applied != actual[want_master]:
            bad_apply.append("%s 应用母版 %r，应为 %r" % (wp.get("id"), applied, want_master))
            continue
        want_over = len(wp.get("master_overrides") or [])
        if want_over:
            n = gp.get("masterPageItems")
            # 只核对「该覆盖的都覆盖了」：页脚留在母版上供自动页码，
            # 因此剩余项数应为「母版项数 − 覆盖项数」，而不是 0。
            m_items = (want_masters.get(want_master) or {}).get("items") or []
            expect_left = len(m_items) - want_over
            if n is not None and expect_left >= 0 and n > expect_left:
                bad_apply.append("%s 母版覆盖不足：剩 %s 项，应剩 %d 项"
                                 % (wp.get("id"), n, expect_left))
    if checked:
        rows.append(("母版应用", "核对 %d 页%s"
                     % (checked, "" if not bad_apply else "；不符 %d" % len(bad_apply)),
                     "通过" if not bad_apply else "ERR"))
        errs.extend(bad_apply)
    return errs, rows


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
        # 母版覆盖出来的角标会作为页面文本框出现在回读里，计数时扣除，
        # 否则正文页会恒定多出「角标项数」个。
        over_n = len(wp.get("master_overrides") or [])
        got_n = len(gp["texts"]) - over_n
        if got_n != len(wp["items"]):
            errs.append("%s 文本项数 %d ≠ 期望 %d（已扣母版覆盖 %d）"
                        % (wp["id"], got_n, len(wp["items"]), over_n))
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
    # 链接数判据由数据决定：每个声明了 src 的图框应有 1 个链接，未声明的应为 0。
    links = back.get("linkCount", None)
    want_links = expected_link_count(want_pages)
    rows.append(("链接", "linkCount=%s（期望 %d）" % (links, want_links),
                 "通过" if links == want_links else "ERR"))
    if links != want_links:
        errs.append("链接数不符：%s ≠ %d" % (links, want_links))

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

        # 置图核对：声明了 src 的图框回读必须有 1 张图且有效 PPI 不低于下限；
        # 未声明 src 的图框不得凭空出现图片。
        img_bad, img_checked = [], 0
        for pid, _ri, wr in want_figs:
            cands = got_fig.get(pid, [])
            hit = None
            for c in cands:
                b = c["bounds"]
                if all(abs(b[i] - wr["box"][i]) <= TOL for i in range(4)):
                    hit = c
                    break
            if hit is None:
                continue
            img_checked += 1
            n = hit.get("images", 0)
            if wr.get("src"):
                if n != 1:
                    img_bad.append("%s 图框应置 1 张图，回读 %s" % (pid, n))
                    continue
                ppi = hit.get("ppi") or [0, 0]
                low = min([v for v in ppi if v] or [0])
                if low and low < MIN_PPI:
                    img_bad.append("%s 置图有效 PPI %.0f 低于 %d" % (pid, low, MIN_PPI))
            elif n:
                img_bad.append("%s 未声明 src 却置入 %s 张图" % (pid, n))
        rows.append(("置图", "核对 %d 个图框%s"
                     % (img_checked, "" if not img_bad else "；不符 %d" % len(img_bad)),
                     "通过" if not img_bad else "ERR"))
        errs.extend(img_bad)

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

    # 母版：角标与页脚须由母版承载，且每页应用了应属母版
    m_errs, m_rows = check_masters(data, back)
    rows.extend(m_rows)
    errs.extend(m_errs)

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
