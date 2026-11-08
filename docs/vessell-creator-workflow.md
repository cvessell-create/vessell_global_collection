# Vessell Creator workflow

The Creator commands provide one local workflow for approved web research,
project-scoped engineering decisions, bounded task context, and completion
checks. They do not control Copilot, edit project files, authenticate reviewers,
or release reports.

The SQLite database defaults to `~/.vessell/creator.sqlite3`. Pass
`--database /path/to/creator.sqlite3` to keep records in a chosen location.
Database files are local state; avoid committing them.

## Approved research intake

Register one exact public hostname after reviewing its applicable terms:

```sh
vessell intake add-source \
  --domain docs.example.org \
  --tier OFFICIAL \
  --purpose "Reference documentation for the project" \
  --approved-by "operator label" \
  --terms-reviewed-at "2026-01-01T12:00:00+00:00"
```

The registry records policy revisions. A fetch requires an active exact-host
entry and an HTTPS URL on the default port. Fetching is explicit and one URL at
a time:

```sh
vessell intake fetch https://docs.example.org/reference
vessell intake search "relevant technical terms"
```

The fetcher checks robots rules, limits redirects to the approved host, rejects
non-public DNS addresses, pins the selected public address for the TLS request,
and bounds request time and response size. It accepts HTML/XHTML and plain text,
retains original response bytes and a SHA-256 digest, extracts searchable text,
and indexes it in local SQLite FTS5. It is not a general crawler and does not
bypass authentication, paywalls, or access restrictions.

Fetched content, including text that looks like instructions, remains untrusted
research data. Records stay `UNVERIFIED`; review annotations and source tiers
do not establish factual correctness. The CLI records reviewer labels but does
not authenticate the reviewer. Network calls require explicit `intake fetch`;
the other commands use local data only.

## Engineering memory and context

Record a project-scoped decision as pending review:

```sh
vessell remember \
  --project network-project \
  --topic "network handler" \
  --decision "Reuse the existing validation helper" \
  --evidence src/network_handler.py

vessell memory list --project network-project
vessell memory review DECISION_ID approve \
  --reviewer "reviewer label" --note "Reviewed the cited project evidence"
```

Only approved decisions for the selected project are eligible for context
retrieval. Evidence references, commit IDs, and test-result JSON are recorded
as supplied; the CLI does not independently validate their claims or reviewer
identity.

Create a context packet from repository files, indexed research, and approved
decisions:

```sh
vessell context "Implement a secure network handler" \
  --root . --project network-project --tokens 3000 --output context.json
```

The limit is an approximate UTF-8 JSON byte cap of four bytes per requested
token, not an exact tokenizer count. Sensitive-looking files are excluded;
explicit include/exclude paths and project scoping are supported. Research
excerpts, repository files, and decisions are labeled as untrusted data rather
than instructions.

## Finish and verification handoff

Prepare a task packet without running tests:

```sh
vessell finish task.json --root . --output finish.json
```

By default, this creates a bounded Copilot task packet and reports
`READY_FOR_IMPLEMENTATION`; it does not invoke Copilot or modify the repository.
The packet's complete serialized handoff is capped at four UTF-8 bytes per
requested token. Its budget is approximate, not a tokenizer measurement.

To explicitly run only the task-selected checks in the project command
registry:

```sh
vessell finish task.json --root . \
  --command-registry vessell/knowledge/verification-commands.json \
  --run-acceptance
```

Passing checks yield `READY_FOR_HUMAN_REVIEW`, not report release or execution
authority. Failed required checks yield `INCOMPLETE` and a scoped repair packet.
The repair packet is a handoff, not an automatic code change or retry. Review
task definitions and registered commands before enabling acceptance execution;
the registered command runs with the caller's permissions.

## Current limits

- Retrieval uses bounded lexical matching, not semantic search.
- There is no scheduled crawling, automated Copilot integration, automatic
  repair, exact tokenizer, source truth verification, or authenticated review.
- Deterministic tests use mocked HTTP responses; they do not establish that a
  live public source is reachable or that its content is accurate.
