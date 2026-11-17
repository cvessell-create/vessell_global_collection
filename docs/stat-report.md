# Statistical reporting engine

`vf-stat-report` converts a structured statistical result into a deterministic
plain-language report. It restates the supplied statistics exactly; it never
computes new statistics, invents values, or verifies the underlying analysis.

## Input

A `stat-result` JSON document (version 1) with: `test` (`welch_t`,
`student_t`, `paired_t`, `one_sample_t`, `pearson_correlation`), `variables`,
`data_source`, `statistic`, `df`, `p_value`, `estimate`, and optionally
`alpha`, `ci {level, lower, upper}`, `effect_size {name, value}`,
`practical_threshold {value, basis}` and `assumptions
[{name, status: checked|reported|NOT_CHECKED, note?}]`.

Export from R with the values of `t.test()`/`cor.test()` output
(`statistic`, `parameter`, `p.value`, `conf.int`, estimates).

## Interpretation rules

- Statistical significance is judged only against a caller-declared `alpha`;
  without one the verdict is `NOT_SUPPLIED`.
- A non-significant result is reported as failure to reject the null, not as
  proof of no effect.
- Practical significance requires a declared `practical_threshold` with its
  `basis`; otherwise `NOT_SUPPLIED` with the statistical-vs-practical caution.
- Effect sizes are restated without qualitative labels unless a benchmark
  source is declared (none are built in).
- Pearson results always carry the correlation-is-not-causation limitation.
- `NOT_CHECKED` assumptions and missing CI/alpha surface as limitations.

## Usage

```sh
vf-stat-report --input result.json [--out report.md] [--json-out report.json]
```

Acceptance evidence (2026-11-17): a live R 4.6.1 `t.test` on fixed vectors
(t(14) = -7.348, p < .001, 95% CI [-1.163, -0.637], estimate -0.9) was
restated exactly with the declared-alpha verdict and the unchecked-normality
limitation. Tests: `tests/test_stat_report.py`.
