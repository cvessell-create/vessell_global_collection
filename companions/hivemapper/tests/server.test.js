/* Copyright 2026 Christopher R. Vessell. Licensed under Apache-2.0. */
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { once } = require('node:events');
const http = require('node:http');
const { createCompanionServer, MAX_RESPONSE_BYTES } = require('../server.cjs');

async function fixture(t, options = {}) {
  const requests = [];
  const server = createCompanionServer({
    transport: async (...args) => {
      requests.push(args);
      return Response.json({ devices: [], devicesWithRewards: [] });
    }, ...options,
  });
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  t.after(() => new Promise((resolve, reject) => {
    server.closeAllConnections();
    server.close((error) => error ? reject(error) : resolve());
  }));
  const base = `http://127.0.0.1:${server.address().port}`;
  const page = await fetch(`${base}/account.html`);
  const text = await page.text();
  const token = text.match(/name="companion-token" content="([a-f0-9]{64})"/)[1];
  const read = (route, options = {}) => fetch(`${base}${route}`, {
    ...options, headers: { 'X-Companion-Token': token, ...options.headers },
  });
  return { base, read, requests, page };
}

test('local page serves a fresh tab capability, never fleet credentials', async (t) => {
  const f = await fixture(t, { authorization: 'Synthetic test credential' });
  assert.equal(f.page.headers.get('cache-control'), 'no-store');
  assert.match(f.page.headers.get('content-security-policy'), /frame-ancestors 'none'/);
  const page = await (await fetch(`${f.base}/account.html`)).text();
  assert.doesNotMatch(page, /Synthetic test credential/);
  assert.equal(f.requests.length, 0);
});
test('default access state is disabled with no automatic external reads', async (t) => {
  const f = await fixture(t);
  const result = await (await f.read('/api/access')).json();
  assert.equal(result.state, 'DISABLED');
  assert.equal(result.credentialConfigured, false);
  assert.equal(result.hdcEligibility, 'NOT_VERIFIED');
  assert.equal(f.requests.length, 0);
});
test('credentials and owner authorization are separately required', async (t) => {
  for (const options of [{}, { authorization: 'Synthetic' }, { allowAccountReads: true }]) {
    const f = await fixture(t, options);
    const response = await f.read('/api/devices');
    assert.equal(response.status, 409);
    assert.match((await response.json()).error, /disabled/);
    assert.equal(f.requests.length, 0);
  }
});
test('foreign origins, host rebinding, missing tokens and writes are rejected', async (t) => {
  const f = await fixture(t);
  for (const headers of [
    { Origin: 'https://unrelated.example' },
    { 'Sec-Fetch-Site': 'cross-site' }, { 'X-Companion-Token': 'wrong' },
  ]) assert.equal((await f.read('/api/access', { headers })).status, 403, JSON.stringify(headers));
  const reboundStatus = await new Promise((resolve, reject) => {
    const request = http.get(`${f.base}/api/access`, { headers: { Host: 'unrelated.example' } },
      (response) => { response.resume(); resolve(response.statusCode); });
    request.on('error', reject);
  });
  assert.equal(reboundStatus, 403);
  assert.equal((await fetch(`${f.base}/api/access`)).status, 403);
  assert.equal((await f.read('/api/devices', { method: 'POST' })).status, 405);
  assert.equal(f.requests.length, 0);
});
test('static allowlist never serves source, tests or traversal paths', async (t) => {
  const f = await fixture(t);
  for (const route of ['/server.cjs', '/tests/server.test.js', '/README.md',
    '/%2e%2e%2fserver.cjs', '/api/location', '/api/devices?target=https://evil.example']) {
    const response = await f.read(route);
    assert.ok([400, 404].includes(response.status));
  }
});
test('strict reward period validation prevents query injection', async (t) => {
  const f = await fixture(t, { authorization: 'Synthetic', allowAccountReads: true });
  for (const query of ['', '?rewardPeriod=2026-02-30',
    '?rewardPeriod=2026-11-02&rewardPeriod=2026-11-09',
    '?rewardPeriod=2026-11-02&extra=1', '?rewardPeriod=https://evil.example']) {
    assert.equal((await f.read(`/api/rewards${query}`)).status, 400);
  }
  assert.equal(f.requests.length, 0);
});
test('authorized explicit queries use fixed endpoints and expose counts only', async (t) => {
  const requests = [];
  const f = await fixture(t, {
    authorization: 'Synthetic authorization header', allowAccountReads: true,
    transport: async (...args) => {
      requests.push(args);
      return Response.json({
        devices: [{ id: 'private-id', lat: 1, lon: 2 }],
        devicesWithRewards: [{ device: { id: 'private-id' }, honey: 100 }],
      });
    },
  });
  const devices = await (await f.read('/api/devices')).json();
  const rewards = await (await f.read('/api/rewards?rewardPeriod=2026-11-02')).json();
  assert.equal(devices.recordCount, 1);
  assert.equal(rewards.recordCount, 1);
  assert.doesNotMatch(JSON.stringify(devices), /private-id|"lat"|"lon"/);
  assert.equal(rewards.hdcEligibility, 'NOT_VERIFIED');
  assert.equal(requests[0][0], 'https://api.trybeekeeper.ai/v1/devices');
  assert.equal(requests[1][0], 'https://api.trybeekeeper.ai/v1/hivemapperRewards?rewardPeriod=2026-11-02');
  assert.equal(requests[0][1].headers.Authorization, 'Synthetic authorization header');
  assert.equal(requests[0][1].redirect, 'error');
});
test('upstream rejection is an error, not empty successful history', async (t) => {
  const f = await fixture(t, {
    authorization: 'Synthetic', allowAccountReads: true,
    transport: async () => new Response('private upstream detail', { status: 403 }),
  });
  const response = await f.read('/api/devices');
  assert.equal(response.status, 502);
  const result = await response.json();
  assert.match(result.error, /HTTP 403/);
  assert.doesNotMatch(JSON.stringify(result), /private upstream detail/);
});
test('malformed, missing-contract, non-JSON, oversize and network failures stay errors', async (t) => {
  const transports = [
    async () => new Response('{', { headers: { 'content-type': 'application/json' } }),
    async () => Response.json({ unexpected: [] }),
    async () => new Response('login page'),
    async () => new Response(' '.repeat(MAX_RESPONSE_BYTES + 1), { headers: { 'content-type': 'application/json' } }),
    async () => { throw new Error('private credential information'); },
  ];
  for (const transport of transports) {
    const f = await fixture(t, { authorization: 'Synthetic', allowAccountReads: true, transport });
    const response = await f.read('/api/devices');
    assert.equal(response.status, 502);
    assert.doesNotMatch(JSON.stringify(await response.json()), /private credential information/);
  }
});
test('unsafe authorization headers cannot be configured', () => {
  for (const authorization of ['bad\r\nheader', 'x'.repeat(2049), 1]) {
    assert.throws(() => createCompanionServer({ authorization }), /printable ASCII/);
  }
});
