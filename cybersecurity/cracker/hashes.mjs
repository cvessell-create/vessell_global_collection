import { createHash, pbkdf2Sync, scryptSync } from "node:crypto";
import { ntlm } from "./md4.mjs";

// Registry of real hash/KDF algorithms the cracker can target. Fast unsalted
// hashes (md5/sha-family/ntlm) are the common "dumped hash" formats; pbkdf2 and
// scrypt are salted, slow KDFs that show why proper password storage resists
// cracking. A password is always passed as a UTF-8/UTF-16LE string the user
// supplies; nothing here reaches a network or a real credential store.

const fast = (nodeName) => (password) => createHash(nodeName).update(password, "utf8").digest("hex");

// Native bcrypt/argon2 are optional and lazily loaded so the rest of the tool
// works even if they are not installed. Call ensureReady(name) before cracking.
const native = { bcrypt: null, argon2: null };
async function loadNative(name) {
  if (native[name]) return native[name];
  try {
    native[name] = (await import(name)).default ?? (await import(name));
  } catch (error) {
    throw new Error(`Algorithm ${name} needs the native '${name}' package: ${error.message.split("\n")[0]}`);
  }
  return native[name];
}

export const ALGORITHMS = Object.freeze({
  md5: { kind: "fast", targetKind: "hex", salted: false, hexLength: 32, hex: fast("md5") },
  sha1: { kind: "fast", targetKind: "hex", salted: false, hexLength: 40, hex: fast("sha1") },
  sha224: { kind: "fast", targetKind: "hex", salted: false, hexLength: 56, hex: fast("sha224") },
  sha256: { kind: "fast", targetKind: "hex", salted: false, hexLength: 64, hex: fast("sha256") },
  sha384: { kind: "fast", targetKind: "hex", salted: false, hexLength: 96, hex: fast("sha384") },
  sha512: { kind: "fast", targetKind: "hex", salted: false, hexLength: 128, hex: fast("sha512") },
  ntlm: { kind: "fast", targetKind: "hex", salted: false, hexLength: 32, hex: (password) => ntlm(password) },
  pbkdf2: {
    kind: "kdf", targetKind: "hex", salted: true,
    defaults: { iterations: 100000, keyLength: 32, digest: "sha256" },
    validate(params) {
      if (!Number.isInteger(params.iterations) || params.iterations < 1 || params.iterations > 10000000) throw new Error("pbkdf2 iterations must be 1..10000000");
      if (!Number.isInteger(params.keyLength) || params.keyLength < 16 || params.keyLength > 64) throw new Error("pbkdf2 keyLength must be 16..64");
      if (!["sha1", "sha256", "sha512"].includes(params.digest)) throw new Error("pbkdf2 digest must be sha1/sha256/sha512");
    },
    hex: (password, salt, params) => pbkdf2Sync(password, salt, params.iterations, params.keyLength, params.digest).toString("hex"),
  },
  scrypt: {
    kind: "kdf", targetKind: "hex", salted: true,
    defaults: { N: 16384, r: 8, p: 1, keyLength: 32 },
    validate(params) {
      const pow2 = Number.isInteger(params.N) && params.N > 1 && (params.N & (params.N - 1)) === 0;
      if (!pow2 || params.N < 1024 || params.N > 1048576) throw new Error("scrypt N must be a power of two 1024..1048576");
      if (!Number.isInteger(params.r) || params.r < 1 || params.r > 32) throw new Error("scrypt r must be 1..32");
      if (!Number.isInteger(params.p) || params.p < 1 || params.p > 16) throw new Error("scrypt p must be 1..16");
      if (!Number.isInteger(params.keyLength) || params.keyLength < 16 || params.keyLength > 64) throw new Error("scrypt keyLength must be 16..64");
    },
    hex: (password, salt, params) => scryptSync(password, salt, params.keyLength, { N: params.N, r: params.r, p: params.p, maxmem: 512 * 1024 * 1024 }).toString("hex"),
  },
  bcrypt: {
    kind: "encoded", targetKind: "encoded", async: false,
    detect: (value) => /^\$2[abxy]\$\d{2}\$[./A-Za-z0-9]{53}$/.test(value),
    load: () => loadNative("bcrypt"),
    verify: (candidate, encoded) => native.bcrypt.compareSync(candidate, encoded),
    makeHash: (password, { rounds = 10 } = {}) => native.bcrypt.hashSync(password, rounds),
  },
  argon2: {
    kind: "encoded", targetKind: "encoded", async: true,
    detect: (value) => /^\$argon2(id|i|d)\$v=\d+\$[mtp]=\d+(,[mtp]=\d+)*\$[./A-Za-z0-9+]+\$[./A-Za-z0-9+]+$/.test(value),
    load: () => loadNative("argon2"),
    verify: (candidate, encoded) => native.argon2.verify(encoded, candidate),
    makeHash: (password, options = {}) => native.argon2.hash(password, options),
  },
});

export async function ensureReady(name) {
  const spec = getAlgorithm(name);
  if (spec.load) await spec.load();
  return spec;
}

export const ALGORITHM_NAMES = Object.freeze(Object.keys(ALGORITHMS));

export function getAlgorithm(name) {
  const spec = ALGORITHMS[name];
  if (!spec) throw new Error(`Unknown algorithm: ${name}. Known: ${ALGORITHM_NAMES.join(", ")}`);
  return spec;
}

export function resolveParams(name, overrides = {}) {
  const spec = getAlgorithm(name);
  if (spec.kind !== "kdf") return undefined;
  const params = { ...spec.defaults, ...overrides };
  spec.validate(params);
  return params;
}

export function normalizeHash(hash) {
  if (typeof hash !== "string") throw new Error("Hash must be a string");
  const hex = hash.trim().toLowerCase();
  if (!/^[0-9a-f]+$/.test(hex) || hex.length % 2 !== 0) throw new Error(`Not a hex hash: ${hash}`);
  return hex;
}

// Suggest candidate algorithms for an unlabeled digest/encoded hash.
export function identify(hash) {
  const raw = String(hash).trim();
  for (const name of ["bcrypt", "argon2"]) {
    if (ALGORITHMS[name].detect(raw)) return { format: "encoded", candidates: [name], note: `Self-contained ${name} hash; salt and cost are embedded.` };
  }
  const hex = normalizeHash(raw);
  const matches = ALGORITHM_NAMES.filter((name) => ALGORITHMS[name].targetKind === "hex" && ALGORITHMS[name].kind === "fast" && ALGORITHMS[name].hexLength === hex.length);
  return { format: "hex", length: hex.length, candidates: matches, note: matches.length > 1 ? "Ambiguous by length alone; try each candidate." : matches.length ? "" : "No fast-hash algorithm matches this length; may be salted/KDF or truncated." };
}
