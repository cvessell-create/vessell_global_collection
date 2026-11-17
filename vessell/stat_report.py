"""Deterministic statistical reporting and interpretation engine.

Candidate 01: converts a structured statistical result (exported from R or
entered from validated output) into a plain-language interpretation that
preserves the reported statistics, assumptions and limitations. Rendering is
template-based and deterministic — no model call, no invented values.

Practical significance is reported only against a caller-declared threshold;
statistical significance is judged only against a caller-declared alpha.
Missing inputs surface as NOT_SUPPLIED rather than defaults.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

SUPPORTED_TESTS: dict[str, str] = {
    "welch_t": "Welch two-sample t-test",
    "student_t": "Student two-sample t-test",
    "paired_t": "Paired t-test",
    "one_sample_t": "One-sample t-test",
    "pearson_correlation": "Pearson correlation",
}
T_FAMILY = ("welch_t", "student_t", "paired_t", "one_sample_t")


class StatReportError(ValueError):
    """Raised when a statistical result document is invalid."""


@dataclass(frozen=True)
class Interpretation:
    test_label: str
    variables: str
    restatement: str
    significance: str
    direction: str
    effect: str
    practical: str
    assumptions: tuple[str, ...]
    limitations: tuple[str, ...]
    provenance: str


def _num(record: dict[str, Any], key: str) -> float:
    value = record.get(key)
    if value is None:
        raise StatReportError(f"Field '{key}' is required")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise StatReportError(f"Field '{key}' must be numeric")
    return float(value)


def _optional_num(record: dict[str, Any], key: str) -> float | None:
    return None if record.get(key) is None else _num(record, key)


def validate_result(record: dict[str, Any]) -> dict[str, Any]:
    """Validate a stat-result document; raise StatReportError on any defect."""
    if record.get("version") != 1 or record.get("kind") != "stat-result":
        raise StatReportError("Result requires version 1 and kind 'stat-result'")
    test = record.get("test")
    if test not in SUPPORTED_TESTS:
        raise StatReportError(
            f"Unsupported test '{test}'; supported: {', '.join(sorted(SUPPORTED_TESTS))}"
        )
    if not isinstance(record.get("variables"), str) or not record["variables"].strip():
        raise StatReportError("Field 'variables' must describe what was compared or correlated")
    if not isinstance(record.get("data_source"), str) or not record["data_source"].strip():
        raise StatReportError("Field 'data_source' must state where the data came from")
    _num(record, "statistic")
    df = _num(record, "df")
    p_value = _num(record, "p_value")
    if not 0.0 <= p_value <= 1.0:
        raise StatReportError("p_value must be between 0 and 1")
    if df <= 0:
        raise StatReportError("df must be positive")
    estimate = _num(record, "estimate")
    if test == "pearson_correlation" and not -1.0 <= estimate <= 1.0:
        raise StatReportError("Correlation estimate must be between -1 and 1")
    ci = record.get("ci")
    if ci is not None:
        if not isinstance(ci, dict):
            raise StatReportError("ci must be an object with level, lower, upper")
        level = _num(ci, "level")
        lower = _num(ci, "lower")
        upper = _num(ci, "upper")
        if not 0.0 < level < 1.0:
            raise StatReportError("ci.level must be between 0 and 1 (e.g. 0.95)")
        if lower > upper:
            raise StatReportError("ci.lower must not exceed ci.upper")
    alpha = _optional_num(record, "alpha")
    if alpha is not None and not 0.0 < alpha < 1.0:
        raise StatReportError("alpha must be between 0 and 1")
    threshold = record.get("practical_threshold")
    if threshold is not None:
        if not isinstance(threshold, dict) or threshold.get("value") is None \
                or not isinstance(threshold.get("basis"), str) or not threshold["basis"].strip():
            raise StatReportError(
                "practical_threshold must supply a numeric 'value' and a 'basis' stating who declared it"
            )
        _num(threshold, "value")
    assumptions = record.get("assumptions", [])
    if not isinstance(assumptions, list):
        raise StatReportError("assumptions must be a list")
    for item in assumptions:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) \
                or item.get("status") not in ("checked", "reported", "NOT_CHECKED"):
            raise StatReportError(
                "Each assumption needs a name and status checked/reported/NOT_CHECKED"
            )
    return record


def _format_p(p_value: float) -> str:
    return "p < .001" if p_value < 0.001 else f"p = {p_value:.3f}"


def interpret(record: dict[str, Any]) -> Interpretation:
    """Build the deterministic interpretation of a validated result."""
    validate_result(record)
    test: str = record["test"]
    statistic: float = float(record["statistic"])
    df: float = float(record["df"])
    p_value: float = float(record["p_value"])
    estimate: float = float(record["estimate"])
    alpha = record.get("alpha")
    symbol = "r" if test == "pearson_correlation" else "t"
    df_text = f"{df:g}"
    restatement = f"{symbol}({df_text}) = {statistic:g}, {_format_p(p_value)}"
    ci = record.get("ci")
    if ci:
        restatement += (
            f", {float(ci['level']) * 100:g}% CI [{float(ci['lower']):g}, {float(ci['upper']):g}]"
        )
    if test == "pearson_correlation":
        restatement += f", r = {estimate:g}"
    else:
        restatement += f", estimate = {estimate:g}"

    if alpha is None:
        significance = (
            "Significance verdict: NOT_SUPPLIED — no alpha was declared; "
            f"the reported value is {_format_p(p_value)}."
        )
    elif p_value < float(alpha):
        significance = f"Statistically significant at the declared alpha = {float(alpha):g}."
    else:
        significance = (
            f"Not statistically significant at the declared alpha = {float(alpha):g}; "
            "this is a failure to reject the null hypothesis, not proof of no effect."
        )

    if estimate > 0:
        direction_word = "positive" if test == "pearson_correlation" else "higher for the first group/condition"
    elif estimate < 0:
        direction_word = "negative" if test == "pearson_correlation" else "lower for the first group/condition"
    else:
        direction_word = "zero"
    direction = f"Direction of the reported estimate: {direction_word} ({estimate:g})."

    effect_entry = record.get("effect_size")
    if isinstance(effect_entry, dict) and isinstance(effect_entry.get("name"), str) \
            and isinstance(effect_entry.get("value"), (int, float)):
        effect = (
            f"Reported effect size: {effect_entry['name']} = {float(effect_entry['value']):g}. "
            "No qualitative label is applied unless a benchmark source is declared."
        )
    else:
        effect = "Effect size: NOT_SUPPLIED."

    threshold = record.get("practical_threshold")
    if isinstance(threshold, dict):
        value = float(threshold["value"])
        met = abs(estimate) >= value
        practical = (
            f"Practical significance (declared threshold {value:g}, basis: {threshold['basis']}): "
            + ("the estimate meets the threshold." if met else "the estimate does not meet the threshold.")
        )
    else:
        practical = (
            "Practical significance: NOT_SUPPLIED — no declared threshold; statistical "
            "significance alone does not establish practical importance."
        )

    assumptions = tuple(
        f"{item['name']}: {item['status']}" + (f" — {item['note']}" if item.get("note") else "")
        for item in record.get("assumptions", [])
    ) or ("Assumptions: NOT_SUPPLIED.",)

    limitations: list[str] = []
    if test == "pearson_correlation":
        limitations.append("Correlation does not establish causation.")
    unchecked = [
        item["name"] for item in record.get("assumptions", []) if item["status"] == "NOT_CHECKED"
    ]
    if unchecked:
        limitations.append("Assumptions not checked: " + ", ".join(unchecked) + ".")
    if record.get("ci") is None:
        limitations.append("Confidence interval: NOT_SUPPLIED.")
    if alpha is None:
        limitations.append("Alpha: NOT_SUPPLIED; no significance verdict was made.")
    limitations.append(
        "Interpretation restates the supplied result; it does not verify the underlying "
        "analysis, data quality, or study design."
    )
    return Interpretation(
        test_label=SUPPORTED_TESTS[test],
        variables=record["variables"].strip(),
        restatement=restatement,
        significance=significance,
        direction=direction,
        effect=effect,
        practical=practical,
        assumptions=assumptions,
        limitations=tuple(limitations),
        provenance=f"Data source as supplied: {record['data_source'].strip()}",
    )


def render_markdown(result: Interpretation) -> str:
    lines = [
        f"# Statistical report: {result.test_label}",
        "",
        f"**Variables:** {result.variables}",
        "",
        f"**Result:** {result.restatement}",
        "",
        f"- {result.significance}",
        f"- {result.direction}",
        f"- {result.effect}",
        f"- {result.practical}",
        "",
        "## Assumptions (as supplied)",
        "",
        *[f"- {item}" for item in result.assumptions],
        "",
        "## Limitations",
        "",
        *[f"- {item}" for item in result.limitations],
        "",
        f"*{result.provenance}*",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="vf-stat-report",
        description="Deterministic narrative interpretation of a structured statistical result.",
    )
    parser.add_argument("--input", required=True, help="stat-result JSON file")
    parser.add_argument("--out", help="Optional Markdown destination (must not exist)")
    parser.add_argument("--json-out", help="Optional JSON destination (must not exist)")
    args = parser.parse_args(argv)
    try:
        record = json.loads(Path(args.input).read_text())
        result = interpret(record)
    except (OSError, json.JSONDecodeError, StatReportError) as error:
        print(f"ERROR: {error}")
        return 1
    markdown = render_markdown(result)
    for destination_arg, payload in ((args.out, markdown), (args.json_out, json.dumps(asdict(result), indent=2) + "\n")):
        if destination_arg:
            destination = Path(destination_arg)
            if destination.exists():
                print(f"ERROR: {destination} already exists")
                return 1
            destination.write_text(payload)
    print(markdown)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
