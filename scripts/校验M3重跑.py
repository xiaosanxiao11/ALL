# -*- coding: utf-8 -*-
"""M3 重跑校验：同干预清单重跑一次，对比两次结果；并确认「在原输入上重跑」不叠加。

用法：
    python 校验M3重跑.py <原规格> <原大纲> <干预.json> <首次输出目录> <报告.md>

做法：
    在临时目录重跑 干预写回.py 两次（各从原输入开始），对比产出文件内容；
    首次输出目录若已是「原输入＋干预」的结果，应与重跑结果一致。
"""
import hashlib
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def run(spec, md, notes, out):
    py = sys.executable
    r = subprocess.run([py, "-X", "utf8", os.path.join(HERE, "干预写回.py"),
                        spec, md, notes, out], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-500:])
    return r.stdout


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()[:16]


def main():
    spec, md, notes, first_dir, report = sys.argv[1:6]
    t1 = os.path.join(first_dir, "_rerun1")
    t2 = os.path.join(first_dir, "_rerun2")
    run(spec, md, notes, t1)
    run(spec, md, notes, t2)

    pairs = [("spec-干预.json", os.path.join(first_dir, "spec-干预.json")),
             ("目录大纲-干预.md", os.path.join(first_dir, "目录大纲-干预.md"))]
    fails = []
    rows = []
    for name, first in pairs:
        a = sha(os.path.join(t1, name))
        b = sha(os.path.join(t2, name))
        c = sha(first) if os.path.exists(first) else "?"
        ok = a == b == c
        rows.append((name, a, b, c, "一致" if ok else "不一致"))
        if not ok:
            fails.append("%s 重跑不一致" % name)

    lines = ["# M3 重跑校验", "", "> 同一干预清单从原输入重跑两次；并与首次输出比对。", "",
             "| 文件 | 重跑1 | 重跑2 | 首次 | 结果 |",
             "| :-- | :-- | :-- | :-- | :-- |"]
    for r in rows:
        lines.append("| %s | %s | %s | %s | %s |" % r)
    if fails:
        lines += ["", "## ERR"] + ["- " + f for f in fails]
    open(report, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("重跑一致:", not fails)
    for r in rows:
        print("  %-18s rerun1=%s rerun2=%s first=%s %s" % r)
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
