# -*- coding: utf-8 -*-
"""结构化目录命令行编辑：转 JSON、改题、章内移序、章移序；每次成功编辑 revision+1。

用法：
    python 大纲编辑.py convert <大纲.md> <大纲.json>
    python 大纲编辑.py rename-chapter <大纲.json> <chapter_id> <new_name>
    python 大纲编辑.py rename-section <大纲.json> <section_id> <new_name>
    python 大纲编辑.py move-chapter <大纲.json> <chapter_id> <to_index>
    python 大纲编辑.py move-section <大纲.json> <section_id> <to_index>

编辑只接受结构化 JSON 文件；Markdown 先用 convert 转入 JSON。修改原地回写。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from aal import outline  # noqa: E402


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 2
    op = args[0]
    if op == "convert":
        if len(args) != 3:
            print(__doc__)
            return 2
        try:
            data = outline.from_markdown(args[1])
            outline.save(data, args[2])
        except (OSError, ValueError) as e:
            print("失败：%s" % e)
            return 1
        print("已转换：%s → %s；%d 章" % (args[1], args[2], len(data["chapters"])))
        return 0
    if len(args) != 4:
        print(__doc__)
        return 2
    path = args[1]
    if os.path.splitext(path)[1].lower() != ".json":
        print("编辑只接受 .json 结构化大纲；Markdown 请先 convert")
        return 2
    try:
        data = outline.load(path)
        if op == "rename-chapter":
            out = outline.rename_chapter(data, args[2], args[3])
        elif op == "rename-section":
            out = outline.rename_section(data, args[2], args[3])
        elif op == "move-chapter":
            out = outline.move_chapter(data, args[2], int(args[3]))
        elif op == "move-section":
            out = outline.move_section(data, args[2], int(args[3]))
        else:
            print(__doc__)
            return 2
        outline.save(out, path)
    except (OSError, ValueError) as e:
        print("失败：%s" % e)
        return 1
    print("%s 完成；revision=%d" % (op, out["revision"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
