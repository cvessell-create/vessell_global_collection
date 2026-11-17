import { createHash } from "node:crypto";
import { mkdir, readFile, realpath, writeFile } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";

const hash = (bytes) => createHash("sha256").update(bytes).digest("hex");
const STATUSES = ["pending", "captured", "not_observed", "reviewed"];
const ITEM_TEXT_FIELDS = ["section", "requirement", "suggestedFilename", "captureTime",
  "screenshotPath", "observation", "interpretation", "review"];

export function validateLabRecord(record) {
  if (record?.version !== 1 || record.kind !== "lab-evidence-record"
      || typeof record.lab !== "string" || !record.lab.trim()
      || typeof record.course !== "string" || typeof record.student !== "string"
      || typeof record.source?.status !== "string"
      || !Array.isArray(record.items) || !record.items.length) {
    throw new Error("Invalid lab record: version 1, kind, lab, course, student, source.status and items required");
  }
  const d = record.deliverable;
  if (d && ([d.created, d.uploaded, d.studentConfirmed].some((v) => typeof v !== "boolean")
      || (d.uploaded && !d.studentConfirmed))) {
    throw new Error("Deliverable flags must be booleans; uploaded requires studentConfirmed");
  }
  const ids = new Set();
  for (const item of record.items) {
    if (typeof item.id !== "string" || !/^[A-Za-z0-9][A-Za-z0-9.-]*$/.test(item.id) || ids.has(item.id)) {
      throw new Error("Invalid or duplicate evidence item id");
    }
    ids.add(item.id);
    if (!STATUSES.includes(item.status)) {
      throw new Error(`Invalid status for item ${item.id}: expected ${STATUSES.join("/")}`);
    }
    for (const key of ITEM_TEXT_FIELDS) {
      if (typeof item[key] !== "string") throw new Error(`Invalid field ${key} for item ${item.id}`);
    }
    if (item.screenshotPath && (path.isAbsolute(item.screenshotPath)
        || item.screenshotPath.split(/[\\/]/).includes(".."))) {
      throw new Error(`Screenshot path for item ${item.id} must stay inside the record folder`);
    }
    if (["captured", "reviewed"].includes(item.status)
        && (!item.captureTime.trim() || !item.screenshotPath.trim() || !item.observation.trim())) {
      throw new Error(`Item ${item.id} marked ${item.status} without captureTime, screenshotPath and observation`);
    }
    if (item.status === "reviewed" && !item.review.trim()) {
      throw new Error(`Item ${item.id} marked reviewed without a review note`);
    }
    if (item.status === "not_observed" && !item.observation.trim()) {
      throw new Error(`Item ${item.id} marked not_observed without an explanation in observation`);
    }
  }
  return record;
}

export async function exportRows(record, recordDir) {
  const root = await realpath(path.resolve(recordDir));
  const rows = [];
  for (const item of record.items) {
    let sha256 = "NOT_AVAILABLE";
    let bytes = 0;
    if (item.screenshotPath.trim()) {
      if (path.isAbsolute(item.screenshotPath) || item.screenshotPath.split(/[\\/]/).includes("..")) {
        throw new Error(`Screenshot path for item ${item.id} must stay inside the record folder`);
      }
      try {
        const resolved = await realpath(path.resolve(root, item.screenshotPath));
        if (!resolved.startsWith(`${root}${path.sep}`)) {
          throw new Error(`Evidence symlink for item ${item.id} leaves the record folder`);
        }
        const data = await readFile(resolved);
        sha256 = hash(data);
        bytes = data.length;
      } catch (error) {
        if (error.message?.includes("leaves the record folder")) throw error;
        sha256 = "FILE_NOT_FOUND";
      }
    }
    rows.push({
      id: item.id, section: item.section, requirement: item.requirement,
      suggestedFilename: item.suggestedFilename, status: item.status,
      captureTime: item.captureTime, screenshotPath: item.screenshotPath,
      sha256, bytes, observation: item.observation,
      interpretation: item.interpretation, review: item.review,
    });
  }
  return rows;
}

const CSV_COLUMNS = ["id", "section", "requirement", "suggestedFilename", "status",
  "captureTime", "screenshotPath", "sha256", "bytes", "observation", "interpretation", "review"];
const csvField = (value) => {
  const text = String(value);
  return /[",\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
};

export function toCsv(rows) {
  const lines = [CSV_COLUMNS.join(",")];
  for (const row of rows) lines.push(CSV_COLUMNS.map((c) => csvField(row[c])).join(","));
  return `${lines.join("\n")}\n`;
}

export async function buildRawExport(recordFile, out) {
  const bytes = await readFile(recordFile);
  const record = validateLabRecord(JSON.parse(bytes.toString("utf8")));
  const rows = await exportRows(record, path.dirname(path.resolve(recordFile)));
  const counts = {};
  for (const status of STATUSES) counts[status] = rows.filter((r) => r.status === status).length;
  const raw = {
    generatedAt: new Date().toISOString(),
    lab: record.lab,
    course: record.course,
    student: record.student,
    sourceStatus: record.source.status,
    recordSha256: hash(bytes),
    counts,
    totalItems: rows.length,
    rows,
  };
  await mkdir(out, { recursive: true });
  await writeFile(path.join(out, "lab-raw-data.json"), `${JSON.stringify(raw, null, 2)}\n`, { flag: "wx" });
  await writeFile(path.join(out, "lab-raw-data.csv"), toCsv(rows), { flag: "wx" });
  return raw;
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  const [command, ...args] = process.argv.slice(2);
  const usage = `Usage:
  node scripts/lab-record.mjs validate --record RECORD.json
  node scripts/lab-record.mjs export --record RECORD.json --out NEW_DIRECTORY`;
  const run = async () => {
    if (command === "validate" && args[0] === "--record" && args.length === 2) {
      const record = validateLabRecord(JSON.parse(await readFile(args[1], "utf8")));
      console.log(`VALID: ${record.items.length} evidence items (${record.items.filter((i) => i.status !== "pending").length} recorded)`);
    } else if (command === "export" && args[0] === "--record" && args[2] === "--out" && args.length === 4) {
      const raw = await buildRawExport(args[1], args[3]);
      console.log(JSON.stringify({ out: args[3], totalItems: raw.totalItems, counts: raw.counts }, null, 2));
    } else {
      console.error(usage);
      process.exitCode = 2;
    }
  };
  run().catch((error) => { console.error(`ERROR: ${error.message}`); process.exitCode = 1; });
}
