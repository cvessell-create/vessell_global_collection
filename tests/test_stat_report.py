"""Deterministic tests for the statistical reporting engine."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from vessell.stat_report import (
    StatReportError,
    interpret,
    main,
    render_markdown,
    validate_result,
)


def _welch(**overrides: Any) -> dict[str, Any]:
    record: dict[str, Any] = {
        "version": 1,
        "kind": "stat-result",
        "test": "welch_t",
        "variables": "response time by group (treatment vs control)",
        "data_source": "synthetic fixture",
        "statistic": -2.6,
        "df": 17.8,
        "p_value": 0.018,
        "estimate": -4.2,
        "alpha": 0.05,
        "ci": {"level": 0.95, "lower": -7.6, "upper": -0.8},
        "assumptions": [
            {"name": "independence", "status": "reported"},
            {"name": "normality", "status": "NOT_CHECKED"},
        ],
    }
    record.update(overrides)
    return record


def test_significant_welch_preserves_statistics_and_flags_unchecked_assumptions() -> None:
    result = interpret(_welch())
    assert result.restatement == "t(17.8) = -2.6, p = 0.018, 95% CI [-7.6, -0.8], estimate = -4.2"
    assert "Statistically significant at the declared alpha = 0.05." == result.significance
    assert "lower for the first group/condition" in result.direction
    assert any("normality" in item for item in result.limitations)
    assert result.practical.startswith("Practical significance: NOT_SUPPLIED")


def test_nonsignificant_result_is_not_proof_of_no_effect() -> None:
    result = interpret(_welch(p_value=0.21))
    assert "Not statistically significant" in result.significance
    assert "not proof of no effect" in result.significance


def test_missing_alpha_yields_no_verdict() -> None:
    record = _welch()
    del record["alpha"]
    result = interpret(record)
    assert result.significance.startswith("Significance verdict: NOT_SUPPLIED")
    assert any("Alpha: NOT_SUPPLIED" in item for item in result.limitations)


def test_pearson_adds_causation_caution_and_bounds_estimate() -> None:
    record = _welch(test="pearson_correlation", statistic=3.1, df=28, estimate=0.5)
    result = interpret(record)
    assert result.restatement.startswith("r(28) = 3.1")
    assert any("causation" in item for item in result.limitations)
    with pytest.raises(StatReportError, match="between -1 and 1"):
        validate_result(_welch(test="pearson_correlation", estimate=1.4))


def test_declared_practical_threshold_is_compared() -> None:
    met = interpret(_welch(practical_threshold={"value": 3.0, "basis": "client SLA"}))
    assert "meets the threshold" in met.practical
    not_met = interpret(_welch(practical_threshold={"value": 5.0, "basis": "client SLA"}))
    assert "does not meet the threshold" in not_met.practical
    with pytest.raises(StatReportError, match="basis"):
        validate_result(_welch(practical_threshold={"value": 3.0}))


def test_invalid_inputs_are_rejected() -> None:
    with pytest.raises(StatReportError, match="p_value"):
        validate_result(_welch(p_value=1.4))
    with pytest.raises(StatReportError, match="df"):
        validate_result(_welch(df=0))
    with pytest.raises(StatReportError, match="lower"):
        validate_result(_welch(ci={"level": 0.95, "lower": 2.0, "upper": -2.0}))
    with pytest.raises(StatReportError, match="Unsupported test"):
        validate_result(_welch(test="anova"))
    with pytest.raises(StatReportError, match="status"):
        validate_result(_welch(assumptions=[{"name": "x", "status": "assumed"}]))


def test_markdown_render_and_cli_round_trip(tmp_path: Path) -> None:
    markdown = render_markdown(interpret(_welch()))
    assert "# Statistical report: Welch two-sample t-test" in markdown
    assert "p = 0.018" in markdown
    assert "## Limitations" in markdown

    source = tmp_path / "result.json"
    source.write_text(json.dumps(_welch()))
    out = tmp_path / "report.md"
    assert main(["--input", str(source), "--out", str(out)]) == 0
    assert "Welch two-sample t-test" in out.read_text()
    assert main(["--input", str(source), "--out", str(out)]) == 1

    broken = tmp_path / "broken.json"
    broken.write_text("{nope")
    assert main(["--input", str(broken)]) == 1
