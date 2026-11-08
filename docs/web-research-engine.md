# Vessell Web Research Engine

The direct-URL engine reuses the repository's existing [source registry and
intake service](../vessell/intake/web.py), rather than introducing a duplicate
research database. It works without a search service or API key. Search-provider
integration is deliberately deferred.

## What it does

- Accepts one operator-selected URL per command; it does not crawl discovered
  links, follow sitemaps, or run autonomous searches.
- Requires HTTPS on the default port, a domain already registered in the local
  source registry, and a reviewed purpose/terms timestamp.
- Rejects IP-literal URLs; hostnames must resolve only to public addresses when
  the pinned fetch connection is established.
- Checks `robots.txt`, applies the registry's per-host pacing and byte limits,
  rejects unsafe DNS results, pins the HTTPS connection to the validated
  address, and rejects cross-host redirects.
- Extracts visible text from HTML or accepts plain text; scripts, styles,
  templates, SVG, and iframes are excluded.
- Stores the original response bytes, extracted text, requested/final URLs,
  retrieval time, HTTP metadata, source tier, and SHA-256 digest in the local
  SQLite research database. Retrieved page content is untrusted data and remains
  `UNVERIFIED` until a separate review is recorded.

These are application-level controls, not a network sandbox. Only use sources
whose access and terms have been reviewed. The tool does not log in, bypass
access controls, solve CAPTCHAs, or fetch pages that robots rules disallow.

## Research Pipeline

The additive pipeline provides an async DNS-pinned fetcher, HTML/PDF text
extraction, page-aware provenance, and an API-free extractive brief. It reuses
the same approved-host registry and Creator SQLite evidence store. The new
fetcher resolves addresses inside aiohttp's connector, rejects any DNS answer
that is not globally routable, disables environment proxies, checks
`robots.txt`, applies per-host pacing and byte limits, and rejects redirects.
These are application controls, not a substitute for OS/container egress rules.

Install the research extra using either supported requirements entry point:

```sh
python -m pip install -r requirements-research.txt
# or
python -m pip install -r requirements/research.txt
```

Run a JSON task after reviewing each source's terms and registering its hostname
in the existing local source registry:

```sh
python -m vessell.research.cli tasks/research/cybersecurity_research.json
```

The task runner preflights every hostname against that registry before making
any request. It does not infer approval from a task file. Reports and execution
records are written to `~/.vessell/reports/research/` by default; the default
SQLite database remains `~/.vessell/creator.sqlite3`. Both paths can be
overridden with `--output-dir` and `--database`.

The sample task points to `www.python.org` only as a public-documentation
connectivity check; it is not a cybersecurity research source. It must not be
run against that host until its terms have been reviewed and the hostname has
been registered. No search discovery or link crawling is performed.

HTML extraction removes common page furniture and prefers `<main>` or `<article>`
content; PDF extraction records a separate row and SHA-256 for each page. Pages
without a text layer are marked `ocr_required`;
OCR, embedded attachments, JavaScript, and automatic link traversal are not
implemented. Reports select a small number of deterministic lexical-overlap
passages and cite the source/document or PDF page. A quality gate ranks each
passage by the fraction of non-stopword query terms it contains and rejects
known page-furniture patterns. Research tasks default to requiring two passages
with a score of at least `0.35`; set `min_relevant_passages` and `minimum_score`
in a task to change those thresholds. These lexical rules are inspectable
filters, not semantic relevance or answer verification.

Tasks may use `"mode": "connectivity"` for a single-URL check. It requires a
successful fetch, non-empty extracted text, and stored provenance, but marks
relevance `NOT_ASSESSED`. Research mode reports `INSUFFICIENT_EVIDENCE` when
the lexical threshold is not met and `READY_FOR_REVIEW` when it is. Neither
status means claims are true: `VERIFIED` is never produced by this pipeline,
and reports remain human-review-pending. The execution JSON and Markdown report
are separate artifacts; the CLI prints only their paths and status summary.
Source URLs are normal Markdown links. If extraction fails after retrieval, the
original bytes and source hash are still retained with an explicit status.

The pipeline caps task files at 16 KiB, tasks at 10 URLs, response size at the
registered source limit (currently at most 1 MB), PDFs at 500 pages, and
extracted pages at 100,000 characters. These limits reduce accidental
resource use; they do not prove safety against every malformed document or
replace a network-isolated fetch service.

## Use

Register a hostname after reviewing its terms. The existing source-registration
command requires a purpose, reviewer, timestamp, source tier, request delay,
and response-size limit:

```sh
python -m vessell intake add-source \
  --domain www.python.org \
  --tier OFFICIAL \
  --purpose "Read public Python documentation for research" \
  --approved-by "operator" \
  --terms-reviewed-at "2026-11-04T16:00:00-08:00" \
  --max-bytes 1000000 \
  --delay-seconds 2
```

Fetch one selected page, then list stored pages or current host policies:

```sh
python -m vessell.research.web_engine fetch https://www.python.org/
python -m vessell.research.web_engine list
python -m vessell.research.web_engine hosts
```

The same commands are available through the installed `vessell-research`
console entry point.

Use `--database /path/to/research.sqlite3` before the subcommand to select a
separate database. The default database is the existing local Creator research
database (`~/.vessell/creator.sqlite3`), shared with the existing `vessell
intake` commands.

Use as a Python component:

```python
from vessell.research.web_engine import VessellWebEngine

engine = VessellWebEngine()
record = engine.fetch("https://www.python.org/")
print(record["id"], record["content_sha256"], record["verification_status"])
```

The hostname must already be approved in that database. `fetch` returns source
metadata and extracted text, not raw response bytes. The local database retains
the raw bytes for provenance. Use the existing `vessell intake search` command
to search saved research records.

## Dependencies and validation

The pipeline uses aiohttp, BeautifulSoup, and pypdf from the optional project
research extra declared in [pyproject.toml](../pyproject.toml) and
[requirements/research.txt](../requirements/research.txt). The top-level
`requirements-research.txt` is a convenience alias for that extra.

Network-free tests use mocked HTTP responses and DNS answers. Existing intake
tests also exercise robots denial/failure, private-address rejection, pinned
connections, size limits, redirect scope, HTML extraction, and stored
provenance.
