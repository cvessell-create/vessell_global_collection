/* Copyright 2026 Christopher R. Vessell. Licensed under Apache-2.0. */
'use strict';
const L = window.HivemapperLogic;
const STORAGE_KEY = 'vessell.hivemapper.ledger.v1';
let ledger = L.emptyLedger();
const element = (id) => document.getElementById(id);

function message(text, error = false) {
  element('message').textContent = text;
  element('message').dataset.error = String(error);
}

function handle(action) {
  try {
    action();
  } catch (error) {
    console.error('Hivemapper companion operation failed:', error);
    message(error instanceof Error ? error.message : String(error), true);
  }
}

function table(id, records, columns) {
  const rows = records.map((record) => {
    const row = document.createElement('tr');
    for (const key of columns) {
      const cell = document.createElement('td');
      cell.textContent = record[key] === null ? 'Not recorded' : String(record[key]);
      row.append(cell);
    }
    return row;
  });
  element(id).replaceChildren(...rows);
}

function render() {
  const s = L.summarize(ledger);
  const usd = (cents) => new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(cents / 100);
  const entries = [
    ['Sessions', s.sessions], ['Time (hours)', (s.minutes / 60).toFixed(2)],
    ['Miles', (s.milesHundredths / 100).toFixed(2)], ['Recorded costs', usd(s.costsCents)],
    ['Pending HONEY', (s.pendingHoneyUnits / 1000000).toFixed(6)],
    ['Received HONEY', (s.receivedHoneyUnits / 1000000).toFixed(6)],
    ['Recorded realized proceeds', usd(s.proceedsCents)],
    ['Realized proceeds minus costs', usd(s.realizedBalanceCents)],
    ['Received receipts without sale proceeds', s.receiptsWithoutProceeds],
  ];
  element('summary').replaceChildren(...entries.flatMap(([label, value]) => {
    const dt = document.createElement('dt');
    const dd = document.createElement('dd');
    dt.textContent = label;
    dd.textContent = String(value);
    return [dt, dd];
  }));
  table('sessions', ledger.sessions, ['id', 'date', 'minutes', 'miles', 'source']);
  table('rewards', ledger.rewards, ['id', 'sessionId', 'status', 'honey', 'reference', 'proceedsUsd']);
  element('session-select').replaceChildren(...ledger.sessions.map((session) => {
    const option = document.createElement('option');
    option.value = session.id;
    option.textContent = `${session.id} (${session.date})`;
    return option;
  }));
}

function formValues(form) {
  return Object.fromEntries(new FormData(form).entries());
}

element('session-form').addEventListener('submit', (event) => {
  event.preventDefault();
  handle(() => {
    const form = event.currentTarget;
    const values = formValues(form);
    // Validate the text before conversion so an empty string cannot become zero.
    if (!/^\d+$/.test(values.minutes)) throw new Error('Minutes must be a whole number.');
    ledger = L.validateLedger({ ...ledger, sessions: [...ledger.sessions,
      { ...values, minutes: Number(values.minutes) }] });
    form.reset();
    render();
    message('Session added to this tab. Export or save to retain it.');
  });
});

element('reward-form').addEventListener('submit', (event) => {
  event.preventDefault();
  handle(() => {
    const form = event.currentTarget;
    const values = formValues(form);
    const row = { ...values, id: values.id.trim(), proceedsUsd: values.proceedsUsd === '' ? null : values.proceedsUsd };
    const previous = ledger.rewards.find((reward) => reward.id === row.id);
    if (previous && !window.confirm('Replace this reward record? This edits your local account, not the network.')) return;
    const rewards = previous ? ledger.rewards.map((reward) => reward.id === row.id ? row : reward)
      : [...ledger.rewards, row];
    ledger = L.validateLedger({ ...ledger, rewards });
    form.reset();
    render();
    message('Reward recorded in this tab. No wallet verification or transaction occurred.');
  });
});

element('export').addEventListener('click', () => handle(() => {
  const blob = new Blob([JSON.stringify(L.validateLedger(ledger))], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = 'hivemapper-ledger.json';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  message('JSON download requested. Store the unencrypted file outside your public repository.');
}));

element('import').addEventListener('change', async (event) => {
  const input = event.currentTarget;
  try {
    const file = input.files[0];
    if (!file) return;
    if (file.size > L.MAX_FILE_BYTES) throw new Error('Import file exceeds 2 MiB.');
    const candidate = L.parseLedger(await file.text());
    if (!window.confirm('Replace this tab with the imported records? Unsaved changes will be lost.')) return;
    ledger = candidate;
    render();
    message('Imported records loaded; their accuracy and receipt status remain user-reported.');
  } catch (error) {
    console.error('Hivemapper import failed:', error);
    message(error instanceof Error ? error.message : String(error), true);
  } finally {
    input.value = '';
  }
});

element('save').addEventListener('click', () => handle(() => {
  if (!window.confirm('Save an unencrypted copy in this browser profile? Anyone with profile access may read it.')) return;
  localStorage.setItem(STORAGE_KEY, JSON.stringify(L.validateLedger(ledger)));
  message('Saved in this browser profile. Later edits need another explicit save.');
}));
element('load').addEventListener('click', () => handle(() => {
  const raw = localStorage.getItem(STORAGE_KEY);
  if (raw === null) throw new Error('No saved companion ledger in this browser profile.');
  const candidate = L.parseLedger(raw);
  if (!window.confirm('Replace this tab with the browser save? Unsaved changes will be lost.')) return;
  ledger = candidate;
  render();
  message('Browser save loaded. No external account was accessed.');
}));
element('forget').addEventListener('click', () => handle(() => {
  if (!window.confirm('Delete the browser save? This does not delete this tab or exported files.')) return;
  localStorage.removeItem(STORAGE_KEY);
  message('Browser save deleted. This tab and previous exports are unchanged.');
}));
element('clear').addEventListener('click', () => handle(() => {
  if (!window.confirm('Clear this tab? The browser save and exported files will remain.')) return;
  ledger = L.emptyLedger();
  render();
  message('This tab is empty. Browser saves and exports are unchanged.');
}));
render();
