import assert from "node:assert/strict";
import test from "node:test";
import { evaluateProposedMfaGate } from "../authentication-gate.mjs";

test("proposed P AND F AND V AND R AND C gate passes only when every check is true", () => {
  for (let bits = 0; bits < 32; bits += 1) {
    const checks = {
      primaryCredentialValid: Boolean(bits & 1),
      secondFactorValid: Boolean(bits & 2),
      challengeWithinValidity: Boolean(bits & 4),
      replayValid: Boolean(bits & 8),
      challengeStateValid: Boolean(bits & 16),
    };
    assert.equal(evaluateProposedMfaGate(checks).gatePass, bits === 31);
  }
});

test("proposed MFA gate rejects missing, unknown, and non-boolean checks", () => {
  assert.throws(() => evaluateProposedMfaGate(null), /object/);
  assert.throws(() => evaluateProposedMfaGate({}), /requires exactly/);
  assert.throws(() => evaluateProposedMfaGate({
    primaryCredentialValid: true,
    secondFactorValid: true,
    challengeWithinValidity: true,
    replayValid: true,
    challengeStateValid: true,
    extra: true,
  }), /requires exactly/);
  assert.throws(() => evaluateProposedMfaGate({
    primaryCredentialValid: true,
    secondFactorValid: 1,
    challengeWithinValidity: true,
    replayValid: true,
    challengeStateValid: true,
  }), /must be boolean/);
});

test("proposed MFA gate rejects each individual failed check", () => {
  const keys = [
    "primaryCredentialValid",
    "secondFactorValid",
    "challengeWithinValidity",
    "replayValid",
    "challengeStateValid",
  ];
  for (const failedKey of keys) {
    const checks = Object.fromEntries(keys.map((key) => [key, key !== failedKey]));
    assert.equal(evaluateProposedMfaGate(checks).gatePass, false, failedKey);
  }
});

test("proposed MFA gate does not mutate caller input", () => {
  const checks = Object.freeze({
    primaryCredentialValid: true,
    secondFactorValid: true,
    challengeWithinValidity: true,
    replayValid: true,
    challengeStateValid: true,
  });
  const result = evaluateProposedMfaGate(checks);
  assert.equal(result.gatePass, true);
  assert.deepEqual(result.checks, checks);
});