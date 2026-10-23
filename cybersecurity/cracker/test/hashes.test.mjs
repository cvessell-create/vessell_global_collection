import assert from "node:assert/strict";
import test from "node:test";
import { createHash } from "node:crypto";
import { ALGORITHMS, ALGORITHM_NAMES, getAlgorithm, identify, normalizeHash, resolveParams } from "../hashes.mjs";

test("fast hashes match independent known vectors", () => {
  assert.equal(ALGORITHMS.md5.hex("password"), "5f4dcc3b5aa765d61d8327deb882cf99");
  assert.equal(ALGORITHMS.sha1.hex("password"), "5baa61e4c9b93f3f0682250b6cf8331b7ee68fd8");
  assert.equal(ALGORITHMS.sha256.hex("password"), "5e884898da28047151d0e56f8dc6292773603d0d6aabbdd62a11ef721d1542d8");
  assert.equal(ALGORITHMS.ntlm.hex("password"), "8846f7eaee8fb117ad06bdd830b7586c");
});

test("sha224/384/512 registry entries are wired to the right digest and length", () => {
  for (const name of ["sha224", "sha384", "sha512"]) {
    assert.equal(ALGORITHMS[name].hex("password"), createHash(name).update("password", "utf8").digest("hex"));
    assert.equal(ALGORITHMS[name].hex("x").length, ALGORITHMS[name].hexLength);
  }
});

test("identify suggests candidates by hex length", () => {
  assert.deepEqual(identify("5f4dcc3b5aa765d61d8327deb882cf99").candidates.sort(), ["md5", "ntlm"]);
  assert.deepEqual(identify("5e884898da28047151d0e56f8dc6292773603d0d6aabbdd62a11ef721d1542d8").candidates, ["sha256"]);
  assert.equal(identify("abcd").candidates.length, 0);
  assert.throws(() => identify("xyz"));
  assert.throws(() => normalizeHash("abc"));
});

test("KDF parameters validate and resolve with defaults", () => {
  assert.equal(resolveParams("md5"), undefined);
  assert.deepEqual(resolveParams("pbkdf2"), { iterations: 100000, keyLength: 32, digest: "sha256" });
  assert.deepEqual(resolveParams("pbkdf2", { iterations: 5000, digest: "sha512" }), { iterations: 5000, keyLength: 32, digest: "sha512" });
  for (const bad of [{ iterations: 0 }, { digest: "md5" }, { keyLength: 8 }]) assert.throws(() => resolveParams("pbkdf2", bad));
  for (const bad of [{ N: 3 }, { r: 0 }, { p: 100 }]) assert.throws(() => resolveParams("scrypt", bad));
  assert.throws(() => getAlgorithm("md4"));
  assert.ok(ALGORITHM_NAMES.includes("scrypt"));
});
