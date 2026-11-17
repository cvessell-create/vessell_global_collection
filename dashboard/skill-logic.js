/* Copyright 2026 Christopher R. Vessell. Licensed under the Apache License, Version 2.0. See LICENSE. */
/*
 * Pure, DOM-free logic for the skill coverage panel.
 * Loaded as a classic <script> in the browser (exposes window.SkillLogic)
 * and via require() in `node --test`. Reports observed state only; it never
 * fabricates health scores or validation results.
 */
(function (root, factory) {
  'use strict';
  const api = factory();
  if (typeof module === 'object' && module.exports) {
    module.exports = api;
  } else {
    root.SkillLogic = api;
  }
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  function parseFrontmatter(text) {
    if (!text.startsWith('---\n')) return {};
    const end = text.indexOf('\n---', 4);
    if (end < 0) return {};
    const out = {};
    for (const line of text.slice(4, end).split('\n')) {
      const match = /^(\w[\w-]*):\s*(.*)$/.exec(line);
      if (match) out[match[1]] = match[2].replace(/^"(.*)"$/, '$1').trim();
    }
    return out;
  }

  function extractRelativeLinks(text) {
    const links = [];
    const pattern = /\]\(([^)]+)\)/g;
    let match;
    while ((match = pattern.exec(text)) !== null) {
      const target = match[1];
      if (!/^[a-z]+:/i.test(target) && !target.startsWith('#')) links.push(target.split('#')[0]);
    }
    return links.filter(Boolean);
  }

  // Status meanings:
  //   OK               — frontmatter present and every relative link resolves
  //   MISSING_RESOURCE — one or more linked files do not exist
  //   INVALID          — missing name/description frontmatter
  // testEvidence stays NOT_VERIFIED unless a generator supplied observed data.
  function classifySkill(entry) {
    if (!entry.name || !entry.description) return 'INVALID';
    if (entry.missingResources && entry.missingResources.length) return 'MISSING_RESOURCE';
    return 'OK';
  }

  function renderSkillRows(entries, html) {
    if (!entries.length) return String(html`<p class="muted">No skills found.</p>`);
    const rows = entries.map((entry) => {
      const status = entry.status || classifySkill(entry);
      const badge = status === 'OK' ? 'badge-pass' : status === 'MISSING_RESOURCE' ? 'badge-fail' : 'badge-pending';
      const missing = (entry.missingResources || [])
        .map((m) => html`<div class="muted">missing: ${m}</div>`);
      return html`<article class="card skill-card">
        <h3>${entry.name || entry.path}</h3>
        <p>${entry.description || ''}</p>
        <p><span class="badge ${badge}">${status}</span>
        <span class="muted">links: ${String(entry.linkCount ?? 0)} ·
        last commit: ${entry.lastCommit || 'NOT_AVAILABLE'} ·
        tests: ${entry.testEvidence || 'NOT_VERIFIED'}</span></p>
        ${missing}
      </article>`;
    });
    return String(html`${rows}`);
  }

  return { parseFrontmatter, extractRelativeLinks, classifySkill, renderSkillRows };
});
