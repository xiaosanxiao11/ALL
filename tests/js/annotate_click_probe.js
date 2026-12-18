'use strict';

// 用最小 DOM 桩执行真实的 annotate.PANEL_JS，核验「页面级 .item（图注）」点击能否被选中。
// 用法：node tests/js/annotate_click_probe.js <panel-js-body-file>
const fs = require('fs');
const vm = require('vm');

class ClassList {
  constructor() { this._set = new Set(); }
  add(...names) { names.forEach((n) => this._set.add(n)); }
  remove(...names) { names.forEach((n) => this._set.delete(n)); }
  toggle(name, force) {
    const next = force === undefined ? !this._set.has(name) : !!force;
    if (next) this._set.add(name); else this._set.delete(name);
    return next;
  }
  contains(name) { return this._set.has(name); }
}

function El(tag) {
  this.tagName = tag;
  this.disabled = false;
  this.innerHTML = '';
  this.textContent = '';
  this.value = '';
  this.style = {};
  this.classList = new ClassList();
  this.dataset = {};
  this.children = [];
}
El.prototype.appendChild = function (child) { this.children.push(child); return child; };
El.prototype.querySelectorAll = function () { return []; };
El.prototype.focus = function () {};
El.prototype.scrollIntoView = function () {};
El.prototype.remove = function () {};
El.prototype.getBoundingClientRect = function () {
  return { left: 0, top: 0, width: 0, height: 0 };
};

const els = {};
function getEl(id) { return els[id] || (els[id] = new El('div')); }
let itemEl = null;

const document = {
  getElementById: getEl,
  createElement: (tag) => new El(tag),
  addEventListener: (type, fn) => { if (type === 'click') document.__click = fn; },
  querySelectorAll: () => [],
  querySelector: (sel) => (itemEl && sel.indexOf('.item[') === 0 ? itemEl : null),
  body: new El('body'),
};
const window = {
  addEventListener: () => {},
  getSelection: () => '',
};
function fetch() { return Promise.reject(new Error('offline')); }

globalThis.document = document;
globalThis.window = window;
globalThis.fetch = fetch;

const code = fs.readFileSync(process.argv[2], 'utf8');
vm.runInThisContext(code, { filename: 'annotate-panel.js' });
if (typeof document.__click !== 'function') throw new Error('面板未注册 click 处理');

itemEl = new El('div');
itemEl.dataset = { page: 'B-01', block: '3', item: '0', role: 'figure_caption' };
itemEl.textContent = '中试车间标准层剖面示意';
itemEl.closest = (sel) => (sel === '.item' ? itemEl : null);

document.__click({ target: itemEl });

console.log(JSON.stringify({
  current: getEl('aalCur').innerHTML,
  replaceDisabled: getEl('aalReplace').disabled,
  setTextDisabled: getEl('aalSetText').disabled,
  hasTarget: itemEl.classList.contains('aal-target'),
}));
