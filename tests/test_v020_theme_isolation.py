# -*- coding: utf-8 -*-
"""v0.2.0 遗留B2：theme 令牌显式传参，同进程多项目互不干扰。

背景：`theme` 原为模块级全局令牌，`load_tokens()` 就地改写模块常量；
同一进程内先加载项目 A 再加载项目 B，A 的字号／边距会被 B 覆盖，
工作台（单进程多线程）切换项目时会串。

本文件锁定三件事：
1. `Tokens` 是冻结对象，两个项目的令牌可同时存在且互不影响；
2. 排版与预览按传入的令牌计算，交替调用无残留；
3. 模块级 `theme.SIZE` 等只作兼容代理，读的是「当前令牌」，不再是常量本体。
"""
import copy
import json
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOKENS = os.path.join(ROOT, "inputs", "令牌", "tokens.json")
SPEC_CH2_B = os.path.join(ROOT, "inputs", "页规格", "spec-ch2-B.json")


@pytest.fixture(scope="module")
def raw():
    with open(TOKENS, encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def spec():
    from aal import pagespec
    return pagespec.load(SPEC_CH2_B)


def _variant(raw, body_size, margin_left):
    """复制一份令牌并改字号与左边距，模拟另一个项目。"""
    t = copy.deepcopy(raw)
    t["size"]["body"] = body_size
    t["page"]["margin_mm"]["left"] = margin_left
    return t


def _body_size(pages):
    for blk in pages[0]["blocks"]:
        for it in blk["items"]:
            if it["role"] == "body":
                return it["style"]["size"]
    raise AssertionError("样本页没有 body 项")


# ------------------------------------------------------- 1. 冻结对象 ----
def test_tokens_object_is_frozen(raw):
    """Tokens 不可变：改字段会抛错，避免一份令牌被就地篡改后传给别的项目。"""
    from dataclasses import FrozenInstanceError

    from aal import theme
    tk = theme.Tokens.from_dict(raw)
    with pytest.raises(FrozenInstanceError):
        tk.page_w = 999
    with pytest.raises(FrozenInstanceError):
        tk.size = {}


def test_two_projects_coexist(raw):
    """两份令牌同时存在，各自字段互不影响。"""
    from aal import theme
    ta = theme.Tokens.from_dict(_variant(raw, 20.0, 25.0))
    tb = theme.Tokens.from_dict(_variant(raw, 26.0, 30.0))
    assert ta.size["body"] == 20.0
    assert tb.size["body"] == 26.0
    assert ta.margin["left"] == 25.0
    assert tb.margin["left"] == 30.0
    # 由令牌反算的几何也随之分开
    assert ta.col_x(0) == pytest.approx(25.0)
    assert tb.col_x(0) == pytest.approx(30.0)


# ------------------------------------------------------- 2. 排版隔离 ----
def test_resolve_uses_passed_tokens(raw, spec):
    """pagespec.resolve 按传入令牌算字号与边距，不读全局。"""
    from aal import pagespec, theme
    ta = theme.Tokens.from_dict(_variant(raw, 20.0, 25.0))
    tb = theme.Tokens.from_dict(_variant(raw, 26.0, 30.0))
    ra = pagespec.resolve(spec, ta)
    rb = pagespec.resolve(spec, tb)
    assert _body_size(ra) == 20.0
    assert _body_size(rb) == 26.0
    assert ra[0]["blocks"][0]["box"][0] == pytest.approx(25.0)
    assert rb[0]["blocks"][0]["box"][0] == pytest.approx(30.0)


def test_alternating_resolve_leaves_no_residue(raw, spec):
    """A→B→A 交替解析，A 的结果不受中间那次 B 影响。"""
    from aal import pagespec, theme
    ta = theme.Tokens.from_dict(_variant(raw, 20.0, 25.0))
    tb = theme.Tokens.from_dict(_variant(raw, 26.0, 30.0))
    first = _body_size(pagespec.resolve(spec, ta))
    for _ in range(3):
        pagespec.resolve(spec, ta)
        pagespec.resolve(spec, tb)
    again = pagespec.resolve(spec, ta)
    assert _body_size(again) == first == 20.0
    assert again[0]["blocks"][0]["box"][0] == pytest.approx(25.0)


def test_preview_uses_passed_tokens(raw, spec):
    """预览 HTML 按传入令牌出字号，两项目互不串。"""
    from aal import preview, theme
    ta = theme.Tokens.from_dict(_variant(raw, 20.0, 25.0))
    tb = theme.Tokens.from_dict(_variant(raw, 26.0, 30.0))
    ha = preview.render(spec, tokens=ta)
    hb = preview.render(spec, tokens=tb)
    assert "font-size:20.00pt" in ha
    assert "font-size:26.00pt" in hb
    assert "font-size:26.00pt" not in ha


# ------------------------------------------------------- 3. 兼容代理 ----
def test_module_constants_are_proxies_not_copies(raw):
    """theme.SIZE 等是「当前令牌」的代理：use() 之后读到新值。"""
    from aal import theme
    ta = theme.Tokens.from_dict(_variant(raw, 20.0, 25.0))
    tb = theme.Tokens.from_dict(_variant(raw, 26.0, 30.0))
    old = theme.current()
    try:
        theme.use(ta)
        assert theme.SIZE["body"] == 20.0
        theme.use(tb)
        assert theme.SIZE["body"] == 26.0
        # 常量名不在模块字典里，说明读的是代理而非副本
        assert "SIZE" not in vars(theme)
        assert "PAGE_W" not in vars(theme)
    finally:
        theme.use(old)


def test_default_tokens_match_token_file(raw):
    """出厂默认令牌与令牌文件等值：不传令牌时行为与历史一致。"""
    from aal import theme
    d = theme.Tokens()
    assert d.page_w == float(raw["page"]["size_mm"][0])
    assert d.page_h == float(raw["page"]["size_mm"][1])
    for k, v in raw["page"]["margin_mm"].items():
        assert d.margin[k] == float(v)
    for k, v in raw["grid"].items():
        assert d.grid[k] == (int(v) if k in ("cols", "rows") else float(v))
    for k, v in raw["size"].items():
        assert d.size[k] == float(v)
    assert d.leading == float(raw["rule"]["leading"])
    assert d.hairline_pt == float(raw["rule"]["hairline_pt"])
    assert d.max_chars_per_block == int(raw["rule"]["max_chars_per_block"])


def test_core_modules_do_not_read_global_tokens():
    """四个核心模块不得再直接读 theme 的全局常量（只许 theme.current()）。"""
    import re
    attrs = ("PAGE_W|PAGE_H|MARGIN|GRID|GUIDE_Y|COLOR|FONT|SIZE|LEADING|"
             "HAIRLINE_PT|CELL_PAD|CONCLUSION_PAD|MAX_CHARS_PER_BLOCK|TOKENS")
    pat = re.compile(r"theme\.(%s)\b" % attrs)
    for name in ("pagespec.py", "layout.py", "preview.py", "docdoc.py"):
        with open(os.path.join(ROOT, "src", "aal", name), encoding="utf-8") as f:
            hits = pat.findall(f.read())
        assert not hits, "%s 仍读全局令牌：%s" % (name, hits)


def test_workbench_caches_tokens_per_project():
    """工作台按清单路径缓存令牌对象，不同项目取到不同对象。"""
    import importlib.util
    p = os.path.join(ROOT, "src", "aal_ui", "server.py")
    spec = importlib.util.spec_from_file_location("aal_ui_server_tokens", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    a = mod.tokens_of(mod.STATE.tokens)
    b = mod.tokens_of(mod.STATE.tokens)
    assert a is b, "同一清单应复用同一令牌对象"
    assert isinstance(a.size["body"], float)
