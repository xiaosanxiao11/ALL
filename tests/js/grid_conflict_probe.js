'use strict';

// S3-R2 #4 冲突判定探针：从真实 app.js 提取 gridCellsOf／gridConflicts。
// 用法：node tests/js/grid_conflict_probe.js <app.js>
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
  slice('function gridCellsOf(', 'function paintGridConflict('),
  'globalThis.__gridProbe = { gridCellsOf, gridConflicts };',
].join('\n');
vm.runInThisContext(code, { filename: 'app.js-grid-probe' });
const p = globalThis.__gridProbe;

const sh = {
  blocks: [
    { role: 'band', col: 0, row: 0, span: 2, rows: 2 },
    { role: 'panel', col: 0, row: 2, span: 2, rows: 1 },
    { role: 'panel', col: 0, row: 3, span: 2, rows: 1 },
    { role: 'figure', col: 2, row: 0, span: 2, rows: 2 },
  ],
};

// 拖到自身原位置：不与其他块重叠
let c = p.gridConflicts(sh, 0, { col: 0, row: 0, span: 2, rows: 2 });
assert.deepStrictEqual(c.blocks, [], '原位置不应冲突');
assert.strictEqual(c.cells.length, 0);

// 拖到 panel 区域：与两个 panel 重叠，应报告 2 块、4 格
c = p.gridConflicts(sh, 0, { col: 0, row: 2, span: 2, rows: 2 });
assert.deepStrictEqual(c.blocks, [1, 2], '应命中两个 panel');
assert.strictEqual(c.cells.length, 4, '重叠应为 2×2=4 格');

// 图框不参与网格硬冲突
c = p.gridConflicts(sh, 0, { col: 2, row: 0, span: 2, rows: 2 });
assert.deepStrictEqual(c.blocks, [], '图框不应判为硬冲突');

// 紧邻但不重叠：不冲突
c = p.gridConflicts(sh, 0, { col: 2, row: 2, span: 2, rows: 1 });
assert.deepStrictEqual(c.blocks, [], '紧邻不应冲突');

console.log('grid_conflict_probe: OK');
