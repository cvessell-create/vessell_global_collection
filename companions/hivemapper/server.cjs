/* Copyright 2026 Christopher R. Vessell. Licensed under Apache-2.0. */
'use strict';
const http = require('node:http');
const { readFile } = require('node:fs/promises');
const path = require('node:path');
const { randomBytes, timingSafeEqual } = require('node:crypto');

const STATIC_FILES = new Map([
  ['/', ['index.html', 'text/html']],
  ['/index.html', ['index.html', 'text/html']],
  ['/account.html', ['account.html', 'text/html']],
  ['/style.css', ['style.css', 'text/css']],
  ['/logic.js', ['logic.js', 'text/javascript']],
  ['/app.js', ['app.js', 'text/javascript']],
  ['/account.js', ['account.js', 'text/javascript']],
]);
function readStaticFile(name) {
  switch (name) {
    case 'index.html': return readFile(path.join(__dirname, 'index.html'), 'utf8');
    case 'account.html': return readFile(path.join(__dirname, 'account.html'), 'utf8');
    case 'style.css': return readFile(path.join(__dirname, 'style.css'), 'utf8');
    case 'logic.js': return readFile(path.join(__dirname, 'logic.js'), 'utf8');
    case 'app.js': return readFile(path.join(__dirname, 'app.js'), 'utf8');
    case 'account.js': return readFile(path.join(__dirname, 'account.js'), 'utf8');
    default: throw new Error('Unsupported static asset.');
  }
}
const MAX_RESPONSE_BYTES = 2 * 1024 * 1024;
const CSP = "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'";

function validPeriod(value) {
  return /^\d{4}-\d{2}-\d{2}$/.test(value) &&
    Number.isFinite(Date.parse(value)) &&
    new Date(value).toISOString().slice(0, 10) === value;
}

async function limitedJson(response) {
  if (!response.headers.get('content-type')?.toLowerCase().includes('application/json')) {
    throw new Error('Upstream returned a non-JSON response.');
  }
  if (!response.body) throw new Error('Upstream response body is missing.');
  const reader = response.body.getReader();
  const chunks = [];
  let size = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > MAX_RESPONSE_BYTES) throw new Error('Upstream response exceeds 2 MiB.');
      chunks.push(Buffer.from(value));
    }
    return JSON.parse(Buffer.concat(chunks).toString('utf8'));
  } finally {
    await reader.cancel();
    reader.releaseLock();
  }
}

function createCompanionServer({
  authorization = '', allowAccountReads = false, transport = fetch,
} = {}) {
  if (typeof authorization !== 'string' || authorization.length > 2048 ||
      (authorization && !/^[\x20-\x7e]+$/.test(authorization))) {
    throw new Error('Fleet authorization must be a printable ASCII header of at most 2048 characters.');
  }
  const token = randomBytes(32).toString('hex');
  const server = http.createServer(async (req, res) => {
    res.setHeader('Cache-Control', 'no-store');
    res.setHeader('X-Content-Type-Options', 'nosniff');
    res.setHeader('Referrer-Policy', 'no-referrer');
    res.setHeader('Content-Security-Policy', CSP);
    const json = (status, value) => {
      res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify(value));
    };
    const address = server.address();
    const expectedHost = address && typeof address === 'object' ? `127.0.0.1:${address.port}` : '';
    if (req.headers.host !== expectedHost ||
        (req.headers.origin && req.headers.origin !== `http://${expectedHost}`) ||
        req.headers['sec-fetch-site'] === 'cross-site') {
      json(403, { error: 'Only same-origin loopback requests are allowed.' });
      return;
    }
    if (req.method !== 'GET') {
      res.setHeader('Allow', 'GET');
      json(405, { error: 'Only explicit GET reads are supported.' });
      return;
    }
    try {
      const url = new URL(req.url, `http://${expectedHost}`);
      const file = STATIC_FILES.get(url.pathname);
      if (file && !url.search) {
        let content = await readStaticFile(file[0]);
        if (file[0] === 'account.html') content = content.replace('COMPANION_SESSION_TOKEN', token);
        res.writeHead(200, { 'Content-Type': `${file[1]}; charset=utf-8` });
        res.end(content);
        return;
      }
      if (!['/api/access', '/api/devices', '/api/rewards'].includes(url.pathname)) {
        json(404, { error: 'No such companion route.' });
        return;
      }
      const supplied = req.headers['x-companion-token'];
      if (typeof supplied !== 'string' || !/^[a-f0-9]{64}$/.test(supplied) ||
          !timingSafeEqual(Buffer.from(supplied), Buffer.from(token))) {
        json(403, { error: 'Open the local account page to authorize this tab.' });
        return;
      }
      const keys = [...url.searchParams.keys()];
      if (url.pathname !== '/api/rewards' && keys.length) {
        json(400, { error: 'This route does not accept query parameters.' });
        return;
      }
      if (url.pathname === '/api/access') {
        json(200, { state: allowAccountReads && authorization ? 'READY_FOR_EXPLICIT_READ' : 'DISABLED',
          credentialConfigured: Boolean(authorization), accountReadsAuthorized: allowAccountReads,
          hdcEligibility: 'NOT_VERIFIED', walletAccess: 'NOT_IMPLEMENTED' });
        return;
      }
      const period = url.searchParams.get('rewardPeriod');
      if (url.pathname === '/api/rewards' &&
          (keys.length !== 1 || keys[0] !== 'rewardPeriod' || !validPeriod(period || ''))) {
        json(400, { error: 'Supply exactly one real YYYY-MM-DD rewardPeriod.' });
        return;
      }
      if (!allowAccountReads || !authorization) {
        json(409, { error: 'Authenticated reads are disabled. Account eligibility, key permissions and owner authorization remain required.' });
        return;
      }
      const upstream = url.pathname === '/api/devices' ? 'devices'
        : `hivemapperRewards?rewardPeriod=${encodeURIComponent(period)}`;
      const response = await transport(`https://api.trybeekeeper.ai/v1/${upstream}`, {
        method: 'GET', headers: { Authorization: authorization, Accept: 'application/json' },
        redirect: 'error', signal: AbortSignal.timeout(10000),
      });
      if (!response.ok) {
        if (response.body) await response.body.cancel();
        json(502, { error: `Fleet API rejected the request (HTTP ${response.status}). No records were imported.` });
        return;
      }
      const payload = await limitedJson(response);
      const field = url.pathname === '/api/devices' ? 'devices' : 'devicesWithRewards';
      if (!payload || typeof payload !== 'object' || !Array.isArray(payload[field])) {
        throw new Error('Fleet API response does not match the inspected upstream contract.');
      }
      json(200, { state: 'API_REPORTED', kind: field, recordCount: payload[field].length,
        rewardPeriod: period, hdcEligibility: 'NOT_VERIFIED',
        note: 'Counts only. Device identities, locations, reward amounts and wallet data are not exposed or imported.' });
    } catch (error) {
      // Upstream errors can embed request headers; never log exception text.
      console.error('Hivemapper companion request failed; request and credential details omitted.');
      json(502, { error: 'Request failed: network, timeout, response-size or format failure. No records were imported.' });
    }
  });
  server.requestTimeout = 15000;
  server.headersTimeout = 10000;
  return server;
}

if (require.main === module) {
  const port = Number(process.env.HIVEMAPPER_PORT || '8787');
  if (!Number.isInteger(port) || port < 1024 || port > 65535) {
    throw new Error('HIVEMAPPER_PORT must be an integer from 1024 to 65535.');
  }
  const server = createCompanionServer({
    authorization: process.env.BEE_FLEET_AUTHORIZATION || '',
    allowAccountReads: process.env.HIVEMAPPER_ALLOW_ACCOUNT_READS === '1',
  });
  server.on('error', (error) => {
    console.error(`Companion server could not start (${error.code || 'unknown error'}).`);
    process.exitCode = 1;
  });
  server.listen(port, '127.0.0.1', () => {
    console.log(`Local companion: http://127.0.0.1:${port}/account.html`);
    console.log('Account reads require separate authorization and credentials. No automatic upstream requests.');
  });
}

module.exports = { createCompanionServer, limitedJson, MAX_RESPONSE_BYTES };
