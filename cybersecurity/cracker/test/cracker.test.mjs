import assert from "node:assert/strict";
import test from "node:test";
import { mkdir, mkdtemp, readFile, rm, symlink, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { ALGORITHMS, ensureReady, resolveParams } from "../hashes.mjs";
import { args, assertAuthorized, assertSafePath, crackTargets, main } from "../cracker.mjs";

const target = (algo, password, salt, params) => ({
  id: password, hash: salt ? ALGORITHMS[algo].hex(password, salt, params) : ALGORITHMS[algo].hex(password), salt: salt ?? null,
});

test("engine cracks multiple unsalted targets in one pass", () => {
  const targets = [target("md5", "alpha"), target("md5", "bravo")];
  const report = crackTargets({ algorithm: ALGORITHMS.md5, targets, candidates: ["zzz", "alpha", "bravo"] });
  assert.equal(report.crackedCount, 2);
  assert.equal(report.stopped, "allCracked");
  assert.deepEqual(report.cracked.map((c) => c.password).sort(), ["alpha", "bravo"]);
});

test("engine cracks a salted KDF target with its own salt", () => {
  const salt = Buffer.alloc(16, 5);
  const params = resolveParams("pbkdf2", { iterations: 2048 });
  const t = target("pbkdf2", "letmein", salt, params);
  const report = crackTargets({ algorithm: ALGORITHMS.pbkdf2, params, targets: [t], candidates: ["nope", "letmein"] });
  assert.equal(report.crackedCount, 1);
  assert.equal(report.cracked[0].password, "letmein");
});

test("engine reports honest miss, candidate limit and duplicate guard", () => {
  const miss = crackTargets({ algorithm: ALGORITHMS.md5, targets: [target("md5", "secret")], candidates: ["a", "b"] });
  assert.equal(miss.crackedCount, 0);
  assert.equal(miss.stopped, "exhausted");
  const limited = crackTargets({ algorithm: ALGORITHMS.md5, targets: [target("md5", "secret")], candidates: ["a", "b", "c"], maxCandidates: 2 });
  assert.equal(limited.stopped, "maxCandidates");
  assert.equal(limited.attempts, 2);
  const dup = target("md5", "same");
  assert.throws(() => crackTargets({ algorithm: ALGORITHMS.md5, targets: [dup, { ...dup, id: "x" }], candidates: ["same"] }));
});

test("guardrails: authorization is required and system stores are refused", () => {
  assert.throws(() => assertAuthorized({}), /Authorization required/);
  assert.doesNotThrow(() => assertAuthorized({ authorized: true }));
  for (const p of ["/etc/shadow", "/etc/master.passwd", "/Users/me/Library/Keychains/login.keychain-db", "/var/ntds.dit"]) {
    assert.throws(() => assertSafePath(p), /system credential store/);
  }
  assert.equal(assertSafePath("runs/out"), path.resolve("runs/out"));
});

test("credential-store guard resolves file and parent symlinks", async () => {
  const root = await mkdtemp(path.join(tmpdir(), "cracker-path-guard-"));
  try {
    const credentialDir = path.join(root, "etc");
    const credentialFile = path.join(credentialDir, "shadow");
    await mkdir(credentialDir);
    await writeFile(credentialFile, "synthetic fixture");
    const fileAlias = path.join(root, "safe-input.txt");
    const dirAlias = path.join(root, "system");
    await symlink(credentialFile, fileAlias);
    await symlink(credentialDir, dirAlias);
    assert.throws(() => assertSafePath(fileAlias), /system credential store/);
    assert.throws(() => assertSafePath(path.join(dirAlias, "shadow")), /system credential store/);
  } finally { await rm(root, { recursive: true }); }
});

test("CLI arg parsing handles flags, values and errors", () => {
  assert.equal(args(["help"]).command, "help");
  assert.deepEqual(args(["crack", "--authorized", "--algo", "md5"]).options, { authorized: true, algo: "md5" });
  for (const argv of [["frobnicate"], ["crack", "--algo"], ["crack", "--algo", "md5", "--algo", "sha1"], ["crack", "foo"]]) assert.throws(() => args(argv));
});

test("crack CLI refuses without authorization and runs end-to-end with --out", async () => {
  const root = await mkdtemp(path.join(tmpdir(), "cracker-"));
  try {
    const wordlist = path.join(root, "wl.txt");
    await writeFile(wordlist, "summer\nwinter\nadmin\n");
    const hashFile = path.join(root, "hashes.txt");
    await writeFile(hashFile, `${ALGORITHMS.md5.hex("Summer2025!")}\n${ALGORITHMS.md5.hex("admin")}\n`);

    await assert.rejects(main(["crack", "--algo", "md5", "--hash-file", hashFile, "--wordlist", wordlist, "--rules", "--out", path.join(root, "x")]), /Authorization required/);
    await assert.rejects(main(["crack", "--authorized", "--algo", "md5", "--hash-file", "/etc/shadow", "--wordlist", wordlist]), /system credential store/);

    const out = path.join(root, "run");
    const report = await main(["crack", "--authorized", "--algo", "md5", "--hash-file", hashFile, "--wordlist", wordlist, "--rules", "--out", out]);
    assert.equal(report.crackedCount, 2);
    assert.equal(report.networkRequests, 0);
    const saved = JSON.parse(await readFile(path.join(out, "results.json"), "utf8"));
    assert.deepEqual(saved.cracked.map((c) => c.password).sort(), ["Summer2025!", "admin"]);
    const manifest = JSON.parse(await readFile(path.join(out, "manifest.json"), "utf8"));
    assert.equal(manifest.networkRequests, 0);
    assert.ok(manifest.sourceFiles["cracker.mjs"]);
  } finally { await rm(root, { recursive: true }); }
});

test("mask brute-force CLI recovers a short PIN and reports keyspace", async () => {
  const report = await main(["crack", "--authorized", "--algo", "sha1", "--hash", ALGORITHMS.sha1.hex("1337"), "--mask", "--charset", "digit", "--min-len", "4", "--max-len", "4"]);
  assert.equal(report.crackedCount, 1);
  assert.equal(report.maskKeyspace, 10000);
  assert.equal(report.cracked[0].password, "1337");
});

test("identify and benchmark subcommands run", async () => {
  const id = await main(["identify", "--hash", ALGORITHMS.md5.hex("x")]);
  assert.deepEqual(id.candidates.sort(), ["md5", "ntlm"]);
  const bench = await main(["benchmark", "--algo", "md5", "--seconds", "0.2"]);
  assert.ok(bench.hashesPerSecond > 0);
});

test("CLI cracks a bcrypt hash via synchronous verify", async () => {
  const root = await mkdtemp(path.join(tmpdir(), "cracker-bcrypt-"));
  try {
    await ensureReady("bcrypt");
    const encoded = ALGORITHMS.bcrypt.makeHash("admin", { rounds: 6 });
    const wordlist = path.join(root, "wl.txt");
    await writeFile(wordlist, "root\nadmin\nletmein\n");
    const report = await main(["crack", "--authorized", "--algo", "bcrypt", "--hash", encoded, "--wordlist", wordlist]);
    assert.equal(report.crackedCount, 1);
    assert.equal(report.cracked[0].password, "admin");
    assert.equal(report.networkRequests, 0);
  } finally { await rm(root, { recursive: true }); }
});

test("CLI cracks an argon2 hash via asynchronous verify", async () => {
  const root = await mkdtemp(path.join(tmpdir(), "cracker-argon2-"));
  try {
    await ensureReady("argon2");
    const encoded = await ALGORITHMS.argon2.makeHash("letmein", { timeCost: 2, memoryCost: 1 << 12, parallelism: 1 });
    const wordlist = path.join(root, "wl.txt");
    await writeFile(wordlist, "root\nletmein\nadmin\n");
    const report = await main(["crack", "--authorized", "--algo", "argon2", "--hash", encoded, "--wordlist", wordlist]);
    assert.equal(report.crackedCount, 1);
    assert.equal(report.cracked[0].password, "letmein");
    assert.equal(report.stopped, "allCracked");
  } finally { await rm(root, { recursive: true }); }
});

test("CLI hashcat mask recovers a structured password and reports keyspace", async () => {
  const report = await main([
    "crack", "--authorized", "--algo", "sha256", "--hash", ALGORITHMS.sha256.hex("ab12"), "--hashcat-mask", "?l?l?d?d",
  ]);
  assert.equal(report.crackedCount, 1);
  assert.equal(report.cracked[0].password, "ab12");
  assert.equal(report.hashcatMaskKeyspace, 26 * 26 * 10 * 10);
});

test("checkpoint and resume complete an interrupted run without re-hashing", async () => {
  const root = await mkdtemp(path.join(tmpdir(), "cracker-resume-"));
  try {
    const wordlist = path.join(root, "wl.txt");
    await writeFile(wordlist, "aaa\nbbb\nccc\nddd\neee\ntarget\n");
    const hash = ALGORITHMS.md5.hex("target");
    const out = path.join(root, "run");
    const first = await main([
      "crack", "--authorized", "--algo", "md5", "--hash", hash, "--wordlist", wordlist,
      "--out", out, "--max-candidates", "3", "--checkpoint-interval", "2",
    ]);
    assert.equal(first.stopped, "maxCandidates");
    assert.equal(first.crackedCount, 0);
    const checkpoint = JSON.parse(await readFile(path.join(out, "checkpoint.json"), "utf8"));
    assert.equal(checkpoint.position, 3);
    assert.equal(checkpoint.remaining.length, 1);

    const resumed = await main(["crack", "--authorized", "--resume", path.join(out, "checkpoint.json"), "--wordlist", wordlist, "--out", out]);
    assert.equal(resumed.stopped, "allCracked");
    assert.equal(resumed.crackedCount, 1);
    assert.equal(resumed.cracked[0].password, "target");
    assert.equal(resumed.skipped, 3);

    const other = path.join(root, "wl2.txt");
    await writeFile(other, "different\n");
    await assert.rejects(
      main(["crack", "--authorized", "--resume", path.join(out, "checkpoint.json"), "--wordlist", other]),
      /Resume inputs do not match/,
    );
  } finally { await rm(root, { recursive: true }); }
});
