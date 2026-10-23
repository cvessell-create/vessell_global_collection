# Authorized evidence toolkit and personal networking coursework

Personal, local-only project. Nothing here is automatically published or added
to VessellFramework. The program uses Node built-ins; no npm packages are required.
Run `node toolkit.mjs --help` and `npm test` from this folder.

## What is implemented

| Command | Behavior |
|---|---|
| `scope` | Validate a user-supplied authorization record without network access |
| `inspect` | One authorized HTTP GET; observe selected headers; discover media/caption/PDF references in static HTML |
| `search` | Panopto adapter or user-reviewed declarative JSON index adapter; search each distinct seed word, expand newly recovered speech words, preserve full result text |
| `replay` | Run the same extraction offline against saved per-query primary responses |
| `ingest` | Import local TXT, Markdown, HTML, VTT, SRT or JSON; preserve original bytes |
| `transcribe` | Run installed FFmpeg and Whisper locally on an existing local media file; emit TXT/SRT/VTT/JSON |

This is an extraction and evidence-collection foundation for authorized
security assessments, **not a complete penetration-testing engine**.
It does not exploit systems, scan ports, authenticate, bypass permissions,
download DRM-protected media, OCR PDFs, or automatically support every platform.
The cybersecurity skill describes the larger assessment lifecycle, but those
additional activities are not implemented or authorized by creating a skill.

## Authorization first

Copy [authorization.example.json](./authorization.example.json) to a private
authorization file. Replace the placeholder authorizer/expiry, explicitly set
`authorized: true`, and declare real targets only after obtaining permission.

Each target is an exact origin plus canonical path prefix:

```json
{"origin":"https://your-authorized-host.example","pathPrefix":"/approved"}
```

`/approved` covers itself and `/approved/...`, not `/approved-other`.
Declare individual service paths when possible. Use `inspect` and/or `search`
as allowed actions. Authorization is an operator assertion, not proof of legal
permission. No targets have been supplied for live penetration testing.

Network commands enforce expiry, request/response limits, pacing and origin/path
matching. Redirects are blocked, not followed. The program is a local CLI, not a
server-side fetch service. HTTPS is required for authorized network targets;
plain HTTP is accepted only for numeric loopback test fixtures. Header
observations and accessible content are not automatically vulnerabilities. Do
not supply secrets in URLs or adapters.
There is no cookie/token import. Browser-authenticated sources can be reviewed
interactively and exported through legitimate platform controls.

## Examples

Run with a **new output directory** each time. Existing evidence is never overwritten.

```sh
node toolkit.mjs scope --file authorization.json
node toolkit.mjs inspect --url 'https://your-authorized-host.example/approved' \
  --scope authorization.json --out runs/inspection-001
node toolkit.mjs ingest --file /path/to/captions.vtt --out runs/captions-001
node toolkit.mjs transcribe --file /path/to/lecture.mp4 \
  --model /path/to/ggml-model.bin --out runs/transcription-001
node toolkit.mjs search --url 'https://your-authorized-host.example/Panopto/Pages/Viewer.aspx?id=RECORDING_UUID' \
  --seed runs/transcription-001/transcript.txt \
  --scope authorization.json --out runs/search-001
```

FFmpeg and whisper-cli are separate optional prerequisites. No dependencies or
models are downloaded by the program. A multilingual model is needed for
multilingual recognition; English-only models remain English-only.
The standalone media command consumes a local file; it does not capture browser
audio or automatically follow a discovered media URL.

### Other indexed platforms

Inspect the actual authorized browser request and primary JSON response first.
Supply `--adapter adapter.json` instead of `--url`. An adapter contains:

```json
{
  "endpoint": "https://your-authorized-host.example/approved/search",
  "queryField": "q",
  "parameters": {"recording": "YOUR_RECORDING"},
  "eventsField": "segments",
  "fields": {"id": "id", "time": "startSeconds", "text": "fullText", "type": "kind"},
  "speechTypes": ["speech"]
}
```

Only flat JSON fields, URL-encoded POST parameters and numeric second timestamps
are supported. Optional `errorField` requires that response field to equal false.
No script execution or arbitrary adapter code is supported. Responses must be
validated against the platform schema; a generic adapter is not universal access.

## Evidence and limits

Outputs include a manifest, source hashes, selected observations, original local
bytes or search responses, and source-separated speech/other-index text.
Hashes establish byte identity, not truth or permission.
Search JSON includes queried words, counts, raw responses, query-limit status,
and `NOT_VERIFIED` completeness. A failed request fails the run explicitly.
Partial output remains labeled failed; do not treat it as a finished transcript.
No external service receives recordings for transcription.

Machine transcripts, slide OCR and generated notes are distinct sources, not
independent corroboration. Search vocabulary closure does not establish complete
speech recovery. A missing caption button does not prove an index is absent.
Review exact wording, ambiguous technical terms, timestamps and source material.

## Personal skills and course materials

- `~/.copilot/skills/authorized-assessment-extraction/SKILL.md`: authorization,
  discovery, extraction and cybersecurity-assessment workflow.
- `~/.copilot/skills/networking-course/SKILL.md`: incremental course study workflow.
- [Week 1 notes](./courses/networking/week-01/notes.md): generated, source-linked
  study notes, not an instructor answer key.
- [Course index](./courses/networking/README.md): future-week organization.

Skills are on-demand; installation does not guarantee the running chat has
rediscovered them. Reload/restart the chat or explicitly reference the skill.

## Validation

Run `npm test` for unit and end-to-end loopback fixtures. Tests do not scan
external hosts. Historical Week 1 extraction metrics and the offline replay
result are recorded separately in [the source record](./courses/networking/week-01/source-record.json).
The initial measured checks are recorded in [validation.json](./validation.json):
19 tests passed, exact offline reproduction of 345 source events, and a real
12-second local-transcription smoke test. Run `npm run validate:course` to
recheck the preserved replay/source match and personal skill references.
Local speech recognition is not validated for accuracy by successful output writes.
The media command compares original audio-stream duration with extracted WAV
duration before recognition; a discrepancy over the larger of one second or
0.1% fails explicitly. This detects truncation, not transcription accuracy.
