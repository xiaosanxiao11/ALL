# -*- coding: utf-8 -*-
"""回测预览：用 Edge headless 在浏览器里量每个文字项的真实高度，对照页规格给的高度。

为什么需要：line_count 是估算（字宽 1.0/0.52 字号），实际字体度量、
CJK 断行、标点压缩都会不同。规则 04 §二.12「查越块」必须以实测为准。

用法：
    python 回测预览.py <预览.html> <输出json>

做法：注入脚本把每个 .item 的 scrollHeight / clientHeight、每个 .blk 的
溢出情况写进 <pre id="aal_probe">；Edge --dump-dom 把 DOM 返回，读回解析。
Edge 调用与探针提取统一走 `浏览器.py`，本文件只留探针脚本与判读。
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from 浏览器 import probe_rows  # noqa: E402

PROBE_ID = "aal_probe"

# 探针用字符串拼接而非 % 格式化：JS 里 % 与花括号很多，格式化会误伤（同 annotate 的教训）。
PROBE_JS = """
<script>
(function(){
  function run() {
    var out = [];
    document.querySelectorAll('.blk').forEach(function (blk, bi) {
      var rb = blk.getBoundingClientRect();
      blk.querySelectorAll('.item').forEach(function (it, ii) {
        var ri = it.getBoundingClientRect();
        out.push({
          kind: 'item', page: blk.dataset.page, block: blk.dataset.block,
          role: it.dataset.role, box: it.dataset.box || '',
          hMeasured: Math.round(ri.height * 100) / 100,
          hUsed: Math.round(it.scrollHeight * 100) / 100,
          overflow: it.scrollHeight > it.clientHeight + 1,
          text: (it.textContent || '').slice(0, 24)
        });
      });
      out.push({ kind: 'blk', page: blk.dataset.page, block: blk.dataset.block,
                 role: blk.dataset.role,
                 hMeasured: Math.round(rb.height * 100) / 100,
                 overflow: blk.scrollHeight > blk.clientHeight + 1 });
    });
    // 页面级项（如落在图框之外的图注）：不在任何 .blk 内，须单独测量。
    document.querySelectorAll('.page > .item').forEach(function (it) {
      var ri = it.getBoundingClientRect();
      out.push({
        kind: 'item', page: it.dataset.page, block: it.dataset.block,
        role: it.dataset.role, box: it.dataset.box || '',
        hMeasured: Math.round(ri.height * 100) / 100,
        hUsed: Math.round(it.scrollHeight * 100) / 100,
        overflow: it.scrollHeight > it.clientHeight + 1,
        text: (it.textContent || '').slice(0, 24)
      });
    });
    var pre = document.createElement('pre');
    pre.id = '""" + PROBE_ID + """';
    pre.textContent = JSON.stringify(out);
    document.body.appendChild(pre);
  }
  if (document.readyState === 'complete') run();
  else window.addEventListener('load', run);
})();
</script>
"""


def measure(html_path):
    return probe_rows(html_path, PROBE_JS, PROBE_ID)


def main():
    html_path, out = sys.argv[1], sys.argv[2]
    rows = measure(html_path)
    items = [r for r in rows if r["kind"] == "item"]
    over = [r for r in items if r.get("overflow")]
    print("量得文字项 %d，溢出 %d" % (len(items), len(over)))
    for r in over[:20]:
        print("  ! %s 块%s 项 %s 实高 %.1f 页面高 %s %r"
              % (r["page"], r["block"], r["role"], r["hMeasured"], r["box"], r["text"]))
    json.dump({"items": items, "blocks": [r for r in rows if r["kind"] == "blk"]},
              open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("写:", out)


if __name__ == "__main__":
    main()
