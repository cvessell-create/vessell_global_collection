'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const { test } = require('node:test');

test('verifier metrics and API strings render as text, never as HTML', () => {
  const source = fs.readFileSync('vessell/app/static/index.html', 'utf8');
  const fragment = source.slice(source.indexOf('function signalList('), source.indexOf('function runVerify('));
  const tags = [];
  function node(tag) {
    tags.push(tag);
    return {
      style: {}, children: [], textContent: '',
      appendChild(child) { this.children.push(child); return child; },
      set innerHTML(_) { throw Error('HTML sink used'); },
    };
  }
  const document = {
    createElement: node,
    createDocumentFragment: () => node('#fragment'),
    createTextNode: value => Object.assign(node('#text'), { textContent: String(value) }),
  };
  const context = vm.createContext({ document, verdictClass: () => 'v-info' });
  vm.runInContext(fragment, context);
  const payload = '<img src=x onerror=alert(1)>';
  const data = Object.fromEntries([
    'source_access', 'release_status', 'note', 'verdict', 'rationale',
    'corroboration_score', 'independent_roots', 'burst_detected', 'orphaned',
    'single_origin', 'clone_army_size', 'text_groups', 'largest_group_size',
    'distinct_sources', 'distinct_listing_ids', 'circulation_days', 'freshness_gap_days',
  ].map(key => [key, payload]));
  data.signals = [payload];
  data.indicators = [payload];
  data.corroboration = { verdict: payload, corroboration_score: payload,
    independent_roots: payload, rationale: payload };
  const rendered = context.renderResult(data);
  const texts = [];
  function collect(element) {
    texts.push(element.textContent);
    element.children.forEach(collect);
  }
  collect(rendered);
  assert.ok(texts.filter(text => text === payload).length >= 15);
  assert.ok(!tags.includes('img'));
});
