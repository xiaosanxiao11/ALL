# -*- coding: utf-8 -*-
"""把页规格的节引用从编号迁移到 section_id（加法式，保留原编号）。

用法：
    python 迁移节引用.py <页规格.json> <目录大纲.json> <输出规格.json>

做法：
  对每个 sheet，按 `section` 编号在大纲里查到该节的稳定 id，写入 `section_id`；
  原 `section` 编号保留（过渡期并存，docdoc 会校验两者一致）。
  已是 `section_id` 且与编号一致的 sheet 视为已迁移，不重复写。
  找不到对应节时显式报错，不静默跳过。

退出码：0 成功；1 有错误；2 参数不足。
"""
import copy
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from aal import docdoc, pagespec, theme  # noqa: E402


def _by_no(outline):
    out = {}
    for ch in outline.get("chapters", []):
        for sec in ch.get("sections", []):
            if sec.get("id"):
                out[str(sec.get("no"))] = sec["id"]
    return out


def migrate(spec, outline):
    """返回 (迁移后的规格副本, 统计)。原 spec 不被修改。"""
    out = copy.deepcopy(spec)
    mapping = _by_no(outline)
    migrated, skipped, missing = 0, 0, []
    for sh in out.get("sheets", []):
        no = str(sh.get("section", "")).strip()
        sid = sh.get("section_id")
        if sid:
            # 已有 id：若与编号不符由 docdoc 判错，这里只统计。
            if no and mapping.get(no) != sid:
                missing.append("%s（section=%s 与 section_id=%s 不匹配）"
                               % (sh.get("id"), no, sid))
                continue
            skipped += 1
            continue
        if not no:
            missing.append("%s（既无 section 也无 section_id）" % sh.get("id"))
            continue
        target = mapping.get(no)
        if not target:
            missing.append("%s（大纲无此节：%s）" % (sh.get("id"), no))
            continue
        sh["section_id"] = target
        migrated += 1
    if missing:
        raise ValueError("以下 sheet 无法迁移：%s" % "；".join(missing))
    return out, {"migrated": migrated, "skipped": skipped,
                 "total": len(out.get("sheets", []))}


def main():
    if len(sys.argv) < 4:
        print(__doc__)
        return 2
    src, outline_path, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
    tk = theme.Tokens.load()
    spec = pagespec.load(src)
    outline = docdoc.parse_outline(outline_path)
    try:
        out, report = migrate(spec, outline)
    except ValueError as e:
        print("ERR:", e)
        return 1
    pagespec.validate(out, tk)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("页数 %d：新迁移 %d，已是 section_id %d"
          % (report["total"], report["migrated"], report["skipped"]))
    for sh in out["sheets"]:
        print("  %s  section=%s  section_id=%s"
              % (sh.get("id"), sh.get("section"), sh.get("section_id")))
    print("输出:", out_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
