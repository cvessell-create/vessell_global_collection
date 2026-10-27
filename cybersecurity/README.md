# Christopher Vessell - personal cybersecurity workspace

Private owner-led coursework and portfolio preparation. This is not an official
professor-supplied toolkit. No publication, network testing or account access is
authorized by the presence of these files.

## Start here

- [Offline password dictionary lab](./password-lab/README.md): working synthetic
  demonstration using the owner's ASCII case/symbol policy formulas.
- [Offline MFA model and TOTP lab](./mfa-lab/README.md): a proposed Boolean
  gate model and synthetic TOTP interoperability/replay tests; not production
  authentication.
- [Offline hash cracker](./cracker/README.md): real, dependency-free cracker for
  self-created or explicitly authorized hashes (md5/sha-family/ntlm/pbkdf2/scrypt;
  wordlist, rules and mask attacks) with authorization and system-path guardrails.
- [Assessment/extraction toolkit](./lecture-tools-and-coursework/README.md):
  scoped webpage/index inspection, local transcription and evidence records.
- [Networking course](./lecture-tools-and-coursework/courses/networking/README.md):
  Week 1 notes, sources and future-week organization.
- [Original author source copies](./author-sources/): preserved DOCX documents.
- [Skill snapshots](./skills/): convenience copies; installed skills remain in
  `~/.copilot/skills/` for discovery.
- [Consolidation record](./consolidation.json): moved/copied locations.
- [Validation record](./validation.json): 60 passing tests and measured demos.

## Professor guidance, as supplied by the owner

The owner pasted a message attributed to Professor Mier on 2026-10-21.
The message recommends a portfolio of modified applications of course learning,
not line-by-line copies that give away answers. It describes a later threat
hunting exercise: create a dictionary password cracker and test a deliberately
easy-to-guess password with a self-created word list.

This is a summary of owner-provided correspondence, not independently verified
faculty correspondence or an official assignment. No course prompt, grading
rubric, professor program, actual target credentials or live test authorization
was supplied. Certifications held by the owner were not supplied.

## Working practice

Run the whole workspace's local test suite:

```sh
cd /Users/christophervessell/VessellFramework_Local_Rebuild/cybersecurity
npm test
npm run validate:course
```

The tests use synthetic credentials and local fixtures. The extraction toolkit's
HTTP tests contact only their own loopback test server.

Keep originals, generated interpretation, executable code and measured results
separate. Use synthetic examples until an explicit authorized lab scope is given.
When class work arrives, preserve it privately and build a separate, attributed
implementation that demonstrates understanding without releasing answers.
Skill/program setup is not evidence of course mastery or transcript accuracy.
