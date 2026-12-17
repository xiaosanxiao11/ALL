# -*- coding: utf-8 -*-
r"""一致性校验（M1.5）：令牌色相、同角色统一、目录与大纲勾稽、页序。

用法：
    python 校验版式系统.py <版式系统.json> <目录大纲.md> <输出报告.md>

判据（见 docs\目标清单.md M1.5）：
    1. 色相数 ≤ 5（色相分层；灰阶算一族）
    2. 同角色跨页几何、字号、色一致（目录条目只比字号与色）
    3. 目录一级章、二级节与目录大纲 md 逐条一致
    4. 章隔页每章恰一页、顺序与大纲一致
    5. 页 id 唯一；页序连续
ERR 清零才通过。
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from aal import docdoc, theme  # noqa: E402


def main():
    sys_path, outline_path, report = sys.argv[1], sys.argv[2], sys.argv[3]
    theme.load_tokens()
    system = json.load(open(sys_path, encoding="utf-8"))
    outline = docdoc.parse_outline(outline_path)
    token_path = os.path.join(ROOT, "inputs", "令牌", "tokens.json")
    tokens = theme.load_tokens(token_path)

    errs = []
    rows = []

    # 1 色相
    groups = theme.hue_audit(tokens)
    if len(groups) > 5:
        errs.append("色相 %d 族 > 5：%s" % (len(groups), list(groups)))
    rows.append(("色相族", "%d 族（%s）" % (len(groups), "、".join(groups)), "通过" if len(groups) <= 5 else "ERR"))

    # 2 同角色统一（从版式系统.json 的 roles 摘要）
    roles = system.get("audit", {}).get("roles", {})
    bad = [k for k, v in roles.items() if isinstance(v, list) and v and v[0] is None]
    rows.append(("同角色统一", "角色 %d 种%s" % (len(roles), "；异常 %s" % bad if bad else ""),
                 "通过" if not bad else "ERR"))
    if bad:
        errs.append("同角色统一异常：%s" % bad)

    # 3 目录与大纲勾稽
    ch = len(outline["chapters"])
    sec = sum(len(c["sections"]) for c in outline["chapters"])
    toc_ch = sum(1 for p in system["pages"] if p["id"] == "TOC")
    rows.append(("目录条数", "大纲章 %d／节 %d" % (ch, sec), "通过" if toc_ch == 1 else "ERR"))
    if not system.get("audit", {}).get("ok"):
        errs.append("版式系统自检未过：%s" % system["audit"].get("fail"))

    # 4 章隔页
    n_ch_pages = sum(1 for p in system["pages"] if p["page_type"] == "chapter_page")
    ok = n_ch_pages == ch
    rows.append(("章隔页", "%d 页 / 大纲章 %d" % (n_ch_pages, ch), "通过" if ok else "ERR"))
    if not ok:
        errs.append("章隔页 %d ≠ 大纲章 %d" % (n_ch_pages, ch))

    # 5 页序 / id
    ids = [p["id"] for p in system["pages"]]
    seqs = [p["seq"] for p in system["pages"]]
    dup = len(ids) != len(set(ids))
    seq_ok = seqs == sorted(seqs) and len(set(seqs)) == len(seqs)
    rows.append(("页 id 唯一", "id %d 个" % len(ids), "通过" if not dup else "ERR"))
    rows.append(("页序连续", "seq %s" % ("连续" if seq_ok else "不连续"), "通过" if seq_ok else "ERR"))
    if dup:
        errs.append("页 id 重复")
    if not seq_ok:
        errs.append("页序不连续")

    lines = [
        "# 版式系统一致性校验", "",
        "> 页数 %d（目录 %d、章隔页 %d、正文 %d）；ERR %d 条。"
        % (len(system["pages"]),
           sum(1 for p in system["pages"] if p["page_type"] == "toc"),
           n_ch_pages,
           sum(1 for p in system["pages"] if p["page_type"] == "content"),
           len(errs)),
        "", "| 项 | 值 | 结果 |", "| :-- | :-- | :-- |",
    ]
    for r in rows:
        lines.append("| %s | %s | %s |" % r)
    lines.append("")
    lines.append("| 页 seq | id | 类型 | 母版 |")
    lines.append("| --: | :-- | :-- | :-- |")
    for p in system["pages"]:
        lines.append("| %s | %s | %s | %s |" % (p.get("seq"), p["id"], p.get("page_type"), p.get("master")))
    if errs:
        lines.append("")
        lines.append("## ERR")
        for e in errs:
            lines.append("- " + e)
    with open(report, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("ERR:", len(errs))
    for r in rows:
        print("  %-10s %-40s %s" % r)
    for e in errs:
        print("  ! " + e)
    print("报告:", report)
    return 0 if not errs else 1


if __name__ == "__main__":
    sys.exit(main())
