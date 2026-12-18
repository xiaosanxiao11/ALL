# -*- coding: utf-8 -*-
r"""预览批注面板：在预览 HTML 上注入点选定位＋批注录入＋落盘（B 方案）。

设计要点
    1. 不改静态预览：默认不注入；`preview.render(annotate=True)` 才注入。
    2. 只做入口，不做写回逻辑：批注存成 `notes.json`，由 `scripts\批注写回.py`
       消费（动作集合与之一致：approve/note/set_text/replace/move）。
    3. 锚定粒度＝页／块／项（DOM 上已有 data-page/data-block/data-item），
       不做字符区间锚定；`replace` 的 old 取用户在项内选中的文字。
    4. 注入用字符串替换而非 % 格式化：面板 JS 里大量 % 号，
       走模板格式化会被当成占位符。

服务端由 `scripts\批注服务.py` 提供；本模块只产出前端资源。
"""

PANEL_CSS = """
/* ---------------- 批注面板 ---------------- */
body.aal-annot { padding-right: 380px; }
.aal-panel {
  position: fixed; right: 0; top: 0; width: 380px; height: 100vh;
  background: #FBFBFB; border-left: 0.4mm solid #D8D8D8; z-index: 9000;
  font-family: var(--f-body, sans-serif); font-size: 13px; color: #262626;
  display: flex; flex-direction: column; box-shadow: -2px 0 8px rgba(0,0,0,.06);
}
.aal-panel.hidden { display: none; }
.aal-head {
  padding: 10px 12px; border-bottom: 0.3mm solid #E2E2E2; background: #fff;
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
}
.aal-head b { font-size: 14px; color: #C0392B; }
.aal-head .sp { flex: 1; }
.aal-btn {
  border: 0.3mm solid #C8C8C8; background: #fff; color: #333; border-radius: 3px;
  padding: 4px 10px; font-size: 12px; cursor: pointer; font-family: inherit;
}
.aal-btn:hover { background: #F0F0F0; }
.aal-btn.primary { background: #C0392B; border-color: #C0392B; color: #fff; }
.aal-btn.primary:hover { background: #A93226; }
.aal-btn:disabled { opacity: .45; cursor: default; }
.aal-btn.on { background: #1F5C4A; border-color: #1F5C4A; color: #fff; }
.aal-body { flex: 1; overflow-y: auto; padding: 10px 12px; }
.aal-sec { margin-bottom: 14px; }
.aal-sec h4 {
  margin: 0 0 6px; font-size: 12px; font-weight: 600; color: #666;
  text-transform: none; letter-spacing: .2px;
}
.aal-cur {
  background: #fff; border: 0.3mm solid #E2E2E2; border-radius: 3px;
  padding: 8px; margin-bottom: 8px; font-size: 12px; line-height: 1.6;
}
.aal-cur .k { color: #888; }
.aal-cur .t {
  margin-top: 6px; padding: 6px; background: #F6F6F6; border-radius: 2px;
  color: #333; max-height: 90px; overflow-y: auto; white-space: pre-wrap;
}
.aal-row { display: flex; gap: 6px; margin-bottom: 6px; flex-wrap: wrap; }
.aal-row .aal-btn { flex: 1; }
.aal-field { margin-bottom: 8px; }
.aal-field label { display: block; font-size: 11px; color: #888; margin-bottom: 3px; }
.aal-field textarea, .aal-field input {
  width: 100%; box-sizing: border-box; font-family: inherit; font-size: 12px;
  border: 0.3mm solid #CCC; border-radius: 3px; padding: 6px; resize: vertical;
}
.aal-field textarea { min-height: 58px; }
.aal-list { list-style: none; margin: 0; padding: 0; }
.aal-list li {
  background: #fff; border: 0.3mm solid #E8E8E8; border-left: 1mm solid #C0392B;
  border-radius: 3px; padding: 7px 8px; margin-bottom: 6px; font-size: 12px;
  line-height: 1.5;
}
.aal-list li.approve { border-left-color: #1F5C4A; }
.aal-list li .meta { color: #999; font-size: 11px; }
.aal-list li .txt { margin-top: 3px; white-space: pre-wrap; word-break: break-all; }
.aal-list li .ops { margin-top: 5px; display: flex; gap: 6px; }
.aal-list li .ops .aal-btn { padding: 2px 8px; font-size: 11px; }
.aal-empty { color: #AAA; font-size: 12px; padding: 8px 0; }
.aal-foot {
  padding: 8px 12px; border-top: 0.3mm solid #E2E2E2; background: #fff;
  font-size: 11px; color: #888;
}
.aal-toast {
  position: fixed; bottom: 20px; right: 400px; z-index: 9500;
  background: #262626; color: #fff; padding: 8px 14px; border-radius: 4px;
  font-size: 12px; opacity: 0; transition: opacity .2s; pointer-events: none;
}
.aal-toast.show { opacity: 1; }
/* 已批注目标的角标 */
.aal-mark { position: absolute; z-index: 500; width: 5mm; height: 5mm; border-radius: 50%;
  background: #C0392B; color: #fff; font-size: 8pt; line-height: 5mm; text-align: center;
  font-family: var(--f-latin, sans-serif); pointer-events: none; }
.aal-mark.approve { background: #1F5C4A; }
.aal-target { outline: 0.5mm solid #E0A800 !important; outline-offset: 0.5mm; }
@media print { .aal-panel, .aal-toast, .aal-mark { display: none !important; } }
"""


PANEL_HTML = """
<div class="aal-panel" id="aalPanel">
  <div class="aal-head">
    <b>批注</b>
    <span class="sp"></span>
    <button class="aal-btn" id="aalToggleMarks" title="显示/隐藏批注角标">角标</button>
    <button class="aal-btn primary" id="aalSave">保存</button>
  </div>
  <div class="aal-body">
    <div class="aal-sec">
      <h4>当前选中</h4>
      <div class="aal-cur" id="aalCur">未选中：点击页面上的块或文字</div>
      <div class="aal-row">
        <button class="aal-btn" id="aalApprove" disabled>批准本页</button>
        <button class="aal-btn" id="aalNote" disabled>加批注</button>
      </div>
      <div class="aal-row">
        <button class="aal-btn" id="aalSetText" disabled>改整项文字</button>
        <button class="aal-btn" id="aalReplace" disabled>替换选中文字</button>
      </div>
    </div>

    <div class="aal-sec" id="aalEditor" style="display:none">
      <h4 id="aalEditorTitle">编辑</h4>
      <div class="aal-field" id="aalFieldOld" style="display:none">
        <label>原文（选中文字，可改）</label>
        <input id="aalOld" type="text">
      </div>
      <div class="aal-field">
        <label id="aalNewLabel">新文字</label>
        <textarea id="aalNew"></textarea>
      </div>
      <div class="aal-row">
        <button class="aal-btn primary" id="aalCommit">加入批注</button>
        <button class="aal-btn" id="aalCancel">取消</button>
      </div>
    </div>

    <div class="aal-sec">
      <h4>批注清单 <span id="aalCount" style="color:#C0392B"></span></h4>
      <ul class="aal-list" id="aalList"></ul>
      <div class="aal-empty" id="aalEmpty">暂无批注</div>
    </div>
  </div>
  <div class="aal-foot" id="aalFoot">未保存</div>
</div>
<div class="aal-toast" id="aalToast"></div>
"""


PANEL_JS = """
<script>
(function () {
  var NOTES = [];
  var DIRTY = false;
  var sel = null;
  var editorMode = null;   // 'note' | 'set_text' | 'replace'
  var showMarks = true;
  var API = '/api/notes';

  var $ = function (id) { return document.getElementById(id); };
  function toast(msg) {
    var t = $('aalToast');
    t.textContent = msg; t.classList.add('show');
    clearTimeout(t._tm);
    t._tm = setTimeout(function () { t.classList.remove('show'); }, 1800);
  }
  function setFoot(msg) { $('aalFoot').textContent = msg; }

  // ---------------- 选中 ----------------
  function currentItemEl() {
    if (!sel) return null;
    var q = '.item[data-page="' + sel.page + '"][data-block="' + sel.block +
            '"][data-item="' + sel.item + '"]';
    return sel.item !== null && sel.item !== undefined ? document.querySelector(q) : null;
  }
  function currentBlockEl() {
    if (!sel) return null;
    return document.querySelector('.blk[data-page="' + sel.page +
                                 '"][data-block="' + sel.block + '"]');
  }

  function describe() {
    var el = currentItemEl() || currentBlockEl();
    var txt = el ? (el.textContent || '').trim() : '';
    var html = '<div><span class="k">页</span> ' + sel.page +
               ' &nbsp; <span class="k">块</span> ' + sel.block +
               (sel.item !== null && sel.item !== undefined
                 ? ' &nbsp; <span class="k">项</span> ' + sel.item : '') +
               ' &nbsp; <span class="k">角色</span> ' +
               (sel.item_role || sel.role || '') + '</div>';
    if (txt) html += '<div class="t">' + txt.replace(/</g, '&lt;').slice(0, 300) + '</div>';
    return html;
  }

  function refreshSel() {
    var has = !!sel;
    ['aalApprove', 'aalNote', 'aalSetText', 'aalReplace'].forEach(function (id) {
      $(id).disabled = !has;
    });
    // 替换只在选中了具体项时有意义
    $('aalReplace').disabled = !(has && sel.item !== null && sel.item !== undefined);
    $('aalCur').innerHTML = has ? describe() : '未选中：点击页面上的块或文字';
  }

  // 把浏览器选区换算成「项内字符区间」：start/end 为该 .item 文本内的偏移。
  // 为什么不用 DOM Range 直接存：批注写回是 Python 侧按字符串下标改字，
  // 存字符偏移才能与 text[start:end] 对齐，DOM 结构变化也不受影响。
  function readRange(host) {
    if (!host) return null;
    var s = window.getSelection ? window.getSelection() : null;
    if (!s || s.rangeCount === 0 || s.isCollapsed) return null;
    var r = s.getRangeAt(0);
    if (!host.contains(r.startContainer) || !host.contains(r.endContainer)) return null;
    var pre = document.createRange();
    pre.selectNodeContents(host);
    pre.setEnd(r.startContainer, r.startOffset);
    var start = pre.toString().length;
    var quote = r.toString();
    if (!quote) return null;
    return { start: start, end: start + quote.length, quote: quote };
  }

  document.addEventListener('click', function (e) {
    if (e.target.closest && e.target.closest('.aal-panel')) return;
    var it = e.target.closest ? e.target.closest('.item') : null;
    var blk = e.target.closest ? e.target.closest('.blk') : null;
    var host = it || blk;
    if (!host) return;
    // 图注等页面级项：自身带 data-page/data-block，但不是 .blk 的子元素；
    // 只要命中 .item 即可选中，块级角色此时为空。
    sel = {
      page: host.dataset.page,
      block: host.dataset.block,
      item: it ? it.dataset.item : null,
      role: blk ? blk.dataset.role : null,
      item_role: it ? it.dataset.role : null,
      range: readRange(it || blk)
    };
    document.querySelectorAll('.aal-target').forEach(function (n) {
      n.classList.remove('aal-target');
    });
    (it || blk).classList.add('aal-target');
    refreshSel();
    closeEditor();
  }, true);

  // ---------------- 编辑器 ----------------
  function openEditor(mode) {
    editorMode = mode;
    $('aalEditor').style.display = '';
    var t = { note: '加批注', set_text: '改整项文字', replace: '替换选中文字' }[mode];
    $('aalEditorTitle').textContent = t;
    $('aalFieldOld').style.display = (mode === 'replace') ? '' : 'none';
    $('aalNewLabel').textContent = (mode === 'note') ? '批注内容' : '新文字';
    if (mode === 'set_text') {
      var el = currentItemEl();
      $('aalNew').value = el ? (el.textContent || '').trim() : '';
    } else if (mode === 'replace') {
      var s = String(window.getSelection ? window.getSelection() : '');
      $('aalOld').value = s || '';
      $('aalNew').value = '';
    } else {
      $('aalNew').value = '';
    }
    $('aalNew').focus();
  }
  function closeEditor() {
    editorMode = null;
    $('aalEditor').style.display = 'none';
    $('aalNew').value = ''; $('aalOld').value = '';
  }

  function addNote(n) {
    n.id = 'n' + Date.now() + Math.floor(Math.random() * 1000);
    n.ts = new Date().toISOString();
    NOTES.push(n);
    DIRTY = true;
    renderList(); markAll(); setFoot('有未保存改动');
  }

  $('aalApprove').onclick = function () {
    if (!sel) return;
    addNote({ page: sel.page, action: 'approve' });
    toast('已加：批准 ' + sel.page);
  };
  $('aalNote').onclick = function () { if (sel) openEditor('note'); };
  $('aalSetText').onclick = function () { if (sel) openEditor('set_text'); };
  $('aalReplace').onclick = function () { if (sel) openEditor('replace'); };
  $('aalCancel').onclick = closeEditor;

  $('aalCommit').onclick = function () {
    if (!sel || !editorMode) return;
    var v = $('aalNew').value;
    if (editorMode !== 'note' && !v) { toast('新文字不能为空'); return; }
    if (editorMode === 'note' && !v.trim()) { toast('批注内容不能为空'); return; }
    var n = { page: sel.page };
    if (sel.block !== undefined && sel.block !== null) n.block = Number(sel.block);
    if (sel.item !== null && sel.item !== undefined) n.item = Number(sel.item);
    if (editorMode === 'note') {
      n.action = 'note'; n.value = v;
      if (sel.range) { n.start = sel.range.start; n.end = sel.range.end; n.quote = sel.range.quote; }
    } else if (editorMode === 'set_text') {
      n.action = 'set_text'; n.value = v;
    } else {
      // 有字符区间时用 replace_range（按偏移精确改字），否则退回全文 replace。
      if (sel.range) {
        n.action = 'replace_range';
        n.start = sel.range.start; n.end = sel.range.end;
        n.quote = sel.range.quote; n.new = v;
      } else {
        n.action = 'replace'; n.old = $('aalOld').value; n.new = v;
        if (!n.old) { toast('请先在文字中选中要替换的片段'); return; }
      }
    }
    addNote(n);
    closeEditor();
    toast('已加入批注');
  };

  // ---------------- 清单 ----------------
  function noteLabel(n) {
    var m = { approve: '批准', note: '批注', set_text: '改文字', replace: '替换', move: '移位' };
    var s = (m[n.action] || n.action) + ' · ' + n.page;
    if (n.block !== undefined) s += ' · 块' + n.block;
    if (n.item !== undefined) s += ' · 项' + n.item;
    return s;
  }
  function noteBody(n) {
    if (n.action === 'approve') return '（批准通过）';
    if (n.action === 'replace') return n.old + '  →  ' + n.new;
    return n.value || '';
  }
  function renderList() {
    var ul = $('aalList');
    ul.innerHTML = '';
    $('aalCount').textContent = NOTES.length ? '(' + NOTES.length + ')' : '';
    $('aalEmpty').style.display = NOTES.length ? 'none' : '';
    NOTES.forEach(function (n, i) {
      var li = document.createElement('li');
      if (n.action === 'approve') li.className = 'approve';
      var body = noteBody(n).replace(/</g, '&lt;');
      li.innerHTML = '<div class="meta">' + noteLabel(n) + '</div>' +
                     '<div class="txt">' + body + '</div>' +
                     '<div class="ops">' +
                     '<button class="aal-btn" data-op="jump" data-i="' + i + '">定位</button>' +
                     '<button class="aal-btn" data-op="del" data-i="' + i + '">删除</button>' +
                     '</div>';
      ul.appendChild(li);
    });
    ul.querySelectorAll('button').forEach(function (b) {
      b.onclick = function () {
        var i = Number(b.dataset.i);
        if (b.dataset.op === 'del') {
          NOTES.splice(i, 1); DIRTY = true; renderList(); markAll();
          setFoot('有未保存改动'); return;
        }
        var n = NOTES[i];
        var tgt = document.querySelector('.blk[data-page="' + n.page + '"]' +
          (n.block !== undefined ? '[data-block="' + n.block + '"]' : ''));
        if (tgt) {
          tgt.scrollIntoView({ behavior: 'smooth', block: 'center' });
          tgt.classList.add('aal-target');
          setTimeout(function () { tgt.classList.remove('aal-target'); }, 2000);
        } else { toast('找不到目标：' + n.page); }
      };
    });
  }

  // ---------------- 角标 ----------------
 function markAll() {
   document.querySelectorAll('.aal-mark').forEach(function (n) { n.remove(); });
   if (!showMarks) return;
    var byTarget = {};
    NOTES.forEach(function (n) {
      // 页级批注（如「批准本页」）没有 block，用 page 作锚点，
      // 角标贴在页面右上角，否则这类批注在版面上完全看不见。
      var k = (n.block === undefined || n.block === null)
        ? n.page + '|page'
        : n.page + '|' + n.block + '|' + n.item;
      byTarget[k] = (byTarget[k] || 0) + 1;
    });
    Object.keys(byTarget).forEach(function (k) {
      var p = k.split('|');
      var page = document.querySelector('.page[id="' + p[0] + '"]');
      if (!page) return;
      var pb = page.getBoundingClientRect();
      var eb = null;
      if (p[1] !== 'page') {
        var el = (p[2] !== 'null' && p[2] !== 'undefined')
          ? document.querySelector('.item[data-page="' + p[0] + '"][data-block="' + p[1] +
                                  '"][data-item="' + p[2] + '"]')
          : document.querySelector('.blk[data-page="' + p[0] + '"][data-block="' + p[1] + '"]');
        if (!el) return;
        eb = el.getBoundingClientRect();
      }
      var m = document.createElement('div');
      m.className = 'aal-mark' + (p[1] === 'page' ? ' approve' : '');
      m.textContent = byTarget[k];
      if (eb) {
        m.style.left = (eb.left - pb.left + eb.width - 12) + 'px';
        m.style.top = (eb.top - pb.top - 4) + 'px';
      } else {
        m.style.left = (pb.width - 16) + 'px';
        m.style.top = '4px';
      }
      page.appendChild(m);
    });
  }

  $('aalToggleMarks').onclick = function () {
    showMarks = !showMarks;
    this.classList.toggle('on', showMarks);
    markAll();
  };

  // ---------------- 存取 ----------------
  function save() {
    fetch(API, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(NOTES)
    }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    }).then(function (j) {
      DIRTY = false;
      setFoot('已保存 ' + (j.count || NOTES.length) + ' 条 → ' + (j.path || ''));
      toast('已保存');
    }).catch(function (e) {
      setFoot('保存失败：' + e.message);
      toast('保存失败');
    });
  }
  $('aalSave').onclick = save;

  function load() {
    fetch(API).then(function (r) { return r.json(); }).then(function (j) {
      NOTES = Array.isArray(j) ? j : (j.notes || []);
      renderList(); markAll();
      setFoot(NOTES.length ? ('已载入 ' + NOTES.length + ' 条') : '未保存');
    }).catch(function () { setFoot('离线：无法读取批注（静态打开时正常）'); });
  }

  document.addEventListener('keydown', function (e) {
    if ((e.ctrlKey || e.metaKey) && e.key === 's') { e.preventDefault(); save(); }
  });
  window.addEventListener('beforeunload', function (e) {
    if (DIRTY) { e.preventDefault(); e.returnValue = ''; }
  });

  document.body.classList.add('aal-annot');
  $('aalToggleMarks').classList.add('on');
  refreshSel();
  load();
})();
</script>
"""


def inject(html, offline_hint=False):
    """把面板 CSS/HTML/JS 注入预览页（字符串替换，不走 % 格式化）。

    offline_hint=True 时在面板脚注标明「静态打开无保存」，供 file:// 场景使用。
    """
    head_add = "<style>%s</style>" % PANEL_CSS
    body_add = PANEL_HTML + PANEL_JS
    if offline_hint:
        body_add = body_add.replace(
            "未保存</div>",
            "静态打开：无法保存，请用 aal.py annotate 启动本地服务</div>")
    out = html.replace("</head>", head_add + "</head>", 1)
    out = out.replace("</body>", body_add + "</body>", 1)
    return out
