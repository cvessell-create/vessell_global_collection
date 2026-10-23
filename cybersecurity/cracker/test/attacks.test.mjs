import assert from "node:assert/strict";
import test from "node:test";
import { CHARSETS, buildCandidates, fromLines, maskCandidates, maskKeyspace, resolveCharset, withRules } from "../attacks.mjs";

test("mask generates the full keyspace in odometer order", () => {
  assert.deepEqual([...maskCandidates({ charset: "01", minLength: 1, maxLength: 2 })], ["0", "1", "00", "01", "10", "11"]);
  assert.equal([...maskCandidates({ charset: "digit", minLength: 4, maxLength: 4 })].length, 10000);
  assert.equal(maskKeyspace({ charset: "digit", minLength: 1, maxLength: 2 }), 110);
  for (const bad of [{ minLength: 0 }, { maxLength: 13 }, { minLength: 3, maxLength: 2 }]) assert.throws(() => [...maskCandidates(bad)]);
});

test("charsets resolve presets and valid custom sets", () => {
  assert.equal(resolveCharset("digit"), CHARSETS.digit);
  assert.equal(resolveCharset("abc"), "abc");
  for (const bad of ["", "aa", "café"]) assert.throws(() => resolveCharset(bad));
});

test("wordlist parsing and rule mangling produce composed candidates", () => {
  assert.deepEqual([...fromLines("a\r\nb\n\nc\n")], ["a", "b", "c"]);
  const mangled = [...withRules(["summer"], { baseForms: ["capitalize"], prefixes: [""], suffixes: ["", "2025!"] })];
  assert.deepEqual(mangled, ["Summer", "Summer2025!"]);
});

test("non-ASCII words fall back to verbatim instead of throwing", () => {
  assert.deepEqual([...withRules(["café"], { baseForms: ["identity"], prefixes: [""], suffixes: [""] })], ["café"]);
});

test("buildCandidates chains wordlist (optionally ruled) then mask", () => {
  const chained = [...buildCandidates({
    wordlistText: "root\n",
    rules: { baseForms: ["identity", "capitalize"], prefixes: [""], suffixes: [""] },
    mask: { charset: "01", minLength: 1, maxLength: 1 },
  })];
  assert.deepEqual(chained, ["root", "Root", "0", "1"]);
  assert.throws(() => buildCandidates({}));
});
