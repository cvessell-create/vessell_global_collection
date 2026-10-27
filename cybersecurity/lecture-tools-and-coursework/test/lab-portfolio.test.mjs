import assert from "node:assert/strict";
import { mkdtemp, readFile, rm, symlink, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";
import { buildLabPortfolio, renderLab, validateRecord } from "../scripts/build-lab-portfolio.mjs";

const fixture = JSON.parse(await readFile(new URL("../labs/network-infrastructure/learning-record.json", import.meta.url), "utf8"));

test("lab record starts pending and escapes source/observation HTML", () => {
  const record = structuredClone(fixture);
  assert.ok(record.steps.every((s) => s.status === "pending" && !s.evidence.length));
  record.steps[0].observations = "<script>alert(1)</script>";
  assert.ok(renderLab(record).includes("&lt;script&gt;"));
  assert.ok(!renderLab(record).includes("<script>"));
});

test("observed tasks require evidence; duplicate steps and traversal are rejected", () => {
  const record = structuredClone(fixture);
  record.steps[0].status = "observed";
  assert.throws(() => validateRecord(record), /requires observations/);
  record.steps[0].observations = "Recorded Student adapter";
  record.steps[0].evidence = ["../secret.txt"];
  assert.throws(() => validateRecord(record), /relative path/);
  record.steps[0].evidence = ["capture.txt"];
  assert.equal(validateRecord(record), record);
  record.steps.push(record.steps[0]);
  assert.throws(() => validateRecord(record), /duplicate/);
});

test("builder packages real local evidence, preserves input and refuses overwrite", async () => {
  const root = await mkdtemp(path.join(tmpdir(), "lab-portfolio-"));
  try {
    const record = structuredClone(fixture);
    record.steps[0].status = "observed";
    record.steps[0].observations = "Synthetic fixture only";
    record.steps[0].evidence = ["capture.txt"];
    await writeFile(path.join(root, "capture.txt"), "Synthetic IP output");
    const input = JSON.stringify(record);
    await writeFile(path.join(root, "record.json"), input);
    const manifest = await buildLabPortfolio(path.join(root, "record.json"), path.join(root, "output"));
    assert.equal(manifest.observedSteps, 1);
    assert.equal(manifest.evidence.length, 1);
    assert.match(manifest.evidence[0].sha256, /^[a-f0-9]{64}$/);
    assert.equal(await readFile(path.join(root, "output/evidence/1.txt"), "utf8"), "Synthetic IP output");
    assert.equal(await readFile(path.join(root, "record.json"), "utf8"), input);
    await assert.rejects(() => buildLabPortfolio(path.join(root, "record.json"), path.join(root, "output")), /EEXIST/);
  } finally { await rm(root, { recursive: true, force: true }); }
});

test("builder rejects symlinks outside record directory", async () => {
  const root = await mkdtemp(path.join(tmpdir(), "lab-boundary-"));
  try {
    const record = structuredClone(fixture);
    record.steps[0].evidence = ["outside"];
    await symlink(new URL(import.meta.url), path.join(root, "outside"));
    await writeFile(path.join(root, "record.json"), JSON.stringify(record));
    await assert.rejects(() => buildLabPortfolio(path.join(root, "record.json"), path.join(root, "output")), /leaves record/);
  } finally { await rm(root, { recursive: true, force: true }); }
});
