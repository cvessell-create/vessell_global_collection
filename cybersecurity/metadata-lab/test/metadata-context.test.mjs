import assert from "node:assert/strict";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { execFileSync } from "node:child_process";
import test from "node:test";
import { evaluateProposedMfaGate } from "../../authentication/authentication-gate.mjs";
import {
  compareEntryNameWithAsciiPolicy,
  summarizeFinderMetadata,
} from "../metadata-context.mjs";
import { fileURLToPath } from "node:url";

const report = () => ({
  schemaVersion: 1,
  source: { sha256: "a".repeat(64) },
  records: [
    {
      entryName: "network-lab",
      recordCode: "dscl",
      valueType: "bool",
      value: true,
      interpretation: {
        status: "REVERSE_ENGINEERED_INTERPRETATION_NOT_APPLE_SPECIFICATION",
      },
    },
    {
      entryName: "notes.txt",
      recordCode: "extn",
      valueType: "ustr",
      value: "txt",
      interpretation: null,
    },
  ],
  authenticationDecisionInfluence: false,
});

test("metadata is summarized as context, not an authentication signal", () => {
  const context = summarizeFinderMetadata(report());
  assert.deepEqual(context, {
    kind: "LOCAL_METADATA_CONTEXT",
    sourceSha256: "a".repeat(64),
    recordCount: 2,
    interpretedRecordCount: 1,
    uninterpretedRecordCount: 1,
    authenticationDecisionInfluence: false,
  });
  assert.throws(
    () => evaluateProposedMfaGate({
      primaryCredentialValid: true,
      secondFactorValid: true,
      challengeWithinValidity: true,
      replayValid: true,
      challengeStateValid: true,
      metadataContext: context,
    }),
    /exactly/,
  );
});

test("ASCII policy produces a display-only derivative and preserves evidence", () => {
  const sourceRecord = {
    entryName: "network-lab",
    recordCode: "dscl",
    valueType: "bool",
    value: true,
  };
  const original = structuredClone(sourceRecord);
  const comparison = compareEntryNameWithAsciiPolicy(sourceRecord, {
    case: { 1: 1 },
  });

  assert.deepEqual(comparison, {
    kind: "DISPLAY_ONLY_ASCII_POLICY_COMPARISON",
    originalEntryName: "network-lab",
    derivedDisplayName: "Network-lab",
    sourcePolicyGate: "FAIL",
    derivedPolicyGate: "PASS",
    mismatchCount: 1,
    changedPositions: [1],
    lengthPreserved: true,
    idempotent: true,
    sourceRecordMutated: false,
    authenticationDecisionInfluence: false,
  });
  assert.deepEqual(sourceRecord, original);
});

test("ASCII analysis rejects redacted and non-ASCII names instead of normalizing", () => {
  assert.throws(
    () => compareEntryNameWithAsciiPolicy({ entryName: null }, {}),
    /included entry name/,
  );
  assert.throws(
    () => compareEntryNameWithAsciiPolicy({ entryName: "café" }, {}),
    /ASCII/,
  );
});

test("metadata reports must explicitly exclude authentication influence", () => {
  const invalid = report();
  invalid.authenticationDecisionInfluence = true;
  assert.throws(() => summarizeFinderMetadata(invalid), /must not influence/);
  assert.throws(() => summarizeFinderMetadata({ schemaVersion: 1, records: [] }), /invalid/);
});

test("report CLI keeps ASCII comparisons separate from authentication context", async () => {
  const root = await mkdtemp(path.join(tmpdir(), "metadata-context-"));
  try {
    const reportPath = path.join(root, "report.json");
    await writeFile(reportPath, JSON.stringify(report()));
    const script = fileURLToPath(new URL("../analyze-report.mjs", import.meta.url));
    const output = execFileSync(
      process.execPath,
      [script, reportPath, '{"case":{"1":1}}'],
      { encoding: "utf8" },
    );
    const result = JSON.parse(output);
    assert.equal(result.metadataContext.recordCount, 2);
    assert.equal(result.asciiComparisons.length, 2);
    assert.equal(result.asciiComparisons[0].derivedDisplayName, "Network-lab");
    assert.equal(result.authenticationDecisionInfluence, false);
    assert.deepEqual(JSON.parse(await readFile(reportPath, "utf8")), report());
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
