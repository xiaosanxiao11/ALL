# -*- coding: utf-8 -*-
"""回测文档预览（M1.5）：量 .doc-el 与 .item 的真实高度，查溢出。

用法：
    python 回测文档预览.py <文档预览.html> <输出json>
"""
import json
import re
import subprocess
import sys

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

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
    var pre=document.createElement('pre'); pre.id='aal_probe_doc';
    pre.textContent=JSON.stringify(out); document.body.appendChild(pre);
  }
  if(document.readyState==='complete') run(); else window.addEventListener('load', run);
})();
</script>
"""


def main():
    html, out = sys.argv[1], sys.argv[2]
    s = open(html, encoding="utf-8").read()
    probe = html.replace(".html", ".probe.html")
    open(probe, "w", encoding="utf-8").write(s.replace("</body>", PROBE + "</body>"))
    r = subprocess.run([EDGE, "--headless", "--disable-gpu", "--virtual-time-budget=6000",
                        "--dump-dom", "file:///" + probe.replace("\\", "/")],
                       capture_output=True, timeout=180)
    dom = r.stdout.decode("utf-8", "ignore")
    m = re.search(r'<pre id="aal_probe_doc">(.*?)</pre>', dom, re.S)
    if not m:
        raise RuntimeError("无探针输出；DOM 长度 %d" % len(dom))
    raw = m.group(1).replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    rows = json.loads(raw)
    over = [x for x in rows if x.get("overflow")]
    print("量得元素 %d，溢出 %d" % (len(rows), len(over)))
    for x in over[:20]:
        print("  ! %s %s %s %r" % (x["page"], x["kind"], x["role"], x.get("text")))
    json.dump(rows, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("写:", out)


if __name__ == "__main__":
    main()
