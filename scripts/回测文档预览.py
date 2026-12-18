# -*- coding: utf-8 -*-
"""回测文档预览（M1.5）：量 .doc-el 与 .item 的真实高度，查溢出。

用法：
    python 回测文档预览.py <文档预览.html> <输出json>

Edge 调用与探针提取统一走 `浏览器.py`，本文件只留探针脚本与判读。
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from 浏览器 import probe_rows  # noqa: E402

PROBE_ID = "aal_probe_doc"

# 探针用字符串拼接而非 % 格式化：JS 里 % 与花括号很多，格式化会误伤。
PROBE = """
<script>
(function(){
  function run(){
    var out=[];
    document.querySelectorAll('.doc-el').forEach(function(el){
      var r=el.getBoundingClientRect();
      out.push({kind:'doc', page:(el.closest('.page')||{}).id||'', role:el.dataset.role||'',
                wmm:Math.round(r.width*25.4/96*10)/10, hmm:Math.round(r.height*25.4/96*10)/10,
                overflow: el.scrollHeight > el.clientHeight + 1 || el.scrollWidth > el.clientWidth + 1,
                text:(el.textContent||'').slice(0,20)});
    });
    document.querySelectorAll('.item').forEach(function(el){
      out.push({kind:'item', page:(el.closest('.page')||{}).id||'', role:el.dataset.role||'',
                overflow: el.scrollHeight > el.clientHeight + 1, text:(el.textContent||'').slice(0,20)});
    });
    var pre=document.createElement('pre'); pre.id='""" + PROBE_ID + """';
    pre.textContent=JSON.stringify(out); document.body.appendChild(pre);
  }
  if(document.readyState==='complete') run(); else window.addEventListener('load', run);
})();
</script>
"""


def main():
    html, out = sys.argv[1], sys.argv[2]
    rows = probe_rows(html, PROBE, PROBE_ID)
    over = [x for x in rows if x.get("overflow")]
    print("量得元素 %d，溢出 %d" % (len(rows), len(over)))
    for x in over[:20]:
        print("  ! %s %s %s %r" % (x["page"], x["kind"], x["role"], x.get("text")))
    json.dump(rows, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("写:", out)


if __name__ == "__main__":
    main()
