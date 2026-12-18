# -*- coding: utf-8 -*-
"""结构化目录对账：大纲→页规格覆盖／页规格→大纲引用，未排报待排。

用法：
    python 校验大纲.py <大纲.md|大纲.json> <页规格.json> [报告.json]

退出码：0 无非法引用；1 有非法引用；2 参数不足。
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from aal import outline  # noqa: E402


def main():
    if len(sys.argv) < 3:
        print("用法: python 校验大纲.py <大纲.md|大纲.json> <页规格.json> [报告.json]")
        return 2
    data = outline.load(sys.argv[1])
    with open(sys.argv[2], encoding="utf-8") as f:
        spec = json.load(f)
    res = outline.audit(data, spec)
    nsec = sum(len(ch["sections"]) for ch in data["chapters"])
    print("大纲: %d 章 / %d 节；匹配 %d 节；待排 %d 章 / %d 节；错误 %d 条"
          % (len(data["chapters"]), nsec, len(res["matched"]),
             len(res["pending_chapters"]), len(res["pending_sections"]),
             len(res["errors"])))
    for err in res["errors"]:
        print("  ! " + err)
    if len(sys.argv) > 3:
        with open(sys.argv[3], "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
        print("报告:", sys.argv[3])
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
