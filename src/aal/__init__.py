# -*- coding: utf-8 -*-
"""AAL 页规格与预览的最小实现（M1）。

模块：
    theme     设计令牌（新风格：朱砂红＋墨绿，与样本的蓝＋橙区分）
    pagespec  页规格加载与校验、派生几何
    preview   由页规格渲染 HTML/SVG 预览
"""

__version__ = "0.6.1"

__all__ = ["theme", "pagespec", "preview", "project", "outline"]
