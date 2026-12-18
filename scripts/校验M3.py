# -*- coding: utf-8 -*-
"""M3 校验（合并版）：三层干预生效＋联动＋重跑一致。

用法：
    python 校验M3.py <原规格> <原大纲> <干预后规格> <干预后大纲> <重跑校验.md> <输出报告.md>

    原输入哈希的期望值取干预后规格同目录的 原始哈希.json（由 干预写回.py 在写回前生成）。
    期望值缺失或任一原输入哈希不符即判 ERR，不再把「原输入件·未改」写死为通过。
"""
import hashlib
import json
import os
import sys


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    spec0, md0, spec1, md1, rerun_md, report = sys.argv[1:7]
    s1 = json.load(open(spec1, encoding="utf-8"))
    m0 = open(md0, encoding="utf-8").read()
    m1 = open(md1, encoding="utf-8").read()
    errs, rows = [], []

    ch_ok = ("1\u3000总体认识与定位" in m1) and ("1\u3000总体认识与建设定位" in m0)
    sec_ok = "1.2\u3000行业趋势与格局" in m1
    rows.append(("目录层·改名", "第1章、1.2 节已改", "通过" if ch_ok and sec_ok else "ERR"))
    if not (ch_ok and sec_ok):
        errs.append("目录层章名/节名改动未生效")

    a01 = [x for x in s1["sheets"] if x["id"] == "A-01"][0]
    synced = a01.get("title") == "行业趋势与格局"
    rows.append(("目录→页规格联动", "A-01 标题=%s" % a01.get("title"),
                 "通过" if synced else "ERR"))
    if not synced:
        errs.append("节改名未同步到页规格 title")

    order = [x["id"] for x in s1["sheets"]]
    rows.append(("页计划层·移序", "→".join(order),
                 "通过" if order == ["A-02", "A-01"] else "ERR"))
    if order != ["A-02", "A-01"]:
        errs.append("页序未生效")

    b01 = [sh for sh in s1["sheets"] if sh["id"] == "A-01"][0]["blocks"][2]["items"][1]["text"]
    blk02 = [sh for sh in s1["sheets"] if sh["id"] == "A-02"][0]["blocks"][4]
    b02 = blk02["items"][0]["text"] if "items" in blk02 else blk02.get("text", "")
    rows.append(("块层·replace", "352 家 → 重点培育平台 352 家",
                 "通过" if "重点培育平台 352 家" in b01 else "ERR"))
    rows.append(("块层·set_text", "结论条改写",
                 "通过" if "可进入下一阶段" in b02 else "ERR"))
    if "重点培育平台 352 家" not in b01:
        errs.append("块层 replace 未生效")
    if "可进入下一阶段" not in b02:
        errs.append("块层 set_text 未生效")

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

    rerun_ok = os.path.exists(rerun_md) and "一致" in open(rerun_md, encoding="utf-8").read()
    rows.append(("重跑一致", "见 重跑校验.md", "通过" if rerun_ok else "ERR"))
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
