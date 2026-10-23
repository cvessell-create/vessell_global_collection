import assert from "node:assert/strict";
import test from "node:test";
import { mkdtemp, mkdir, writeFile, rm } from "node:fs/promises";
import path from "node:path";
import { tmpdir } from "node:os";
import { answer, buildIndex, parseNotes, parseSlides, parseSrt, tokens } from "../knowledge.mjs";
import { batch, plan } from "../batch-transcribe.mjs";

async function course() {
  const root = await mkdtemp(path.join(tmpdir(), "kb-"));
  const week = path.join(root, "week-01");
  await mkdir(path.join(week, "sources"), { recursive: true });
  await writeFile(path.join(week, "sources/local-whisper-transcript.srt"),
    "1\n00:00:00,000 --> 00:00:04,000\n Packet switching breaks messages into packets that routers forward.\n\n2\n00:01:30,000 --> 00:01:34,000\n Circuit switching reserves a dedicated path for the call.\n");
  await writeFile(path.join(week, "sources/search-transcript.txt"), "[00:00:00] Packet switching breaks messages into packets.\n");
  await writeFile(path.join(week, "sources/search-slides.txt"),
    "Source: x\n\n[00:00:09] (CandidateSmartOcrToc) Topologies\n[00:00:09] (OCR Output) Star topology connects every node to a central switch\n");
  await writeFile(path.join(week, "notes.md"), "# Notes\n\n## Models\n\nThe OSI model has seven layers and TCP/IP has four layers in common teaching.\n");
  return root;
}

test("parsers keep timestamps and only slide OCR text", () => {
  assert.equal(parseSrt("1\n00:00:05,000 --> 00:00:06,000\n hello there\n")[0].locator, "00:00:05");
  const slides = parseSlides("[00:00:09] (CandidateSmartOcrToc) Heading\n[00:00:10] (OCR Output) Body text\n");
  assert.deepEqual(slides.map((s) => s.text), ["Body text"]);
  assert.equal(parseNotes("# H\n\nshort\n\nThis paragraph is long enough to be kept as a passage.\n")[0].locator, "H");
  assert.deepEqual(tokens("The routers forward packets"), ["router", "forward", "packet"]);
});

test("answers are extractive, cited with provenance, and never generated", async () => {
  const root = await course();
  try {
    const index = await buildIndex(root);
    assert.equal(index.humanVerified, false);
    assert.match(Object.values(index.sources)[0].sha256, /^[0-9a-f]{64}$/);
    const result = answer(index, "How does packet switching work?");
    assert.equal(result.status, "MATCHED");
    const top = result.passages[0];
    assert.match(top.citation, /^week-01\/sources\/.+ @ \d\d:\d\d:\d\d$/);
    assert.match(top.text, /packets/);
    assert.ok(result.caveats.some((c) => /not independent corroboration/.test(c)));
    const topology = answer(index, "star topology central switch");
    assert.equal(topology.passages[0].type, "slide-ocr");
  } finally { await rm(root, { recursive: true, force: true }); }
});

test("unsupported prompts return NOT_FOUND rather than a guess; notes-only support is flagged", async () => {
  const root = await course();
  try {
    const index = await buildIndex(root);
    assert.equal(answer(index, "Explain quantum cryptography key exchange").status, "NOT_FOUND_IN_COURSE_SOURCES");
    const notesOnly = answer(index, "OSI seven layers");
    assert.ok(notesOnly.caveats.some((c) => /only by assistant-written notes/.test(c)));
  } finally { await rm(root, { recursive: true, force: true }); }
});

test("batch plan selects media only, makes unique output dirs, and reports failures per file", async () => {
  const jobs = plan(["/m/a.mp4", "/m/a.wav", "/m/notes.txt", "/m/b c.m4a"], "/out");
  assert.deepEqual(jobs.map((j) => path.basename(j.out)), ["a", "a_", "b_c"]);
  const root = await mkdtemp(path.join(tmpdir(), "batch-"));
  try {
    await writeFile(path.join(root, "x.mp4"), "");
    await writeFile(path.join(root, "y.mp3"), "");
    const calls = [];
    const results = await batch({ dir: root, model: "m.bin", out: "/out" }, async (args) => {
      calls.push(args);
      if (args[2].endsWith("y.mp3")) throw new Error("boom");
    });
    assert.deepEqual(results.map((r) => r.status), ["ok", "failed"]);
    assert.ok(calls.every((c) => c[0] === "transcribe"));
    await assert.rejects(() => batch({ dir: root + "/nope", model: "m", out: "o" }, async () => {}));
  } finally { await rm(root, { recursive: true, force: true }); }
});
