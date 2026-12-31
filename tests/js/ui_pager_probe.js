'use strict';

// S3-R1 翻页逻辑探针：从真实 app.js 提取 stepPage／wheelStep／goFirstPage／goLastPage，
// 用最小桩验证首尾夹紧、一次滚轮手势一页、回到开头。
// 用法：node tests/js/ui_pager_probe.js <app.js>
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

const calls = [];
const code = [
  'const S = { curPage: "B-02", spec: { sheets: [{ id: "B-01" }, { id: "B-02" }, { id: "B-03" }] } };',
  'function pageIds() { return S.spec.sheets.map((x) => x.id); }',
  'function currentSheet() { return S.spec.sheets.find((x) => x.id === S.curPage) || null; }',
  'function setCurrentPage(pid) { S.curPage = pid; __calls.push(pid); }',
  'function status() {}',
  'const __calls = [];',
  slice('function stepPage(', 'let pageWheelLock'),
  slice('let pageWheelLock', 'function goFirstPage'),
  slice('function goFirstPage(', '/* 整页适配'),
  'globalThis.__pagerProbe = { S, stepPage, wheelStep, goFirstPage, goLastPage, __calls };',
].join('\n');

vm.runInThisContext(code, { filename: 'app.js-pager-probe' });
const p = globalThis.__pagerProbe;

p.stepPage(1);
assert.strictEqual(p.S.curPage, 'B-03', '下一页应到 B-03');
p.stepPage(1);
assert.strictEqual(p.S.curPage, 'B-03', '最后一页应停住');
p.stepPage(-1);
assert.strictEqual(p.S.curPage, 'B-02', '上一页应回 B-02');

// 一次滚轮手势只翻一页：连续两次立即调用只生效第一次
p.S.curPage = 'B-01';
p.wheelStep(1);
assert.strictEqual(p.S.curPage, 'B-02', '首次滚轮应翻一页');
p.wheelStep(1);
assert.strictEqual(p.S.curPage, 'B-02', '同一次手势的连续滚轮应被节流');

p.goFirstPage();
assert.strictEqual(p.S.curPage, 'B-01', '回到开头应到 B-01');
p.goLastPage();
assert.strictEqual(p.S.curPage, 'B-03', '到最后一页应到 B-03');

console.log('ui_pager_probe: OK');
