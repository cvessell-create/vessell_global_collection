# Vessell Framework: Cybersecurity

Private owner-led coursework and engineering workspace. These components are
not a professor-supplied toolkit or a production authentication service. Network
testing and account access require separately supplied authorization and scope.

## Components

- [Authentication](./authentication/README.md): synthetic account orchestration,
  TOTP, replay checks, and the proposed MFA gate.
- [Password policy](./password-lab/README.md): ASCII case/symbol formulas and
  synthetic password-policy evaluation.
- [Metadata processing](./metadata-lab/README.md): read-only local `.DS_Store`
  decoding and provenance-aware JSON output.
- [Hash-cracking lab](./cracker/README.md): bounded local work against
  self-created or explicitly authorized hashes, with authorization and
  system-path guardrails.
- [Assessment and extraction toolkit](./lecture-tools-and-coursework/README.md):
  scoped webpage/index inspection, local transcription, and evidence records.
- [Networking course](./lecture-tools-and-coursework/courses/networking/README.md):
  source-linked notes and course organization.
- [Original author sources](./author-sources/): preserved source documents.

## Architecture and validation

See [architecture](./docs/architecture.md), [security model](./docs/security-model.md),
and [test results](./docs/test-results.md). Run JavaScript tests with `npm test`,
Python metadata tests with the command in the metadata README, and course
validation with `npm run validate:course`.

Tests use synthetic credentials and local fixtures. The extraction toolkit's
HTTP tests contact only their own loopback server. A passing test establishes
behavior for its inputs; it is not a security certification or proof of
coursework mastery.

## Coursework provenance

Course guidance described here is owner-provided context, not independently
verified faculty correspondence or an official assignment. Preserve original
course materials privately and keep authored implementations and source
attribution distinct from supplied work.
