import assert from "node:assert/strict";
import test from "node:test";
import { caseGate, transform, measure, validatePolicy } from "../formulas.mjs";

const policy = { case: { 9: 0 }, symbols: { 5: "%", 7: "#" } };
const source = "Alp0$N@tL1ght";
const target = "Alp0%N#tl1ght";

test("owner worked case/symbol example uses 1-based coordinates", () => {
  assert.equal(transform(source, { case: { 9: 0 } }), "Alp0$N@tl1ght");
  assert.equal(transform(source, policy), target);
  assert.deepEqual(measure(source, policy), { output: target, mismatches: 3, gate: "FAIL", compliantOutput: true });
  assert.equal(measure(target, policy).gate, "PASS");
});
test("Boolean equality gate implements NOT XOR", () => {
  for (const a of [0, 1]) for (const b of [0, 1]) assert.equal(caseGate(a, b), Number(a === b));
  assert.throws(() => caseGate(2, 0));
});
test("case transform satisfies all 52 letter values and both case targets", () => {
  for (let code = 65; code <= 122; code++) {
    const c = String.fromCharCode(code);
    if (!/[A-Za-z]/.test(c)) continue;
    for (const state of [0, 1]) {
      const mask = { case: { 2: state } };
      const input = `0${c}!\x00`;
      const out = transform(input, mask);
      assert.equal(out[1], state ? c.toUpperCase() : c.toLowerCase());
      assert.equal(out.length, input.length);
      assert.equal(out[0] + out.slice(2), input[0] + input.slice(2));
      assert.equal(transform(out, mask), out);
    }
  }
});
test("all 1024 punctuation pairs preserve neutral positions and stabilize", () => {
  const punctuation = Array.from({ length: 95 }, (_, i) => String.fromCharCode(32 + i)).filter((c) => /^[!-/:-@[-`{-~]$/.test(c));
  assert.equal(punctuation.length, 32);
  for (const from of punctuation) for (const to of punctuation) {
    const input = `a${from}0 \x00`;
    const p = { symbols: { 2: to } };
    assert.equal(transform(input, p), `a${to}0 \x00`);
    assert.equal(transform(transform(input, p), p), transform(input, p));
    assert.equal(measure(input, p).mismatches, Number(from !== to));
  }
});
test("empty masks, unselected ASCII, collisions and commuting assignments", () => {
  const everyAscii = Array.from({ length: 128 }, (_, i) => String.fromCharCode(i)).join("");
  assert.equal(transform(everyAscii, {}), everyAscii);
  assert.equal(measure("", {}).gate, "PASS");
  assert.equal(transform("A", { case: { 1: 0 } }), transform("a", { case: { 1: 0 } }));
  const c = { case: policy.case };
  const s = { symbols: policy.symbols };
  assert.equal(transform(transform(source, c), s), transform(transform(source, s), c));
});
test("invalid masks and unsupported Unicode fail instead of silently normalizing", () => {
  for (const p of [{ case: { 0: 1 } }, { case: { 1: 2 } }, { case: { 20: 0 } }, { case: { 4: 1 } }, { symbols: { 1: "!" } }, { symbols: { 5: "aa" } }, { other: {} }]) {
    assert.throws(() => transform(source, p));
  }
  assert.throws(() => transform("café", {}));
  assert.throws(() => validatePolicy({ case: { 1: 0 }, symbols: { 1: "!" } }));
});
