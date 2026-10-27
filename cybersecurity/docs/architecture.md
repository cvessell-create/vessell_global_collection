# Cybersecurity Project Architecture

The project separates four local research components:

- `authentication/` contains the proposed MFA gate, TOTP implementation, and
  synthetic in-process authentication orchestrator.
- `password-lab/` contains the ASCII case/symbol policy formulas and synthetic
  password-verifier exercises.
- `metadata-lab/` decodes local Finder metadata and produces provenance-linked
  reports; it does not call authentication code at runtime.
- `cracker/` contains bounded offline exercises against self-created or
  explicitly authorized verifier samples.

`npm test` runs the JavaScript test suites. Python decoder tests run separately
with the command in `metadata-lab/README.md`. Test fixtures use synthetic data
and local files; the extraction toolkit's network tests use loopback fixtures.

Third-party decoder attribution remains in `metadata-lab/ATTRIBUTION.md`.
Original authored materials and historical validation records remain in their
existing locations.
