/* Copyright 2026 Christopher R. Vessell. Licensed under Apache-2.0. */
(function (root, factory) {
  'use strict';
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.HivemapperLogic = api;
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';
  const MAX_RECORDS = 1000;
  const MAX_FILE_BYTES = 2 * 1024 * 1024;
  const MAX_HONEY = 1000000;
  const SESSION_KEYS = ['id', 'date', 'minutes', 'miles', 'fuelUsd', 'dataUsd', 'wearUsd', 'otherUsd', 'source'];
  const REWARD_KEYS = ['id', 'sessionId', 'status', 'honey', 'reference', 'proceedsUsd'];

  function emptyLedger() {
    return { version: 1, currency: 'USD', sessions: [], rewards: [] };
  }

  function object(value, keys, name) {
    if (!value || typeof value !== 'object' || Array.isArray(value)) {
      throw new Error(`${name} must be an object.`);
    }
    const actual = Object.keys(value);
    if (actual.length !== keys.length || actual.some((key) => !keys.includes(key))) {
      throw new Error(`${name} has missing or unsupported fields.`);
    }
  }

  function text(value, name, max = 160) {
    if (typeof value !== 'string' || !value.trim() || value.length > max ||
        /[\u0000-\u001f\u007f]/.test(value)) {
      throw new Error(`${name} must be nonempty text, at most ${max} characters, without control characters.`);
    }
    return value.trim();
  }

  function decimal(value, name, places, max) {
    if (typeof value !== 'string' || value.length > 24 ||
        !new RegExp(`^\\d+(?:\\.\\d{1,${places}})?$`).test(value)) {
      throw new Error(`${name} must be a nonnegative decimal with at most ${places} decimal places.`);
    }
    const scale = 10 ** places;
    const [whole, fraction = ''] = value.split('.');
    const units = Number(whole) * scale + Number(fraction.padEnd(places, '0'));
    if (!Number.isSafeInteger(units) || units > max * scale) {
      throw new Error(`${name} exceeds the supported maximum of ${max}.`);
    }
    return units;
  }

  function validateLedger(value) {
    object(value, ['version', 'currency', 'sessions', 'rewards'], 'Ledger');
    if (value.version !== 1 || value.currency !== 'USD') {
      throw new Error('Only ledger version 1 with USD costs is supported.');
    }
    for (const name of ['sessions', 'rewards']) {
      if (!Array.isArray(value[name]) || value[name].length > MAX_RECORDS) {
        throw new Error(`${name} must be an array of at most ${MAX_RECORDS} records.`);
      }
    }
    const sessionIds = new Set();
    const sessions = value.sessions.map((row) => {
      object(row, SESSION_KEYS, 'Session');
      const id = text(row.id, 'Session ID', 80);
      if (sessionIds.has(id)) throw new Error('Duplicate session ID.');
      sessionIds.add(id);
      if (typeof row.date !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(row.date) ||
          !Number.isFinite(Date.parse(row.date)) ||
          new Date(row.date).toISOString().slice(0, 10) !== row.date) {
        throw new Error('Session date must be a real YYYY-MM-DD date.');
      }
      if (!Number.isInteger(row.minutes) || row.minutes < 0 || row.minutes > 1440) {
        throw new Error('Session minutes must be an integer from 0 to 1440.');
      }
      decimal(row.miles, 'Miles', 2, 10000);
      for (const key of ['fuelUsd', 'dataUsd', 'wearUsd', 'otherUsd']) {
        decimal(row[key], key, 2, 1000000);
      }
      return { id, date: row.date, minutes: row.minutes, miles: row.miles,
        fuelUsd: row.fuelUsd, dataUsd: row.dataUsd, wearUsd: row.wearUsd,
        otherUsd: row.otherUsd, source: text(row.source, 'Session source') };
    });
    const rewardIds = new Set();
    const references = new Set();
    const rewards = value.rewards.map((row) => {
      object(row, REWARD_KEYS, 'Reward');
      const id = text(row.id, 'Reward ID', 80);
      if (rewardIds.has(id)) throw new Error('Duplicate reward ID.');
      rewardIds.add(id);
      const sessionId = text(row.sessionId, 'Reward session ID', 80);
      if (!sessionIds.has(sessionId)) throw new Error('Reward refers to an unknown session.');
      if (!['pending', 'received'].includes(row.status)) {
        throw new Error('Reward status must be pending or received.');
      }
      decimal(row.honey, 'HONEY', 6, MAX_HONEY);
      const reference = text(row.reference, 'Reward reference');
      if (references.has(reference)) throw new Error('Duplicate reward reference: record each receipt only once.');
      references.add(reference);
      if (row.proceedsUsd !== null) {
        decimal(row.proceedsUsd, 'Realized proceeds', 2, 1000000);
        if (row.status !== 'received') throw new Error('Pending rewards cannot have realized proceeds.');
      }
      return { id, sessionId, status: row.status, honey: row.honey,
        reference, proceedsUsd: row.proceedsUsd };
    });
    const ledger = { version: 1, currency: 'USD', sessions, rewards };
    if (new TextEncoder().encode(JSON.stringify(ledger)).length > MAX_FILE_BYTES) {
      throw new Error('Ledger exceeds 2 MiB; reduce the number or length of records.');
    }
    return ledger;
  }

  function parseLedger(raw) {
    if (typeof raw !== 'string' || new TextEncoder().encode(raw).length > MAX_FILE_BYTES) {
      throw new Error('Ledger must be JSON text no larger than 2 MiB.');
    }
    return validateLedger(JSON.parse(raw));
  }

  function summarize(value) {
    const ledger = validateLedger(value);
    const result = { sessions: ledger.sessions.length, minutes: 0, milesHundredths: 0,
      costsCents: 0, proceedsCents: 0, pendingHoneyUnits: 0, receivedHoneyUnits: 0,
      receiptsWithoutProceeds: 0 };
    for (const row of ledger.sessions) {
      result.minutes += row.minutes;
      result.milesHundredths += decimal(row.miles, 'Miles', 2, 10000);
      for (const key of ['fuelUsd', 'dataUsd', 'wearUsd', 'otherUsd']) {
        result.costsCents += decimal(row[key], key, 2, 1000000);
      }
    }
    for (const row of ledger.rewards) {
      const key = row.status === 'received' ? 'receivedHoneyUnits' : 'pendingHoneyUnits';
      result[key] += decimal(row.honey, 'HONEY', 6, MAX_HONEY);
      if (row.proceedsUsd !== null) {
        result.proceedsCents += decimal(row.proceedsUsd, 'Proceeds', 2, 1000000);
      } else if (row.status === 'received') result.receiptsWithoutProceeds += 1;
    }
    return { ...result, realizedBalanceCents: result.proceedsCents - result.costsCents };
  }

  return { emptyLedger, validateLedger, parseLedger, summarize, MAX_FILE_BYTES };
});
