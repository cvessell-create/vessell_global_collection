# Personal networking course

Provisional name: Networking. Official course number: NOT_SUPPLIED.
The shared ebook is *Fundamentals of Communications and Networking*, Third
Edition (Jones & Bartlett Learning). Original study derivatives below are
separate from licensed publisher material and preserved lecture sources.

| Week | Topics | Status |
|---|---|---|
| [01](./week-01/notes.md) | Communications evolution, business requirements, OSI/TCP-IP, switching and routing | Machine sources preserved; generated notes awaiting owner review |
| [02](./week-02/notes.md) | Chapters 4-5: physical/data link, Ethernet, IP addressing and transport | Original notes, diagrams and concept JSON; selected-source review, exact course week NOT_VERIFIED |
| [03](./week-03/notes.md) | TCP/UDP comparison, specialties, SYN floods and reflection/amplification | RFC-grounded draft plus timestamped paraphrases of owner-supplied video transcript; no audio verification; exact course week NOT_VERIFIED |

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

Open the [original notes](week-02/notes.md), [diagrams](week-02/diagrams.md)
and [machine-readable concepts](week-02/concepts.json). The
[source record](week-02/source-record.json) states the selected sections read
and the unresolved viewer/printed-page numbering. This is not the entire book.

The existing local retrieval tool indexes `notes.md` as assistant-written
derivatives, including `book-guide/notes.md`. Build a fresh index outside this source folder:

```sh
node knowledge.mjs build --course courses/networking --out /absolute/new/networking-index.json
node knowledge.mjs ask --index /absolute/new/networking-index.json --prompt "TCP encryption"
```

Run those commands from the coursework toolkit root. BM25 retrieval does not
train a model. Existing lecture sources in a whole-course index retain their
own sharing restrictions; do not publish that index as part of this source commit.

## Add a week

Create `week-NN/notes.md`, `week-NN/source-record.json`, and `week-NN/sources/`.
Record the source URL/file, lecture title/date if known, access method, extraction
time, hashes, uncertainty, and human corrections. Do not invent missing dates,
assignments, official answers or course metadata.

Keep instructor material and machine transcripts in `sources/`; label notes as
assistant-generated. Preserve originals when adding corrections. Keep slide OCR
separate from speech and new explanations. New material does not retroactively
verify an older extraction.
