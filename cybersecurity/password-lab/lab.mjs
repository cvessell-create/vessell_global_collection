import { randomBytes, scryptSync, pbkdf2Sync, createHash, timingSafeEqual } from "node:crypto";
import { readFile, writeFile, mkdir, readdir } from "node:fs/promises";
import path from "node:path";
import { performance } from "node:perf_hooks";
import { fileURLToPath } from "node:url";
import { ascii, applicable, measure, transform, validateMasks, validatePolicy } from "./formulas.mjs";
import { DEFAULT_RULES, candidatesFor, validateRuleConfig } from "./rules.mjs";

// Synthetic offline password-cracking lab.
// Every verifier here is created locally from a password the user already knows,
// using one of three self-created hash schemes. The cracker then tries to
// recover that known password from a small dictionary plus bounded mangling
// rules. This demonstrates WHY weak/mangled passwords fall and how salting +
// slow KDFs raise cost. It never touches a real account, a network, a system
// credential store, or an imported third-party hash.

const SCHEMES = Object.freeze({
  // Deliberately weak teaching target: unsalted, fast, one-pass.
  "sha256-weak": {
    salted: false, strength: "weak",
    defaults: {},
    validate() {},
    derive: (password) => createHash("sha256").update(password, "utf8").digest(),
  },
  // Salted, tunable work factor.
  pbkdf2: {
    salted: true, strength: "moderate",
    defaults: { iterations: 120000 },
    validate(params) {
      if (!own(params, ["iterations"]) || !Number.isInteger(params.iterations) || params.iterations < 1000 || params.iterations > 1000000) {
        throw new Error("pbkdf2 requires integer iterations 1000..1000000");
      }
    },
    derive: (password, salt, params) => pbkdf2Sync(password, salt, params.iterations, 32, "sha256"),
  },
  // Salted, memory-hard: the strongest option in the lab.
  scrypt: {
    salted: true, strength: "strong",
    defaults: { N: 16384, r: 8, p: 1 },
    validate(params) {
      if (!own(params, ["N", "r", "p"]) || !isPow2(params.N) || params.N < 1024 || params.N > 32768
          || !Number.isInteger(params.r) || params.r < 1 || params.r > 16
          || !Number.isInteger(params.p) || params.p < 1 || params.p > 4) {
        throw new Error("scrypt requires N power-of-two 1024..32768, r 1..16, p 1..4");
      }
    },
    derive: (password, salt, params) => scryptSync(password, salt, 32, { N: params.N, r: params.r, p: params.p, maxmem: 128 * 1024 * 1024 }),
  },
});

export const SCHEME_NAMES = Object.freeze(Object.keys(SCHEMES));
const root = path.dirname(fileURLToPath(import.meta.url));
const sha = (bytes) => createHash("sha256").update(bytes).digest("hex");

function own(value, keys) {
  return value && typeof value === "object" && !Array.isArray(value)
    && Object.keys(value).sort().join(",") === [...keys].sort().join(",");
}
function isPow2(n) {
  return Number.isInteger(n) && n > 0 && (n & (n - 1)) === 0;
}

export function deriveVerifier(scheme, password, salt, params) {
  ascii(password, "password");
  const spec = SCHEMES[scheme];
  if (!spec) throw new Error(`Unsupported synthetic scheme: ${scheme}`);
  spec.validate(params);
  if (spec.salted && !Buffer.isBuffer(salt)) throw new Error(`${scheme} requires a salt`);
  return spec.derive(password, salt, params).toString("hex");
}

export function createFixture(password, { scheme = "scrypt", params, policy = { case: {}, symbols: {} } } = {}) {
  ascii(password);
  if (password.length < 1 || password.length > 128) throw new Error("Synthetic password length must be 1..128");
  const spec = SCHEMES[scheme];
  if (!spec) throw new Error(`Unsupported synthetic scheme: ${scheme}`);
  validatePolicy(policy);
  const resolvedParams = { ...spec.defaults, ...(params ?? {}) };
  spec.validate(resolvedParams);
  const salt = spec.salted ? randomBytes(16) : null;
  const fixture = {
    version: 2, purpose: "synthetic-local-coursework", scheme, strength: spec.strength,
    params: resolvedParams, verifier: deriveVerifier(scheme, password, salt, resolvedParams), policy,
  };
  if (spec.salted) fixture.salt = salt.toString("hex");
  return fixture;
}

export function validateFixture(fixture) {
  const spec = fixture && typeof fixture === "object" ? SCHEMES[fixture.scheme] : null;
  if (!spec) throw new Error("Unsupported or missing synthetic scheme");
  const keys = ["version", "purpose", "scheme", "strength", "params", "verifier", "policy"];
  if (spec.salted) keys.push("salt");
  if (!own(fixture, keys) || fixture.version !== 2 || fixture.purpose !== "synthetic-local-coursework"
      || fixture.strength !== spec.strength || !/^[0-9a-f]{64}$/.test(fixture.verifier)
      || (spec.salted ? !/^[0-9a-f]{32}$/.test(fixture.salt) : false)) {
    throw new Error("Invalid synthetic fixture for the declared scheme");
  }
  spec.validate(fixture.params);
  validatePolicy(fixture.policy);
  return fixture;
}

export function dictionary(text) {
  ascii(text, "dictionary");
  if (Buffer.byteLength(text) > 1024 * 1024) throw new Error("Dictionary exceeds the 1 MiB educational limit");
  const lines = text.split(/\r?\n/);
  if (lines.at(-1) === "") lines.pop();
  if (!lines.length || lines.some((line) => !line.length || line.length > 128 || /[\x00-\x1f\x7f]/.test(line))) {
    throw new Error("Dictionary requires nonempty printable ASCII lines up to 128 characters");
  }
  return [...new Set(lines)];
}

export function crack(fixture, entries, { rules = DEFAULT_RULES, maxAttempts = 20000 } = {}) {
  validateFixture(fixture);
  const config = validateRuleConfig(rules);
  if (!Number.isInteger(maxAttempts) || maxAttempts < 1 || maxAttempts > 500000) {
    throw new Error("maxAttempts must be an integer 1..500000");
  }
  if (!Array.isArray(entries) || !entries.length) throw new Error("Dictionary is empty");
  for (const entry of entries) {
    if (typeof entry !== "string" || !entry.length || entry.length > 128 || /[^\x20-\x7e]/.test(entry)) throw new Error("Invalid dictionary entry");
  }
  const spec = SCHEMES[fixture.scheme];
  const salt = fixture.salt ? Buffer.from(fixture.salt, "hex") : null;
  const target = Buffer.from(fixture.verifier, "hex");
  const start = performance.now();
  const seen = new Set();
  let limited = false;
  for (const entry of entries) {
    for (const candidate of candidatesFor(entry, config, fixture.policy)) {
      if (seen.has(candidate.value)) continue;
      if (seen.size >= maxAttempts) { limited = true; break; }
      seen.add(candidate.value);
      const digest = spec.derive(candidate.value, salt, fixture.params);
      if (digest.length === target.length && timingSafeEqual(digest, target)) return result("MATCH", candidate);
    }
    if (limited) break;
  }
  return result(limited ? "ATTEMPT_LIMIT" : "NOT_FOUND_IN_DICTIONARY", null);

  function result(outcome, candidate) {
    return {
      outcome, scheme: fixture.scheme, strength: fixture.strength,
      attempts: seen.size, elapsedMs: Number((performance.now() - start).toFixed(3)),
      matchedSyntheticPassword: candidate?.value ?? null,
      matchedBaseWord: candidate?.baseWord ?? null,
      matchedRule: candidate ? `${candidate.rule} / ${candidate.affix}` : null,
      maxAttempts, baseForms: config.baseForms,
      meaning: "Recovery of a self-created synthetic verifier with bounded local rules; not entropy, real-world cracking resistance, or a security certification.",
    };
  }
}

// A small corpus of DISTINCT synthetic passwords, each created locally, to show
// the cracker working "against all other passwords" within the lab's bounds.
export function corpus() {
  return [
    { label: "weak-fast-mangled", scheme: "sha256-weak", password: "Summer2025!", dictionary: ["summer", "autumn"], note: "Unsalted fast hash + capitalize + year + symbol." },
    { label: "leetspeak", scheme: "pbkdf2", params: { iterations: 4096 }, password: "p@$$w0rd", dictionary: ["password", "letmein"], note: "Common leetspeak substitution of a dictionary word." },
    { label: "reversed", scheme: "pbkdf2", params: { iterations: 4096 }, password: "nimda!", dictionary: ["admin"], note: "Reversed word plus a trailing symbol." },
    { label: "owner-case-symbol-policy", scheme: "scrypt", password: transform("Alp0$N@tL1ght", { case: { 9: 0 }, symbols: { 5: "%", 7: "#" } }), policy: { case: { 9: 0 }, symbols: { 5: "%", 7: "#" } }, dictionary: ["sunflower", "Alp0$N@tL1ght", "coffee"], note: "Owner's 1-based ASCII case/symbol transform." },
    { label: "strong-unrecovered", scheme: "scrypt", password: randomBytes(16).toString("base64url"), dictionary: ["password"], note: "Random high-entropy synthetic password the rules deliberately cannot reach: honest miss." },
  ];
}

export const HELP = `Synthetic offline password-cracking lab
  node lab.mjs demo --out NEW_DIRECTORY
  node lab.mjs run --fixture LOCAL_JSON --dictionary LOCAL_TXT [--rules LOCAL_JSON] [--max-attempts N] --out NEW_DIRECTORY
Schemes (self-created only): ${SCHEME_NAMES.join(", ")}.
demo builds a corpus of distinct synthetic passwords and cracks each with bounded rules (including an honest miss).
run cracks one self-created fixture with a local dictionary and optional rule config.
No URLs, account logins, hash-dump importer, external dictionary downloads or production credentials.
`;

export function args(argv) {
  const [command, ...rest] = argv;
  if (!command || command === "--help") return { command: "help", options: {} };
  const names = command === "demo" ? ["out"]
    : command === "run" ? ["fixture", "dictionary", "rules", "max-attempts", "out"] : null;
  if (!names) throw new Error("Expected demo or run");
  const options = {};
  for (let i = 0; i < rest.length; i += 2) {
    const name = rest[i].slice(2);
    if (!rest[i].startsWith("--") || !names.includes(name) || !rest[i + 1] || rest[i + 1].startsWith("--") || Object.hasOwn(options, name)) {
      throw new Error(`Invalid/duplicate option: ${rest[i]}`);
    }
    options[name] = rest[i + 1];
  }
  if (!options.out) throw new Error("--out NEW_DIRECTORY is required");
  if (command === "run" && (!options.fixture || !options.dictionary)) throw new Error("--fixture and --dictionary are required");
  return { command, options };
}

export async function main(argv) {
  const { command, options: o } = args(argv);
  if (command === "help") { console.log(HELP); return; }
  const directory = path.resolve(o.out);
  await mkdir(path.dirname(directory), { recursive: true });
  await mkdir(directory, { mode: 0o700 });
  const save = (name, data) => writeFile(path.join(directory, name), `${JSON.stringify(data, null, 2)}\n`, { flag: "wx", mode: 0o600 });
  const manifest = { version: 2, command, startedAt: new Date().toISOString(), status: "running", syntheticOnly: true, networkRequests: 0 };
  try {
    if (command === "demo") {
      const results = [];
      for (const item of corpus()) {
        const fixture = createFixture(item.password, { scheme: item.scheme, params: item.params, policy: item.policy });
        const report = crack(fixture, dictionary(`${item.dictionary.join("\n")}\n`));
        results.push({ label: item.label, note: item.note, scheme: item.scheme, outcome: report.outcome, matchedSyntheticPassword: report.matchedSyntheticPassword, matchedRule: report.matchedRule, attempts: report.attempts, elapsedMs: report.elapsedMs });
      }
      const summary = { cracked: results.filter((r) => r.outcome === "MATCH").length, total: results.length };
      await save("results.json", { summary, cases: results, transformExample: measure("Alp0$N@tL1ght", { case: { 9: 0 }, symbols: { 5: "%", 7: "#" } }) });
      manifest.status = "complete";
      manifest.result = { summary, cases: results };
    } else {
      const fixture = validateFixture(JSON.parse(await readFile(o.fixture, "utf8")));
      const text = await readFile(o.dictionary, "utf8");
      const entries = dictionary(text);
      const rules = o.rules ? validateRuleConfig(JSON.parse(await readFile(o.rules, "utf8"))) : DEFAULT_RULES;
      const maxAttempts = o["max-attempts"] === undefined ? 20000 : Number(o["max-attempts"]);
      const report = crack(fixture, entries, { rules, maxAttempts });
      await save("fixture.json", fixture);
      await writeFile(path.join(directory, "dictionary.txt"), text, { flag: "wx", mode: 0o600 });
      await save("rules.json", rules);
      await save("results.json", { result: report });
      manifest.status = "complete";
      manifest.result = report;
    }
  } catch (error) {
    manifest.status = "failed";
    manifest.error = error.message;
    throw error;
  } finally {
    manifest.finishedAt = new Date().toISOString();
    manifest.files = {};
    for (const file of await readdir(directory)) manifest.files[file] = sha(await readFile(path.join(directory, file)));
    manifest.sourceFiles = {};
    for (const file of ["lab.mjs", "formulas.mjs", "rules.mjs"]) manifest.sourceFiles[file] = sha(await readFile(path.join(root, file)));
    await save("manifest.json", manifest);
  }
  console.log(JSON.stringify({ directory, ...manifest }, null, 2));
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main(process.argv.slice(2)).catch((error) => { console.error(`ERROR: ${error.message}`); process.exitCode = 1; });
}
