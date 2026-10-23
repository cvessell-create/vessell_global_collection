import assert from "node:assert/strict";
import test from "node:test";
import { md4, ntlm } from "../md4.mjs";

test("MD4 matches RFC 1320 test vectors", () => {
  const vectors = [
    ["", "31d6cfe0d16ae931b73c59d7e0c089c0"],
    ["a", "bde52cb31de33e46245e05fbdbd6fb24"],
    ["abc", "a448017aaf21d8525fc10ae87aa6729d"],
    ["message digest", "d9130a8164549fe818874806e1c7014b"],
    ["abcdefghijklmnopqrstuvwxyz", "d79e1c308aa5bbcdeea8ed63df412da9"],
    ["12345678901234567890123456789012345678901234567890123456789012345678901234567890", "e33b4ddc9c38f2199c3e7b164fcc0536"],
  ];
  for (const [input, expected] of vectors) assert.equal(md4(Buffer.from(input, "ascii")).toString("hex"), expected);
});

test("NTLM matches known hashes (MD4 of UTF-16LE)", () => {
  assert.equal(ntlm(""), "31d6cfe0d16ae931b73c59d7e0c089c0");
  assert.equal(ntlm("password"), "8846f7eaee8fb117ad06bdd830b7586c");
  assert.equal(ntlm("Password123"), "58a478135a93ac3bf058a5ea0e8fdb71");
  assert.throws(() => md4("not a buffer"));
  assert.throws(() => ntlm(123));
});
