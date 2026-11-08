import { createHash } from "node:crypto";
import { spawn } from "node:child_process";
import { mkdir, readFile, writeFile, mkdtemp, rm, stat, readdir } from "node:fs/promises";
import path from "node:path";
import { tmpdir } from "node:os";
import { fileURLToPath } from "node:url";
import { setTimeout as delay } from "node:timers/promises";
import { isIP } from "node:net";

export const words = (text) => [...new Set(text.toLowerCase().match(/[\p{L}\p{N}]+(?:'[\p{L}]+)*/gu) ?? [])].sort();
export const digest = (bytes) => createHash("sha256").update(bytes).digest("hex");
export function textOnly(html) {
  const entities = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: " " };
  return html.replace(/<[^>]*>/g, "").replace(/&(#x[\da-f]+|#\d+|amp|lt|gt|quot|apos|nbsp);/gi, (match, key) => {
    key = key.toLowerCase();
    if (!key.startsWith("#")) return entities[key];
    const code = Number.parseInt(key.slice(key.startsWith("#x") ? 2 : 1), key.startsWith("#x") ? 16 : 10);
    if (code > 0x10ffff || (code >= 0xd800 && code <= 0xdfff)) throw new Error(`Invalid character reference: ${match}`);
    return String.fromCodePoint(code);
  }).trim();
}

export function checkedUrl(value) {
  const url = new URL(value);
  if (!["https:", "http:"].includes(url.protocol) || url.username || url.password || url.hash) {
    throw new Error("Require HTTP(S) URL without credentials or fragment");
  }
  const hostname = url.hostname.replace(/^\[|\]$/g, "").toLowerCase();
  const ipVersion = isIP(hostname);
  const loopback = hostname === "::1"
    || (ipVersion === 4 && Number(hostname.split(".")[0]) === 127);
  if (url.protocol === "http:" && !loopback) {
    throw new Error("HTTPS is required except for numeric loopback fixtures");
  }
  return url;
}

export function validateScope(scope, now = Date.now()) {
  if (!scope || scope.authorized !== true || typeof scope.authorizedBy !== "string" || !scope.authorizedBy.trim()) {
    throw new Error("Explicit authorized=true and authorizedBy are required");
  }
  if (!Number.isFinite(Date.parse(scope.expiresAt)) || Date.parse(scope.expiresAt) <= now) throw new Error("Authorization is expired or invalid");
  if (!Array.isArray(scope.actions) || !scope.actions.length
      || scope.actions.some((a) => !["inspect", "search"].includes(a))) throw new Error("Allowed actions: inspect, search");
  if (!Array.isArray(scope.targets) || !scope.targets.length) throw new Error("No authorized targets supplied");
  for (const target of scope.targets) {
    const origin = checkedUrl(target.origin);
    if (origin.origin !== target.origin || typeof target.pathPrefix !== "string"
        || !target.pathPrefix.startsWith("/") || target.pathPrefix.includes("?") || target.pathPrefix.includes("#")
        || new URL(target.pathPrefix, origin).origin !== origin.origin
        || new URL(target.pathPrefix, origin).pathname !== target.pathPrefix) throw new Error("Invalid canonical target origin/pathPrefix");
  }
  for (const [name, ceiling] of [["maxRequests", 2000], ["maxBytes", 20000000]]) {
    if (!Number.isInteger(scope[name]) || scope[name] < 1 || scope[name] > ceiling) throw new Error(`Invalid ${name}; maximum ${ceiling}`);
  }
  if (!Number.isInteger(scope.delayMs) || scope.delayMs < 100 || scope.delayMs > 60000) throw new Error("delayMs must be 100..60000");
  return scope;
}

export function permitted(scope, url, action) {
  validateScope(scope);
  const parsed = checkedUrl(url);
  if (/%(?:2f|5c|25)/i.test(parsed.pathname)) throw new Error("Ambiguous encoded path is not permitted");
  if (!scope.actions.includes(action) || !scope.targets.some((target) => {
    const prefix = target.pathPrefix;
    return parsed.origin === target.origin
      && (prefix === "/" || parsed.pathname === prefix || parsed.pathname.startsWith(prefix.endsWith("/") ? prefix : `${prefix}/`));
  })) throw new Error(`Out of scope: ${action} ${parsed.href}`);
  return parsed;
}

export function scopedClient(scope, fetcher = fetch) {
  validateScope(scope);
  let count = 0;
  let lastRequest = 0;
  return {
    get requests() { return count; },
    async request(url, action, body) {
      const parsed = permitted(scope, url, action);
      if (count >= scope.maxRequests) throw new Error("Request budget exhausted");
      const method = action === "search" ? "POST" : "GET";
      await delay(Math.max(0, scope.delayMs - (Date.now() - lastRequest)));
      permitted(scope, url, action);
      count += 1;
      lastRequest = Date.now();
      const response = await fetcher(parsed, {
        method, body, redirect: "manual", signal: AbortSignal.timeout(30000),
      });
      try {
        if (response.status >= 300 && response.status < 400) throw new Error(`Redirect blocked (${response.status}); explicitly review destination`);
        if (!response.ok) throw new Error(`HTTP ${response.status}; no bypass attempted`);
        const chunks = [];
        let size = 0;
        if (response.body) {
          for await (const chunk of response.body) {
            size += chunk.length;
            if (size > scope.maxBytes) throw new Error("Response byte limit exceeded");
            chunks.push(chunk);
          }
        }
        return { bytes: Buffer.concat(chunks), headers: response.headers, status: response.status, url: parsed.href, method };
      } finally {
        if (response.body && !response.body.locked) await response.body.cancel();
      }
    },
  };
}

export function normalizeEvents(rows, fields) {
  if (!Array.isArray(rows)) throw new Error("Expected event array; check adapter against a primary response");
  return rows.map((row) => {
    const seconds = row[fields.time];
    const text = row[fields.text];
    const type = row[fields.type];
    if (!Number.isFinite(seconds) || seconds < 0 || typeof text !== "string" || typeof type !== "string") {
      throw new Error("Invalid event time/text/type; refusing success-shaped empty output");
    }
    const id = row[fields.id];
    if (id !== undefined && typeof id !== "string" && typeof id !== "number") throw new Error("Invalid event identity");
    return { id: id ?? null, seconds, type, text: textOnly(text) };
  });
}

export function validateAdapter(adapter) {
  checkedUrl(adapter.endpoint);
  if (typeof adapter.queryField !== "string" || !adapter.queryField
      || !adapter.fields || !["id", "time", "text", "type"].every((k) => typeof adapter.fields[k] === "string")
      || typeof adapter.eventsField !== "string" || !adapter.eventsField
      || !Array.isArray(adapter.speechTypes) || !adapter.speechTypes.length
      || adapter.speechTypes.some((s) => typeof s !== "string")
      || !adapter.parameters || typeof adapter.parameters !== "object" || Array.isArray(adapter.parameters)
      || Object.values(adapter.parameters).some((v) => typeof v !== "string")
      || Object.hasOwn(adapter.parameters, adapter.queryField)) throw new Error("Invalid search adapter");
  if (adapter.errorField !== undefined && typeof adapter.errorField !== "string") throw new Error("Invalid errorField");
  return adapter;
}

export function panoptoAdapter(recording) {
  const url = checkedUrl(recording);
  const id = url.searchParams.get("id");
  if (!/^[\da-f]{8}(-[\da-f]{4}){3}-[\da-f]{12}$/i.test(id ?? "")) throw new Error("Missing valid Panopto recording UUID");
  const match = url.pathname.match(/^(.*)\/Pages\/Viewer\.aspx$/i);
  if (!match) throw new Error("Expected Panopto /Pages/Viewer.aspx URL");
  return {
    endpoint: `${url.origin}${match[1]}/Pages/Viewer/Search/Results.aspx`,
    queryField: "query", eventsField: "Events", errorField: "Error",
    parameters: { id, type: "", notesUser: "", channelName: "", refreshAuthCookie: "false", deliveryRelative: "true", responseType: "json" },
    fields: { id: "PublicId", time: "Time", text: "Data", type: "EventTargetType" },
    speechTypes: ["MachineTranscript", "Transcript"],
  };
}

export async function recover(seed, adapter, query, maxQueries = 1500) {
  validateAdapter(adapter);
  if (!Number.isInteger(maxQueries) || maxQueries < 1 || maxQueries > 2000) throw new Error("maxQueries must be 1..2000");
  const queue = words(seed);
  if (!queue.length) throw new Error("Supply nonempty seed text");
  const seen = new Set(queue);
  const events = new Map();
  const queries = [];
  const responses = [];
  for (let i = 0; i < queue.length && i < maxQueries; i += 1) {
    const term = queue[i];
    const data = await query(term);
    if (adapter.errorField && data[adapter.errorField] !== false) throw new Error(`Search reported error for ${term}`);
    const rows = normalizeEvents(data[adapter.eventsField], adapter.fields);
    queries.push({ query: term, count: rows.length });
    responses.push({ query: term, sha256: digest(JSON.stringify(data)), response: data });
    for (const row of rows) {
      events.set(JSON.stringify([row.id, row.seconds, row.type, row.text]), row);
      if (adapter.speechTypes.includes(row.type)) {
        for (const word of words(row.text)) if (!seen.has(word)) { seen.add(word); queue.push(word); }
      }
    }
  }
  return {
    events: [...events.values()].sort((a, b) => a.seconds - b.seconds || a.type.localeCompare(b.type) || a.text.localeCompare(b.text)),
    queries, responses, discoveredWords: queue.length, queryLimitHit: queries.length < queue.length,
    completeness: "NOT_VERIFIED", humanVerified: false,
  };
}

const time = (seconds) => {
  const n = Math.floor(seconds);
  return [Math.floor(n / 3600), Math.floor(n / 60) % 60, n % 60].map((v) => String(v).padStart(2, "0")).join(":");
};

export function discover(html, source) {
  const links = new Map();
  for (const match of html.matchAll(/\b(src|href)\s*=\s*["']([^"']+)["']/gi)) {
    try {
      const url = new URL(textOnly(match[2]), source);
      if (["http:", "https:"].includes(url.protocol)
          && !url.username && !url.password
          && /\.(mp4|mp3|m4a|wav|webm|m3u8|vtt|srt|pdf)(?:$|[?#])/i.test(url.href)) {
        links.set(url.href, { url: url.href, relation: match[1].toLowerCase() });
      }
    } catch (error) {
      if (!(error instanceof TypeError)) throw error;
    }
  }
  return [...links.values()];
}

async function outputDirectory(value) {
  if (!value) throw new Error("--out is required (new directory; existing evidence is never overwritten)");
  const directory = path.resolve(value);
  await mkdir(path.dirname(directory), { recursive: true });
  await mkdir(directory, { mode: 0o700 });
  return directory;
}

async function save(directory, name, data) {
  await writeFile(path.join(directory, name), data, { flag: "wx", mode: 0o600 });
}
async function json(directory, name, value) { await save(directory, name, `${JSON.stringify(value, null, 2)}\n`); }
async function readJson(file) { return JSON.parse(await readFile(file, "utf8")); }

async function run(program, args, log) {
  if (!["ffmpeg", "ffprobe", "whisper-cli"].includes(program)) {
    throw new Error(`Unsupported local executable: ${program}`);
  }
  const output = [];
  await new Promise((resolve, reject) => {
    const options = { stdio: ["ignore", "pipe", "pipe"], shell: false };
    const child = program === "ffmpeg" ? spawn("ffmpeg", args, options)
      : program === "ffprobe" ? spawn("ffprobe", args, options)
        : spawn("whisper-cli", args, options);
    let stderr = "";
    child.stdout.on("data", (chunk) => { log.push(chunk); output.push(chunk); });
    child.stderr.on("data", (chunk) => { log.push(chunk); stderr = (stderr + chunk).slice(-4000); });
    child.once("error", reject);
    child.once("close", (code) => code === 0 ? resolve() : reject(new Error(`${program} exited ${code}: ${stderr}`)));
  });
  return Buffer.concat(output).toString("utf8");
}

export function validateDuration(sourceSeconds, extractedSeconds) {
  if (!Number.isFinite(sourceSeconds) || !Number.isFinite(extractedSeconds)
      || sourceSeconds <= 0 || extractedSeconds <= 0
      || Math.abs(sourceSeconds - extractedSeconds) > Math.max(1, sourceSeconds * 0.001)) {
    throw new Error(`Audio duration mismatch or unavailable: source=${sourceSeconds}, extracted=${extractedSeconds}`);
  }
}

export const help = `Authorized evidence toolkit (Node >=22)
  node toolkit.mjs scope --file authorization.json
  node toolkit.mjs inspect --url URL --scope authorization.json --out NEW_DIR
  node toolkit.mjs search --url PANOPTO_URL --seed TEXT --scope FILE --out NEW_DIR [--max-queries 1500]
  node toolkit.mjs search --adapter ADAPTER_JSON --seed TEXT --scope FILE --out NEW_DIR
  node toolkit.mjs replay --url PANOPTO_URL --seed TEXT --cache SAVED_QUERY_DIR --out NEW_DIR
  node toolkit.mjs ingest --file LOCAL_TEXT_HTML_VTT_SRT_OR_JSON --out NEW_DIR
  node toolkit.mjs transcribe --file LOCAL_MEDIA --model GGML_BIN --out NEW_DIR
Network access requires explicit unexpired origin/path/action authorization.
Redirects, exploitation, credential bypass, port scans and authentication are not implemented.
Generic search requires a documented JSON adapter. Arbitrary platforms/PDF OCR are not automatic.
No network requests are made by replay, ingest or transcribe. Install ffmpeg and whisper-cli separately.
`;

export function parseArgs(args) {
  const [command, ...rest] = args;
  const options = {};
  const allowed = {
    scope: ["file"], inspect: ["url", "scope", "out"],
    search: ["url", "adapter", "seed", "scope", "out", "max-queries"],
    replay: ["url", "adapter", "seed", "cache", "out", "max-queries"],
    ingest: ["file", "out"], transcribe: ["file", "model", "out"],
  };
  if (!command || command === "--help" || command === "help") return { command: "help", options };
  if (!Object.hasOwn(allowed, command)) throw new Error(`Unknown command: ${command}`);
  for (let i = 0; i < rest.length; i += 2) {
    const name = rest[i].slice(2);
    if (!rest[i].startsWith("--") || !allowed[command].includes(name)
        || !rest[i + 1] || rest[i + 1].startsWith("--") || Object.hasOwn(options, name)) throw new Error(`Invalid/duplicate option: ${rest[i]}`);
    options[name] = rest[i + 1];
  }
  return { command, options };
}

export async function main(args) {
  const { command, options: o } = parseArgs(args);
  if (command === "help") { console.log(help); return; }
  if (command === "scope") { console.log(JSON.stringify(validateScope(await readJson(o.file)), null, 2)); return; }
  let scope;
  let client;
  let adapter;
  let source;
  let seed;
  let input;
  if (["inspect", "search"].includes(command)) {
    scope = validateScope(await readJson(o.scope));
    client = scopedClient(scope);
  }
  if (["inspect", "search", "replay"].includes(command)) {
    if (["search", "replay"].includes(command)) {
      if (Boolean(o.url) === Boolean(o.adapter)) throw new Error("Supply exactly one of --url or --adapter");
      adapter = validateAdapter(o.adapter ? await readJson(o.adapter) : panoptoAdapter(o.url));
      source = adapter.endpoint;
      seed = await readFile(o.seed, "utf8");
      if (!words(seed).length) throw new Error("Seed contains no words");
    } else { source = o.url; }
    if (client) permitted(scope, source, command);
  } else {
    input = await readFile(o.file);
    if (command === "ingest" && ![".txt", ".md", ".html", ".htm", ".vtt", ".srt", ".json"].includes(path.extname(o.file).toLowerCase())) {
      throw new Error("Unsupported local text format; use transcribe for media or explicitly convert other formats");
    }
    if (command === "transcribe") {
      if (!(await stat(o.model)).isFile()) throw new Error("Model must be a local GGML file");
    }
  }
  const directory = await outputDirectory(o.out);
  const manifest = { version: 1, command, startedAt: new Date().toISOString(), status: "running", completeness: "NOT_VERIFIED", humanVerified: false, source: source ?? path.resolve(o.file) };
  try {
    if (client) {
      await json(directory, "authorization.json", scope);
      manifest.authorizationSha256 = digest(JSON.stringify(scope));
    }
    if (command === "inspect") {
      const result = await client.request(source, "inspect");
      await save(directory, "source.bin", result.bytes);
      const headers = Object.fromEntries(["content-type", "content-security-policy", "strict-transport-security", "x-content-type-options", "x-frame-options", "referrer-policy"].map((name) => [name, result.headers.get(name)]));
      const html = result.bytes.toString("utf8");
      const candidates = /html/i.test(headers["content-type"] ?? "") ? discover(html, source) : [];
      await json(directory, "inspection.json", {
        status: result.status, headers, candidates,
        transport: checkedUrl(source).protocol,
        interpretation: "Read-only observations, NOT verified vulnerabilities. Missing headers require context. Candidates are not automatically fetched; regex discovery does not execute JavaScript or cover all HTML.",
      });
      manifest.sourceSha256 = digest(result.bytes);
    } else if (["search", "replay"].includes(command)) {
      await json(directory, "adapter.json", adapter);
      await save(directory, "seed.txt", seed);
      manifest.seedSha256 = digest(seed);
      const result = await recover(seed, adapter, async (query) => {
        if (command === "replay") return readJson(path.join(o.cache, `${encodeURIComponent(query)}.json`));
        const response = await client.request(source, "search", new URLSearchParams({ ...adapter.parameters, [adapter.queryField]: query }));
        return JSON.parse(response.bytes.toString("utf8"));
      }, o["max-queries"] === undefined ? 1500 : Number(o["max-queries"]));
      await json(directory, "search-results.json", result);
      for (const [name, isSpeech] of [["speech.txt", true], ["other-index-text.txt", false]]) {
        const rows = result.events.filter((row) => adapter.speechTypes.includes(row.type) === isSpeech);
        await save(directory, name, `Source: ${source}\nMachine-derived; NOT human-verified. Search completeness NOT_VERIFIED.\n\n${rows.map((row) => `[${time(row.seconds)}] (${row.type}) ${row.text}`).join("\n")}\n`);
      }
      manifest.queryLimitHit = result.queryLimitHit;
      manifest.queries = result.queries.length;
      manifest.events = result.events.length;
      manifest.searchOutcome = result.events.length ? "RECOVERED_INDEX_EVENTS" : "NOT_FOUND_IN_SCOPE";
      manifest.speechEvents = result.events.filter((row) => adapter.speechTypes.includes(row.type)).length;
      if (command === "replay") manifest.cacheSource = path.resolve(o.cache);
      manifest.limit = "No platform total-index count or result-ceiling guarantee. Closure over discovered words does not prove every spoken word was recovered.";
    } else if (command === "ingest") {
      await save(directory, "source.bin", input);
      let text = input.toString("utf8");
      if ([".html", ".htm"].includes(path.extname(o.file).toLowerCase())) {
        text = textOnly(text.replace(/<script\b[^>]*>[\s\S]*?<\/script\s*>|<style\b[^>]*>[\s\S]*?<\/style\s*>/gi, "").replace(/<\/(?:p|div|li|h[1-6])\s*>|<br\s*\/?>/gi, "\n"));
      }
      if (path.extname(o.file).toLowerCase() === ".json") JSON.parse(text);
      await save(directory, "text.txt", text);
      manifest.sourceSha256 = digest(input);
      manifest.limit = "Text import only; captions retain their timestamps. JSON stays structured. HTML conversion is best effort, not browser rendering.";
    } else if (command === "transcribe") {
      const log = [];
      const temporary = await mkdtemp(path.join(tmpdir(), "authorized-audio-"));
      try {
        const wav = path.join(temporary, "audio.wav");
        const probe = (file) => run("ffprobe", ["-v", "error", "-protocol_whitelist", "file,pipe", "-select_streams", "a:0", "-show_entries", "stream=duration:format=duration", "-of", "json", file], log);
        const sourceProbe = JSON.parse(await probe(path.resolve(o.file)));
        if (!sourceProbe.streams?.length) throw new Error("Source has no audio stream");
        const sourceDuration = Number(sourceProbe.streams[0].duration ?? sourceProbe.format?.duration);
        await run("ffmpeg", ["-nostdin", "-hide_banner", "-loglevel", "warning", "-protocol_whitelist", "file,pipe", "-i", path.resolve(o.file), "-map", "0:a:0", "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", wav], log);
        const wavProbe = JSON.parse(await probe(wav));
        const extractedDuration = Number(wavProbe.format?.duration);
        validateDuration(sourceDuration, extractedDuration);
        manifest.duration = { sourceSeconds: sourceDuration, extractedSeconds: extractedDuration };
        await run("whisper-cli", ["-m", path.resolve(o.model), "-f", wav, "-l", "auto", "-otxt", "-osrt", "-ovtt", "-oj", "-of", path.join(directory, "transcript")], log);
        for (const ext of ["txt", "srt", "vtt", "json"]) if (!(await stat(path.join(directory, `transcript.${ext}`))).size) throw new Error(`Missing transcript.${ext}`);
      } finally {
        await save(directory, "transcription.log", Buffer.concat(log));
        await rm(temporary, { recursive: true });
      }
      manifest.sourceSha256 = digest(input);
      manifest.modelSha256 = digest(await readFile(o.model));
      manifest.limit = "Local speech recognition; accuracy and end-to-end speech coverage require human review. No external transcription upload.";
    }
    manifest.status = "complete";
  } catch (error) {
    manifest.status = "failed";
    manifest.error = error.message;
    throw error;
  } finally {
    manifest.finishedAt = new Date().toISOString();
    manifest.requests = client?.requests ?? 0;
    manifest.files = {};
    for (const name of await readdir(directory)) {
      manifest.files[name] = digest(await readFile(path.join(directory, name)));
    }
    await json(directory, "manifest.json", manifest);
  }
  console.log(JSON.stringify({ directory, ...manifest }, null, 2));
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main(process.argv.slice(2)).catch((error) => { console.error(`ERROR: ${error.message}`); process.exitCode = 1; });
}
