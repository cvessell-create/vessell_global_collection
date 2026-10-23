import { DEFAULT_RULES, candidatesFor, validateRuleConfig } from "../password-lab/rules.mjs";

// Candidate-password generators for the cracker. Everything is a lazy generator
// so large wordlists and brute-force spaces stream without buffering. The engine
// enforces global attempt/time limits on top of these.

export const CHARSETS = Object.freeze({
  digit: "0123456789",
  lower: "abcdefghijklmnopqrstuvwxyz",
  upper: "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
  alpha: "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
  alnum: "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
  printable: Array.from({ length: 95 }, (_, i) => String.fromCharCode(0x20 + i)).join(""),
});

// hashcat-style per-position charset tokens.
const HC_SPECIAL = Array.from({ length: 95 }, (_, i) => String.fromCharCode(0x20 + i)).filter((c) => !/[a-zA-Z0-9]/.test(c)).join("");
const HC_TOKENS = Object.freeze({
  l: CHARSETS.lower,
  u: CHARSETS.upper,
  d: CHARSETS.digit,
  s: HC_SPECIAL,
  a: CHARSETS.lower + CHARSETS.upper + CHARSETS.digit + HC_SPECIAL,
});

export function resolveCharset(name) {
  if (CHARSETS[name]) return CHARSETS[name];
  if (typeof name === "string" && name.length && /^[\x20-\x7e]+$/.test(name) && new Set(name).size === name.length) return name;
  throw new Error(`Charset must be a preset (${Object.keys(CHARSETS).join(", ")}) or distinct printable-ASCII characters`);
}

export function* fromLines(text) {
  for (const line of text.split(/\r?\n/)) if (line.length) yield line;
}

export function* withRules(words, ruleConfig = DEFAULT_RULES, policy) {
  const config = validateRuleConfig(ruleConfig);
  for (const word of words) {
    let candidates;
    try {
      candidates = candidatesFor(word, config, policy);
    } catch {
      // Non-ASCII or otherwise unmanglable word: try it verbatim.
      yield word;
      continue;
    }
    for (const candidate of candidates) yield candidate.value;
  }
}

export function* maskCandidates({ charset = "digit", minLength = 1, maxLength = 4 } = {}) {
  const chars = [...resolveCharset(charset)];
  if (!Number.isInteger(minLength) || !Number.isInteger(maxLength) || minLength < 1 || maxLength < minLength || maxLength > 12) {
    throw new Error("Mask lengths must satisfy 1 <= minLength <= maxLength <= 12");
  }
  for (let len = minLength; len <= maxLength; len++) {
    const index = new Array(len).fill(0);
    for (;;) {
      yield index.map((i) => chars[i]).join("");
      let pos = len - 1;
      while (pos >= 0) {
        index[pos] += 1;
        if (index[pos] < chars.length) break;
        index[pos] = 0;
        pos -= 1;
      }
      if (pos < 0) break;
    }
  }
}

export function maskKeyspace({ charset = "digit", minLength = 1, maxLength = 4 } = {}) {
  const size = [...resolveCharset(charset)].length;
  let total = 0;
  for (let len = minLength; len <= maxLength; len++) total += size ** len;
  return total;
}

// hashcat-style masks: each position is ?l ?u ?d ?s ?a, a custom set ?1-?4,
// a literal ?? for '?', or any literal character. Returns per-position charsets.
export function parseHashcatMask(mask, custom = {}) {
  if (typeof mask !== "string" || !mask.length) throw new Error("Mask must be a non-empty string");
  const positions = [];
  for (let i = 0; i < mask.length; i++) {
    if (mask[i] !== "?") { positions.push(mask[i]); continue; }
    const token = mask[++i];
    if (token === undefined) throw new Error("Dangling '?' at end of mask");
    if (token === "?") positions.push("?");
    else if (HC_TOKENS[token]) positions.push(HC_TOKENS[token]);
    else if (custom[token]) positions.push(resolveCharset(custom[token]));
    else throw new Error(`Unknown mask token ?${token}`);
  }
  if (positions.length < 1 || positions.length > 16) throw new Error("Mask must have 1..16 positions");
  for (const set of positions) if (!set.length || /[^\x20-\x7e]/.test(set)) throw new Error("Mask positions must be printable ASCII");
  return positions;
}

export function* perPosition(positions) {
  const sets = positions.map((set) => [...set]);
  const index = new Array(sets.length).fill(0);
  for (;;) {
    yield index.map((value, pos) => sets[pos][value]).join("");
    let pos = sets.length - 1;
    while (pos >= 0) {
      index[pos] += 1;
      if (index[pos] < sets[pos].length) break;
      index[pos] = 0;
      pos -= 1;
    }
    if (pos < 0) break;
  }
}

export function hashcatMaskCandidates(mask, custom = {}) {
  return perPosition(parseHashcatMask(mask, custom));
}

export function hashcatKeyspace(mask, custom = {}) {
  return parseHashcatMask(mask, custom).reduce((total, set) => total * [...set].length, 1);
}

// Build a single candidate generator from CLI-style options.
export function buildCandidates({ wordlistText, rules, policy, mask, hashcatMask, customCharsets } = {}) {
  const generators = [];
  if (wordlistText !== undefined) {
    generators.push(rules ? withRules(fromLines(wordlistText), rules, policy) : fromLines(wordlistText));
  }
  if (mask) generators.push(maskCandidates(mask));
  if (hashcatMask) generators.push(hashcatMaskCandidates(hashcatMask, customCharsets));
  if (!generators.length) throw new Error("Provide a wordlist and/or a mask attack");
  return (function* chained() {
    for (const generator of generators) yield* generator;
  })();
}
