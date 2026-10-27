import assert from "node:assert/strict";
import test from "node:test";
import { evaluateProposedMfaGate } from "../authentication-gate.mjs";
import { generateTotp, TotpReplayGuard } from "../totp.mjs";

const seed20 = Buffer.from("3132333435363738393031323334353637383930", "hex");
const seed32 = Buffer.from(
  "3132333435363738393031323334353637383930"
    + "313233343536373839303132",
  "hex",
);
const seed64 = Buffer.from(
  "3132333435363738393031323334353637383930"
    + "3132333435363738393031323334353637383930"
    + "3132333435363738393031323334353637383930"
    + "31323334",
  "hex",
);

test("proposed P AND F AND V AND R gate passes only when every check is true", () => {
  for (let bits = 0; bits < 16; bits += 1) {
    const checks = {
      primaryCredentialValid: Boolean(bits & 1),
      secondFactorValid: Boolean(bits & 2),
      challengeWithinValidity: Boolean(bits & 4),
      replayAndBindingValid: Boolean(bits & 8),
    };
    assert.equal(evaluateProposedMfaGate(checks).gatePass, bits === 15);
  }
});

test("proposed MFA gate rejects missing, unknown, and non-boolean checks", () => {
  assert.throws(() => evaluateProposedMfaGate(null), /object/);
  assert.throws(() => evaluateProposedMfaGate({}), /requires exactly/);
  assert.throws(() => evaluateProposedMfaGate({
    primaryCredentialValid: true,
    secondFactorValid: true,
    challengeWithinValidity: true,
    replayAndBindingValid: true,
    extra: true,
  }), /requires exactly/);
  assert.throws(() => evaluateProposedMfaGate({
    primaryCredentialValid: true,
    secondFactorValid: 1,
    challengeWithinValidity: true,
    replayAndBindingValid: true,
  }), /must be boolean/);
});

test("proposed MFA gate rejects each individual failed check", () => {
  const keys = [
    "primaryCredentialValid",
    "secondFactorValid",
    "challengeWithinValidity",
    "replayAndBindingValid",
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
    replayAndBindingValid: true,
  });
  const result = evaluateProposedMfaGate(checks);
  assert.equal(result.gatePass, true);
  assert.deepEqual(result.checks, checks);
});

test("TOTP matches all RFC 6238 Appendix B vectors", () => {
  const vectors = [
    [59, "sha1", seed20, "94287082"],
    [59, "sha256", seed32, "46119246"],
    [59, "sha512", seed64, "90693936"],
    [1111111109, "sha1", seed20, "07081804"],
    [1111111109, "sha256", seed32, "68084774"],
    [1111111109, "sha512", seed64, "25091201"],
    [1111111111, "sha1", seed20, "14050471"],
    [1111111111, "sha256", seed32, "67062674"],
    [1111111111, "sha512", seed64, "99943326"],
    [1234567890, "sha1", seed20, "89005924"],
    [1234567890, "sha256", seed32, "91819424"],
    [1234567890, "sha512", seed64, "93441116"],
    [2000000000, "sha1", seed20, "69279037"],
    [2000000000, "sha256", seed32, "90698825"],
    [2000000000, "sha512", seed64, "38618901"],
    [20000000000, "sha1", seed20, "65353130"],
    [20000000000, "sha256", seed32, "77737706"],
    [20000000000, "sha512", seed64, "47863826"],
  ];

  for (const [time, algorithm, secret, expected] of vectors) {
    assert.equal(
      generateTotp(secret, time, { algorithm, digits: 8 }),
      expected,
      `${algorithm} at ${time}`,
    );
  }
});

test("TOTP remains constant within a time step", () => {
  const secret = Buffer.from("vessell-synthetic-test-secret", "ascii");
  assert.equal(generateTotp(secret, 60), generateTotp(secret, 89));
});

test("TOTP honors its configured time origin", () => {
  const secret = Buffer.from("vessell-synthetic-test-secret", "ascii");
  const options = { t0: 100, period: 30 };
  assert.equal(generateTotp(secret, 100, options), generateTotp(secret, 129, options));
  assert.throws(() => generateTotp(secret, 99, options), /time/);
});

test("TOTP supports six- and eight-digit outputs", () => {
  const secret = Buffer.from("vessell-synthetic-test-secret", "ascii");
  for (const digits of [6, 8]) {
    assert.match(generateTotp(secret, 90, { digits }), new RegExp(`^\\d{${digits}}$`));
  }
});

test("TOTP verifier accepts a bounded adjacent step and rejects replay", () => {
  const secret = Buffer.from("synthetic test secret", "ascii");
  const code = generateTotp(secret, 60, { digits: 6 });
  const verifier = new TotpReplayGuard(secret);

  assert.deepEqual(verifier.verify(code, 90, { window: 1 }), {
    status: "ACCEPTED",
    accepted: true,
    matchedCounter: 2,
  });
  assert.deepEqual(verifier.verify(code, 90, { window: 1 }), {
    status: "REPLAY",
    accepted: false,
    matchedCounter: null,
  });
});

test("TOTP verifier rejects code outside the configured window", () => {
  const secret = Buffer.from("vessell-synthetic-test-secret", "ascii");
  const verifier = new TotpReplayGuard(secret);
  const oldCode = generateTotp(secret, 60);
  assert.equal(verifier.verify(oldCode, 150, { window: 1 }).accepted, false);
});

test("TOTP replay guard rejects an older counter after a newer one was accepted", () => {
  const secret = Buffer.from("vessell-synthetic-test-secret", "ascii");
  const verifier = new TotpReplayGuard(secret);
  const olderCode = generateTotp(secret, 60);
  const newerCode = generateTotp(secret, 90);
  assert.equal(verifier.verify(newerCode, 90).status, "ACCEPTED");
  assert.equal(verifier.verify(olderCode, 90, { window: 1 }).status, "REPLAY");
});

test("TOTP replay guard copies the secret at construction", () => {
  const secret = Buffer.from("vessell-synthetic-test-secret", "ascii");
  const verifier = new TotpReplayGuard(secret);
  const code = generateTotp(secret, 90);
  secret.fill(0);
  assert.equal(verifier.verify(code, 90).status, "ACCEPTED");
});

test("invalid TOTP attempts do not consume a counter", () => {
  const secret = Buffer.from("vessell-synthetic-test-secret", "ascii");
  const verifier = new TotpReplayGuard(secret);
  const correct = generateTotp(secret, 90);
  const incorrect = correct === "000000" ? "000001" : "000000";
  assert.equal(verifier.verify(incorrect, 90).accepted, false);
  assert.equal(verifier.verify(correct, 90).accepted, true);
});

test("TOTP verifier rejects invalid codes and validates its bounds", () => {
  const secret = Buffer.from("synthetic test secret", "ascii");
  const verifier = new TotpReplayGuard(secret);
  assert.equal(verifier.verify("abc123", 90).status, "INVALID");
  assert.equal(verifier.verify("12345", 90).status, "INVALID");
  assert.throws(() => verifier.verify("123456", 90, { window: 3 }), /window/);
  assert.throws(() => verifier.verify("123456", 90, null), /options/);
  assert.throws(() => verifier.verify("123456", 90, { window: 0, extra: true }), /options/);
  assert.throws(() => generateTotp(secret, -1), /time/);
  assert.throws(() => generateTotp(secret, Number.MAX_SAFE_INTEGER + 1), /time/);
  assert.throws(() => generateTotp(secret, 90, { algorithm: "md5" }), /algorithm/);
  assert.throws(() => generateTotp(Buffer.alloc(0), 90), /secret/);
});
