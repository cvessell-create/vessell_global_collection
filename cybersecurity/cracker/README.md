# Offline hash cracker

Owner: Christopher Ray Vessell. Assistant-implemented portfolio project for a
cybersecurity degree program. This is a **real, working offline hash cracker**
— the same class of tool as John the Ripper or hashcat, built from scratch with
no native dependencies — not a mock demonstration.

It recovers passwords from **hashes you supply and are authorized to test**:
hashes you generate yourself, your own lab/VM accounts, or CTF targets. It is
*not* an attack against anyone else's accounts, networks, or data.

## Authorized use only

Password cracking is lawful and routine against systems you own or have **written
authorization** to test, and unlawful otherwise. This tool enforces two
guardrails, but **legal authorization is your responsibility**:

- `crack` refuses to run without `--authorized`, your explicit acknowledgement
  that you own or are authorized to test the supplied hashes. A file being
  readable is not authorization.
- It refuses to read known system credential stores (`/etc/shadow`, keychains,
  `SAM`/`NTDS.dit`, etc.), including paths that resolve to those stores through
  file or parent-directory symlinks, even with `--authorized`.
- It makes **no network requests** and imports **no breach/credential dumps**.

Do not point it at hashes you did not create or are not authorized to test.

## What it does

- Algorithms: `md5`, `sha1`, `sha224`, `sha256`, `sha384`, `sha512`, `ntlm`
  (NTLM via a from-scratch [MD4](./md4.mjs)), salted KDFs `pbkdf2` and
  `scrypt`, and the modern password hashes `bcrypt` and `argon2` (recovered by
  verifying candidates against the self-contained encoded hash).
- Attacks: wordlist (dictionary), wordlist + mangling rules (capitalization,
  leetspeak, reversal, appended years/symbols, and the owner case/symbol
  policy — see [../password-lab/rules.mjs](../password-lab/rules.mjs)),
  mask/brute-force over a charset, and hashcat-style per-position masks
  (`?l ?u ?d ?s ?a`, custom sets `?1`–`?4`) with keyspace reporting.
- Multi-hash cracking: one pass recovers every matching hash in a file.
- Resume: `--checkpoint-interval` with `--out` writes `checkpoint.json`; a run
  stopped by a limit can be continued with `--resume` (re-supply the same
  attack flags — a fingerprint guard rejects a changed algorithm/wordlist/mask).
- Honest outcomes: distinguishes `allCracked`, `exhausted`, `maxCandidates`,
  and `timeLimit`; reports attempts, elapsed time and hashes/second.

## Run

Node >=22. The core hashes/KDFs use only Node's built-in `crypto` (no npm
dependencies). `bcrypt` and `argon2` additionally require their native npm
packages; they are lazily loaded, so every other algorithm still works if those
packages are not installed.

```sh
cd /Users/christophervessell/VessellFramework_Local_Rebuild/cybersecurity/cracker

# Identify a hash type by length (also recognizes bcrypt/argon2 encoded hashes)
node cracker.mjs identify --hash 5f4dcc3b5aa765d61d8327deb882cf99

# Benchmark throughput
node cracker.mjs benchmark --algo md5 --seconds 2

# Dictionary + rules against a hash you generated yourself
node cracker.mjs crack --authorized --algo md5 \
  --hash <your-md5-hex> --wordlist words.txt --rules --out runs/demo1

# Crack many hashes from a file (one per line; salted lines are hash:saltHex)
node cracker.mjs crack --authorized --algo ntlm \
  --hash-file hashes.txt --wordlist words.txt --rules

# Mask / brute-force a short numeric PIN
node cracker.mjs crack --authorized --algo sha1 \
  --hash <your-sha1-hex> --mask --charset digit --min-len 4 --max-len 6

# hashcat-style structured mask (two lowercase letters then two digits)
node cracker.mjs crack --authorized --algo sha256 \
  --hash <your-sha256-hex> --hashcat-mask '?l?l?d?d'

# bcrypt / argon2 (verify candidates against the self-contained encoded hash)
node cracker.mjs crack --authorized --algo bcrypt \
  --hash '$2b$...' --wordlist words.txt
node cracker.mjs crack --authorized --algo argon2 \
  --hash '$argon2id$...' --wordlist words.txt

# Salted KDF with explicit work factor
node cracker.mjs crack --authorized --algo pbkdf2 --iterations 100000 \
  --hash <hex> --salt <saltHex> --wordlist words.txt

# Long run with periodic checkpoints, then resume if interrupted
node cracker.mjs crack --authorized --algo md5 --hash-file hashes.txt \
  --wordlist big.txt --out runs/long --checkpoint-interval 100000
node cracker.mjs crack --authorized --resume runs/long/checkpoint.json \
  --wordlist big.txt --out runs/long
```

Generate your own practice hashes to crack, for example:

```sh
node -e "console.log(require('crypto').createHash('md5').update('Summer2025!').digest('hex'))"
```

## Limits and honesty

- Recovering a weak self-made hash here does not prove real-world cracking of a
  hardened system; it shows why weak hashes/passwords fall and why salting plus
  slow KDFs (pbkdf2/scrypt) raise cost. Benchmark numbers are CPU/JS-bound and
  far below GPU tooling.
- `--max-candidates` (default 10,000,000) and `--time-limit` (default 120s)
  bound each run; mask length is capped at 12.
- Output deliberately reveals recovered passwords for learning. Keep output
  private; never feed real third-party credentials.
- `bcrypt` and `argon2` are deliberately slow by design: cracking them is
  intentionally far more expensive per candidate than the fast hashes, which is
  the point of using them to store passwords.

## Portfolio / class rebuild

This satisfies the professor's described future assignment pattern (build your
own cracker, run it against an easy password using a dictionary you create).
When the graded assignment arrives: save the dated instructions, compare the
required algorithm/format/output, write a fresh implementation in a separate
folder with your own explanation, add the required test cases, and publish only
a modified demonstration under the course's academic-integrity rules.

Files: [md4.mjs](./md4.mjs), [hashes.mjs](./hashes.mjs),
[attacks.mjs](./attacks.mjs), [cracker.mjs](./cracker.mjs),
[tests](./test).
