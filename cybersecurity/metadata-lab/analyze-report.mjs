#!/usr/bin/env node
import { readFile } from "node:fs/promises";
import {
  compareEntryNameWithAsciiPolicy,
  summarizeFinderMetadata,
} from "./metadata-context.mjs";

async function main(args) {
  if (args.length < 1 || args.length > 2) {
    throw new Error(
      "Usage: node analyze-report.mjs REPORT.json [ASCII_POLICY_JSON]",
    );
  }

  const report = JSON.parse(await readFile(args[0], "utf8"));
  const context = summarizeFinderMetadata(report);
  const comparisons = [];

  if (args[1] !== undefined) {
    const policy = JSON.parse(args[1]);
    for (const record of report.records) {
      if (record.entryName !== null && record.entryName !== undefined) {
        comparisons.push(compareEntryNameWithAsciiPolicy(record, policy));
      }
    }
  }

  process.stdout.write(`${JSON.stringify({
    metadataContext: context,
    asciiComparisons: comparisons,
    authenticationDecisionInfluence: false,
  }, null, 2)}\n`);
}

main(process.argv.slice(2)).catch((error) => {
  if (!(error instanceof Error)) throw error;
  console.error(`ERROR: ${error.message}`);
  process.exitCode = 1;
});
