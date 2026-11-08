import { ascii, applicable, transform, validatePolicy } from "./formulas.mjs";

// Rule-based candidate generation for the synthetic offline lab.
// A candidate is  prefix + baseVariant(word) + suffix , composed so that the
// cracker can recover common human mangling (capitalize + year + symbol,
// leetspeak, reversal) and the owner's 1-based case/symbol policy transform.
// Every stage is bounded, deterministic and printable-ASCII only. Nothing here
// reaches a network, a real account or an imported credential store.

export const BASE_FORMS = Object.freeze([
  "identity", "lowercase", "uppercase", "capitalize", "toggle", "reverse", "leet", "policy",
]);

const LEET = Object.freeze({ a: "@", e: "3", i: "1", l: "1", o: "0", s: "$", t: "7" });

export const DEFAULT_RULES = Object.freeze({
  baseForms: ["identity", "lowercase", "capitalize", "toggle", "reverse", "leet", "policy"],
  prefixes: ["", "!"],
  suffixes: ["", "1", "12", "123", "1234", "2023", "2024", "2025", "2026", "!", "?", ".", "!@#", "1!", "123!", "2025!"],
  maxCandidatesPerWord: 500,
});

const printable = (value) => typeof value === "string" && value.length <= 32 && /^[\x20-\x7e]*$/.test(value);

function capitalize(word) {
  return word.length ? word[0].toUpperCase() + word.slice(1).toLowerCase() : word;
}

function toggleCase(word) {
  return [...word].map((c) => (c === c.toLowerCase() ? c.toUpperCase() : c.toLowerCase())).join("");
}

function leetspeak(word) {
  return [...word].map((c) => LEET[c.toLowerCase()] ?? c).join("");
}

export function validateRuleConfig(config = {}) {
  const merged = { ...DEFAULT_RULES, ...config };
  if (!Array.isArray(merged.baseForms) || !merged.baseForms.length
      || merged.baseForms.some((form) => !BASE_FORMS.includes(form))
      || new Set(merged.baseForms).size !== merged.baseForms.length) {
    throw new Error("baseForms must be a non-duplicate subset of the known base forms");
  }
  for (const key of ["prefixes", "suffixes"]) {
    if (!Array.isArray(merged[key]) || !merged[key].length || merged[key].length > 64
        || merged[key].some((affix) => !printable(affix))
        || new Set(merged[key]).size !== merged[key].length) {
      throw new Error(`${key} must be 1..64 distinct printable-ASCII affixes up to 32 characters`);
    }
  }
  if (!Number.isInteger(merged.maxCandidatesPerWord) || merged.maxCandidatesPerWord < 1 || merged.maxCandidatesPerWord > 100000) {
    throw new Error("maxCandidatesPerWord must be an integer 1..100000");
  }
  return merged;
}

export function baseVariants(word, config, policy) {
  ascii(word, "dictionary word");
  const out = [];
  for (const form of config.baseForms) {
    if (form === "identity") out.push({ value: word, rule: "identity" });
    else if (form === "lowercase") out.push({ value: word.toLowerCase(), rule: "lowercase" });
    else if (form === "uppercase") out.push({ value: word.toUpperCase(), rule: "uppercase" });
    else if (form === "capitalize") out.push({ value: capitalize(word), rule: "capitalize" });
    else if (form === "toggle") out.push({ value: toggleCase(word), rule: "toggle" });
    else if (form === "reverse") out.push({ value: [...word].reverse().join(""), rule: "reverse" });
    else if (form === "leet") out.push({ value: leetspeak(word), rule: "leet" });
    else if (form === "policy" && policy && applicable(word, policy)) out.push({ value: transform(word, policy), rule: "case-symbol-policy" });
  }
  return out;
}

export function candidatesFor(word, config, policy) {
  const resolved = validateRuleConfig(config);
  if (policy) validatePolicy(policy);
  const seen = new Set();
  const out = [];
  for (const base of baseVariants(word, resolved, policy)) {
    for (const prefix of resolved.prefixes) {
      for (const suffix of resolved.suffixes) {
        const value = prefix + base.value + suffix;
        if (out.length >= resolved.maxCandidatesPerWord) return out;
        if (value.length < 1 || value.length > 128 || /[^\x20-\x7e]/.test(value) || seen.has(value)) continue;
        seen.add(value);
        const affix = (prefix ? `prefix:${prefix}` : "") + (prefix && suffix ? "+" : "") + (suffix ? `suffix:${suffix}` : "");
        out.push({ value, baseWord: word, rule: base.rule, affix: affix || "none" });
      }
    }
  }
  return out;
}
