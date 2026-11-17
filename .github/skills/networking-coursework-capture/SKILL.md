---
name: networking-coursework-capture
description: Use when adding networking lectures, slides, ebook access notes, lab demonstrations, student lab evidence, or incremental study materials to this course repository.
---

# Networking coursework capture and study

Use this skill to extend a course week from owner-supplied materials. It is
on-demand study guidance, not authorization to access accounts, perform lab
actions, submit coursework or publish copyrighted sources.

## Intake and source boundaries

1. Confirm the exact course/week, supplied sources, requested local outputs,
   access method, retention location, and any network request/byte/deadline
   limits. Do not expand recording IDs, sites or lab targets.
2. Use normal access only. Stop if a source requires bypassing sign-in, a
   permission boundary or a media-download restriction. Do not import browser
   cookies, scrape private session stores, save credentials, or treat a URL or
   signed-in state as authorization.
3. Before copying third-party material, open its primary license or rights
   grant and check whether it covers this file and repository. Treat unknown or
   proprietary material as blocked for import. Keep owner assertions separate
   from independently opened license evidence.
4. Preserve source files only when allowed. Otherwise retain concise source
   metadata, a hash when locally available, citations and original study
   synthesis; do not reproduce ebook chapters, slides or full transcripts.
5. Keep instructor speech, OCR, publisher material, machine transcripts,
   assistant explanations and student corrections as distinct evidence types.
   Derivatives of one source are not independent corroboration.

## Bounded capture

- Inspect the normal player and its visible controls before selecting a capture
  method. Use only a documented, observed source interface and the authorized
  request budget. Stop on denial, expiry, an uncertain response schema or a
  need for a new technique.
- Use the course toolkit's documented Panopto search adapter only for an
  explicitly authorized recording. Record the adapter, scope, request count,
  timestamps, limits and result counts. Search closure is not proof of complete
  speech coverage.
- Download full media only if ordinary player controls offer that download and
  the owner permits it within the size budget. Transcribe only a local,
  authorized file using installed FFmpeg, `whisper-cli` and a local model.
  Never claim a transcript is accurate because the command succeeded.
- Keep original video, audio, screenshot, caption, OCR, Whisper, search JSON
  and notes separate. Preserve timestamps and hashes without treating hashes
  as proof of authenticity or truth.

## Study and lab records

1. Add or update `week-NN/notes.md`, `prelab.md` when relevant, and
   `source-record.json`. Put original captures under `week-NN/sources/<id>/`
   and update the networking course index.
2. Derive objectives, a topic map, short recall prompts, applied reasoning and
   decision trees from supplied evidence. Cite the source locator for claims.
   Match technical qualifiers and verify apparent transcript errors before
   correcting them. Do not invent an instructor answer key.
3. For each lab step, record the actual instruction, observed before-state,
   student's action, assistant suggestion, student's decision, action
   performed, output, explanation and review status separately.
4. Use `NOT_SUPPLIED`, `NOT_OBSERVED` and `NOT_VERIFIED` for missing facts.
   Do not create a typical topology, command, address, result or permission.
5. Do not execute commands in a live or school network. Keep any lab action
   inside the supplied isolated teaching environment and let the student
   perform it. Do not store passwords, access tokens, unrelated chat or raw
   keystrokes; summarize only visible, relevant decisions and outcomes.
6. Human review must compare the exact source and rendered preview. Keep
   student corrections, assistant drafts and released/submitted versions
   separate; do not mark a task complete without the required evidence.

## Lab process records and raw data output

The coursework toolkit provides a machine-readable lab evidence workflow in
`cybersecurity/lecture-tools-and-coursework`:

1. Seed a `week-NN/lab-NN-record.json` (`kind: "lab-evidence-record"`) from the
   supplied assignment checklist only — one item per required capture with
   `pending` status and empty evidence fields. Copy the structure of
   [`courses/networking/week-04/lab-04-record.json`](../../../cybersecurity/lecture-tools-and-coursework/courses/networking/week-04/lab-04-record.json).
   Do not invent steps, values or filenames the assignment did not supply.
2. As the student performs the lab, update each item with the observed
   `captureTime`, relative `screenshotPath`, and `observation`; keep the
   student's `interpretation` and reviewer `review` fields distinct. Statuses
   are `pending`, `captured`, `not_observed` (requires an explanation) and
   `reviewed` (requires a review note). There is no "submitted" status, and
   `deliverable.uploaded` cannot be set without `studentConfirmed`.
3. Validate and export from the toolkit directory:

   ```sh
   npm run lab:record -- validate --record courses/networking/week-04/lab-04-record.json
   npm run lab:record -- export --record courses/networking/week-04/lab-04-record.json --out /path/to/new-raw-output
   ```

   The export writes raw data (`lab-raw-data.json` and `lab-raw-data.csv`): one
   row per evidence item with status, capture time, screenshot path, SHA-256
   and byte count of each present evidence file, observation, interpretation
   and review. Missing files export as `FILE_NOT_FOUND` and unset paths as
   `NOT_AVAILABLE`; a hash proves file identity, not accuracy or truth.
4. Validation passing means the record is well-formed; it does not mean the
   lab was performed, the evidence is correct, or the deliverable was
   submitted. Only student-confirmed evidence and review can establish those.

## Creating a future skill from repeated coursework

Create a separate skill only when requested. Derive it from repeated,
source-supported tasks: state its trigger and scope, ordered workflow, required
evidence, stop conditions, human decisions, privacy/license boundaries and
validation. Link active repository files, not archived examples. Review all
paths and claims against the actual files; a skill documents a workflow but
does not prove capability, grant access or replace human approval.
