# Personal networking course

Provisional name: Networking. Official course number: NOT_SUPPLIED.
The course references *Fundamentals of Communications and Networking*, Third
Edition (Jones & Bartlett Learning). Original study derivatives below are
separate from licensed publisher material; some source captures remain local.

| Week | Topics | Status |
|---|---|---|
| [01](./week-01/notes.md) | Communications evolution, business requirements, OSI/TCP-IP, switching and routing | Machine sources preserved; generated notes awaiting owner review |
| [02](./week-02/notes.md) | Chapters 4-5: physical/data link, Ethernet, IP addressing and transport | Original notes, diagrams and concept JSON; selected-source review, exact course week NOT_VERIFIED |
| [03](./week-03/notes.md) | TCP/UDP comparison, specialties, SYN floods and reflection/amplification | RFC-grounded draft plus timestamped paraphrases of owner-supplied video transcript; no audio verification; exact course week NOT_VERIFIED |
| [04](./week-04/notes.md) | Layer 2 switching/VLANs, redundancy, Layer 3 routing, ACLs | Study guide and searchable pre-lab; Lab 4 assignment supplied, execution/screenshots pending; Lab 5 and essay not supplied |

## Ethernet assignment

The [Ethernet paper draft](assignments/ethernet/response.md) and
[Word document](assignments/ethernet/ethernet-networks.docx) address media access,
collision/broadcast domains, representative speed/reach limits, historical LAN
alternatives and Ethernet adoption. The [source record](assignments/ethernet/source-record.json)
distinguishes opened public references from virtual-lab observations. This is an
assistant-authored draft awaiting student review, not submitted work.

## TCP/UDP discussion resource

Open the [discussion response](week-03/response.md), [searchable notes](week-03/notes.md),
[structured knowledge](week-03/knowledge.json) and
[collection record](week-03/source-record.json). Video chapter links and
timestamped paraphrases support revisiting the player. The owner supplied the
transcript after initial browser failures; those attempts remain recorded.
The existing index reads the notes automatically as assistant-written material.
No new downloader, model install, account action or attack-testing tool is added.

## Chapter 4-5 concept resource

The [whole-book topic guide](book-guide/notes.md) covers all 15 chapter
headings with original explanations and study tasks. Its
[chapter map](book-guide/chapter-map.json) distinguishes selected-section
access from contents-only coverage. It is not a full-book extraction.

The [Chapter 6 study notes](book-guide/chapter-06-notes.md) are an original
study synthesis of the owner-supplied *Network Concepts Week 3* slide deck.
The [source record](book-guide/chapter-06-source-record.json) records its
provenance and limits. The ebook chapter was not scraped, and the publisher
slide deck remains outside the repository because redistribution permission
was not documented.

Open the [original notes](week-02/notes.md), [diagrams](week-02/diagrams.md)
and [machine-readable concepts](week-02/concepts.json). The
[source record](week-02/source-record.json) states the selected sections read
and the unresolved viewer/printed-page numbering. This is not the entire book.

The existing local retrieval tool indexes `notes.md` and `prelab.md` as
assistant-written derivatives, including `book-guide/notes.md`. Build a fresh
index outside this source folder:

```sh
node knowledge.mjs build --course courses/networking --out /absolute/new/networking-index.json
node knowledge.mjs ask --index /absolute/new/networking-index.json --prompt "TCP encryption"
```

Run those commands from the coursework toolkit root. BM25 retrieval does not
train a model. Existing lecture sources in a whole-course index retain their
own sharing restrictions; do not publish that index as part of this source commit.

## Week 4 Layer 2 and Layer 3 study guide

The [Week 4 guide](week-04/notes.md) connects the lecture to earlier course
materials, adds source-linked Layer 2/Layer 3 explanations, applied decision
trees, recall questions, and an evidence-to-study workflow. The
[pre-lab guide](week-04/prelab.md) adds retrieval practice and a human/assisted
evidence log without inventing lab steps. The student-supplied Lab 4
requirements are organized in a searchable [preparation worksheet](week-04/lab-04-preparation.md)
with a separate [assignment source record](week-04/lab-04-source-record.json);
no screenshots or lab results have been supplied. The machine-readable
[Lab 4 evidence record](week-04/lab-04-record.json) seeds the same 13 captures
for the toolkit's `lab:record` validate/export commands, which emit raw
JSON/CSV data with per-item status, timestamps and evidence hashes. The Week 4
[source record](week-04/source-record.json) distinguishes primary references
from machine-derived lecture evidence and lists unresolved human-review and
lab checks. The earlier lecture's Panopto capture remains local and is excluded
from this repository update because redistribution rights were not verified.
The two demonstration searches are recorded as measurements; their raw index
text is not included. No capture is an audio-verified transcript. The reusable
[coursework capture skill](../../../../.github/skills/networking-coursework-capture/SKILL.md)
describes bounded, incremental source intake and lab-to-study updates.

The [Week 4 runbook](week-04/lab-and-research-runbook.md) sequences Lab 4, Lab 5,
and the essay. Lab 5 and essay requirements remain `NOT_SUPPLIED`.

The searchable index recognizes nested `speech.txt`, `other-index-text.txt`,
`transcript.srt`, and `transcript.vtt` captures under week `sources/`
directories. Build a fresh index after adding notes or captures; results remain
extractive and cite their source path, timestamp, source type and file hash.

## Add a week

Create `week-NN/notes.md`, `week-NN/source-record.json`, and `week-NN/sources/`.
Record the source URL/file, lecture title/date if known, access method, extraction
time, hashes, uncertainty, and human corrections. Do not invent missing dates,
assignments, official answers or course metadata.

Keep instructor material and machine transcripts in `sources/`; label notes as
assistant-generated. Preserve originals when adding corrections. Keep slide OCR
separate from speech and new explanations. New material does not retroactively
verify an older extraction.
