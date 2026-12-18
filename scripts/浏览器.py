# -*- coding: utf-8 -*-
"""Edge headless 公共封装：打印 PDF、注入探针量版面。

为什么集中一处：生成预览、生成文档预览、回测预览、回测文档预览四个脚本
各自复制过一份 Edge 绝对路径与「注入脚本 → --dump-dom → 正则取 <pre>」流程；
路径或参数一改就要改四处，且回测的 HTML 实体反转义规则容易写岔。

用法：
    from 浏览器 import EDGE, print_pdf, dump_dom, probe_rows

    print_pdf("预览.html", "预览.pdf")          # 返回 (是否成功, 说明)
    rows = probe_rows("预览.html", PROBE_JS, "aal_probe")

约定：
    - Edge 路径写死本机实测位置；不存在时各函数显式报错，不静默跳过；
    - 传给 Edge 的一律是绝对路径（相对路径在 file:/// 下会 ERR_FILE_NOT_FOUND）；
    - probe_rows 的 id 与脚本里 <pre> 的 id 必须一致，取不到即抛异常。
"""
import json
import os
import re
import subprocess

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

# Edge 打印与渲染的公共参数：无头、关 GPU、给足虚拟时间让字体与脚本跑完。
_HEADLESS = ("--headless", "--disable-gpu")


def require_edge():
    """Edge 不存在时显式报错：静默跳过会让回测变成假通过。"""
    if not os.path.isfile(EDGE):
        raise RuntimeError("未找到 Edge：%s" % EDGE)
    return EDGE


def file_url(path):
    """file:/// 形式的绝对路径；相对路径在这里会失效，故先转绝对。"""
    return "file:///" + os.path.abspath(path).replace("\\", "/")


def print_pdf(html_path, pdf_path, timeout=180):
    """用 Edge 把 HTML 打成 PDF，返回 (是否生成, 说明)。"""
    try:
        require_edge()
    except RuntimeError as e:
        return False, str(e)
    subprocess.run([EDGE] + list(_HEADLESS) + ["--no-pdf-header-footer",
                                               "--print-to-pdf=" + pdf_path,
                                               file_url(html_path)],
                   capture_output=True, timeout=timeout)
    if os.path.exists(pdf_path):
        return True, ""
    return False, "Edge 未产出 PDF"


def dump_dom(html_path, timeout=180):
    """Edge --dump-dom 取渲染后的 DOM 文本。"""
    require_edge()
    r = subprocess.run([EDGE] + list(_HEADLESS) + ["--virtual-time-budget=6000",
                                                   "--dump-dom", file_url(html_path)],
                       capture_output=True, timeout=timeout)
    return r.stdout.decode("utf-8", "ignore"), r.stderr.decode("utf-8", "ignore")


def _inject(src, probe_js):
    """把探针脚本插到 </body> 前；探针已存在则不重复注入。"""
    return src.replace("</body>", probe_js + "</body>")


def _pre_text(dom, pre_id):
    """取 <pre id="..."> 内的文本并还原 HTML 实体。"""
    m = re.search(r'<pre id="%s">(.*?)</pre>' % re.escape(pre_id), dom, re.S)
    if not m:
        return None
    raw = m.group(1)
    return (raw.replace("&quot;", '"').replace("&amp;", "&")
            .replace("&lt;", "<").replace("&gt;", ">"))


def probe_rows(html_path, probe_js, pre_id, timeout=180):
    """注入探针量版面，返回 JSON 列表。

    html_path 里已含 pre_id 时直接量原文件，否则生成 <同名>.probe.html 再量。
    取不到探针输出时抛 RuntimeError 并带 DOM 长度与 stderr 尾部，便于定位。
    """
    src = open(html_path, encoding="utf-8").read()
    if pre_id in src:
        probe = html_path
    else:
        probe = os.path.splitext(html_path)[0] + ".probe.html"
        with open(probe, "w", encoding="utf-8") as f:
            f.write(_inject(src, probe_js))
    dom, err = dump_dom(probe, timeout=timeout)
    raw = _pre_text(dom, pre_id)
    if raw is None:
        raise RuntimeError("未拿到探针输出；DOM 长度 %d，stderr=%s"
                           % (len(dom), err[-300:]))
    return json.loads(raw)
