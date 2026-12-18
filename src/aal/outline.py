# -*- coding: utf-8 -*-
"""结构化目录（v0.3.0 起步）：章／节模型、Markdown 适配与双向对账。

结构：
    {
      "schema_version": 1,
      "revision": 0,
      "chapters": [
        {"id": "ch-01", "no": 1, "name": "……",
         "sections": [{"id": "sec-1.1", "no": "1.1", "name": "……"}]}
      ]
    }

数组顺序即章／节顺序；`id` 为稳定标识，改题不改 id；`revision` 留给后续编辑递增。
Markdown 只作适配格式：`from_markdown` / `parse_markdown` 读入，`to_markdown` 导出；
现状页规格先用 `section` 编号引用，过渡期同时接受 `section_id`。
"""
import copy
import json
import os
import re

SCHEMA_VERSION = 1


class OutlineError(ValueError):
    pass


def validate(outline):
    """校验结构化目录；非法结构抛 OutlineError。"""
    if not isinstance(outline, dict):
        raise OutlineError("大纲必须是对象")
    if outline.get("schema_version") != SCHEMA_VERSION:
        raise OutlineError("大纲 schema_version 只支持 %d" % SCHEMA_VERSION)
    rev = outline.get("revision")
    if not isinstance(rev, int) or isinstance(rev, bool) or rev < 0:
        raise OutlineError("大纲 revision 必须是非负整数")
    chapters = outline.get("chapters")
    if not isinstance(chapters, list):
        raise OutlineError("大纲 chapters 必须是数组")
    ids, ch_nos, sec_nos = set(), set(), set()
    for ci, ch in enumerate(chapters):
        if not isinstance(ch, dict):
            raise OutlineError("chapters[%d] 不是对象" % ci)
        cid, no, name = ch.get("id"), ch.get("no"), ch.get("name")
        if not isinstance(cid, str) or not cid.strip():
            raise OutlineError("chapters[%d] 缺稳定 id" % ci)
        if not isinstance(no, int) or isinstance(no, bool) or no < 1:
            raise OutlineError("%s 的章号必须为正整数" % cid)
        if not isinstance(name, str) or not name.strip():
            raise OutlineError("%s 缺章名" % cid)
        if cid in ids:
            raise OutlineError("id 重复：%s" % cid)
        ids.add(cid)
        if no in ch_nos:
            raise OutlineError("章号重复：%d" % no)
        ch_nos.add(no)
        sections = ch.get("sections")
        if not isinstance(sections, list):
            raise OutlineError("%s 的 sections 必须是数组" % cid)
        for si, sec in enumerate(sections):
            if not isinstance(sec, dict):
                raise OutlineError("%s.sections[%d] 不是对象" % (cid, si))
            sid, sno, sname = sec.get("id"), sec.get("no"), sec.get("name")
            if not isinstance(sid, str) or not sid.strip():
                raise OutlineError("%s.sections[%d] 缺稳定 id" % (cid, si))
            if not isinstance(sno, str) or not re.match(r"^\d+\.\d+$", sno):
                raise OutlineError("%s.sections[%d] 节号格式应为 章.节" % (cid, si))
            if not isinstance(sname, str) or not sname.strip():
                raise OutlineError("%s 缺节名" % sid)
            if sid in ids:
                raise OutlineError("id 重复：%s" % sid)
            ids.add(sid)
            if sno in sec_nos:
                raise OutlineError("节号重复：%s" % sno)
            sec_nos.add(sno)
            if int(sno.split(".")[0]) != no:
                raise OutlineError("%s 的节号 %s 不属于第 %d 章" % (sid, sno, no))
    return True


def parse_markdown(text):
    """把 Markdown 目录读成结构化目录；解析不了的行显式报错。"""
    chapters, sections = [], []
    zone = None
    bad = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if line.startswith("## "):
            if "一级目录" in line:
                zone = "ch"
            elif "二级目录" in line:
                zone = "sec"
            else:
                zone = None
            continue
        if not line or zone is None:
            continue
        if line.startswith(("|", ">", "**", "#")):
            continue
        if zone == "ch":
            m = re.match(r"^(\d+)[\u3000\s]+(.+)$", line)
            if not m:
                bad.append("L%d 一级目录无法解析：%s" % (lineno, line[:30]))
                continue
            no = int(m.group(1))
            chapters.append({"id": "ch-%02d" % no, "no": no, "name": m.group(2).strip()})
        else:
            m = re.match(r"^(\d+)\.(\d+)[\u3000\s]+(.+)$", line)
            if not m:
                bad.append("L%d 二级目录无法解析：%s" % (lineno, line[:30]))
                continue
            sno = "%s.%s" % (m.group(1), m.group(2))
            sections.append({"id": "sec-" + sno, "no": sno, "name": m.group(3).strip(),
                             "_chapter": int(m.group(1))})
    if bad:
        raise OutlineError("Markdown 大纲有无法解析的行：" + "；".join(bad[:5]))
    out = []
    for ch in chapters:
        out.append({"id": ch["id"], "no": ch["no"], "name": ch["name"],
                    "sections": [{"id": s["id"], "no": s["no"], "name": s["name"]}
                                 for s in sections if s["_chapter"] == ch["no"]]})
    data = {"schema_version": SCHEMA_VERSION, "revision": 0, "chapters": out}
    validate(data)
    return data


def from_markdown(path):
    with open(path, encoding="utf-8") as f:
        return parse_markdown(f.read())


def to_markdown(outline):
    """导出为目录 Markdown（只含一级／二级目录，不保留原文注释段）。"""
    validate(outline)
    lines = ["# 目录大纲", "", "## 一、一级目录", ""]
    for ch in outline["chapters"]:
        lines += ["%d\u3000%s" % (ch["no"], ch["name"]), ""]
    lines += ["## 二、二级目录", ""]
    for ch in outline["chapters"]:
        for sec in ch["sections"]:
            lines += ["%s\u3000%s" % (sec["no"], sec["name"]), ""]
    return "\n".join(lines).rstrip() + "\n"


def load(path):
    """按扩展名读 .json 结构化目录或 .md 目录；JSON 也须通过 validate。"""
    if os.path.splitext(path)[1].lower() == ".json":
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        validate(data)
        return data
    return from_markdown(path)


def save(outline_data, path):
    """原子写回：.json 写结构化数据；.md 走 to_markdown 适配导出。"""
    validate(outline_data)
    p = os.fspath(path)
    if os.path.splitext(p)[1].lower() == ".json":
        text = json.dumps(outline_data, ensure_ascii=False, indent=2) + "\n"
    else:
        text = to_markdown(outline_data)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, p)


def _chapter_index(outline, chapter_id):
    for i, ch in enumerate(outline["chapters"]):
        if ch["id"] == chapter_id:
            return i
    raise OutlineError("大纲无此章 id：%s" % chapter_id)


def _section_location(outline, section_id):
    for ci, ch in enumerate(outline["chapters"]):
        for si, sec in enumerate(ch["sections"]):
            if sec["id"] == section_id:
                return ci, si
    raise OutlineError("大纲无此节 id：%s" % section_id)


def _clean_name(name, what):
    if not isinstance(name, str) or not name.strip():
        raise OutlineError("%s不能为空" % what)
    return name.strip()


def _check_target(index, length, what):
    if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < length:
        raise OutlineError("%s目标序号越界：%r（共 %d 项）" % (what, index, length))


def rename_chapter(outline, chapter_id, name):
    """改章名不改 id；返回新大纲并递增 revision。"""
    validate(outline)
    new = copy.deepcopy(outline)
    i = _chapter_index(new, chapter_id)
    new["chapters"][i]["name"] = _clean_name(name, "章名")
    new["revision"] = outline["revision"] + 1
    validate(new)
    return new


def rename_section(outline, section_id, name):
    """改节名不改 id；返回新大纲并递增 revision。"""
    validate(outline)
    new = copy.deepcopy(outline)
    ci, si = _section_location(new, section_id)
    new["chapters"][ci]["sections"][si]["name"] = _clean_name(name, "节名")
    new["revision"] = outline["revision"] + 1
    validate(new)
    return new


def move_chapter(outline, chapter_id, to_index):
    """把章移到 chapters 的 to_index 位置（0 起）；不改 id／编号。"""
    validate(outline)
    new = copy.deepcopy(outline)
    i = _chapter_index(new, chapter_id)
    _check_target(to_index, len(new["chapters"]), "章")
    ch = new["chapters"].pop(i)
    new["chapters"].insert(to_index, ch)
    new["revision"] = outline["revision"] + 1
    validate(new)
    return new


def move_section(outline, section_id, to_index):
    """把节移到本章 sections 的 to_index 位置（0 起）；仅章内移序，不改编号。"""
    validate(outline)
    new = copy.deepcopy(outline)
    ci, si = _section_location(new, section_id)
    secs = new["chapters"][ci]["sections"]
    _check_target(to_index, len(secs), "节")
    sec = secs.pop(si)
    secs.insert(to_index, sec)
    new["revision"] = outline["revision"] + 1
    validate(new)
    return new


def audit(outline, spec):
    """双向对账：回读大纲→页规格覆盖，反向报页规格引用错误。

    返回 ok／errors／matched／pending_chapters／pending_sections。
    未排章节或节记为待排（不是错误）；页规格引用了不存在的节为错误。
    """
    validate(outline)
    by_id, by_no = {}, {}
    for ch in outline["chapters"]:
        for sec in ch["sections"]:
            rec = {"id": sec["id"], "no": sec["no"], "name": sec["name"],
                   "chapter": ch["no"]}
            by_id[sec["id"]] = rec
            by_no[sec["no"]] = rec
    errors, matched = [], set()
    for sh in spec.get("sheets", []):
        sid = sh.get("section_id")
        legacy = str(sh.get("section", "")).strip()
        sec = None
        if sid:
            sec = by_id.get(sid)
            if sec is None:
                errors.append("sheet %s：section_id %r 不在大纲" % (sh.get("id", "?"), sid))
                continue
            if legacy and legacy != sec["no"]:
                errors.append("sheet %s：section_id %r 与 section %r 不一致"
                              % (sh.get("id", "?"), sid, legacy))
                continue
        else:
            sec = by_no.get(legacy)
            if sec is None:
                errors.append("sheet %s：section %r 不在大纲"
                              % (sh.get("id", "?"), legacy or "空"))
                continue
        matched.add(sec["id"])
    ordered = [sec["id"] for ch in outline["chapters"]
               for sec in ch["sections"] if sec["id"] in matched]
    pending_chapters = [
        {"id": ch["id"], "no": ch["no"], "name": ch["name"]}
        for ch in outline["chapters"]
        if not any(s["id"] in matched for s in ch["sections"])
    ]
    pending_sections = [
        {"id": sec["id"], "no": sec["no"], "name": sec["name"], "chapter": ch["no"]}
        for ch in outline["chapters"] for sec in ch["sections"]
        if sec["id"] not in matched
    ]
    return {"ok": not errors, "errors": errors, "matched": ordered,
            "pending_chapters": pending_chapters, "pending_sections": pending_sections}
