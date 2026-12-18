# -*- coding: utf-8 -*-
"""页规格 → 静态 HTML 预览（与 InDesign 共用同一份几何与令牌）。

渲染单位：块（panel）→ 块内文字项。尺寸一律 mm 绝对定位；
?guides=1 显示 12×4 辅助线与 y=38/259 分界。
批注锚点：data-page / data-block / data-item / data-role / data-box。
"""
from . import pagespec, theme

PAGE_CSS = """
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; background: #E6E6E6; }
body { font-family: var(--f-body); -webkit-font-smoothing: antialiased; }
.page { position: relative; width: %(w)smm; height: %(h)smm; background: #fff;
        margin: 12mm auto; overflow: hidden; }
.page-tag { position: absolute; left: 100%%; margin-left: 4mm; top: 0; font-size: 3.2mm;
            color: #888; white-space: nowrap; font-family: var(--f-latin); }
.blk { position: absolute; overflow: hidden; }
.blk.conclusion { background: var(--c-secondary); display: flex; align-items: center;
                 padding: 0 %(cpad)smm; }
.blk.conclusion .item { width: 100%%; color: var(--c-paper); }
.item { position: absolute; overflow: hidden; white-space: normal; }
.atxt { display: block; }
.stat-num { font-family: var(--f-latin); font-weight: 700; font-size: %(stat)spt;
            line-height: 1.1; color: var(--c-secondary); }
.stat-cap { font-size: 14pt; line-height: 1.45; color: var(--c-gray); margin-top: 1.2mm; }
.guide { display: none; position: absolute; pointer-events: none; }
body.guides .guide { display: block; }
.guide.v { width: 0; border-left: 0.1mm solid rgba(0,120,200,.55); }
.guide.h { height: 0; border-top: 0.1mm solid rgba(0,120,200,.55); }
.guide.band { border-color: rgba(200,60,0,.85); border-width: 0.2mm; }
.guide.live { border: 0.15mm dashed rgba(0,0,0,.35); }
.blk.figure .frame { position: absolute; left: 0; top: 0; right: 0; bottom: 0;
                      border: 0.3mm dashed var(--c-hair); background: #F7F7F7;
                      display: flex; align-items: center; justify-content: center; }
/* 图注在图框外下方：块本身不裁切，否则图注会被 overflow:hidden 吃掉 */
.blk.figure { overflow: visible; }
.blk.figure .frame .ph { font-size: 9pt; color: var(--c-hair); letter-spacing: 0.3mm; }
.blk.figure .frame .src { position: absolute; left: 2mm; bottom: 2mm; font-size: 8pt;
                          color: var(--c-hair); max-width: 90%%; overflow: hidden;
                          white-space: nowrap; text-overflow: ellipsis; }
.hint { max-width: %(w)smm; margin: 3mm auto 12mm; font-size: 3.2mm; color: #555; line-height: 1.6; }
@media print {
  body { background: #fff; }
  .page { margin: 0; page-break-after: always; }
  .page-tag, .hint { display: none; }
  .guide { display: none !important; }
}
@page { size: %(w)smm %(h)smm; margin: 0; }
"""

HTML = """<!DOCTYPE html>
<html lang="zh-CN"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(title)s</title>
<style>%(theme_css)s</style>
<style>%(page_css)s</style>
<style>.blk.sel { outline: 0.4mm solid #E0A800; } .item.sel { outline: 0.3mm solid #E0A800; }</style>
</head><body>
%(pages)s
<p class="hint">%(hint)s</p>
<script>
(function(){
  var q = new URLSearchParams(location.search);
  if (q.get('guides') === '1') document.body.classList.add('guides');
  window.__aal = { version: %(version)s };
  document.addEventListener('click', function (e) {
    var it = e.target.closest ? e.target.closest('.item') : null;
    var el = e.target.closest ? e.target.closest('.blk') : null;
    if (!el) return;
    window.__aal_selected = {
      page: el.dataset.page, block: el.dataset.block, role: el.dataset.role,
      box: el.dataset.box, item: it ? it.dataset.item : null,
      item_role: it ? it.dataset.role : null
    };
    document.querySelectorAll('.sel').forEach(function(n){ n.classList.remove('sel'); });
    (it || el).classList.add('sel');
  });
})();
</script>
</body></html>
"""


def esc(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _tk(tokens):
    """取令牌：显式传入优先，缺省回落当前令牌（兼容旧调用）。"""
    return tokens if tokens is not None else theme.current()


def guides_html(tokens=None):
    tk = _tk(tokens)
    live = tk.live_area()
    out = ['<div class="guide live" style="left:%.2fmm;top:%.2fmm;width:%.2fmm;height:%.2fmm"></div>'
           % (live["x0"], live["y0"], live["w"], live["h"])]
    for i in range(tk.grid["cols"]):
        out.append('<div class="guide v" style="left:%.2fmm;top:%.2fmm;height:%.2fmm"></div>'
                   % (tk.col_x(i), live["y0"], live["h"]))
    out.append('<div class="guide v" style="left:%.2fmm;top:%.2fmm;height:%.2fmm"></div>'
               % (live["x1"], live["y0"], live["h"]))
    for i in range(tk.grid["rows"] + 1):
        y = tk.row_y(i) if i < tk.grid["rows"] else live["y1"]
        out.append('<div class="guide h" style="left:%.2fmm;top:%.2fmm;width:%.2fmm"></div>'
                   % (live["x0"], y, live["w"]))
    for y in (tk.guide_y["top_band"], tk.guide_y["bottom_band"]):
        out.append('<div class="guide h band" style="left:%.2fmm;top:%.2fmm;width:%.2fmm"></div>'
                   % (live["x0"], y, live["w"]))
    return "\n".join(out)


def render_item(it, page_id, bi, ii, origin=(0.0, 0.0), tokens=None):
    tk = _tk(tokens)
    st = it["style"]
    x0, y0, x1, y1 = it["box"]
    # 块内项：坐标相对块左上角（layout 已把项坐标算成页内绝对坐标）
    style = ["left:%.2fmm" % (x0 - origin[0]), "top:%.2fmm" % (y0 - origin[1]),
             "width:%.2fmm" % (x1 - x0), "height:%.2fmm" % (y1 - y0),
             "font-size:%.2fpt" % st["size"], "color:%s" % st["color"],
             "line-height:%.2f" % tk.leading]
    if st["font"]["family"] == "Source Sans 3":
        style.append("font-family:var(--f-latin)")
        style.append("font-weight:700")
    elif st["font"]["style"] == "Bold":
        style.append("font-weight:700")
    else:
        style.append("font-weight:300")
    if st.get("bg"):
        style.append("background:%s" % tk.color[st["bg"]]["hex"])
    if it["role"] == "stat":
        lines = (it["text"] or "").split("\n")
        inner = ('<div class="stat-num">%s</div><div class="stat-cap">%s</div>'
                 % (esc(lines[0]), "<br>".join(esc(x) for x in lines[1:])))
    else:
        inner = '<span class="atxt">%s</span>' % "<br>".join(
            esc(x) for x in (it["text"] or "").split("\n"))
    return ('<div class="item" style="%s" data-page="%s" data-block="%s" data-item="%s" '
            'data-role="%s" data-box="%s">%s</div>'
            % (";".join(style), page_id, bi, ii, it["role"],
               ",".join("%.1f" % v for v in it["box"]), inner))


def render_block(pg, bi, b, tokens=None):
    tk = _tk(tokens)
    pid = pg["id"]
    x0, y0, x1, y1 = b["box"]
    style = ["left:%.2fmm" % x0, "top:%.2fmm" % y0,
             "width:%.2fmm" % (x1 - x0), "height:%.2fmm" % (y1 - y0)]
    cls = "blk " + b["role"]
    if b["role"] == "figure":
        fr = b["frame"]
        attrs = ('data-page="%s" data-block="%s" data-role="figure" data-box="%s" '
                 'data-vband="%s"' % (pid, bi, ",".join("%.1f" % v for v in b["box"]),
                                      b.get("vband", "main")))
        src = fr.get("src") or ""
        inner = '<div class="frame">'
        if src:
            inner += '<img src="%s" alt="%s" style="width:100%%;height:100%%;object-fit:contain">' \
                     % (esc(src), esc(fr.get("alt") or b.get("caption") or ""))
        else:
            inner += '<span class="ph">图框（占位）%s</span>' % esc(fr.get("alt") or "")
        if src:
            inner += '<span class="src">%s</span>' % esc(src.split("/")[-1])
        inner += "</div>"
        # 图注 box 是页内绝对坐标，且位于图框之外（框下方）。.item 的绝对定位
        # 以最近的定位祖先（.blk）为基准，放进块内会被偏移进框里，
        # 故图注不嵌在 .blk 内，而由图框块返回「块 + 同级图注」两段。
        # 图注已是 .blk 的同级元素，定位基准是 .page，故不减块原点。
        caps = "".join(render_item(it, pid, bi, ii, origin=(0.0, 0.0), tokens=tk)
                       for ii, it in enumerate(b["items"]))
        return ('<div class="%s" style="%s" %s>%s</div>%s'
                % (cls, ";".join(style), attrs, inner, caps))
    if b["role"] == "conclusion":
        attrs = ('data-page="%s" data-block="%s" data-role="conclusion" data-box="%s"'
                 % (pid, bi, ",".join("%.1f" % v for v in b["box"])))
        inner = ""
        for ii, it in enumerate(b["items"]):
            st = it["style"]
            inner += ('<div class="item" style="position:static;width:100%%;height:auto;'
                      'font-size:%.2fpt;line-height:%.2f;color:%s" data-page="%s" '
                      'data-block="%s" data-item="%s" data-role="%s">%s</div>'
                      % (st["size"], tk.leading, st["color"], pid, bi, ii,
                         it["role"], esc(it["text"]).replace("\n", "<br>")))
        return '<div class="%s" style="%s" %s>%s</div>' % (cls, ";".join(style), attrs, inner)
    attrs = ('data-page="%s" data-block="%s" data-role="%s" data-box="%s" data-grid="%s"'
             % (pid, bi, b["role"], ",".join("%.1f" % v for v in b["box"]),
                ",".join(str(v) for v in b["grid"])))
    inner = ""
    for ii, it in enumerate(b["items"]):
        inner += render_item(it, pid, bi, ii, origin=(x0, y0), tokens=tk)
    return '<div class="%s" style="%s" %s>%s</div>' % (cls, ";".join(style), attrs, inner)


def render(spec, title="AAL 预览", hint=None, tokens=None):
    tk = _tk(tokens)
    pages = pagespec.resolve(spec, tk)
    parts = []
    for pg in pages:
        parts.append('<div class="page" id="%s" data-section="%s">' % (pg["id"], pg["section"]))
        parts.append('<div class="page-tag">%s · %s</div>' % (pg["id"], esc(pg["section"])))
        parts.append(guides_html(tk))
        for lg in pg.get("rules", []):
            x0, y, x1, color = lg
            parts.append('<div class="guide h" style="left:%.2fmm;top:%.2fmm;width:%.2fmm;'
                         'border-top-color:%s;border-width:0.2mm"></div>'
                         % (x0, y, x1 - x0, color))
        for bi, b in enumerate(pg["blocks"]):
            parts.append(render_block(pg, bi, b, tk))
        parts.append("</div>")
    if hint is None:
        hint = ("共 %d 页；A3 横版 420×297；版心 385×267（上 15／下 15／左 20／右 15）；"
                "12 栏×4 行＋y=38／259 分界；主色朱砂红，配色墨绿；"
                "地址栏加 ?guides=1 显示辅助线。点击块/项可记录 __aal_selected。" % len(pages))
    return HTML % {
        "title": esc(title), "theme_css": tk.to_css(), "version": repr(spec["meta"]["版本"]),
        "page_css": PAGE_CSS % {"w": tk.page_w, "h": tk.page_h,
                                "stat": tk.size["stat"],
                                "cpad": tk.conclusion_pad["x"]},
        "pages": "\n".join(parts), "hint": esc(hint),
    }


def write(spec, path, **kw):
    import os
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(render(spec, **kw))
    return path


# ============================================================ M1.5 文档级预览 ====
DOC_CSS = """
.doc-el { position: absolute; overflow: hidden; white-space: normal; }
.doc-el.toc_title { font-family: var(--f-title); font-weight: 700; }
.doc-el.chapter_no { font-family: var(--f-latin); font-weight: 700; line-height: 1; }
.doc-el.footer, .doc-el.mark, .doc-el.section_name, .doc-el.chapter_name { white-space: nowrap; }
"""


def _doc_el(el):
    """把一个文档级元素（角标/页脚/章隔页块/目录块）渲染为绝对定位 div。"""
    st = el["style"]
    x0, y0, x1, y1 = el["box"]
    if el["type"] == "chapter_rule":
        return ('<div class="doc-el chapter_rule" style="left:%.2fmm;top:%.2fmm;'
                'width:%.2fmm;height:0;border-top:%.2fpt solid %s" data-role="chapter_rule"></div>'
                % (x0, y0, x1 - x0, st.get("pt", 0.5), st.get("stroke", "#C0392B")))
    s = ["left:%.2fmm" % x0, "top:%.2fmm" % y0,
         "width:%.2fmm" % (x1 - x0), "height:%.2fmm" % (y1 - y0),
         "font-size:%.2fpt" % st["size"], "color:%s" % st["color"],
         "line-height:1.15"]
    if el.get("align") == "right":
        s.append("text-align:right")
    if st["font"]["family"] == "Source Sans 3":
        s.append("font-family:var(--f-latin);font-weight:700")
    elif st["font"]["style"] == "Bold":
        s.append("font-family:var(--f-title);font-weight:700")
    else:
        s.append("font-weight:300")
    if el["type"] == "chapter_no":
        # 120pt 大字：行高按字高 1.1 倍，避免被盒高裁掉
        s.append("line-height:1.1")
    text = esc(el.get("text", "")).replace("\n", "<br>")
    return ('<div class="doc-el %s" style="%s" data-role="%s" data-box="%s">%s</div>'
            % (el["type"], ";".join(s), el["type"],
               ",".join("%.1f" % v for v in el["box"]), text))


def render_document(spec, built, title="AAL 文档预览", hint=None, tokens=None):
    """渲染整份文档：目录页／章隔页／正文页（含正文母版角标与页脚）。"""
    tk = _tk(tokens)
    pages = built["pages"]
    parts = []
    for pg in pages:
        ptype = pg.get("page_type")
        parts.append('<div class="page" id="%s" data-type="%s" data-master="%s">'
                     % (pg["id"], ptype or "content", pg.get("master") or ""))
        parts.append('<div class="page-tag">%s · %s</div>'
                     % (pg["id"], esc(ptype or "正文")))
        parts.append(guides_html(tk))
        if ptype in ("toc", "chapter_page"):
            for el in pg.get("blocks", []):
                parts.append(_doc_el(el))
        else:
            rpg = pg.get("resolved")
            if rpg:
                for bi, b in enumerate(rpg["blocks"]):
                    # 文档级渲染：块内 mark 是页规格自带的节号（供 M1 独立预览），
                    # 此处跳过——该位置改由母版角标（section_no/section_name/chapter_name）绘制，
                    # 否则两枚节号在同一位置重叠（2026-12-15 修）。标题带高度因此仍由 mark 占位。
                    if b["role"] in ("panel", "band"):
                        b = dict(b, items=[it for it in b["items"] if it["role"] != "mark"])
                    parts.append(render_block(rpg, bi, b, tk))
            for key in ("section_no", "section_name", "chapter_name"):
                el = (pg.get("corner") or {}).get(key)
                if el:
                    parts.append(_doc_el(el))
            fi = pg.get("footer")
            if fi:
                w = fi["box"][2] - fi["box"][0]
                h = fi["box"][3] - fi["box"][1]
                parts.append('<div class="doc-el footer" style="left:%.2fmm;top:%.2fmm;'
                             'width:%.2fmm;height:%.2fmm;text-align:center;line-height:1.15;'
                             'font-size:%.2fpt;color:%s;font-family:var(--f-latin)">%s</div>'
                             % (fi["box"][0], fi["box"][1], w, h,
                                fi["style"]["size"], fi["style"]["color"],
                                esc(fi["text"])))
        parts.append("</div>")
    if hint is None:
        n_toc = sum(1 for p in pages if p.get("page_type") == "toc")
        n_ch = sum(1 for p in pages if p.get("page_type") == "chapter_page")
        n_ct = sum(1 for p in pages if p.get("page_type") == "content")
        hint = ("共 %d 页＝目录 %d＋章隔页 %d＋正文 %d；母版族：%s；"
                "正文母版＝左上角标（节号/节名/章名）＋页脚页码，无页眉线；"
                "地址栏加 ?guides=1 显示辅助线。"
                % (len(pages), n_toc, n_ch, n_ct,
                   "、".join(built.get("master_names", []))))
    return HTML % {
        "title": esc(title), "theme_css": tk.to_css(),
        "version": repr(spec["meta"]["版本"]),
        "page_css": (PAGE_CSS % {"w": tk.page_w, "h": tk.page_h,
                                 "stat": tk.size["stat"],
                                 "cpad": tk.conclusion_pad["x"]}) + DOC_CSS,
        "pages": "\n".join(parts), "hint": esc(hint),
    }
