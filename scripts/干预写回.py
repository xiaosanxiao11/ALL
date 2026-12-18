# -*- coding: utf-8 -*-
"""M3 干预写回：三层干预（目录层／页计划层／块层）→ 改副本 → 差异 → 可重跑。

用法：
    python 干预写回.py <页规格.json> <目录大纲.md> <干预.json> <输出目录>

干预清单 JSON（数组，按层分）：
[
  {"layer":"目录","action":"rename_chapter","chapter":1,"to":"总体认识与定位"},
  {"layer":"目录","action":"rename_section","from":"1.2","to":"行业趋势与格局"},
  {"layer":"目录","action":"move_section","from":"1.2","before":"1.1"},
  {"layer":"页计划","action":"reorder","page":"A-02","before":"A-01"},
  {"layer":"页计划","action":"duplicate","page":"A-01","new_id":"A-01B"},
  {"layer":"页计划","action":"remove","page":"A-02"},
  {"layer":"块","action":"set_text","page":"A-01","block":1,"item":1,"value":"……"},
  {"layer":"块","action":"replace","page":"A-01","block":1,"item":1,"old":"…","new":"…"},
  {"layer":"块","action":"move","page":"A-01","block":2,"col":4,"span":4}
]

约定：
    写回只改副本（不覆盖输入件）；目录层改目录大纲 md 副本，并同步页规格
    （节改名同步 sheets[].title；节移序同步该章节 sheets 顺序）；
    页计划层改 sheets 顺序／增删；块层改块内文字与格位。
    未知层/动作即报错，不静默跳过。
    输出目录另写 原始哈希.json：写回前原规格／原大纲的 SHA-256，供校验M3 比对。
"""
import copy
import hashlib
import json
import os
import re
import sys


class InterventionError(Exception):
    pass


def load_json(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


# ----------------------------------------------------------------- 目录层 ----
def apply_outline(text, item):
    lines = text.split("\n")
    act = item["action"]
    zone = None
    zones = {}
    for i, ln in enumerate(lines):
        s = ln.strip()
        if s.startswith("## "):
            if "一级目录" in s:
                zone = "ch"
            elif "二级目录" in s:
                zone = "sec"
            elif "节名对照" in s:
                zone = "cmp"
            else:
                zone = None
            continue
        if zone:
            zones.setdefault(zone, []).append(i)

    def find_line(zone_name, pattern):
        for i in zones.get(zone_name, []):
            if re.match(pattern, lines[i].strip()):
                return i
        return None

    if act == "rename_chapter":
        i = find_line("ch", r"^%d[\u3000\s]+\S" % item["chapter"])
        if i is None:
            raise InterventionError("目录层：找不到第 %d 章" % item["chapter"])
        lines[i] = "%d\u3000%s" % (item["chapter"], item["to"])
    elif act == "rename_section":
        i = find_line("sec", r"^%s[\u3000\s]+\S" % re.escape(item["from"]))
        if i is None:
            raise InterventionError("目录层：找不到节 %s" % item["from"])
        lines[i] = "%s\u3000%s" % (item["from"], item["to"])
        # 对照表「现节名」同步
        for j in zones.get("cmp", []):
            cells = lines[j].split("|")
            if len(cells) >= 4 and cells[1].strip() == item["from"]:
                cells[2] = " %s " % item["to"]
                lines[j] = "|".join(cells)
    elif act == "move_section":
        i = find_line("sec", r"^%s[\u3000\s]+\S" % re.escape(item["from"]))
        if i is None:
            raise InterventionError("目录层：找不到节 %s" % item["from"])
        target = item.get("before") or item.get("after")
        if not target:
            raise InterventionError("目录层：move_section 需 before 或 after")
        j = find_line("sec", r"^%s[\u3000\s]+\S" % re.escape(target))
        if j is None:
            raise InterventionError("目录层：找不到目标节 %s" % target)
        if i == j:
            return text
        line = lines.pop(i)
        if i < j:
            j -= 1
        lines.insert(j if item.get("before") else j + 1, line)
    else:
        raise InterventionError("目录层：未知动作 %r" % act)
    return "\n".join(lines)


# ----------------------------------------------------------------- 页计划层 ----
def sheet_index(spec, page_id):
    for i, sh in enumerate(spec["sheets"]):
        if sh["id"] == page_id:
            return i
    raise InterventionError("页计划：找不到页 %s" % page_id)


def apply_pageplan(spec, item):
    act = item["action"]
    if act == "reorder":
        i = sheet_index(spec, item["page"])
        sh = spec["sheets"].pop(i)
        if "before" in item:
            j = sheet_index(spec, item["before"])
            spec["sheets"].insert(j, sh)
        elif "after" in item:
            j = sheet_index(spec, item["after"]) + 1
            spec["sheets"].insert(j, sh)
        else:
            raise InterventionError("页计划：reorder 需 before/after")
    elif act == "duplicate":
        i = sheet_index(spec, item["page"])
        new_id = item.get("new_id")
        if not new_id:
            raise InterventionError("页计划：duplicate 需 new_id")
        if any(s["id"] == new_id for s in spec["sheets"]):
            raise InterventionError("页计划：新 id 已存在 %s" % new_id)
        dup = copy.deepcopy(spec["sheets"][i])
        dup["id"] = new_id
        spec["sheets"].insert(i + 1, dup)
    elif act == "remove":
        i = sheet_index(spec, item["page"])
        if len(spec["sheets"]) <= 1:
            raise InterventionError("页计划：不能删到没有页")
        spec["sheets"].pop(i)
    else:
        raise InterventionError("页计划：未知动作 %r" % act)


# ------------------------------------------------------------------- 块层 ----
def find_block(spec, page_id, bi):
    sh = spec["sheets"][sheet_index(spec, page_id)]
    blocks = sh["blocks"]
    if not (0 <= bi < len(blocks)):
        raise InterventionError("块层：页 %s 无块 %d" % (page_id, bi))
    return blocks[bi]


def find_item(block, ii):
    if "items" in block:
        if not (0 <= ii < len(block["items"])):
            raise InterventionError("块层：块无项 %s" % ii)
        return block["items"][ii]
    if ii not in (None, 0):
        raise InterventionError("块层：单文本块不接受 item=%s" % ii)
    return block


def apply_block(spec, item):
    act = item["action"]
    blk = find_block(spec, item["page"], item["block"])
    if act == "set_text":
        it = find_item(blk, item.get("item"))
        it["text"] = item["value"]
    elif act == "replace":
        it = find_item(blk, item.get("item"))
        if item["old"] not in it["text"]:
            raise InterventionError("块层：找不到待替换文字 %r" % item["old"][:30])
        it["text"] = it["text"].replace(item["old"], item["new"], 1)
    elif act == "move":
        for k in ("col", "span", "row", "rows"):
            if k in item:
                blk[k] = item[k]
    else:
        raise InterventionError("块层：未知动作 %r" % act)


# ------------------------------------------------------------- 目录层联动页规格 ----
def sync_spec(spec, outline_changes):
    """目录层改动同步页规格：节改名→sheets[].title；节移序→该章节 sheets 顺序。"""
    for ch in outline_changes["renamed_sections"]:
        no, new = ch["no"], ch["to"]
        for sh in spec["sheets"]:
            if str(sh.get("section", "")) == no:
                sh["title"] = new
    for moved in outline_changes["moved_sections"]:
        chapter = int(moved.split(".")[0])
        order = outline_changes["order"].get(chapter, [])
        idxs = {no: i for i, no in enumerate(order)}
        mine = [sh for sh in spec["sheets"]
                if int(str(sh.get("section", "0")).split(".")[0]) == chapter]
        rest = [sh for sh in spec["sheets"]
                if int(str(sh.get("section", "0")).split(".")[0]) != chapter]
        mine.sort(key=lambda sh: idxs.get(str(sh.get("section")), 10 ** 6))
        spec["sheets"] = rest + mine
        # 保持原表中各章相对位置：按 section 所属章在 spec 中首次出现的顺序
        spec["sheets"].sort(key=lambda sh: _chapter_rank(spec, sh))


def _chapter_rank(spec, sh):
    rank = []
    for s in spec["sheets"]:
        c = int(str(s.get("section", "0")).split(".")[0])
        if c not in rank:
            rank.append(c)
    return rank.index(int(str(sh.get("section", "0")).split(".")[0]))


def outline_summary(text):
    """取目录大纲的章名、节顺序（只读解析，供差异与同步）。"""
    ch, sec = {}, []
    zone = None
    for raw in text.split("\n"):
        s = raw.strip()
        if s.startswith("## "):
            if "一级目录" in s:
                zone = "ch"
            elif "二级目录" in s:
                zone = "sec"
            else:
                zone = None
            continue
        if zone == "ch":
            m = re.match(r"^(\d+)[\u3000\s]+(.+)$", s)
            if m:
                ch[int(m.group(1))] = m.group(2)
        elif zone == "sec":
            m = re.match(r"^(\d+\.\d+)[\u3000\s]+(.+)$", s)
            if m:
                sec.append((m.group(1), m.group(2)))
    order = {}
    for no, _ in sec:
        order.setdefault(int(no.split(".")[0]), []).append(no)
    return {"chapters": ch, "sections": sec, "order": order}


def diff_md(before_spec, after_spec, before_md, after_md, log):
    b = outline_summary(before_md)
    a = outline_summary(after_md)
    rows = []
    for no in sorted(set(b["chapters"]) | set(a["chapters"])):
        if b["chapters"].get(no) != a["chapters"].get(no):
            rows.append(["目录", "第 %d 章" % no, "章名", "%s → %s" %
                         (b["chapters"].get(no), a["chapters"].get(no))])
    bsec = dict(b["sections"])
    asec = dict(a["sections"])
    for no in sorted(set(bsec) | set(asec)):
        if bsec.get(no) != asec.get(no):
            rows.append(["目录", no, "节名", "%s → %s" % (bsec.get(no), asec.get(no))])
    if [x[0] for x in b["sections"]] != [x[0] for x in a["sections"]]:
        rows.append(["目录", "二级目录顺序", "移序",
                     "、".join(x[0] for x in b["sections"][:6]) + "… → " +
                     "、".join(x[0] for x in a["sections"][:6]) + "…"])
    # 页计划
    bid = [s["id"] for s in before_spec["sheets"]]
    aid = [s["id"] for s in after_spec["sheets"]]
    if bid != aid:
        rows.append(["页计划", "页序", "增删/移序", "%s → %s" % (bid, aid)])
    bmap = {s["id"]: s for s in before_spec["sheets"]}
    amap = {s["id"]: s for s in after_spec["sheets"]}
    for sid in sorted(set(bmap) & set(amap)):
        if bmap[sid].get("title") != amap[sid].get("title"):
            rows.append(["页计划", sid, "标题", "%s → %s" %
                         (bmap[sid].get("title"), amap[sid].get("title"))])
        for bi, bb in enumerate(bmap[sid].get("blocks", [])):
            ab = amap[sid]["blocks"][bi] if bi < len(amap[sid]["blocks"]) else None
            if not ab:
                continue
            for ii, ib in enumerate(bb.get("items", [])):
                ia = ab["items"][ii] if ii < len(ab.get("items", [])) else None
                if ia and ib.get("text") != ia.get("text"):
                    rows.append(["块", "%s 块%d.项%d" % (sid, bi, ii), "文字",
                                 "%s → %s" % (ib["text"][:20], ia["text"][:20])])
            for k in ("col", "span", "row", "rows"):
                if bb.get(k) != ab.get(k):
                    rows.append(["块", "%s 块%d" % (sid, bi), k,
                                 "%s → %s" % (bb.get(k), ab.get(k))])
    lines = ["# 干预差异（三层）", "", "| 层 | 位置 | 项 | 前 → 后 |", "| :-- | :-- | :-- | :-- |"]
    for r in rows:
        lines.append("| %s | %s | %s | %s |" % tuple(r))
    lines += ["", "## 干预日志", ""]
    for l in log:
        lines.append("- " + l)
    return "\n".join(lines) + "\n"


def main():
    spec_path, md_path, notes_path, out_dir = sys.argv[1:5]
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "原始哈希.json"), "w", encoding="utf-8") as f:
        json.dump({"spec": sha256_file(spec_path), "outline": sha256_file(md_path)},
                  f, ensure_ascii=False, indent=2)
    spec = load_json(spec_path)
    md = open(md_path, encoding="utf-8").read()
    notes = load_json(notes_path)

    before_spec = copy.deepcopy(spec)
    before_md = md

    log = []
    layers = {"目录": [], "页计划": [], "块": []}
    for n in notes:
        layer = n.get("layer")
        if layer not in layers:
            raise InterventionError("未知层：%r" % layer)
        layers[layer].append(n)

    # 1 目录层
    changed_sections = []
    moved_sections = []
    for n in layers["目录"]:
        md = apply_outline(md, n)
        log.append("目录：%s %s" % (n["action"], json.dumps(
            {k: v for k, v in n.items() if k != "layer"}, ensure_ascii=False)))
        if n["action"] == "rename_section":
            changed_sections.append({"no": n["from"], "to": n["to"]})
        if n["action"] == "move_section":
            moved_sections.append(n["from"])
    # 2 页计划层
    for n in layers["页计划"]:
        apply_pageplan(spec, n)
        log.append("页计划：%s %s" % (n["action"], json.dumps(
            {k: v for k, v in n.items() if k != "layer"}, ensure_ascii=False)))
    # 3 块层
    for n in layers["块"]:
        apply_block(spec, n)
        log.append("块：%s %s" % (n["action"], json.dumps(
            {k: v for k, v in n.items() if k != "layer"}, ensure_ascii=False)))

    after_outline = outline_summary(md)
    if changed_sections or moved_sections:
        sync_spec(spec, {"renamed_sections": changed_sections,
                         "moved_sections": moved_sections,
                         "order": after_outline["order"]})
    spec["meta"]["版本"] = spec["meta"].get("版本", "spec") + "-干预"

    out_spec = os.path.join(out_dir, "spec-干预.json")
    out_md = os.path.join(out_dir, "目录大纲-干预.md")
    out_diff = os.path.join(out_dir, "干预差异.md")
    json.dump(spec, open(out_spec, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    open(out_md, "w", encoding="utf-8").write(md)
    open(out_diff, "w", encoding="utf-8").write(
        diff_md(before_spec, spec, before_md, md, log))

    print("干预 %d 条：目录 %d、页计划 %d、块 %d"
          % (len(notes), len(layers["目录"]), len(layers["页计划"]), len(layers["块"])))
    print("规格:", out_spec)
    print("大纲:", out_md)
    print("差异:", out_diff)


if __name__ == "__main__":
    main()
