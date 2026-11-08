import assert from "node:assert/strict";
import test from "node:test";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { args, corpus, crack, createFixture, deriveVerifier, dictionary, main, validateFixture, SCHEME_NAMES } from "../lab.mjs";

const policy = { case: { 9: 0 }, symbols: { 5: "%", 7: "#" } };
const source = "Alp0$N@tL1ght";
const target = "Alp0%N#tl1ght";

test("three self-created schemes are supported with the expected salting", () => {
  assert.deepEqual([...SCHEME_NAMES].sort(), ["pbkdf2", "scrypt", "sha256-weak"]);
  assert.equal(createFixture("x", { scheme: "sha256-weak" }).salt, undefined);
  for (const scheme of ["pbkdf2", "scrypt"]) assert.match(createFixture("x", { scheme }).salt, /^[0-9a-f]{32}$/);
});
test("unrecovered teaching case generates a fresh synthetic password each time", () => {
  const first = corpus().find(item => item.label === "strong-unrecovered");
  const second = corpus().find(item => item.label === "strong-unrecovered");
  assert.notEqual(first.password, second.password);
  assert.match(first.password, /^[A-Za-z0-9_-]{22}$/);
});
test("weak scheme is unsalted and deterministic; salted schemes are not", () => {
  assert.equal(createFixture("x", { scheme: "sha256-weak" }).verifier, createFixture("x", { scheme: "sha256-weak" }).verifier);
  for (const scheme of ["pbkdf2", "scrypt"]) {
    const a = createFixture("x", { scheme });
    const b = createFixture("x", { scheme });
    assert.notEqual(a.salt, b.salt);
    assert.notEqual(a.verifier, b.verifier);
  }
});
test("dictionary preserves case/spaces, deduplicates and rejects malformed inputs", () => {
  assert.deepEqual(dictionary("a\r\nA\r\n with space \r\na\r\n"), ["a", "A", " with space "]);
  for (const text of ["", "\n", "one\n\n", "a\u0000", "café", "a".repeat(129)]) assert.throws(() => dictionary(text));
});
test("cracker recovers a mangled password on the weak scheme", () => {
  const fixture = createFixture("Summer2025!", { scheme: "sha256-weak" });
  const report = crack(fixture, ["summer", "autumn"]);
  assert.equal(report.outcome, "MATCH");
  assert.equal(report.matchedSyntheticPassword, "Summer2025!");
  assert.equal(report.matchedBaseWord, "summer");
  assert.match(report.matchedRule, /capitalize/);
});
test("cracker recovers leetspeak and reversed passwords on pbkdf2", () => {
  const leet = crack(createFixture("p@$$w0rd", { scheme: "pbkdf2", params: { iterations: 2048 } }), ["password"]);
  assert.equal(leet.outcome, "MATCH");
  assert.match(leet.matchedRule, /leet/);
  const rev = crack(createFixture("nimda!", { scheme: "pbkdf2", params: { iterations: 2048 } }), ["admin"], { rules: { baseForms: ["reverse"], prefixes: [""], suffixes: ["", "!"] } });
  assert.equal(rev.outcome, "MATCH");
  assert.match(rev.matchedRule, /reverse/);
});
test("cracker recovers the owner case/symbol policy on scrypt", () => {
  const report = crack(createFixture(target, { scheme: "scrypt", policy }), ["sunflower", source, "coffee"]);
  assert.equal(report.outcome, "MATCH");
  assert.equal(report.matchedSyntheticPassword, target);
  assert.match(report.matchedRule, /case-symbol-policy/);
});
test("cracker reports honest miss and attempt-limit outcomes", () => {
  const miss = crack(createFixture("7xQ!v2_Kd9#Zr", { scheme: "scrypt" }), ["password", "summer"]);
  assert.equal(miss.outcome, "NOT_FOUND_IN_DICTIONARY");
  assert.equal(miss.matchedSyntheticPassword, null);
  const limited = crack(createFixture("zzz", { scheme: "sha256-weak" }), ["a", "b", "c"], { maxAttempts: 2 });
  assert.equal(limited.outcome, "ATTEMPT_LIMIT");
  assert.equal(limited.attempts, 2);
  for (const bad of [{ maxAttempts: 0 }, { maxAttempts: 500001 }]) assert.throws(() => crack(createFixture("x", { scheme: "sha256-weak" }), ["a"], bad));
});
test("fixture validation rejects scheme/param/format tampering", () => {
  const scrypt = createFixture("example", { scheme: "scrypt" });
  for (const f of [
    { ...scrypt, purpose: "production" },
    { ...scrypt, version: 1 },
    { ...scrypt, salt: "00" },
    { ...scrypt, verifier: "invalid" },
    { ...scrypt, strength: "weak" },
    { ...scrypt, params: { ...scrypt.params, N: 2 ** 30 } },
    { ...scrypt, extra: true },
    { ...scrypt, scheme: "md5" },
  ]) assert.throws(() => validateFixture(f));
  assert.throws(() => deriveVerifier("pbkdf2", "x", null, { iterations: 2048 }));
});
test("the synthetic corpus cracks every weak case and misses the strong one", () => {
  const outcomes = {};
  for (const item of corpus()) {
    const fixture = createFixture(item.password, { scheme: item.scheme, params: item.params, policy: item.policy });
    outcomes[item.label] = crack(fixture, item.dictionary).outcome;
  }
  assert.equal(outcomes["strong-unrecovered"], "NOT_FOUND_IN_DICTIONARY");
  assert.equal(Object.values(outcomes).filter((o) => o === "MATCH").length, 4);
});
test("CLI rejects bad options and runs demo + run without network", async () => {
  for (const argv of [["demo"], ["scan"], ["demo", "--out", "a", "--out", "b"], ["demo", "--url", "https://a", "--out", "x"]]) assert.throws(() => args(argv));
  const root = await mkdtemp(path.join(tmpdir(), "password-lab-"));
  try {
    const out = path.join(root, "demo");
    await main(["demo", "--out", out]);
    const manifest = JSON.parse(await readFile(path.join(out, "manifest.json"), "utf8"));
    assert.equal(manifest.networkRequests, 0);
    assert.equal(manifest.status, "complete");
    assert.equal(manifest.result.summary.cracked, 4);
    assert.equal(manifest.result.summary.total, 5);
    await assert.rejects(main(["demo", "--out", out]), /EEXIST/);

    const fixture = createFixture("Summer2025!", { scheme: "sha256-weak" });
    const fixturePath = path.join(root, "fixture.json");
    const dictPath = path.join(root, "dict.txt");
    await writeFile(fixturePath, `${JSON.stringify(fixture)}\n`);
    await writeFile(dictPath, "summer\nautumn\n");
    const runOut = path.join(root, "run");
    await main(["run", "--fixture", fixturePath, "--dictionary", dictPath, "--out", runOut]);
    assert.equal(JSON.parse(await readFile(path.join(runOut, "results.json"), "utf8")).result.outcome, "MATCH");

    const failed = path.join(root, "failed");
    await writeFile(path.join(root, "invalid.json"), "{}");
    await assert.rejects(main(["run", "--fixture", path.join(root, "invalid.json"), "--dictionary", dictPath, "--out", failed]), /scheme/);
    assert.equal(JSON.parse(await readFile(path.join(failed, "manifest.json"), "utf8")).status, "failed");
  } finally { await rm(root, { recursive: true }); }
});
