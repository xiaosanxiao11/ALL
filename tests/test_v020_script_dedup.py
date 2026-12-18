# -*- coding: utf-8 -*-
"""v0.2.0 遗留A2：脚本重复收敛的防回归。

锁住两条事实：
1. Edge 路径只在 `scripts\\浏览器.py` 出现一处，其他脚本一律导入；
2. IDML 解析辅助只在 `scripts\\idml.py` 实现一处，其他脚本一律导入。

为什么需要：四个预览／回测脚本与五个 IDML 脚本曾各自复制一份路径与解析函数，
改一处漏三处；仅靠「产物字节一致」不能防止下次又抄一份。
"""
import ast
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")

# 公共实现所在的文件：这些文件允许出现实现本体。
EDGE_OWNER = "浏览器.py"
IDML_OWNER = "idml.py"

# 曾各自复制过的脚本：一律不得再出现实现本体。
EDGE_USERS = ("生成预览.py", "生成文档预览.py", "回测预览.py", "回测文档预览.py")
IDML_USERS = ("解析IDML.py", "提取版面.py", "提取页面清单.py", "统计实况.py", "导出逐页文本.py")

# idml.py 里对外提供的解析辅助；使用者不得再本地定义同名函数。
IDML_HELPERS = ("local", "children", "first", "iter_name", "body",
                "parse_transform", "mul", "apply", "mm", "own_points")


def _read(name):
    with open(os.path.join(SCRIPTS, name), encoding="utf-8") as f:
        return f.read()


def _defined_functions(src):
    """模块顶层函数名（不进入类与嵌套函数）。"""
    tree = ast.parse(src)
    return {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}


def _code_only(src):
    """去掉文档字符串与注释后的源码，避免把说明文字当成代码判据。"""
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef,
                             ast.ClassDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and \
                    isinstance(body[0].value, ast.Constant) and \
                    isinstance(body[0].value.value, str):
                node.body = body[1:] or [ast.Pass()]
    return ast.unparse(ast.fix_missing_locations(tree))


# ------------------------------------------------------------ 1. Edge 路径 ----
def test_edge_path_declared_once():
    """msedge.exe 只允许出现在 浏览器.py。"""
    hits = [name for name in os.listdir(SCRIPTS)
            if name.endswith(".py") and "msedge.exe" in _read(name)]
    assert hits == [EDGE_OWNER], "Edge 路径应只出现在 %s，实际：%s" % (EDGE_OWNER, hits)


def test_edge_users_import_shared_helper():
    """四个预览／回测脚本必须导入 浏览器，且不再自带 print/dump 实现。"""
    for name in EDGE_USERS:
        src = _read(name)
        assert "from 浏览器 import" in src, "%s 未复用 浏览器.py" % name
        code = _code_only(src)
        assert "subprocess" not in code, "%s 仍自行调用 Edge" % name
        assert "dump-dom" not in code, "%s 仍自带 --dump-dom 参数" % name


def test_browser_helper_exposes_contract():
    """公共封装须提供打印与探针两件事，且缺 Edge 时显式报错而非静默跳过。"""
    src = _read(EDGE_OWNER)
    tree = ast.parse(src)
    funcs = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
    assert {"print_pdf", "dump_dom", "probe_rows", "require_edge", "file_url"} <= funcs
    assert "raise RuntimeError" in src, "缺 Edge 时应显式报错"


# ------------------------------------------------------------ 2. IDML 辅助 ----
def test_idml_helper_owns_parsing_primitives():
    """解析原语只在 idml.py 定义一次。"""
    owned = _defined_functions(_read(IDML_OWNER))
    missing = [n for n in IDML_HELPERS if n not in owned]
    assert not missing, "idml.py 缺原语：%s" % missing


def test_idml_users_do_not_redefine_primitives():
    """五个 IDML 脚本不得再本地定义同名解析原语。"""
    for name in IDML_USERS:
        src = _read(name)
        local_defs = _defined_functions(src) & set(IDML_HELPERS)
        assert not local_defs, "%s 仍自带解析原语：%s" % (name, sorted(local_defs))
        assert "import idml" in src or "from idml import" in src, \
            "%s 未复用 idml.py" % name


def test_mm_rounding_is_explicit():
    """mm() 的取整位必须由调用方显式给出，避免同名函数两套行为。"""
    src = _read(IDML_OWNER)
    tree = ast.parse(src)
    fn = next(n for n in tree.body
              if isinstance(n, ast.FunctionDef) and n.name == "mm")
    params = [a.arg for a in fn.args.args]
    assert "digits" in params, "mm() 须有 digits 参数"
    # 使用方传的位数应与历史产物一致：1 位与 2 位各自显式写出。
    for name, want in (("提取版面.py", 1), ("导出逐页文本.py", 1),
                       ("提取页面清单.py", 2), ("解析IDML.py", 2)):
        calls = [ln for ln in _read(name).splitlines() if "mm(" in ln and "def mm" not in ln]
        assert any(str(want) in ln for ln in calls), \
            "%s 未见显式取整位 %d" % (name, want)


@pytest.mark.parametrize("name", EDGE_USERS + IDML_USERS)
def test_scripts_are_importable(name):
    """脚本须能编译（防止重构时留下语法或缩进错误）。"""
    src = _read(name)
    compile(src, name, "exec")
