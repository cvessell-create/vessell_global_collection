import { execFile } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdir, readFile, readdir, stat, writeFile } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { promisify } from "node:util";
import { askLocal } from "./lab-ask.mjs";

const execFileP = promisify(execFile);
const hash = (bytes) => createHash("sha256").update(bytes).digest("hex");

const TEXT_EXTENSIONS = new Set([".md", ".txt", ".json", ".mjs", ".js", ".py", ".r", ".yml", ".yaml"]);
const DOCX_EXTENSION = ".docx";
const EXCLUDED_DIRS = new Set(["node_modules", ".git", "__pycache__", "site-packages",
  "venv", ".venv", "dist", "build", ".next", "Thumbnails", "Pictures"]);
const EXCLUDED_NAME_PATTERN = /secret|credential|token|password|api[-_ ]?key|apikey|\.env|\.pem|\.key/i;
const MAX_FILE_BYTES = 300_000;
const PER_FILE_CHARS = 6000;
const BATCH_CHARS = 36000;

export async function collectFiles(roots, { maxFiles = 400 } = {}) {
  const files = [];
  const skipped = { excludedName: 0, tooLarge: 0, unsupported: 0, unreadable: 0 };
  const walk = async (dir) => {
    let entries;
    try { entries = await readdir(dir, { withFileTypes: true }); } catch { skipped.unreadable++; return; }
    for (const entry of entries) {
      if (files.length >= maxFiles) return;
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        if (!EXCLUDED_DIRS.has(entry.name) && !entry.name.startsWith(".")) await walk(full);
        continue;
      }
      if (!entry.isFile()) continue;
      if (EXCLUDED_NAME_PATTERN.test(entry.name)) { skipped.excludedName++; continue; }
      const ext = path.extname(entry.name).toLowerCase();
      if (!TEXT_EXTENSIONS.has(ext) && ext !== DOCX_EXTENSION) { skipped.unsupported++; continue; }
      let info;
      try { info = await stat(full); } catch { skipped.unreadable++; continue; }
      if (info.size === 0 || info.size > MAX_FILE_BYTES) { skipped.tooLarge++; continue; }
      files.push({ path: full, ext, bytes: info.size });
    }
  };
  for (const root of roots) await walk(path.resolve(root));
  return { files, skipped };
}

export async function extractText(file) {
  if (file.ext === DOCX_EXTENSION) {
    const { stdout } = await execFileP("unzip", ["-p", file.path, "word/document.xml"],
      { maxBuffer: 10_000_000 });
    return stdout
      .replace(/<w:p[ >]/g, "\n<")
      .replace(/<[^>]+>/g, "")
      .replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">")
      .replace(/\n{3,}/g, "\n\n").trim();
  }
  return (await readFile(file.path, "utf8")).trim();
}

export function buildBatches(extracted, batchChars = BATCH_CHARS) {
  const batches = [];
  let current = [];
  let size = 0;
  for (const item of extracted) {
    const text = item.text.length > PER_FILE_CHARS
      ? `${item.text.slice(0, PER_FILE_CHARS)}\n[truncated]` : item.text;
    const chunk = `=== FILE: ${item.path} ===\n${text}\n`;
    if (size + chunk.length > batchChars && current.length) {
      batches.push(current);
      current = [];
      size = 0;
    }
    current.push(chunk);
    size += chunk.length;
  }
  if (current.length) batches.push(current);
  return batches;
}

const MAP_SYSTEM = "You are a local analyst surveying the owner's own files on their machine. "
  + "For the supplied batch, report: (1) themes and notable content, (2) connections between files, "
  + "(3) concrete opportunities to build, improve, discover or invent, each citing the exact file paths "
  + "it came from. Only describe what is present in the text; mark guesses as SPECULATION.";

const REDUCE_SYSTEM = "You are synthesizing batch findings from a local survey of the owner's files. "
  + "Merge them into: (1) top themes across the corpus, (2) cross-cutting connections, "
  + "(3) a ranked list of concrete build/improve/invent opportunities with the supporting file paths, "
  + "(4) open questions. Keep every claim tied to cited paths from the findings; mark inferences as SPECULATION.";

export async function runSurvey({ roots, out, model = "qwen3:8b", maxFiles = 400, label = "survey" }) {
  const startedAt = new Date().toISOString();
  const { files, skipped } = await collectFiles(roots, { maxFiles });
  const extracted = [];
  const failures = [];
  for (const file of files) {
    try {
      const text = await extractText(file);
      if (text) extracted.push({ path: file.path, bytes: file.bytes, sha256: hash(text), text });
    } catch (error) { failures.push({ path: file.path, error: error.message }); }
  }
  const batches = buildBatches(extracted);
  const batchFindings = [];
  for (let i = 0; i < batches.length; i++) {
    const content = `${batches[i].join("\n")}\n\nReport themes, connections and opportunities for this batch.`;
    const answer = await askLocal({
      model, stream: false, think: false, options: { num_ctx: 16384 },
      messages: [{ role: "system", content: MAP_SYSTEM }, { role: "user", content }],
    });
    batchFindings.push({ batch: i + 1, files: batches[i].length, findings: answer.trim() });
    console.error(`batch ${i + 1}/${batches.length} done (${batches[i].length} chunks)`);
  }
  const reduceInput = batchFindings.map((b) => `--- Batch ${b.batch} ---\n${b.findings}`).join("\n\n");
  const synthesis = batchFindings.length > 1
    ? (await askLocal({
        model, stream: false, think: false, options: { num_ctx: 16384 },
        messages: [{ role: "system", content: REDUCE_SYSTEM },
          { role: "user", content: reduceInput.slice(0, 48000) }],
      })).trim()
    : batchFindings[0]?.findings ?? "NO_CONTENT";
  const report = {
    label, model, startedAt, finishedAt: new Date().toISOString(),
    roots: roots.map((r) => path.resolve(r)),
    filesConsidered: files.length, filesExtracted: extracted.length, skipped, failures,
    batches: batchFindings, synthesis,
    status: "Local model output - WORKING HYPOTHESIS, not verified facts.",
  };
  await mkdir(out, { recursive: true });
  await writeFile(path.join(out, `${label}.json`), `${JSON.stringify(report, null, 2)}\n`);
  await writeFile(path.join(out, `${label}.md`),
    `# Local survey: ${label}\n\nModel: ${model} · Files: ${extracted.length} · Batches: ${batchFindings.length}\n\n`
    + `**${report.status}**\n\n## Synthesis\n\n${synthesis}\n\n## Batch findings\n\n`
    + batchFindings.map((b) => `### Batch ${b.batch}\n\n${b.findings}`).join("\n\n"));
  return report;
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  const args = process.argv.slice(2);
  const get = (flag, fallback) => { const i = args.indexOf(flag); return i >= 0 ? args[i + 1] : fallback; };
  const roots = args.flatMap((a, i) => (args[i - 1] === "--root" ? [a] : []));
  if (!roots.length) {
    console.error("Usage: node scripts/local-survey.mjs --root DIR [--root DIR ...] [--out DIR] [--model name] [--max-files N] [--label name]");
    process.exitCode = 2;
  } else {
    runSurvey({
      roots,
      out: get("--out", "runs/local-survey"),
      model: get("--model", "qwen3:8b"),
      maxFiles: Number(get("--max-files", "400")),
      label: get("--label", "survey"),
    }).then((r) => console.log(JSON.stringify({
      label: r.label, files: r.filesExtracted, batches: r.batches.length,
      skipped: r.skipped, failures: r.failures.length,
    }, null, 2))).catch((error) => { console.error(`ERROR: ${error.message}`); process.exitCode = 1; });
  }
}
