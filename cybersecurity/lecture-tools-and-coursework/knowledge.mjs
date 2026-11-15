// Course knowledge base: build a searchable index from preserved sources, then answer
// prompts with ranked, cited, EXTRACTIVE passages. Nothing is generated or paraphrased,
// no network is used, and no source file is modified. Index entries keep provenance
// (file, timestamp, sha256, source type) so a reader can see what each answer rests on.
import { createHash } from "node:crypto";
import { mkdir, readFile, readdir, realpath, stat, writeFile } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";

const STOP = new Set("a an and are as at be but by for from has have how i if in into is it its of on or so that the their then there these they this to was we were what when where which who why will with you your do does did can could should would about".split(" "));

// Higher number = closer to primary evidence. Notes are assistant-written derivatives.
export const SOURCE_TYPES = {
  "machine-speech-whisper": { trust: "machine transcript (local Whisper), not human-verified", weight: 1.0 },
  "machine-speech-panopto": { trust: "machine transcript (platform index), not human-verified", weight: 1.0 },
  "slide-ocr": { trust: "slide OCR/headings, may contain recognition errors", weight: 1.0 },
  "assistant-notes": { trust: "assistant-generated derivative, not an instructor answer key", weight: 0.6 },
};

export function tokens(text) {
  return (text.toLowerCase().match(/[a-z0-9]+/g) ?? [])
    .filter((t) => t.length > 1 && !STOP.has(t))
    .map((t) => (t.length > 4 && t.endsWith("s") && !t.endsWith("ss") ? t.slice(0, -1) : t));
}

const secs = (h, m, s) => Number(h) * 3600 + Number(m) * 60 + Number(s);
export const stamp = (t) => {
  const total = Math.floor(t);
  return [Math.floor(total / 3600), Math.floor((total % 3600) / 60), total % 60]
    .map((n) => String(n).padStart(2, "0")).join(":");
};

export function parseSrt(text, windowSeconds = 45) {
  const cues = [];
  for (const block of text.replace(/\r/g, "").split(/\n\s*\n/)) {
    const m = block.match(/(\d+):(\d+):(\d+)[,.]\d+\s*-->\s*\d+:\d+:\d+[,.]\d+\n([\s\S]+)/);
    if (m) cues.push({ t: secs(m[1], m[2], m[3]), text: m[4].replace(/\s+/g, " ").trim() });
  }
  return windowed(cues, windowSeconds);
}

export function parseVtt(text, windowSeconds = 45) {
  const cues = [];
  const blocks = text.replace(/^\uFEFF/, "").replace(/\r/g, "").split(/\n\s*\n/);
  for (const block of blocks) {
    const lines = block.split("\n");
    const index = lines.findIndex((line) => /(?:\d+:)?\d{2}:\d{2}\.\d{3}\s+-->/.test(line));
    if (index < 0) continue;
    const match = lines[index].match(/(?:(\d+):)?(\d{2}):(\d{2})\.(\d{3})\s+-->/);
    if (!match) continue;
    const hours = Number(match[1] ?? 0);
    const seconds = Number(match[4]) / 1000;
    cues.push({
      t: hours * 3600 + Number(match[2]) * 60 + Number(match[3]) + seconds,
      text: lines.slice(index + 1).join(" ").replace(/<[^>]*>/g, "").replace(/\s+/g, " ").trim(),
    });
  }
  return windowed(cues.filter((cue) => cue.text), windowSeconds);
}

export function parseTimestampLines(text, windowSeconds = 45) {
  const cues = [];
  for (const line of text.replace(/\r/g, "").split("\n")) {
    const m = line.match(/^\[(\d+):(\d+):(\d+)\]\s+(.+)$/);
    if (m) cues.push({ t: secs(m[1], m[2], m[3]), text: m[4] });
  }
  return windowed(cues, windowSeconds);
}

function windowed(cues, windowSeconds) {
  const out = [];
  let current = null;
  for (const cue of cues) {
    if (!current || cue.t - current.start >= windowSeconds) {
      current = { start: cue.t, text: "" };
      out.push(current);
    }
    current.text += `${current.text ? " " : ""}${cue.text}`;
  }
  return out.map((c) => ({ locator: stamp(c.start), text: c.text }));
}

export function parseSlides(text) {
  const out = [];
  for (const line of text.replace(/\r/g, "").split("\n")) {
    const m = line.match(/^\[(\d+):(\d+):(\d+)\]\s+\(([^)]+)\)\s+(.+)$/);
    if (m && m[4] === "OCR Output") out.push({ locator: stamp(secs(m[1], m[2], m[3])), text: m[5] });
  }
  return out;
}

export function parseNotes(text) {
  const out = [];
  let heading = "";
  let para = [];
  const flush = () => {
    const body = para.join(" ").trim();
    if (body.length >= 40) out.push({ locator: heading || "top", text: body });
    para = [];
  };
  for (const line of text.replace(/\r/g, "").split("\n")) {
    if (/^#{1,4}\s/.test(line)) { flush(); heading = line.replace(/^#+\s*/, "").trim(); } else if (!line.trim()) flush();
    else para.push(line.replace(/^\s*[-*|]\s*/, "").trim());
  }
  flush();
  return out;
}

const SOURCES = [
  ["sources/local-whisper-transcript.srt", "machine-speech-whisper", parseSrt],
  ["sources/search-transcript.txt", "machine-speech-panopto", parseTimestampLines],
  ["sources/search-slides.txt", "slide-ocr", parseSlides],
  ["notes.md", "assistant-notes", parseNotes],
  ["prelab.md", "assistant-notes", parseNotes],
  ["lab-04-preparation.md", "assistant-notes", parseNotes],
  ["lab-and-research-runbook.md", "assistant-notes", parseNotes],
];

const CAPTURE_SOURCES = new Map([
  ["speech.txt", ["machine-speech-panopto", parseTimestampLines]],
  ["other-index-text.txt", ["slide-ocr", parseSlides]],
  ["transcript.srt", ["machine-speech-whisper", parseSrt]],
  ["transcript.vtt", ["machine-speech-whisper", parseVtt]],
]);

const sha = (buffer) => createHash("sha256").update(buffer).digest("hex");

async function findCaptureSources(weekRoot) {
  const sourceRoot = path.join(weekRoot, "sources");
  const captures = [];
  async function visit(directory) {
    let entries;
    try {
      entries = await readdir(directory, { withFileTypes: true });
    } catch (error) {
      if (error.code === "ENOENT") return;
      throw error;
    }
    for (const entry of entries.sort((a, b) => a.name.localeCompare(b.name))) {
      const file = path.join(directory, entry.name);
      if (entry.isDirectory()) {
        await visit(file);
      } else if (entry.isFile() && CAPTURE_SOURCES.has(entry.name)) {
        const [type, parse] = CAPTURE_SOURCES.get(entry.name);
        captures.push([path.relative(weekRoot, file), type, parse]);
      }
    }
  }
  await visit(sourceRoot);
  return captures;
}

export async function buildIndex(courseRoot) {
  const root = await realpath(courseRoot);
  const chunks = [];
  const sources = {};
  const weeks = (await readdir(root, { withFileTypes: true }))
    .filter((d) => d.isDirectory() && (/^week-/.test(d.name) || d.name === "book-guide"));
  for (const week of weeks.map((d) => d.name).sort()) {
    const sourceDefinitions = [...SOURCES, ...await findCaptureSources(path.join(root, week))];
    for (const [relative, type, parse] of sourceDefinitions) {
      const file = path.join(root, week, relative);
      let buffer;
      try {
        const resolved = await realpath(file);
        const within = path.relative(root, resolved);
        if (within === ".." || within.startsWith(`..${path.sep}`) || path.isAbsolute(within)) {
          throw new Error(`Course source escapes selected root: ${file}`);
        }
        buffer = await readFile(resolved);
      } catch (error) {
        if (error.code === "ENOENT") continue;
        throw error;
      }
      const key = `${week}/${relative}`;
      sources[key] = { type, sha256: sha(buffer) };
      for (const part of parse(buffer.toString("utf8"))) {
        const toks = tokens(part.text);
        if (toks.length) chunks.push({ id: chunks.length, week, source: key, type, locator: part.locator, text: part.text, tokens: toks });
      }
    }
  }
  if (!chunks.length) throw new Error(`No supported sources found under ${courseRoot}`);
  const df = {};
  for (const c of chunks) for (const t of new Set(c.tokens)) df[t] = (df[t] ?? 0) + 1;
  const avgLen = chunks.reduce((n, c) => n + c.tokens.length, 0) / chunks.length;
  return {
    version: 1, builtAt: new Date().toISOString(), method: "BM25 over source chunks; extractive answers only",
    humanVerified: false, completeness: "NOT_VERIFIED", sources, avgLen, df, chunks,
  };
}

export function search(index, prompt, { top = 5 } = {}) {
  const q = [...new Set(tokens(prompt))];
  const N = index.chunks.length;
  const k1 = 1.4, b = 0.75;
  const scored = [];
  for (const c of index.chunks) {
    const tf = {};
    for (const t of c.tokens) tf[t] = (tf[t] ?? 0) + 1;
    let score = 0;
    const hits = [];
    for (const t of q) {
      if (!tf[t]) continue;
      const idf = Math.log(1 + (N - index.df[t] + 0.5) / (index.df[t] + 0.5));
      score += idf * ((tf[t] * (k1 + 1)) / (tf[t] + k1 * (1 - b + (b * c.tokens.length) / index.avgLen)));
      hits.push(t);
    }
    if (hits.length) scored.push({ chunk: c, score: score * SOURCE_TYPES[c.type].weight, hits });
  }
  scored.sort((x, y) => y.score - x.score);
  // Require at least half the distinct prompt terms (min 1) to appear in the best passage.
  const need = Math.max(1, Math.ceil(q.length / 2));
  return { query: q, results: scored.filter((s) => s.hits.length >= need).slice(0, top) };
}

export function answer(index, prompt, options = {}) {
  const { query, results } = search(index, prompt, options);
  if (!results.length) {
    return { status: "NOT_FOUND_IN_COURSE_SOURCES", prompt, query, passages: [],
      note: "No indexed passage matched enough of the prompt. This does not mean the course does not cover it." };
  }
  const types = new Set(results.map((r) => r.chunk.type));
  const caveats = ["Passages are quoted from preserved sources, not generated; nothing here is an instructor answer key."];
  if (types.size === 1 && types.has("assistant-notes")) caveats.push("Supported only by assistant-written notes; check the transcript or slides.");
  if (types.has("machine-speech-whisper") && types.has("machine-speech-panopto")) {
    caveats.push("Whisper and Panopto passages come from the same lecture; agreement is not independent corroboration.");
  }
  return {
    status: "MATCHED", prompt, query, caveats,
    passages: results.map((r) => ({
      score: Number(r.score.toFixed(3)), matchedTerms: r.hits, type: r.chunk.type, trust: SOURCE_TYPES[r.chunk.type].trust,
      citation: `${r.chunk.source} @ ${r.chunk.locator}`, text: r.chunk.text.slice(0, 700),
    })),
  };
}

export function render(result) {
  if (result.status !== "MATCHED") return `${result.status}\n${result.note}\n`;
  const lines = [`Prompt: ${result.prompt}`, ""];
  result.passages.forEach((p, i) => lines.push(`${i + 1}. [${p.type}] ${p.citation} (score ${p.score})`, `   "${p.text}"`, `   trust: ${p.trust}`, ""));
  result.caveats.forEach((c) => lines.push(`Note: ${c}`));
  return `${lines.join("\n")}\n`;
}

async function main(argv) {
  const [command, ...rest] = argv;
  const opt = {};
  for (let i = 0; i < rest.length; i += 2) opt[rest[i].replace(/^--/, "")] = rest[i + 1];
  if (command === "build") {
    if (!opt.course || !opt.out) throw new Error("usage: build --course COURSE_DIR --out NEW_INDEX.json");
    const index = await buildIndex(path.resolve(opt.course));
    await mkdir(path.dirname(path.resolve(opt.out)), { recursive: true });
    await writeFile(opt.out, JSON.stringify(index), { flag: "wx", mode: 0o600 });
    console.log(`Indexed ${index.chunks.length} passages from ${Object.keys(index.sources).length} sources -> ${opt.out}`);
  } else if (command === "ask") {
    if (!opt.index || !opt.prompt) throw new Error('usage: ask --index INDEX.json --prompt "question" [--top 5] [--json true]');
    await stat(opt.index);
    const result = answer(JSON.parse(await readFile(opt.index, "utf8")), opt.prompt, { top: Number(opt.top ?? 5) });
    process.stdout.write(opt.json === "true" ? `${JSON.stringify(result, null, 2)}\n` : render(result));
  } else {
    console.log("node knowledge.mjs build --course COURSE_DIR --out NEW_INDEX.json\nnode knowledge.mjs ask --index INDEX.json --prompt \"question\" [--top 5] [--json true]");
  }
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  main(process.argv.slice(2)).catch((e) => { console.error(e.message); process.exitCode = 1; });
}
