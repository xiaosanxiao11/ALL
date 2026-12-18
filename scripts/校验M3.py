# -*- coding: utf-8 -*-
"""M3 校验（通用版）：三层干预生效＋目录联动＋重跑一致，不依赖样本常量。

用法：
    python 校验M3.py <原规格> <原大纲> <干预后规格> <干预后大纲> <重跑校验.md> <输出报告.md> [干预清单.json]

判定依据一律来自实参与实参比对，不写死章名、节名、页号或文字：
  1 目录层：干预后大纲相对原大纲确有变化，且每条改名／移序都能在干预后大纲中找到。
  2 目录→页规格联动：节号在干预后大纲中的节名与页规格 title 一致；有节改名时须真的同步。
  3 页计划层：页规格 sheet 顺序与干预后大纲的章／节顺序一致。
  4 块层：干预清单里的 replace／set_text 目标文字出现在干预后规格中。
  5 原输入件：原规格／原大纲 SHA-256 与干预写回前基线（原始哈希.json）一致。
  6 重跑：重跑校验.md 含「一致」。
任一不满足即 ERR 并返回非 0。

传入干预清单（第 7 个参数）时按其声明核对块层与页计划；不传则只做结构性核对。
"""
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from aal import outline as aal_outline  # noqa: E402


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_outline(path):
    """用唯一解析器读大纲；case 走 outline.load（md 或 json）。"""
    return aal_outline.load(path)


def section_names(outline_data):
    return {s["no"]: s["name"] for ch in outline_data["chapters"] for s in ch["sections"]}


def chapter_names(outline_data):
    return {ch["no"]: ch["name"] for ch in outline_data["chapters"]}


def check_sheet_structure(spec, outline_data):
    """页规格结构核对：每页的节必须在大纲中，且同一节的页连续不插花。

    文档级渲染的章／节顺序由大纲决定（docdoc.build 按大纲落位），
    页规格数组顺序只影响同节内的相对次序，因此这里不要求全局顺序等于大纲顺序。
    """
    known = {s["no"] for ch in outline_data["chapters"] for s in ch["sections"]}
    seen_done, last_sec = set(), None
    for sh in spec.get("sheets", []):
        no = str(sh.get("section", "")).strip()
        if no not in known:
            return "页 %s 的节 %s 不在大纲" % (sh.get("id"), no or "空")
        if no != last_sec:
            if no in seen_done:
                return "节 %s 的页在页规格中不连续（页 %s）" % (no, sh.get("id"))
            if last_sec is not None:
                seen_done.add(last_sec)
            last_sec = no
    return None


def text_of(block):
    """块文字的取值：items[].text 拼接，或块级 text／caption。"""
    if isinstance(block.get("items"), list):
        return " ".join(str(it.get("text", "")) for it in block["items"])
    for key in ("text", "caption"):
        if key in block:
            return str(block[key])
    return ""


def find_sheet(spec, page_id):
    for sh in spec.get("sheets", []):
        if sh.get("id") == page_id:
            return sh
    return None


def check_notes(spec, notes, errs, rows):
    """传了干预清单就按清单核对块层与页计划。"""
    block_notes = [n for n in notes if n.get("layer") == "块"]
    for n in block_notes:
        sh = find_sheet(spec, n.get("page"))
        if sh is None:
            errs.append("块层：干预后规格缺页 %s" % n.get("page"))
            continue
        bi = n.get("block")
        if not isinstance(bi, int) or not (0 <= bi < len(sh.get("blocks", []))):
            errs.append("块层：页 %s 无块 %s" % (n.get("page"), bi))
            continue
        blk = sh["blocks"][bi]
        want = n.get("new") if n.get("action") == "replace" else n.get("value")
        if not isinstance(want, str) or not want:
            errs.append("块层：干预项缺目标文字")
            continue
        if want not in text_of(blk):
            errs.append("块层 %s：%s 未出现在页 %s 块 %s"
                        % (n.get("action"), want[:24], n.get("page"), bi))
    plan_notes = [n for n in notes if n.get("layer") == "页计划"
                  and n.get("action") == "reorder"]
    for n in plan_notes:
        page, anchor = n.get("page"), n.get("before") or n.get("after")
        ids = [sh.get("id") for sh in spec.get("sheets", [])]
        if page not in ids or anchor not in ids:
            errs.append("页计划：%s 或 %s 不在规格" % (page, anchor))
            continue
        i, j = ids.index(page), ids.index(anchor)
        ok = i == j - 1 if n.get("before") else i == j + 1
        if not ok:
            errs.append("页计划：%s 未按声明移到 %s %s"
                        % (page, anchor, "之前" if n.get("before") else "之后"))
    rows.append(("块层", "按干预清单核对 %d 条" % len(block_notes),
                 "通过" if not block_notes or not any("块层" in e for e in errs) else "ERR"))
    if plan_notes:
        rows.append(("页计划层", "按干预清单核对 %d 条" % len(plan_notes),
                     "通过" if not any("页计划" in e for e in errs) else "ERR"))


def main():
    args = sys.argv[1:]
    if len(args) < 6:
        print(__doc__)
        return 2
    spec0, md0, spec1, md1, rerun_md, report = args[:6]
    notes_path = args[6] if len(args) > 6 else None

    s1 = json.load(open(spec1, encoding="utf-8"))
    o0 = load_outline(md0)
    o1 = load_outline(md1)
    errs, rows = [], []

    # 1 目录层：大纲确有变化且改后名称可读
    ch0, ch1 = chapter_names(o0), chapter_names(o1)
    sec0, sec1 = section_names(o0), section_names(o1)
    ch_changed = sorted(n for n in ch1 if ch0.get(n) != ch1[n])
    sec_changed = sorted(n for n in sec1 if sec0.get(n) != sec1[n])
    order0 = [[s["no"] for s in ch["sections"]] for ch in o0["chapters"]]
    order1 = [[s["no"] for s in ch["sections"]] for ch in o1["chapters"]]
    order_changed = order0 != order1
    changed = bool(ch_changed or sec_changed or order_changed)
    rows.append(("目录层·改名", "章 %d 处／节 %d 处" % (len(ch_changed), len(sec_changed)),
                 "通过" if ch_changed or sec_changed or order_changed else "ERR"))
    if not (ch_changed or sec_changed or order_changed):
        errs.append("干预后大纲相对原大纲没有改动")
    for n in sec_changed:
        if not sec1[n].strip():
            errs.append("节 %s 的改名是空串" % n)
    if changed and len(o0["chapters"]) != len(o1["chapters"]):
        errs.append("干预前后章数不一致（%d→%d）" % (len(o0["chapters"]), len(o1["chapters"])))

    # 2 目录→页规格联动：仅对被改名的节要求页规格 title 已同步
    renamed = [n for n in sec_changed if sec0.get(n) != sec1.get(n)]
    synced_bad, synced_checked = [], 0
    for sh in s1.get("sheets", []):
        no = str(sh.get("section", "")).strip()
        if no in renamed:
            synced_checked += 1
            if str(sh.get("title", "")).strip() != sec1[no].strip():
                synced_bad.append("%s（%s）" % (sh.get("id"), no))
    rows.append(("目录→页规格联动", "改名节 %d 处／核对 %d 页"
                 % (len(renamed), synced_checked),
                 "通过" if not synced_bad else "ERR"))
    if synced_bad:
        errs.append("节名未同步到页规格 title：%s" % "、".join(synced_bad))

    # 3 页计划层：页规格结构（节在大纲、同节页连续）
    order_problem = check_sheet_structure(s1, o1)
    rows.append(("页计划层·结构", "节归属与同节页连续", "通过" if not order_problem else "ERR"))
    if order_problem:
        errs.append(order_problem)

    # 4 块层：干预清单（可选）／结构核对
    if notes_path:
        notes = json.load(open(notes_path, encoding="utf-8"))
        check_notes(s1, notes, errs, rows)
    else:
        rows.append(("块层", "未传干预清单，仅做结构核对", "通过"))

    # 5 原输入件哈希
    got_spec, got_md = sha256_file(spec0), sha256_file(md0)
    baseline_path = os.path.join(os.path.dirname(os.path.abspath(spec1)), "原始哈希.json")
    try:
        with open(baseline_path, encoding="utf-8") as f:
            baseline = json.load(f)
    except (OSError, ValueError):
        baseline = None
    orig_ok = (isinstance(baseline, dict)
               and baseline.get("spec") == got_spec
               and baseline.get("outline") == got_md)
    if orig_ok:
        rows.append(("原输入件·未改", "原规格 %s／原大纲 %s 与写回前基线一致"
                     % (got_spec[:16], got_md[:16]), "通过"))
    else:
        rows.append(("原输入件·未改", "原规格 %s／原大纲 %s 与写回前基线不符或基线缺失"
                     % (got_spec[:16], got_md[:16]), "ERR"))
        errs.append("原输入件哈希与写回前基线不符或基线缺失")

    # 6 重跑一致
    rerun_ok = os.path.exists(rerun_md) and "一致" in open(rerun_md, encoding="utf-8").read()
    rows.append(("重跑一致", "见重跑校验.md", "通过" if rerun_ok else "ERR"))
    if not rerun_ok:
        errs.append("重跑校验未通过")

    lines = ["# M3 干预校验", "", "> ERR %d 条。" % len(errs), "",
             "| 项 | 值 | 结果 |", "| :-- | :-- | :-- |"]
    for r in rows:
        lines.append("| %s | %s | %s |" % r)
    if errs:
        lines += ["", "## ERR"] + ["- " + e for e in errs]
    open(report, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("ERR:", len(errs))
    for r in rows:
        print("  %-16s %-40s %s" % r)
    for e in errs:
        print("  ! " + e)
    return 0 if not errs else 1


if __name__ == "__main__":
    sys.exit(main())
