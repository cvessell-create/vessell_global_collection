import { readFile } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { exportRows, validateLabRecord } from "./lab-record.mjs";

// Local-only by design: talks to an Ollama server on this machine.
// Coursework, raw data and notes are never sent to a remote service.
const OLLAMA_URL = "http://localhost:11434";
const DEFAULT_MODEL = "qwen3:8b";
const MAX_NOTES_CHARS = 24000;

export function buildContext({ lab, rows, counts, notes = [] }) {
  const lines = [
    `Lab: ${lab}`,
    `Evidence status counts: ${Object.entries(counts).map(([k, v]) => `${k}=${v}`).join(", ")}`,
    "",
    "Evidence items (raw data):",
  ];
  for (const r of rows) {
    lines.push(`- [${r.id}] ${r.section}: ${r.requirement} | status=${r.status}`
      + (r.captureTime ? ` | captured=${r.captureTime}` : "")
      + (r.observation ? ` | observation=${r.observation}` : "")
      + (r.sha256 && !["NOT_AVAILABLE", "FILE_NOT_FOUND"].includes(r.sha256) ? ` | sha256=${r.sha256.slice(0, 12)}…` : ""));
  }
  let used = 0;
  for (const note of notes) {
    const remaining = MAX_NOTES_CHARS - used;
    if (remaining <= 0) break;
    const text = note.text.length > remaining ? `${note.text.slice(0, remaining)}\n[truncated]` : note.text;
    used += text.length;
    lines.push("", `--- Course notes: ${note.name} ---`, text);
  }
  return lines.join("\n");
}

export function buildPayload(context, question, model = DEFAULT_MODEL) {
  return {
    model,
    stream: false,
    options: { num_ctx: 16384 },
    messages: [
      {
        role: "system",
        content: "You are a local study assistant for the owner's networking coursework. "
          + "Answer only from the supplied lab raw data and course notes; say NOT_IN_CONTEXT "
          + "when the context does not contain the answer. Evidence statuses and hashes in the "
          + "context are authoritative; do not invent lab results, observations or instructor answers.",
      },
      { role: "user", content: `${context}\n\nQuestion: ${question}` },
    ],
  };
}

export async function askLocal(payload, baseUrl = OLLAMA_URL) {
  // Stream so response headers arrive immediately; long generations would
  // otherwise trip fetch's default header timeout on non-streaming calls.
  const response = await fetch(`${baseUrl}/api/chat`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ ...payload, stream: true }),
  });
  if (!response.ok) throw new Error(`Ollama request failed: ${response.status} ${await response.text()}`);
  let content = "";
  let buffered = "";
  for await (const chunk of response.body) {
    buffered += Buffer.from(chunk).toString("utf8");
    const lines = buffered.split("\n");
    buffered = lines.pop() ?? "";
    for (const line of lines) {
      if (!line.trim()) continue;
      const event = JSON.parse(line);
      if (event.error) throw new Error(`Ollama error: ${event.error}`);
      content += event.message?.content ?? "";
    }
  }
  return content;
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  const args = process.argv.slice(2);
  const get = (flag) => { const i = args.indexOf(flag); return i >= 0 ? args[i + 1] : undefined; };
  const recordFile = get("--record");
  const question = get("--ask");
  const noteFiles = args.flatMap((a, i) => (args[i - 1] === "--notes" ? [a] : []));
  if (!recordFile || !question) {
    console.error("Usage: node scripts/lab-ask.mjs --record RECORD.json [--notes NOTES.md ...] --ask \"question\" [--model name]");
    process.exitCode = 2;
  } else {
    const run = async () => {
      const record = validateLabRecord(JSON.parse(await readFile(recordFile, "utf8")));
      const rows = await exportRows(record, path.dirname(path.resolve(recordFile)));
      const counts = {};
      for (const r of rows) counts[r.status] = (counts[r.status] ?? 0) + 1;
      const notes = [];
      for (const file of noteFiles) notes.push({ name: path.basename(file), text: await readFile(file, "utf8") });
      const context = buildContext({ lab: record.lab, rows, counts, notes });
      const answer = await askLocal(buildPayload(context, question, get("--model") ?? DEFAULT_MODEL));
      console.log(answer.trim());
      console.log("\n[Local model output — WORKING HYPOTHESIS, not verified course material.]");
    };
    run().catch((error) => { console.error(`ERROR: ${error.message}`); process.exitCode = 1; });
  }
}
