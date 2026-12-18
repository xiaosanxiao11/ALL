'use strict';

// 从真实 app.js 提取 applyZoom／zoomFit，配合最小 DOM 桩验证适应宽度状态。
// 用法：node tests/js/ui_zoom_probe.js <app.js>
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');

const src = fs.readFileSync(process.argv[2], 'utf8');

function slice(start, end) {
  const a = src.indexOf(start);
  const b = src.indexOf(end, a);
  if (a < 0 || b < 0) throw new Error('未找到片段：' + start);
  return src.slice(a, b);
}

const code = [
  'const ZOOM_MIN = 0.25; const ZOOM_MAX = 2.5;',
  'const S = { zoom: 1, baseW: 1000, baseH: 500, fitMode: false };',
  'const els = {};',
  'function el(sel) { return els[sel] || (els[sel] = { style: {}, textContent: "" }); }',
  'const $ = (sel) => el(sel);',
  'function status() {}',
  'function hookFrameWheel() {}',
  slice('function applyZoom(', '/* 在 iframe 内部拦截'),
  slice('function zoomFit(', '/* ============================ 页规格'),
  'globalThis.__zoomProbe = { S, applyZoom, zoomFit, el };',
].join('\n');

vm.runInThisContext(code, { filename: 'app.js-zoom-probe' });
const p = globalThis.__zoomProbe;

p.el('#previewScroll').clientWidth = 840;
p.zoomFit();
assert.strictEqual(p.S.fitMode, true, 'zoomFit 应置 fitMode=true');
assert.strictEqual(Math.round(p.S.zoom * 100), 80);

p.el('#previewScroll').clientWidth = 1040;
p.zoomFit();
assert.strictEqual(Math.round(p.S.zoom * 100), 100, '窗口变宽后重新适应');

p.applyZoom(1.1);
assert.strictEqual(p.S.fitMode, false, '手动缩放应退出适应宽度模式');
assert.strictEqual(Math.round(p.S.zoom * 100), 110);

console.log('ui_zoom_probe: OK');
