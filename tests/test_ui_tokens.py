# -*- coding: utf-8 -*-
"""S2 界面令牌：A 阶段等价收口的静态守卫（只检查工作台主界面）。"""
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "src" / "aal_ui"
AUDIT = ROOT / "docs" / "ui-redesign" / "tokens" / "06-界面令牌审计.csv"

SPACING_PROPS = (
    "margin", "margin-top", "margin-right", "margin-bottom", "margin-left",
    "padding", "padding-top", "padding-right", "padding-bottom", "padding-left",
    "gap", "row-gap", "column-gap",
)
LEGACY_ALIASES = {
    "--primary": "--ui-color-accent",
    "--primary-hov": "--ui-color-accent-hover",
    "--primary-act": "--ui-color-accent-pressed",
    "--success": "--ui-color-success",
    "--warning": "--ui-color-warning",
    "--error": "--ui-color-danger",
    "--text-1": "--ui-color-fg",
    "--text-2": "--ui-color-fg-soft",
    "--text-3": "--ui-color-fg-muted",
    "--text-4": "--ui-color-fg-disabled",
    "--bg-1": "--ui-color-surface",
    "--bg-2": "--ui-color-surface-subtle",
    "--bg-3": "--ui-color-bg",
    "--bg-4": "--ui-color-surface-sunken",
    "--border-1": "--ui-color-line-subtle",
    "--border-2": "--ui-color-line",
    "--radius": "--ui-radius-lg",
    "--radius-sm": "--ui-radius-md",
    "--shadow-1": "--ui-shadow-sm",
    "--shadow-2": "--ui-shadow-lg",
    "--font": "--ui-font-family-ui",
    "--font-mono": "--ui-font-family-mono",
}


def _strip_comments(text):
    return re.sub(r"/\*.*?\*/", "", text, flags=re.S)


def _read(name):
    return _strip_comments((UI / name).read_text(encoding="utf-8"))


def test_tokens_file_layers_and_legacy_aliases():
    css = _read("tokens.css")
    assert ":root {" in css
    assert "--ui-palette-blue-700: #0958d9" in css
    assert "--ui-color-accent: var(--ui-palette-blue-700)" in css
    for old, new in LEGACY_ALIASES.items():
        assert re.search(rf"{re.escape(old)}\s*:\s*var\({re.escape(new)}\)\s*;", css), (old, new)
    assert css.count("--docbar-h:") == 1
    assert "--docbar-h: 44px" in css
    assert "--footer-h: 28px" in css
    assert "--side-w: 340px" in css


def test_index_loads_tokens_before_app_css():
    html = (UI / "index.html").read_text(encoding="utf-8")
    assert '/static/vendor/antd.min.css' in html
    assert html.index('/static/tokens.css') < html.index('/static/app.css')


def test_app_css_has_no_bare_color_font_size_or_radius_values():
    css = _read("app.css")
    assert ":root" not in css
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", css)
    assert not re.search(r"\brgba?\(", css)
    assert not re.search(r"(?<![\w-])transparent\b", css)
    for m in re.finditer(r"font-size\s*:\s*([^;]+)", css):
        assert m.group(1).strip().startswith("var(--ui-font-size-"), m.group(0)
    for m in re.finditer(r"border(?:-[a-z]+)?-radius\s*:\s*([^;]+)", css):
        value = m.group(1).strip()
        assert value.startswith("var(--ui-radius-") or value in ("50%", "var(--radius)", "var(--radius-sm)"), m.group(0)


def test_app_css_spacing_and_stroke_values_are_tokenized():
    css = _read("app.css")
    for prop in SPACING_PROPS:
        for m in re.finditer(rf"(?m)^\s*{re.escape(prop)}\s*:\s*([^;]+);", css):
            assert not re.search(r"\d+(?:\.\d+)?px", m.group(1)), m.group(0)
    for m in re.finditer(r"(?m)^\s*(border(?:-[a-z]+)?|outline)\s*:\s*([^;]+);", css):
        prop, value = m.group(1), m.group(2)
        if "radius" in prop:
            continue
        assert not re.search(r"\d+(?:\.\d+)?px", value), (prop, value)
    for m in re.finditer(r"(?m)^\s*(transition|animation)\s*:\s*([^;]+);", css):
        value = m.group(2)
        assert not re.search(r"(?<![\w.])(?:\.?\d+(?:\.\d+)?)s\b", value), (m.group(1), value)


def test_all_token_references_are_defined_and_semantic_count_is_85():
    tokens = _read("tokens.css")
    app = _read("app.css")
    defined = set(re.findall(r"(--[\w-]+)\s*:", tokens))
    used_in_app = set(re.findall(r"var\((--[\w-]+)", app))
    assert used_in_app <= defined
    used_anywhere = set(re.findall(r"var\((--[\w-]+)", app + tokens))
    # B 试皮只改令牌值：部分历史原始色锚点保留备查、不再被语义层消费；
    # 语义／状态令牌仍须全部有消费方，原始锚点不得被 app.css 直接消费。
    assert not {name for name in used_in_app if name.startswith("--ui-palette-")}
    unused_ui = {
        name for name in defined
        if name.startswith("--ui-") and not name.startswith("--ui-palette-")
        and name not in used_anywhere
    }
    assert not unused_ui
    semantic = {
        name for name in defined
        if name.startswith("--ui-") and not name.startswith("--ui-palette-")
    }
    assert len(semantic) == 85


def test_js_selection_ring_reads_stroke_token():
    js = (UI / "app.js").read_text(encoding="utf-8")
    assert "--ui-stroke-medium" in js
    assert "outline:2px solid currentColor" not in js
    assert "outline-offset:1mm" in js


def test_token_audit_table_is_well_formed():
    assert AUDIT.is_file()
    with AUDIT.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 146
    assert list(rows[0].keys()) == [
        "id", "category", "raw_value", "unit", "semantic_token", "state", "consumers", "action", "note",
    ]
    assert len({row["id"] for row in rows}) == len(rows)
    assert {row["action"] for row in rows} <= {
        "tokenize", "keep-geometry", "keep-legacy-alias", "defer",
    }
    assert all(row["semantic_token"] for row in rows)
