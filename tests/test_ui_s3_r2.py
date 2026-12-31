# -*- coding: utf-8 -*-
"""S3-R2 网格反馈：硬冲突实时高亮／禁写、非阻塞提示、真实 A3 比例、快速与批量预览。"""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "src" / "aal_ui"


def _html():
    return (UI / "index.html").read_text(encoding="utf-8")


def _js():
    return (UI / "app.js").read_text(encoding="utf-8")


def _css():
    return (UI / "app.css").read_text(encoding="utf-8")


def test_index_has_grid_alert_and_nonblocking_hint():
    html = _html()
    assert 'id="previewGridAlert"' in html
    assert 'id="secGridInfo"' in html
    assert 'id="btnPreviewGrid"' in html
    assert 'id="secGrid"' not in html
    assert 'data-tool="grid"' not in html


def test_drag_hard_conflict_blocks_write_and_avoids_drawer():
    js = _js()
    assert "function gridCellsOf(b)" in js
    assert "function gridConflicts(sh, bi, cand)" in js
    assert "function paintPreviewGridConflict(conf, bi)" in js
    assert "function showPreviewGridAlert(kind, msg)" in js
    assert "function ensureGridOverlay()" in js
    assert "function syncGridSelection()" in js
    assert "function hookFrameGrid(doc)" in js
    assert "function startPreviewGridDrag(doc, pid, bi, isHandle, ev)" in js
    assert "function selectPreviewBlock(pid, bi)" in js
    assert "function renderGridInfo()" in js
    drag = js[js.index("function startPreviewGridDrag("):js.index("/* ============================ 大纲编辑")]
    # 命中硬冲突时直接返回，不调用写接口
    conflict_branch = drag[drag.index("if (lastConf && lastConf.blocks.length)"):]
    assert "return;" in conflict_branch
    assert "/api/spec/drag" in drag
    assert "drawer('拖拽告警'" not in drag
    assert "showPreviewGridAlert('soft'" in drag
    # 选中—调整—松开：未选中的块先选中，不直接进入拖动
    hook = js[js.index("function hookFrameGrid(doc)"):js.index("function startPreviewGridDrag(")]
    assert "if (!(S.selPage === pid && S.selBlock === bi))" in hook
    assert "selectPreviewBlock(pid, bi);" in hook


def test_grid_board_uses_real_page_aspect_ratio():
    js = _js()
    assert "function renderSpec()" in js
    assert "S.spec.page.size_mm" in js
    assert "board.style.aspectRatio" in js
    assert "'420 × 297 mm'" not in js
    css = _css()
    assert "padding-top: 33.34%" not in css
    assert "aspect-ratio: 420 / 297;" in css
    assert ".grid-alert" in css
    assert ".grid-alert.hard" in css
    assert ".grid-cell-conflict" in css
    assert ".grid-blk.conflict" in css


def test_no_bare_conflict_colors_in_css():
    css = _css()
    # 冲突样式同样走语义令牌
    block = css[css.index(".grid-alert {"):css.index(".grid-blk {")]
    assert "#" not in block and "rgba(" not in block
    assert "--ui-color-danger" in block


def test_node_grid_conflict_probe():
    node = shutil.which("node")
    assert node, "需要 node 才能运行前端探针"
    probe = ROOT / "tests" / "js" / "grid_conflict_probe.js"
    r = subprocess.run([node, str(probe), str(UI / "app.js")],
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, (r.stdout + r.stderr)[-2000:]
    assert "grid_conflict_probe: OK" in r.stdout


def test_preview_script_no_pdf_fast_path():
    tmp = tempfile.mkdtemp(prefix="aal-s3r2-preview-")
    try:
        spec = ROOT / "inputs" / "页规格" / "spec-ch2-B.json"
        r = subprocess.run(
            [sys.executable, "-X", "utf8",
             str(ROOT / "scripts" / "生成预览.py"), str(spec), tmp, "--no-pdf"],
            capture_output=True, text=True, encoding="utf-8", timeout=60,
        )
        assert r.returncode == 0, (r.stdout + r.stderr)[-2000:]
        assert (Path(tmp) / "预览.html").is_file()
        assert (Path(tmp) / "排布指标.json").is_file()
        assert not (Path(tmp) / "预览.pdf").exists(), "快速路径不应生成 PDF"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_act_preview_defaults_no_pdf_and_opt_in(monkeypatch):
    p = os.path.join(ROOT, "src", "aal_ui", "server.py")
    spec = importlib.util.spec_from_file_location("aal_ui_server_s3r2", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    calls = []

    def fake_run(script, args, timeout=120):
        calls.append((script, list(args)))
        return 0, "ok"

    monkeypatch.setattr(mod, "_run", fake_run)
    base = Path(ROOT) / "outputs" / "_测试临时"
    base.mkdir(parents=True, exist_ok=True)
    tmpdir = Path(tempfile.mkdtemp(prefix="ui-s3r2-preview-", dir=str(base)))
    try:
        monkeypatch.setattr(mod, "AUDIT_LOG", str(tmpdir / "审计.jsonl"))
        outdir = os.path.relpath(tmpdir, ROOT).replace(os.sep, "/")
        res = mod.act_preview({"outdir": outdir})
        assert res["ok"] is True and res["pdf"] is False
        assert calls[-1][0] == "生成预览.py" and "--no-pdf" in calls[-1][1]
        res2 = mod.act_preview({"outdir": outdir, "pdf": True})
        assert res2["pdf"] is True
        assert "--no-pdf" not in calls[-1][1]
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def test_batch_preview_debounce_and_manual_refresh_wired():
    html = _html()
    js = _js()
    assert 'id="btnRefreshPreview"' in html
    assert "function schedulePreview(delay)" in js
    assert "function markPreviewDirty(msg)" in js
    assert "async function flushPreview(force)" in js
    assert "$('#btnRefreshPreview').onclick = () => flushPreview(true);" in js
    drag = js[js.index("function beginDrag("):js.index("/* ============================ 大纲编辑")]
    assert "markPreviewDirty();" in drag
    assert "await doPreview();" not in drag
    assert "S.previewDirty" in js
