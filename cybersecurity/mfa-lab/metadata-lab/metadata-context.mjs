import { measure, transform } from "../../password-lab/formulas.mjs";

const SHA256 = /^[a-f0-9]{64}$/;

export function summarizeFinderMetadata(report) {
  if (!report || typeof report !== "object" || report.schemaVersion !== 1
      || !report.source || !SHA256.test(report.source.sha256)
      || !Array.isArray(report.records)) {
    throw new Error("Unsupported or invalid Finder metadata report");
  }
  if (report.authenticationDecisionInfluence !== false) {
    throw new Error("Finder metadata must not influence authentication decisions");
  }

  const interpretedRecords = report.records.filter(
    (record) => record.interpretation?.status
      === "REVERSE_ENGINEERED_INTERPRETATION_NOT_APPLE_SPECIFICATION",
  ).length;

  return {
    kind: "LOCAL_METADATA_CONTEXT",
    sourceSha256: report.source.sha256,
    recordCount: report.records.length,
    interpretedRecordCount: interpretedRecords,
    uninterpretedRecordCount: report.records.length - interpretedRecords,
    authenticationDecisionInfluence: false,
  };
}

export function compareEntryNameWithAsciiPolicy(record, policy) {
  if (!record || typeof record !== "object" || typeof record.entryName !== "string") {
    throw new Error("An included entry name is required for an ASCII comparison");
  }
  const result = measure(record.entryName, policy);
  const changedPositions = [...record.entryName].flatMap((character, index) =>
    character === result.output[index] ? [] : [index + 1],
  );
  const repeatedOutput = transform(result.output, policy);

  return {
    kind: "DISPLAY_ONLY_ASCII_POLICY_COMPARISON",
    originalEntryName: record.entryName,
    derivedDisplayName: result.output,
    sourcePolicyGate: result.gate,
    derivedPolicyGate: result.compliantOutput ? "PASS" : "FAIL",
    mismatchCount: result.mismatches,
    changedPositions,
    lengthPreserved: record.entryName.length === result.output.length,
    idempotent: repeatedOutput === result.output,
    sourceRecordMutated: false,
    authenticationDecisionInfluence: false,
  };
}
