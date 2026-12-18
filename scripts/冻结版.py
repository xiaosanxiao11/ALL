# -*- coding: utf-8 -*-
"""冻结版检测：记录交付件 SHA-256，事后核对是否被改动、替换或缺失。

用法：
    python 冻结版.py freeze <交付目录> <冻结清单.json> [--note 说明]
    python 冻结版.py verify <交付目录> <冻结清单.json> <输出报告.md> [--json 结果.json]

判定：
  改动／替换  哈希与清单不符 → ERR。
  缺失        清单有、目录无 → ERR。
  新增        目录有、清单无 → 警告（不算错，允许补件后再冻结）。
  清单缺失    读不到冻结清单 → ERR。

退出码：0 无 ERR；1 有 ERR；2 参数不足。
"""
import hashlib
import json
import os
import sys

SKIP_NAMES = {"冻结清单.json", ".DS_Store", "Thumbs.db"}


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def scan_dir(root):
    """按相对路径排序返回目录下的普通文件（跳过冻结清单自身）。"""
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            if name in SKIP_NAMES:
                continue
            full = os.path.join(dirpath, name)
            if not os.path.isfile(full):
                continue
            rel = os.path.relpath(full, root).replace("\\", "/")
            out.append((rel, full))
    return out


def do_freeze(src, manifest_path, note):
    if not os.path.isdir(src):
        raise SystemExit("交付目录不存在：%s" % src)
    if os.path.exists(manifest_path):
        raise SystemExit("冻结清单已存在，拒绝覆盖：%s" % manifest_path)
    files = []
    for rel, full in scan_dir(src):
        files.append({"path": rel, "sha256": sha256_file(full),
                      "size": os.path.getsize(full)})
    if not files:
        raise SystemExit("交付目录为空，无法冻结：%s" % src)
    data = {"schema_version": 1, "source": os.path.abspath(src),
            "note": note or "", "file_count": len(files), "files": files}
    os.makedirs(os.path.dirname(os.path.abspath(manifest_path)), exist_ok=True)
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("已冻结 %d 个文件 → %s" % (len(files), manifest_path))
    for f in files:
        print("  %s  %s" % (f["sha256"][:16], f["path"]))
    return 0


def write_report(report, rows, errs, warns):
    lines = ["# 冻结版校验", "", "> ERR %d 条；警告 %d 条。" % (len(errs), len(warns)), "",
             "| 项 | 值 | 结果 |", "| :-- | :-- | :-- |"]
    for r in rows:
        lines.append("| %s | %s | %s |" % r)
    if errs:
        lines += ["", "## ERR"] + ["- " + e for e in errs]
    if warns:
        lines += ["", "## 警告"] + ["- " + w for w in warns]
    os.makedirs(os.path.dirname(os.path.abspath(report)), exist_ok=True)
    with open(report, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def do_verify(src, manifest_path, report, json_path=None):
    rows, errs, warns = [], [], []
    if not os.path.isdir(src):
        errs.append("交付目录不存在：%s" % src)
    try:
        with open(manifest_path, encoding="utf-8") as f:
            manifest = json.load(f)
        if manifest.get("schema_version") != 1:
            raise ValueError("schema_version 只支持 1")
        frozen = manifest.get("files") or []
    except (OSError, ValueError) as e:
        errs.append("冻结清单不可读或格式不符：%s（%s）" % (manifest_path, e))
        frozen = []
    if not frozen and not errs:
        errs.append("冻结清单没有文件条目：%s" % manifest_path)

    actual = dict(scan_dir(src)) if os.path.isdir(src) else {}
    changed, missing, extra = [], [], []
    for item in frozen:
        rel = item.get("path")
        if rel not in actual:
            missing.append(rel)
            continue
        got = sha256_file(actual[rel])
        if got != item.get("sha256"):
            changed.append(rel)
    known = {item.get("path") for item in frozen}
    for rel in actual:
        if rel not in known:
            extra.append(rel)

    rows.append(("冻结文件数", str(len(frozen)), "通过"))
    rows.append(("改动／替换", "、".join(changed) if changed else "无",
                 "ERR" if changed else "通过"))
    rows.append(("缺失", "、".join(missing) if missing else "无",
                 "ERR" if missing else "通过"))
    rows.append(("新增未冻结", "、".join(extra) if extra else "无", "通过"))
    for rel in changed:
        errs.append("冻结后被改动：%s" % rel)
    for rel in missing:
        errs.append("冻结文件缺失：%s" % rel)
    for rel in extra:
        warns.append("存在未纳入冻结清单的文件：%s" % rel)

    write_report(report, rows, errs, warns)
    if json_path:
        os.makedirs(os.path.dirname(os.path.abspath(json_path)), exist_ok=True)
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump({"ok": not errs, "changed": changed, "missing": missing,
                       "extra": extra, "errs": errs, "warns": warns},
                      f, ensure_ascii=False, indent=2)
    print("ERR:", len(errs), "警告:", len(warns))
    for r in rows:
        print("  %-12s %-40s %s" % r)
    for e in errs:
        print("  ! " + e)
    for w in warns:
        print("  ~ " + w)
    return 0 if not errs else 1


def main():
    argv = sys.argv[1:]
    if len(argv) < 3:
        print(__doc__)
        return 2
    cmd = argv[0]
    if cmd == "freeze":
        src, manifest_path = argv[1], argv[2]
        note = ""
        if "--note" in argv:
            i = argv.index("--note")
            if i + 1 < len(argv):
                note = argv[i + 1]
        return do_freeze(src, manifest_path, note)
    if cmd == "verify":
        if len(argv) < 4:
            print(__doc__)
            return 2
        src, manifest_path, report = argv[1], argv[2], argv[3]
        json_path = None
        if "--json" in argv:
            i = argv.index("--json")
            if i + 1 < len(argv):
                json_path = argv[i + 1]
        return do_verify(src, manifest_path, report, json_path)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
