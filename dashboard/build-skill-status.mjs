/* Copyright 2026 Christopher R. Vessell. Licensed under the Apache License, Version 2.0. See LICENSE. */
/*
 * Generates dashboard/skill-status.json from the repository's .github/skills
 * directory. Observed state only: frontmatter, relative-link resolution and
 * last git commit date. Test evidence stays NOT_VERIFIED unless a future
 * generator supplies observed results. Run from the repository root:
 *
 *   node dashboard/build-skill-status.mjs
 */
import { execFile } from 'node:child_process';
import { readFile, readdir, stat, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { promisify } from 'node:util';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const { parseFrontmatter, extractRelativeLinks, classifySkill } = require('./skill-logic.js');
const execFileP = promisify(execFile);

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const skillsDir = path.join(root, '.github', 'skills');

export async function buildSkillStatus() {
  const entries = [];
  for (const dirent of (await readdir(skillsDir, { withFileTypes: true })).sort((a, b) => a.name.localeCompare(b.name))) {
    if (!dirent.isDirectory()) continue;
    const skillFile = path.join(skillsDir, dirent.name, 'SKILL.md');
    let text;
    try { text = await readFile(skillFile, 'utf8'); } catch { continue; }
    const front = parseFrontmatter(text);
    const links = extractRelativeLinks(text);
    const missingResources = [];
    for (const link of links) {
      try { await stat(path.resolve(path.dirname(skillFile), link)); } catch { missingResources.push(link); }
    }
    let lastCommit = 'NOT_AVAILABLE';
    try {
      const { stdout } = await execFileP('git', ['log', '-1', '--format=%cs', '--', skillFile], { cwd: root });
      if (stdout.trim()) lastCommit = stdout.trim();
    } catch { /* keep NOT_AVAILABLE */ }
    const entry = {
      path: path.relative(root, skillFile),
      name: front.name || '',
      description: front.description || '',
      linkCount: links.length,
      missingResources,
      lastCommit,
      testEvidence: 'NOT_VERIFIED',
    };
    entry.status = classifySkill(entry);
    entries.push(entry);
  }
  return { generatedAt: new Date().toISOString(), source: '.github/skills', skills: entries };
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  const report = await buildSkillStatus();
  const out = path.join(root, 'dashboard', 'skill-status.json');
  await writeFile(out, `${JSON.stringify(report, null, 2)}\n`);
  console.log(`${report.skills.length} skills -> ${path.relative(root, out)}`);
  for (const skill of report.skills) console.log(`  ${skill.status.padEnd(16)} ${skill.name}`);
}
