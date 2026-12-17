# -*- coding: utf-8 -*-
r"""拉取／更新 learn-harness-engineering 讲义本地快照。

用法（在 D:\ZHULEIYANG\AAL 下执行）：
    python scripts\更新讲义.py              只检查上游 main 最新提交，不下载
    python scripts\更新讲义.py --apply      上游有更新时整体替换快照
    python scripts\更新讲义.py --force      不看本地记录，直接拉取
    python scripts\更新讲义.py --target <目录>   指定快照目录（测试用）

默认快照目录：references\外部讲义
元数据文件：  references\_外部讲义快照.json
更新范围：docs\（含全部语言）、README.md、LICENSE；快照内不保留手改。
"""
import argparse
import io
import json
import os
import re
import shutil
import sys
import tarfile
import urllib.request
from datetime import datetime, timezone
from hashlib import sha256

sys.stdout.reconfigure(encoding="utf-8")

REPO = "walkinglabs/learn-harness-engineering"
BRANCH = "main"
ATOM_URL = f"https://github.com/{REPO}/commits/{BRANCH}.atom"
TARBALL_URL = f"https://codeload.github.com/{REPO}/tar.gz/refs/heads/{BRANCH}"
KEEP = ("docs", "README.md", "LICENSE")
HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)
SNAPSHOT = os.path.join(BASE, "references", "外部讲义")
META = os.path.join(BASE, "references", "_外部讲义快照.json")


def http_get(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": "dsh-lhe-updater"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def upstream_commit():
    """从提交 Atom 读 main 最新提交 sha 与时间。"""
    text = http_get(ATOM_URL).decode("utf-8", "replace")
    m = re.search(r"Commit/([0-9a-f]{40})", text)
    if not m:
        raise SystemExit("未能从 Atom 解析提交 sha；上游页面结构可能变了")
    t = re.search(r"<updated>([^<]+)</updated>", text)
    return m.group(1), (t.group(1) if t else "")


def read_meta():
    if not os.path.isfile(META):
        return {}
    try:
        return json.loads(open(META, encoding="utf-8").read())
    except Exception:
        return {}


def write_meta(commit, date, digest, size):
    data = {
        "repo": REPO,
        "branch": BRANCH,
        "snapshot_commit": commit,
        "commit_date": date,
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "snapshot_path": "references\\外部讲义",
        "kept": list(KEEP),
        "tarball_sha256": digest,
        "tarball_bytes": size,
    }
    with open(META, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def fetch_and_replace(target):
    print("下载 tarball ……")
    blob = http_get(TARBALL_URL, timeout=300)
    digest = sha256(blob).hexdigest()
    print(f"已下载 {len(blob)} 字节，sha256 {digest}")

    parent = os.path.dirname(os.path.abspath(target))
    os.makedirs(parent, exist_ok=True)
    # tempfile.mkdtemp() 在本机工作区建出的目录不可读（WinError 5），
    # 改用 os.mkdir：同样唯一、但权限可由本进程正常访问。
    work = os.path.join(parent, "_lhe_update_%d" % os.getpid())
    os.mkdir(work, 0o777)
    try:
        with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tf:
            tf.extractall(work, filter="data")
        roots = [d for d in os.listdir(work) if os.path.isdir(os.path.join(work, d))]
        if len(roots) != 1:
            raise SystemExit(f"tarball 顶层目录不唯一：{roots}")
        root = os.path.join(work, roots[0])
        staged = os.path.join(work, "_snapshot")
        os.makedirs(staged)
        for name in KEEP:
            src = os.path.join(root, name)
            if not os.path.exists(src):
                raise SystemExit(f"tarball 缺少 {name}")
            dst = os.path.join(staged, name)
            if os.path.isdir(src):
                shutil.copytree(src, dst)
            else:
                shutil.copy2(src, dst)

        old = target + "._old"
        if os.path.isdir(old):
            shutil.rmtree(old)
        if os.path.isdir(target):
            os.replace(target, old)
        os.replace(staged, target)
        if os.path.isdir(old):
            shutil.rmtree(old)
        print(f"快照已替换：{target}")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return digest, len(blob)


def count_files(target):
    n = 0
    for _, _, files in os.walk(target):
        n += len(files)
    return n


def main():
    ap = argparse.ArgumentParser(description="检查或更新 learn-harness-engineering 讲义快照")
    ap.add_argument("--apply", action="store_true", help="上游有更新时替换快照")
    ap.add_argument("--force", action="store_true", help="不看本地记录，直接替换")
    ap.add_argument("--target", default=SNAPSHOT, help="快照目录（默认 ../references/外部讲义）")
    args = ap.parse_args()

    target = os.path.abspath(args.target)
    commit, date = upstream_commit()
    meta = read_meta()
    local = meta.get("snapshot_commit", "")
    print(f"上游 {REPO}@{BRANCH}：{commit}  {date}")
    print(f"本地快照：{local or '无记录'}  {target}")

    if not args.force and local == commit and os.path.isdir(target) and "docs" in os.listdir(target):
        print("已是最新，无需更新。")
        return 0

    if not (args.apply or args.force):
        print("有更新；加 --apply 拉取（会整体替换快照）。")
        return 2

    digest, size = fetch_and_replace(target)
    write_meta(commit, date, digest, size)
    print(f"文件数：{count_files(target)}；元数据：{META}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
