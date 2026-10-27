# Security Model and Boundaries

The authentication components are local learning implementations, not a
production login service. Scrypt, TOTP, challenge expiry, replay rejection, and
session lifecycle behavior are tested with synthetic inputs. Users, secrets,
challenges, replay counters, and sessions live in process memory; there is no
durable or distributed coordination.

The original research model is `A = P AND F AND V AND R`. The executable
five-check gate makes single-use challenge state explicit, separately from
TOTP replay validity: primary credential, second factor, challenge time,
replay, and challenge state. The orchestrator checks these conditions locally.
TOTP is not cryptographically bound to the individual login challenge, so the
model does not claim cryptographic challenge binding.

Finder metadata is mutable local context and is not proof of identity, device
integrity, authorization, or user intent. Its optional interpretation is
source-labeled and kept separate from authentication decisions. Password-policy
and hash-cracking exercises use synthetic material unless an explicit
authorized lab scope is supplied.

No module adds a network endpoint, enrollment, recovery flow, production secret
storage, rate limiting, or permission to test external systems.
