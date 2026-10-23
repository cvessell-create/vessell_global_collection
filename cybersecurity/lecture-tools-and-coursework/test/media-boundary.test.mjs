import assert from "node:assert/strict";
import test from "node:test";
import { createServer } from "node:http";
import { spawnSync } from "node:child_process";
import { mkdtemp, writeFile, readFile, rm } from "node:fs/promises";
import path from "node:path";
import { tmpdir } from "node:os";
import { main } from "../toolkit.mjs";

test("local-media processing refuses a playlist's HTTP dependency", {
  skip: spawnSync("ffprobe", ["-version"]).status !== 0 ? "Optional ffprobe prerequisite not installed" : false,
}, async () => {
  const root = await mkdtemp(path.join(tmpdir(), "media-boundary-"));
  let requests = 0;
  const server = createServer((_, response) => { requests++; response.end(); });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  try {
    const playlist = path.join(root, "input.m3u8");
    const model = path.join(root, "dummy-model.bin");
    const out = path.join(root, "run");
    await writeFile(model, "fixture; recognition must never start");
    await writeFile(playlist, `#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:10\n#EXTINF:10,\nhttp://127.0.0.1:${server.address().port}/segment.ts\n#EXT-X-ENDLIST\n`);
    await assert.rejects(main(["transcribe", "--file", playlist, "--model", model, "--out", out]), /ffprobe exited/);
    assert.equal(requests, 0);
    const manifest = JSON.parse(await readFile(path.join(out, "manifest.json"), "utf8"));
    assert.equal(manifest.status, "failed");
    assert.match(await readFile(path.join(out, "transcription.log"), "utf8"), /not on whitelist|not in whitelist/i);
  } finally {
    await new Promise((resolve) => server.close(resolve));
    await rm(root, { recursive: true });
  }
});
