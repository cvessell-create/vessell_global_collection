// Offline hash-cracking engine and CLI. This tool recovers passwords ONLY from
// hashes the operator created or is explicitly authorized to test. It never
// reaches a network, never reads a live credential store, and requires an
// explicit --authorized flag before it will run. It is a learning/portfolio
// tool in the spirit of John the Ripper / hashcat, not a system attack tool.

import { createHash } from "node:crypto";
import { realpathSync } from "node:fs";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { performance } from "node:perf_hooks";
import path from "node:path";

import { ALGORITHMS, ensureReady, getAlgorithm, identify, normalizeHash, resolveParams } from "./hashes.mjs";
import { buildCandidates, hashcatKeyspace, maskKeyspace, resolveCharset } from "./attacks.mjs";
import { DEFAULT_RULES, validateRuleConfig } from "../password-lab/rules.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));

// --- Guardrails ------------------------------------------------------------

// Paths that look like real system credential stores are refused outright, even
// with --authorized. The lab only operates on hashes the operator produced.
const CREDENTIAL_STORES = [
  /(^|\/)etc\/(shadow|master\.passwd|gshadow|passwd-)/i,
  /\/private\/etc\/(master\.passwd|shadow)/i,
  /\.keychain(-db)?$/i,
  /\/Keychains?\//i,
  /ntds\.dit$/i,
  /(^|\/)SAM$/,
  /(^|\/)SECURITY$/,
];

export function assertSafePath(target) {
  const resolved = path.resolve(target);
  let realPath = resolved;
  let candidate = resolved;
  const suffix = [];
  while (true) {
    try {
      realPath = path.join(realpathSync.native(candidate), ...suffix);
      break;
    } catch (error) {
      if (error.code !== "ENOENT" && error.code !== "ENOTDIR") throw error;
      const parent = path.dirname(candidate);
      if (parent === candidate) throw error;
      suffix.unshift(path.basename(candidate));
      candidate = parent;
    }
  }
  for (const pattern of CREDENTIAL_STORES) {
    if (pattern.test(target) || pattern.test(resolved) || pattern.test(realPath)) {
      throw new Error(`Refusing to read a system credential store: ${target}`);
    }
  }
  return resolved;
}

export function assertAuthorized(options) {
  if (!options || options.authorized !== true) {
    throw new Error(
      "Authorization required: pass --authorized to confirm you own or are explicitly permitted to test these hashes.",
    );
  }
}

// --- Core engine -----------------------------------------------------------

function keyOf(algorithm, target) {
  return algorithm.targetKind === "encoded" ? target.encoded : target.hash;
}

function prepareTargets(algorithm, targets) {
  const prepared = targets.map((target) => ({ ...target, key: keyOf(algorithm, target) }));
  const map = new Map();
  for (const target of prepared) {
    if (target.key === undefined) throw new Error("Target is missing its hash/encoded value");
    if (map.has(target.key)) throw new Error(`Duplicate target hash: ${target.key}`);
    map.set(target.key, target);
  }
  return map;
}

function buildReport(algorithm, total, cracked, remaining, position, skip, startedAt, stopped) {
  const skipped = Math.min(skip, position);
  const attempts = position - skipped;
  const elapsedMs = performance.now() - startedAt;
  const hashesPerSecond = elapsedMs > 0 ? Math.round(attempts / (elapsedMs / 1000)) : 0;
  const remainingTargets = [...remaining.values()];
  return {
    cracked,
    uncracked: remainingTargets.map((t) => t.key),
    remainingTargets,
    attempts,
    position,
    skipped,
    elapsedMs: Math.round(elapsedMs),
    hashesPerSecond,
    stopped,
    total,
    crackedCount: cracked.length,
    meaning:
      stopped === "allCracked"
        ? "All supplied hashes were recovered."
        : stopped === "exhausted"
          ? "Candidate space finished; remaining hashes resisted this attack."
          : "Stopped early at a configured limit; remaining hashes are not necessarily uncrackable.",
  };
}

function validCandidate(candidate) {
  return typeof candidate === "string" && candidate.length > 0 && candidate.length <= 256;
}

function matchHex(algorithm, candidate, target, params) {
  return algorithm.hex(candidate, target.salt ?? undefined, params) === target.hash;
}

// Synchronous engine: fast unsalted hashes (digest-map fast path), salted hex
// KDFs, and synchronous encoded verifiers (bcrypt). NOT for async algorithms.
export function crackTargets({
  algorithm,
  params,
  targets,
  candidates,
  maxCandidates = 0,
  timeLimitMs = 0,
  skip = 0,
  checkpointEvery = 0,
  onCheckpoint,
}) {
  if (algorithm.async) throw new Error("Use crackTargetsAsync for asynchronous algorithms (argon2).");
  const remaining = prepareTargets(algorithm, targets);
  const total = remaining.size;
  const useFastMap = algorithm.targetKind === "hex" && !algorithm.salted;
  const startedAt = performance.now();
  const cracked = [];
  let position = 0;
  let stopped = "exhausted";

  for (const candidate of candidates) {
    if (remaining.size === 0) break;
    if (!validCandidate(candidate)) continue;
    position += 1;
    if (position <= skip) continue;
    if (maxCandidates && position - skip > maxCandidates) {
      position -= 1;
      stopped = "maxCandidates";
      break;
    }
    if (timeLimitMs && performance.now() - startedAt >= timeLimitMs) {
      position -= 1;
      stopped = "timeLimit";
      break;
    }
    if (useFastMap) {
      const hit = remaining.get(algorithm.hex(candidate));
      if (hit) {
        cracked.push({ id: hit.id, key: hit.key, password: candidate });
        remaining.delete(hit.key);
      }
    } else {
      for (const target of [...remaining.values()]) {
        const ok =
          algorithm.targetKind === "encoded"
            ? algorithm.verify(candidate, target.encoded)
            : matchHex(algorithm, candidate, target, params);
        if (ok) {
          cracked.push({ id: target.id, key: target.key, password: candidate });
          remaining.delete(target.key);
        }
      }
    }
    if (checkpointEvery && onCheckpoint && (position - skip) % checkpointEvery === 0) {
      onCheckpoint({ position, cracked: [...cracked], remaining: [...remaining.values()] });
    }
  }

  if (remaining.size === 0) stopped = "allCracked";
  return buildReport(algorithm, total, cracked, remaining, position, skip, startedAt, stopped);
}

// Asynchronous engine: encoded verifiers whose verify() returns a promise
// (argon2). One await per candidate/target; kept separate so the hot sync path
// for fast hashes never pays microtask overhead over millions of iterations.
export async function crackTargetsAsync({
  algorithm,
  params,
  targets,
  candidates,
  maxCandidates = 0,
  timeLimitMs = 0,
  skip = 0,
  checkpointEvery = 0,
  onCheckpoint,
}) {
  const remaining = prepareTargets(algorithm, targets);
  const total = remaining.size;
  const startedAt = performance.now();
  const cracked = [];
  let position = 0;
  let stopped = "exhausted";

  for (const candidate of candidates) {
    if (remaining.size === 0) break;
    if (!validCandidate(candidate)) continue;
    position += 1;
    if (position <= skip) continue;
    if (maxCandidates && position - skip > maxCandidates) {
      position -= 1;
      stopped = "maxCandidates";
      break;
    }
    if (timeLimitMs && performance.now() - startedAt >= timeLimitMs) {
      position -= 1;
      stopped = "timeLimit";
      break;
    }
    for (const target of [...remaining.values()]) {
      const ok =
        algorithm.targetKind === "encoded"
          ? await algorithm.verify(candidate, target.encoded)
          : matchHex(algorithm, candidate, target, params);
      if (ok) {
        cracked.push({ id: target.id, key: target.key, password: candidate });
        remaining.delete(target.key);
      }
    }
    if (checkpointEvery && onCheckpoint && (position - skip) % checkpointEvery === 0) {
      onCheckpoint({ position, cracked: [...cracked], remaining: [...remaining.values()] });
    }
  }

  if (remaining.size === 0) stopped = "allCracked";
  return buildReport(algorithm, total, cracked, remaining, position, skip, startedAt, stopped);
}

// --- CLI argument parsing --------------------------------------------------

const COMMANDS = new Set(["help", "crack", "identify", "benchmark"]);
const BOOLEAN_FLAGS = new Set(["authorized", "rules", "mask"]);

export function args(argv) {
  const [command, ...rest] = argv;
  if (!command || !COMMANDS.has(command)) {
    throw new Error(`Unknown command: ${command ?? "(none)"}. Use one of: ${[...COMMANDS].join(", ")}`);
  }
  const options = {};
  for (let i = 0; i < rest.length; i++) {
    const token = rest[i];
    if (!token.startsWith("--")) throw new Error(`Unexpected argument: ${token}`);
    const key = token.slice(2);
    if (!key) throw new Error("Empty flag '--'");
    if (key in options) throw new Error(`Duplicate flag --${key}`);
    if (BOOLEAN_FLAGS.has(key)) {
      options[key] = true;
      continue;
    }
    const value = rest[i + 1];
    if (value === undefined || value.startsWith("--")) throw new Error(`Flag --${key} needs a value`);
    options[key] = value;
    i += 1;
  }
  return { command, options };
}

// --- CLI helpers -----------------------------------------------------------

function intOpt(options, key, fallback) {
  if (options[key] === undefined) return fallback;
  const value = Number(options[key]);
  if (!Number.isInteger(value)) throw new Error(`--${key} must be an integer`);
  return value;
}

function numberOpt(options, key, fallback) {
  if (options[key] === undefined) return fallback;
  const value = Number(options[key]);
  if (!Number.isFinite(value)) throw new Error(`--${key} must be a number`);
  return value;
}

function buildParams(algoName, options) {
  const spec = getAlgorithm(algoName);
  if (spec.kind !== "kdf") return undefined;
  const overrides = {};
  if (algoName === "pbkdf2") {
    if (options.iterations !== undefined) overrides.iterations = intOpt(options, "iterations");
    if (options["key-length"] !== undefined) overrides.keyLength = intOpt(options, "key-length");
    if (options.digest !== undefined) overrides.digest = options.digest;
  } else if (algoName === "scrypt") {
    if (options.N !== undefined) overrides.N = intOpt(options, "N");
    if (options.r !== undefined) overrides.r = intOpt(options, "r");
    if (options.p !== undefined) overrides.p = intOpt(options, "p");
    if (options["key-length"] !== undefined) overrides.keyLength = intOpt(options, "key-length");
  }
  return resolveParams(algoName, overrides);
}

async function readTargetLines(options) {
  const lines = [];
  if (options["hash-file"]) {
    const text = await readFile(assertSafePath(options["hash-file"]), "utf8");
    for (const line of text.split(/\r?\n/)) {
      const trimmed = line.trim();
      if (trimmed && !trimmed.startsWith("#")) lines.push(trimmed);
    }
  }
  if (options.hash) lines.push(options.hash.trim());
  if (!lines.length) throw new Error("Provide --hash or --hash-file with at least one target.");
  return lines;
}

async function buildTargets(algoName, options) {
  const spec = getAlgorithm(algoName);
  const lines = await readTargetLines(options);
  const targets = [];
  if (spec.targetKind === "encoded") {
    lines.forEach((line, index) => {
      if (!spec.detect(line)) throw new Error(`Not a valid ${algoName} hash: ${line}`);
      targets.push({ id: `target-${index + 1}`, encoded: line });
    });
    return targets;
  }
  const fallbackSalt = options.salt ? Buffer.from(options.salt, "hex") : null;
  lines.forEach((line, index) => {
    let hashPart = line;
    let salt = fallbackSalt;
    if (spec.salted && line.includes(":")) {
      const [h, s] = line.split(":");
      hashPart = h;
      salt = Buffer.from(s, "hex");
    }
    const hash = normalizeHash(hashPart);
    if (spec.hexLength && hash.length !== spec.hexLength) {
      throw new Error(`${algoName} hash must be ${spec.hexLength} hex chars; got ${hash.length}`);
    }
    if (spec.salted && (!salt || salt.length === 0)) {
      throw new Error(`${algoName} is salted: supply the salt as hash:saltHex or via --salt`);
    }
    targets.push({ id: `target-${index + 1}`, hash, salt });
  });
  return targets;
}

function buildMaskOptions(options) {
  const charset = options.charset ?? "digit";
  resolveCharset(charset);
  return {
    charset,
    minLength: intOpt(options, "min-len", 1),
    maxLength: intOpt(options, "max-len", 4),
  };
}

function collectCustomCharsets(options) {
  const custom = {};
  for (const n of ["1", "2", "3", "4"]) {
    const value = options[`custom-charset${n}`];
    if (value !== undefined) custom[n] = value;
  }
  return Object.keys(custom).length ? custom : undefined;
}

async function buildAttack(options) {
  const attack = {};
  if (options.wordlist) {
    attack.wordlistText = await readFile(assertSafePath(options.wordlist), "utf8");
    if (options.rules || options["rules-file"]) {
      const config = options["rules-file"]
        ? JSON.parse(await readFile(assertSafePath(options["rules-file"]), "utf8"))
        : DEFAULT_RULES;
      attack.rules = validateRuleConfig(config);
    }
  }
  if (options.mask) attack.mask = buildMaskOptions(options);
  if (options["hashcat-mask"]) {
    attack.hashcatMask = options["hashcat-mask"];
    attack.customCharsets = collectCustomCharsets(options);
  }
  if (attack.wordlistText === undefined && !attack.mask && !attack.hashcatMask) {
    throw new Error("Provide an attack: --wordlist (optionally --rules), --mask, and/or --hashcat-mask.");
  }
  return attack;
}

function sha256hex(data) {
  return createHash("sha256").update(data).digest("hex");
}

function attackFingerprint(algoName, params, attack) {
  const basis = {
    algo: algoName,
    params: params ?? null,
    wordlistSha: attack.wordlistText !== undefined ? sha256hex(attack.wordlistText) : null,
    rules: attack.rules ?? null,
    mask: attack.mask ?? null,
    hashcatMask: attack.hashcatMask ?? null,
    customCharsets: attack.customCharsets ?? null,
  };
  return sha256hex(JSON.stringify(basis));
}

function attackSummary(attack) {
  return {
    wordlist: attack.wordlistText !== undefined,
    rules: Boolean(attack.rules),
    mask: attack.mask ?? null,
    hashcatMask: attack.hashcatMask ?? null,
  };
}

function serializeTarget(target) {
  if (target.encoded !== undefined) return { id: target.id, encoded: target.encoded };
  return { id: target.id, hash: target.hash, salt: target.salt ? Buffer.from(target.salt).toString("hex") : null };
}

function deserializeTarget(row) {
  if (row.encoded !== undefined) return { id: row.id, encoded: row.encoded };
  return { id: row.id, hash: row.hash, salt: row.salt ? Buffer.from(row.salt, "hex") : null };
}

async function sourceHashes() {
  const files = ["cracker.mjs", "hashes.mjs", "attacks.mjs", "md4.mjs"];
  const out = {};
  for (const file of files) {
    try {
      out[file] = sha256hex(await readFile(path.join(HERE, file)));
    } catch {
      // Ignore a missing optional source file.
    }
  }
  return out;
}

// --- Commands --------------------------------------------------------------

function identifyCommand(options) {
  if (!options.hash) throw new Error("identify needs --hash <digest-or-encoded-hash>");
  return identify(options.hash);
}

function encodedMakeOptions(algoName, options) {
  if (algoName === "bcrypt") return { rounds: intOpt(options, "rounds", 8) };
  return {}; // argon2 defaults are fine for a benchmark
}

async function benchmarkCommand(options) {
  if (!options.algo) throw new Error("benchmark needs --algo");
  const spec = await ensureReady(options.algo);
  const seconds = Math.min(Math.max(numberOpt(options, "seconds", 1), 0.05), 10);
  const limitMs = seconds * 1000;
  const sample = "benchmark-sample";
  const params = spec.kind === "kdf" ? buildParams(options.algo, options) : undefined;
  const salt = Buffer.alloc(16, 7);

  let encoded;
  if (spec.targetKind === "encoded") {
    encoded = spec.async
      ? await spec.makeHash(sample, encodedMakeOptions(options.algo, options))
      : spec.makeHash(sample, encodedMakeOptions(options.algo, options));
  }

  const startedAt = performance.now();
  let hashes = 0;
  if (spec.targetKind === "encoded") {
    while (performance.now() - startedAt < limitMs) {
      if (spec.async) await spec.verify(sample, encoded);
      else spec.verify(sample, encoded);
      hashes += 1;
    }
  } else {
    const batch = spec.kind === "kdf" ? 1 : 2000;
    while (performance.now() - startedAt < limitMs) {
      for (let i = 0; i < batch; i++) {
        if (spec.salted) spec.hex(sample, salt, params);
        else spec.hex(sample);
      }
      hashes += batch;
    }
  }
  const elapsedMs = performance.now() - startedAt;
  return {
    command: "benchmark",
    algo: options.algo,
    seconds: Math.round(elapsedMs) / 1000,
    hashes,
    hashesPerSecond: Math.round(hashes / (elapsedMs / 1000)),
    networkRequests: 0,
  };
}

async function crackCommand(options) {
  assertAuthorized(options);

  let algoName;
  let params;
  let attack;
  let targets;
  let skip = 0;
  let priorCracked = [];
  let fingerprint;

  if (options.resume) {
    const checkpointPath = assertSafePath(options.resume);
    const checkpoint = JSON.parse(await readFile(checkpointPath, "utf8"));
    algoName = checkpoint.algo;
    params = checkpoint.params ?? undefined;
    await ensureReady(algoName);
    attack = await buildAttack(options);
    fingerprint = attackFingerprint(algoName, params, attack);
    if (fingerprint !== checkpoint.attackFingerprint) {
      throw new Error("Resume inputs do not match the checkpoint (algorithm, wordlist, rules or mask changed).");
    }
    targets = checkpoint.remaining.map(deserializeTarget);
    priorCracked = checkpoint.cracked ?? [];
    skip = checkpoint.position ?? 0;
  } else {
    if (!options.algo) throw new Error("crack needs --algo");
    algoName = options.algo;
    await ensureReady(algoName);
    params = buildParams(algoName, options);
    targets = await buildTargets(algoName, options);
    attack = await buildAttack(options);
    fingerprint = attackFingerprint(algoName, params, attack);
  }

  const algorithm = getAlgorithm(algoName);
  const maxCandidates = intOpt(options, "max-candidates", 10000000);
  const timeLimitMs = Math.round(numberOpt(options, "time-limit", 120) * 1000);
  const checkpointEvery = intOpt(options, "checkpoint-interval", 0);
  const outDir = options.out ? assertSafePath(options.out) : null;

  if (checkpointEvery < 0) throw new Error("--checkpoint-interval must be >= 0");
  if (checkpointEvery > 0 && !outDir) throw new Error("--checkpoint-interval needs --out to store checkpoint.json");

  const makeCheckpoint = (snapshot) => ({
    version: 1,
    algo: algoName,
    params: params ?? null,
    attackFingerprint: fingerprint,
    position: snapshot.position,
    cracked: [...priorCracked, ...snapshot.cracked],
    remaining: snapshot.remaining.map(serializeTarget),
    createdAt: new Date().toISOString(),
  });

  let onCheckpoint;
  if (checkpointEvery > 0 && outDir) {
    await mkdir(outDir, { recursive: true });
    onCheckpoint = async (snapshot) => {
      await writeFile(path.join(outDir, "checkpoint.json"), JSON.stringify(makeCheckpoint(snapshot), null, 2), {
        mode: 0o600,
      });
    };
  }

  const candidates = buildCandidates(attack);
  const engineArgs = { algorithm, params, targets, candidates, maxCandidates, timeLimitMs, skip, checkpointEvery, onCheckpoint };
  const report = algorithm.async ? await crackTargetsAsync(engineArgs) : crackTargets(engineArgs);

  const mergedCracked = [...priorCracked, ...report.cracked];
  const output = {
    command: "crack",
    algo: algoName,
    params: params ?? null,
    attack: attackSummary(attack),
    authorizedUse: true,
    networkRequests: 0,
    ...report,
    cracked: mergedCracked,
    crackedCount: mergedCracked.length,
    resumedFrom: options.resume ?? null,
  };
  if (attack.mask) output.maskKeyspace = maskKeyspace(attack.mask);
  if (attack.hashcatMask) output.hashcatMaskKeyspace = hashcatKeyspace(attack.hashcatMask, attack.customCharsets);

  if (outDir) {
    await mkdir(outDir, { recursive: true });
    await writeFile(path.join(outDir, "results.json"), JSON.stringify(output, null, 2), { mode: 0o600 });
    const manifest = {
      command: "crack",
      algo: algoName,
      createdAt: new Date().toISOString(),
      authorizedUse: true,
      networkRequests: 0,
      attackFingerprint: fingerprint,
      sourceFiles: await sourceHashes(),
    };
    await writeFile(path.join(outDir, "manifest.json"), JSON.stringify(manifest, null, 2), { mode: 0o600 });
    // Leave a resumable checkpoint if we stopped before exhausting the space.
    if (report.stopped !== "allCracked" && report.remainingTargets.length) {
      await writeFile(
        path.join(outDir, "checkpoint.json"),
        JSON.stringify(makeCheckpoint({ position: report.position, cracked: report.cracked, remaining: report.remainingTargets }), null, 2),
        { mode: 0o600 },
      );
    }
  }

  // Drop the heavy remaining-target objects from the returned/printed value.
  delete output.remainingTargets;
  return output;
}

const HELP = `cracker — offline hash-cracking lab (authorized use only)

USAGE
  node cracker.mjs <command> [options]

COMMANDS
  crack       Recover passwords for hashes you own or are authorized to test
  identify    Guess the algorithm(s) for an unlabeled hash
  benchmark   Measure candidate throughput for an algorithm
  help        Show this help

CRACK OPTIONS
  --authorized              REQUIRED. Confirms you own/are permitted to test these hashes
  --algo <name>             ${ALGORITHMS ? Object.keys(ALGORITHMS).join(", ") : ""}
  --hash <value>            A single target hash (hex, or encoded $2.../$argon2...)
  --hash-file <path>        File of targets, one per line (hex may be hash:saltHex)
  --salt <hex>              Salt for salted hex KDFs (if not inline)
  --wordlist <path>         Dictionary file, one candidate per line
  --rules                   Apply the password-lab mangling rules to the wordlist
  --rules-file <path>       JSON rule config (overrides --rules defaults)
  --mask                    Brute-force with --charset/--min-len/--max-len
  --charset <name|chars>    digit|lower|upper|alpha|alnum|printable or literal set
  --min-len / --max-len     Mask length bounds (1..12)
  --hashcat-mask <mask>     hashcat-style mask, e.g. ?u?l?l?l?d?d (?l?u?d?s?a ?1-?4)
  --custom-charset1..4 <s>  Custom sets referenced as ?1..?4 in --hashcat-mask
  --max-candidates <n>      Stop after n attempts (default 10000000)
  --time-limit <seconds>    Stop after N seconds (default 120)
  --checkpoint-interval <n> Write out/checkpoint.json every n attempts (needs --out)
  --resume <checkpoint>     Resume from a checkpoint.json (re-supply the same attack flags)
  --out <dir>               Save results.json, manifest.json and checkpoint.json

This tool makes no network requests and refuses system credential stores.
`;

export async function main(argv) {
  const { command, options } = args(argv);
  if (command === "help") {
    process.stdout.write(HELP);
    return { command: "help" };
  }
  if (command === "identify") return identifyCommand(options);
  if (command === "benchmark") return benchmarkCommand(options);
  return crackCommand(options);
}

if (import.meta.url === `file://${process.argv[1]}`) {
  main(process.argv.slice(2))
    .then((result) => {
      if (result && result.command !== "help") process.stdout.write(`${JSON.stringify(result, null, 2)}\n`);
    })
    .catch((error) => {
      process.stderr.write(`${error.message}\n`);
      process.exitCode = 1;
    });
}
