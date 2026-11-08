import assert from "node:assert/strict";
import { readFile, writeFile, access } from "node:fs/promises";
import path from "node:path";
import { homedir } from "node:os";
import { fileURLToPath } from "node:url";
import { digest, words } from "../toolkit.mjs";

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const week = path.join(root, "courses/networking/week-01");
const replayDirectory = path.join(root, "runs/week-01-offline-replay");
const original = JSON.parse(await readFile(path.join(week, "sources/search-extraction.json"), "utf8"));
const replay = JSON.parse(await readFile(path.join(replayDirectory, "search-results.json"), "utf8"));
const manifest = JSON.parse(await readFile(path.join(replayDirectory, "manifest.json"), "utf8"));
const key = (e) => JSON.stringify([e.id, e.seconds, e.type, e.text]);
assert.deepEqual(replay.events.map(key).sort(), original.events.map(key).sort());
assert.equal(manifest.requests, 0);
assert.equal(manifest.queries, 901);
assert.equal(replay.queryLimitHit, false);
const queried = new Set(replay.queries.map((q) => q.query));
const speech = replay.events.filter((e) => e.type === "MachineTranscript");
for (const term of words(speech.map((e) => e.text).join(" "))) assert(queried.has(term), `Unsearched source word: ${term}`);
assert.equal(speech.length, 246);
assert.equal(new Set(speech.map((e) => e.id)).size, speech.length);
for (let i = 1; i < replay.events.length; i++) assert(replay.events[i].seconds >= replay.events[i - 1].seconds);

const skills = [];
const linkedFiles = [];
for (const name of ["authorized-assessment-extraction", "networking-course"]) {
  const file = path.join(homedir(), ".copilot/skills", name, "SKILL.md");
  const text = await readFile(file, "utf8");
  assert(text.startsWith("---\n"));
  const frontmatter = text.split("---\n")[1];
  assert(frontmatter.includes(`name: ${name}\n`));
  const description = frontmatter.match(/^description: "([^"\n]+)"$/m)?.[1];
  assert(description && description.length <= 1024);
  for (const link of text.matchAll(/\]\((\/[^)]+)\)/g)) linkedFiles.push(link[1]);
  skills.push({ name, file, sha256: digest(text), frontmatter: "name/quoted-description validated", freshSessionDiscovery: "NOT_TESTED" });
}
const sources = {};
for (const name of ["search-transcript.txt", "search-slides.txt", "local-whisper-transcript.txt", "local-whisper-transcript.srt", "search-extraction.json"]) {
  const relative = `sources/${name}`;
  sources[relative] = { sha256: digest(await readFile(path.join(week, relative))) };
}
const record = {
  className: "Networking",
  classNameStatus: "PROVISIONAL_OWNER_LABEL",
  officialCourseCode: "NOT_SUPPLIED",
  textbookEdition: "NOT_SUPPLIED",
  lecture: { title: "Week 1 Lecture", sourceUrl: original.sourceUrl, lectureDate: "NOT_SUPPLIED" },
  historicalExtraction: {
    extractedAt: original.extractedAt,
    distinctQueries: original.scope.distinctQueries,
    speechSegments: speech.length,
    speechWords: speech.map((e) => e.text).join(" ").trim().split(/\s+/).length,
    slideAndHeadingEntries: original.counts.slideEvents,
    humanVerified: false, completeness: "NOT_VERIFIED",
  },
  offlineReplay: {
    validatedAt: new Date().toISOString(),
    queries: manifest.queries, events: replay.events.length, requests: manifest.requests,
    exactOriginalEventsMatch: true, allRecoveredSpeechWordsSearched: true,
    queryLimitHit: false,
    result: "../../../runs/week-01-offline-replay/search-results.json",
    resultSha256: digest(await readFile(path.join(replayDirectory, "search-results.json"))),
  },
  sourceFiles: sources,
  skills,
  interpretation: "Notes are assistant-generated derivatives, not instructor answers. Machine output is not human-verified; the two recognition passes share the same underlying lecture.",
  notChecked: ["Human word-for-word audio review", "Instructor answer key", "Original slide deck", "Current class schedule", "Live penetration-test targets", "Universal platform support", "Fresh-session skill discovery"],
};
for (const file of linkedFiles) await access(file);
await writeFile(path.join(week, "source-record.json"), `${JSON.stringify(record, null, 2)}\n`);
console.log(JSON.stringify({ exactReplayMatch: true, speechSegments: speech.length, queries: queried.size, validatedSkills: skills.map((s) => s.name), liveExternalRequests: 0 }, null, 2));
