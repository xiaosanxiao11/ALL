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

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))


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


# --------------------------------------------------------------- 结构化引用 ----
LAYERS = ("目录", "页计划", "块")
ACTIONS = {
    "目录": ("rename_chapter", "rename_section", "move_section"),
    "页计划": ("reorder", "duplicate", "remove"),
    "块": ("set_text", "replace", "move"),
}


def validate_notes(notes):
    """校验清单形状：必须是数组，每条要有已知 layer 与 action。

    旧清单（编号式引用）与新清单（id 式引用）都通过这一步；
    具体引用是否有效在 resolve_* 里判。
    """
    if not isinstance(notes, list):
        raise InterventionError("干预清单必须是数组")
    for i, n in enumerate(notes):
        if not isinstance(n, dict):
            raise InterventionError("第 %d 条不是对象" % (i + 1))
        layer = n.get("layer")
        if layer not in LAYERS:
            raise InterventionError("第 %d 条 layer 非法 %r（应为 %s）"
                                    % (i + 1, layer, "／".join(LAYERS)))
        act = n.get("action")
        if not act:
            raise InterventionError("第 %d 条缺 action" % (i + 1))
        if act not in ACTIONS[layer]:
            raise InterventionError("第 %d 条 %s 层不支持动作 %r（可用 %s）"
                                    % (i + 1, layer, act, "／".join(ACTIONS[layer])))
    return notes


def _section_index(outline):
    by_id, by_no = {}, {}
    for ch in outline.get("chapters", []):
        for sec in ch.get("sections", []):
            if sec.get("id"):
                by_id[sec["id"]] = str(sec.get("no"))
            by_no[str(sec.get("no"))] = str(sec.get("no"))
    return by_id, by_no


def resolve_section(outline, item, id_key="section_id", no_key="from"):
    """把节引用解析成编号：优先 id，允许只给编号；两者冲突即报错。"""
    by_id, by_no = _section_index(outline)
    sid = str(item.get(id_key) or "").strip()
    no = str(item.get(no_key) or "").strip()
    if sid and no:
        target = by_id.get(sid)
        if target is None:
            raise InterventionError("大纲无此节 id：%s" % sid)
        if target != no:
            raise InterventionError("节引用冲突：%s=%s 指向 %s，而 %s=%s"
                                    % (id_key, sid, target, no_key, no))
        return target
    if sid:
        target = by_id.get(sid)
        if target is None:
            raise InterventionError("大纲无此节 id：%s" % sid)
        return target
    if no:
        if no not in by_no:
            raise InterventionError("大纲无此节编号：%s" % no)
        return no
    raise InterventionError("缺节引用：需 %s 或 %s" % (id_key, no_key))


def resolve_page(spec, item, id_key="page_id", no_key="page"):
    """把页引用解析成页 id；两者冲突即报错。返回 (下标, 页 id)。"""
    pid = str(item.get(id_key) or "").strip()
    plain = str(item.get(no_key) or "").strip()
    if pid and plain and pid != plain:
        raise InterventionError("页引用冲突：%s=%s 与 %s=%s 不同"
                                % (id_key, pid, no_key, plain))
    target = pid or plain
    if not target:
        raise InterventionError("缺页引用：需 %s 或 %s" % (id_key, no_key))
    for i, sh in enumerate(spec.get("sheets", [])):
        if sh.get("id") == target:
            return i, target
    raise InterventionError("找不到页 %s" % target)


# ----------------------------------------------------------------- 目录层 ----
def apply_outline(text, item, outline=None):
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
        no = (resolve_section(outline, item) if outline is not None
              else str(item.get("from") or ""))
        if not no:
            raise InterventionError("目录层：rename_section 缺 from 或 section_id")
        i = find_line("sec", r"^%s[\u3000\s]+\S" % re.escape(no))
        if i is None:
            raise InterventionError("目录层：找不到节 %s" % no)
        lines[i] = "%s\u3000%s" % (no, item["to"])
        # 对照表「现节名」同步
        for j in zones.get("cmp", []):
            cells = lines[j].split("|")
            if len(cells) >= 4 and cells[1].strip() == no:
                cells[2] = " %s " % item["to"]
                lines[j] = "|".join(cells)
    elif act == "move_section":
        no = (resolve_section(outline, item) if outline is not None
              else str(item.get("from") or ""))
        if not no:
            raise InterventionError("目录层：move_section 缺 from 或 section_id")
        i = find_line("sec", r"^%s[\u3000\s]+\S" % re.escape(no))
        if i is None:
            raise InterventionError("目录层：找不到节 %s" % no)
        target = item.get("before") or item.get("after")
        # 记录方向：按 id 引用时 before/after 字段为空，不能靠它判断插在目标前还是后。
        before_flag = bool(item.get("before") or item.get("before_section_id"))
        if not target and outline is not None:
            if item.get("before_section_id"):
                target = resolve_section(outline, item, id_key="before_section_id",
                                         no_key="before")
            elif item.get("after_section_id"):
                target = resolve_section(outline, item, id_key="after_section_id",
                                         no_key="after")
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
        lines.insert(j if before_flag else j + 1, line)
    else:
        raise InterventionError("目录层：未知动作 %r" % act)
    return "\n".join(lines)


# ----------------------------------------------------------------- 页计划层 ----
def sheet_index(spec, page_id):
    """按页 id 取下标；page_id 也可传带 page_id/page 字段的对象。"""
    if isinstance(page_id, dict):
        idx, _ = resolve_page(spec, page_id)
        return idx
    for i, sh in enumerate(spec["sheets"]):
        if sh["id"] == page_id:
            return i
    raise InterventionError("页计划：找不到页 %s" % page_id)


def _page_ref(item, *names):
    """从 item 里按顺序取第一个存在的页引用字段，返回 {字段名: 值} 供 resolve_page。"""
    for nm in names:
        if item.get(nm):
            return {("page_id" if nm.endswith("_id") and nm != "page"
                     else "page"): str(item[nm])}
    return {}


def apply_pageplan(spec, item):
    act = item["action"]
    if act == "reorder":
        i = sheet_index(spec, _page_ref(item, "page_id", "page"))
        sh = spec["sheets"].pop(i)
        if item.get("before") or item.get("before_page_id"):
            j = sheet_index(spec, _page_ref(item, "before_page_id", "before"))
            spec["sheets"].insert(j, sh)
        elif item.get("after") or item.get("after_page_id"):
            j = sheet_index(spec, _page_ref(item, "after_page_id", "after")) + 1
            spec["sheets"].insert(j, sh)
        else:
            raise InterventionError("页计划：reorder 需 before/after")
    elif act == "duplicate":
        i = sheet_index(spec, _page_ref(item, "page_id", "page"))
        new_id = item.get("new_id")
        if not new_id:
            raise InterventionError("页计划：duplicate 需 new_id")
        if any(s["id"] == new_id for s in spec["sheets"]):
            raise InterventionError("页计划：新 id 已存在 %s" % new_id)
        dup = copy.deepcopy(spec["sheets"][i])
        dup["id"] = new_id
        spec["sheets"].insert(i + 1, dup)
    elif act == "remove":
        i = sheet_index(spec, _page_ref(item, "page_id", "page"))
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
    _, pid = resolve_page(spec, item)
    blk = find_block(spec, pid, item["block"])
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
        # 保持原表中各章相对位置：按 section 所属章在 spec 中首次出现的顺序。
        # 章序必须在排序前算好：list.sort() 排序期间会临时清空列表，
        # 在 key 函数里回读 spec["sheets"] 会拿到空表，导致 index 失败。
        rank = _chapter_order(spec)
        spec["sheets"].sort(key=lambda sh: rank.index(_chapter_of(sh)))


def _chapter_of(sh):
    """取 sheet 所属章号：优先 section 编号，其次 section_id（sec-1.2 → 1）。"""
    no = str(sh.get("section", "") or "")
    if "." in no:
        try:
            return int(no.split(".")[0])
        except ValueError:
            pass
    sid = str(sh.get("section_id", "") or "")
    m = re.match(r"^sec-(\d+)", sid)
    if m:
        return int(m.group(1))
    return 0


def _chapter_order(spec):
    """按 sheets 中出现顺序取章号序列（去重）。"""
    rank = []
    for s in spec["sheets"]:
        c = _chapter_of(s)
        if c not in rank:
            rank.append(c)
    return rank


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
    validate_notes(notes)
    # 目录层要用大纲结构把 section_id 解析成编号；解析失败直接报错，不静默跳过。
    from aal import docdoc
    outline_data = docdoc.parse_outline(md_path)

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
        md = apply_outline(md, n, outline_data)
        log.append("目录：%s %s" % (n["action"], json.dumps(
            {k: v for k, v in n.items() if k != "layer"}, ensure_ascii=False)))
        if n["action"] == "rename_section":
            no = (resolve_section(outline_data, n) if outline_data is not None
                  else n.get("from"))
            changed_sections.append({"no": no, "to": n["to"]})
        if n["action"] == "move_section":
            moved_sections.append(
                resolve_section(outline_data, n) if outline_data is not None
                else n.get("from"))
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
