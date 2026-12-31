'use strict';

// 验证 app.js 的操作日志面板渲染：提取 AUDIT_ACTIONS～renderAuditLog 片段，
// 用最小 DOM 桩检查只读日志的展示、转义与筛选下拉。
// 用法：node tests/js/ui_audit_probe.js <app.js>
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
  'const els = {};',
  'function el(sel) { return els[sel] || (els[sel] = { innerHTML: "", textContent: "", value: "" }); }',
  'const $ = (sel) => el(sel);',
  'function esc(s) { return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"); }',
  slice('const AUDIT_ACTIONS', 'async function loadAuditLog()'),
  'globalThis.__auditProbe = { renderAuditLog, auditActionLabel, auditTime, auditItemHtml, els };',
].join('\n');

vm.runInThisContext(code, { filename: 'app.js-audit-probe' });
const p = globalThis.__auditProbe;

// 1. 正常与失败记录：动作标签、页号、修订号、成功／失败标记
p.renderAuditLog({
  total: 3,
  items: [
    {
      ts: '2026-12-31T10:00:01+0800', actor: 'workbench', action: 'spec/block',
      target: 'outputs/w/spec-编辑后.json', revision_before: 0, revision_after: 1,
      ok: true, page: 'B-01',
    },
    {
      ts: '2026-12-31T10:00:02+0800', actor: 'dsh-agent', action: 'proposal/save',
      target: 'outputs/w/提案/提案-p1.json', ok: true, proposal_id: 'p1', phase: 'received',
    },
    {
      ts: '2026-12-31T10:00:03+0800', actor: 'workbench', action: 'spec/text',
      target: 'outputs/w/spec-编辑后.json', ok: false, page: 'B-01',
      error: 'revision 不符 <script>',
    },
  ],
  facets: { pages: ['B-01'], actors: ['workbench', 'dsh-agent'] },
});
const html = p.els['#auditList'].innerHTML;
assert(html.includes('块网格编辑'), '动作应显示中文标签');
assert(html.includes('页 B-01'), '应显示页号');
assert(html.includes('修订 0 → 1'), '应显示修订前后');
assert(html.includes('提案 p1'), '应显示提案 id');
assert(html.includes('audit-ok'), '成功记录应有成功标记');
assert(html.includes('audit-fail'), '失败记录应有失败标记');
assert(html.includes('revision 不符 &lt;script&gt;'), '错误文本须转义后显示');
assert(!html.includes('<script>'), '错误文本不得原样注入');
assert.strictEqual(p.els['#auditCount'].textContent, '(3 / 3)', '计数应显示本次条数与总数');
assert(p.els['#auditPage'].innerHTML.includes('value="B-01"'), '页筛选应含出现过的页');
assert(p.els['#auditActor'].innerHTML.includes('value="dsh-agent"'), '来源筛选应含出现过的来源');

// 2. 空列表
p.renderAuditLog({ total: 0, items: [], facets: {} });
assert(p.els['#auditList'].innerHTML.includes('暂无操作记录'), '空列表应显示提示');
assert.strictEqual(p.els['#auditCount'].textContent, '', '空列表计数应为空');

// 3. 动作标签与时间格式
assert.strictEqual(p.auditActionLabel('outline/rename'), '大纲修改');
assert.strictEqual(p.auditActionLabel('preview/generate'), '生成预览');
assert.strictEqual(p.auditActionLabel('unknown/action'), 'unknown/action');
assert.strictEqual(p.auditTime('2026-12-31T10:00:01+0800'), '2026-12-31 10:00:01');
assert.strictEqual(p.auditTime(''), '');

console.log('ui_audit_probe: OK');
