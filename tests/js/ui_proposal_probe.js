'use strict';

// 验证 app.js 的提案面板渲染与交互：提取 renderProposals／proposalOpBrief 等函数，
// 用最小 DOM 桩检查 HTML 输出与按钮回调。
// 用法：node tests/js/ui_proposal_probe.js <app.js>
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
  'function el(sel) { return els[sel] || (els[sel] = { innerHTML: "", textContent: "", querySelectorAll: () => [] }); }',
  'const $ = (sel) => el(sel);',
  'function esc(s) { return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"); }',
  'function status() {}',
  slice('const PROPOSAL_STATUS', 'async function loadProposals()'),
  'globalThis.__proposalProbe = { renderProposals, proposalOpBrief, els };',
].join('\n');

vm.runInThisContext(code, { filename: 'app.js-proposal-probe' });
const p = globalThis.__proposalProbe;

// 1. 待审提案：出现批准／拒绝按钮，动作摘要带页号与动作名
p.renderProposals([{
  id: 'p-1', status: 'pending', author: 'dsh-agent', created_at: '2026-12-18T16:00:00+0800',
  base_revision: 2, reason: '标题与大纲不一致',
  ops: [{ action: 'spec/text', payload: { page: 'B-01', block: 0, text: '新标题' } }],
}]);
const html = p.els['#proposalList'].innerHTML;
assert(html.includes('data-prop-act="approve"'), '待审应有批准按钮');
assert(html.includes('data-prop-act="reject"'), '待审应有拒绝按钮');
assert(html.includes('class="prop-chk"'), '待审应有批量勾选框');
assert(html.includes('data-id="p-1"'), '勾选框应带提案 id');
assert(html.includes('标题与大纲不一致'), '理由应显示');
assert(html.includes('基线修订号 2'), '基线修订号应显示');
assert(html.includes('spec/text · 页 B-01'), '动作摘要应含动作名与页号');
assert.strictEqual(p.els['#proposalCount'].textContent, '(1 待审 / 1)', '计数应显示待审数');

// 2. 已决提案：不应出现按钮
p.renderProposals([{
  id: 'p-2', status: 'approved', author: 'dsh-agent', created_at: 't', base_revision: 0,
  reason: '', ops: [],
}]);
const html2 = p.els['#proposalList'].innerHTML;
assert(!html2.includes('data-prop-act'), '已决提案不应有按钮');
assert(!html2.includes('prop-chk'), '已决提案不应有勾选框');
assert(html2.includes('已批准'), '状态文案应显示');
assert.strictEqual(p.els['#proposalCount'].textContent, '(0 待审 / 1)', '计数应反映待审为 0');

// 3. 空列表
p.renderProposals([]);
assert(p.els['#proposalList'].innerHTML.includes('暂无提案'), '空列表应显示提示');

// 4. 动作摘要对各类动作不抛错
const samples = [
  { action: 'spec/page', payload: { page: 'B-01', action: 'duplicate' } },
  { action: 'spec/merge', payload: { page: 'B-01', with_page: 'B-02' } },
  { action: 'spec/page_type', payload: { page: 'B-01', page_type: 'A' } },
  { action: 'outline', payload: { action: 'rename_chapter', chapter_id: 'ch-01', name: 'x' } },
];
for (const op of samples) {
  const s = p.proposalOpBrief(op);
  assert(typeof s === 'string' && s.length > 0, '动作摘要不得为空：' + JSON.stringify(op));
}
assert.strictEqual(p.proposalOpBrief({ action: 'spec/merge', payload: { page: 'B-01', with_page: 'B-02' } }), 'spec/merge · 页 B-01 · 并入 B-02');

console.log('ui_proposal_probe: OK');
