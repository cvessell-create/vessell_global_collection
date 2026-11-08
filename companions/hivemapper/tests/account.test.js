/* Copyright 2026 Christopher R. Vessell. Licensed under Apache-2.0. */
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, '../account.js'), 'utf8');

function browser(options = {}) {
  const nodes = new Map();
  const calls = [];
  const node = (id) => {
    if (!nodes.has(id)) nodes.set(id, {
      textContent: '', value: '', listeners: {},
      addEventListener(type, action) { this.listeners[type] = action; },
    });
    return nodes.get(id);
  };
  const context = vm.createContext({
    document: { getElementById: node, querySelector: () => ({ content: 'synthetic-tab-token' }) },
    window: { location: { protocol: 'http:', hostname: '127.0.0.1' },
      confirm: () => options.confirm !== false, ...options.window },
    fetch: async (...args) => {
      calls.push(args);
      return options.response || Response.json({ state: 'DISABLED' });
    },
    AbortSignal, Error, console: { error() {} },
  });
  vm.runInContext(source, context);
  const query = (route) => vm.runInContext(`queryAccount(${JSON.stringify(route)})`, context);
  return { node, calls, query };
}

test('account page performs no automatic requests', () => {
  const b = browser();
  assert.equal(b.calls.length, 0);
});
test('explicit local check uses only the tab token and safe text rendering', async () => {
  const b = browser({ response: Response.json({ state: '<img onerror=alert(1)>' }) });
  await b.query('/api/access');
  assert.equal(b.calls[0][0], '/api/access');
  assert.equal(b.calls[0][1].headers['X-Companion-Token'], 'synthetic-tab-token');
  assert.match(b.node('account-result').textContent, /<img onerror=alert\(1\)>/);
  assert.doesNotMatch(source, /innerHTML|BEE_FLEET_AUTHORIZATION/);
});
test('direct file opening does not make API requests', async () => {
  const b = browser({ window: { location: { protocol: 'file:', hostname: '' } } });
  await b.query('/api/access');
  assert.equal(b.calls.length, 0);
  assert.match(b.node('account-message').textContent, /Run the local adapter/);
});
test('disabled live reads and malformed responses are visible errors', async () => {
  for (const response of [
    Response.json({ error: 'Authenticated reads are disabled.' }, { status: 409 }),
    new Response('{', { headers: { 'Content-Type': 'application/json' } }),
  ]) {
    const b = browser({ response });
    await b.query('/api/devices');
    assert.equal(b.node('account-result').textContent, '');
    assert.doesNotMatch(b.node('account-message').textContent, /Check completed/);
  }
});
test('declining fleet query confirmation never sends a request', () => {
  const b = browser({ confirm: false });
  b.node('devices').listeners.click();
  b.node('account-rewards').listeners.submit({ preventDefault() {} });
  assert.equal(b.calls.length, 0);
});
