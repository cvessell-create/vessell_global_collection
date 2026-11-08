import assert from "node:assert/strict";
import test from "node:test";
import { mkdtemp, mkdir, readFile, writeFile, rm } from "node:fs/promises";
import path from "node:path";
import { tmpdir } from "node:os";
import { main } from "../toolkit.mjs";

test("offline replay performs closure against saved primary responses without authorization or network", async () => {
  const root = await mkdtemp(path.join(tmpdir(), "evidence-replay-"));
  try {
    const cache = path.join(root, "cache");
    await mkdir(cache);
    const event = { PublicId: "one", Time: 0, Data: "hello class", EventTargetType: "MachineTranscript" };
    for (const term of ["hello", "class"]) await writeFile(path.join(cache, `${term}.json`), JSON.stringify({ Error: false, Events: [event] }));
    const seed = path.join(root, "seed.txt");
    await writeFile(seed, "hello");
    const url = "https://school.example/Panopto/Pages/Viewer.aspx?id=dff6e47b-e241-43b7-856e-ae2101258817";
    const out = path.join(root, "replay");
    await main(["replay", "--url", url, "--seed", seed, "--cache", cache, "--out", out]);
    const record = JSON.parse(await readFile(path.join(out, "manifest.json"), "utf8"));
    assert.equal(record.requests, 0);
    assert.equal(record.queries, 2);
    assert.equal(record.events, 1);
    assert.equal(record.queryLimitHit, false);
    await writeFile(seed, "missing");
    const failed = path.join(root, "failed");
    await assert.rejects(main(["replay", "--url", url, "--seed", seed, "--cache", cache, "--out", failed]), /ENOENT/);
    assert.equal(JSON.parse(await readFile(path.join(failed, "manifest.json"), "utf8")).status, "failed");
  } finally { await rm(root, { recursive: true }); }
});
