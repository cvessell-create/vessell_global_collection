# Offline password dictionary lab

Owner: Christopher Ray Vessell. Assistant-implemented preparatory portfolio
project, not Professor Mier's supplied code or a completed class assignment.

This is a working local demonstration, not a mock success screen. It builds a
small corpus of **distinct self-created passwords**, each stored as a freshly
created synthetic verifier, then tries to recover each one from a tiny dictionary
plus bounded mangling rules. No network requests, account access, harvested
hashes or real credentials are used. The rule engine adds candidates derived
from common human mangling (capitalization, leetspeak, reversal, appended
years/symbols) and from the owner's ASCII case/symbol transform. It does not
reverse a cryptographic hash.

The checked-in case/symbol example is public teaching data from the preserved
owner source, not a service credential. The unrecovered case now generates a
fresh random synthetic password on each run instead of embedding one. Historical
secret-scanner alerts still require review: changing the current file does not
remove old commits. If any teaching value was reused as a real password, rotate
that real credential separately; this lab cannot invalidate external accounts.

## Schemes and rules

Three self-created verifier schemes show how hash choice changes cost:

- `sha256-weak` — unsalted, fast, one pass. The deliberately weak teaching target.
- `pbkdf2` — salted, tunable iterations (1000..1,000,000).
- `scrypt` — salted, memory-hard (N power-of-two 1024..32768, r 1..16, p 1..4).

Candidate generation composes `prefix + baseVariant(word) + suffix`:

- base forms: identity, lowercase, uppercase, capitalize, toggle, reverse, leet,
  and the owner `policy` transform (applied only when the word is compatible);
- bounded, printable-ASCII prefix/suffix affix lists (years, digits, symbols);
- per-word and global attempt caps. See [rules.mjs](./rules.mjs).

## Run

Node >=22; no npm dependencies.

```sh
cd /Users/christophervessell/VessellFramework_Local_Rebuild/cybersecurity/password-lab
npm test
node lab.mjs demo --out runs/my-first-demo
```

Use a new output directory. The demo:

- Builds a corpus of five distinct synthetic passwords across all three schemes.
- Cracks each with the default rule set (four recovered via mangling/policy).
- Includes one high-entropy password the rules cannot reach — an honest miss.
- Records per-case outcome, matched rule, attempt count and elapsed time.
- Writes a manifest with source/output hashes and failure status.

To crack a single self-created fixture with your own dictionary and optional
rule config:

```sh
node lab.mjs run --fixture my-fixture.json \
  --dictionary my-dictionary.txt \
  --rules my-rules.json --max-attempts 20000 --out runs/my-run
```

Generate `my-fixture.json` locally with the exported `createFixture(password,
{ scheme, params, policy })`. The CLI intentionally does not import common
password-dump formats. The `synthetic-local-coursework` marker is a declared use
boundary, not technical proof of ownership. Do not relabel real credentials as
coursework.

## Formula attribution and implementation

Primary owner sources:

- [Vessell Case Policy Transform](../author-sources/Vessell_Case_Policy_Transform.docx)
- [Vessell Policy Bridge MFA Design](../author-sources/Vessell_Policy_Bridge_MFA_Design.docx)

Original author documents were copied byte-for-byte and remain unchanged in
OneDrive. [Source provenance](../author-sources/provenance.json) records hashes.
Historical pass counts in those documents are owner-source reports; this lab's
tests are separate and do not rerun those historical exhaustive suites.

The code uses the source's **1-based full-string ASCII coordinates**:

1. `M[i] = 1` assigns uppercase, `M[i] = 0` assigns lowercase.
2. The Boolean equality check is `1 - (current XOR target)` on letter case bits.
3. `T_M(s)` changes only selected letter case.
4. `R[j]` assigns a selected punctuation character at an existing symbol position.
5. `U_(M,R)(s)` combines the disjoint assignments.
6. The mismatch count equals the number of changed positions; the gate passes
   at zero mismatches. Reapplying a fixed valid policy is idempotent.

The source example is reproduced:

```text
Input:   Alp0$N@tL1ght
Case:    position 9 -> lowercase
Symbols: position 5 -> %, position 7 -> #
Output:  Alp0%N#tl1ght
```

Exact matching checks dictionary entries unchanged (base form `identity`). The
`policy` base form tries each compatible entry's transformed version; candidates
are deduplicated. Entries with incompatible length/classes are skipped, not
silently transformed at different coordinates. This implementation caps
policies/passwords at 128 ASCII characters for the bounded educational lab; this
is an implementation limit, not a change to the author's general ASCII definition.

**Transform compliance is not password recovery.** Setting all required cases
can make the policy gate PASS without matching the target verifier. Conversely,
an exact match needs no case policy. Fixed normalization can merge distinct
inputs; it does not automatically add entropy or make guessing faster.
Knowing the demonstration's policy and choosing a compatible dictionary makes
it a controlled fixture, not evidence of general cracking superiority.

The MFA document's two-password Argon2id/HMAC/HKDF/device-key/AES-GCM construction
is **not reimplemented or attacked here**. It requires a separate cryptographic
project and review. The current lab retains exact candidate bytes in scrypt
verification rather than treating equal normalized strings as equal passwords.
We applied the relevant case, symbol, Boolean and mismatch formulas instead of
mixing unrelated formulas into a password-checking claim.

## Interpretation and limits

- Each scheme's parameters are validated. Defaults: `sha256-weak` (none),
  `pbkdf2` (120,000 iterations), `scrypt` (N=16384, r=8, p=1); all 32-byte
  output, salted schemes use a random 16-byte salt. These are lab profiles, not
  production tuning or the professor's specified hash format.
- Up to `--max-attempts` distinct candidates per run (default 20,000, ceiling
  500,000); no dictionary downloads or network logins.
- `MATCH`, `NOT_FOUND_IN_DICTIONARY`, and `ATTEMPT_LIMIT` are distinct outcomes.
- A no-match does not mean the password is secure or uncrackable, and recovering
  a weak synthetic password here does not demonstrate real-world cracking.
- Attempt counts and elapsed time are measured; timings depend on the machine.
- Output deliberately reveals the matched **synthetic** password for learning.
  Keep output private; never feed real credentials.
- Hashes preserve identity, not truth or originality certification.
- This is portfolio preparation, not a grade, certification, or security review.

## Rebuild alongside class

When actual course instructions arrive:

1. Save the dated prompt privately, preserving instructor attribution.
2. Compare required language, hashing algorithm, input/output shape and rules.
3. Write a fresh class implementation in a separate folder; do not overwrite this
   preparatory version or claim it was produced under an assignment not yet seen.
4. Reuse the mathematical ideas with attribution and write your own explanation.
5. Add the class-required test cases; retain the exact baseline and honest misses.
6. Publish only a modified demonstration after reviewing course/academic rules.
   Do not publish answer keys or classmates' work.

Separation of [formulas](./formulas.mjs), [rule engine](./rules.mjs),
[experiment/CLI](./lab.mjs), and [tests](./test) leaves room for that rebuild
without a plugin framework.
