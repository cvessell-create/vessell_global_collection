# SOW Bottleneck Effectiveness Scorecard

`vf-sow-scorecard` validates and classifies a human-assessed Statement-of-Work
scorecard using the owner's thesis scoring system. It is a deterministic
classifier: humans score each component against the rubric; the tool checks the
document, totals the scores, applies the thesis bands, and reports limits.
It does not auto-score prose, create evidence, or authorize work.

## Source and provenance

Derived 2026-11-17 from the owner's thesis chapters read locally from the
owner's OneDrive (`CHAPTER 3.docx` sections 3.4-3.6, `CHAPTER 4.docx` section
4.4, `CHAPTER 5.docx` sections 5.2-5.5, `CHAPTER 6.docx` sections 6.2-6.3,
`COMPLETE THESIS SUMMARY.docx`). The thesis documents are **not vendored** into
this repository. Component-specific scoring guidelines for the Tasks component
were not found in the chapters read and remain `NOT_SUPPLIED`; the generic
0-3 rubric applies. Thesis findings come from a 30-project post-mortem study
and are correlational; the thesis itself states high scores are *necessary but
not sufficient* for success and that the system must be calibrated to project
context (Chapter 3, Limitations 1-2).

## Scoring model (from the thesis)

- Six components, each scored 0-3: `background`, `objectives`, `scope`,
  `tasks`, `deliverables`, `timeline` (composite 0-18).
- Generic scale: 0 absent/ambiguous; 1 present without forcing mechanism;
  2 partial bottleneck; 3 effective bottleneck.
- Bands: total >=12 -> `MEETS_THRESHOLD` (thesis cohort: 0% failure);
  total <=8 -> `HIGH_RISK` (thesis cohort: 80% failure); 9-11 ->
  `INDETERMINATE_BAND` (no rate established between thresholds).
- Necessity rule: `scope >= 2` and `objectives >= 2` regardless of total;
  otherwise the tool recommends the thesis remediation (delay authorization or
  proceed only with explicit written risk acknowledgment).

## Usage

```sh
vf-sow-scorecard template --out my-project-scorecard.json --project "My project"
# human completes every component: score + rationale + evidence citation
vf-sow-scorecard score --input my-project-scorecard.json --out result.json
```

Validation requires every component to carry a non-empty `rationale` and
`evidence` citation; an unscored component is `NOT_SUPPLIED` and rejected
rather than silently treated as zero. Scoring bands never claim project
success, confer approval, or replace human judgment.

Tests: `tests/test_sow_scorecard.py` (bands, necessity rule, invalid data,
CLI round-trip and overwrite refusal).
