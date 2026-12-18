# -*- coding: utf-8 -*-
r"""AAL 工作台启动器：独立窗口，无原生标题栏，禁用 WebView 自身缩放。

两个关键处理
    1. 窗口形态：用 Windows **原生窗口**（系统标题栏＋最小化/最大化/关闭）。
       曾试过 `frameless=True` 自绘标题栏，但拖动时好时坏、最大化遮挡任务栏、
       双击标题栏无响应，问题多于收益，已改回原生。
    2. Ctrl+滚轮缩放整窗：pywebview 6.2.1 的 `zoomable` 参数只在 Android 后端
       生效，Windows 的 edgechromium 后端硬编码 `IsZoomControlEnabled = True`。
       试过改 `CoreWebView2.Settings`，但该 COM 对象不能在 `loaded` 回调里访问，
       否则整个进程卡死（窗口 Responding=False、HTTP 全超时）。
       最终方案：由页面侧在捕获阶段拦 `wheel` 并 `preventDefault`（见 app.js）。

用法：
    python 启动工作台.py              # 独立窗口
    python 启动工作台.py --browser    # 默认浏览器
    python 启动工作台.py --port 8770

窗口图标使用 assets\brand\final\AAL.ico（D2c 定稿）。
"""
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import server  # noqa: E402

ICON_PATH = os.path.join(server.ROOT, "assets", "brand", "final", "AAL.ico")


def _disable_browser_zoom(window):
    """关掉 WebView2 的缩放控制。

    踩过的坑：在 `events.loaded` 回调里直接改 `CoreWebView2.Settings` 会把整个
    进程卡死（窗口 Responding=False、HTTP 全超时）——该 COM 对象必须在
    创建它的 UI 线程、且不能在回调重入时访问。

    改用 `evaluate_js` 让页面侧自己拦：WebView2 的 Ctrl+滚轮缩放走的是
    浏览器默认手势，页面里 `wheel` 事件 preventDefault 即可挡住（见 app.js）。
    这里只做一次探测，不写 Settings，避免死锁。
    """
    try:
        window.evaluate_js(
            "window.__aalShell = true; "
            "document.documentElement.style.zoom = '';"
        )
        print("[窗口] 页面侧缩放拦截已启用")
    except Exception as e:                            # noqa: BLE001
        print("[窗口] 初始化提示失败（不影响使用）：", e)


def _set_windows_app_id():
    """让 Windows 任务栏按 AAL 自己的应用标识显示窗口图标。"""
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AAL.Workbench")
    except Exception as e:                            # noqa: BLE001
        print("[窗口] AppUserModelID 设置失败：", e)


def main():
    args = sys.argv[1:]
    port = 8770
    if "--port" in args:
        i = args.index("--port")
        if i + 1 < len(args):
            port = int(args[i + 1])
    use_browser = "--browser" in args

    _set_windows_app_id()
    os.makedirs(server.LOGS, exist_ok=True)
    srv = server.make_server(port)
    real_port = srv.server_address[1]
    url = "http://127.0.0.1:%d/" % real_port
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(server.WINDOW_TITLE + ":", url)

    try:
        if use_browser:
            import webbrowser
            webbrowser.open(url)
            while True:
                time.sleep(1)

        import webview
        # 用 Windows 原生窗口（有系统标题栏与最小化/最大化/关闭按钮）。
        # 无边框方案试过：拖动时好时坏、最大化遮挡任务栏、双击标题栏无响应，
        # 问题多于收益，故改回原生。
        win = webview.create_window(
            server.WINDOW_TITLE, url,
            width=1440, height=920, min_size=(1100, 700),
            background_color="#ffffff",
        )
        # loaded 事件在 UI 线程触发，可安全访问 CoreWebView2
        win.events.loaded += _disable_browser_zoom
        webview.start(icon=ICON_PATH)
    except ImportError:
        print("未装 pywebview，改用浏览器")
        import webbrowser
        webbrowser.open(url)
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        srv.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
