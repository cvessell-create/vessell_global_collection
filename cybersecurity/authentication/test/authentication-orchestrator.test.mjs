import assert from "node:assert/strict";
import test from "node:test";
import { VessellAuthOrchestrator } from "../authentication-orchestrator.mjs";
import { generateTotp } from "../totp.mjs";

const password = "SyntheticPassword!2026";
const secret = () => Buffer.from("vessell-classroom-test-secret", "ascii");

test("synthetic password plus TOTP creates a session and consumes its challenge", async () => {
  const auth = new VessellAuthOrchestrator();
  await auth.registerSyntheticUser("student1", password, secret());
  const now = 90_000;

  assert.deepEqual(await auth.beginLogin("student1", "incorrect-password", now), {
    status: "DENIED",
  });
  const challenge = await auth.beginLogin("student1", password, now);
  assert.equal(challenge.status, "MFA_REQUIRED");
  assert.match(challenge.challengeId, /^[0-9a-f]{64}$/);

  const result = auth.completeLogin(
    challenge.challengeId,
    generateTotp(secret(), 90),
    now,
  );
  assert.equal(result.status, "AUTHENTICATED");
  assert.equal(result.gate.gatePass, true);
  assert.equal(auth.verifySession(result.sessionToken, now), true);
  assert.deepEqual(auth.completeLogin(
    challenge.challengeId,
    generateTotp(secret(), 90),
    now,
  ), { status: "DENIED" });
  assert.equal(auth.logout(result.sessionToken), true);
  assert.equal(auth.verifySession(result.sessionToken, now), false);
});

test("invalid TOTP consumes the one-time challenge", async () => {
  const auth = new VessellAuthOrchestrator();
  await auth.registerSyntheticUser("student2", password, secret());
  const challenge = await auth.beginLogin("student2", password, 90_000);

  assert.deepEqual(
    auth.completeLogin(challenge.challengeId, "000000", 90_000),
    { status: "DENIED" },
  );
  assert.deepEqual(
    auth.completeLogin(challenge.challengeId, generateTotp(secret(), 90), 90_000),
    { status: "DENIED" },
  );
});

test("expired and backdated MFA challenges are denied", async () => {
  const auth = new VessellAuthOrchestrator();
  await auth.registerSyntheticUser("student3", password, secret());
  const expired = await auth.beginLogin("student3", password, 90_000);
  const expiredResult = auth.completeLogin(
    expired.challengeId,
    generateTotp(secret(), 210),
    210_001,
  );
  assert.deepEqual(expiredResult, { status: "DENIED" });

  const backdated = await auth.beginLogin("student3", password, 300_000);
  assert.deepEqual(
    auth.completeLogin(backdated.challengeId, generateTotp(secret(), 299), 299_000),
    { status: "DENIED" },
  );
});

test("sessions expire, logout is idempotent, and malformed identifiers fail closed", async () => {
  const auth = new VessellAuthOrchestrator();
  await auth.registerSyntheticUser("student4", password, secret());
  const challenge = await auth.beginLogin("student4", password, 90_000);
  const login = auth.completeLogin(
    challenge.challengeId,
    generateTotp(secret(), 90),
    90_000,
  );
  assert.equal(auth.verifySession(login.sessionToken, 390_000), true);
  assert.equal(auth.verifySession(login.sessionToken, 390_001), false);
  assert.equal(auth.logout(login.sessionToken), false);
  assert.deepEqual(auth.completeLogin({}, "000000", 90_000), { status: "DENIED" });
  assert.equal(auth.verifySession({}, 90_000), false);
  assert.equal(auth.logout(null), false);
});

test("public timestamp and synthetic registration inputs are validated", async () => {
  const auth = new VessellAuthOrchestrator();
  await assert.rejects(() => auth.beginLogin("student", password, -1), /timestamp/);
  await assert.rejects(() => auth.beginLogin("student", password, 1.5), /timestamp/);
  assert.throws(() => auth.verifySession("0".repeat(64), Number.MAX_SAFE_INTEGER), /timestamp/);
  await assert.rejects(() => auth.registerSyntheticUser("", password, secret()), /username/);
  await assert.rejects(() => auth.registerSyntheticUser("student", "", secret()), /password/);
  await assert.rejects(
    () => auth.registerSyntheticUser("student", password, Buffer.alloc(0)),
    /secret/,
  );
});

test("unknown and incorrect-password logins have the same public result", async () => {
  const auth = new VessellAuthOrchestrator();
  await auth.registerSyntheticUser("known", password, secret());
  assert.deepEqual(await auth.beginLogin("unknown", password, 90_000), { status: "DENIED" });
  assert.deepEqual(await auth.beginLogin("known", "wrong", 90_000), { status: "DENIED" });
  assert.deepEqual(await auth.beginLogin("known", null, 90_000), { status: "DENIED" });
  assert.deepEqual(await auth.beginLogin("known", "x".repeat(129), 90_000), { status: "DENIED" });
});

test("asynchronous scrypt yields to the event loop", async () => {
  const auth = new VessellAuthOrchestrator();
  let immediateRan = false;
  const registration = auth.registerSyntheticUser("async-user", password, secret());
  await new Promise((resolve) => setImmediate(() => {
    immediateRan = true;
    resolve();
  }));
  await registration;
  assert.equal(immediateRan, true);
});

test("concurrent registration rejects duplicates and copies TOTP secrets immediately", async () => {
  const auth = new VessellAuthOrchestrator();
  const inputSecret = secret();
  const first = auth.registerSyntheticUser("race-user", password, inputSecret);
  const second = auth.registerSyntheticUser("race-user", password, inputSecret);
  inputSecret.fill(0);

  const results = await Promise.allSettled([first, second]);
  assert.equal(results.filter((result) => result.status === "fulfilled").length, 1);
  assert.equal(results.filter((result) => result.status === "rejected").length, 1);

  const challenge = await auth.beginLogin("race-user", password, 90_000);
  assert.equal(challenge.status, "MFA_REQUIRED");
  assert.equal(auth.completeLogin(
    challenge.challengeId,
    generateTotp(secret(), 90),
    90_000,
  ).status, "AUTHENTICATED");
});
