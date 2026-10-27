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

Run the local tests from `cybersecurity/`:

```sh
npm test
```
