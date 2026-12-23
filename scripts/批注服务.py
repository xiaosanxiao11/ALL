# -*- coding: utf-8 -*-
"""批注本地服务（B 方案）：在预览页上点选批注，落盘为 notes.json。

为什么用本地服务而不是纯静态
    静态 HTML 无法写文件；批注必须落盘才能交给 `scripts\\批注写回.py`。
    服务只监听 127.0.0.1，只读写本工作区内的预览与批注文件，不做别的。

接口
    GET  /                → 注入批注面板后的预览页
    GET  /api/notes       → 现有批注数组
    POST /api/notes       → 覆盖保存批注数组，返回 {count, path}
    GET  /api/spec        → 页规格元信息（页 id 与节号，供前端核对）

安全边界
    只绑定 127.0.0.1；只服务 --html 指定的预览页；批注只写 --notes 指定文件；
    不接受任意路径参数，避免变成通用文件服务器。
"""
import argparse
import json
import os
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from aal import annotate  # noqa: E402

VALID_ACTIONS = ("approve", "note", "set_text", "replace", "replace_range", "move")


def validate(notes):
    """批注合法性：动作在白名单内；必填字段齐全。返回错误列表。"""
    errs = []
    if not isinstance(notes, list):
        return ["批注必须是数组"]
    for i, n in enumerate(notes):
        if not isinstance(n, dict):
            errs.append("第 %d 条不是对象" % i)
            continue
        act = n.get("action")
        if act not in VALID_ACTIONS:
            errs.append("第 %d 条 action 非法：%r" % (i, act))
        if not n.get("page"):
            errs.append("第 %d 条缺 page" % i)
        if act in ("note", "set_text") and not str(n.get("value", "")).strip():
            errs.append("第 %d 条 %s 缺 value" % (i, act))
        if act == "replace":
            if not n.get("old"):
                errs.append("第 %d 条 replace 缺 old" % i)
            if "new" not in n:
                errs.append("第 %d 条 replace 缺 new" % i)
        if act == "replace_range":
            if n.get("block") is None or n.get("item") is None:
                errs.append("第 %d 条 replace_range 缺 block／item" % i)
            if n.get("start") is None or n.get("end") is None:
                errs.append("第 %d 条 replace_range 缺 start／end" % i)
            if "new" not in n:
                errs.append("第 %d 条 replace_range 缺 new" % i)
        if act == "move" and n.get("block") is None:
            errs.append("第 %d 条 move 缺 block" % i)
    return errs


class Handler(BaseHTTPRequestHandler):
    html_path = ""
    notes_path = ""
    spec_meta = {}
    lock = threading.Lock()

    def log_message(self, fmt, *args):
        pass  # 静默：避免每个请求刷屏

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False), "application/json; charset=utf-8")

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            try:
                with open(self.html_path, encoding="utf-8") as f:
                    html = f.read()
            except OSError as e:
                self._send(500, "读预览失败：%s" % e, "text/plain; charset=utf-8")
                return
            self._send(200, annotate.inject(html), "text/html; charset=utf-8")
            return
        if path == "/api/notes":
            with self.lock:
                notes = []
                if os.path.exists(self.notes_path):
                    try:
                        with open(self.notes_path, encoding="utf-8") as f:
                            notes = json.load(f)
                    except (OSError, ValueError):
                        notes = []
            self._json(200, notes)
            return
        if path == "/api/spec":
            self._json(200, self.spec_meta)
            return
        self._send(404, "not found", "text/plain; charset=utf-8")

    def do_POST(self):
        path = self.path.split("?")[0]
        if path != "/api/notes":
            self._send(404, "not found", "text/plain; charset=utf-8")
            return
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            n = 0
        raw = self.rfile.read(n) if n else b""
        try:
            notes = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as e:
            self._json(400, {"ok": False, "error": "JSON 解析失败：%s" % e})
            return
        errs = validate(notes)
        if errs:
            self._json(400, {"ok": False, "error": "；".join(errs[:8]), "errors": errs})
            return
        os.makedirs(os.path.dirname(self.notes_path) or ".", exist_ok=True)
        tmp = self.notes_path + ".tmp"
        with self.lock:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(notes, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.notes_path)   # 原子替换，避免半截文件
        self._json(200, {"ok": True, "count": len(notes),
                         "path": os.path.relpath(self.notes_path, ROOT)})


def load_spec_meta(spec_path):
    if not spec_path or not os.path.exists(spec_path):
        return {}
    with open(spec_path, encoding="utf-8") as f:
        spec = json.load(f)
    return {
        "version": spec.get("meta", {}).get("版本"),
        "project": spec.get("meta", {}).get("项目"),
        "pages": [{"id": s.get("id"), "section": s.get("section"), "title": s.get("title")}
                  for s in spec.get("sheets", [])],
    }


def main():
    ap = argparse.ArgumentParser(description="预览批注本地服务")
    ap.add_argument("html", help="预览 HTML 路径")
    ap.add_argument("--notes", required=True, help="批注 JSON 输出路径")
    ap.add_argument("--spec", default="", help="页规格（可选，供 /api/spec）")
    ap.add_argument("--port", type=int, default=0, help="端口，0＝自动")
    ap.add_argument("--open", action="store_true", help="启动后打开浏览器")
    a = ap.parse_args()

    html_path = os.path.abspath(a.html)
    if not os.path.exists(html_path):
        print("缺预览文件：%s（先跑 aal.py preview）" % html_path)
        return 2
    Handler.html_path = html_path
    Handler.notes_path = os.path.abspath(a.notes)
    Handler.spec_meta = load_spec_meta(a.spec)

    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    port = srv.server_address[1]
    url = "http://127.0.0.1:%d/" % port
    print("预览:", html_path)
    print("批注:", Handler.notes_path)
    print("地址:", url)
    print("Ctrl+C 结束")
    if a.open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
