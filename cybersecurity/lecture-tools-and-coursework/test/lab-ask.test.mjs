import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { buildContext, buildPayload } from "../scripts/lab-ask.mjs";
import { exportRows, validateLabRecord } from "../scripts/lab-record.mjs";

const fixture = JSON.parse(await readFile(
  new URL("../courses/networking/week-04/lab-04-record.json", import.meta.url), "utf8"));

test("context includes lab title, status counts, all evidence rows and notes", async () => {
  const record = validateLabRecord(structuredClone(fixture));
  const rows = await exportRows(record, "/tmp");
  const context = buildContext({
    lab: record.lab,
    rows,
    counts: { pending: 13 },
    notes: [{ name: "notes.md", text: "STP elects a root bridge." }],
  });
  assert.ok(context.includes(record.lab));
  assert.ok(context.includes("pending=13"));
  for (const item of record.items) assert.ok(context.includes(`[${item.id}]`));
  assert.ok(context.includes("--- Course notes: notes.md ---"));
  assert.ok(context.includes("STP elects a root bridge."));
});

test("oversized notes are truncated with a marker", () => {
  const context = buildContext({
    lab: "Lab", rows: [], counts: {},
    notes: [{ name: "big.md", text: "x".repeat(30000) }],
  });
  assert.ok(context.includes("[truncated]"));
  assert.ok(context.length < 26000);
});

test("payload pins local non-streaming chat with the no-invention system rule", () => {
  const payload = buildPayload("CONTEXT", "What is item 1.1?", "qwen3:8b");
  assert.equal(payload.model, "qwen3:8b");
  assert.equal(payload.stream, false);
  assert.equal(payload.options.num_ctx, 16384);
  assert.ok(payload.messages[0].content.includes("do not invent lab results"));
  assert.ok(payload.messages[1].content.endsWith("Question: What is item 1.1?"));
});
