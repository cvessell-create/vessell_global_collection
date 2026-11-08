/* Copyright 2026 Christopher R. Vessell. Licensed under Apache-2.0. */
'use strict';
const accountMessage = document.getElementById('account-message');
const accountResult = document.getElementById('account-result');
const localToken = document.querySelector('meta[name="companion-token"]').content;

async function queryAccount(route) {
  accountResult.textContent = '';
  accountMessage.textContent = 'Checking...';
  try {
    if (window.location.protocol !== 'http:' || window.location.hostname !== '127.0.0.1') {
      throw new Error('Run the local adapter and open its 127.0.0.1 account page.');
    }
    const response = await fetch(route, {
      headers: { 'X-Companion-Token': localToken },
      cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(15000),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || `Request failed (HTTP ${response.status}).`);
    accountResult.textContent = JSON.stringify(result, null, 2);
    accountMessage.textContent = 'Check completed. API-reported counts are not wallet receipts or verified HDC eligibility.';
  } catch (error) {
    console.error('Local account check failed; no credentials logged.');
    accountMessage.textContent = error instanceof Error ? error.message : String(error);
  }
}
document.getElementById('access').addEventListener('click', () => queryAccount('/api/access'));
document.getElementById('devices').addEventListener('click', () => {
  if (window.confirm('Request a fleet device count using the separately authorized Mac-side credential?')) {
    queryAccount('/api/devices');
  }
});
document.getElementById('account-rewards').addEventListener('submit', (event) => {
  event.preventDefault();
  if (window.confirm('Request a fleet reward record count? This does not verify receipts or import rewards.')) {
    queryAccount(`/api/rewards?rewardPeriod=${encodeURIComponent(document.getElementById('period').value)}`);
  }
});
