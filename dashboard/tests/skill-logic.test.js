/* Copyright 2026 Christopher R. Vessell. Licensed under the Apache License, Version 2.0. See LICENSE. */
const test = require('node:test');
const assert = require('node:assert/strict');
const { html } = require('../logic.js');
const {
  parseFrontmatter, extractRelativeLinks, classifySkill, renderSkillRows,
} = require('../skill-logic.js');

test('frontmatter and relative links are parsed; external links ignored', () => {
  const text = '---\nname: demo-skill\ndescription: "A demo skill."\n---\n'
    + 'See [guide](../../docs/guide.md) and [site](https://example.com) and [anchor](#top).';
  const front = parseFrontmatter(text);
  assert.equal(front.name, 'demo-skill');
  assert.equal(front.description, 'A demo skill.');
  assert.deepEqual(extractRelativeLinks(text), ['../../docs/guide.md']);
  assert.deepEqual(parseFrontmatter('no frontmatter'), {});
});

test('classification distinguishes OK, MISSING_RESOURCE and INVALID states', () => {
  assert.equal(classifySkill({ name: 'a', description: 'b', missingResources: [] }), 'OK');
  assert.equal(classifySkill({ name: 'a', description: 'b', missingResources: ['x.md'] }), 'MISSING_RESOURCE');
  assert.equal(classifySkill({ name: '', description: 'b', missingResources: [] }), 'INVALID');
});

test('render shows distinct accurate states and escapes hostile content', () => {
  const rendered = renderSkillRows([
    { name: 'good', description: 'ok skill', missingResources: [], linkCount: 2, lastCommit: '2026-11-17' },
    { name: 'broken', description: 'has gap', missingResources: ['<script>alert(1)</script>'], linkCount: 1 },
    { name: '', description: 'no name', path: 'x/SKILL.md', missingResources: [] },
  ], html);
  assert.ok(rendered.includes('>OK<') && rendered.includes('badge-pass'));
  assert.ok(rendered.includes('>MISSING_RESOURCE<') && rendered.includes('badge-fail'));
  assert.ok(rendered.includes('>INVALID<') && rendered.includes('badge-pending'));
  assert.ok(rendered.includes('NOT_VERIFIED'));
  assert.ok(!rendered.includes('<script>alert(1)</script>'));
  assert.ok(rendered.includes('&lt;script&gt;'));
  assert.ok(renderSkillRows([], html).includes('No skills found'));
});
