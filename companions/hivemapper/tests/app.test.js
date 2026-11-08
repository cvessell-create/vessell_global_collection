/* Copyright 2026 Christopher R. Vessell. Licensed under Apache-2.0. */
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const L = require('../logic.js');
const source = fs.readFileSync(path.join(__dirname, '../app.js'), 'utf8');

function browser(saved = new Map()) {
  class Element {
    constructor() {
      this.children = [];
      this.dataset = {};
      this.listeners = {};
      this.textContent = '';
      this.value = '';
      this.values = {};
      this.files = [];
    }
    append(child) { this.children.push(child); }
    replaceChildren(...children) { this.children = children; }
    addEventListener(event, handler) { this.listeners[event] = handler; }
    reset() { this.values = {}; }
    click() { this.clicked = true; }
    dispatch(type) {
      return this.listeners[type]({ currentTarget: this, preventDefault() {} });
    }
  }
  const nodes = new Map();
  const created = [];
  const prompts = [];
  const errors = [];
  const state = { confirm: true, storageError: false };
  const document = {
    getElementById(id) {
      if (!nodes.has(id)) nodes.set(id, new Element());
      return nodes.get(id);
    },
    createElement(tag) {
      const node = new Element();
      node.tag = tag;
      created.push(node);
      return node;
    },
  };
  const storage = {
    getItem(key) {
      if (state.storageError) throw new Error('Storage is unavailable.');
      return saved.get(key) ?? null;
    },
    setItem(key, value) {
      if (state.storageError) throw new Error('Storage is unavailable.');
      saved.set(key, value);
    },
    removeItem(key) {
      if (state.storageError) throw new Error('Storage is unavailable.');
      saved.delete(key);
    },
  };
  const context = vm.createContext({
    document, window: {
      HivemapperLogic: L,
      confirm(text) { prompts.push(text); return state.confirm; },
    },
    FormData: class {
      constructor(form) { this.form = form; }
      entries() { return Object.entries(this.form.values); }
    },
    localStorage: storage, console: { error(...args) { errors.push(args); } },
    Error, Intl, Blob,
    URL: { createObjectURL(blob) { state.exportedBlob = blob; return 'blob:test'; }, revokeObjectURL() {} },
    setTimeout(action) { action(); },
  });
  vm.runInContext(source, context);
  const node = (id) => document.getElementById(id);
  const data = () => JSON.parse(vm.runInContext('JSON.stringify(ledger)', context));
  const submit = (id, values) => {
    node(id).values = values;
    node(id).dispatch('submit');
  };
  return { node, data, submit, saved, state, created, errors, prompts };
}

function session(id = 'trip-1') {
  return { id, date: '2026-11-02', minutes: '60', miles: '20',
    fuelUsd: '3.10', dataUsd: '0.20', wearUsd: '1.00', otherUsd: '0',
    source: 'Synthetic test only' };
}
function reward(extra = {}) {
  return { id: 'reward-1', sessionId: 'trip-1', status: 'pending', honey: '10',
    reference: 'Synthetic statement', proceedsUsd: '', ...extra };
}

test('adding sessions renders options and safe text, without automatically saving', () => {
  const b = browser();
  b.submit('session-form', { ...session(), source: '<img onerror=alert(1)>' });
  assert.equal(b.data().sessions.length, 1);
  assert.equal(b.node('session-select').children[0].value, 'trip-1');
  assert.equal(b.node('sessions').children[0].children[4].textContent, '<img onerror=alert(1)>');
  assert.equal(b.saved.size, 0);
  assert.equal(b.errors.length, 0);
});
test('reconciliation replaces pending reward only after confirmation, without double counting', () => {
  const b = browser();
  b.submit('session-form', session());
  b.submit('reward-form', reward());
  b.state.confirm = false;
  b.submit('reward-form', reward({ status: 'received', proceedsUsd: '5.31' }));
  assert.equal(b.data().rewards[0].status, 'pending');
  b.state.confirm = true;
  b.submit('reward-form', reward({ status: 'received', proceedsUsd: '5.31' }));
  assert.equal(b.data().rewards.length, 1);
  const s = L.summarize(b.data());
  assert.equal(s.pendingHoneyUnits, 0);
  assert.equal(s.receivedHoneyUnits, 10000000);
  assert.equal(s.realizedBalanceCents, 101);
});
test('failed session and reward updates preserve existing records and show errors', () => {
  const b = browser();
  b.submit('session-form', session());
  b.submit('reward-form', reward());
  const before = b.data();
  b.submit('session-form', { ...session('trip-2'), minutes: '' });
  assert.deepEqual(b.data(), before);
  assert.equal(b.node('message').dataset.error, 'true');
  b.submit('reward-form', reward({ proceedsUsd: '2' }));
  assert.deepEqual(b.data(), before);
  assert.equal(b.node('message').dataset.error, 'true');
  assert.equal(b.errors.length, 2);
});
test('save, reload and delete are explicit and independent of tab clearing', () => {
  const saved = new Map();
  const b = browser(saved);
  b.submit('session-form', session());
  b.node('save').dispatch('click');
  assert.equal(saved.size, 1);
  const fresh = browser(saved);
  assert.equal(fresh.data().sessions.length, 0);
  fresh.node('load').dispatch('click');
  assert.equal(fresh.data().sessions.length, 1);
  fresh.node('clear').dispatch('click');
  assert.equal(fresh.data().sessions.length, 0);
  assert.equal(saved.size, 1);
  fresh.node('load').dispatch('click');
  fresh.node('forget').dispatch('click');
  assert.equal(saved.size, 0);
  assert.equal(fresh.data().sessions.length, 1);
});
test('cancelled save, clear and delete leave records untouched', () => {
  const b = browser();
  b.submit('session-form', session());
  b.node('save').dispatch('click');
  b.state.confirm = false;
  const before = b.data();
  for (const id of ['save', 'clear', 'forget']) b.node(id).dispatch('click');
  assert.deepEqual(b.data(), before);
  assert.equal(b.saved.size, 1);
});
test('missing, corrupted and unavailable browser storage fail visibly', () => {
  const b = browser();
  b.node('load').dispatch('click');
  assert.match(b.node('message').textContent, /No saved/);
  b.saved.set('vessell.hivemapper.ledger.v1', '{');
  b.node('load').dispatch('click');
  assert.equal(b.node('message').dataset.error, 'true');
  b.state.storageError = true;
  b.node('save').dispatch('click');
  assert.match(b.node('message').textContent, /Storage is unavailable/);
  assert.equal(b.errors.length, 3);
});
test('validated import replaces records only after confirmation', async () => {
  const b = browser();
  b.submit('session-form', session());
  const raw = JSON.stringify(b.data());
  b.node('clear').dispatch('click');
  b.node('import').files = [{ size: raw.length, text: async () => raw }];
  b.state.confirm = false;
  await b.node('import').dispatch('change');
  assert.equal(b.data().sessions.length, 0);
  b.state.confirm = true;
  await b.node('import').dispatch('change');
  assert.equal(b.data().sessions.length, 1);
  assert.equal(b.node('import').value, '');
});
test('invalid and oversize imports preserve existing state', async () => {
  const b = browser();
  b.submit('session-form', session());
  const before = b.data();
  b.node('import').files = [{ size: 1, text: async () => '{' }];
  await b.node('import').dispatch('change');
  assert.deepEqual(b.data(), before);
  assert.equal(b.node('message').dataset.error, 'true');
  b.node('import').files = [{ size: L.MAX_FILE_BYTES + 1, text: async () => '{}' }];
  await b.node('import').dispatch('change');
  assert.match(b.node('message').textContent, /exceeds 2 MiB/);
  assert.deepEqual(b.data(), before);
});
test('export contains validated records and requests a JSON download', async () => {
  const b = browser();
  b.submit('session-form', session());
  b.node('export').dispatch('click');
  const link = b.created.find((node) => node.tag === 'a');
  assert.equal(link.download, 'hivemapper-ledger.json');
  assert.equal(link.clicked, true);
  assert.equal(b.saved.size, 0);
  assert.deepEqual(L.parseLedger(await b.state.exportedBlob.text()), b.data());
});
test('page explicitly blocks network requests and contains no inline scripts', () => {
  const html = fs.readFileSync(path.join(__dirname, '../index.html'), 'utf8');
  assert.match(html, /connect-src 'none'/);
  assert.match(html, /form-action 'none'/);
  assert.equal((html.match(/<script /g) || []).length, 2);
  assert.doesNotMatch(source, /innerHTML|fetch\(|XMLHttpRequest|WebSocket/);
});
