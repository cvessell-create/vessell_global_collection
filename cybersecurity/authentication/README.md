# Authentication Module

The module contains a proposed Boolean gate, TOTP generation and verification,
and an in-process synthetic-account orchestrator.

The original research model remains `A = P AND F AND V AND R`. The executable
gate makes single-use challenge state explicit as a fifth check, because it is
distinct from TOTP replay validity:

`primaryCredentialValid AND secondFactorValid AND challengeWithinValidity AND replayValid AND challengeStateValid`

The gate evaluates inputs; the orchestrator performs the local password, TOTP,
time-window, replay, and single-use challenge checks. Password verifiers use
asynchronous salted scrypt. TOTP supports SHA-1, SHA-256, and SHA-512, six- or
eight-digit codes, and a bounded clock window. Tests cover all 18 RFC 6238
Appendix B vectors.

All users, challenges, replay counters, and sessions are synthetic and
memory-backed. This is not a network service or production MFA deployment. It
has no enrollment, durable storage, recovery, rate limiting, distributed replay
coordination, WebAuthn/passkeys, or cryptographic binding of TOTP to an
individual login challenge. Use only synthetic credentials and secrets.

Run the authentication tests from `cybersecurity/`:

```sh
node --test authentication/test/*.test.mjs
```
