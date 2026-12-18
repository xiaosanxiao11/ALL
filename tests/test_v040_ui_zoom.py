# -*- coding: utf-8 -*-
"""v0.4.0：工作台适应宽度模式（fitMode）回归。"""
import os
import shutil
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_workbench_zoom_fit_sets_and_clears_fit_mode():
    node = shutil.which("node")
    assert node, "Node.js 不在 PATH"
    probe = os.path.join(ROOT, "tests", "js", "ui_zoom_probe.js")
    app = os.path.join(ROOT, "src", "aal_ui", "app.js")
    r = subprocess.run([node, probe, app], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=60)
    assert r.returncode == 0, (r.stdout + "\n" + r.stderr)[-1200:]
