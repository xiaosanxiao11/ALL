# -*- coding: utf-8 -*-
"""设计令牌：页面几何、色彩、字体、字号集中一处。

M1.5 起令牌来自项目级 `inputs\\令牌\tokens.json`（页面只引用，不得另立常量）；
模块级常量保留为「当前项目值」，每次 load_tokens() 后刷新，供既有模块直接读取。
令牌文件可由环境变量 AAL_TOKENS 覆盖；load_tokens(path) 的显式 path 优先。

几何取自样本 `2026年12月6日_中试基地.idml` 实测（`同步 2026-12-15`）：
    页面 420×297 mm；边距 上 15／下 15／左 20／右 15 mm；版心 385×267
    竖 12 栏 × 27.5 mm ＋ 11 缝 × 5 mm ＝ 385
    横 4 行 × 63 mm ＋ 3 缝 × 5 mm ＝ 267
    另有 y=38、y=259 两条分界横线（版心上 23／中 221／下 23 mm）

与样本的差异（「主题色、排版风格、内容文字都要区别」）：
    主色      样本 蓝 C100 M59 Y0 K0  →  朱砂红 C0 M85 Y80 K5
    配色      样本 橙 C5 M75 Y100 K0  →  墨绿 C80 M30 Y75 K20
    节标      样本 右上角标＋页眉线    →  左上角节号，无页眉线（规则 04 §二.9）
    标题      样本 微软雅黑 36pt Bold →  思源黑体 CN 28pt Bold（规则 04 §二.2）
    正文      样本 微软雅黑 14pt Light → 思源黑体 CN 18pt Light
    西文数字  样本 微软雅黑            →  Source Sans 3
    结论      样本 主色底              →  墨绿底
色相数 3（朱砂红／墨绿／灰阶），不超五。
"""
import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOKENS_PATH = os.path.join(PROJECT_ROOT, "inputs", "令牌", "tokens.json")

PAGE_W = 420.0
PAGE_H = 297.0

MARGIN = {"top": 15.0, "bottom": 15.0, "left": 20.0, "right": 15.0}

GRID = {
    "cols": 12,
    "col_w": 27.5,
    "col_gutter": 5.0,
    "rows": 4,
    "row_h": 63.0,
    "row_gutter": 5.0,
}

GUIDE_Y = {"top_band": 38.0, "bottom_band": 259.0}

COLOR = {
    "primary":   {"name": "朱砂红", "cmyk": [0, 85, 80, 5],  "hex": "#C0392B"},
    "secondary": {"name": "墨绿",   "cmyk": [80, 30, 75, 20], "hex": "#1F5C4A"},
    "ink":       {"name": "墨黑",   "cmyk": [0, 0, 0, 85],   "hex": "#262626"},
    "gray":      {"name": "中灰",   "cmyk": [0, 0, 0, 55],   "hex": "#737373"},
    "hair":      {"name": "细线灰", "cmyk": [0, 0, 0, 35],   "hex": "#A6A6A6"},
    "paper":     {"name": "纸白",   "cmyk": [0, 0, 0, 0],    "hex": "#FFFFFF"},
}

FONT = {
    "title":         {"family": "思源黑体 CN", "postscript": "SourceHanSansCN-Bold",  "style": "Bold"},
    "body":          {"family": "思源黑体 CN", "postscript": "SourceHanSansCN-Light", "style": "Light"},
    "bold":          {"family": "思源黑体 CN", "postscript": "SourceHanSansCN-Bold",  "style": "Bold"},
    "latin_bold":    {"family": "Source Sans 3", "postscript": "SourceSans3-Bold",    "style": "Bold"},
    "latin_regular": {"family": "Source Sans 3", "postscript": "SourceSans3-Regular", "style": "Regular"},
}

SIZE = {
    "mark": 14.0,       # 左上节号（下限 14）
    "title": 28.0,      # 主标题（规则 04 §二.2）
    "subtitle": 18.0,   # 节标签／栏首小标
    "body": 18.0,       # 正文（规则 04 §二.2）
    "note": 14.0,       # 注释（下限 14）
    "conclusion": 24.0, # 结论条
    "stat": 44.0,       # 数据条带大数字
    "chapter_no": 120.0, "chapter_title": 36.0,
    "toc_title": 40.0, "toc_chapter": 18.0, "toc_section": 14.0,
    "footer": 14.0,
}

LEADING = 1.7            # 块内行距
HAIRLINE_PT = 0.5        # 行线／表线 0.5 pt
CELL_PAD = {"x": 2.0, "y": 2.0}
CONCLUSION_PAD = {"x": 10.0, "y": 5.0}   # 形状内文字离边 ≥ 约 10 mm（规则 04 §一）
MAX_CHARS_PER_BLOCK = 110               # 正文不超过 110 字／块（规则 04 §二.20）

TOKENS = {}              # 最近一次 load_tokens() 的原文


def load_tokens(path=None):
    """读项目级令牌并刷新模块常量（页面只引用令牌）。"""
    global PAGE_W, PAGE_H, MARGIN, GRID, GUIDE_Y, COLOR, FONT, SIZE
    global LEADING, HAIRLINE_PT, CELL_PAD, CONCLUSION_PAD, MAX_CHARS_PER_BLOCK, TOKENS
    p = path or os.environ.get("AAL_TOKENS") or TOKENS_PATH
    with open(p, encoding="utf-8") as f:
        t = json.load(f)
    PAGE_W, PAGE_H = float(t["page"]["size_mm"][0]), float(t["page"]["size_mm"][1])
    MARGIN = {k: float(v) for k, v in t["page"]["margin_mm"].items()}
    GRID = {k: (int(v) if k in ("cols", "rows") else float(v))
            for k, v in t["grid"].items()}
    GUIDE_Y = {k: float(v) for k, v in t["guides_y"].items()}
    COLOR = {k: dict(v) for k, v in t["color"].items()}
    FONT = {k: dict(v) for k, v in t["font"].items()}
    SIZE = {k: float(v) for k, v in t["size"].items()}
    rule = t.get("rule", {})
    LEADING = float(rule.get("leading", LEADING))
    HAIRLINE_PT = float(rule.get("hairline_pt", HAIRLINE_PT))
    CELL_PAD = {k: float(v) for k, v in rule.get("cell_pad", CELL_PAD).items()}
    CONCLUSION_PAD = {k: float(v) for k, v in rule.get("conclusion_pad", CONCLUSION_PAD).items()}
    MAX_CHARS_PER_BLOCK = int(rule.get("max_chars_per_block", MAX_CHARS_PER_BLOCK))
    TOKENS = t
    return t


def hue_audit(tokens=None):
    """色相审计：返回 {色相: [色名]}，用于「色相不超五」。"""
    t = tokens or TOKENS
    groups = {}
    for key, c in t.get("color", {}).items():
        groups.setdefault(c.get("hue", key), []).append(c.get("name", key))
    return groups


def live_area():
    return {
        "x0": MARGIN["left"], "y0": MARGIN["top"],
        "x1": PAGE_W - MARGIN["right"], "y1": PAGE_H - MARGIN["bottom"],
        "w": PAGE_W - MARGIN["left"] - MARGIN["right"],
        "h": PAGE_H - MARGIN["top"] - MARGIN["bottom"],
    }


def col_x(index):
    return MARGIN["left"] + index * (GRID["col_w"] + GRID["col_gutter"])


def col_span_w(span):
    return span * GRID["col_w"] + (span - 1) * GRID["col_gutter"]


def row_y(index):
    return MARGIN["top"] + index * (GRID["row_h"] + GRID["row_gutter"])


def row_span_h(span):
    return span * GRID["row_h"] + (span - 1) * GRID["row_gutter"]


def cell_box(col, span, row, rows):
    x0 = col_x(col)
    y0 = row_y(row)
    return [x0, y0, x0 + col_span_w(span), y0 + row_span_h(rows)]


def vband_range(key):
    """纵向分带：按 GUIDE_Y 两条分界线切出上带／主带／下带。

    样本实测：主带 y=38→259 是图文分栏页的图框与正文栏纵向范围，
    与 4 行网格（15/83/151/219/282）不是同一套边界，故单独按分界线取。
    """
    live = live_area()
    if key == "top":
        return live["y0"], GUIDE_Y["top_band"]
    if key == "main":
        return GUIDE_Y["top_band"], GUIDE_Y["bottom_band"]
    if key == "bottom":
        return GUIDE_Y["bottom_band"], live["y1"]
    raise ValueError("未知纵向分带 %r（可用 top/main/bottom）" % key)


def to_css():
    return """
:root {
  --c-primary: %(primary)s;
  --c-secondary: %(secondary)s;
  --c-ink: %(ink)s;
  --c-gray: %(gray)s;
  --c-hair: %(hair)s;
  --c-paper: %(paper)s;
  --f-title: "%(f_title)s", sans-serif;
  --f-body: "%(f_body)s", sans-serif;
  --f-latin: "%(f_latin)s", sans-serif;
}
""" % {
        "primary": COLOR["primary"]["hex"],
        "secondary": COLOR["secondary"]["hex"],
        "ink": COLOR["ink"]["hex"],
        "gray": COLOR["gray"]["hex"],
        "hair": COLOR["hair"]["hex"],
        "paper": COLOR["paper"]["hex"],
        "f_title": FONT["title"]["family"],
        "f_body": FONT["body"]["family"],
        "f_latin": FONT["latin_bold"]["family"],
    }
