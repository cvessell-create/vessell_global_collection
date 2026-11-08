import { createHash } from "node:crypto";
import { mkdir, readFile, realpath, writeFile } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";

const hash = (bytes) => createHash("sha256").update(bytes).digest("hex");
const html = (value) => String(value).replace(/[&<>"']/g, (c) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[c]));

export function validateRecord(record) {
  if (record?.version !== 1 || typeof record.title !== "string" || !record.title.trim()
      || typeof record.student !== "string" || !Array.isArray(record.steps)
      || !record.steps.length || !Array.isArray(record.troubleshooting)
      || !Array.isArray(record.source?.opened) || !Array.isArray(record.introduction?.workflow)) {
    throw new Error("Invalid lab record: title, student, steps, source and introduction required");
  }
  const ids = new Set();
  for (const step of record.steps) {
    if (!/^[a-z0-9-]+$/.test(step.id) || ids.has(step.id)
        || !["pending", "in_progress", "observed"].includes(step.status)
        || !Array.isArray(step.evidence)) throw new Error("Invalid or duplicate lab step");
    ids.add(step.id);
    for (const key of ["title", "command", "expectedEvidence", "observations", "studentExplanation"]) {
      if (typeof step[key] !== "string") throw new Error(`Invalid step field: ${key}`);
    }
    if (step.status === "observed" && (!step.observations.trim() || !step.evidence.length)) {
      throw new Error(`Observed step ${step.id} requires observations and an evidence file`);
    }
    if (step.evidence.some((file) => typeof file !== "string" || !file
        || path.isAbsolute(file) || file.split(/[\\/]/).includes(".."))) {
      throw new Error("Evidence must be a relative path inside the learning-record folder");
    }
  }
  return record;
}

export function renderLab(record, evidence = []) {
  validateRecord(record);
  const observed = record.steps.filter((s) => s.status === "observed").length;
  return `<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>${html(record.title)}</title>
<style>body{font:16px/1.6 system-ui,sans-serif;max-width:950px;margin:2rem auto;padding:0 1rem;color:#183344}
header{border-bottom:4px solid #007c78}article{border:1px solid #ccd9df;padding:1rem;margin:1rem 0}
code{white-space:pre-wrap}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#edf4f6;padding:1rem}
@media print{article{break-inside:avoid}}</style></head><body>
<header><h1>${html(record.title)}</h1><p>${html(record.student)} · Learning portfolio</p>
<p>${observed}/${record.steps.length} steps have recorded evidence.</p></header>
<h2>Introduction and scope</h2><p>${html(record.introduction.role)}</p>
<p>Guide pages read: ${record.source.opened.map(html).join("; ")}.</p>
<p>${html(record.source.method)}</p>
<ol>${record.introduction.workflow.map((s) => `<li>${html(s)}</li>`).join("")}</ol>
<h2>Practice and evidence</h2>
${record.steps.map((s) => `<article><h3>${html(s.title)}</h3><p>Status: ${html(s.status)}</p>
<p><code>${html(s.command)}</code></p><p>Capture: ${html(s.expectedEvidence)}</p>
<h4>Observed result</h4><pre>${html(s.observations || "Not yet recorded")}</pre>
<h4>Student explanation</h4><p>${html(s.studentExplanation || "Not yet recorded")}</p>
<p>Evidence files: ${s.evidence.map(html).join("; ") || "None recorded"}</p></article>`).join("")}
<h2>Troubleshooting notes</h2><pre>${html(JSON.stringify(record.troubleshooting, null, 2))}</pre>
<h2>Next step</h2><p>${html(record.nextStep)}</p><p>${html(record.review)}</p>
<h2>Evidence inventory</h2><pre>${html(JSON.stringify(evidence, null, 2))}</pre>
<footer>Source: ${html(record.source.publisher)} · ${html(record.source.url)} · ${html(record.source.accessedAt)}
<p>Local portfolio builder: lecture-tools-and-coursework. Student-directed workflow developed with Copilot assistance.</p></footer>
</body></html>`;
}

export async function buildLabPortfolio(recordFile, out) {
  const bytes = await readFile(recordFile);
  const record = validateRecord(JSON.parse(bytes.toString("utf8")));
  const root = await realpath(path.dirname(path.resolve(recordFile)));
  const evidence = [];
  const copies = [];
  for (const file of new Set(record.steps.flatMap((s) => s.evidence))) {
    const resolved = await realpath(path.resolve(root, file));
    if (!resolved.startsWith(`${root}${path.sep}`)) throw new Error("Evidence symlink leaves record folder");
    const data = await readFile(resolved);
    if (!data.length) throw new Error(`Empty evidence file: ${file}`);
    const packaged = `evidence/${copies.length + 1}${path.extname(file)}`;
    evidence.push({ source: file, packaged, bytes: data.length, sha256: hash(data) });
    copies.push({ packaged, data });
  }
  const rendered = renderLab(record, evidence);
  await mkdir(path.dirname(path.resolve(out)), { recursive: true });
  await mkdir(out, { mode: 0o700 });
  if (copies.length) await mkdir(path.join(out, "evidence"));
  for (const copy of copies) await writeFile(path.join(out, copy.packaged), copy.data, { flag: "wx" });
  await writeFile(path.join(out, "index.html"), rendered, { flag: "wx" });
  await writeFile(path.join(out, "learning-record.json"), bytes, { flag: "wx" });
  const manifest = {
    builtAt: new Date().toISOString(),
    recordSha256: hash(bytes),
    htmlSha256: hash(rendered),
    evidence,
    observedSteps: record.steps.filter((s) => s.status === "observed").length,
  };
  await writeFile(path.join(out, "manifest.json"), `${JSON.stringify(manifest, null, 2)}\n`, { flag: "wx" });
  return manifest;
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  const args = process.argv.slice(2);
  if (args.length !== 4 || args[0] !== "--record" || args[2] !== "--out") {
    console.error("Usage: node scripts/build-lab-portfolio.mjs --record RECORD.json --out NEW_DIRECTORY");
    process.exitCode = 2;
  } else {
    buildLabPortfolio(args[1], args[3]).then((result) => console.log(JSON.stringify(result, null, 2)))
      .catch((error) => { console.error(`ERROR: ${error.message}`); process.exitCode = 1; });
  }
}
