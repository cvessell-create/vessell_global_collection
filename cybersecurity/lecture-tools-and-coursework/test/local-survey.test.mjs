import assert from "node:assert/strict";
import { mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";
import { buildBatches, collectFiles } from "../scripts/local-survey.mjs";

test("collector keeps supported text files and excludes secrets, noise dirs and oversized files", async () => {
  const root = await mkdtemp(path.join(tmpdir(), "survey-"));
  try {
    await writeFile(path.join(root, "notes.md"), "# notes");
    await writeFile(path.join(root, "data.json"), "{}");
    await writeFile(path.join(root, "image.heic"), "not text");
    await writeFile(path.join(root, "api-token.txt"), "nope");
    await writeFile(path.join(root, "APIkey.txt"), "nope");
    await writeFile(path.join(root, "big.txt"), "x".repeat(400_000));
    await mkdir(path.join(root, "node_modules"));
    await writeFile(path.join(root, "node_modules/dep.js"), "skip me");
    const { files, skipped } = await collectFiles([root]);
    const names = files.map((f) => path.basename(f.path)).sort();
    assert.deepEqual(names, ["data.json", "notes.md"]);
    assert.equal(skipped.excludedName, 2);
    assert.equal(skipped.tooLarge, 1);
    assert.equal(skipped.unsupported, 1);
  } finally { await rm(root, { recursive: true, force: true }); }
});

test("collector honors the max-files cap", async () => {
  const root = await mkdtemp(path.join(tmpdir(), "survey-cap-"));
  try {
    for (let i = 0; i < 5; i++) await writeFile(path.join(root, `f${i}.md`), "content");
    const { files } = await collectFiles([root], { maxFiles: 3 });
    assert.equal(files.length, 3);
  } finally { await rm(root, { recursive: true, force: true }); }
});

test("batches respect size limits and truncate oversized files with a marker", () => {
  const batches = buildBatches([
    { path: "a.md", text: "x".repeat(9000) },
    { path: "b.md", text: "y".repeat(9000) },
    { path: "c.md", text: "z".repeat(9000) },
  ], 18000);
  assert.equal(batches.length, 2);
  assert.ok(batches[0][0].includes("[truncated]"));
  assert.ok(batches[0][0].includes("=== FILE: a.md ==="));
  for (const batch of batches) {
    assert.ok(batch.join("\n").length <= 19000);
  }
});
