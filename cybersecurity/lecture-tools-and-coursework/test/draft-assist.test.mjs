import assert from "node:assert/strict";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";
import { askLocal } from "../scripts/lab-ask.mjs";
import { buildDraftPayload, loadSources, renderReport, validateDraft } from "../scripts/draft-assist.mjs";

test("fully cited draft is ACCEPTED; uncited and mis-cited claims are FLAGGED", () => {
  const ids = ["S1", "S2"];
  const good = "A VLAN is a logical Layer 2 segment used for network separation [S1]. "
    + "Spanning tree keeps redundant topologies loop-free during normal operation [S2].";
  assert.equal(validateDraft(good, ids).verdict, "ACCEPTED");

  const uncited = `${good} The committee approved this design for all future deployments last year.`;
  const flagged = validateDraft(uncited, ids);
  assert.equal(flagged.verdict, "FLAGGED");
  assert.equal(flagged.unsupported.length, 1);
  assert.match(flagged.unsupported[0], /committee approved/);

  const badCite = "Spanning tree keeps redundant topologies loop-free during operation [S9].";
  const invalid = validateDraft(badCite, ids);
  assert.equal(invalid.verdict, "FLAGGED");
  assert.deepEqual(invalid.invalidCitations, ["S9"]);
});

test("speculation sentences are counted separately, not treated as unsupported", () => {
  const draft = "SPECULATION: this pattern might extend to cloud security domains in later work. "
    + "A VLAN is a logical Layer 2 segment that groups switch ports together [S1].";
  const result = validateDraft(draft, ["S1"]);
  assert.equal(result.verdict, "ACCEPTED");
  assert.equal(result.speculationSentences, 1);
  assert.equal(result.citedSentences, 1);
});

test("headings, bullets and short fragments are not counted as claims", () => {
  const draft = "# Summary\n- bullet item without citation\nShort line.\n"
    + "The observed forward delay value changed after the configuration update was applied [S1].";
  const result = validateDraft(draft, ["S1"]);
  assert.equal(result.verdict, "ACCEPTED");
  assert.equal(result.citedSentences, 1);
});

test("payload pins source-only drafting rules and report renders flags", async () => {
  const root = await mkdtemp(path.join(tmpdir(), "draft-assist-"));
  try {
    await writeFile(path.join(root, "a.md"), "VLAN notes content");
    const sources = await loadSources([path.join(root, "a.md")]);
    assert.equal(sources[0].id, "S1");
    const payload = buildDraftPayload(sources, "Summarize", "qwen3:8b");
    assert.ok(payload.messages[0].content.includes("ONLY the supplied"));
    assert.ok(payload.messages[1].content.includes("[S1] a.md"));
    const report = renderReport("Uncited claim sentence that is long enough to be a factual claim here.",
      validateDraft("Uncited claim sentence that is long enough to be a factual claim here.", ["S1"]), sources);
    assert.ok(report.includes("Verdict: FLAGGED"));
    assert.ok(report.includes("UNSUPPORTED:"));
    assert.ok(report.includes("WORKING HYPOTHESIS"));
  } finally { await rm(root, { recursive: true, force: true }); }
});

test("graceful failure when the local model endpoint is unreachable", async () => {
  await assert.rejects(
    () => askLocal({ model: "x", messages: [] }, "http://127.0.0.1:9"),
    /fetch failed|ECONNREFUSED/,
  );
});
