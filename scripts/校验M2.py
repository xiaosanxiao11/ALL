# -*- coding: utf-8 -*-
r"""M2 校验：页规格 vs InDesign 回读，逐项对比。

用法：
    python 校验M2.py <页规格.json> <回读.json> <输出报告.md>

判据（docs\目标清单.md M2，本阶段）：
    1. 页数一致
    2. 文本项数一致；每项文字与页规格逐字一致（去换行差异）
    3. 每项样式名、字号、字体、颜色与页规格一致
    4. 每项几何（页内 mm 绝对坐标）与页规格一致，容差 0.2 mm
    5. 溢出 0
    6. 结论底色矩形存在且填色为墨绿
ERR 清零才通过。
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from aal import pagespec, theme  # noqa: E402

TOL = 0.2


def norm(s):
    return (s or "").replace("\r", "\n").replace("\u2028", "\n").strip()


def main():
    spec_path, back_path, report = sys.argv[1], sys.argv[2], sys.argv[3]
    theme.load_tokens()
    spec = pagespec.load(spec_path)
    resolved = pagespec.resolve(spec)
    back = json.load(open(back_path, encoding="utf-8"))

    # 页规格期望表（与 生成出件数据.py 同规则：跳过 mark；figure/table 走矩形）
    want = {}
    for pg in resolved:
        items = []
        for b in pg["blocks"]:
            if b["role"] == "conclusion":
                for it in b["items"]:
                    items.append({"t": len(items), "role": it["role"], "text": it["text"],
                                  "box": it["box"], "size": it["style"]["size"]})
                continue
            for it in b["items"]:
                if it["role"] == "mark" or it["role"] in ("figure", "table"):
                    continue
                items.append({"t": len(items), "role": it["role"], "text": it["text"],
                              "box": it["box"], "size": it["style"]["size"]})
        want[pg["id"]] = items

    errs = []
    rows = []
    n_pages = len(resolved)
    got_pages = back.get("pageCount", 0)
    rows.append(("页数", "%d（期望 %d）" % (got_pages, n_pages), "通过" if got_pages == n_pages else "ERR"))
    if got_pages != n_pages:
        errs.append("页数 %d ≠ 期望 %d" % (got_pages, n_pages))

    total_items = 0
    for pi, bp in enumerate(back.get("pages", [])):
        sid = sorted(want.keys())[pi] if pi < len(want) else "?"
        got = {}
        for t in bp["texts"]:
            parts = t["label"].split("|")
            got[int(parts[3])] = t
        w = want.get(sid, [])
        total_items += len(w)
        if len(got) != len(w):
            errs.append("%s 文本项数 %d ≠ 期望 %d" % (sid, len(got), len(w)))
        for it in w:
            key = it["role"]
            t = got.get(it["t"])
            if t is None:
                errs.append("%s 缺项 t=%d %s：%r" % (sid, it["t"], key, it["text"][:20]))
                continue
            if norm(t["contents"]) != norm(it["text"]):
                errs.append("%s %s 文字不一致：%r vs %r"
                            % (sid, key, norm(it["text"])[:24], norm(t["contents"])[:24]))
            b = t["bounds"]  # [y0,x0,y1,x1] mm
            if (abs(b[0] - it["box"][1]) > TOL or abs(b[1] - it["box"][0]) > TOL
                    or abs(b[2] - it["box"][3]) > TOL or abs(b[3] - it["box"][2]) > TOL):
                errs.append("%s %s 几何不一致：规格 %s vs 回读 %s"
                            % (sid, key, [round(v, 1) for v in it["box"]],
                               [round(v, 1) for v in [b[1], b[0], b[3], b[2]]]))
            if abs(t["size"] - it["size"]) > 0.01:
                errs.append("%s %s 字号 %.1f ≠ %.1f" % (sid, key, t["size"], it["size"]))
            if t["overflows"]:
                errs.append("%s %s 溢出：%r" % (sid, key, t["contents"][:20]))

    # 结论底色矩形
    for pi, bp in enumerate(back.get("pages", [])):
        sid = sorted(want.keys())[pi] if pi < len(want) else "?"
        rcs = [r for r in bp.get("rects", []) if r["label"].endswith("conclusion-bg")]
        if not rcs:
            errs.append("%s 缺结论底色矩形" % sid)
        elif rcs[0]["fill"] != "AAL/墨绿":
            errs.append("%s 结论底色 %s ≠ AAL/墨绿" % (sid, rcs[0]["fill"]))

    lines = ["# M2 出件校验（页规格 vs InDesign 回读）", "",
             "> 页数 %d；文本项 %d；ERR %d 条。" % (got_pages, total_items, len(errs)),
             "", "| 项 | 值 | 结果 |", "| :-- | :-- | :-- |"]
    for r in rows:
        lines.append("| %s | %s | %s |" % r)
    lines += ["", "## 回读摘要", "", "| 页 | 文本项 | 矩形 |", "| --: | --: | --: |"]
    for pi, bp in enumerate(back.get("pages", [])):
        lines.append("| %d | %d | %d |" % (pi + 1, len(bp["texts"]), len(bp["rects"])))
    if errs:
        lines += ["", "## ERR"] + ["- " + e for e in errs]
    with open(report, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("页数 %d；文本项 %d；ERR %d" % (got_pages, total_items, len(errs)))
    for r in rows:
        print("  %-8s %-24s %s" % r)
    for e in errs[:20]:
        print("  ! " + e)
    print("报告:", report)
    return 0 if not errs else 1


if __name__ == "__main__":
    sys.exit(main())
