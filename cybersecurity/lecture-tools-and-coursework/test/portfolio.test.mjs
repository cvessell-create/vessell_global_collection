import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { buildIndex } from "../knowledge.mjs";
import { escapeHtml, makeReport, renderPortfolio } from "../scripts/build-portfolio.mjs";

const fixture = fileURLToPath(new URL("../portfolio/demo-course", import.meta.url));
const questions = JSON.parse(await readFile(new URL("../portfolio/questions.json", import.meta.url), "utf8"));
const research = JSON.parse(await readFile(new URL("../portfolio/research.json", import.meta.url), "utf8"));
const history = { historicalExtraction: { distinctQueries: 901, speechSegments: 246, slideAndHeadingEntries: 99 } };
const validation = { passed: 1, failed: 0, testedAt: "fixture" };

test("portfolio includes all ten exact supplied questions with separate explanations and retrieval", async () => {
  const report = makeReport(await buildIndex(fixture), questions, research, history, validation);
  assert.equal(report.questions.length, 10);
  assert.equal(new Set(report.questions.map((q) => q.id)).size, 10);
  assert.equal(report.status, "DRAFT_FOR_OWNER_REVIEW");
  assert.equal(report.questions.at(-1).retrievalStatus, "NOT_FOUND_IN_COURSE_SOURCES");
  assert.deepEqual(report.questions.at(-1).references, ["OUTAGE"]);
  const html = renderPortfolio(report);
  for (const q of questions.questions) assert.ok(html.includes(escapeHtml(q.text)));
  assert.match(html, /no LLM, API token or hosted inference/);
  assert.match(html, /not code injection/);
  assert.match(html, /AI coding assistance/);
});

test("portfolio quotes are bounded and source references resolve", async () => {
  const report = makeReport(await buildIndex(fixture), questions, research, history, validation);
  for (const q of report.questions) {
    assert.ok(q.passages.length <= 2);
    for (const p of q.passages) assert.ok(p.text.length <= 260);
    for (const id of q.references) assert.ok(research.sources.some((s) => s.id === id));
  }
  const bad = { questions: [{ ...questions.questions[0], references: ["MISSING"] }] };
  assert.throws(() => makeReport({ chunks: [] }, bad, research, history, validation), /Unknown reference/);
});

test("untrusted source or prompt text is rendered as text, not HTML instructions", async () => {
  const report = makeReport(await buildIndex(fixture), questions, research, history, validation);
  report.questions[0].response = '<img src=x onerror="alert(1)">';
  const html = renderPortfolio(report);
  assert.ok(!html.includes('<img src=x'));
  assert.ok(html.includes("&lt;img src=x"));
  assert.equal(escapeHtml("&<>\"'"), "&amp;&lt;&gt;&quot;&#39;");
});

test("synthetic uploadable demo runs independently of private lecture material", async () => {
  const index = await buildIndex(fixture);
  assert.equal(index.chunks.length, 3);
  assert.equal(Object.keys(index.sources).length, 1);
  assert.match(index.chunks[0].text, /Packet switching/);
});
