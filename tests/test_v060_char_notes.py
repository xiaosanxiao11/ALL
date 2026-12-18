# -*- coding: utf-8 -*-
"""字符级批注锚定：按字符区间定位、校验、局部替换与越界拒绝。"""
import importlib.util
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))


def _load(name, modname):
    p = os.path.join(ROOT, "scripts", name)
    spec = importlib.util.spec_from_file_location(modname, p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _spec():
    return {
        "meta": {"项目": "字符批注测试", "版本": "spec-char"},
        "sheets": [{
            "id": "P1", "section": "2.1", "title": "结构选型条件",
            "blocks": [
                {"role": "band", "col": 0, "row": 0, "span": 12,
                 "items": [{"role": "title", "text": "结构选型条件"}]},
                {"role": "panel", "col": 0, "row": 1, "span": 4, "rows": 2,
                 "items": [{"role": "body", "text": "中试车间净高按设备反推确定。"}]},
                {"role": "conclusion", "col": 0, "row": 3, "span": 12,
                 "text": "结论：按净高控制。"},
            ],
        }],
    }


def test_char_range_selects_substring():
    mod = _load("批注写回.py", "aal_note_char1")
    text = "中试车间净高按设备反推确定。"
    assert mod.slice_text(text, 0, 4) == "中试车间"
    assert mod.slice_text(text, 4, 6) == "净高"


def test_char_range_rejects_out_of_bounds():
    mod = _load("批注写回.py", "aal_note_char2")
    text = "短句"
    with pytest.raises(ValueError):
        mod.slice_text(text, 0, 99)
    with pytest.raises(ValueError):
        mod.slice_text(text, 3, 1)
    with pytest.raises(ValueError):
        mod.slice_text(text, -1, 1)


def test_char_replace_only_touches_range():
    """按字符区间替换：只改区间内文字，其余原样。"""
    mod = _load("批注写回.py", "aal_note_char3")
    spec = _spec()
    notes = [{"page": "P1", "block": 1, "item": 0, "action": "replace_range",
              "start": 0, "end": 4, "new": "装配式车间"}]
    mod.apply(spec, notes)
    got = spec["sheets"][0]["blocks"][1]["items"][0]["text"]
    assert got == "装配式车间净高按设备反推确定。", got


def test_char_replace_range_keeps_rest_intact():
    mod = _load("批注写回.py", "aal_note_char4")
    spec = _spec()
    before = spec["sheets"][0]["blocks"][1]["items"][0]["text"]
    notes = [{"page": "P1", "block": 1, "item": 0, "action": "replace_range",
              "start": 4, "end": 6, "new": "层高"}]
    mod.apply(spec, notes)
    after = spec["sheets"][0]["blocks"][1]["items"][0]["text"]
    assert after == before[:4] + "层高" + before[6:]


def test_char_replace_range_on_conclusion_block():
    mod = _load("批注写回.py", "aal_note_char5")
    spec = _spec()
    notes = [{"page": "P1", "block": 2, "action": "replace_range",
              "start": 3, "end": 6, "new": "按层高"}]
    mod.apply(spec, notes)
    got = spec["sheets"][0]["blocks"][2]["text"]
    assert got == "结论：按层高控制。", got


def test_char_note_attaches_range_metadata():
    """纯批注（不改字）也要记录字符区间，供界面高亮与回查。"""
    mod = _load("批注写回.py", "aal_note_char6")
    spec = _spec()
    notes = [{"page": "P1", "block": 1, "item": 0, "action": "note",
              "start": 4, "end": 6, "value": "此处口径需确认"}]
    mod.apply(spec, notes)
    sh = spec["sheets"][0]
    assert sh.get("page_notes"), "批注应写入页级列表"
    entry = sh["page_notes"][-1]
    assert isinstance(entry, dict), "带区间的批注应保存为对象而非纯字符串"
    assert entry["start"] == 4 and entry["end"] == 6
    assert entry["quote"] == "净高"
    assert entry["value"] == "此处口径需确认"


def test_char_range_rejects_stale_quote():
    """区间文字与声明 quote 不符时拒绝，避免错位改到别的字。"""
    mod = _load("批注写回.py", "aal_note_char7")
    spec = _spec()
    notes = [{"page": "P1", "block": 1, "item": 0, "action": "replace_range",
              "start": 0, "end": 4, "quote": "完全不符", "new": "x"}]
    with pytest.raises(ValueError):
        mod.apply(spec, notes)


def test_multiple_ranges_on_same_item_do_not_shift():
    """同一项上多条字符替换：前一条改字不得让后一条偏移失效。"""
    mod = _load("批注写回.py", "aal_note_char9")
    spec = _spec()
    before = spec["sheets"][0]["blocks"][1]["items"][0]["text"]
    # 两处：0..4 与 5..7（原文「中试车间净高按…」）
    notes = [
        {"page": "P1", "block": 1, "item": 0, "action": "replace_range",
         "start": 0, "end": 4, "quote": before[0:4], "new": "装配式车间"},
        {"page": "P1", "block": 1, "item": 0, "action": "replace_range",
         "start": 5, "end": 7, "quote": before[5:7], "new": "层高"},
    ]
    mod.apply(spec, notes)
    got = spec["sheets"][0]["blocks"][1]["items"][0]["text"]
    assert got == "装配式车间净" + "层高" + before[7:], got


def test_plain_note_still_supported():
    """既有页批注（无区间）保持原样，向后兼容。"""
    mod = _load("批注写回.py", "aal_note_char8")
    spec = _spec()
    notes = [{"page": "P1", "action": "note", "value": "整页意见"}]
    mod.apply(spec, notes)
    assert "整页意见" in spec["sheets"][0]["page_notes"]
