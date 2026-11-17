import { readFile } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { askLocal } from "./lab-ask.mjs";

// Candidate 08: local AI drafting assistant.
// The local model drafts from supplied sources only; a deterministic
// validator then flags unsupported or mis-cited sentences. Model output is
// always WORKING HYPOTHESIS; the validator never elevates confidence.

const DEFAULT_MODEL = "qwen3:8b";
const MAX_SOURCE_CHARS = 8000;

export async function loadSources(files) {
  const sources = [];
  for (const [index, file] of files.entries()) {
    const raw = (await readFile(file, "utf8")).trim();
    const text = raw.length > MAX_SOURCE_CHARS ? `${raw.slice(0, MAX_SOURCE_CHARS)}\n[truncated]` : raw;
    sources.push({ id: `S${index + 1}`, path: path.resolve(file), text });
  }
  if (!sources.length) throw new Error("At least one --source file is required");
  return sources;
}

export function buildDraftPayload(sources, task, model = DEFAULT_MODEL) {
  const sourceBlock = sources
    .map((s) => `[${s.id}] ${path.basename(s.path)}\n${s.text}`)
    .join("\n\n");
  return {
    model,
    stream: false,
    think: false,
    options: { num_ctx: 16384 },
    messages: [
      {
        role: "system",
        content: "You draft study or research text for the owner using ONLY the supplied "
          + "sources. Every factual sentence must end with one or more citations like [S1] "
          + "or [S1][S2] referring to the supplied source IDs. If you add an inference that "
          + "goes beyond the sources, start that sentence with 'SPECULATION:'. Do not invent "
          + "sources, results, or citations.",
      },
      { role: "user", content: `SOURCES:\n\n${sourceBlock}\n\nTASK: ${task}` },
    ],
  };
}

const CITATION_PATTERN = /\[S\d+\]/g;
const SKIP_PATTERN = /^\s*(#{1,6}\s|[-*•]\s|\d+[.)]\s|\||```|>|SOURCES?:|TASK:)/;
const MIN_CLAIM_CHARS = 40;

export function validateDraft(draft, sourceIds) {
  const known = new Set(sourceIds);
  const invalidCitations = new Set();
  for (const match of draft.match(CITATION_PATTERN) ?? []) {
    const id = match.slice(1, -1);
    if (!known.has(id)) invalidCitations.add(id);
  }
  const unsupported = [];
  let cited = 0;
  let speculation = 0;
  const sentences = draft
    .split(/\n+|(?<=[.!?])\s+(?=[A-Z])/)
    .map((s) => s.trim())
    .filter(Boolean);
  for (const sentence of sentences) {
    if (SKIP_PATTERN.test(sentence) || sentence.length < MIN_CLAIM_CHARS) continue;
    if (/^SPECULATION:/i.test(sentence)) { speculation += 1; continue; }
    if (CITATION_PATTERN.test(sentence)) {
      CITATION_PATTERN.lastIndex = 0;
      cited += 1;
      continue;
    }
    unsupported.push(sentence);
  }
  const verdict = unsupported.length || invalidCitations.size ? "FLAGGED" : "ACCEPTED";
  return {
    verdict,
    citedSentences: cited,
    speculationSentences: speculation,
    unsupported,
    invalidCitations: [...invalidCitations].sort(),
    note: "Deterministic citation check only; ACCEPTED means every claim sentence cites a "
      + "supplied source ID, not that the content is true or approved for release.",
  };
}

export function renderReport(draft, validation, sources) {
  return [
    "## Draft (local model output — WORKING HYPOTHESIS)",
    "",
    draft.trim(),
    "",
    "## Deterministic validation",
    "",
    `Verdict: ${validation.verdict}`,
    `Cited claim sentences: ${validation.citedSentences}`,
    `Speculation sentences: ${validation.speculationSentences}`,
    `Unsupported sentences: ${validation.unsupported.length}`,
    ...validation.unsupported.map((s) => `- UNSUPPORTED: ${s}`),
    ...validation.invalidCitations.map((c) => `- INVALID CITATION: [${c}] is not a supplied source`),
    "",
    "## Sources",
    "",
    ...sources.map((s) => `- [${s.id}] ${s.path}`),
    "",
    validation.note,
    "Human review is required before any release or reuse.",
  ].join("\n");
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  const [command, ...args] = process.argv.slice(2);
  const get = (flag, fallback) => { const i = args.indexOf(flag); return i >= 0 ? args[i + 1] : fallback; };
  const sourceFiles = args.flatMap((a, i) => (args[i - 1] === "--source" ? [a] : []));
  const usage = `Usage:
  node scripts/draft-assist.mjs draft --source FILE [--source FILE ...] --ask "task" [--model name]
  node scripts/draft-assist.mjs validate --draft FILE --source FILE [--source FILE ...]`;
  const run = async () => {
    const sources = await loadSources(sourceFiles);
    if (command === "draft" && get("--ask")) {
      let draft;
      try {
        draft = await askLocal(buildDraftPayload(sources, get("--ask"), get("--model", DEFAULT_MODEL)));
      } catch (error) {
        throw new Error(
          `local model unavailable (${error.message}). Start it with: brew services start ollama`,
        );
      }
      console.log(renderReport(draft, validateDraft(draft, sources.map((s) => s.id)), sources));
    } else if (command === "validate" && get("--draft")) {
      const draft = await readFile(get("--draft"), "utf8");
      console.log(renderReport(draft, validateDraft(draft, sources.map((s) => s.id)), sources));
    } else {
      console.error(usage);
      process.exitCode = 2;
    }
  };
  run().catch((error) => { console.error(`ERROR: ${error.message}`); process.exitCode = 1; });
}
