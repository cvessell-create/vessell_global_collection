# Offline security auto-triage

The [engine](../vessell/security_triage.py) builds deterministic **draft**
attack-path and remediation plans from bounded supplied findings. It does not
scan a repository for new vulnerabilities, prove reachability, authenticate
source claims, execute attacks or apply patches.

This first version uses synthetic fixtures, not a real incident assessment.
The [input schema](../vessell/schemas/security-triage.schema.json) and
[illustrative assessment](../examples/security-triage.synthetic.json) define
the callable `analyze(document, evidence_root=None)` interface.
It is a standalone supporting analysis tool, not a new authenticated SI API
endpoint or an integration with the human workspace.

## Run

Use the existing project environment; no additional dependencies are required:

```sh
.venv/bin/python -m vessell.security_triage \
  examples/security-triage.synthetic.json \
  --json-output /absolute/new-output/triage.json \
  --markdown-output /absolute/new-output/triage.md
```

Use new output filenames. Existing files, input/output overlap, shared JSON
and Markdown destinations, traversal and symlink components are rejected.
Both destinations are validated before writing. Each file is atomically
replaced using the shared output helper, but the pair is not transactional:
an I/O failure writing the second file can leave the first draft present.
The CLI exits nonzero and reports failures; rerun with new paths after review.
Path checks are not a sandbox against concurrent parent-directory replacement.
The local Aikido scan still reports `AIK_py_LFI` at the bounded input reader.
The input file is selected explicitly by the local operator; evidence paths
additionally require an explicit root and the containment checks below.
The warning is retained, not suppressed or represented as a clean scan.
Do not expose this CLI as a remote service accepting arbitrary filesystem paths.
The accompanying coursework indexer also retains generic scanner path alerts
on its operator-selected local paths. Selected course-source targets are
checked against the course root; non-missing read failures are explicit.
Neither tool is a remote file-reading service or an OS-level filesystem sandbox.

The CLI reads at most 1 MiB per JSON or local evidence file. The schema allows
100 findings, 300 evidence records, 30 prerequisite/control records per finding,
and bounded strings/references. Duplicate JSON keys, nonfinite JSON constants,
unknown fields, duplicate IDs, missing references and lineage cycles fail
explicitly. Do not include credentials, private accounts or sensitive source
material. Drafts are local files; the tool neither uploads them nor publishes them.
Operating-system permissions and retention remain the operator's responsibility.

## Findings and attack paths

Supported conditional playbooks:

| Category | Boundary and hardening |
| --- | --- |
| `ssrf` | Caller-to-request reachability, public/private destinations, DNS pinning, redirects, egress and metadata controls |
| `mitm` | On-path prerequisites, certificate/hostname/trust-store checks, proxy policy, credential redirects and authenticated artifacts |
| `supply-chain` | Dependency/build reachability, lock integrity, immutable actions, installed graph, build privilege and independent release provenance |
| `file-path` | Path control, filesystem permissions, traversal, links, exclusive handles and atomic writes |
| `xml` | Actual parser features, DTD/entity policy, resource budgets and supported-format compatibility |
| `token-comparison` | Observable timing prerequisites, fixed-size constant-time comparison, endpoint behavior and rate limits |
| `manual` | Unknown categories/rules require source review; no invented attack chain |

Each known playbook includes the hypothetical actor, trust boundary, necessary
prerequisites, sequential path, conditional impact, competing explanations,
mitigations, negative/positive/boundary tests and rollback considerations.
The patch plan requires exact source/graph inspection, approved minimal changes,
regression evidence and residual-risk review. It does not generate source diffs
or execute a plan. Fixed versions remain `NOT_VERIFIED`: this version does not
query advisories or guess a safe version from a package name.

The user's reported prerequisite/control descriptions are kept separate from
template prerequisites. The engine does not infer a match between them or
automatically conclude that a control blocks a path. Empty observations remain
`NOT_SUPPLIED`, not evidence of absence. `reported_present` and
`reported_absent` observations require evidence references but are still claims.
Every path stays `CONDITIONAL_ATTACK_PATH` with exploitability `NOT_VERIFIED`;
unknown categories stay `MANUAL_TRIAGE_REQUIRED`.

Priority is **reported severity, then finding ID**, not a calibrated probability,
an automatic severity downgrade or a release decision. Template completeness
is not demonstrated real-world realism, reachability or exploitability.
Repository compromise and a hypothetical future configuration change are
prerequisites to investigate, not proof of a currently exposed endpoint.

## Evidence and provenance

### Optional networking context

Each finding may supply `network_context` with an explicit CIDR
`source_interface`, literal `destination_ip`, `transport` (`tcp`, `udp`, `unknown`),
nullable `destination_port` (1-65535), `medium` (`copper`, `fiber`, `wireless`,
`virtual`, `unknown`), `tls` (`reported_verified`, `reported_unverified`,
`not_supplied`) and nonempty `evidence_ids`. Unknown references fail as elsewhere.
The [synthetic example](../examples/security-triage.synthetic.json) demonstrates it.

The engine computes source network, address-family and destination-prefix
membership, preserving these as address calculations rather than measurements.
Mixed families, scoped IPv6, hostnames and missing prefixes require a more
explicit model and are rejected. No route, switch table, ARP/NDP cache,
certificate or network connection is inspected. Python `ipaddress` flags use
the running interpreter's address tables; `is_private` is not identical to RFC1918.

Both JSON and Markdown include physical/link/network/transport review questions
and distinguish reported TLS from tested peer authentication. TCP is not inferred
from port 443, UDP is not labeled automatically insecure, and same-prefix does not
become same-link reachability. Missing context is explicitly `NOT_SUPPLIED`.
The [Chapter 4-5 notes](../cybersecurity/lecture-tools-and-coursework/courses/networking/week-02/notes.md)
and [concept dataset](../cybersecurity/lecture-tools-and-coursework/courses/networking/week-02/concepts.json)
explain the applied concepts. Broader
[whole-book topic notes](../cybersecurity/lecture-tools-and-coursework/courses/networking/book-guide/notes.md)
remain learning material, not proof that every networking concept has a runtime implementation.

Each evidence record declares:

- Stable ID, kind and source locator.
- Timezone-aware ISO timestamp, or explicit `NOT_AVAILABLE`.
- `derived_from` IDs: parent sources from which this record was derived.
- Optional relative `path` and expected lowercase SHA-256.

Kinds distinguish `synthetic`, `scanner_report`, `source_snapshot`, `test_result`
and `advisory`. They do not authenticate the content or raise confidence.
Declared ancestry collapses derivatives to declared roots; even two different
roots do not establish independently verified corroboration.

To bind explicitly selected source, lock, workflow, advisory or test-log bytes,
add their relative paths to the input's evidence list and pass
`--evidence-root /explicit/root`. Absolute paths, parent traversal, symlinks,
nonregular files, missing files and digest mismatches fail. The engine hashes
the bytes, does not execute/import files, parse arbitrary lock formats,
rerun tests or verify that a log is genuine.
It reports `LOCAL_BYTES_HASHED_NOT_AUTHENTICATED`. Records without a local
path remain `NOT_INSPECTED`, including externally supplied digests.

`input_sha256` binds canonical supplied JSON. `preview_sha256` binds the
canonical complete JSON result **before adding that digest field**, including
measured local evidence hashes. Neither digest is a signature, approval,
external timestamp or truth check. Paths/digests in exported drafts can still
be sensitive; inspect them before sharing.

## Saved Aikido input

```sh
.venv/bin/python -m vessell.security_triage saved-scan.json --aikido \
  --json-output /absolute/new-output/aikido-triage.json \
  --markdown-output /absolute/new-output/aikido-triage.md
```

The narrow adapter accepts the `scan_paths` result shape: `issues` array,
nonnegative integer `scanned_files` and an empty `skipped_paths` array.
Incomplete exports and skipped paths fail rather than appearing clean.
It preserves issue title, file/start line and rule ID; hashes canonical
export JSON, omits raw snippets and does not invent an observation time.
The original export should be retained separately.
It does not log in, collect remote findings or support every Aikido export format.

Explicit local rule mappings are `AIK_py_SSRF` to `ssrf` and `AIK_py_LFI` to
`file-path`; these mappings do not prove a specific export uses those rule IDs.
All other IDs require manual categorization through a reviewed normalized input.
Do not classify findings by suggestive title text alone.
For imported numeric severity, local policy buckets are 90-100 critical,
70-89 high, 40-69 medium and 0-39 low. These are **local triage policy**, not
a claim about the provider's severity definitions.
An empty findings list means no supplied findings, not a clean repository.

## Human review, authorization and session-method boundaries

Both formats remain `DRAFT_REQUIRES_HUMAN_REVIEW`. No function accepts an
approval field or exposes release, network, shell, patch, commit or push actions.
The existing [specialist contract](specialist-agent.md) remains separate.
Before sharing a real report, complete source/preview-bound human inquiry and
the separate release decision through the existing review process.
The engine does not itself implement that human workflow.

Relevant session lessons are carried forward: preserve original evidence and
dirty work, inspect exact callers/sinks, distinguish conditional paths from
reproductions, test negative boundaries and supported behavior, verify actual
dependency graphs and generated mirrors, and keep scanner results and measured
tests separate. No historical pass count closes a new finding.

The six-pillar output supplies bounded review questions rather than scores.
Human perspectives and completion remain unavailable until supplied through
the actual human process. Game theory is `NOT_SUPPLIED`: no strategic utilities,
motives or empirical probabilities are fabricated. Unrelated networking
coursework, transcript extraction and statistical skills are not automatically
executed merely because they appeared in session history.

## Validation and next evaluation

```sh
.venv/bin/python -m pytest -q tests/test_security_triage.py
.venv/bin/python -m ruff check vessell/security_triage.py tests/test_security_triage.py
.venv/bin/python -m mypy --follow-imports=silent vessell/security_triage.py
```

These regressions check contract shape, provenance references, unknown-rule
handling, draft authority boundaries, deterministic JSON/Markdown, bounded local
file reads and output safety. Synthetic tests do not establish field efficacy.
The next meaningful evaluation is an owner-reviewed, frozen set of real findings
with known caller paths, benign controls, applicable advisories and independently
recorded regression outcomes. Measure classification errors, omitted
prerequisites, incorrect mitigation advice and unsupported certainty separately.
That evaluation and live/network testing require separately declared scope.
