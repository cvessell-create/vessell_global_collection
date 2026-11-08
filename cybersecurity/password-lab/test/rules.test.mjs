import assert from "node:assert/strict";
import test from "node:test";
import { BASE_FORMS, DEFAULT_RULES, baseVariants, candidatesFor, validateRuleConfig } from "../rules.mjs";

const policy = { case: { 9: 0 }, symbols: { 5: "%", 7: "#" } };

test("base variants cover each enabled form deterministically", () => {
  const config = validateRuleConfig({ baseForms: [...BASE_FORMS] });
  const forms = Object.fromEntries(baseVariants("Password", config, policy).map((v) => [v.rule, v.value]));
  assert.equal(forms.identity, "Password");
  assert.equal(forms.lowercase, "password");
  assert.equal(forms.uppercase, "PASSWORD");
  assert.equal(forms.capitalize, "Password");
  assert.equal(forms.toggle, "pASSWORD");
  assert.equal(forms.reverse, "drowssaP");
  assert.equal(forms.leet, "P@$$w0rd");
});
test("policy base form only appears when the owner transform applies", () => {
  const config = validateRuleConfig({ baseForms: ["policy"] });
  assert.deepEqual(baseVariants("Alp0$N@tL1ght", config, policy), [{ value: "Alp0%N#tl1ght", rule: "case-symbol-policy" }]);
  assert.deepEqual(baseVariants("short", config, policy), []);
  assert.deepEqual(baseVariants("Password", config, undefined), []);
});
test("candidates compose base forms with prefixes and suffixes, deduped", () => {
  const values = candidatesFor("summer", { baseForms: ["capitalize"], prefixes: [""], suffixes: ["", "2025!"] }, undefined).map((c) => c.value);
  assert.deepEqual(values, ["Summer", "Summer2025!"]);
});
test("candidate generation caps output, stays printable ASCII, and records provenance", () => {
  const capped = candidatesFor("word", { baseForms: ["identity", "lowercase"], prefixes: ["", "!"], suffixes: ["", "1", "2"], maxCandidatesPerWord: 3 }, undefined);
  assert.equal(capped.length, 3);
  for (const c of capped) {
    assert.match(c.value, /^[\x20-\x7e]+$/);
    assert.equal(c.baseWord, "word");
    assert.ok(typeof c.rule === "string" && typeof c.affix === "string");
  }
});
test("default rule config is valid and self-consistent", () => {
  const resolved = validateRuleConfig(DEFAULT_RULES);
  assert.deepEqual(resolved, { ...DEFAULT_RULES, ...resolved });
  assert.ok(resolved.suffixes.includes("2025!"));
});
test("rule config rejects unknown forms, bad affixes and bad caps", () => {
  for (const bad of [
    { baseForms: [] },
    { baseForms: ["identity", "identity"] },
    { baseForms: ["wipe-disk"] },
    { prefixes: [] },
    { suffixes: ["ok", "café"] },
    { prefixes: ["dup", "dup"] },
    { suffixes: ["x".repeat(33)] },
    { maxCandidatesPerWord: 0 },
    { maxCandidatesPerWord: 100001 },
  ]) assert.throws(() => validateRuleConfig(bad));
});
