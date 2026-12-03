# Global collection engine (`vessell.global_collection`)

Bounded open-source **metadata** collection across seven theaters (arctic,
homeland, indo_pacific, middle_east, africa, south_america, space) with
provenance hashes, human review, and draft reports. Matching article metadata
never proves truth or causal relationships, and no probability forecast or
intent attribution is produced.

## Commands

```bash
vessell-global --config config/global_sources.json sources   # list catalog
vessell-global init                                          # create SQLite store
vessell-global --config config/global_sources.json collect --max-requests 25
vessell-global --config config/global_sources.json backfill --max-requests 35  # 90d, 7d windows
vessell-global report    # GLOBAL_SITREP_DRAFT.md, theater briefs, CSV ledger, RUN_SUMMARY.json
vessell-global audit     # recompute stored record SHA-256 hashes
vessell-global review <id> --reviewer 'Name' --decision corroborated --reason '...'
vessell-global handoff --theater africa --question '...' --task-path /tmp/task.json
vessell-global run-service --interval-seconds 21600 --max-requests 25  # foreground only
```

`python -m vessell.global_collection ...` works without the console script.
State defaults to `~/.vessell/global_collection/` (`evidence.sqlite`, `reports/`).

## Sources ([config/global_sources.json](../config/global_sources.json))

- **Enabled:** seven GDELT DOC 2.0 theater queries (max 75 leads per query;
  attribution required and included in reports), the USGS FDSN earthquake
  catalog (global data scoped as a homeland physical-resilience example),
  NASA news RSS (owner-enabled 2026-12-02 after a live no-redirect check;
  redirects still fail closed), and Common Crawl CDX (owner-enabled
  2026-12-02; current index verified via `collinfo.json`; bounded index
  queries only).
- **Disabled pending owner action:** ReliefWeb official API adapter
  (`reliefweb_api` kind, `api.reliefweb.int/v2/reports`, verified against
  [apidoc.reliefweb.int](https://apidoc.reliefweb.int/) 2026-12-02): every
  request needs a pre-approved `appname` requested from ReliefWeb by the owner
  (`NOT_SUPPLIED` until then). ReliefWeb Terms & Conditions limit content
  reuse; the adapter collects metadata only. The reliefweb.int RSS website
  path is not used: its CDN rejects the declared collector User-Agent, and
  spoofing a browser UA would break the transport's honest-identification
  design — such sources stay disabled (fail closed).

Source docs: [GDELT](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/),
[USGS FDSN](https://earthquake.usgs.gov/fdsnws/event/1/),
[Common Crawl index](https://index.commoncrawl.org/),
[NASA RSS](https://www.nasa.gov/rss-feeds/).

## Boundaries

- Transport: HTTPS only, public-DNS validation, redirects blocked, robots.txt
  fails closed, 6-second per-host pacing, 2 MB response cap, request caps.
- Store: idempotent upserts, append-only fetch journal **enforced by SQLite
  triggers** and **hash-chained** (each entry binds its predecessor), byte-level
  response and canonical row SHA-256 hashes; `audit` verifies rows, the journal
  chain, and prints `records_root`/`journal_root`; `backup` writes a
  `VACUUM INTO` copy and appends roots to `ROOTS.log` so an informed tamperer
  who rehashes rows is still detectable against exported roots. A changed
  source row invalidates prior human review bound to the old SHA.
- At rest: state dir `0700`, database/reports/backups `0600` (owner-only);
  pair with OS disk encryption for the outer layer.
- Transport extras: validated DNS answers are **pinned** for the actual TLS
  connection (closes the rebinding window), one bounded retry on transient
  5xx (never for 429 or robots), and HTTP 429 persists a per-host cooldown.
- Runs: collect/backfill/run-service take an exclusive lockfile; overlapping
  runs exit with an explicit error.
- Reviews record the OS user and hostname alongside the named reviewer; true
  cryptographic reviewer signatures remain an owner decision (open).
- Reviews require a named human reviewer and one of `corroborated`,
  `insufficient`, `rejected`.
- `handoff` exports at most ten corroborated, SHA-valid leads in the existing
  [`vessell-research-pipeline`](specialist-agent.md) task format; it cannot
  bypass registered-source policy or release anything.
- Reports are local drafts: collection gaps stay gaps, alternative hypotheses
  and disconfirmers are preserved, and publication still requires the existing
  human review and release gates. No scheduler is installed by this module;
  `run-service` runs only while its process is alive.

Lineage: DL-OSINT-018 overlay design (owner's `GLOBAL_SITREP_DRAFT.md`,
`EXECUTION_REPORT.md`, and overlay README, 2026-12-02); reimplemented here
additively because the original overlay archive was not available.
