// Run local Whisper transcription over every media file in a folder, reusing the audited
// `transcribe` command (FFmpeg + whisper-cli, local only, duration-validated, no network).
// Each file gets its own NEW output directory; existing evidence is never overwritten.
// Network assessment of any target remains separate and needs an authorization file.
import { readdir } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { main as toolkit } from "./toolkit.mjs";

const MEDIA = new Set([".mp4", ".m4a", ".mp3", ".wav", ".mov", ".mkv", ".webm", ".aac", ".flac", ".ogg"]);

export function plan(files, outRoot) {
  const seen = new Set();
  return files.filter((f) => MEDIA.has(path.extname(f).toLowerCase())).sort().map((file) => {
    let name = path.basename(file, path.extname(file)).replace(/[^A-Za-z0-9._-]+/g, "_");
    while (seen.has(name)) name += "_";
    seen.add(name);
    return { file, out: path.join(outRoot, name) };
  });
}

export async function batch({ dir, model, out }, transcribe = toolkit) {
  const names = (await readdir(dir)).map((n) => path.join(dir, n));
  const jobs = plan(names, out);
  if (!jobs.length) throw new Error(`No media files found in ${dir}`);
  const results = [];
  for (const job of jobs) {
    try {
      await transcribe(["transcribe", "--file", job.file, "--model", model, "--out", job.out]);
      results.push({ ...job, status: "ok" });
    } catch (error) {
      results.push({ ...job, status: "failed", error: error.message });
    }
  }
  return results;
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  const [dir, model, out] = process.argv.slice(2);
  if (!dir || !model || !out) {
    console.error("usage: node batch-transcribe.mjs MEDIA_DIR GGML_MODEL NEW_OUT_ROOT");
    process.exit(2);
  }
  const results = await batch({ dir, model, out });
  for (const r of results) console.log(`${r.status.toUpperCase()} ${r.file} -> ${r.out}${r.error ? ` (${r.error.slice(0, 200)})` : ""}`);
  process.exitCode = results.some((r) => r.status === "failed") ? 1 : 0;
}
