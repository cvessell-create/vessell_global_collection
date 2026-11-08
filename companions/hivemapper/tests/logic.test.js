/* Copyright 2026 Christopher R. Vessell. Licensed under Apache-2.0. */
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const L = require('../logic.js');

function fixture() {
  return { version: 1, currency: 'USD', sessions: [
    { id: 'trip-1', date: '2026-11-02', minutes: 60, miles: '20.25',
      fuelUsd: '3.10', dataUsd: '0.20', wearUsd: '1.00', otherUsd: '0.00',
      source: 'Synthetic test fixture' },
  ], rewards: [
    { id: 'reward-1', sessionId: 'trip-1', status: 'pending', honey: '10.123456',
      reference: 'synthetic-statement', proceedsUsd: null },
  ] };
}

test('empty ledger has zero totals and roundtrips', () => {
  const ledger = L.parseLedger(JSON.stringify(L.emptyLedger()));
  assert.equal(L.summarize(ledger).realizedBalanceCents, 0);
  assert.equal(L.summarize(ledger).sessions, 0);
});
test('pending tokens never count as received or dollars', () => {
  const s = L.summarize(fixture());
  assert.equal(s.pendingHoneyUnits, 10123456);
  assert.equal(s.receivedHoneyUnits, 0);
  assert.equal(s.proceedsCents, 0);
  assert.equal(s.costsCents, 430);
  assert.equal(s.realizedBalanceCents, -430);
  assert.equal(s.minutes, 60);
  assert.equal(s.milesHundredths, 2025);
});
test('received but unsold tokens have no invented value', () => {
  const value = fixture();
  value.rewards[0].status = 'received';
  const s = L.summarize(value);
  assert.equal(s.receiptsWithoutProceeds, 1);
  assert.equal(s.proceedsCents, 0);
});
test('realized proceeds use exact cents', () => {
  const value = fixture();
  Object.assign(value.rewards[0], { status: 'received', proceedsUsd: '5.31' });
  const s = L.summarize(value);
  assert.equal(s.proceedsCents, 531);
  assert.equal(s.realizedBalanceCents, 101);
  assert.equal(s.receiptsWithoutProceeds, 0);
});
test('zero realized proceeds is distinct from not recorded', () => {
  const value = fixture();
  Object.assign(value.rewards[0], { status: 'received', proceedsUsd: '0.00' });
  assert.equal(L.summarize(value).receiptsWithoutProceeds, 0);
});
test('pending reward rejects realized proceeds', () => {
  const value = fixture();
  value.rewards[0].proceedsUsd = '5';
  assert.throws(() => L.validateLedger(value), /Pending rewards/);
});
test('duplicate IDs and source references cannot double count', () => {
  for (const name of ['sessions', 'rewards']) {
    const value = fixture();
    value[name].push({ ...value[name][0] });
    assert.throws(() => L.validateLedger(value), /Duplicate/);
  }
  const value = fixture();
  value.rewards.push({ ...value.rewards[0], id: 'reward-2' });
  assert.throws(() => L.validateLedger(value), /Duplicate reward reference/);
});
test('orphan rewards are rejected', () => {
  const value = fixture();
  value.rewards[0].sessionId = 'absent';
  assert.throws(() => L.validateLedger(value), /unknown session/);
});
test('numeric input rejects signs, nonfinite values, exponents and excessive precision', () => {
  for (const invalid of ['-1', 'NaN', 'Infinity', '1e3', '', '1.001', 1, '1000001', '0'.repeat(25)]) {
    const value = fixture();
    value.sessions[0].fuelUsd = invalid;
    assert.throws(() => L.validateLedger(value), /decimal|maximum/);
  }
});
test('HONEY allows six decimals but not seven', () => {
  const value = fixture();
  value.rewards[0].honey = '0.000001';
  assert.equal(L.summarize(value).pendingHoneyUnits, 1);
  value.rewards[0].honey = '0.0000001';
  assert.throws(() => L.validateLedger(value), /decimal/);
});
test('dates, durations, status and field shapes are strict', () => {
  for (const date of ['2026-02-30', '2026-13-01', '11/02/2026']) {
    const value = fixture();
    value.sessions[0].date = date;
    assert.throws(() => L.validateLedger(value), /real YYYY/);
  }
  for (const minutes of [-1, 1441, 1.5, '60', null]) {
    const value = fixture();
    value.sessions[0].minutes = minutes;
    assert.throws(() => L.validateLedger(value), /minutes/);
  }
  const value = fixture();
  value.rewards[0].status = 'verified';
  assert.throws(() => L.validateLedger(value), /status/);
  value.rewards[0].status = 'pending';
  value.walletSecret = 'not-allowed';
  assert.throws(() => L.validateLedger(value), /unsupported fields/);
});
test('oversize files, record limits and malformed JSON fail explicitly', () => {
  assert.throws(() => L.parseLedger(' '.repeat(L.MAX_FILE_BYTES + 1)), /2 MiB/);
  assert.throws(() => L.parseLedger('{'), SyntaxError);
  const value = fixture();
  value.sessions = Array(1001).fill(value.sessions[0]);
  assert.throws(() => L.validateLedger(value), /at most 1000/);
});
test('text remains data and normalization does not mutate input', () => {
  const value = fixture();
  value.sessions[0].source = '<img src=x onerror=alert(1)>';
  value.sessions[0].id = ' trip-1 ';
  const result = L.validateLedger(value);
  assert.equal(result.sessions[0].source, value.sessions[0].source);
  assert.equal(result.sessions[0].id, 'trip-1');
  assert.equal(value.sessions[0].id, ' trip-1 ');
  value.sessions[0].source = 'hidden\nfield';
  assert.throws(() => L.validateLedger(value), /control characters/);
});
test('maximum aggregate token amount remains a safe integer', () => {
  const value = fixture();
  value.rewards = Array.from({ length: 1000 }, (_, i) => ({
    ...value.rewards[0], id: `r-${i}`, reference: `ref-${i}`, honey: '1000000',
  }));
  const total = L.summarize(value).pendingHoneyUnits;
  assert.equal(total, 1000000000000000);
  assert.equal(Number.isSafeInteger(total), true);
});
test('an oversized serialized ledger cannot be saved or exported', () => {
  const value = fixture();
  const wide = '\ud800'.repeat(80);
  value.sessions = Array.from({ length: 1000 }, (_, i) => ({
    ...value.sessions[0], id: `${wide.slice(0, 70)}${i}`, source: wide.repeat(2),
  }));
  value.rewards = Array.from({ length: 1000 }, (_, i) => ({
    ...value.rewards[0], id: `${wide.slice(0, 70)}${i}`,
    sessionId: value.sessions[i].id, reference: `${wide.repeat(2).slice(0, 150)}${i}`,
  }));
  assert.throws(() => L.validateLedger(value), /2 MiB/);
});
test('maximum-width well-formed records roundtrip below the file limit', () => {
  const amount = '0'.repeat(23) + '1';
  const ids = Array.from({ length: 1000 }, (_, i) =>
    '\u4e00'.repeat(76) + String(i).padStart(4, '0'));
  const value = { version: 1, currency: 'USD',
    sessions: ids.map((id) => ({
      id, date: '2026-11-02', minutes: 1440, miles: amount, fuelUsd: amount,
      dataUsd: amount, wearUsd: amount, otherUsd: amount, source: '\u4e00'.repeat(160),
    })),
    rewards: ids.map((id, i) => ({
      id, sessionId: id, status: 'received', honey: amount, proceedsUsd: amount,
      reference: '\u4e00'.repeat(156) + String(i).padStart(4, '0'),
    })),
  };
  const raw = JSON.stringify(L.validateLedger(value));
  assert.ok(new TextEncoder().encode(raw).length <= L.MAX_FILE_BYTES);
  assert.deepEqual(L.parseLedger(raw), value);
});
