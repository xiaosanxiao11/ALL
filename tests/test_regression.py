# -*- coding: utf-8 -*-
"""回归测试：锁定 M1～M4 已验收的判据。

运行：
    python -m pytest tests -q

约定：只读既有产物与输入，不生成新件、不改输入件。
"""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from aal import annotate, docdoc, pagespec, preview, theme  # noqa: E402

SPEC_M1 = os.path.join(ROOT, "inputs", "页规格", "spec-m1.json")
SPEC_CH1 = os.path.join(ROOT, "inputs", "页规格", "spec-ch1.json")
SPEC_CH2_B = os.path.join(ROOT, "inputs", "页规格", "spec-ch2-B.json")
TOKENS = os.path.join(ROOT, "inputs", "令牌", "tokens.json")
OUTLINE_FULL = os.path.join(ROOT, "inputs", "样本_滨海新区中试基地", "00_目录大纲.md")
OUTLINE_CH1 = os.path.join(ROOT, "outputs", "M4验收", "目录大纲-第1章.md")
OUTLINE_CH2 = os.path.join(ROOT, "outputs", "M6通用性", "目录大纲-第2章.md")
M4_DIR = os.path.join(ROOT, "outputs", "M4验收")
M6_DIR = os.path.join(ROOT, "outputs", "M6通用性")


def _require_artifact(path):
    if not os.path.isfile(path):
        pytest.fail("缺验收产物：%s（先重跑对应链路，不能静默跳过）" % path)


@pytest.fixture(scope="module", autouse=True)
def load_theme():
    theme.load_tokens()


@pytest.fixture(scope="module")
def tk():
    """显式令牌：本文件断言一律走它，不依赖 theme 的进程全局值。"""
    return theme.Tokens.load(TOKENS)


# ------------------------------------------------------------------ 令牌 ----
def test_tokens_file_exists():
    assert os.path.exists(TOKENS)


def test_theme_geometry(tk):
    """几何沿用样本实测：A3 横版、边距 15/15/20/15。"""
    assert tk.page_w == 420
    assert tk.page_h == 297
    assert tk.margin["top"] == 15
    assert tk.margin["bottom"] == 15
    assert tk.margin["left"] == 20
    assert tk.margin["right"] == 15
    live = tk.live_area()
    assert live["w"] == pytest.approx(385, abs=0.01)
    assert live["h"] == pytest.approx(267, abs=0.01)


def test_theme_colors_cmyk(tk):
    """主色朱砂红与墨绿的 CMYK 值与已定方案一致。"""
    assert tk.color["primary"]["cmyk"] == pytest.approx([0, 85, 80, 5], abs=0.01)
    assert tk.color["secondary"]["cmyk"] == pytest.approx([80, 30, 75, 20], abs=0.01)


def test_hue_families(tk):
    """色相审计：颜色归入红／绿／灰阶三族，且主色在红族、配色在绿族。"""
    fam = tk.hue_audit()
    assert set(fam.keys()) == {"红", "绿", "灰阶"}
    assert tk.color["primary"]["name"] in fam["红"]
    assert tk.color["secondary"]["name"] in fam["绿"]


# ------------------------------------------------------------------ 页规格 ----
def test_spec_m1_loads():
    spec = pagespec.load(SPEC_M1)
    assert len(spec["sheets"]) == 2
    assert [s["id"] for s in spec["sheets"]] == ["A-01", "A-02"]


def test_spec_ch1_covers_all_sections():
    """M4 判据：第 1 章 8 节各一页。"""
    spec = pagespec.load(SPEC_CH1)
    secs = [s["section"] for s in spec["sheets"]]
    assert secs == ["1.%d" % i for i in range(1, 9)]
    assert len(spec["sheets"]) == 8


def test_resolve_blocks():
    """页型 A：band + 3 panel + conclusion，共 5 块。"""
    spec = pagespec.load(SPEC_M1)
    resolved = pagespec.resolve(spec)
    for pg in resolved:
        roles = [b["role"] for b in pg["blocks"]]
        assert roles == ["band", "panel", "panel", "panel", "conclusion"]


def test_conclusion_box_is_absolute():
    """回归：结论项 box 必须是页内绝对坐标，不能是相对块坐标。"""
    spec = pagespec.load(SPEC_M1)
    resolved = pagespec.resolve(spec)
    for pg in resolved:
        concl = [b for b in pg["blocks"] if b["role"] == "conclusion"][0]
        box = concl["items"][0]["box"]
        # 绝对坐标的 y 必须落在页面下半部（结论带 y≈219 起）
        assert box[1] > 200, "结论项 y=%r 疑为相对坐标" % box[1]


# ------------------------------------------------------------------ 版式系统 ----
def test_outline_parse():
    outline = docdoc.parse_outline(OUTLINE_FULL)
    assert len(outline["chapters"]) == 13
    assert sum(len(c["sections"]) for c in outline["chapters"]) == 66


def test_toc_page_numbers():
    """目录页码回填：节号→页序，且为整数递增。"""
    outline = docdoc.parse_outline(OUTLINE_CH1)
    spec = pagespec.load(SPEC_CH1)
    built = docdoc.build(spec, outline, with_page_numbers=True)
    toc = built["pages"][0]
    nums = [b["text"] for b in toc["blocks"] if b["role"] == "toc_page_no"]
    assert nums == [str(i) for i in range(3, 11)]


def test_build_page_order():
    """文档结构：目录 1＋章隔页 1＋正文 8。"""
    outline = docdoc.parse_outline(OUTLINE_CH1)
    spec = pagespec.load(SPEC_CH1)
    built = docdoc.build(spec, outline, with_page_numbers=True)
    types = [p["page_type"] for p in built["pages"]]
    assert types.count("toc") == 1
    assert types.count("chapter_page") == 1
    assert types.count("content") == 8


def test_audit_passes():
    outline = docdoc.parse_outline(OUTLINE_CH1)
    spec = pagespec.load(SPEC_CH1)
    built = docdoc.build(spec, outline, with_page_numbers=True)
    check = docdoc.audit(built, outline)
    assert check["ok"], check["fail"]


def test_corner_three_items():
    """角标三件：节号／节名／章名。"""
    c = docdoc.corner_of("1.2", "行业趋势", 1, "总体认识与建设定位")
    assert set(c.keys()) == {"section_no", "section_name", "chapter_name"}
    assert c["section_no"]["text"] == "1.2"
    assert "第一章" in c["chapter_name"]["text"]


# ------------------------------------------------------------------ M4 产物 ----
def test_m4_readback_zero_overflow():
    _require_artifact(os.path.join(M4_DIR, "回读.json"))
    back = json.load(open(os.path.join(M4_DIR, "回读.json"), encoding="utf-8"))
    assert back["pageCount"] == 10
    assert back["linkCount"] == 0
    ov = sum(1 for p in back["pages"] for t in p["texts"] if t["overflows"])
    assert ov == 0


def test_m4_styles_named():
    _require_artifact(os.path.join(M4_DIR, "回读.json"))
    back = json.load(open(os.path.join(M4_DIR, "回读.json"), encoding="utf-8"))
    builtin = {"[无段落样式]", "[基本段落]"}
    bad = [s["name"] for s in back["styles"]
           if not s["name"].startswith("AAL/") and s["name"] not in builtin]
    assert not bad, bad


def test_m4_data_matches_readback():
    """出件数据项数与回读文本项数一致。"""
    _require_artifact(os.path.join(M4_DIR, "回读.json"))
    _require_artifact(os.path.join(M4_DIR, "出件数据.json"))
    data = json.load(open(os.path.join(M4_DIR, "出件数据.json"), encoding="utf-8"))
    back = json.load(open(os.path.join(M4_DIR, "回读.json"), encoding="utf-8"))
    want = sum(len(p["items"]) for p in data["pages"])
    got = sum(len(p["texts"]) for p in back["pages"])
    assert want == got


# ------------------------------------------------------------- M6 第二页型 ----
def test_spec_ch2_b_loads():
    """页型 B：第 2 章 3 节各一页，每页含一个图框块。"""
    spec = pagespec.load(SPEC_CH2_B)
    assert [s["section"] for s in spec["sheets"]] == ["2.1", "2.2", "2.3"]
    for sh in spec["sheets"]:
        figs = [b for b in sh["blocks"] if b["role"] == "figure"]
        assert len(figs) == 1, sh["id"]


def test_figure_box_from_tokens(tk):
    """图框几何由令牌反算，不写死样本坐标。

    纵向＝GUIDE_Y 主带（38→259）；横向＝栏网格边界。
    """
    spec = pagespec.load(SPEC_CH2_B)
    resolved = pagespec.resolve(spec)
    top, bottom = tk.guide_y["top_band"], tk.guide_y["bottom_band"]
    for pg in resolved:
        figs = [b for b in pg["blocks"] if b["role"] == "figure"]
        assert len(figs) == 1, pg["id"]
        box = figs[0]["box"]
        assert box[1] == pytest.approx(top, abs=0.01), "图框顶边应落在上分界线"
        assert box[3] == pytest.approx(bottom, abs=0.01), "图框底边应落在下分界线"
        # 横向必须落在栏边界上：12 栏的左边界＋最后一栏的右边界。
        # 注意 col_x(12)=410 已超出栏网格，右边界是 col_x(11)+col_w=405（＝版心右边）。
        col_edges = [tk.col_x(i) for i in range(tk.grid["cols"])]
        col_edges.append(tk.col_x(tk.grid["cols"] - 1) + tk.grid["col_w"])
        assert any(abs(box[0] - e) < 0.01 for e in col_edges), box[0]
        assert any(abs(box[2] - e) < 0.01 for e in col_edges), box[2]


def test_figure_caption_below_frame():
    """图注在图框底边下方，且不越出版心。"""
    spec = pagespec.load(SPEC_CH2_B)
    resolved = pagespec.resolve(spec)
    live = theme.live_area()
    for pg in resolved:
        fig = [b for b in pg["blocks"] if b["role"] == "figure"][0]
        cap = [it for it in fig["items"] if it["role"] == "figure_caption"]
        assert cap, "%s 缺图注" % pg["id"]
        assert cap[0]["box"][1] > fig["box"][3], "图注应在图框下方"
        assert cap[0]["box"][3] <= live["y1"] + 0.5, "图注越出版心"


def test_figure_no_sample_constants():
    """样本实测值 230/395 不得出现在代码里（M6 判据：样本常量不进代码）。"""
    for rel in ("src/aal/layout.py", "src/aal/pagespec.py", "src/aal/theme.py"):
        text = open(os.path.join(ROOT, rel), encoding="utf-8").read()
        for bad in ("230.0", "395.0"):
            assert bad not in text, "%s 含样本常量 %s" % (rel, bad)


def test_ch2_doc_build():
    """文档结构：目录 1＋章隔页 1＋正文 3；一致性自检通过。"""
    outline = docdoc.parse_outline(OUTLINE_CH2)
    spec = pagespec.load(SPEC_CH2_B)
    built = docdoc.build(spec, outline, with_page_numbers=True)
    types = [p["page_type"] for p in built["pages"]]
    assert types.count("toc") == 1
    assert types.count("chapter_page") == 1
    assert types.count("content") == 3
    check = docdoc.audit(built, outline)
    assert check["ok"], check["fail"]
    nums = [b["text"] for b in built["pages"][0]["blocks"] if b["role"] == "toc_page_no"]
    assert nums == ["3", "4", "5"]


def test_m6_readback_figures():
    """回读：5 页、溢出 0、链接 0、3 个图框。"""
    _require_artifact(os.path.join(M6_DIR, "出件", "回读.json"))
    back = json.load(open(os.path.join(M6_DIR, "出件", "回读.json"), encoding="utf-8"))
    assert back["pageCount"] == 5
    assert back["linkCount"] == 0
    assert sum(1 for p in back["pages"] for t in p["texts"] if t["overflows"]) == 0
    figs = [r for p in back["pages"] for r in p["rects"]
            if "figure-frame" in (r.get("label") or "")]
    assert len(figs) == 3


# --------------------------------------------------------------- 批注 UI ----
def test_annotate_inject_keeps_preview():
    """注入面板不破坏原预览：页 id、批注锚点、图框仍在。"""
    spec = pagespec.load(SPEC_CH2_B)
    html = preview.render(spec)
    out = annotate.inject(html)
    assert out.count("aalPanel") == 1
    assert 'id="aalSave"' in out
    for pid in ("B-01", "B-02", "B-03"):
        assert 'id="%s"' % pid in out
    assert 'data-role="figure"' in out
    # 原预览的点击记录脚本仍在
    assert "__aal_selected" in out


def test_annotate_no_format_crash():
    """面板 CSS/JS 含大量 % 号，注入必须走字符串替换而非 % 格式化。"""
    out = annotate.inject("<html><head></head><body></body></html>")
    assert "%(" not in out
    assert "width: 100%" in out
    assert "border-radius: 50%" in out


def test_annotate_actions_match_writeback():
    """面板白名单的每个 action 都必须被批注写回脚本实际执行并改动规格。"""
    import copy
    import importlib.util

    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    def load(path, name):
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    notesrv = load(os.path.join(ROOT, "scripts", "批注服务.py"), "aal_notesrv_actions")
    wb = load(os.path.join(ROOT, "scripts", "批注写回.py"), "aal_writeback_actions")
    base = pagespec.load(SPEC_M1)
    body = base["sheets"][0]["blocks"][1]["items"][1]["text"]
    cases = {
        "approve": {"page": "A-01", "action": "approve"},
        "note": {"page": "A-01", "action": "note", "value": "核验"},
        "set_text": {"page": "A-01", "block": 1, "item": 1,
                     "action": "set_text", "value": "核验"},
        "replace": {"page": "A-01", "block": 1, "item": 1,
                    "action": "replace", "old": body[:4], "new": "核验"},
        "replace_range": {"page": "A-01", "block": 1, "item": 1,
                          "action": "replace_range", "start": 0, "end": 4,
                          "quote": body[:4], "new": "核验"},
        "move": {"page": "A-01", "block": 1, "action": "move", "col": 1},
    }
    assert set(notesrv.VALID_ACTIONS) == set(cases)
    for act in notesrv.VALID_ACTIONS:
        spec = copy.deepcopy(base)
        log = wb.apply(spec, [cases[act]])
        assert log, act
        assert spec != base, "%s 未改动页规格" % act


def test_annotate_validate_rules():
    """批注校验：非法动作、缺字段必须被拦。"""
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import importlib.util
    p = os.path.join(ROOT, "scripts", "批注服务.py")
    spec = importlib.util.spec_from_file_location("aal_notesrv2", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.validate([]) == []
    assert mod.validate([{"page": "B-01", "action": "approve"}]) == []
    assert mod.validate([{"page": "B-01", "action": "乱来"}])
    assert mod.validate([{"action": "note", "value": "x"}])       # 缺 page
    assert mod.validate([{"page": "B-01", "action": "note"}])     # 缺 value
    assert mod.validate([{"page": "B-01", "action": "replace", "new": "y"}])  # 缺 old
    assert mod.validate("not a list")


# ------------------------------------------------------- 文字压图检测 ----
def test_band_does_not_cover_figure():
    """图文分栏页：左文块不得横向伸进图框（原缺陷：band span=12 压图）。"""
    spec = pagespec.load(SPEC_CH2_B)
    for pg in pagespec.resolve(spec):
        figs = [b for b in pg["blocks"] if b["role"] == "figure"]
        if not figs:
            continue
        fx0 = figs[0]["box"][0]
        for b in pg["blocks"]:
            if b["role"] == "figure":
                continue
            assert b["box"][2] <= fx0 + 0.01, \
                "%s 块 %s 右边 %.1f 伸进图框（左边界 %.1f）" % (
                    pg["id"], b["role"], b["box"][2], fx0)


def test_overlap_warning_fires():
    """把 band 撑满 12 栏时，layout 必须报「与图框重叠」。"""
    import copy
    spec = pagespec.load(SPEC_CH2_B)
    bad = copy.deepcopy(spec)
    for sh in bad["sheets"]:
        sh["blocks"][0]["span"] = 12
    warns = [w for pg in pagespec.resolve(bad) for w in pg["warn"]]
    assert any("与图框重叠" in w for w in warns), warns
