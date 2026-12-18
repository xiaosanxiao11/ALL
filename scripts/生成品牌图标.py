# -*- coding: utf-8 -*-
r"""AAL 品牌图标概念稿生成器（v0.2.0 品牌项）。

首轮三套 AAL 字母并列概念，同一份几何定义同时输出 SVG 与 PNG：
    A 原色字组：纸底，朱红 A ／靛蓝 A ／墨黑 L
    B 墨底原色：墨底，纸白 A ／朱红 A ／明黄 L ＋靛蓝基线
    C 圆场构成：纸底，明黄圆场 ＋ 墨黑 A ／朱红 A ／靛蓝 L ＋ 墨线

第二轮「共享横线」（用户 2026-12-17 草图）：L 的横脚同时充当两个 A 的短横，
一条连续横线贯穿三字母；A 只保留∨形两腿，短横由 L 提供。同一结构试三种风格：
    D1 纸底共享横线：纸底，朱红 A ／靛蓝 A ／墨黑 L
    D2 墨底共享横线：墨底，纸白 A ／朱红 A ／明黄 L
    D3 圆场共享横线：纸底，明黄圆场 ＋ 墨黑 A ／朱红 A ／靛蓝 L

第三轮 D2b 修订（用户 2026-12-17 反馈）：沿用 D2 墨底配色；AA 收窄，
绘制顺序改为 L→A→A，明黄横脚被两 A 覆盖，右端藏在第二 A 的右腿内。

第四轮 D2c 修订：L 加粗约 15%，A 加粗约 8%，整组再收窄约 15%；
横脚右端从第二 A 右腿外沿露出约 15 px。

定稿应用图标（2026-12-18）：D2c 图形外加 56 px 明黄亮框，供窗口、
任务栏、桌面快捷方式使用；D2c 无框原稿保留在概念稿中。

本分支 `variant/light` 另保留明亮配色适配：D2c 同几何，纸底，朱红 A、
靛蓝 A、墨黑 L；输出到 assets\brand\light\，不改主分支的墨底应用图标。

配色取 style-atlas「包豪斯几何」主题（Bauhaus）：
    paper #F5F0E5 ／ ink #161616 ／ red #E63B2E ／ blue #1E55A5 ／ yellow #F2C230
    来源：https://github.com/weepwood/style-atlas `src/data/extraStyles.ts`（2026-12-17 查）
    仅借用配色与几何构成方法；图标为 AAL 自绘。

用法：
    python scripts\生成品牌图标.py
输出：assets\brand\concepts\ 下各概念的 .svg|png、
      对比预览.png（首轮三选一）、对比预览-共享横线.png（共享横线三风格）、
      对比预览-D2修订.png（D2 原稿与 D2b 修订对比）、
      对比预览-D2c修订.png（D2b 与 D2c 修订对比）；
      assets\brand\final\ 下 AAL 定稿 .svg／多尺寸 .png／多帧 .ico；
      assets\brand\light\ 下 AAL-light 明亮配色 .svg／多尺寸 .png／多帧 .ico
"""
import os
import struct

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTDIR = os.path.join(ROOT, "assets", "brand", "concepts")
FINALDIR = os.path.join(ROOT, "assets", "brand", "final")
LIGHTDIR = os.path.join(ROOT, "assets", "brand", "light")

SIZE = 1024
SS = 4
PAPER = "#F5F0E5"
INK = "#161616"
RED = "#E63B2E"
BLUE = "#1E55A5"
YELLOW = "#F2C230"


def _rgba(hex_color):
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 255)


def _num(v):
    s = "%.2f" % float(v)
    return s.rstrip("0").rstrip(".")


# ------------------------------------------------------------------ 字形几何 --
def a_shapes(x, top, h):
    """几何大写 A：梯形外廓挖去上部字怀与下部开口，笔画平头、无曲线。"""
    w = 0.74 * h
    a_top = 0.135 * h
    leg_t = 0.11 * h
    u_apex = h * (1 - (leg_t - a_top / 2) / (w / 2 - a_top / 2))
    u_cb = 0.28 * h          # 横笔下缘（距底）
    u_ct = 0.42 * h          # 横笔上缘（距底）
    cx = x + w / 2

    def outer_half(u):
        return a_top / 2 + (w / 2 - a_top / 2) * (h - u) / h

    def inner_half(u):
        return outer_half(u) - leg_t

    y = lambda u: top + h - u                               # noqa: E731
    outer = [(cx - a_top / 2, top), (cx + a_top / 2, top),
             (x + w, top + h), (x, top + h)]
    counter = [(cx, y(u_apex)), (cx + inner_half(u_ct), y(u_ct)),
               (cx - inner_half(u_ct), y(u_ct))]
    aperture = [(cx - inner_half(u_cb), y(u_cb)), (cx + inner_half(u_cb), y(u_cb)),
                (cx + inner_half(0), y(0)), (cx - inner_half(0), y(0))]
    return {"add": [outer], "cut": [counter, aperture]}


def l_shapes(x, top, h):
    """几何大写 L：竖笔与横脚为两个垂直矩形。"""
    w = 0.56 * h
    stem = 0.155 * h
    foot = 0.145 * h
    return {"add": [
        [(x, top), (x + stem, top), (x + stem, top + h), (x, top + h)],
        [(x, top + h - foot), (x + w, top + h - foot), (x + w, top + h), (x, top + h)],
    ], "cut": []}


def a_legs_shapes(x, top, h, w=340.0, top_w=64.0, leg_t=66.0):
    """共享横线用的 A：只有两腿，无自带短横；短横由 L 的横脚提供。

    外廓为平顶梯形；挖去底边向上的内三角，剩余左右两条斜腿。
    top_w 顶点平宽，leg_t 腿的水平厚度（均 px，以 1024 画布计）。
    """
    cx = x + w / 2
    outer = [(cx - top_w / 2, top), (cx + top_w / 2, top),
             (x + w, top + h), (x, top + h)]
    p_apex = (leg_t - top_w / 2) / ((w - top_w) / 2)
    inner = [(cx, top + p_apex * h),
             (x + leg_t, top + h), (x + w - leg_t, top + h)]
    return {"add": [outer], "cut": [inner]}


def l_shared_shapes(stem_x, stem_top, stem_w, bar_top, bar_bottom, bar_right):
    """共享横线用的 L：竖笔＋横脚；横脚从竖笔左边起，向右穿过两个 A。"""
    return {"add": [
        [(stem_x, stem_top), (stem_x + stem_w, stem_top),
         (stem_x + stem_w, bar_bottom), (stem_x, bar_bottom)],
        [(stem_x, bar_top), (bar_right, bar_top), (bar_right, bar_bottom),
         (stem_x, bar_bottom)],
    ], "cut": []}


def _layout(h=410.0, top=None, gap=0.10):
    w_a = 0.74 * h
    w_l = 0.56 * h
    g = gap * h
    total = 2 * w_a + w_l + 2 * g
    x0 = (SIZE - total) / 2
    if top is None:
        top = (SIZE - h) / 2
    return x0, top, h, g


# ------------------------------------------------------------------ 场景定义 --
def scene_a():
    x0, top, h, g = _layout()
    w_a = 0.74 * h
    return PAPER, [
        ("glyph", a_shapes(x0, top, h), RED),
        ("glyph", a_shapes(x0 + w_a + g, top, h), BLUE),
        ("glyph", l_shapes(x0 + 2 * (w_a + g), top, h), INK),
    ]


def scene_b():
    x0, top, h, g = _layout()
    w_a, w_l = 0.74 * h, 0.56 * h
    rule_y = top + h + 0.095 * h
    return INK, [
        ("rect", x0, rule_y, x0 + 2 * w_a + w_l + 2 * g, rule_y + 0.035 * h, BLUE),
        ("glyph", a_shapes(x0, top, h), PAPER),
        ("glyph", a_shapes(x0 + w_a + g, top, h), RED),
        ("glyph", l_shapes(x0 + 2 * (w_a + g), top, h), YELLOW),
    ]


def scene_c():
    x0, top, h, g = _layout(h=392.0, gap=0.105)
    w_a, w_l = 0.74 * h, 0.56 * h
    cx = x0 + w_a + g + w_a / 2
    return PAPER, [
        ("circle", cx + 0.05 * h, top + 0.12 * h, 0.62 * h, YELLOW),
        ("glyph", a_shapes(x0, top, h), INK),
        ("glyph", a_shapes(x0 + w_a + g, top, h), RED),
        ("glyph", l_shapes(x0 + 2 * (w_a + g), top, h), BLUE),
        ("rect", x0, top + h + 0.06 * h, x0 + 2 * w_a + w_l + 2 * g,
         top + h + 0.06 * h + 0.012 * h, INK),
    ]


# 共享横线几何：两个 A 并排，L 竖笔在左，横脚一条贯穿并压在 A 腿之上
SHARED_H = 520.0
SHARED_TOP = 298.0
SHARED_C1 = 370.0
SHARED_SEP = 374.0
SHARED_W = 340.0
BAR_TOP = 620.0
BAR_BOTTOM = 694.0
STEM_X = 106.0
STEM_W = 74.0
STEM_TOP = 212.0
BAR_RIGHT = 920.0


def _shared_l():
    return l_shared_shapes(STEM_X, STEM_TOP, STEM_W, BAR_TOP, BAR_BOTTOM, BAR_RIGHT)


def _shared_a1():
    return a_legs_shapes(SHARED_C1 - SHARED_W / 2, SHARED_TOP, SHARED_H, SHARED_W)


def _shared_a2():
    return a_legs_shapes(SHARED_C1 + SHARED_SEP - SHARED_W / 2, SHARED_TOP, SHARED_H, SHARED_W)


def scene_d1():
    return PAPER, [
        ("glyph", _shared_a1(), RED),
        ("glyph", _shared_a2(), BLUE),
        ("glyph", _shared_l(), INK),
    ]


def scene_d2():
    return INK, [
        ("glyph", _shared_a1(), PAPER),
        ("glyph", _shared_a2(), RED),
        ("glyph", _shared_l(), YELLOW),
    ]


def scene_d3():
    return PAPER, [
        ("circle", 760.0, 430.0, 250.0, YELLOW),
        ("glyph", _shared_a1(), INK),
        ("glyph", _shared_a2(), RED),
        ("glyph", _shared_l(), BLUE),
    ]


# D2b 修订：墨底原色不改；AA 收窄，L 的横脚退到两 A 后面并被 A 腿遮挡
D2B_TOP = 298.0
D2B_H = 520.0
D2B_W = 300.0
D2B_TOP_W = 58.0
D2B_LEG_T = 60.0
D2B_GAP = 30.0
D2B_STEM_W = 74.0
D2B_STEM_GAP = 20.0
D2B_STEM_TOP = 212.0
D2B_BAR_TOP = 620.0
D2B_BAR_BOTTOM = 694.0
D2B_TOTAL_W = D2B_STEM_W + D2B_STEM_GAP + 2 * D2B_W + D2B_GAP
D2B_X0 = (SIZE - D2B_TOTAL_W) / 2
D2B_STEM_X = D2B_X0
D2B_A1_X = D2B_STEM_X + D2B_STEM_W + D2B_STEM_GAP
D2B_A2_X = D2B_A1_X + D2B_W + D2B_GAP


def _d2b_bar_right():
    """横脚右端取在第二 A 右腿内：上缘不超过外沿、下缘不低于内沿。"""
    cx = D2B_A2_X + D2B_W / 2
    slope = (D2B_W - D2B_TOP_W) / (2 * D2B_H)
    half_top = D2B_TOP_W / 2 + slope * (D2B_BAR_TOP - D2B_TOP)
    half_bottom = D2B_TOP_W / 2 + slope * (D2B_BAR_BOTTOM - D2B_TOP)
    inner_at_bottom = cx + half_bottom - D2B_LEG_T
    outer_at_top = cx + half_top
    return (inner_at_bottom + outer_at_top) / 2


def _d2b_l():
    return l_shared_shapes(D2B_STEM_X, D2B_STEM_TOP, D2B_STEM_W,
                           D2B_BAR_TOP, D2B_BAR_BOTTOM, _d2b_bar_right())


def _d2b_a1():
    return a_legs_shapes(D2B_A1_X, D2B_TOP, D2B_H, D2B_W, D2B_TOP_W, D2B_LEG_T)


def _d2b_a2():
    return a_legs_shapes(D2B_A2_X, D2B_TOP, D2B_H, D2B_W, D2B_TOP_W, D2B_LEG_T)


def scene_d2b():
    # 先画 L，再画两个 A：横脚从属于 A，不再压在 A 腿上面
    return INK, [
        ("glyph", _d2b_l(), YELLOW),
        ("glyph", _d2b_a1(), PAPER),
        ("glyph", _d2b_a2(), RED),
    ]


# D2c 修订：D2b 的配色与层级不变，L、A 分别加粗，整组继续收窄
D2C_TOP = 298.0
D2C_H = 520.0
D2C_W = 248.5
D2C_TOP_W = 63.0
D2C_LEG_T = 65.0
D2C_GAP = 22.0
D2C_STEM_W = 85.0
D2C_STEM_GAP = 12.0
D2C_STEM_TOP = 212.0
D2C_TOTAL_W = D2C_STEM_W + D2C_STEM_GAP + 2 * D2C_W + D2C_GAP
D2C_X0 = (SIZE - D2C_TOTAL_W) / 2
D2C_STEM_X = D2C_X0
D2C_A1_X = D2C_STEM_X + D2C_STEM_W + D2C_STEM_GAP
D2C_A2_X = D2C_A1_X + D2C_W + D2C_GAP
D2C_BAR_CENTER_Y = 657.0
D2C_BAR_TOP = D2C_BAR_CENTER_Y - D2C_STEM_W / 2
D2C_BAR_BOTTOM = D2C_BAR_CENTER_Y + D2C_STEM_W / 2
D2C_BAR_OVERHANG = 15.0


def _d2c_bar_right():
    """横脚右端在横脚下缘处超出第二 A 右腿外沿 15 px。"""
    cx = D2C_A2_X + D2C_W / 2
    slope = (D2C_W - D2C_TOP_W) / (2 * D2C_H)
    leg_outer_at_bottom = cx + D2C_TOP_W / 2 + slope * (D2C_BAR_BOTTOM - D2C_TOP)
    return leg_outer_at_bottom + D2C_BAR_OVERHANG


def _d2c_l():
    return l_shared_shapes(D2C_STEM_X, D2C_STEM_TOP, D2C_STEM_W,
                           D2C_BAR_TOP, D2C_BAR_BOTTOM, _d2c_bar_right())


def _d2c_a1():
    return a_legs_shapes(D2C_A1_X, D2C_TOP, D2C_H, D2C_W, D2C_TOP_W, D2C_LEG_T)


def _d2c_a2():
    return a_legs_shapes(D2C_A2_X, D2C_TOP, D2C_H, D2C_W, D2C_TOP_W, D2C_LEG_T)


def scene_d2c():
    return INK, [
        ("glyph", _d2c_l(), YELLOW),
        ("glyph", _d2c_a1(), PAPER),
        ("glyph", _d2c_a2(), RED),
    ]


# 应用图标：D2c 外加明黄亮框，解决深底与任务栏深色背景混在一起的问题
APP_ICON_FRAME = 56.0


def scene_app_icon():
    _, ops = scene_d2c()
    return YELLOW, [
        ("rect", APP_ICON_FRAME, APP_ICON_FRAME,
         SIZE - APP_ICON_FRAME, SIZE - APP_ICON_FRAME, INK),
    ] + ops


def scene_d2c_light():
    """明亮配色适配：D2c 同几何，纸底原色（纸底、朱红 A、靛蓝 A、墨黑 L）。"""
    return PAPER, [
        ("glyph", _d2c_l(), INK),
        ("glyph", _d2c_a1(), RED),
        ("glyph", _d2c_a2(), BLUE),
    ]


CONCEPTS = [
    ("A_原色字组", "A · 原色字组", "纸底｜朱红 · 靛蓝 · 墨黑", scene_a),
    ("B_墨底原色", "B · 墨底原色", "墨底｜纸白 · 朱红 · 明黄 · 靛蓝线", scene_b),
    ("C_圆场构成", "C · 圆场构成", "纸底｜明黄圆场 · 墨黑 A · 朱红 A · 靛蓝 L", scene_c),
]

SHARED_CONCEPTS = [
    ("D1_纸底共享横线", "D1 · 纸底共享横线", "纸底｜朱红 A · 靛蓝 A · 墨黑 L", scene_d1),
    ("D2_墨底共享横线", "D2 · 墨底共享横线", "墨底｜纸白 A · 朱红 A · 明黄 L", scene_d2),
    ("D3_圆场共享横线", "D3 · 圆场共享横线", "纸底｜明黄圆 · 墨 A · 朱红 A · 靛蓝 L", scene_d3),
]


# ------------------------------------------------------------------ 光栅输出 --
class Tile:
    def __init__(self, bg):
        self.im = Image.new("RGBA", (SIZE * SS, SIZE * SS), _rgba(bg))

    def _p(self, pts):
        return [(int(round(x * SS)), int(round(y * SS))) for x, y in pts]

    def poly(self, pts, color):
        ImageDraw.Draw(self.im).polygon(self._p(pts), fill=_rgba(color))

    def rect(self, x0, y0, x1, y1, color):
        self.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], color)

    def circle(self, cx, cy, r, color):
        ImageDraw.Draw(self.im).ellipse(
            [int((cx - r) * SS), int((cy - r) * SS),
             int((cx + r) * SS), int((cy + r) * SS)], fill=_rgba(color))

    def glyph(self, shapes, color):
        mask = Image.new("L", self.im.size, 0)
        md = ImageDraw.Draw(mask)
        for pts in shapes["add"]:
            md.polygon(self._p(pts), fill=255)
        for pts in shapes["cut"]:
            md.polygon(self._p(pts), fill=0)
        self.im.paste(Image.new("RGBA", self.im.size, _rgba(color)), (0, 0), mask)


def draw_raster(bg, ops):
    tile = Tile(bg)
    for op in ops:
        kind = op[0]
        if kind == "rect":
            tile.rect(*op[1:])
        elif kind == "circle":
            tile.circle(*op[1:])
        elif kind == "glyph":
            tile.glyph(op[1], op[2])
    return tile.im.resize((SIZE, SIZE), Image.Resampling.LANCZOS)


# -------------------------------------------------------------------- SVG 输出 --
def _poly_d(pts):
    return "M " + " L ".join("%s,%s" % (_num(x), _num(y)) for x, y in pts) + " Z"


def draw_svg(bg, ops, title="AAL icon concept"):
    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">'
        % (SIZE, SIZE, SIZE, SIZE),
        "  <title>%s</title>" % title,
        '  <rect width="%d" height="%d" fill="%s"/>' % (SIZE, SIZE, bg),
    ]
    for op in ops:
        kind = op[0]
        if kind == "rect":
            x0, y0, x1, y1, color = op[1:]
            lines.append('  <rect x="%s" y="%s" width="%s" height="%s" fill="%s"/>'
                         % (_num(x0), _num(y0), _num(x1 - x0), _num(y1 - y0), color))
        elif kind == "circle":
            cx, cy, r, color = op[1:]
            lines.append('  <circle cx="%s" cy="%s" r="%s" fill="%s"/>'
                         % (_num(cx), _num(cy), _num(r), color))
        elif kind == "glyph":
            shapes, color = op[1], op[2]
            if shapes["cut"]:
                d = " ".join(_poly_d(p) for p in shapes["add"] + shapes["cut"])
                lines.append('  <path d="%s" fill="%s" fill-rule="evenodd"/>' % (d, color))
            else:
                for pts in shapes["add"]:
                    lines.append('  <path d="%s" fill="%s"/>' % (_poly_d(pts), color))
    lines.append("</svg>")
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ 对比预览 --
def _font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def contact_sheet(rendered, filename="对比预览.png", title="AAL 图标概念稿",
                  meta="三选一｜包豪斯几何 · AAL 字母组合｜2026-12-17"):
    """rendered: [(key, title, desc, RGBA main)] -> path."""
    width, pad, gap = 1600, 56, 24
    cols = max(1, len(rendered))
    col_w = (width - 2 * pad - (cols - 1) * gap) // cols
    icon_y = 128
    height = icon_y + col_w + 378
    sheet = Image.new("RGBA", (width, height), (232, 227, 214, 255))
    d = ImageDraw.Draw(sheet)
    bold = r"C:\Windows\Fonts\msyhbd.ttc"
    regular = r"C:\Windows\Fonts\msyh.ttc"
    f_title = _font(bold, 44)
    f_meta = _font(regular, 23)
    f_label = _font(bold, 31)
    f_desc = _font(regular, 22)
    f_small = _font(regular, 20)
    d.text((pad, 42), title, font=f_title, fill=(22, 22, 22, 255))
    tw = d.textlength(meta, font=f_meta)
    d.text((width - pad - tw, 58), meta, font=f_meta, fill=(95, 90, 81, 255))
    sizes = (128, 64, 48, 32, 24, 16)
    for i, (_key, title, desc, main) in enumerate(rendered):
        x = pad + i * (col_w + gap)
        main_resized = main.resize((col_w, col_w), Image.Resampling.LANCZOS)
        sheet.alpha_composite(main_resized, (x, icon_y))
        d = ImageDraw.Draw(sheet)
        d.text((x + 2, icon_y + col_w + 20), title, font=f_label, fill=(22, 22, 22, 255))
        d.text((x + 2, icon_y + col_w + 64), desc, font=f_desc, fill=(95, 90, 81, 255))
        strip_y = icon_y + col_w + 116
        d.text((x + 2, strip_y), "小尺寸检验 128 → 16 px", font=f_small,
               fill=(95, 90, 81, 255))
        gap_small = 12
        total = sum(sizes) + gap_small * (len(sizes) - 1)
        sx = x + (col_w - total) // 2
        for sz in sizes:
            small = main.resize((sz, sz), Image.Resampling.LANCZOS)
            sheet.alpha_composite(small, (sx, strip_y + 40 + (128 - sz)))
            sx += sz + gap_small
    out = os.path.join(OUTDIR, filename)
    sheet.convert("RGB").save(out)
    return out


def emit_concept(key, scene_fn):
    """写出一套概念的 SVG／PNG，并返回 1024 画布的 RGBA 图。"""
    bg, ops = scene_fn()
    with open(os.path.join(OUTDIR, key + ".svg"), "w", encoding="utf-8",
              newline="\n") as f:
        f.write(draw_svg(bg, ops))
    im = draw_raster(bg, ops)
    im.save(os.path.join(OUTDIR, key + ".png"))
    print("生成", key + ".svg / .png")
    return im


def export_icon_set(outdir, scene_fn, name):
    """导出：SVG 母版、1024 与多尺寸 PNG、Windows 多帧 ICO。"""
    os.makedirs(outdir, exist_ok=True)
    bg, ops = scene_fn()
    svg_path = os.path.join(outdir, name + ".svg")
    with open(svg_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(draw_svg(bg, ops, title=name))
    master = draw_raster(bg, ops)
    master.save(os.path.join(outdir, name + "-1024.png"))
    for size in (256, 128, 64, 48, 32, 24, 16):
        master.resize((size, size), Image.Resampling.LANCZOS).save(
            os.path.join(outdir, "%s-%d.png" % (name, size)))
    ico_path = os.path.join(outdir, name + ".ico")
    master.save(ico_path, format="ICO",
                bitmap_format="bmp",
                sizes=[(16, 16), (24, 24), (32, 32), (48, 48),
                       (64, 64), (128, 128), (256, 256)])
    # Pillow 写出的 ICO 目录项 wPlanes=0；按 ICO 常规写入 1。
    with open(ico_path, "rb+") as f:
        data = bytearray(f.read())
        for i in range(struct.unpack_from("<H", data, 4)[0]):
            struct.pack_into("<H", data, 6 + i * 16 + 4, 1)
        f.seek(0)
        f.write(data)
        f.truncate()
    print("生成", os.path.join(outdir, name + ".svg／*.png／.ico"))
    return ico_path


def export_final_icon(outdir=FINALDIR, scene_fn=scene_app_icon, name="AAL"):
    """导出主分支的定稿应用图标。"""
    return export_icon_set(outdir, scene_fn, name)


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    for group, filename, title, meta in (
        (CONCEPTS, "对比预览.png", "AAL 图标概念稿 · 首轮",
         "三选一｜包豪斯几何 · AAL 字母组合｜2026-12-17"),
        (SHARED_CONCEPTS, "对比预览-共享横线.png", "AAL 图标 · 共享横线",
         "用户草图演化｜L 横脚兼作两 A 短横 · 三种风格｜2026-12-17"),
    ):
        rendered = []
        for key, label, desc, scene_fn in group:
            im = emit_concept(key, scene_fn)
            rendered.append((key, label, desc, im))
        print("生成", contact_sheet(rendered, filename, title, meta))

    d2_old = emit_concept("D2_墨底共享横线", scene_d2)
    d2b_new = emit_concept("D2b_墨底压窄", scene_d2b)
    print("生成", contact_sheet(
        [
            ("D2_墨底共享横线", "D2 · 墨底共享横线（原）",
             "墨底｜纸白 A · 朱红 A · 明黄 L｜A 宽 340 · 整体宽 814", d2_old),
            ("D2b_墨底压窄", "D2b · 墨底压窄（修订）",
             "墨底｜纸白 A · 朱红 A · 明黄 L｜A 宽 300 · 整体宽 724", d2b_new),
        ],
        "对比预览-D2修订.png",
        "AAL 图标 · D2 压窄修订",
        "用户反馈｜AA 收窄 · L 退至 A 后｜2026-12-17",
    ))

    d2b_old = emit_concept("D2b_墨底压窄", scene_d2b)
    d2c_new = emit_concept("D2c_墨底加粗收窄", scene_d2c)
    print("生成", contact_sheet(
        [
            ("D2b_墨底压窄", "D2b · 墨底压窄（上轮）",
             "墨底｜纸白 A · 朱红 A · 明黄 L｜L 厚 74 · A 腿厚 60 · 全宽 724", d2b_old),
            ("D2c_墨底加粗收窄", "D2c · 墨底加粗收窄",
             "墨底｜纸白 A · 朱红 A · 明黄 L｜L 厚 85 · A 腿厚 65 · 全宽 616", d2c_new),
        ],
        "对比预览-D2c修订.png",
        "AAL 图标 · D2c 加粗与收窄",
        "用户反馈｜L 加粗 15% · A 加粗 8% · 整组宽 616｜2026-12-17",
    ))
    export_final_icon()
    export_icon_set(LIGHTDIR, scene_d2c_light, "AAL-light")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
