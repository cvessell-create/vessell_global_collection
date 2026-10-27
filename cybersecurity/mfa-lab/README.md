# Offline MFA model and TOTP lab

This folder contains two bounded research prototypes:

- `authentication-gate.mjs` evaluates the proposed Boolean model
  `A = P AND F AND V AND R`. Its four inputs are caller-supplied booleans; the
  module does not verify credentials, factors, challenge validity, replay, or
  challenge binding.
- `totp.mjs` implements local TOTP generation and verification for synthetic
  byte secrets. It supports SHA-1, SHA-256, SHA-512, six- or eight-digit codes,
  a configurable period, and a bounded time window. `TotpReplayGuard` remembers
  accepted counters only in memory and rejects reuse of a counter instance.
  It uses a monotonic acceptance rule: after accepting a counter, a matching
  older counter is rejected even if it falls inside the configured clock window.
  The guard copies secret bytes when constructed; its private copy remains
  available for the lifetime of the guard.

These are learning and test components, not a network authentication service
or production MFA implementation. `authentication-orchestrator.mjs` provides
an in-process synthetic-account flow with salted scrypt password verifiers,
one-time expiring challenge identifiers, a TOTP step, and short-lived random
session tokens. The TOTP replay state, challenges, users, and sessions remain
in memory and are not safe for concurrent or distributed deployments.
Challenges are consumed on the first completion attempt, including an invalid
code. There is no enrollment, durable secret storage, recovery workflow,
rate-limiting, network endpoint, WebAuthn/passkey implementation, or
cryptographic binding of TOTP to an individual login challenge. The
`replayAndBindingValid` gate input represents local replay and challenge-state
checks only; it does not provide cryptographic challenge binding. Do not use
real account secrets or tokens.

The TOTP implementation is checked against all 18 algorithm/time outputs in
[RFC 6238 Appendix B](https://www.rfc-editor.org/rfc/rfc6238#appendix-B).
HOTP's dynamic truncation follows [RFC 4226 Section 5.3](https://www.rfc-editor.org/rfc/rfc4226#section-5.3).
Passing these vectors checks implementation interoperability for those inputs;
it does not establish production security or prove the proposed MFA gate.

The synthetic orchestrator test covers password denial, challenge issuance and
single use, TOTP success/failure, expiry, session expiry/logout, and malformed
inputs. It does not validate production readiness, timing uniformity, durable
state, concurrency, denial-of-service resistance, or resistance to online
guessing.

## Local Finder metadata research extension

`metadata-lab/` demonstrates a bounded evidence workflow for local `.DS_Store`
files. It reuses a format decoder, labels the `dscl` Boolean meaning as a
reverse-engineered community interpretation (not an Apple specification), and
leaves other records uninterpreted. The JSON report records the source byte
count and SHA-256, decoder version, interpretation source, and read-only
boundary. Folder-entry names are redacted by default; `--include-entry-names`
is an explicit opt-in. The original file is never rewritten or uploaded.

This is a provenance and interpretation exercise, not a new MFA factor.
Filesystem metadata is local, platform-specific, mutable, and not proof of
identity, authorization, device integrity, or user intent. It cannot change
the proposed MFA gate. `metadata-context.mjs` keeps its summary separate and
uses the case-policy implementation only to create a display-only derivative
of an included ASCII entry name. The source name and decoded record remain
unchanged; Unicode names are rejected rather than silently normalized.

Install the pinned Python decoder dependencies in the cybersecurity Python
environment, then run the reader from this directory:

```sh
python3 -m pip install -r metadata-lab/requirements.txt
python3 metadata-lab/decode_ds_store.py /path/to/.DS_Store
python3 metadata-lab/decode_ds_store.py /path/to/.DS_Store \
  --include-entry-names --out /path/to/new-report.json
node metadata-lab/analyze-report.mjs /path/to/new-report.json '{"case":{"1":1}}'
python3 -m unittest discover -s metadata-lab/test -p 'test_*.py'
node --test metadata-lab/test/*.test.mjs
```

The reader limits inputs to 4 MiB and 20,000 records, refuses symlinks, checks
that the file did not change during decoding, and refuses to overwrite an
existing report. Decoder attribution and license details are in
[`metadata-lab/ATTRIBUTION.md`](./metadata-lab/ATTRIBUTION.md). Only the cited
`dscl` Boolean record receives an interpretation; unknown records remain data,
not inferred security findings.

Run the local tests from `cybersecurity/`:

```sh
npm test
```
