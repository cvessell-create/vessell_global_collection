import assert from "node:assert/strict";
import { mkdir, mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";
import { buildRawExport, toCsv, validateLabRecord } from "../scripts/lab-record.mjs";

const fixture = JSON.parse(await readFile(
  new URL("../courses/networking/week-04/lab-04-record.json", import.meta.url), "utf8"));

test("seeded Lab 4 record validates with 13 pending items and no claimed deliverable", () => {
  const record = validateLabRecord(structuredClone(fixture));
  assert.equal(record.items.length, 13);
  assert.ok(record.items.every((i) => i.status === "pending" && !i.screenshotPath));
  assert.equal(record.deliverable.uploaded, false);
  assert.equal(record.rubric.dueDate, "NOT_SUPPLIED");
});

test("captured items require evidence fields and statuses cannot claim unreviewed completion", () => {
  const record = structuredClone(fixture);
  record.items[0].status = "captured";
  assert.throws(() => validateLabRecord(record), /without captureTime/);
  record.items[0].captureTime = "2026-11-16T12:00:00-08:00";
  record.items[0].screenshotPath = "evidence/section-1-01-icmp.png";
  record.items[0].observation = "Synthetic test observation";
  assert.equal(validateLabRecord(record), record);
  record.items[0].status = "reviewed";
  assert.throws(() => validateLabRecord(record), /without a review note/);
  record.items[0].status = "submitted";
  assert.throws(() => validateLabRecord(record), /Invalid status/);
  record.items[0].status = "not_observed";
  record.items[0].observation = "";
  assert.throws(() => validateLabRecord(record), /not_observed without an explanation/);
});

test("duplicate ids, traversal paths and unconfirmed uploads are rejected", () => {
  const record = structuredClone(fixture);
  record.items[1].id = record.items[0].id;
  assert.throws(() => validateLabRecord(record), /duplicate/);
  const traversal = structuredClone(fixture);
  traversal.items[0].screenshotPath = "../outside.png";
  assert.throws(() => validateLabRecord(traversal), /inside the record folder/);
  const upload = structuredClone(fixture);
  upload.deliverable.uploaded = true;
  assert.throws(() => validateLabRecord(upload), /uploaded requires studentConfirmed/);
});

test("raw export hashes real evidence, marks missing files and refuses overwrite", async () => {
  const root = await mkdtemp(path.join(tmpdir(), "lab-record-"));
  try {
    const record = structuredClone(fixture);
    record.items[0].status = "captured";
    record.items[0].captureTime = "2026-11-16T12:00:00-08:00";
    record.items[0].screenshotPath = "evidence/capture.png";
    record.items[0].observation = 'Synthetic, with "quotes" and, commas';
    record.items[1].status = "captured";
    record.items[1].captureTime = "2026-11-16T12:05:00-08:00";
    record.items[1].screenshotPath = "evidence/missing.png";
    record.items[1].observation = "File intentionally absent";
    await writeFile(path.join(root, "record.json"), JSON.stringify(record));
    await mkdir(path.join(root, "evidence"));
    await writeFile(path.join(root, "evidence/capture.png"), "synthetic png bytes");
    const raw = await buildRawExport(path.join(root, "record.json"), path.join(root, "out"));
    assert.equal(raw.totalItems, 13);
    assert.equal(raw.counts.captured, 2);
    assert.equal(raw.counts.pending, 11);
    assert.match(raw.recordSha256, /^[a-f0-9]{64}$/);
    assert.match(raw.rows[0].sha256, /^[a-f0-9]{64}$/);
    assert.equal(raw.rows[0].bytes, 19);
    assert.equal(raw.rows[1].sha256, "FILE_NOT_FOUND");
    assert.equal(raw.rows[2].sha256, "NOT_AVAILABLE");
    const json = JSON.parse(await readFile(path.join(root, "out/lab-raw-data.json"), "utf8"));
    assert.equal(json.rows.length, 13);
    const csv = await readFile(path.join(root, "out/lab-raw-data.csv"), "utf8");
    const lines = csv.trim().split("\n");
    assert.equal(lines.length, 14);
    assert.ok(lines[0].startsWith("id,section,requirement"));
    assert.ok(csv.includes('"Synthetic, with ""quotes"" and, commas"'));
    await assert.rejects(() => buildRawExport(path.join(root, "record.json"), path.join(root, "out")), /EEXIST/);
  } finally { await rm(root, { recursive: true, force: true }); }
});

test("export rejects evidence symlinks that leave the record folder", async () => {
  const root = await mkdtemp(path.join(tmpdir(), "lab-record-boundary-"));
  try {
    const record = structuredClone(fixture);
    record.items[0].status = "captured";
    record.items[0].captureTime = "2026-11-16T12:00:00-08:00";
    record.items[0].screenshotPath = "outside.png";
    record.items[0].observation = "Synthetic boundary test";
    const { symlink } = await import("node:fs/promises");
    await symlink(new URL(import.meta.url), path.join(root, "outside.png"));
    await writeFile(path.join(root, "record.json"), JSON.stringify(record));
    await assert.rejects(() => buildRawExport(path.join(root, "record.json"), path.join(root, "out")), /leaves the record folder/);
  } finally { await rm(root, { recursive: true, force: true }); }
});

test("csv export quotes only fields that need it", () => {
  const csv = toCsv([{ id: "1.1", section: "Section 1", requirement: "plain", suggestedFilename: "a.png",
    status: "pending", captureTime: "", screenshotPath: "", sha256: "NOT_AVAILABLE", bytes: 0,
    observation: "line\nbreak", interpretation: "", review: "" }]);
  assert.ok(csv.includes('"line\nbreak"'));
  assert.ok(csv.includes("1.1,Section 1,plain,a.png,pending"));
});
