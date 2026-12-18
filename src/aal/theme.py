# -*- coding: utf-8 -*-
"""设计令牌：页面几何、色彩、字体、字号集中一处。

两种取用方式
------------
1. 显式传参（推荐）：`Tokens.load(path)` 得到一个冻结的令牌对象，
   沿调用链一路传下去，同一进程内不同项目互不干扰。
2. 模块级常量（兼容旧代码）：模块属性是「当前令牌」的代理，读取时取
   `current()` 指向的对象。旧脚本直接写 `theme.PAGE_W` 仍可用，但那是
   进程全局值，多项目并行会串——新代码不要再依赖它。

令牌文件可由环境变量 AAL_TOKENS 覆盖；Tokens.load(path) 的显式 path 优先。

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
from dataclasses import dataclass
import json
import os
import threading

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOKENS_PATH = os.path.join(PROJECT_ROOT, "inputs", "令牌", "tokens.json")

# 出厂默认值：与 inputs\令牌\tokens.json 等值，保证不传令牌时行为与历史一致。
DEFAULT_PAGE_W = 420.0
DEFAULT_PAGE_H = 297.0
DEFAULT_MARGIN = {"top": 15.0, "bottom": 15.0, "left": 20.0, "right": 15.0}
DEFAULT_GRID = {"cols": 12, "col_w": 27.5, "col_gutter": 5.0,
                "rows": 4, "row_h": 63.0, "row_gutter": 5.0}
DEFAULT_GUIDE_Y = {"top_band": 38.0, "bottom_band": 259.0}
DEFAULT_COLOR = {
    "primary":   {"name": "朱砂红", "cmyk": [0, 85, 80, 5],  "hex": "#C0392B"},
    "secondary": {"name": "墨绿",   "cmyk": [80, 30, 75, 20], "hex": "#1F5C4A"},
    "ink":       {"name": "墨黑",   "cmyk": [0, 0, 0, 85],   "hex": "#262626"},
    "gray":      {"name": "中灰",   "cmyk": [0, 0, 0, 55],   "hex": "#737373"},
    "hair":      {"name": "细线灰", "cmyk": [0, 0, 0, 35],   "hex": "#A6A6A6"},
    "paper":     {"name": "纸白",   "cmyk": [0, 0, 0, 0],    "hex": "#FFFFFF"},
}
DEFAULT_FONT = {
    "title":         {"family": "思源黑体 CN", "postscript": "SourceHanSansCN-Bold",  "style": "Bold"},
    "body":          {"family": "思源黑体 CN", "postscript": "SourceHanSansCN-Light", "style": "Light"},
    "bold":          {"family": "思源黑体 CN", "postscript": "SourceHanSansCN-Bold",  "style": "Bold"},
    "latin_bold":    {"family": "Source Sans 3", "postscript": "SourceSans3-Bold",    "style": "Bold"},
    "latin_regular": {"family": "Source Sans 3", "postscript": "SourceSans3-Regular", "style": "Regular"},
}
DEFAULT_SIZE = {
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
DEFAULT_LEADING = 1.7            # 块内行距
DEFAULT_HAIRLINE_PT = 0.5        # 行线／表线 0.5 pt
DEFAULT_CELL_PAD = {"x": 2.0, "y": 2.0}
DEFAULT_CONCLUSION_PAD = {"x": 10.0, "y": 5.0}   # 形状内文字离边 ≥ 约 10 mm（规则 04 §一）
DEFAULT_MAX_CHARS_PER_BLOCK = 110               # 正文不超过 110 字／块（规则 04 §二.20）


@dataclass(frozen=True)
class Tokens:
    """一份已加载的设计令牌；几何与排布全部由它反算，不再读模块全局。"""

    page_w: float = DEFAULT_PAGE_W
    page_h: float = DEFAULT_PAGE_H
    margin: dict = None
    grid: dict = None
    guide_y: dict = None
    color: dict = None
    font: dict = None
    size: dict = None
    leading: float = DEFAULT_LEADING
    hairline_pt: float = DEFAULT_HAIRLINE_PT
    cell_pad: dict = None
    conclusion_pad: dict = None
    max_chars_per_block: int = DEFAULT_MAX_CHARS_PER_BLOCK
    raw: dict = None
    path: str = ""

    def __post_init__(self):
        # 冻结对象用 object.__setattr__ 补默认值，避免可变默认参数共享。
        if self.margin is None:
            object.__setattr__(self, "margin", dict(DEFAULT_MARGIN))
        if self.grid is None:
            object.__setattr__(self, "grid", dict(DEFAULT_GRID))
        if self.guide_y is None:
            object.__setattr__(self, "guide_y", dict(DEFAULT_GUIDE_Y))
        if self.color is None:
            object.__setattr__(self, "color", {k: dict(v) for k, v in DEFAULT_COLOR.items()})
        if self.font is None:
            object.__setattr__(self, "font", {k: dict(v) for k, v in DEFAULT_FONT.items()})
        if self.size is None:
            object.__setattr__(self, "size", dict(DEFAULT_SIZE))
        if self.cell_pad is None:
            object.__setattr__(self, "cell_pad", dict(DEFAULT_CELL_PAD))
        if self.conclusion_pad is None:
            object.__setattr__(self, "conclusion_pad", dict(DEFAULT_CONCLUSION_PAD))
        if self.raw is None:
            object.__setattr__(self, "raw", {})

    # ------------------------------------------------------------ 构造 ----
    @classmethod
    def from_dict(cls, t, path=""):
        rule = t.get("rule", {})
        return cls(
            page_w=float(t["page"]["size_mm"][0]),
            page_h=float(t["page"]["size_mm"][1]),
            margin={k: float(v) for k, v in t["page"]["margin_mm"].items()},
            grid={k: (int(v) if k in ("cols", "rows") else float(v))
                  for k, v in t["grid"].items()},
            guide_y={k: float(v) for k, v in t["guides_y"].items()},
            color={k: dict(v) for k, v in t["color"].items()},
            font={k: dict(v) for k, v in t["font"].items()},
            size={k: float(v) for k, v in t["size"].items()},
            leading=float(rule.get("leading", DEFAULT_LEADING)),
            hairline_pt=float(rule.get("hairline_pt", DEFAULT_HAIRLINE_PT)),
            cell_pad={k: float(v) for k, v in
                      rule.get("cell_pad", DEFAULT_CELL_PAD).items()},
            conclusion_pad={k: float(v) for k, v in
                            rule.get("conclusion_pad", DEFAULT_CONCLUSION_PAD).items()},
            max_chars_per_block=int(rule.get("max_chars_per_block",
                                             DEFAULT_MAX_CHARS_PER_BLOCK)),
            raw=t, path=path,
        )

    @classmethod
    def load(cls, path=None):
        """读令牌文件；不给 path 时按 AAL_TOKENS → 默认路径。"""
        p = path or os.environ.get("AAL_TOKENS") or TOKENS_PATH
        with open(p, encoding="utf-8") as f:
            t = json.load(f)
        return cls.from_dict(t, path=p)

    # ------------------------------------------------------------ 几何 ----
    def live_area(self):
        m, w, h = self.margin, self.page_w, self.page_h
        return {
            "x0": m["left"], "y0": m["top"],
            "x1": w - m["right"], "y1": h - m["bottom"],
            "w": w - m["left"] - m["right"],
            "h": h - m["top"] - m["bottom"],
        }

    def col_x(self, index):
        return self.margin["left"] + index * (self.grid["col_w"] + self.grid["col_gutter"])

    def col_span_w(self, span):
        return span * self.grid["col_w"] + (span - 1) * self.grid["col_gutter"]

    def row_y(self, index):
        return self.margin["top"] + index * (self.grid["row_h"] + self.grid["row_gutter"])

    def row_span_h(self, span):
        return span * self.grid["row_h"] + (span - 1) * self.grid["row_gutter"]

    def cell_box(self, col, span, row, rows):
        x0 = self.col_x(col)
        y0 = self.row_y(row)
        return [x0, y0, x0 + self.col_span_w(span), y0 + self.row_span_h(rows)]

    def vband_range(self, key):
        """纵向分带：按 guide_y 两条分界线切出上带／主带／下带。

        样本实测：主带 y=38→259 是图文分栏页的图框与正文栏纵向范围，
        与 4 行网格（15/83/151/219/282）不是同一套边界，故单独按分界线取。
        """
        live = self.live_area()
        if key == "top":
            return live["y0"], self.guide_y["top_band"]
        if key == "main":
            return self.guide_y["top_band"], self.guide_y["bottom_band"]
        if key == "bottom":
            return self.guide_y["bottom_band"], live["y1"]
        raise ValueError("未知纵向分带 %r（可用 top/main/bottom）" % key)

    def hue_audit(self):
        """色相审计：返回 {色相: [色名]}，用于「色相不超五」。"""
        groups = {}
        for key, c in self.color.items():
            groups.setdefault(c.get("hue", key), []).append(c.get("name", key))
        return groups

    def to_css(self):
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
            "primary": self.color["primary"]["hex"],
            "secondary": self.color["secondary"]["hex"],
            "ink": self.color["ink"]["hex"],
            "gray": self.color["gray"]["hex"],
            "hair": self.color["hair"]["hex"],
            "paper": self.color["paper"]["hex"],
            "f_title": self.font["title"]["family"],
            "f_body": self.font["body"]["family"],
            "f_latin": self.font["latin_bold"]["family"],
        }


# ---------------------------------------------------------------- 当前令牌 ----
_LOCAL = threading.local()


def default_tokens():
    """不读文件、直接给出出厂默认令牌（与 tokens.json 等值）。"""
    return Tokens()


def current():
    """当前线程的令牌；未设置时为出厂默认。"""
    t = getattr(_LOCAL, "tokens", None)
    if t is None:
        t = Tokens()
        _LOCAL.tokens = t
    return t


def use(tokens):
    """把 tokens 设为当前线程的令牌，返回它；传 None 则回到出厂默认。"""
    _LOCAL.tokens = tokens if tokens is not None else Tokens()
    return _LOCAL.tokens


def load_tokens(path=None):
    """读令牌文件并设为当前令牌（兼容旧调用），返回 Tokens 对象。"""
    return use(Tokens.load(path))


# ------------------------------------------------------- 模块级兼容代理 ----
# 旧代码写 theme.PAGE_W 时按「当前令牌」取值；多项目并行须改用显式传参。
def __getattr__(name):
    _MAP = {
        "PAGE_W": lambda t: t.page_w,
        "PAGE_H": lambda t: t.page_h,
        "MARGIN": lambda t: t.margin,
        "GRID": lambda t: t.grid,
        "GUIDE_Y": lambda t: t.guide_y,
        "COLOR": lambda t: t.color,
        "FONT": lambda t: t.font,
        "SIZE": lambda t: t.size,
        "LEADING": lambda t: t.leading,
        "HAIRLINE_PT": lambda t: t.hairline_pt,
        "CELL_PAD": lambda t: t.cell_pad,
        "CONCLUSION_PAD": lambda t: t.conclusion_pad,
        "MAX_CHARS_PER_BLOCK": lambda t: t.max_chars_per_block,
        "TOKENS": lambda t: t.raw,
    }
    if name in _MAP:
        return _MAP[name](current())
    raise AttributeError("module %r has no attribute %r" % (__name__, name))


def live_area():
    return current().live_area()


def col_x(index):
    return current().col_x(index)


def col_span_w(span):
    return current().col_span_w(span)


def row_y(index):
    return current().row_y(index)


def row_span_h(span):
    return current().row_span_h(span)


def cell_box(col, span, row, rows):
    return current().cell_box(col, span, row, rows)


def vband_range(key):
    return current().vband_range(key)


def hue_audit(tokens=None):
    """色相审计：传 Tokens 或原始字典均可，缺省用当前令牌。"""
    if isinstance(tokens, Tokens):
        return tokens.hue_audit()
    if isinstance(tokens, dict):
        return Tokens.from_dict(tokens).hue_audit()
    return current().hue_audit()


def to_css():
    return current().to_css()
