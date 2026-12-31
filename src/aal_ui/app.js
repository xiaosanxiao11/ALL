/* ============================================================
   AAL 工作台前端 · Ant Design 风格
   三段式：生成 → 修改 → 并入
   ============================================================ */

const $ = (s) => document.querySelector(s);
const $$ = (s) => Array.from(document.querySelectorAll(s));

/* 预览缩放上下限。上限必须低于 WebView2 接管整页缩放的阈值，
   否则缩放会波及标题栏与左右面板（实测超过约 2.5 倍即失控）。 */
const ZOOM_MIN = 0.25;
const ZOOM_MAX = 2.5;

const S = {
  spec: null,
  notes: [],
  metrics: null,
  view: 'edit',         // S3-R3：edit 编辑 / export 导出与并入
  cleanPreview: false,  // 干净预览：隐藏编辑叠层
  gridEdit: false,      // 网格编辑预览（S3-R2 重做）
  zoom: 1,
  fitMode: false,       // 适应宽度模式：窗口变化时自动重算
  fitPageMode: false,   // 整页适配模式（S3-R1）：同时适配宽高
  baseW: 0,             // 预览页 100% 时的像素宽
  baseH: 0,
  curPage: '',          // 当前预览页（单页显示，S3-R1）
  previewBusy: false,   // 预览生成中（只冻结预览区，S3-R1）
  previewSeq: 0,        // 预览请求序号，防旧响应覆盖新预览
  previewDirty: false,  // 有改动尚未生成预览（S3-R2 #20 批量刷新）
  previewTimer: null,   // 防抖计时器
  outline: null,        // 最近一次大纲树（左栏覆盖缺口与编辑共用）
  structMode: 'pages',  // 左栏结构：pages 本规格页面 / outline 全本大纲
  lastReport: '',
  lastVerifyOk: null,
  context: null,
  artifacts: [],
  hasPreview: false,
  notesLoaded: false,
  notesApplied: false,
  appliedNotesRev: null,
  selPage: '',
  selBlock: -1,
  selItem: null,
  selRole: '',
  selItemRole: '',
  selRange: null,
  noteEditorMode: null,
  allowCrossSection: true,   // 页上下移到节边界时允许跨入相邻节
  rev: { spec: null, notes: null },  // 各写目标当前修订号；写入时随请求带回，服务端据此拒陈旧覆盖
};

/* ---------------------------- 状态与提示 ---------------------------- */
function status(msg, kind) {
  $('#stMsg').textContent = msg;
  const d = $('#stDot');
  d.className = 'ft-dot' + (kind ? ' ' + kind : '');
}

function busy(on, text) {
  $('#overlay').hidden = !on;
  if (text) $('#overlayText').textContent = text;
  if (on) status(text || '处理中…', 'busy');
}

/* S3-R1 #8：生成预览只冻结预览区，不遮挡左右栏与工具条。 */
function busyPreview(on, text) {
  S.previewBusy = !!on;
  const mask = $('#previewMask');
  if (mask) mask.hidden = !on;
  const t = $('#previewMaskText');
  if (t && text) t.textContent = text;
  if (on) status(text || '正在生成预览…', 'busy');
  syncStageUi();
}

function drawer(title, body) {
  $('#drawerTitle').textContent = title;
  $('#drawerBody').textContent = body || '(无输出)';
  $('#drawer').hidden = false;
  $('#logMask').hidden = false;
}

function closeDrawer() {
  $('#drawer').hidden = true;
  $('#logMask').hidden = true;
}

async function api(path, opt) {
  const r = await fetch(path, opt);
  const txt = await r.text();
  let data;
  try { data = JSON.parse(txt); } catch { data = { raw: txt }; }
  if (!r.ok) throw new Error(data.error || ('HTTP ' + r.status));
  return data;
}

async function post(path, body) {
  const key = revKey(path);
  let payload;
  if (Array.isArray(body)) {
    // 批注接口既可收裸数组也可收 {notes}；带修订号时统一用对象形态。
    payload = { notes: body };
  } else {
    payload = Object.assign({}, body || {});
  }
  // 写接口要求带回修订号：服务端比对不符即 409，避免基于陈旧内容覆盖。
  if (key && S.rev[key] != null && payload.revision === undefined) {
    payload.revision = S.rev[key];
  }
  const data = await api(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (key && data && typeof data.revision === 'number') S.rev[key] = data.revision;
  return data;
}

/* 写目标 → 修订号槽位。只认页规格编辑接口：切换项目与大纲编辑各有自己的
   revision（大纲返回的是大纲自身的修订号），混用会污染页规格槽位。 */
function revKey(path) {
  if (path === '/api/notes') return 'notes';
  if (path.indexOf('/api/spec/') === 0) return 'spec';
  return null;
}

function esc(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

/* ---------------------------- 工作区视图（S3-R3：取消 1-2-3 阶段门） ---------------------------- */
function viewText() {
  if (S.view === 'export') {
    if (!S.artifacts.length) return '导出与并入：尚未出件';
    if (S.lastVerifyOk === true) return '导出与并入：校验通过，可查看产物';
    if (S.lastVerifyOk === false) return '导出与并入：校验未通过，请查看报告';
    return '导出与并入：已有产物 ' + S.artifacts.length + ' 个，尚未校验';
  }
  if (!S.hasPreview) {
    return S.spec ? ('编辑：已加载页规格 ' + (S.spec.meta?.['版本'] || '') + '；尚未生成预览') : '编辑：就绪';
  }
  if (!S.notesLoaded) return '编辑：正在载入批注…';
  if (!S.notes.length) return '编辑：暂无批注，可在预览中选中对象后加入';
  return S.notesApplied ? ('编辑：已应用 ' + S.notes.length + ' 条批注')
    : ('编辑：待应用 ' + S.notes.length + ' 条批注');
}

function setView(v) {
  S.view = v === 'export' ? 'export' : 'edit';
  const edit = S.view === 'edit';
  const exp = S.view === 'export';
  document.body.classList.toggle('view-edit', edit);
  document.body.classList.toggle('view-export', exp);
  $$('#viewSwitch .view-btn').forEach((b) => {
    const on = b.dataset.view === S.view;
    b.classList.toggle('active', on);
    b.setAttribute('aria-selected', on ? 'true' : 'false');
  });
  $$('.tb-group').forEach((g) => { g.hidden = g.dataset.panel !== S.view; });
  [['#secSpec', edit], ['#secGridInfo', edit], ['#secPages', edit], ['#secEdit', edit], ['#secNotes', edit],
    ['#secNotesSummary', edit], ['#secNext', false], ['#secResult', exp],
    ['#previewArea', edit], ['#resultArea', exp], ['#tbZoom', edit], ['#tbPager', edit],
    ['#btnRefreshPreview', edit], ['#btnCleanPreview', edit],
    ['#btnPreviewEdit', edit], ['#btnPreviewGrid', edit]].forEach(([sel, on]) => {
    const el = $(sel);
    if (el) el.hidden = !on;
  });
  if (edit) {
    if (S.cleanPreview) setPreviewMode('edit');
    syncPreviewChrome();
    updatePager();
    renderPagePanel();
    if (S.gridEdit) ensureGridOverlay();
  } else {
    loadStatus();
  }
  syncStageUi();
  status(viewText());
}

function setPreviewMode(mode) {
  const m = mode === 'grid' ? 'grid' : (mode === 'clean' ? 'clean' : 'edit');
  S.cleanPreview = m === 'clean';
  S.gridEdit = m === 'grid';
  document.body.classList.toggle('clean-preview', S.cleanPreview);
  const exit = $('#btnExitClean');
  if (exit) exit.hidden = !S.cleanPreview;
  [['#btnPreviewEdit', 'edit'], ['#btnPreviewGrid', 'grid'], ['#btnCleanPreview', 'clean']].forEach(([sel, key]) => {
    const b = $(sel);
    if (b) b.classList.toggle('active', key === m);
  });
  const modeLabel = $('#previewModeLabel');
  if (modeLabel) modeLabel.textContent = m === 'clean' ? '干净预览' : (m === 'grid' ? '网格编辑' : '编辑预览');
  if (typeof updateTopStats === 'function') updateTopStats();
  syncPreviewChrome();
  if (S.gridEdit) ensureGridOverlay();
  else clearGridOverlay();
  renderGridInfo();
  status(S.cleanPreview ? '干净预览：已隐藏编辑叠层（Esc 退出）'
    : (S.gridEdit ? '网格编辑：点击块选中，拖动块移动，拖右下角改尺寸' : viewText()));
}

function setCleanPreview(on) {
  setPreviewMode(on ? 'clean' : (S.gridEdit ? 'grid' : 'edit'));
}

$$('.view-btn').forEach((b) => {
  b.onclick = () => setView(b.dataset.view);
});

/* ============================ 缩放（核心修复） ============================
   原实现：iframe 用 transform:scale() → 只视觉缩放，不改变布局尺寸，
           滚动条与居中全错，且内容溢出容器。
   现实现：iframe 内部用 WebView/Chromium 自带的缩放级别（zoom 属性），
           容器尺寸随之变化，滚动与居中由外层负责。
   ========================================================================= */
function applyZoom(z, opts) {
  const o = opts || {};
  const f = $('#previewFrame');
  if (!f) return;
  // 上限 2.5、下限 0.25：超过上限时 WebView2 会接管整页缩放，
  // 表现为整个界面（含标题栏、左右面板）一起变大，必须卡住。
  S.zoom = Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, z));
  if (!o.silent) { S.fitMode = false; S.fitPageMode = false; }
  $('#zoomVal').textContent = Math.round(S.zoom * 100) + '%';

  const stage = $('#previewStage');
  const w = Math.round(S.baseW * S.zoom);
  const h = Math.round(S.baseH * S.zoom);
  stage.style.width = w + 'px';
  stage.style.height = h + 'px';

  // 关键：改 iframe 内部缩放，而不是外层 transform
  try {
    const d = f.contentDocument;
    const win = f.contentWindow;
    if (d && win) {
      d.documentElement.style.zoom = S.zoom;
      // zoom 后 documentElement 尺寸仍是 100%，需撑开 body 让滚动正确
      d.body.style.width = S.baseW + 'px';
      hookFrameWheel(d);
    }
  } catch (_) { /* iframe 未加载完成 */ }
  if (!o.silent) status('缩放 ' + Math.round(S.zoom * 100) + '%');
}

/* 在 iframe 内部拦截 Ctrl+滚轮。
   为什么必须这样：滚轮事件发生在 iframe 内部时不会冒泡到父窗口，
   父窗口的 capture 监听收不到（实测 parent 命中 0 次）。若不拦，
   WebView2 会接管并缩放整个界面。 */
function hookFrameWheel(doc) {
  if (!doc || doc.__aalWheelHooked) return;
  doc.__aalWheelHooked = true;
  doc.addEventListener('wheel', (e) => {
    if (e.ctrlKey) {
      e.preventDefault();
      e.stopPropagation();
      applyZoom(S.zoom + (e.deltaY < 0 ? 0.1 : -0.1));
      return;
    }
    // S3-R1 #1：预览内滚轮翻页（一次手势一页；首尾停住）
    if (Math.abs(e.deltaY) < 4) return;
    e.preventDefault();
    e.stopPropagation();
    wheelStep(e.deltaY > 0 ? 1 : -1);
  }, { passive: false, capture: true });
  // 兜底：拦掉 iframe 内的整页缩放快捷键
  doc.addEventListener('keydown', (e) => {
    if (!(e.ctrlKey || e.metaKey)) {
      if (['PageDown', 'PageUp', 'Home', 'End'].includes(e.key)) {
        e.preventDefault();
        e.stopPropagation();
        if (e.key === 'PageDown') stepPage(1);
        else if (e.key === 'PageUp') stepPage(-1);
        else if (e.key === 'Home') goFirstPage();
        else goLastPage();
      }
      return;
    }
    if (!(e.ctrlKey || e.metaKey)) return;
    if (!['+', '=', '-', '_', '0'].includes(e.key)) return;
    e.preventDefault();
    e.stopPropagation();
    if (e.key === '0') applyZoom(1);
    else applyZoom(S.zoom + (e.key === '-' || e.key === '_' ? -0.1 : 0.1));
  }, { capture: true });
}

/* 量出预览页在 100% 下的自然尺寸（A4 横向 420mm ≈ 1587px @96dpi） */
function measureBase() {
  const f = $('#previewFrame');
  try {
    const d = f.contentDocument;
      const pg = d && (d.querySelector('.page.aal-cur') || d.querySelector('.page'));
    if (pg) {
      const r = pg.getBoundingClientRect();
      // 清掉可能残留的 zoom 再量
      const oldZoom = d.documentElement.style.zoom;
      d.documentElement.style.zoom = '1';
      const r2 = pg.getBoundingClientRect();
      d.documentElement.style.zoom = oldZoom || '';
      S.baseW = Math.round(r2.width);
      S.baseH = Math.round(r2.height);
      return true;
    }
  } catch (_) { /* ignore */ }
  // 回退：按 A4 横向 420×297mm @96dpi 估算
  S.baseW = Math.round(420 / 25.4 * 96);
  S.baseH = Math.round(297 / 25.4 * 96);
  return false;
}

function zoomFit() {
  const area = $('#previewScroll');
  if (!area || !S.baseW) return;
  S.fitMode = true;
  const avail = area.clientWidth - 40;   // 减去 padding
  applyZoom(avail / S.baseW, { silent: true });
  status('适应宽度 ' + Math.round(S.zoom * 100) + '%');
}

/* ============================ 页规格 ============================ */
/* ============================ S3-R1：单页预览与翻页 ============================ */
function pageIds() {
  const sheets = (S.spec && S.spec.sheets) || [];
  return sheets.map((sh) => sh.id);
}

function currentSheet() {
  const sheets = (S.spec && S.spec.sheets) || [];
  return sheets.find((sh) => sh.id === S.curPage)
    || sheets.find((sh) => sh.id === S.selPage)
    || sheets[0] || null;
}

function applyPageView() {
  const d = previewDoc();
  if (!d) return;
  try {
    const rootStyle = getComputedStyle(document.documentElement);
    const accent = rootStyle.getPropertyValue('--ui-color-accent').trim() || '#0958d9';
    const onAccent = rootStyle.getPropertyValue('--ui-color-on-accent').trim() || '#ffffff';
    const mono = rootStyle.getPropertyValue('--ui-font-family-mono').trim() || 'monospace';
    const danger = rootStyle.getPropertyValue('--ui-color-danger').trim() || '#cf1322';
    const gridLine = rootStyle.getPropertyValue('--ui-color-grid-line').trim() || 'rgba(0,0,0,.45)';
    let st = d.getElementById('aalPageStyle');
    if (!st) {
      st = d.createElement('style');
      st.id = 'aalPageStyle';
      st.textContent = '.page{display:none !important;}'
        + '.page.aal-cur{display:block !important;margin:0 auto !important;}'
        + 'html,body{overflow:hidden !important;}'
        + '.hint{display:none !important;}'
        + '.aal-clean .aal-target{outline:none !important;}'
        + '.aal-clean .page-tag,.aal-clean .hint{display:none !important;}'
        + '.aal-edit-overlay .blk{outline:0.35mm dashed ' + accent + ' !important;outline-offset:0.4mm;}'
        + '.aal-edit-overlay .blk::after{content:attr(data-aal-info);position:absolute;left:0;top:0;z-index:6;'
        + 'max-width:100%;padding:0.6mm 1.2mm;background:' + accent + ';color:' + onAccent + ';'
        + 'font-family:' + mono + ';font-size:6pt;line-height:1.35;white-space:nowrap;overflow:hidden;'
        + 'text-overflow:ellipsis;pointer-events:none;}'
        + '.aal-clean .blk{outline:none !important;}'
        + '.aal-clean .blk::after{display:none !important;}'
        + '.aal-grid-edit .blk{cursor:pointer;}'
        + '.aal-grid-edit .blk.aal-grid-selected{cursor:move;}'
        + '.aal-grid-layer{position:absolute;z-index:4;pointer-events:none;box-sizing:border-box;'
        + 'border:0.3mm solid ' + accent + ';background-image:'
        + 'linear-gradient(to right,' + gridLine + ' 0.2mm,transparent 0.2mm),'
        + 'linear-gradient(to bottom,' + gridLine + ' 0.2mm,transparent 0.2mm);'
        + 'background-size:calc(100% / 12) calc(100% / 4);}'
        + '.aal-grid-handle{position:absolute;z-index:8;width:4.2mm;height:4.2mm;margin-left:-2.1mm;'
        + 'margin-top:-2.1mm;background:' + accent + ';border:0.3mm solid ' + onAccent + ';'
        + 'border-radius:0.8mm;cursor:nwse-resize;pointer-events:auto;touch-action:none;}'
        + '.aal-grid-conflict{outline:0.5mm solid ' + danger + ' !important;}'
        + '.aal-grid-conflict-cell{position:absolute;z-index:5;pointer-events:none;'
        + 'background:' + danger + ';opacity:.22;}'
        + '.aal-clean .aal-grid-layer,.aal-clean .aal-grid-handle{display:none !important;}';
      d.head.appendChild(st);
    }
    syncPreviewBlockInfo();
    syncPreviewChrome();
    const pages = Array.from(d.querySelectorAll('.page'));
    let found = false;
    pages.forEach((p) => {
      const on = p.id === S.curPage;
      p.classList.toggle('aal-cur', on);
      if (on) found = true;
    });
    if (!found && pages.length) {
      pages[0].classList.add('aal-cur');
      S.curPage = pages[0].id || S.curPage;
    }
  } catch (_) { /* iframe 未加载完成 */ }
}

/* 编辑预览：块边框与块信息显示在预览窗口内；干净预览时由 .aal-clean 隐藏。 */
function syncPreviewBlockInfo() {
  const d = previewDoc();
  if (!d) return;
  const sheets = (S.spec && S.spec.sheets) || [];
  d.querySelectorAll('.blk').forEach((el) => {
    const pid = el.dataset.page;
    const bi = Number(el.dataset.block);
    const sh = sheets.find((x) => x.id === pid);
    const b = sh && (sh.blocks || [])[bi];
    if (b) {
      const grid = b.role === 'figure'
        ? `c${b.col}+${b.span}`
        : `c${b.col}+${b.span} r${b.row}+${b.rows || 1}`;
      el.setAttribute('data-aal-info', `${b.role} #${bi} · ${grid}`);
    } else {
      el.setAttribute('data-aal-info', `${el.dataset.role || 'block'} #${bi}`);
    }
  });
}

function syncPreviewChrome() {
  const d = previewDoc();
  if (!d || !d.body) return;
  d.body.classList.toggle('aal-clean', !!S.cleanPreview);
  d.body.classList.toggle('aal-edit-overlay', S.view === 'edit' && !S.cleanPreview);
  d.body.classList.toggle('aal-grid-edit', S.view === 'edit' && S.gridEdit && !S.cleanPreview);
}

/* ============================ S3-R2 重做：预览内网格编辑 ============================ */
function gridDims() {
  const pg = (S.spec && S.spec.page) || {};
  const size = pg.size_mm || [420, 297];
  const mg = pg.margin_mm || { top: 15, bottom: 15, left: 20, right: 15 };
  return {
    left: mg.left, top: mg.top,
    w: size[0] - mg.left - mg.right,
    h: size[1] - mg.top - mg.bottom,
  };
}

function gridPageEl(d) {
  return d.querySelector('.page.aal-cur') || d.querySelector('.page');
}

function ensureGridOverlay() {
  const d = previewDoc();
  if (!d) return;
  d.querySelectorAll('.aal-grid-layer').forEach((el) => el.remove());
  if (!S.gridEdit || S.cleanPreview || S.view !== 'edit') return;
  const page = gridPageEl(d);
  if (!page) return;
  const dim = gridDims();
  const layer = d.createElement('div');
  layer.className = 'aal-grid-layer';
  layer.style.left = dim.left + 'mm';
  layer.style.top = dim.top + 'mm';
  layer.style.width = dim.w + 'mm';
  layer.style.height = dim.h + 'mm';
  page.appendChild(layer);
  syncGridSelection();
}

function clearGridOverlay() {
  const d = previewDoc();
  if (!d) return;
  d.querySelectorAll('.aal-grid-layer,.aal-grid-handle,.aal-grid-conflict-cell').forEach((el) => el.remove());
  d.querySelectorAll('.blk.aal-grid-selected,.blk.aal-grid-conflict').forEach((el) => {
    el.classList.remove('aal-grid-selected', 'aal-grid-conflict');
  });
  showPreviewGridAlert('', '');
}

function positionGridHandle(handle, cand, dim) {
  if (!handle) return;
  const cellW = dim.w / GRID_COLS;
  const cellH = dim.h / GRID_ROWS;
  handle.style.left = ((cand.col + cand.span) * cellW) + 'mm';
  handle.style.top = ((cand.row + cand.rows) * cellH) + 'mm';
}

/* S3-R6：figure 块由 vband 纵向定位，用渲染后的 top／height 换算网格行，仅作手柄与冲突占用用 */
function figureGridPos(el, dim) {
  const cellH = dim.h / GRID_ROWS;
  const top = parseFloat(el && el.style.top) || 0;
  const h = parseFloat(el && el.style.height) || cellH;
  const row = Math.max(0, Math.min(GRID_ROWS - 1, Math.round((top - dim.top) / cellH)));
  const rows = Math.max(1, Math.min(GRID_ROWS - row, Math.round(h / cellH)));
  return { row, rows };
}

function syncGridSelection() {
  const d = previewDoc();
  if (!d) return;
  d.querySelectorAll('.aal-grid-handle').forEach((el) => el.remove());
  d.querySelectorAll('.blk.aal-grid-selected').forEach((el) => el.classList.remove('aal-grid-selected'));
  if (!S.gridEdit || S.cleanPreview || S.selBlock < 0) return;
  const layer = d.querySelector('.aal-grid-layer');
  if (!layer) return;
  const page = gridPageEl(d);
  const pid = page && page.id;
  if (!pid || pid !== S.curPage) return;
  const el = d.querySelector(`.blk[data-page="${pid}"][data-block="${S.selBlock}"]`);
  if (!el) return;
  el.classList.add('aal-grid-selected');
  const sh = currentSheet();
  const b = sh && (sh.blocks || [])[S.selBlock];
  if (!b) return;
  const dim = gridDims();
  let pos;
  if (b.role === 'figure') {
    pos = Object.assign({}, figureGridPos(el, dim), { col: b.col, span: b.span || 1 });
  } else {
    if (typeof b.row !== 'number') return;
    pos = { col: b.col, row: b.row, span: b.span || 1, rows: b.rows || 1 };
  }
  const handle = d.createElement('div');
  handle.className = 'aal-grid-handle';
  handle.dataset.page = pid;
  handle.dataset.block = String(S.selBlock);
  positionGridHandle(handle, pos, dim);
  layer.appendChild(handle);
}

function applyBlockStyle(el, b, dim) {
  if (!el || !b) return;
  const cellW = dim.w / GRID_COLS;
  const cellH = dim.h / GRID_ROWS;
  el.style.left = (dim.left + b.col * cellW) + 'mm';
  el.style.width = ((b.span || 1) * cellW) + 'mm';
  if (b.role === 'figure') return;   /* 图框纵向由 vband 决定，不随网格行改 top／height */
  el.style.top = (dim.top + b.row * cellH) + 'mm';
  el.style.height = ((b.rows || 1) * cellH) + 'mm';
}

function showPreviewGridAlert(kind, msg) {
  const el = $('#previewGridAlert');
  if (!el) return;
  el.className = 'grid-alert preview-grid-alert' + (kind ? ' ' + kind : '');
  el.textContent = msg || '';
  el.hidden = !msg;
}

function clearPreviewGridConflict() {
  const d = previewDoc();
  if (!d) return;
  d.querySelectorAll('.blk.aal-grid-conflict').forEach((el) => el.classList.remove('aal-grid-conflict'));
  d.querySelectorAll('.aal-grid-conflict-cell').forEach((el) => el.remove());
}

function paintPreviewGridConflict(conf, bi) {
  const d = previewDoc();
  if (!d) return;
  clearPreviewGridConflict();
  if (!conf || !conf.blocks.length) return;
  conf.blocks.forEach((j) => {
    const el = d.querySelector(`.blk[data-page="${S.curPage}"][data-block="${j}"]`);
    if (el) el.classList.add('aal-grid-conflict');
  });
  const dragEl = d.querySelector(`.blk[data-page="${S.curPage}"][data-block="${bi}"]`);
  if (dragEl) dragEl.classList.add('aal-grid-conflict');
  const layer = d.querySelector('.aal-grid-layer');
  if (!layer) return;
  const cellW = 100 / GRID_COLS;
  const cellH = 100 / GRID_ROWS;
  conf.cells.forEach(([c, r]) => {
    const cell = d.createElement('div');
    cell.className = 'aal-grid-conflict-cell';
    cell.style.left = (c * cellW) + '%';
    cell.style.top = (r * cellH) + '%';
    cell.style.width = cellW + '%';
    cell.style.height = cellH + '%';
    layer.appendChild(cell);
  });
}

function selectPreviewBlock(pid, bi) {
  const sh = ((S.spec && S.spec.sheets) || []).find((x) => x.id === pid);
  const b = sh && (sh.blocks || [])[bi];
  S.curPage = pid;
  S.selPage = pid;
  S.selBlock = bi;
  S.selItem = null;
  S.selRange = null;
  S.selRole = b ? (b.role || '') : '';
  S.selItemRole = '';
  const d = previewDoc();
  if (d) {
    d.querySelectorAll('.aal-target').forEach((n) => n.classList.remove('aal-target'));
    const el = d.querySelector(`.blk[data-page="${pid}"][data-block="${bi}"]`);
    if (el) el.classList.add('aal-target');
  }
  renderTree();
  renderSelectionPanel();
  renderPagePanel();
  renderNotesSummary();
  renderGridInfo();
  syncGridSelection();
  status('已选中 ' + pid + ' · 块' + bi, 'ok');
}

function renderGridInfo() {
  const box = $('#gridInfo');
  const hint = $('#gridInfoHint');
  if (!box) return;
  const sh = currentSheet();
  if (!sh) {
    box.innerHTML = '<span class="muted">尚未加载页规格</span>';
    if (hint) hint.textContent = '';
    return;
  }
  const pg = (S.spec && S.spec.page) || {};
  const size = pg.size_mm || [420, 297];
  const dim = gridDims();
  const b = (sh.blocks || [])[S.selBlock];
  let html = '<dl class="kv">'
    + `<dt>网格</dt><dd>${GRID_COLS} × ${GRID_ROWS} 格</dd>`
    + `<dt>开本</dt><dd>${esc(size[0] + ' × ' + size[1] + ' mm')}</dd>`
    + `<dt>内容区</dt><dd>${esc(dim.w.toFixed(1) + ' × ' + dim.h.toFixed(1) + ' mm')}</dd>`
    + '</dl>';
  if (b) {
    const grid = b.role === 'figure'
      ? `c${b.col}+${b.span}`
      : `c${b.col}+${b.span} r${b.row}+${b.rows || 1}`;
    const bw = (b.span || 1) * dim.w / GRID_COLS;
    const bh = b.role === 'figure' ? null : (b.rows || 1) * dim.h / GRID_ROWS;
    html += '<dl class="kv">'
      + `<dt>选中块</dt><dd>#${S.selBlock} · ${esc(b.role || '')}</dd>`
      + `<dt>网格</dt><dd>${esc(grid)}</dd>`
      + `<dt>尺寸</dt><dd>${esc(bw.toFixed(1) + (bh != null ? ' × ' + bh.toFixed(1) : '') + ' mm')}</dd>`
      + (b.role === 'figure' ? `<dt>纵向</dt><dd>vband ${esc(b.vband || 'main')}</dd>` : '')
      + '</dl>';
    if (b.role === 'figure') {
      html += '<div class="ctx-actions" id="figVbandActions">'
        + ['top', 'main', 'bottom'].map((v) => `<button class="ant-btn ant-btn-sm${(b.vband || 'main') === v ? ' ant-btn-primary' : ''}" type="button" data-vband="${v}" title="图框纵向区间">${v}</button>`).join('')
        + '</div><div class="grid-tip">图框按 vband 三档定位纵向；网格拖拽只改横向位置与栏宽。</div>';
    }
    if (hint) hint.textContent = '#' + S.selBlock;
  } else {
    html += '<div class="grid-tip">' + (S.gridEdit
      ? '在预览中点击块选中；选中后拖动块移动，或拖右下角圆点改尺寸；松开写回副本。'
      : '在预览中点击块可查看网格与块信息；切到「网格编辑」可直接拖动调整。') + '</div>';
    if (hint) hint.textContent = '';
  }
  box.innerHTML = html;
  box.querySelectorAll('[data-vband]').forEach((btn) => {
    btn.onclick = () => setFigureVband(sh.id, S.selBlock, btn.dataset.vband);
  });
}

async function setFigureVband(page, bi, vband) {
  try {
    const r = await post('/api/spec/block', { page, block: bi, vband });
    if (!r.ok) throw new Error(r.error || '切换 vband 失败');
    status('图框纵向位置：' + vband, 'ok');
    await loadSpec();
    ensureGridOverlay();
    if (S.hasPreview) markPreviewDirty();
  } catch (e) {
    status('切换 vband 失败：' + e.message, 'err');
  }
}

function hookFrameGrid(doc) {
  if (!doc || doc.__aalGridHooked) return;
  doc.__aalGridHooked = true;
  doc.addEventListener('pointerdown', (e) => {
    if (!S.gridEdit || S.cleanPreview || S.view !== 'edit') return;
    if (!e.target || !e.target.closest) return;
    const handle = e.target.closest('.aal-grid-handle');
    const blk = e.target.closest('.blk');
    if (handle) {
      e.preventDefault();
      e.stopPropagation();
      startPreviewGridDrag(doc, handle.dataset.page, Number(handle.dataset.block), true, e);
      return;
    }
    if (!blk) return;
    const pid = blk.dataset.page;
    const bi = Number(blk.dataset.block);
    if (!(S.selPage === pid && S.selBlock === bi)) {
      e.preventDefault();
      e.stopPropagation();
      selectPreviewBlock(pid, bi);
      return;
    }
    e.preventDefault();
    e.stopPropagation();
    startPreviewGridDrag(doc, pid, bi, false, e);
  }, true);
}

function startPreviewGridDrag(doc, pid, bi, isHandle, ev) {
  const sh = ((S.spec && S.spec.sheets) || []).find((x) => x.id === pid);
  const b = sh && (sh.blocks || [])[bi];
  const pageEl = gridPageEl(doc);
  const layer = doc.querySelector('.aal-grid-layer');
  const el = doc.querySelector(`.blk[data-page="${pid}"][data-block="${bi}"]`);
  if (!sh || !b || !pageEl || !layer || !el) return;
  const rect = layer.getBoundingClientRect();
  if (!rect.width || !rect.height) return;
  const dim = gridDims();
  const cellW = rect.width / GRID_COLS;
  const cellH = rect.height / GRID_ROWS;
  const startX = ev.clientX;
  const startY = ev.clientY;
  const isFigure = b.role === 'figure';
  const figPos = isFigure ? figureGridPos(el, dim) : null;
  const startCol = b.col;
  const startRow = isFigure ? figPos.row : b.row;
  const startSpan = b.span || 1;
  const startRows = isFigure ? figPos.rows : (b.rows || 1);
  let lastCand = null;
  let lastConf = null;
  const move = (e) => {
    const dx = e.clientX - startX;
    const dy = e.clientY - startY;
    let col = startCol;
    let row = startRow;
    let span = startSpan;
    let rows = startRows;
    if (isHandle) {
      span = Math.max(1, Math.min(GRID_COLS - startCol, Math.round(startSpan + dx / cellW)));
      if (!isFigure) rows = Math.max(1, Math.min(GRID_ROWS - startRow, Math.round(startRows + dy / cellH)));
    } else {
      col = Math.max(0, Math.min(GRID_COLS - span, Math.round(startCol + dx / cellW)));
      if (!isFigure) row = Math.max(0, Math.min(GRID_ROWS - rows, Math.round(startRow + dy / cellH)));
    }
    lastCand = { col, row, span, rows };
    lastConf = gridConflicts(sh, bi, lastCand);
    applyBlockStyle(el, isFigure ? { col, span, role: 'figure' } : lastCand, dim);
    const hp = isFigure ? { col, span, row: startRow, rows: startRows } : lastCand;
    positionGridHandle(doc.querySelector('.aal-grid-handle'), hp, dim);
    paintPreviewGridConflict(lastConf, bi);
    if (lastConf.blocks.length) {
      showPreviewGridAlert('hard', '硬冲突：与块 ' + lastConf.blocks.join('、')
        + ' 在 ' + lastConf.cells.length + ' 格重叠；松手不会写回。');
    } else {
      showPreviewGridAlert('', '');
    }
  };
  const up = async () => {
    doc.removeEventListener('pointermove', move);
    doc.removeEventListener('pointerup', up);
    doc.removeEventListener('pointercancel', up);
    if (!lastCand) return;
    if (lastConf && lastConf.blocks.length) {
      applyBlockStyle(el, b, dim);
      clearPreviewGridConflict();
      syncGridSelection();
      showPreviewGridAlert('hard', '硬冲突，未写回：原布局保持不变。');
      status('硬冲突，未写回；原布局保持不变', 'err');
      return;
    }
    try {
      let r;
      if (isFigure) {
        /* 图框不改契约：横向位置与跨栏走既有 spec/block（纵向由 vband 三档控制） */
        r = await post('/api/spec/block', { page: pid, block: bi, col: lastCand.col, span: lastCand.span });
      } else {
        const body = isHandle
          ? { page: pid, block: bi, x: startCol / GRID_COLS, y: startRow / GRID_ROWS,
              span: lastCand.span, rows: lastCand.rows }
          : { page: pid, block: bi, x: lastCand.col / GRID_COLS, y: lastCand.row / GRID_ROWS };
        r = await post('/api/spec/drag', body);
      }
      if (!r.ok) throw new Error(r.error || '拖拽写回失败');
      await loadSpec();
      S.lastReport = '';
      S.selPage = pid;
      S.selBlock = bi;
      syncPreviewBlockInfo();
      ensureGridOverlay();
      renderGridInfo();
      renderSelectionPanel();
      const g = r.grid || {};
      if ((r.warnings || []).length) {
        showPreviewGridAlert('soft', '已写回；版式告警 ' + r.warnings.length + ' 条：'
          + r.warnings.join('；'));
      } else {
        showPreviewGridAlert('', '');
      }
      status(isFigure ? ('已写回图框 c' + lastCand.col + '+' + lastCand.span + '；预览将自动刷新')
        : ('已写回 c' + g.col + '+' + g.span + ' r' + g.row + '+' + g.rows + '；预览将自动刷新'), 'ok');
      markPreviewDirty();
    } catch (e) {
      applyBlockStyle(el, b, dim);
      clearPreviewGridConflict();
      syncGridSelection();
      showPreviewGridAlert('hard', '拖拽写回失败：' + e.message);
      status('拖拽写回失败：' + e.message, 'err');
    }
  };
  doc.addEventListener('pointermove', move);
  doc.addEventListener('pointerup', up);
  doc.addEventListener('pointercancel', up);
}

function updatePager() {
  const ids = pageIds();
  const i = ids.indexOf(S.curPage);
  const ind = $('#pageIndicator');
  if (ind) ind.textContent = ids.length ? ('第 ' + (i >= 0 ? i + 1 : 1) + '/' + ids.length + ' 页') : '—';
  const first = $('#btnFirstPage');
  const prev = $('#btnPrevPage');
  const next = $('#btnNextPage');
  if (first) first.disabled = i <= 0;
  if (prev) prev.disabled = i <= 0;
  if (next) next.disabled = i < 0 || i >= ids.length - 1;
}

function pageMetrics(pid) {
  const pages = (S.metrics && S.metrics.pages) || [];
  return pages.find((p) => p.id === pid) || null;
}

function pageNotes(pid) {
  return (S.notes || []).filter((n) => n.page === pid);
}

/* 本页告警定位：按告警文本中的角色匹配到块并高亮；匹配不到则高亮整页。 */
function locateWarning(w, mp) {
  const d = previewDoc();
  const pid = S.curPage;
  clearPreviewHighlight();
  if (!d) {
    status('本页告警：' + w, 'busy');
    return;
  }
  const details = (mp && mp.detail) || [];
  let bi = -1;
  for (let i = 0; i < details.length; i += 1) {
    const role = details[i] && details[i].role;
    if (role && String(w).includes(role)) { bi = i; break; }
  }
  let el = null;
  if (bi >= 0) el = d.querySelector(`.blk[data-page="${pid}"][data-block="${bi}"]`);
  if (!el) el = d.querySelector(`.page[id="${pid}"]`);
  if (el) {
    el.classList.add('aal-target');
    setTimeout(() => el.classList.remove('aal-target'), 2000);
    status('已定位告警：' + w, 'busy');
  } else {
    status('本页告警：' + w, 'busy');
  }
}

/* 右栏按当前页重排（S3-R1 #2）：当前页标题／页码 → 本页块数与告警 → 本页批注 → 折叠规格信息。 */
function renderPagePanel() {
  const box = $('#pageInfo');
  const no = $('#pageNo');
  if (!box) return;
  const sh = currentSheet();
  if (!sh) {
    box.innerHTML = '<span class="muted">尚未加载页规格</span>';
    if (no) no.textContent = '';
    return;
  }
  const ids = pageIds();
  const idx = ids.indexOf(sh.id);
  const pid = sh.id;
  if (no) no.textContent = ids.length ? ((idx + 1) + '/' + ids.length) : '';
  const mp = pageMetrics(pid);
  const warns = (mp && mp.warn) || [];
  const notes = pageNotes(pid);
  const title = [sh.section || '', sh.title || ''].filter(Boolean).join(' ');
  let html = '<div class="page-info-title">' + esc(title || '（未命名页）') + '</div>';
  html += '<div class="page-info-meta">' + esc(pid)
    + ' · ' + ((sh.blocks || []).length) + ' 块'
    + (mp ? ' · 告警 ' + warns.length + ' 条' : ' · 尚未生成预览')
    + ' · 批注 ' + notes.length + ' 条</div>';
  if (warns.length) {
    html += '<div class="page-warn-list">' + warns.map((w, wi) =>
      `<button class="page-warn" type="button" data-warn="${wi}" title="${esc(w)}">⚠ ${esc(w)}</button>`
    ).join('') + '</div>';
  }
  if (notes.length) {
    html += '<div class="page-note-list">' + notes.map((n, ni) =>
      `<button class="page-note-row" type="button" data-note="${ni}" title="定位本页批注">`
      + `<span class="note-tag">${esc(ACT_NAME[n.action] || n.action)}</span>`
      + `<span>${esc((n.value || n.new || n.quote || '') + '').slice(0, 40)}</span></button>`
    ).join('') + '</div>';
  }
  box.innerHTML = html;
  box.querySelectorAll('.page-warn').forEach((b) => {
    b.onclick = () => {
      const w = warns[Number(b.dataset.warn)];
      locateWarning(w, mp);
    };
  });
  box.querySelectorAll('.page-note-row').forEach((b) => {
    b.onclick = () => {
      const n = notes[Number(b.dataset.note)];
      if (!n) return;
      scrollToPage(n.page, n.block != null ? n.block : null, n.item != null ? n.item : null);
    };
  });
  // 接下来提示随当前页变化
  const hint = $('#nextHint');
  if (hint) {
    if (!S.hasPreview) {
      hint.textContent = '点「生成预览」后逐页审阅；生成只冻结预览区，左右栏仍可查看。';
    } else if (warns.length) {
      hint.textContent = '当前页有 ' + warns.length + ' 条告警；翻页继续审阅，或进入修改处理。';
    } else if (notes.length) {
      hint.textContent = '当前页有 ' + notes.length + ' 条批注；进入修改阶段应用并刷新预览。';
    } else {
      hint.textContent = '当前页无告警；可翻页继续审阅，或进入修改进行批注／改字。';
    }
  }
  renderGridInfo();
  updateTopStats();
}

function setCurrentPage(pid, opts) {
  const o = opts || {};
  const ids = pageIds();
  if (!ids.length) {
    S.curPage = '';
    updatePager();
    renderPagePanel();
    return;
  }
  let next = pid;
  if (!ids.includes(next)) next = ids[0];
  const changed = S.curPage !== next;
  S.curPage = next;
  if (changed) {
    if (S.selPage !== next) {
      S.selPage = next;
      S.selBlock = -1;
      S.selItem = null;
      S.selRange = null;
    }
    applyPageView();
    renderTree();
    renderSelectionPanel();
    closeNoteEditor();
    if (o.keepHighlight !== true) clearPreviewHighlight();
  }
  updatePager();
  renderPagePanel();
  renderNotesSummary();
}

function stepPage(delta) {
  const ids = pageIds();
  if (!ids.length) return;
  const i = ids.indexOf(S.curPage);
  const next = Math.max(0, Math.min(ids.length - 1, (i < 0 ? 0 : i) + delta));
  if (next === i) {
    status(delta > 0 ? '已是最后一页' : '已是第一页', 'busy');
    return;
  }
  setCurrentPage(ids[next]);
  const sh = currentSheet();
  status('第 ' + (next + 1) + '/' + ids.length + ' 页'
    + (sh ? ' · ' + [sh.section || '', sh.title || ''].filter(Boolean).join(' ') : ''), 'ok');
}

let pageWheelLock = 0;
function wheelStep(delta) {
  const now = Date.now();
  if (now - pageWheelLock < 320) return;
  pageWheelLock = now;
  stepPage(delta);
}

function goFirstPage() {
  const ids = pageIds();
  if (!ids.length) return;
  setCurrentPage(ids[0]);
  status('已回到开头（第 1/' + ids.length + ' 页）', 'ok');
}

function goLastPage() {
  const ids = pageIds();
  if (!ids.length) return;
  setCurrentPage(ids[ids.length - 1]);
  status('已到最后一页（第 ' + ids.length + '/' + ids.length + ' 页）', 'ok');
}

/* 整页适配：同时按预览区宽高缩放；与既有按宽适配 zoomFit 分开保留。 */
function zoomFitPage() {
  const area = $('#previewScroll');
  if (!area || !S.baseW || !S.baseH) return;
  S.fitMode = true;
  S.fitPageMode = true;
  const availW = area.clientWidth - 40;
  const availH = (area.clientHeight || 0) - 40;
  const z = availH > 0 ? Math.min(availW / S.baseW, availH / S.baseH) : availW / S.baseW;
  applyZoom(z, { silent: true });
  status('整页适配 ' + Math.round(S.zoom * 100) + '%');
}

async function loadSpec() {
  try {
    S.spec = await api('/api/spec');
    try {
      const rev = await api('/api/spec/revision');
      S.rev.spec = rev.revision;
    } catch { S.rev.spec = null; }
    renderSpec();
    renderTree();
    renderGridBoard();
    if (!S.curPage || !pageIds().includes(S.curPage)) S.curPage = pageIds()[0] || '';
    updatePager();
    renderPagePanel();
    loadOutline();
    renderSelectionPanel();
    renderNotesSummary();
    loadHistory();
    syncStageUi();
    status('已加载页规格 ' + (S.spec.meta?.['版本'] || ''), 'ok');
  } catch (e) {
    status('加载页规格失败：' + e.message, 'err');
  }
}

function renderSpec() {
  const m = (S.spec && S.spec.meta) || {};
  const sheets = (S.spec && S.spec.sheets) || [];
  const size = (S.spec && S.spec.page && S.spec.page.size_mm) || [420, 297];
  const kv = [
    ['项目', m['项目'] || '—'],
    ['版本', m['版本'] || '—'],
    ['页数', sheets.length + ' 页'],
    ['开本', size[0] + ' × ' + size[1] + ' mm'],
  ];
  $('#specInfo').innerHTML = '<dl class="kv">' + kv.map(
    ([k, v]) => `<dt>${esc(k)}</dt><dd title="${esc(v)}">${esc(v)}</dd>`).join('') + '</dl>';
  $('#docName').textContent = m['版本'] ? m['版本'] + '.json' : 'spec.json';
  renderPagePanel();
}

function renderTree() {
  const sheets = (S.spec && S.spec.sheets) || [];
  const box = $('#treePages');
  const tc = $('#treeCount');
  if (tc) tc.textContent = sheets.length ? sheets.length + ' 页' : '';
  if (!sheets.length) {
    S.selPage = '';
    S.selBlock = -1;
    box.innerHTML = '<div class="ant-empty-simple">尚未加载</div>';
    return;
  }
  if (!sheets.some((sh) => sh.id === S.selPage)) S.selPage = sheets[0].id;
  const curSheet = sheets.find((sh) => sh.id === S.selPage);
  if (!curSheet || !(S.selBlock >= 0 && S.selBlock < (curSheet.blocks || []).length)) {
    S.selBlock = -1;
  }
  box.innerHTML = sheets.map((sh, i) => {
    const blocks = (sh.blocks || []).map((b, bi) => {
      const grid = b.role === 'figure'
        ? `c${b.col}+${b.span}`
        : `c${b.col}+${b.span} r${b.row}+${b.rows || 1}`;
      const sel = S.selPage === sh.id && S.selBlock === bi;
      return `<div class="tree-blk${sel ? ' sel' : ''}" data-page="${esc(sh.id)}" data-block="${bi}" title="单击选中，双击编辑网格">
        <span class="blk-role">${esc(b.role)}</span>
        <span class="blk-meta">${esc(grid)}</span>
      </div>`;
    }).join('');
    return `<div class="tree-page ${sh.id === S.selPage ? 'open' : ''}" data-page="${esc(sh.id)}">
      <div class="tree-head ${sh.id === S.selPage ? 'sel' : ''}">
        <span class="tree-caret">▶</span>
        <span class="tree-pid">${esc(sh.id)}</span>
        <span class="tree-ptitle">${esc(sh.section || '')} ${esc(sh.title || '')}</span>
      </div>
      <div class="tree-blocks">${blocks}</div>
    </div>`;
  }).join('');

  box.querySelectorAll('.tree-head').forEach((h) => {
    h.onclick = () => {
      const pg = h.parentElement;
      S.selPage = pg.dataset.page;
      S.selBlock = -1;
      S.selItem = null;
      S.selRange = null;
      closeNoteEditor();
      scrollToPage(pg.dataset.page);
    };
  });
  box.querySelectorAll('.tree-blk').forEach((b) => {
    b.onclick = (e) => {
      e.stopPropagation();
      S.selPage = b.dataset.page;
      S.selBlock = Number(b.dataset.block);
      S.selItem = null;
      S.selRange = null;
      closeNoteEditor();
      renderTree();
      scrollToPage(b.dataset.page, b.dataset.block);
    };
    b.ondblclick = (e) => {
      e.preventDefault();
      e.stopPropagation();
      editBlockGrid(b.dataset.page, b.dataset.block);
    };
  });
}

async function editBlockGrid(pageId, blockIdx) {
  const sh = ((S.spec && S.spec.sheets) || []).find((x) => x.id === pageId);
  const b = sh && (sh.blocks || [])[Number(blockIdx)];
  if (!b) return;
  const cur = b.role === 'figure'
    ? `${b.col},${b.span}`
    : `${b.col},${b.span},${b.row},${b.rows || 1}`;
  const text = window.prompt(
    b.role === 'figure' ? '编辑图框块（col,span）：' : '编辑块网格（col,span,row,rows）：', cur);
  if (text === null) return;
  const parts = text.split(/[,\s，]+/).filter((x) => x !== '').map(Number);
  if (parts.some((x) => !Number.isInteger(x))) {
    status('网格参数必须为整数：col,span,row,rows', 'err');
    return;
  }
  const payload = { page: pageId, block: Number(blockIdx), col: parts[0], span: parts[1] };
  if (b.role !== 'figure') {
    payload.row = parts[2];
    payload.rows = parts[3] || 1;
  }
  try {
    const r = await post('/api/spec/block', payload);
    if (!r.ok) throw new Error(r.error || '编辑失败');
    await loadSpec();
    S.lastReport = '';
    await doPreview();
    const n = (r.warnings || []).length;
    status(n ? ('已写入副本；预览告警 ' + n + ' 条') : '已写入副本；预览已刷新', n ? 'busy' : 'ok');
    if (n) drawer('网格编辑告警', r.warnings.join('\n'));
  } catch (e) {
    status('编辑失败：' + e.message, 'err');
  }
}

async function doPagePlan(action, direction) {
  const page = S.selPage;
  if (!page) {
    status('先在左侧页面结构选择一页', 'err');
    return;
  }
  if (action === 'remove' && !window.confirm('从页规格副本删除页 ' + page + '？')) return;
  try {
    const payload = { page, action };
    if (direction) payload.direction = direction;
    // 跨节移动需显式允许：同节内已到边界时自动跨到相邻节。
    if (direction && S.allowCrossSection) payload.allow_section = true;
    const r = await post('/api/spec/page', payload);
    if (!r.ok) throw new Error(r.error || '页计划操作失败');
    if (action === 'duplicate') S.selPage = r.page || page;
    await loadSpec();
    S.lastReport = '';
    await doPreview();
    let msg = '已刷新预览';
    if (action === 'duplicate') msg = '已复制为 ' + r.page + '，已刷新预览';
    else if (action === 'remove') msg = '已删除 ' + page + '，已刷新预览';
    else msg = (direction === 'up' ? '已上移 ' : '已下移 ') + page + '，已刷新预览';
    if (direction && S.allowCrossSection) msg += '（允许跨节）';
    status(msg, 'ok');
    if ((r.warnings || []).length) drawer('页计划告警', r.warnings.join('\n'));
  } catch (e) {
    status('页计划操作失败：' + e.message, 'err');
  }
}

/* ============================ 网格拖拽 ============================
   12×4 网格小图：块按 col/span/row/rows 画出，拖动块体移动、拖右下角改尺寸。
   换算只在服务端做（ratio_to_grid），前端只传 0..1 的比例，避免两套规则。 */
const GRID_COLS = 12;
const GRID_ROWS = 4;

function gridSheet() {
  const sheets = (S.spec && S.spec.sheets) || [];
  return sheets.find((x) => x.id === S.selPage) || null;
}

function renderGridBoard() {
  const sec = $('#secGrid');
  const board = $('#gridBoard');
  if (!sec || !board) return;
  showGridAlert('', '');
  const size = (S.spec && S.spec.page && S.spec.page.size_mm) || [420, 297];
  board.style.aspectRatio = size[0] + ' / ' + size[1];
  const sh = gridSheet();
  if (!sh) {
    board.innerHTML = '<div class="muted">尚未加载页规格</div>';
    $('#gridHint').textContent = '';
    return;
  }
  const blocks = (sh.blocks || []).map((b, bi) => ({ b, bi }))
    .filter((x) => x.b.role !== 'figure' && typeof x.b.row === 'number');
  if (!blocks.length) {
    board.innerHTML = '<div class="muted">该页无可拖拽的网格块</div>';
    $('#gridHint').textContent = '';
    return;
  }
  $('#gridHint').textContent = blocks.length + ' 块';
  const cellW = 100 / GRID_COLS;
  const cellH = 100 / GRID_ROWS;
  const html = blocks.map(({ b, bi }) => {
    const left = b.col * cellW;
    const top = b.row * cellH;
    const w = (b.span || 1) * cellW;
    const h = (b.rows || 1) * cellH;
    const sel = S.selBlock === bi ? ' sel' : '';
    return '<div class="grid-blk' + sel + '" data-block="' + bi + '"'
      + ' style="left:' + left + '%;top:' + top + '%;width:' + w + '%;height:' + h + '%">'
      + '<span class="grid-blk-name">' + esc(b.role) + '</span>'
      + '<span class="grid-handle" data-handle="1"></span>'
      + '</div>';
  }).join('');
  board.innerHTML = html;
  board.querySelectorAll('.grid-blk').forEach((el) => {
    el.onpointerdown = (ev) => beginDrag(ev, Number(el.dataset.block));
  });
}

function showGridAlert(kind, msg) {
  const el = $('#gridAlert');
  if (!el) return;
  el.className = 'grid-alert' + (kind ? ' ' + kind : '');
  el.textContent = msg || '';
  el.hidden = !msg;
}

function gridCellsOf(b) {
  const cells = [];
  if (!b || typeof b.row !== 'number') return cells;
  const cols = b.span || 1;
  const rows = b.rows || 1;
  for (let r = b.row; r < b.row + rows; r += 1) {
    for (let c = b.col; c < b.col + cols; c += 1) cells.push([c, r]);
  }
  return cells;
}

/* #4 硬冲突：文本网格块与其他文本网格块占同一格；图框不参与。 */
function gridConflicts(sh, bi, cand) {
  const target = gridCellsOf(cand);
  const targetSet = new Set(target.map(([c, r]) => c + ',' + r));
  const blocks = [];
  const cells = new Set();
  (sh.blocks || []).forEach((b, j) => {
    if (j === bi || b.role === 'figure' || typeof b.row !== 'number') return;
    const hit = gridCellsOf(b).filter(([c, r]) => targetSet.has(c + ',' + r));
    if (!hit.length) return;
    blocks.push(j);
    hit.forEach(([c, r]) => cells.add(c + ',' + r));
  });
  return { blocks, cells: Array.from(cells).map((s) => s.split(',').map(Number)) };
}

function paintGridConflict(bi, conf) {
  const board = $('#gridBoard');
  if (!board) return;
  board.querySelectorAll('.grid-blk.conflict').forEach((el) => el.classList.remove('conflict'));
  board.querySelectorAll('.grid-cell-conflict').forEach((el) => el.remove());
  if (!conf || !conf.blocks.length) return;
  conf.blocks.forEach((j) => {
    const el = board.querySelector('.grid-blk[data-block="' + j + '"]');
    if (el) el.classList.add('conflict');
  });
  const dragEl = board.querySelector('.grid-blk[data-block="' + bi + '"]');
  if (dragEl) dragEl.classList.add('conflict');
  const cellW = 100 / GRID_COLS;
  const cellH = 100 / GRID_ROWS;
  conf.cells.forEach(([c, r]) => {
    const d = document.createElement('div');
    d.className = 'grid-cell-conflict';
    d.style.left = (c * cellW) + '%';
    d.style.top = (r * cellH) + '%';
    d.style.width = cellW + '%';
    d.style.height = cellH + '%';
    board.appendChild(d);
  });
}

function moveGridBlockEl(bi, cand) {
  const board = $('#gridBoard');
  const el = board && board.querySelector('.grid-blk[data-block="' + bi + '"]');
  if (!el) return;
  const cellW = 100 / GRID_COLS;
  const cellH = 100 / GRID_ROWS;
  el.style.left = (cand.col * cellW) + '%';
  el.style.top = (cand.row * cellH) + '%';
  el.style.width = (cand.span * cellW) + '%';
  el.style.height = (cand.rows * cellH) + '%';
}

function beginDrag(ev, bi) {
  const sh = gridSheet();
  if (!sh) return;
  const b = (sh.blocks || [])[bi];
  if (!b) return;
  const board = $('#gridBoard');
  const rect = board.getBoundingClientRect();
  const isHandle = ev.target && ev.target.dataset && ev.target.dataset.handle === '1';
  ev.preventDefault();
  S.selBlock = bi;
  const startX = ev.clientX;
  const startY = ev.clientY;
  const startCol = b.col;
  const startRow = b.row;
  const startSpan = b.span || 1;
  const startRows = b.rows || 1;
  const toCol = (dx) => Math.max(0, Math.min(GRID_COLS - 1,
    Math.round(startCol + (dx / rect.width) * GRID_COLS)));
  const toRow = (dy) => Math.max(0, Math.min(GRID_ROWS - 1,
    Math.round(startRow + (dy / rect.height) * GRID_ROWS)));
  let payload = null;
  let lastCand = null;
  let lastConf = null;
  const move = (e) => {
    const dx = e.clientX - startX;
    const dy = e.clientY - startY;
    if (isHandle) {
      const span = Math.max(1, Math.min(GRID_COLS - startCol,
        Math.round(startSpan + (dx / rect.width) * GRID_COLS)));
      const rows = Math.max(1, Math.min(GRID_ROWS - startRow,
        Math.round(startRows + (dy / rect.height) * GRID_ROWS)));
      payload = { x: startCol / GRID_COLS, y: startRow / GRID_ROWS,
                  span, rows };
      lastCand = { col: startCol, row: startRow, span, rows };
    } else {
      const col = toCol(dx);
      const row = toRow(dy);
      payload = { x: col / GRID_COLS, y: row / GRID_ROWS };
      lastCand = { col, row, span: startSpan, rows: startRows };
    }
    lastConf = gridConflicts(sh, bi, lastCand);
    moveGridBlockEl(bi, lastCand);
    paintGridConflict(bi, lastConf);
    if (lastConf.blocks.length) {
      showGridAlert('hard', '硬冲突：与块 ' + lastConf.blocks.join('、')
        + ' 在 ' + lastConf.cells.length + ' 格重叠；松手不会写回。');
    } else {
      showGridAlert('', '');
    }
  };
  const up = async () => {
    document.removeEventListener('pointermove', move);
    document.removeEventListener('pointerup', up);
    if (!payload) return;
    if (lastConf && lastConf.blocks.length) {
      renderGridBoard();
      showGridAlert('hard', '硬冲突，未写回：与块 ' + lastConf.blocks.join('、')
        + ' 重叠，原布局保持不变。');
      status('硬冲突，未写回；原布局保持不变', 'err');
      return;
    }
    try {
      const body = Object.assign({ page: sh.id, block: bi }, payload);
      const r = await post('/api/spec/drag', body);
      if (!r.ok) throw new Error(r.error || '拖拽写回失败');
      await loadSpec();
      S.lastReport = '';
      const g = r.grid || {};
      status('已写回 c' + g.col + '+' + g.span + ' r' + g.row + '+' + g.rows
        + (r.clamped ? '（已夹紧到网格内）' : '') + '；预览将自动刷新，也可点「刷新预览」', 'ok');
      if ((r.warnings || []).length) {
        showGridAlert('soft', '已写回；版式告警 ' + r.warnings.length + ' 条：'
          + r.warnings.join('；'));
      }
      markPreviewDirty();
    } catch (e) {
      renderGridBoard();
      status('拖拽写回失败：' + e.message, 'err');
    }
  };
  document.addEventListener('pointermove', move);
  document.addEventListener('pointerup', up);
}

/* ============================ 大纲编辑 ============================
   列出章／节，双击改名、↑↓ 调序；所有改动由服务端写副本并递增 revision。 */
function renderOutline(data) {
  const sec = $('#secOutline');
  const box = $('#outlineTree');
  S.outline = data || null;
  renderLeftOutline(data);
  if (!sec || !box) return;
  if (!data || !data.chapters) {
    box.innerHTML = '<span class="muted">暂无大纲</span>';
    return;
  }
  $('#outlineRev').textContent = 'r' + (data.revision || 0)
    + (data.edited ? ' · 已改' : '');
  box.innerHTML = data.chapters.map((ch, ci) => {
    const secs = (ch.sections || []).map((sc, si) => `
      <div class="ol-sec" data-kind="section" data-id="${esc(sc.id)}" data-index="${si}">
        <span class="ol-no">${esc(sc.no)}</span>
        <span class="ol-name" title="双击改名">${esc(sc.name)}</span>
        <span class="ol-mv">
          <button class="ol-btn" data-mv="up" ${si === 0 ? 'disabled' : ''}>↑</button>
          <button class="ol-btn" data-mv="down" ${si === (ch.sections || []).length - 1 ? 'disabled' : ''}>↓</button>
        </span>
      </div>`).join('');
    return `<div class="ol-ch" data-kind="chapter" data-id="${esc(ch.id)}" data-index="${ci}">
      <div class="ol-ch-head">
        <span class="ol-no">${esc(ch.no)}</span>
        <span class="ol-name" title="双击改名">${esc(ch.name)}</span>
        <span class="ol-mv">
          <button class="ol-btn" data-mv="up" ${ci === 0 ? 'disabled' : ''}>↑</button>
          <button class="ol-btn" data-mv="down" ${ci === data.chapters.length - 1 ? 'disabled' : ''}>↓</button>
        </span>
      </div>
      <div class="ol-secs">${secs}</div>
    </div>`;
  }).join('');
  bindOutline(box);
}

/* S3-R1 #7：左栏全本大纲导航；按节号匹配页规格，标出有／无页规格的覆盖缺口。 */
function sectionPageMap() {
  const map = {};
  ((S.spec && S.spec.sheets) || []).forEach((sh) => {
    const key = String(sh.section || '').trim();
    if (key && !map[key]) map[key] = sh.id;
  });
  return map;
}

function renderLeftOutline(data) {
  const box = $('#leftOutline');
  const cov = $('#outlineCoverage');
  if (!box) return;
  if (!data || !data.chapters) {
    box.innerHTML = '<div class="ant-empty-simple">暂无大纲</div>';
    if (cov) cov.textContent = '';
    return;
  }
  const map = sectionPageMap();
  let total = 0;
  let covered = 0;
  const html = data.chapters.map((ch) => {
    const secs = (ch.sections || []).map((sc) => {
      total += 1;
      const pid = map[String(sc.no || '').trim()] || '';
      if (pid) covered += 1;
      const cls = pid ? 'has-spec' : 'gap';
      const tag = pid ? pid : '尚无页规格';
      return `<div class="lo-sec ${cls}" data-section="${esc(sc.no)}" data-page="${esc(pid)}" title="${pid ? '点击跳到预览' : '尚无页规格（覆盖缺口）'}">`
        + `<span class="lo-no">${esc(sc.no)}</span>`
        + `<span class="lo-name">${esc(sc.name)}</span>`
        + `<span class="lo-tag">${esc(tag)}</span></div>`;
    }).join('');
    return `<div class="lo-ch"><div class="lo-ch-head"><span class="lo-no">${esc(ch.no)}</span>`
      + `<span class="lo-name">${esc(ch.name)}</span></div>${secs}</div>`;
  }).join('');
  box.innerHTML = html;
  if (cov) cov.textContent = '有页规格 ' + covered + '/' + total + ' 节';
  const tc = $('#treeCount');
  if (tc && S.structMode === 'outline') tc.textContent = covered + '/' + total;
  box.querySelectorAll('.lo-sec').forEach((el) => {
    el.onclick = () => {
      const pid = el.dataset.page;
      if (pid) {
        setCurrentPage(pid);
        const sh = currentSheet();
        status('已跳到 ' + pid + (sh ? ' · ' + [sh.section || '', sh.title || ''].filter(Boolean).join(' ') : ''), 'ok');
      } else {
        status('节 ' + (el.dataset.section || '') + ' 尚无页规格（S4 覆盖缺口）', 'busy');
      }
    };
  });
}

function setStructMode(mode) {
  S.structMode = mode === 'outline' ? 'outline' : 'pages';
  $$('.struct-tab').forEach((b) => {
    const on = b.dataset.struct === S.structMode;
    b.classList.toggle('active', on);
    b.setAttribute('aria-selected', on ? 'true' : 'false');
  });
  const pages = $('#treePages');
  const outline = $('#leftOutlinePane');
  if (pages) pages.hidden = S.structMode !== 'pages';
  if (outline) outline.hidden = S.structMode !== 'outline';
  if (S.structMode === 'outline') renderLeftOutline(S.outline);
  else {
    const tc = $('#treeCount');
    const sheets = (S.spec && S.spec.sheets) || [];
    if (tc) tc.textContent = sheets.length ? sheets.length + ' 页' : '';
  }
}

function bindOutline(box) {
  box.querySelectorAll('.ol-name').forEach((el) => {
    el.ondblclick = async () => {
      const row = el.closest('[data-kind]');
      const kind = row.dataset.kind;
      const cur = el.textContent;
      const ans = window.prompt('改' + (kind === 'chapter' ? '章名' : '节名'), cur);
      if (ans === null || ans.trim() === '' || ans === cur) return;
      await postOutline({
        action: kind === 'chapter' ? 'rename_chapter' : 'rename_section',
        [kind === 'chapter' ? 'chapter_id' : 'section_id']: row.dataset.id,
        name: ans.trim(),
      });
    };
  });
  box.querySelectorAll('.ol-btn').forEach((btn) => {
    btn.onclick = async (ev) => {
      ev.stopPropagation();
      const row = btn.closest('[data-kind]');
      const kind = row.dataset.kind;
      const idx = Number(row.dataset.index);
      const to = btn.dataset.mv === 'up' ? idx - 1 : idx + 1;
      if (to < 0) return;
      await postOutline({
        action: kind === 'chapter' ? 'move_chapter' : 'move_section',
        [kind === 'chapter' ? 'chapter_id' : 'section_id']: row.dataset.id,
        to_index: to,
      });
    };
  });
}

async function postOutline(body) {
  try {
    const r = await post('/api/outline', body);
    if (!r.ok) throw new Error(r.error || '大纲编辑失败');
    S.outline = r.outline || S.outline;
    renderOutline(r.outline);
    status('大纲已更新 r' + r.revision + '（副本）', 'ok');
  } catch (e) {
    status('大纲编辑失败：' + e.message, 'err');
  }
}

async function loadOutline() {
  try {
    const r = await api('/api/outline/tree');
    S.outline = r;
    renderOutline(r);
  } catch (e) {
    const box = $('#outlineTree');
    if (box) box.innerHTML = '<span class="muted">大纲加载失败：' + esc(e.message) + '</span>';
  }
}

async function doSplitPage() {
  const page = S.selPage;
  if (!page) {
    status('先在左侧页面结构选择一页', 'err');
    return;
  }
  const sh = ((S.spec && S.spec.sheets) || []).find((x) => x.id === page);
  const rows = ((sh && sh.blocks) || []).map((b) => b.row).filter((r) => typeof r === 'number');
  if (!rows.length) {
    status('该页没有可分行定位的块，无法拆页', 'err');
    return;
  }
  const maxRow = Math.max(...rows);
  const ans = window.prompt(
    '从第几行之前拆开？（可选 ' + (Math.min(...rows) + 1) + '～' + maxRow + '）\n'
    + '该行及其后的块会移到新页，原页保留前面的块。', String(maxRow));
  if (ans === null) return;
  const at = parseInt(ans, 10);
  if (!Number.isFinite(at)) {
    status('行号需为整数', 'err');
    return;
  }
  try {
    const r = await post('/api/spec/split', { page, at_row: at });
    if (!r.ok) throw new Error(r.error || '拆页失败');
    S.selPage = r.page;
    S.selBlock = -1;
    await loadSpec();
    S.lastReport = '';
    await doPreview();
    status('已拆出 ' + r.new_page + '，已刷新预览', 'ok');
    if ((r.warnings || []).length) drawer('拆页告警', r.warnings.join('\n'));
  } catch (e) {
    status('拆页失败：' + e.message, 'err');
  }
}

async function doMergePage() {
  const page = S.selPage;
  if (!page) {
    status('先在左侧页面结构选择一页', 'err');
    return;
  }
  const sheets = (S.spec && S.spec.sheets) || [];
  const i = sheets.findIndex((x) => x.id === page);
  const next = i >= 0 ? sheets[i + 1] : null;
  if (!next) {
    status('当前页已是最后一页，无可并的下一页', 'err');
    return;
  }
  if (!window.confirm('把 ' + page + ' 与下一页 ' + next.id + ' 合并为一页？\n两页须同节；块会按网格行压排。')) return;
  try {
    const r = await post('/api/spec/merge', { page, with_page: next.id });
    if (!r.ok) throw new Error(r.error || '并页失败');
    S.selPage = r.page;
    S.selBlock = -1;
    await loadSpec();
    S.lastReport = '';
    await doPreview();
    status('已把 ' + r.removed + ' 并入 ' + r.page + '，已刷新预览', 'ok');
    if ((r.warnings || []).length) drawer('并页告警', r.warnings.join('\n'));
  } catch (e) {
    status('并页失败：' + e.message, 'err');
  }
}

async function doPageType() {
  const page = S.selPage;
  if (!page) {
    status('先在左侧页面结构选择一页', 'err');
    return;
  }
  const sh = ((S.spec && S.spec.sheets) || []).find((x) => x.id === page);
  const cur = (sh && sh.page_type) || 'A';
  const target = cur === 'A' ? 'B' : 'A';
  const label = { A: 'A 三段式', B: 'B 图文分栏' };
  if (!window.confirm('把页 ' + page + ' 从「' + label[cur] + '」换成「'
    + label[target] + '」？\n文字会按序保留，块结构将按目标页型重建。')) return;
  try {
    const r = await post('/api/spec/page_type', { page, page_type: target });
    if (!r.ok) throw new Error(r.error || '换页型失败');
    S.selBlock = -1;
    await loadSpec();
    S.lastReport = '';
    await doPreview();
    status(r.changed
      ? ('已换为页型 ' + target + '，已刷新预览')
      : ('已是页型 ' + target + '，无需切换'), 'ok');
    if ((r.warnings || []).length) drawer('换页型告警', r.warnings.join('\n'));
  } catch (e) {
    status('换页型失败：' + e.message, 'err');
  }
}

async function editBlockText() {
  const sh = ((S.spec && S.spec.sheets) || []).find((x) => x.id === S.selPage);
  const b = sh && S.selBlock >= 0 ? (sh.blocks || [])[S.selBlock] : null;
  if (!b) {
    status('先在左侧页面结构单击选中一个块', 'err');
    return;
  }
  const payload = { page: S.selPage, block: S.selBlock };
  if (Array.isArray(b.items) && b.items.length) {
    const labels = b.items.map((it, i) =>
      `${i}：${it.role || ''}　${String(it.text || '').replace(/\s+/g, ' ').slice(0, 28)}`).join('\n');
    const raw = window.prompt('选择要改的文字项（输入序号）：\n' + labels, '0');
    if (raw === null) return;
    const idx = Number(raw);
    if (!Number.isInteger(idx) || idx < 0 || idx >= b.items.length) {
      status('文字项序号无效', 'err');
      return;
    }
    const text = window.prompt('输入新的文字：', b.items[idx].text || '');
    if (text === null) return;
    payload.item = idx;
    payload.text = text;
  } else if (b.caption != null) {
    const text = window.prompt('输入新的图注：', b.caption);
    if (text === null) return;
    payload.text = text;
  } else if (b.text != null) {
    const text = window.prompt('输入新的文字：', b.text);
    if (text === null) return;
    payload.text = text;
  } else {
    status('该块没有可编辑的文字字段', 'err');
    return;
  }
  try {
    const r = await post('/api/spec/text', payload);
    if (!r.ok) throw new Error(r.error || '文字编辑失败');
    await loadSpec();
    S.lastReport = '';
    await doPreview();
    const n = (r.warnings || []).length;
    status(n ? ('已写入副本；预览告警 ' + n + ' 条') : '已写入副本；预览已刷新', n ? 'busy' : 'ok');
    if (n) drawer('文字编辑告警', r.warnings.join('\n'));
  } catch (e) {
    status('文字编辑失败：' + e.message, 'err');
  }
}

async function resetSpec() {
  if (!window.confirm('丢弃当前页规格副本编辑，恢复项目原规格并刷新预览？')) return;
  try {
    const r = await post('/api/spec/reset', {});
    if (!r.ok) throw new Error(r.error || '恢复失败');
    S.selPage = '';
    S.selBlock = -1;
    S.lastReport = '';
    await loadSpec();
    await doPreview();
    status('已恢复项目原规格并刷新预览', 'ok');
  } catch (e) {
    status('恢复原规格失败：' + e.message, 'err');
  }
}

async function undoSpec() {
  try {
    const r = await post('/api/spec/undo', { revision: S.rev.spec });
    if (!r.ok) throw new Error(r.error || '撤销失败');
    await loadSpec();
    await doPreview();
    if ($('#drawer') && $('#drawer').hidden) {
      status('已撤销：' + (r.summary || auditActionLabel(r.undone || '')), 'ok');
    }
    await loadHistory();
  } catch (e) {
    status('撤销失败：' + e.message, 'err');
    if (/409|修订号|没有可撤销/.test(e.message)) { await loadSpec(); await loadHistory(); }
  }
}

async function redoSpec() {
  try {
    const r = await post('/api/spec/redo', { revision: S.rev.spec });
    if (!r.ok) throw new Error(r.error || '重做失败');
    await loadSpec();
    await doPreview();
    if ($('#drawer') && $('#drawer').hidden) {
      status('已重做：' + (r.summary || auditActionLabel(r.redone || '')), 'ok');
    }
    await loadHistory();
  } catch (e) {
    status('重做失败：' + e.message, 'err');
    if (/409|修订号|没有可重做/.test(e.message)) { await loadSpec(); await loadHistory(); }
  }
}

async function showSpecDiff() {
  try {
    const r = await post('/api/spec/diff', {});
    if (!r.ok) throw new Error(r.error || '差异对比失败');
    if (r.same) {
      drawer('页规格差异', '无差异：当前页规格副本与项目原规格一致。');
      status('当前页规格副本与原规格一致', 'ok');
    } else {
      drawer('页规格差异（+' + r.added + '／−' + r.removed + '）', r.diff || '');
      status('差异已生成：+' + r.added + '／−' + r.removed, 'ok');
    }
  } catch (e) {
    status('差异对比失败：' + e.message, 'err');
  }
}

function scrollToPage(pid, block, item) {
  if (!pid) return;
  if (S.selPage !== pid) {
    S.selPage = pid;
    S.selBlock = -1;
    S.selItem = null;
    S.selRange = null;
  }
  setCurrentPage(pid, { keepHighlight: true });
  const f = $('#previewFrame');
  if (!f || $('#previewScroll').hidden) return;
  try {
    const d = f.contentDocument;
    if (!d) return;
    const sel = (block != null && item != null)
      ? `.item[data-page="${pid}"][data-block="${block}"][data-item="${item}"]`
      : block != null
      ? `.blk[data-page="${pid}"][data-block="${block}"]`
      : `.page[id="${pid}"]`;
    const el = d.querySelector(sel);
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'center' });
      d.querySelectorAll('.aal-target').forEach((n) => n.classList.remove('aal-target'));
      el.classList.add('aal-target');
      setTimeout(() => el.classList.remove('aal-target'), 2000);
    }
  } catch (_) { /* ignore */ }
}

/* S3-R2 #20：多次改动合并一次预览（防抖）＋手动刷新；#21 预览走服务端快速路径（无 PDF）。 */
function schedulePreview(delay) {
  if (S.previewTimer) clearTimeout(S.previewTimer);
  S.previewTimer = setTimeout(() => {
    S.previewTimer = null;
    flushPreview(false);
  }, delay == null ? 450 : delay);
}

function markPreviewDirty(msg) {
  S.previewDirty = true;
  syncStageUi();
  if (msg) status(msg, 'busy');
  schedulePreview(450);
}

async function flushPreview(force) {
  if (S.previewTimer) {
    clearTimeout(S.previewTimer);
    S.previewTimer = null;
  }
  if (S.previewBusy) {
    schedulePreview(600);
    return;
  }
  if (!S.previewDirty && !force) return;
  S.previewDirty = false;
  syncStageUi();
  await doPreview();
}

/* ============================ 生成：预览 ============================ */
async function doPreview() {
  if (S.previewBusy) return;
  const seq = ++S.previewSeq;
  S.previewDirty = false;
  busyPreview(true, '正在生成预览…');
  try {
    const r = await post('/api/generate/preview', {});
    if (seq !== S.previewSeq) return;   // 旧响应不覆盖新预览
    S.metrics = r.metrics || { pages: [] };
    if (!r.ok) {
      drawer('预览失败', r.log);
      status('预览失败，见日志', 'err');
      return;
    }
    const f = $('#previewFrame');
    $('#previewEmpty').hidden = true;
    $('#previewScroll').hidden = false;

    await new Promise((res) => {
      f.onload = () => res();
      f.src = '/api/preview-file?t=' + Date.now();
      setTimeout(res, 4000);          // 兜底
    });
    if (seq !== S.previewSeq) return;
    const ids = pageIds();
    if (!S.curPage || !ids.includes(S.curPage)) S.curPage = S.selPage && ids.includes(S.selPage) ? S.selPage : (ids[0] || '');
    applyPageView();
    measureBase();
    // iframe 加载完成后立刻挂钩，避免首次滚轮漏拦
    try { hookFrameWheel(f.contentDocument); } catch (_) { /* ignore */ }
    try { hookFrameSelection(f.contentDocument); } catch (_) { /* ignore */ }
    try { hookFrameGrid(f.contentDocument); } catch (_) { /* ignore */ }
    if (S.fitMode) { if (S.fitPageMode) zoomFitPage(); else zoomFit(); }
    else applyZoom(1, { silent: true });
    S.hasPreview = true;
    if (S.gridEdit && !S.cleanPreview) ensureGridOverlay();
    S.selItem = null;
    S.selRange = null;
    renderSelectionPanel();
    closeNoteEditor();
    renderMetrics();
    updatePager();
    renderPagePanel();
    syncStageUi();
    status('预览已生成 · ' + (S.metrics.pages || []).length + ' 页', 'ok');
  } catch (e) {
    if (seq !== S.previewSeq) return;
    S.previewDirty = true;
    status('预览失败：' + e.message, 'err');
  } finally {
    if (seq === S.previewSeq) busyPreview(false);
  }
}

function renderMetrics() {
  const pages = (S.metrics && S.metrics.pages) || [];
  if (!pages.length) {
    $('#metricsList').innerHTML = '<span class="muted">无指标</span>';
    const sum0 = $('#metricsSummary');
    if (sum0) sum0.textContent = '';
    return;
  }
  const warns = pages.reduce((n, p) => n + ((p.warn || []).length), 0);
  const sum = $('#metricsSummary');
  if (sum) sum.textContent = pages.length + ' 页 · ' + warns + ' 条告警';
  $('#metricsList').innerHTML = pages.map((p) => {
    const n = (p.warn || []).length;
    return `<div class="metric-row" data-page="${esc(p.id)}" title="点击跳到该页">
      <span class="mid">${esc(p.id)}</span>
      <span class="mtitle" title="${esc(p.title || '')}">${esc(p.title || '')}</span>
      ${n ? `<span class="warn-tag" title="${esc((p.warn || []).join('\n'))}">⚠${n}</span>` : ''}
      <span class="mval">${p.blocks} 块</span>
    </div>`;
  }).join('');
  $('#metricsList').querySelectorAll('.metric-row').forEach((row) => {
    row.onclick = () => setCurrentPage(row.dataset.page);
  });
  renderPagePanel();
}

/* ============================ 修改：批注 ============================ */
function previewDoc() {
  const f = $('#previewFrame');
  try { return f && f.contentDocument ? f.contentDocument : null; } catch (_) { return null; }
}

/* 把 iframe 内的浏览器选区换算成「项内字符区间」；写回按 start/end 改字。 */
function readPreviewRange(host) {
  const d = previewDoc();
  if (!d || !host) return null;
  const w = d.defaultView || window;
  const s = w.getSelection ? w.getSelection() : null;
  if (!s || s.rangeCount === 0 || s.isCollapsed) return null;
  const r = s.getRangeAt(0);
  if (!host.contains(r.startContainer) || !host.contains(r.endContainer)) return null;
  const pre = d.createRange();
  pre.selectNodeContents(host);
  pre.setEnd(r.startContainer, r.startOffset);
  const start = pre.toString().length;
  const quote = r.toString();
  if (!quote) return null;
  return { start, end: start + quote.length, quote };
}

function clearPreviewHighlight() {
  const d = previewDoc();
  if (!d) return;
  d.querySelectorAll('.aal-target').forEach((n) => n.classList.remove('aal-target'));
}

function injectPreviewSelectionStyle(doc) {
  if (!doc || doc.getElementById('aalSelStyle')) return;
  const st = doc.createElement('style');
  st.id = 'aalSelStyle';
  // 预览 iframe 不能直接继承父文档变量：从根令牌读取描边宽度，缺失时保持旧值兜底
  const ring = getComputedStyle(document.documentElement).getPropertyValue('--ui-stroke-medium').trim() || '2px';
  st.textContent = '.aal-target{outline:' + ring + ' solid currentColor !important;outline-offset:1mm;}';
  try { doc.head.appendChild(st); } catch (_) { /* ignore */ }
}

function selectedPreviewEl() {
  const d = previewDoc();
  if (!d || !S.selPage || S.selBlock < 0) return null;
  try {
    if (S.selItem !== null && S.selItem !== undefined) {
      return d.querySelector(`.item[data-page="${S.selPage}"][data-block="${S.selBlock}"][data-item="${S.selItem}"]`);
    }
    return d.querySelector(`.blk[data-page="${S.selPage}"][data-block="${S.selBlock}"]`);
  } catch (_) { return null; }
}

function hookFrameSelection(doc) {
  if (!doc || doc.__aalSelHooked) return;
  doc.__aalSelHooked = true;
  injectPreviewSelectionStyle(doc);
  doc.addEventListener('mouseup', () => {
    if (S.view !== 'edit' || S.cleanPreview || S.selItem === null || S.selItem === undefined) return;
    setTimeout(() => {
      const el = selectedPreviewEl();
      S.selRange = readPreviewRange(el);
      renderSelectionPanel();
      if (S.noteEditorMode === 'replace' && S.selRange) {
        const old = $('#noteOld');
        if (old) old.value = S.selRange.quote;
      }
    }, 0);
  }, true);
  doc.addEventListener('click', (e) => {
    if (S.view !== 'edit' || S.cleanPreview) return;
    const it = e.target && e.target.closest ? e.target.closest('.item') : null;
    /* 网格编辑下块由 hookFrameGrid 处理；只放行图注（figure_caption）便于改图注 */
    if (S.gridEdit && !(it && it.dataset.role === 'figure_caption')) return;
    const blk = e.target && e.target.closest ? e.target.closest('.blk') : null;
    const host = it || blk;
    if (!host) return;
    const page = host.dataset.page;
    const block = Number(host.dataset.block);
    const blkRef = blk || doc.querySelector(`.blk[data-page="${page}"][data-block="${block}"]`);
    S.selPage = page;
    S.selBlock = block;
    S.selItem = it ? Number(it.dataset.item) : null;
    S.selRole = blkRef ? (blkRef.dataset.role || '') : '';
    S.selItemRole = it ? (it.dataset.role || '') : '';
    S.selRange = readPreviewRange(it);
    if (S.curPage !== page) {
      S.curPage = page;
      applyPageView();
      updatePager();
    }
    renderPagePanel();
    renderNotesSummary();
    renderGridInfo();
    syncGridSelection();
    doc.querySelectorAll('.aal-target').forEach((n) => n.classList.remove('aal-target'));
    host.classList.add('aal-target');
    renderTree();
    renderSelectionPanel();
    closeNoteEditor();
    status('已选中 ' + S.selPage + ' · 块' + S.selBlock
      + (S.selItem !== null ? ' · 项' + S.selItem : ''));
  }, true);
}

function renderSelectionPanel() {
  const pathEl = $('#selPath');
  const textEl = $('#selText');
  if (!pathEl || !textEl) return;
  const hasSel = S.hasPreview && S.selPage && S.selBlock >= 0;
  const hasItem = hasSel && S.selItem !== null && S.selItem !== undefined;
  const canReplace = hasItem && !!S.selRange;
  const setDis = (sel, dis) => { const el = $(sel); if (el) el.disabled = !!dis; };
  setDis('#btnApprovePage', !hasSel);
  setDis('#btnAddNote', !hasSel);
  setDis('#btnSetText', !hasItem);
  setDis('#btnReplaceText', !canReplace);
  if (!hasSel) {
    pathEl.textContent = '';
    textEl.textContent = '在预览中点选块或文字项';
    return;
  }
  pathEl.textContent = S.selPage + ' · 块' + S.selBlock
    + (hasItem ? ' · 项' + S.selItem : '');
  const el = selectedPreviewEl();
  let txt = el ? (el.textContent || '').trim().replace(/\s+/g, ' ') : '';
  if (hasItem && S.selRange) txt = '已选「' + S.selRange.quote + '」 · ' + txt;
  textEl.textContent = txt ? txt.slice(0, 240) : '（无可显示文字）';
}

function closeNoteEditor() {
  S.noteEditorMode = null;
  const box = $('#noteEditor');
  if (box) box.hidden = true;
  const ne = $('#noteNew');
  if (ne) ne.value = '';
  const old = $('#noteOld');
  if (old) { old.value = ''; old.readOnly = false; }
}

function openNoteEditor(mode) {
  if (!S.hasPreview || !S.selPage || S.selBlock < 0) {
    status('先在预览中点选块或文字项', 'err');
    return;
  }
  const hasItem = S.selItem !== null && S.selItem !== undefined;
  if (mode === 'set_text' && !hasItem) {
    status('「改整项文字」需要先选中一个文字项', 'err');
    return;
  }
  if (mode === 'replace' && (!hasItem || !S.selRange)) {
    status('先在预览的文字项中拖选要替换的片段', 'err');
    return;
  }
  S.noteEditorMode = mode;
  const box = $('#noteEditor');
  if (!box) return;
  box.hidden = false;
  const titles = { note: '加批注', set_text: '改整项文字', replace: '替换选中文字' };
  $('#noteEditorTitle').textContent = titles[mode] || '编辑批注';
  $('#noteFieldOld').hidden = mode !== 'replace';
  $('#noteNewLabel').textContent = mode === 'note' ? '批注内容' : '新文字';
  const old = $('#noteOld');
  const ne = $('#noteNew');
  if (mode === 'replace') {
    old.value = S.selRange.quote;
    old.readOnly = true;
    ne.value = '';
  } else if (mode === 'set_text') {
    const el = selectedPreviewEl();
    ne.value = el ? (el.textContent || '').trim() : '';
  } else {
    ne.value = '';
  }
  ne.focus();
}

async function loadNotes(opts) {
  const silent = !!(opts && opts.silent);
  try {
    const notes = await api('/api/notes');
    S.notes = Array.isArray(notes) ? notes : (notes.notes || []);
    try {
      const rev = await api('/api/notes/revision');
      S.rev.notes = rev.revision;
    } catch (_) { S.rev.notes = null; }
    S.notesLoaded = true;
    S.notesApplied = !!(S.appliedNotesRev !== null && S.appliedNotesRev !== undefined
      && S.appliedNotesRev === S.rev.notes);
    renderNotes();
    renderNotesSummary();
    syncStageUi();
    if (S.view === 'edit' && !silent) status(viewText());
  } catch (e) {
    if (!silent) status('读取批注失败：' + e.message, 'err');
    renderNotesSummary();
  }
}

const ACT_NAME = {
  approve: '批准', note: '批注', set_text: '改文字', replace: '替换',
  replace_range: '替换', move: '移位',
};

function renderNotesSummary() {
  const box = $('#notesSummary');
  if (!box) return;
  if (!S.notesLoaded) {
    box.innerHTML = '<span class="muted">加载中…</span>';
    return;
  }
  const pid = S.curPage || S.selPage;
  const list = S.notes.filter((n) => !pid || n.page === pid);
  if (!list.length) {
    box.innerHTML = '<span class="muted">本页暂无已保存批注'
      + (S.notes.length ? '（全书 ' + S.notes.length + ' 条）' : '') + '</span>';
    return;
  }
  const state = S.notesApplied ? '已应用' : '已保存、尚未应用';
  box.innerHTML = `<div class="grid-tip" style="margin-top:0">本页 ${esc(list.length + ' 条' + state)}`
    + (S.notes.length > list.length ? '（全书 ' + S.notes.length + ' 条）' : '') + '。</div>'
    + list.map((n, i) => `<button class="page-note-row" type="button" data-note="${i}">`
      + `<span class="note-tag">${esc(ACT_NAME[n.action] || n.action)}</span>`
      + `<span>${esc(String(n.value || n.new || n.quote || '').slice(0, 40))}</span></button>`).join('');
  box.querySelectorAll('.page-note-row').forEach((b) => {
    b.onclick = () => {
      const n = list[Number(b.dataset.note)];
      if (n) scrollToPage(n.page, n.block != null ? n.block : null, n.item != null ? n.item : null);
    };
  });
}

function renderNotes() {
  const cnt = $('#noteCount');
  if (cnt) cnt.textContent = S.notes.length
    ? `(${S.notes.length}${S.notesApplied ? ' · 已应用' : ''})` : '';
  const box = $('#noteList');
  if (!box) return;
  if (!S.notes.length) {
    box.innerHTML = '<div class="grid-tip" style="margin-top:0">暂无批注。在左侧预览中点选页、块或文字项后，用上方动作加入。</div>';
    return;
  }
  // 修改阶段仍以当前页优先：本页批注排前，其余保持原顺序。
  const ordered = S.notes.map((n, i) => ({ n, i }))
    .sort((a, b) => ((a.n.page === S.curPage ? 0 : 1) - (b.n.page === S.curPage ? 0 : 1)) || (a.i - b.i));
  box.innerHTML = ordered.map(({ n, i }) => {
    const isAp = n.action === 'approve';
    let body;
    if (isAp) body = '（批准通过）';
    else if (n.action === 'replace') body = `${esc(n.old)} → ${esc(n.new)}`;
    else if (n.action === 'replace_range') body = `${esc(n.quote || '')} → ${esc(n.new)}`;
    else body = esc(n.value || '');
    const pos = [n.page, n.block != null ? '块' + n.block : '',
                 n.item != null ? '项' + n.item : ''].filter(Boolean).join(' · ')
      + (S.curPage && n.page === S.curPage ? ' · 本页' : '');
    return `<div class="note-item ${isAp ? 'is-approve' : ''}">
      <div class="note-meta">
        <span class="note-tag">${esc(ACT_NAME[n.action] || n.action)}</span>
        <span>${esc(pos)}</span>
      </div>
      <div class="note-txt">${body}</div>
      <div class="note-ops">
        <button class="ant-btn ant-btn-sm" data-op="jump" data-i="${i}">定位</button>
        <button class="ant-btn ant-btn-sm ant-btn-dangerous" data-op="del" data-i="${i}">删除…</button>
      </div>
    </div>`;
  }).join('');

  box.querySelectorAll('button').forEach((b) => {
    b.onclick = async () => {
      const i = Number(b.dataset.i);
      if (b.dataset.op === 'del') {
        if (!window.confirm('删除这条批注？\n' + (S.notes[i]?.page || '') + ' · '
          + (ACT_NAME[S.notes[i]?.action] || S.notes[i]?.action || ''))) return;
        const before = S.notes.slice();
        S.notes.splice(i, 1);
        S.notesApplied = false;
        S.appliedNotesRev = null;
        const ok = await saveNotes({ silent: true });
        if (!ok) S.notes = before;
        renderNotes();
        if (ok) status('已删除批注（已保存 ' + S.notes.length + ' 条）', 'ok');
      } else {
        const n = S.notes[i];
        scrollToPage(n.page, n.block != null ? n.block : null, n.item != null ? n.item : null);
      }
    };
  });
}

async function saveNotes(opts) {
  const silent = !!(opts && opts.silent);
  if (!S.notesLoaded) {
    status('批注尚未载入，不能保存', 'err');
    return false;
  }
  try {
    await post('/api/notes', S.notes);
    S.notesApplied = false;
    S.appliedNotesRev = null;
    if (!silent) status('批注已保存（' + S.notes.length + ' 条）', 'ok');
    renderNotesSummary();
    syncStageUi();
    return true;
  } catch (e) {
    status('保存批注失败：' + e.message, 'err');
    return false;
  }
}

async function addNote(note) {
  if (!S.notesLoaded) {
    status('批注尚未载入，不能加入', 'err');
    return false;
  }
  const before = S.notes.slice();
  S.notes.push(note);
  S.notesApplied = false;
  S.appliedNotesRev = null;
  const ok = await saveNotes({ silent: true });
  if (!ok) S.notes = before;
  renderNotes();
  return ok;
}

async function approveCurrentPage() {
  if (!S.selPage || S.selBlock < 0) {
    status('先在预览中点选本页的块或文字项', 'err');
    return;
  }
  const ok = await addNote({ page: S.selPage, action: 'approve' });
  if (ok) {
    status('已加入：批准 ' + S.selPage + '（已保存 ' + S.notes.length + ' 条）', 'ok');
    closeNoteEditor();
  }
}

async function commitNoteEditor() {
  const mode = S.noteEditorMode;
  if (!mode) return;
  if (!S.selPage || S.selBlock < 0) {
    status('先在预览中选中对象', 'err');
    return;
  }
  const val = $('#noteNew').value;
  if (mode === 'note' && !val.trim()) {
    status('批注内容不能为空', 'err');
    return;
  }
  if (mode !== 'note' && !val) {
    status('新文字不能为空', 'err');
    return;
  }
  const n = { page: S.selPage, block: Number(S.selBlock) };
  if (S.selItem !== null && S.selItem !== undefined) n.item = Number(S.selItem);
  if (mode === 'note') {
    n.action = 'note';
    n.value = val;
    if (S.selRange) {
      n.start = S.selRange.start;
      n.end = S.selRange.end;
      n.quote = S.selRange.quote;
    }
  } else if (mode === 'set_text') {
    n.action = 'set_text';
    n.value = val;
  } else {
    if (S.selRange) {
      n.action = 'replace_range';
      n.start = S.selRange.start;
      n.end = S.selRange.end;
      n.quote = S.selRange.quote;
      n.new = val;
    } else {
      const old = ($('#noteOld').value || '').trim();
      if (!old) {
        status('请先在预览的文字中拖选要替换的片段', 'err');
        return;
      }
      n.action = 'replace';
      n.old = old;
      n.new = val;
    }
  }
  const ok = await addNote(n);
  if (ok) {
    closeNoteEditor();
    status('已加入批注（已保存 ' + S.notes.length + ' 条）', 'ok');
  }
}

async function applyNotes() {
  if (!S.notesLoaded || !S.notes.length) {
    status('没有可应用的批注：先在预览中点选对象并加入批注', 'err');
    return;
  }
  busy(true, '正在应用批注并刷新预览…');
  try {
    const r = await post('/api/notes/apply', {});
    if (!r.ok) {
      busy(false);
      drawer('应用失败', r.log || r.error || '(无输出)');
      status('应用批注失败', 'err');
      return;
    }
    S.notesApplied = true;
    S.appliedNotesRev = S.rev.notes;
    renderNotes();
    renderNotesSummary();
    drawer('批注已应用 · 差异', r.diff || '(无差异内容)');
    S.lastReport = '';
    S.lastVerifyOk = null;
    await loadSpec();
    await doPreview();
    status('已应用 ' + S.notes.length + ' 条批注：当前规格已更新并重预览', 'ok');
  } catch (e) {
    status('应用失败：' + e.message, 'err');
  } finally {
    busy(false);
  }
}

/* ============================ 并入 ============================ */
const PROPOSAL_STATUS = {
  pending: '待审', approved: '已批准', rejected: '已拒绝', stale: '已过期',
};

function proposalOpBrief(op) {
  const p = (op && op.payload) || {};
  const bits = [op && op.action];
  if (p.page) bits.push('页 ' + p.page);
  if (p.action && op.action !== 'outline') bits.push(p.action);
  if (p.with_page) bits.push('并入 ' + p.with_page);
  if (p.page_type) bits.push('页型 ' + p.page_type);
  if (p.text != null) bits.push('改字');
  if (p.name != null) bits.push('改名');
  return bits.filter(Boolean).join(' · ');
}

function renderProposals(items) {
  const box = $('#proposalList');
  const cnt = $('#proposalCount');
  if (!box) return;
  const list = items || [];
  const pending = list.filter((x) => (x.status || 'pending') === 'pending').length;
  if (cnt) cnt.textContent = list.length ? `(${pending} 待审 / ${list.length})` : '';
  const badge = $('#proposalBadge');
  if (badge) {
    badge.textContent = String(pending);
    if (badge.classList) badge.classList.toggle('zero', pending === 0);
  }
  const tabBadge = $('#proposalTabBadge');
  if (tabBadge) tabBadge.textContent = String(pending);
  if (!list.length) {
    box.innerHTML = '<span class="block-muted">暂无提案</span>';
    if (typeof document !== 'undefined') updatePropSelCount();
    return;
  }
  box.innerHTML = list.map((x) => {
    const st = x.status || 'pending';
    const ops = (x.ops || []).map((o) => `<div class="prop-op">${esc(proposalOpBrief(o))}</div>`).join('');
    const chk = st === 'pending'
      ? `<input type="checkbox" class="prop-chk" data-id="${esc(x.id)}" title="勾选后批量审批">`
      : '';
    const btns = st === 'pending'
      ? `<div class="ol-actions">
           <button class="ant-btn ant-btn-primary ant-btn-sm" data-prop-act="approve" data-id="${esc(x.id)}">批准</button>
           <button class="ant-btn ant-btn-default ant-btn-dangerous ant-btn-sm" data-prop-act="reject" data-id="${esc(x.id)}">拒绝</button>
         </div>` : '';
    const pages = proposalAffectedPages(x);
    const affected = pages.length
      ? `<div class="prop-affected">受影响：${pages.map((pg) => `<button class="ant-btn ant-btn-sm" type="button" data-goto-page="${esc(pg)}" title="切到该页">页 ${esc(pg)}</button>`).join('')}</div>`
      : '';
    const notes = (Array.isArray(x.review_notes) ? x.review_notes : []).map((n) =>
      `<div class="prop-note"><div class="prop-meta">${esc(n.ts || '')} · ${esc(n.actor || '')}</div><div class="prop-note-txt">${esc(n.text || '')}</div></div>`).join('');
    const noteInput = `<div class="prop-note-box">
        <input class="ant-input ant-input-sm" id="propNote-${esc(x.id)}" type="text" placeholder="审阅意见（最多 500 字，只追加）" maxlength="500">
        <button class="ant-btn ant-btn-sm" type="button" data-prop-note="${esc(x.id)}">加意见</button>
      </div>`;
    return `<div class="prop-item prop-${esc(st)}">
      <div class="prop-head">${chk}<span class="prop-tag">${esc(PROPOSAL_STATUS[st] || st)}</span>
        <span class="prop-id">${esc(x.id)}</span></div>
      <div class="prop-meta">协作提案 · ${esc(x.author || '')} · ${esc(x.created_at || '')} · 基线修订号 ${esc(x.base_revision)}</div>
      <div class="prop-reason">${esc(x.reason || '（无理由）')}</div>
      ${affected}
      <div class="prop-ops">${ops || '（无动作）'}</div>
      <div class="ol-actions">
        <button class="ant-btn ant-btn-sm" type="button" data-prop-diff="${esc(x.id)}">查看差异</button>
      </div>
      <div class="prop-diff" id="propDiff-${esc(x.id)}" hidden></div>
      ${notes}
      ${noteInput}
      ${btns}
    </div>`;
  }).join('');
  box.querySelectorAll('[data-prop-act]').forEach((b) => {
    b.onclick = () => decideProposal(b.dataset.id, b.dataset.propAct);
  });
  box.querySelectorAll('[data-prop-diff]').forEach((b) => {
    b.onclick = () => loadProposalDiff(b.dataset.propDiff);
  });
  box.querySelectorAll('[data-prop-note]').forEach((b) => {
    b.onclick = () => addProposalNote(b.dataset.propNote);
  });
  box.querySelectorAll('[data-goto-page]').forEach((b) => {
    b.onclick = () => locateProposalPage(b.dataset.gotoPage);
  });
  box.querySelectorAll('.prop-chk').forEach((c) => {
    c.onchange = updatePropSelCount;
  });
  if (typeof document !== 'undefined') updatePropSelCount();
  if (typeof updateTopStats === 'function') updateTopStats();
}

/* S3-R7 协作可审性：受影响页、差异与审阅意见（只读／只追加，不改审批流） */
function proposalAffectedPages(x) {
  const pages = [];
  (x && Array.isArray(x.ops) ? x.ops : []).forEach((o) => {
    const p = (o && o.payload) || {};
    if (p.page) pages.push(String(p.page));
    if (p.with_page) pages.push(String(p.with_page));
  });
  return Array.from(new Set(pages));
}

async function loadProposalDiff(id) {
  const box = document.getElementById('propDiff-' + id);
  if (!box) return;
  try {
    const r = await api('/api/proposal/diff?id=' + encodeURIComponent(id));
    const items = r.items || [];
    box.hidden = false;
    box.innerHTML = items.length ? items.map((it) => {
      const bits = [];
      if (it.page) bits.push('页 ' + esc(it.page));
      if (it.block != null) bits.push('块' + esc(it.block));
      if (it.item != null) bits.push('项' + esc(it.item));
      if (it.from != null && it.to != null) {
        bits.push(esc(JSON.stringify(it.from)) + ' → ' + esc(JSON.stringify(it.to)));
      } else if (it.before != null || it.after != null) {
        const f = typeof it.before === 'object' ? JSON.stringify(it.before) : it.before;
        const t = typeof it.after === 'object' ? JSON.stringify(it.after) : it.after;
        bits.push(esc(f == null ? '' : f) + ' → ' + esc(t == null ? '' : t));
      }
      (it.warnings || []).forEach((w) => bits.push('⚠ ' + esc(w)));
      return `<div class="prop-op">${esc(it.action || '')}${bits.length ? '：' + bits.join('；') : ''}</div>`;
    }).join('') : '<span class="block-muted">无动作</span>';
  } catch (e) {
    box.hidden = false;
    box.innerHTML = '<span class="block-muted">读取差异失败：' + esc(e.message) + '</span>';
  }
}

function locateProposalPage(page) {
  if (!page) return;
  setRightTab('current');
  setCurrentPage(page);
  scrollToPage(page);
}

async function addProposalNote(id) {
  const input = document.getElementById('propNote-' + id);
  const text = input ? input.value.trim() : '';
  if (!text) { status('请先填写审阅意见', 'err'); return; }
  try {
    const r = await post('/api/proposal/note', { id, text, actor: 'workbench' });
    if (!r.ok) throw new Error(r.error || '保存意见失败');
    status('已添加审阅意见', 'ok');
    await loadProposals();
  } catch (e) {
    status('添加意见失败：' + e.message, 'err');
  }
}

function selectedProposalIds() {
  return Array.from(document.querySelectorAll('.prop-chk:checked'))
    .map((c) => c.dataset.id);
}

function updatePropSelCount() {
  if (typeof document === 'undefined') return;
  const el = $('#propSelCount');
  if (!el) return;
  const n = selectedProposalIds().length;
  el.textContent = n ? `已选 ${n}` : '';
}

async function loadProposals() {
  try {
    const r = await api('/api/proposal/list');
    renderProposals(r.items || []);
  } catch (e) {
    const box = $('#proposalList');
    if (box) box.innerHTML = `<span class="block-muted">读取提案失败：${esc(e.message)}</span>`;
  }
}

async function decideProposal(id, decision) {
  try {
    const r = await post('/api/proposal/decide', { id, decision, preview: false });
    status(`提案 ${id}：${decision === 'approve' ? '已批准' : '已拒绝'}`, 'ok');
    await loadProposals();
    if (decision === 'approve') {
      await loadSpec();
      await doPreview();
      status(`提案 ${id} 已批准：页规格副本已更新并重预览`, 'ok');
    }
    return r;
  } catch (e) {
    const msg = /409|已过期/.test(e.message) ? '提案已过期，请重新取快照' : e.message;
    status('审批失败：' + msg, 'err');
    await loadProposals();
    return null;
  }
}

async function decideProposals(decision) {
  const ids = selectedProposalIds();
  if (!ids.length) {
    status('先勾选待审提案', 'err');
    return null;
  }
  const label = decision === 'approve' ? '批准' : '拒绝';
  if (!window.confirm(`确认批量${label} ${ids.length} 份提案？`)) return null;
  try {
    const r = await post('/api/proposal/batch', { ids, decision, preview: false });
    const okN = r.ok_count || 0;
    const failN = r.failed_count || 0;
    status(`批量${label}：成功 ${okN}，失败 ${failN}`, failN ? 'err' : 'ok');
    await loadProposals();
    if (decision === 'approve' && okN > 0) {
      await loadSpec();
      await doPreview();
      status(`批量${label}：成功 ${okN}，失败 ${failN}；已重预览`, failN ? 'err' : 'ok');
    }
    return r;
  } catch (e) {
    status('批量审批失败：' + e.message, 'err');
    await loadProposals();
    return null;
  }
}

async function loadStatus() {
  try {
    const st = await api('/api/status');
    S.context = st;
    S.artifacts = Array.isArray(st.artifacts) ? st.artifacts : [];
    $('#projectName').textContent = st.project || '';
    $('#stWorkdir').textContent = st.workdir || '';
    syncStageUi();
    if (S.view === 'export') status(viewText());
  } catch (e) {
    status('读取状态失败：' + e.message, 'err');
  }
}

function fmtSize(n) {
  if (typeof n !== 'number' || !Number.isFinite(n)) return '';
  if (n < 1024) return n + ' B';
  if (n < 1024 * 1024) return (n / 1024).toFixed(1) + ' KB';
  return (n / 1024 / 1024).toFixed(2) + ' MB';
}

function artifactExt(name) {
  const s = String(name || '');
  const i = s.lastIndexOf('.');
  return i >= 0 ? s.slice(i + 1).toUpperCase() : 'FILE';
}

function syncStageUi() {
  const bp = $('#btnPreview');
  const lab = $('#btnPreviewLabel');
  if (bp) {
    if (lab) lab.textContent = S.hasPreview ? '重新生成预览' : '生成预览';
    if (bp.classList) bp.classList.toggle('ant-btn-primary', !S.hasPreview);
  }
  const rp = $('#btnRefreshPreview');
  if (rp) {
    rp.disabled = !!S.previewBusy;
    rp.textContent = S.previewDirty ? '刷新预览 •' : '刷新预览';
    rp.title = S.previewDirty
      ? '有改动尚未生成预览；点击立即刷新（也会自动刷新）'
      : '重新生成当前预览（不生成 PDF）';
  }
  const cp = $('#btnCleanPreview');
  if (cp) {
    cp.disabled = !S.hasPreview || !!S.previewBusy;
    cp.title = S.hasPreview ? '隐藏编辑叠层，只看干净页面' : '先生成预览';
  }
  const pb = !!S.previewBusy;
  ['#btnPreview', '#btnOpenSpec'].forEach((sel) => {
    const el = $(sel);
    if (!el) return;
    if (!el.dataset.baseTitle) el.dataset.baseTitle = el.title || '';
    el.disabled = pb;
    el.title = pb ? '正在生成预览，稍后再操作' : (el.dataset.baseTitle || '');
  });

  const apply = $('#btnApplyNotes');
  if (apply) {
    const canApply = S.view === 'edit' && S.notesLoaded && S.notes.length > 0 && !S.notesApplied;
    apply.disabled = !canApply || pb;
    apply.title = pb ? '正在生成预览，稍后再操作'
      : (S.notesApplied ? '这些批注已应用；新增或修改批注后可再次应用'
        : (!S.notes.length ? '先在预览中点选对象并加入批注' : '应用已保存的批注并刷新预览'));
  }
  const build = $('#btnBuild');
  const verify = $('#btnVerify');
  const open = $('#btnOpenOut');
  const hasArts = S.artifacts.length > 0;
  const mg = S.view === 'export';
  if (build) build.classList.toggle('ant-btn-primary', mg && !hasArts);
  if (verify) {
    verify.disabled = !hasArts;
    verify.classList.toggle('ant-btn-primary', mg && hasArts && S.lastVerifyOk !== true);
  }
  if (open) {
    open.disabled = !hasArts;
    open.classList.toggle('ant-btn-primary', mg && hasArts && S.lastVerifyOk === true);
  }
  const pc = $('#previewControls');
  if (pc) pc.hidden = !(S.hasPreview && S.view === 'edit');
  renderResultView();
  if (typeof updateTopStats === 'function') updateTopStats();
}

function renderResultView() {
  const icon = $('#resultIcon');
  const title = $('#resultTitle');
  const sub = $('#resultSub');
  const arts = S.artifacts || [];
  const has = arts.length > 0;
  const ok = S.lastVerifyOk === true;
  const fail = S.lastVerifyOk === false;
  if (icon) {
    icon.className = 'rb-icon' + (ok ? ' ok' : fail ? ' err' : has ? ' busy' : '');
    icon.textContent = ok ? '✓' : fail ? '!' : has ? '…' : '·';
  }
  if (title) {
    title.textContent = ok ? '校验通过 · ERR 0' : fail ? '校验未通过'
      : has ? '已有产物，尚未校验' : '尚未出件';
  }
  if (sub) {
    sub.textContent = ok ? '已生成产物并通过回读校验；核对产物后确认本轮交付。'
      : fail ? '查看下方校验结果，按失败项返修或重新出件。'
        : has ? '点工具条「校验」检查当前产物；未校验前不显示通过。'
          : '确认预览后点工具条「出件」，生成产物后再校验。';
  }

  let rows = [];
  const metrics = $('#resultMetrics');
  if (ok || fail) {
    const lines = (S.lastReport || '').split('\n').filter(
      (line) => line.startsWith('|') && !/^\|\s*:?-/.test(line));
    let pass = 0;
    let errs = 0;
    lines.slice(1).forEach((line) => {
      const cells = line.split('|').slice(1, -1).map((c) => c.trim());
      if (cells.length < 3) return;
      if (/ERR/i.test(cells[2])) errs += 1;
      else if (cells[2].includes('通过')) pass += 1;
    });
    rows = [
      { k: '校验状态', v: ok ? '通过' : '未通过', n: '来自本次校验报告' },
      { k: '通过项', v: String(pass), n: '报告表格中结果为通过的项' },
      { k: '失败项', v: String(errs), n: '结果含 ERR 的项' },
      { k: '产物文件', v: String(arts.length), n: '工作目录中的出件文件' },
    ];
  } else {
    rows = [
      { k: '当前规格', v: (S.spec?.sheets?.length || 0) + ' 页', n: (S.spec?.meta?.['版本'] || '—') },
      { k: '已有产物', v: String(arts.length), n: has ? '尚未校验' : '尚未出件' },
      { k: '校验状态', v: has ? '未校验' : '—', n: has ? '点「校验」生成报告' : '先出件' },
      { k: '当前阶段', v: '并入', n: '只确认交付，不改页规格' },
    ];
  }
  if (metrics) {
    metrics.innerHTML = rows.map((r) => `<div class="metric-card"><div class="mk">${esc(r.k)}</div><div class="mv" title="${esc(r.v)}">${esc(r.v)}</div><div class="mn">${esc(r.n)}</div></div>`).join('');
  }

  const al = $('#artifactList');
  if (al) {
    al.innerHTML = arts.length
      ? arts.map((a) => `<div class="artifact-row"><span class="note-tag">${esc(artifactExt(a.name))}</span><span class="artifact-name">${esc(a.name)}</span><span class="artifact-meta">${esc(fmtSize(a.size))}${a.mtime ? ' · ' + esc(a.mtime) : ''}</span></div>`).join('')
      : '<div class="result-empty">尚未出件：点工具条「出件」后在此列出产物。</div>';
  }
  const asum = $('#artifactSummary');
  if (asum) asum.textContent = arts.length ? arts.length + ' 个文件' : '';
  const vsum = $('#verifySummary');
  if (vsum) vsum.textContent = ok ? '通过' : (fail ? '未通过' : (has ? '未校验' : ''));
  const summary = $('#resultSummary');
  if (summary) {
    const m = (S.spec && S.spec.meta) || {};
    summary.innerHTML = '<dl class="kv">'
      + `<dt>项目</dt><dd title="${esc(S.context?.project || '')}">${esc(S.context?.project || '—')}</dd>`
      + `<dt>版本</dt><dd title="${esc(m['版本'] || '')}">${esc(m['版本'] || '—')}</dd>`
      + `<dt>规格页数</dt><dd>${(S.spec?.sheets?.length || 0)} 页</dd>`
      + `<dt>产物数</dt><dd>${arts.length} 个</dd>`
      + `<dt>校验</dt><dd>${ok ? '通过' : fail ? '未通过' : has ? '未校验' : '尚未出件'}</dd>`
      + '</dl><div class="grid-tip">出件与校验会写工作目录；不修改页规格原件。冻结与发布仍按既有 CLI／流程。</div>';
  }
}

/* ============================ 项目建档 ============================ */
async function refreshProjectPicker() {
  const box = $('#projPick');
  if (!box) return;
  try {
    const r = await api('/api/projects');
    S.context = r.current || S.context;
    box.innerHTML = (r.projects || []).map((p) => {
      if (p.error) {
        return `<option value="" disabled>${esc(p.manifest)}（无效：${esc(p.error)}）</option>`;
      }
      return `<option value="${esc(p.manifest)}"${p.current ? ' selected' : ''}>${esc(p.name)}</option>`;
    }).join('');
  } catch (e) {
    box.innerHTML = '';
  }
}

function fillProjectForm() {
  const c = S.context || {};
  $('#projName').value = '';
  $('#projId').value = '';
  $('#projSpec').value = c.spec || '';
  $('#projOutline').value = c.outline || '';
  $('#projTokens').value = c.tokens || '';
  $('#projWorkdir').value = c.workdir || '';
  $('#projNotes').value = c.notes || '';
  $('#projMsg').textContent = '';
}

async function openProjectDialog() {
  await refreshProjectPicker();
  fillProjectForm();
  $('#projMask').hidden = false;
  $('#projDialog').hidden = false;
  $('#projName').focus();
}

function closeProjectDialog() {
  $('#projMask').hidden = true;
  $('#projDialog').hidden = true;
}

async function useSelectedProject() {
  const manifest = $('#projPick').value;
  if (!manifest) return;
  busy(true, '正在切换项目…');
  try {
    const r = await post('/api/context', { manifest });
    if (!r.ok) throw new Error(r.error || '切换失败');
    status('已切换项目：' + ((r.state && r.state.project) || ''), 'ok');
    window.location.reload();
  } catch (e) {
    $('#projMsg').textContent = '切换失败：' + e.message;
    status('切换项目失败：' + e.message, 'err');
  } finally {
    busy(false);
  }
}

async function saveProject() {
  const payload = {
    name: $('#projName').value.trim(),
    project_id: $('#projId').value.trim(),
    spec: $('#projSpec').value.trim(),
    outline: $('#projOutline').value.trim(),
    tokens: $('#projTokens').value.trim(),
    workdir: $('#projWorkdir').value.trim(),
    notes: $('#projNotes').value.trim(),
  };
  if (!payload.name) {
    $('#projMsg').textContent = '请填写项目名称';
    return;
  }
  busy(true, '正在保存项目…');
  try {
    const r = await post('/api/projects/create', payload);
    if (!r.ok) throw new Error(r.error || '建档失败');
    status('项目已建档，正在切换…', 'ok');
    window.location.reload();
  } catch (e) {
    $('#projMsg').textContent = '建档失败：' + e.message;
    status('项目建档失败：' + e.message, 'err');
  } finally {
    busy(false);
  }
}

async function doBuild() {
  const outdir = ((S.context && S.context.workdir) || $('#stWorkdir').textContent || '')
    + '\\出件';
  if (!window.confirm('从当前生效规格生成出件数据并调用 InDesign。\n输出目录：' + outdir
    + '\n同名产物可能被覆盖。\n\n继续？')) return;
  busy(true, '正在出件（InDesign）…');
  try {
    const r = await post('/api/build', {});
    if (r.ok) {
      S.lastReport = '';
      S.lastVerifyOk = null;
      renderReport('');
      drawer('出件日志', r.log);
      await loadStatus();
      syncStageUi();
      status('出件完成 · ' + S.artifacts.length + ' 个产物，下一步校验', 'ok');
    } else {
      status('出件失败（' + (r.stage || '') + '）', 'err');
      drawer('出件失败', r.log);
    }
  } catch (e) {
    status('出件失败：' + e.message, 'err');
  } finally {
    busy(false);
  }
}

async function doVerify() {
  busy(true, '正在校验…');
  try {
    const r = await post('/api/verify', {});
    S.lastReport = r.report || '';
    S.lastVerifyOk = !!r.ok;
    renderReport(r.report || '');
    syncStageUi();
    status(r.ok ? '校验通过' : '校验未通过', r.ok ? 'ok' : 'err');
  } catch (e) {
    status('校验失败：' + e.message, 'err');
  } finally {
    busy(false);
  }
}

function renderReport(md) {
  const box = $('#verifyResult');
  if (!box) return;
  if (!md) { box.innerHTML = '<span class="muted">尚未校验</span>'; return; }
  const rows = [];
  md.split('\n').forEach((line) => {
    if (!line.startsWith('|')) return;
    if (/^\|\s*:?-/.test(line)) return;
    const cells = line.split('|').slice(1, -1).map((c) => c.trim());
    if (!cells.length || cells[0] === '项') return;
    rows.push(cells);
  });
  box.innerHTML = `<table class="vtable">
    <tr><th>项</th><th>值</th><th>结果</th></tr>
    ${rows.map((c) => {
      const res = c[2] || '';
      const cls = res.includes('ERR') ? 'vfail' : (res.includes('通过') ? 'vpass' : '');
      return `<tr><td>${esc(c[0])}</td><td>${esc(c[1])}</td>
              <td class="${cls}">${esc(res)}</td></tr>`;
    }).join('')}
  </table>`;
}

/* ============================ 操作日志（只读，S3-R4-A） ============================ */
const AUDIT_ACTIONS = {
  'spec/block': '块网格编辑', 'spec/page': '页计划', 'spec/text': '块文字',
  'spec/page_type': '换页型', 'spec/split': '拆页', 'spec/merge': '并页',
  'spec/drag': '网格拖拽', 'spec/section': '改节', 'spec/reset': '恢复原规格',
  'spec/save': '保存规格', 'notes/apply': '应用批注', 'notes/save': '保存批注',
  'proposal/save': '提交提案', 'proposal/approve': '批准提案',
  'proposal/reject': '拒绝提案', 'proposal/stale': '提案过期',
  'proposal/apply': '提案写回', 'proposal/batch': '批量审批',
  'preview/generate': '生成预览', 'build': '出件', 'verify': '校验',
};

function auditActionLabel(action) {
  const a = String(action || '');
  if (AUDIT_ACTIONS[a]) return AUDIT_ACTIONS[a];
  if (a.startsWith('outline/')) return '大纲修改';
  return a;
}

function auditTime(ts) {
  return String(ts || '').replace('T', ' ').slice(0, 19);
}

function auditItemHtml(r) {
  const ok = !r || r.ok !== false;
  const page = r && r.page ? ` · 页 ${esc(r.page)}` : '';
  const prop = r && r.proposal_id ? ` · 提案 ${esc(r.proposal_id)}` : '';
  const rb = r && r.revision_before != null ? r.revision_before : '—';
  const ra = r && r.revision_after != null ? r.revision_after : '—';
  const rev = (rb === '—' && ra === '—') ? '' : ` · 修订 ${esc(rb)} → ${esc(ra)}`;
  const err = r && r.error ? `<div class="audit-error">${esc(r.error)}</div>` : '';
  return `<div class="prop-item audit-item ${ok ? 'audit-ok' : 'audit-fail'}">
    <div class="prop-head"><span class="prop-tag">${ok ? '成功' : '失败'}</span>
      <span class="audit-action">${esc(auditActionLabel(r && r.action))}</span>
      <span class="prop-id">${esc((r && r.action) || '')}</span></div>
    <div class="prop-meta">${esc(auditTime(r && r.ts))} · ${esc((r && r.actor) || '')}${page}${prop}${rev}</div>
    <div class="prop-op">${esc((r && r.target) || '')}</div>
    ${err}
  </div>`;
}

function fillAuditSelect(sel, values) {
  if (!sel) return;
  const cur = sel.value;
  sel.innerHTML = '<option value="">全部</option>'
    + (values || []).map((v) => `<option value="${esc(v)}">${esc(v)}</option>`).join('');
  if (cur && (values || []).includes(cur)) sel.value = cur;
}

function renderAuditFacets(facets) {
  fillAuditSelect($('#auditPage'), (facets && facets.pages) || []);
  fillAuditSelect($('#auditActor'), (facets && facets.actors) || []);
}

function renderAuditLog(data) {
  const box = $('#auditList');
  if (!box) return;
  const items = (data && data.items) || [];
  const cnt = $('#auditCount');
  if (cnt) {
    const total = data && typeof data.total === 'number' ? data.total : items.length;
    cnt.textContent = total ? `(${items.length} / ${total})` : '';
  }
  renderAuditFacets((data && data.facets) || {});
  if (!items.length) {
    box.innerHTML = '<span class="block-muted">暂无操作记录</span>';
    return;
  }
  box.innerHTML = items.map(auditItemHtml).join('');
}

async function loadAuditLog() {
  const q = new URLSearchParams();
  const page = $('#auditPage') ? $('#auditPage').value : '';
  const actor = $('#auditActor') ? $('#auditActor').value : '';
  const action = $('#auditAction') ? $('#auditAction').value : '';
  const ok = $('#auditResult') ? $('#auditResult').value : '';
  if (page) q.set('page', page);
  if (actor) q.set('actor', actor);
  if (action) q.set('action', action);
  if (ok) q.set('ok', ok);
  q.set('limit', '100');
  try {
    const data = await api('/api/audit/log?' + q.toString());
    renderAuditLog(data);
  } catch (e) {
    const box = $('#auditList');
    if (box) box.innerHTML = `<span class="block-muted">读取操作日志失败：${esc(e.message)}</span>`;
  }
}

/* ============================ 右栏页签、布局与历史（S3-R5 / R4-C） ============================ */
function setRightTab(name) {
  const tab = ['current', 'history', 'proposal'].includes(name) ? name : 'current';
  S.rightTab = tab;
  [['#tabBtnCurrent', 'current', '#tabCurrent'], ['#tabBtnHistory', 'history', '#tabHistory'],
    ['#tabBtnProposal', 'proposal', '#tabProposal']].forEach(([btn, key, box]) => {
    const b = $(btn);
    const p = $(box);
    if (b) {
      b.classList.toggle('active', key === tab);
      b.setAttribute('aria-selected', key === tab ? 'true' : 'false');
    }
    if (p) p.hidden = key !== tab;
  });
  if (tab === 'history') { loadHistory(); loadAuditLog(); }
  if (tab === 'proposal') loadProposals();
}

function toggleOutlineEdit() {
  const box = $('#secOutline');
  if (!box) return;
  box.hidden = !box.hidden;
  if (!box.hidden) loadOutline();
  const btn = $('#btnOutlineEdit');
  if (btn) btn.textContent = box.hidden ? '编辑大纲…' : '收起编辑';
}

const LAYOUT_KEY = 'aal-ui-layout';
const LAYOUT_DEFAULT = { left: true, right: true, leftW: 240, rightW: 320 };

function applyLayout(l) {
  const st = Object.assign({}, LAYOUT_DEFAULT, l || {});
  const body = $('#appBody');
  if (body) {
    body.style.setProperty('--left-w', Math.max(200, Math.min(320, Number(st.leftW) || 240)) + 'px');
    body.style.setProperty('--right-w', Math.max(280, Math.min(480, Number(st.rightW) || 320)) + 'px');
  }
  document.body.classList.toggle('hide-left', !st.left);
  document.body.classList.toggle('hide-right', !st.right);
  const rl = $('#resizeLeft');
  const rr = $('#resizeRight');
  if (rl) rl.hidden = !st.left;
  if (rr) rr.hidden = !st.right;
  S.layout = st;
  return st;
}

function saveLayout() {
  try { localStorage.setItem(LAYOUT_KEY, JSON.stringify(S.layout)); } catch (_) { /* ignore */ }
}

function loadLayout() {
  let saved = null;
  try { saved = JSON.parse(localStorage.getItem(LAYOUT_KEY) || 'null'); } catch (_) { saved = null; }
  S.layout = applyLayout(saved);
}

function setLayoutPreset(name) {
  const cur = Object.assign({}, S.layout || LAYOUT_DEFAULT);
  if (name === 'review') { cur.left = false; cur.right = true; setView('edit'); }
  else if (name === 'export') { cur.left = false; cur.right = true; setView('export'); }
  else { cur.left = true; cur.right = true; setView('edit'); }
  applyLayout(cur);
  saveLayout();
  status('布局：' + (name === 'review' ? '审阅' : (name === 'export' ? '导出' : '编辑')), 'ok');
}

function togglePanel(side) {
  const cur = Object.assign({}, S.layout || LAYOUT_DEFAULT);
  cur[side] = !cur[side];
  applyLayout(cur);
  saveLayout();
}

function bindResizer(sel, side) {
  const el = $(sel);
  if (!el) return;
  el.addEventListener('pointerdown', (e) => {
    e.preventDefault();
    const startX = e.clientX;
    const cur = Object.assign({}, S.layout || LAYOUT_DEFAULT);
    const startW = side === 'left' ? cur.leftW : cur.rightW;
    const move = (ev) => {
      const dx = ev.clientX - startX;
      if (side === 'left') cur.leftW = Math.max(200, Math.min(320, startW + dx));
      else cur.rightW = Math.max(280, Math.min(480, startW - dx));
      applyLayout(cur);
    };
    const up = () => {
      document.removeEventListener('pointermove', move);
      document.removeEventListener('pointerup', up);
      saveLayout();
    };
    document.addEventListener('pointermove', move);
    document.addEventListener('pointerup', up);
  });
}

function updateTopStats() {
  const pid = S.curPage || S.selPage;
  const mp = pid ? pageMetrics(pid) : null;
  const warns = (mp && mp.warn) ? mp.warn.length : 0;
  const notes = pid ? pageNotes(pid).length : 0;
  const pending = (S.notes || []).length;
  [['#chipWarnCount', warns], ['#chipNotesCount', notes],
    ['#alertWarnCount', warns], ['#alertNotesCount', notes],
    ['#alertPendingCount', pending]].forEach(([sel, v]) => {
    const el = $(sel);
    if (el) el.textContent = String(v);
  });
  const bar = $('#pageAlertBar');
  if (bar) bar.hidden = !(S.hasPreview && S.view === 'edit');
}

function updateHistoryButtons(canUndo, canRedo) {
  [['#btnUndo', canUndo], ['#btnHistoryUndo', canUndo],
    ['#btnRedo', canRedo], ['#btnHistoryRedo', canRedo]].forEach(([sel, on]) => {
    const b = $(sel);
    if (b) b.disabled = !on;
  });
}

function renderHistory(data) {
  const box = $('#historyList');
  if (!box) return;
  const items = (data && data.items) || [];
  const cnt = $('#historyCount');
  if (cnt) cnt.textContent = data && data.total ? `(${data.total} 步 · 当前 ${data.cursor})` : '';
  updateHistoryButtons(!!(data && data.can_undo), !!(data && data.can_redo));
  if (!items.length) {
    box.innerHTML = '<span class="block-muted">暂无历史：修改页规格后在此出现，可撤销／重做／回到某步。</span>';
    return;
  }
  box.innerHTML = items.map((it) => {
    const target = it.undone ? it.state_after : it.state_before;
    const label = it.undone ? '恢复到此后' : '回到此步';
    return `<div class="prop-item history-item ${it.undone ? 'is-undone' : ''}">
      <div class="prop-head"><span class="audit-action">${esc(it.summary || it.action || '')}</span></div>
      <div class="prop-meta">${esc(auditTime(it.ts))} · ${esc(it.kind || '')}${it.page ? ' · 页 ' + esc(it.page) : ''}${it.proposal_id ? ' · 提案 ' + esc(it.proposal_id) : ''}</div>
      <div class="ol-actions"><button class="ant-btn ant-btn-sm" type="button" data-revert="${esc(target)}" title="恢复历史状态（会校验修订号）">${label}</button></div>
    </div>`;
  }).join('');
  box.querySelectorAll('[data-revert]').forEach((b) => {
    b.onclick = () => revertToStep(Number(b.dataset.revert));
  });
}

async function loadHistory() {
  try {
    const data = await api('/api/history?limit=50');
    renderHistory(data);
  } catch (e) {
    const box = $('#historyList');
    if (box) box.innerHTML = `<span class="block-muted">读取历史失败：${esc(e.message)}</span>`;
  }
}

async function revertToStep(to) {
  try {
    const r = await post('/api/spec/revert', { to, revision: S.rev.spec });
    if (!r.ok) throw new Error(r.error || '回退失败');
    status('已回到历史第 ' + to + ' 步', 'ok');
    await loadSpec();
    await doPreview();
    await loadHistory();
  } catch (e) {
    status('回退失败：' + e.message, 'err');
    if (/409|修订号/.test(e.message)) { await loadSpec(); await loadHistory(); }
  }
}

/* ============================ 事件绑定 ============================ */

async function openOutputDir() {
  if (!S.artifacts.length) {
    status('尚未出件，没有可打开的产物目录', 'err');
    return;
  }
  try {
    const r = await post('/api/open-output', {});
    if (!r.ok) throw new Error(r.error || '打开失败');
    status('已打开产物目录：' + (r.path || ''), 'ok');
  } catch (e) {
    status('打开产物目录失败：' + e.message, 'err');
  }
}

$('#btnPreview').onclick = doPreview;
$('#btnRefreshPreview').onclick = () => flushPreview(true);
$('#btnCleanPreview').onclick = () => setPreviewMode('clean');
$('#btnPreviewEdit').onclick = () => setPreviewMode('edit');
$('#btnPreviewGrid').onclick = () => setPreviewMode('grid');
$('#btnExitClean').onclick = () => setPreviewMode('edit');
$('#btnBackEdit').onclick = () => setView('edit');
$('#btnRefreshProposal').onclick = loadProposals;
$('#btnBatchApprove').onclick = () => decideProposals('approve');
$('#btnBatchReject').onclick = () => decideProposals('reject');
$('#btnRefreshNotes').onclick = () => loadNotes();
$('#btnApplyNotes').onclick = applyNotes;
$('#btnClearNotes').onclick = async () => {
  if (!S.notesLoaded || !S.notes.length) return;
  if (!window.confirm('清空全部 ' + S.notes.length + ' 条批注？\n这会覆盖批注文件，且不能撤销。')) return;
  const before = S.notes.slice();
  S.notes = [];
  S.notesApplied = false;
  S.appliedNotesRev = null;
  const ok = await saveNotes({ silent: true });
  if (!ok) S.notes = before;
  renderNotes();
  renderNotesSummary();
  syncStageUi();
  status(ok ? '已清空批注' : '清空失败', ok ? 'ok' : 'err');
};
$('#btnBuild').onclick = doBuild;
$('#btnVerify').onclick = doVerify;
$('#btnProject').onclick = openProjectDialog;
$('#projClose').onclick = closeProjectDialog;
$('#projMask').onclick = closeProjectDialog;
$('#projSave').onclick = saveProject;
$('#projUse').onclick = useSelectedProject;
$('#btnOpenOut').onclick = openOutputDir;

$('#btnAuditRefresh').onclick = loadAuditLog;
['#auditPage', '#auditActor', '#auditAction', '#auditResult'].forEach((s) => {
  const el = $(s);
  if (el) el.onchange = loadAuditLog;
});
$('#btnOutlineEdit').onclick = toggleOutlineEdit;
$$('.side-tab').forEach((b) => { b.onclick = () => setRightTab(b.dataset.tab); });
$('#chipProposals').onclick = () => setRightTab('proposal');
$('#chipWarn').onclick = () => { setRightTab('current'); const e = $('#secSpec'); if (e) e.scrollIntoView({ block: 'start' }); };
$('#chipNotes').onclick = () => { setRightTab('current'); const e = $('#secNotesSummary'); if (e) e.scrollIntoView({ block: 'start' }); };
$('#alertWarn').onclick = $('#chipWarn').onclick;
$('#alertNotes').onclick = $('#chipNotes').onclick;
$('#alertPending').onclick = () => setRightTab('proposal');
$('#btnPresetEdit').onclick = () => setLayoutPreset('edit');
$('#btnPresetReview').onclick = () => setLayoutPreset('review');
$('#btnPresetExport').onclick = () => setLayoutPreset('export');
$('#btnToggleLeft').onclick = () => togglePanel('left');
$('#btnToggleRight').onclick = () => togglePanel('right');
$('#btnLayoutReset').onclick = () => { S.layout = applyLayout(LAYOUT_DEFAULT); saveLayout(); status('已恢复默认布局', 'ok'); };
$('#btnUndo').onclick = undoSpec;
$('#btnRedo').onclick = redoSpec;
$('#btnHistoryUndo').onclick = undoSpec;
$('#btnHistoryRedo').onclick = redoSpec;
bindResizer('#resizeLeft', 'left');
bindResizer('#resizeRight', 'right');
$$('.struct-tab').forEach((b) => { b.onclick = () => setStructMode(b.dataset.struct); });
$('#btnPrevPage').onclick = () => stepPage(-1);
$('#btnNextPage').onclick = () => stepPage(1);
$('#btnFirstPage').onclick = goFirstPage;

/* 键盘：Esc 退出干净预览／关闭运行日志弹层 */
document.addEventListener('keydown', (e) => {
  if (e.key !== 'Escape') return;
  if (S.cleanPreview) {
    e.preventDefault();
    setCleanPreview(false);
    return;
  }
  if (!$('#drawer').hidden) {
    e.preventDefault();
    closeDrawer();
  }
});

$('#btnApprovePage').onclick = approveCurrentPage;
$('#btnAddNote').onclick = () => openNoteEditor('note');
$('#btnSetText').onclick = () => openNoteEditor('set_text');
$('#btnReplaceText').onclick = () => openNoteEditor('replace');
$('#btnNoteCommit').onclick = commitNoteEditor;
$('#btnNoteCancel').onclick = closeNoteEditor;

$('#btnZoomIn').onclick = () => applyZoom(S.zoom + 0.1);
$('#btnZoomOut').onclick = () => applyZoom(S.zoom - 0.1);
$('#btnZoomFit').onclick = zoomFit;
$('#btnZoomFitPage').onclick = zoomFitPage;
$('#zoomVal').onclick = () => applyZoom(1);

$('#drawerClose').onclick = closeDrawer;
$('#logMask').onclick = closeDrawer;

$('#btnOpenSpec').onclick = loadSpec;
$('#btnDupPage').onclick = () => doPagePlan('duplicate');
$('#btnDelPage').onclick = () => doPagePlan('remove');
$('#btnPageUp').onclick = () => doPagePlan('move', 'up');
$('#btnPageDown').onclick = () => doPagePlan('move', 'down');
$('#btnPageType').onclick = () => doPageType();
$('#btnSplitPage').onclick = () => doSplitPage();
$('#btnOutlineReset').onclick = async () => {
  if (!window.confirm('放弃大纲副本改动，恢复大纲原件？\n不会改当前页规格副本，但会影响后续文档出件目录。')) return;
  await postOutline({ action: 'reset' });
};
$('#btnMergePage').onclick = () => doMergePage();
$('#btnBlockText').onclick = editBlockText;
$('#btnResetSpec').onclick = resetSpec;
$('#btnSpecDiff').onclick = showSpecDiff;

/* 窗口标题栏与最小化/最大化/关闭一律用 Windows 原生控件，
   页面不再自绘，也不处理拖动。 */

/* ---------------------------------------------------------------
   Ctrl+滚轮：必须拦在 window 的捕获阶段。
   WebView2 的缩放是浏览器默认手势，只在 #previewScroll 上 preventDefault
   挡不住——事件先被浏览器拿去缩放整页了。这里在捕获阶段吞掉，
   再自己决定缩放预览还是忽略。
   --------------------------------------------------------------- */
window.addEventListener('wheel', (e) => {
  if (!e.ctrlKey) return;
  e.preventDefault();          // 挡住 WebView2 整页缩放
  e.stopPropagation();
  const inPreview = $('#previewArea').contains(e.target);
  if (inPreview && !$('#previewScroll').hidden) {
    applyZoom(S.zoom + (e.deltaY < 0 ? 0.1 : -0.1));
  }
}, { passive: false, capture: true });

/* S3-R1 #1：预览区滚轮翻页（父文档内滚动区；iframe 内由 hookFrameWheel 处理）。 */
$('#previewScroll').addEventListener('wheel', (e) => {
  if (e.ctrlKey) return;
  if (Math.abs(e.deltaY) < 4) return;
  e.preventDefault();
  wheelStep(e.deltaY > 0 ? 1 : -1);
}, { passive: false });

/* S3-R1 #1：键盘翻页（PageUp／PageDown／Home／End）；输入框内不拦截。 */
document.addEventListener('keydown', (e) => {
  const tag = (e.target && e.target.tagName) || '';
  if (['INPUT', 'TEXTAREA', 'SELECT'].includes(tag)) return;
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  if (S.view !== 'edit') return;
  if (!['PageDown', 'PageUp', 'Home', 'End'].includes(e.key)) return;
  e.preventDefault();
  if (e.key === 'PageDown') stepPage(1);
  else if (e.key === 'PageUp') stepPage(-1);
  else if (e.key === 'Home') goFirstPage();
  else goLastPage();
});

/* S3-R4-C／R5 补齐：撤销 Ctrl+Z，重做 Ctrl+Y 或 Ctrl+Shift+Z（编辑视图；输入框内不拦截） */
document.addEventListener('keydown', (e) => {
  if (!(e.ctrlKey || e.metaKey)) return;
  if (S.view !== 'edit' || S.cleanPreview) return;
  const tag = (e.target && e.target.tagName) || '';
  if (['INPUT', 'TEXTAREA', 'SELECT'].includes(tag)) return;
  if (e.target && e.target.isContentEditable) return;
  const k = String(e.key || '').toLowerCase();
  if (k === 'z' && !e.shiftKey) {
    e.preventDefault();
    undoSpec();
  } else if ((k === 'z' && e.shiftKey) || k === 'y') {
    e.preventDefault();
    redoSpec();
  }
});

/* 兜底：部分输入法/触控板会发 ctrl+wheel 之外的组合键 */
window.addEventListener('keydown', (e) => {
  if (!(e.ctrlKey || e.metaKey)) return;
  // 拦掉 WebView2 自带的整页缩放快捷键
  if (['+', '=', '-', '_', '0'].includes(e.key)) {
    const inPreview = $('#previewArea').contains(document.activeElement)
      || document.activeElement === document.body;
    if (!inPreview) return;                    // 不在预览区就不处理
    e.preventDefault();
    e.stopPropagation();
    if (e.key === '0') applyZoom(1);
    else applyZoom(S.zoom + (e.key === '-' || e.key === '_' ? -0.1 : 0.1));
  }
}, { capture: true });

/* Ctrl+S 保存批注：只在修改阶段且批注已载入时生效。
   绝不能把未载入的空 S.notes 写回，覆盖已保存的批注文件。 */
document.addEventListener('keydown', (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === 's') {
    e.preventDefault();
    if (S.view !== 'edit' || !S.notesLoaded) {
      status('当前阶段不保存批注；请先进入「修改」并等待批注载入', 'busy');
      return;
    }
    saveNotes();
  }
});

/* 窗口尺寸变化：适应宽度模式下自动重算 */
let rzTimer = null;
window.addEventListener('resize', () => {
  if (!S.fitMode) return;
  clearTimeout(rzTimer);
  rzTimer = setTimeout(() => { if (S.fitPageMode) zoomFitPage(); else zoomFit(); }, 120);
});

/* 启动 */
(async function init() {
  loadLayout();
  setView('edit');
  setPreviewMode('edit');
  setStructMode('pages');
  setRightTab('current');
  status('就绪');
  await loadSpec();
  await loadNotes({ silent: true });
  await loadStatus();
  await loadProposals();
  await loadHistory();
  syncStageUi();
  if (S.spec) await doPreview();   // 首次进入默认生成预览
  else status(viewText(), 'err');
})();
