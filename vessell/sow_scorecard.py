"""Deterministic SOW Bottleneck Effectiveness Scorecard.

Implements the owner's thesis scoring system: six SOW components scored 0-3
(18-point composite), the >=12 / <=8 outcome bands, and the Scope/Objectives
necessity rule. The tool validates and classifies a human-assessed scorecard;
it does not auto-score prose, create evidence, or authorize work.

Source: owner thesis chapters 3-6 (local files, not vendored). Thesis findings
are from a 30-project post-mortem study; they are correlational and the thesis
itself states high scores are necessary but not sufficient for success.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

COMPONENTS: tuple[str, ...] = (
    "background",
    "objectives",
    "scope",
    "tasks",
    "deliverables",
    "timeline",
)
NECESSARY_COMPONENTS: tuple[str, ...] = ("scope", "objectives")
NECESSARY_MINIMUM = 2
MAX_COMPONENT_SCORE = 3
MEETS_THRESHOLD_TOTAL = 12
HIGH_RISK_TOTAL = 8

SCORE_MEANINGS: dict[int, str] = {
    0: "Component absent or completely ambiguous",
    1: "Component present but lacks forcing mechanism",
    2: "Component creates partial bottleneck",
    3: "Component creates effective bottleneck",
}

Band = Literal["MEETS_THRESHOLD", "INDETERMINATE_BAND", "HIGH_RISK"]


@dataclass(frozen=True)
class ComponentResult:
    component: str
    score: int
    meaning: str
    rationale: str
    evidence: str


@dataclass(frozen=True)
class ScorecardResult:
    project: str
    assessor: str
    assessed_at: str
    components: tuple[ComponentResult, ...]
    total: int
    max_total: int
    band: Band
    band_basis: str
    necessity_met: bool
    necessity_detail: str
    recommendation: str
    limits: str


class ScorecardError(ValueError):
    """Raised when a scorecard document is invalid."""


def _require_str(record: dict[str, Any], key: str) -> str:
    value = record.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ScorecardError(f"Field '{key}' must be a non-empty string")
    return value.strip()


def validate_scorecard(record: dict[str, Any]) -> dict[str, Any]:
    """Validate a scorecard document; raise ScorecardError on any defect."""
    if record.get("version") != 1 or record.get("kind") != "sow-scorecard":
        raise ScorecardError("Scorecard requires version 1 and kind 'sow-scorecard'")
    for key in ("project", "assessor", "assessed_at"):
        _require_str(record, key)
    components = record.get("components")
    if not isinstance(components, dict):
        raise ScorecardError("Field 'components' must be an object")
    missing = [name for name in COMPONENTS if name not in components]
    if missing:
        raise ScorecardError(
            f"Missing components: {', '.join(missing)}. Score every component; "
            "use score 0 with a rationale when a section is absent — "
            "an unscored component is NOT_SUPPLIED, not a zero."
        )
    unknown = [name for name in components if name not in COMPONENTS]
    if unknown:
        raise ScorecardError(f"Unknown components: {', '.join(unknown)}")
    for name in COMPONENTS:
        entry = components[name]
        if not isinstance(entry, dict):
            raise ScorecardError(f"Component '{name}' must be an object")
        score = entry.get("score")
        if not isinstance(score, int) or isinstance(score, bool) or not 0 <= score <= MAX_COMPONENT_SCORE:
            raise ScorecardError(f"Component '{name}' score must be an integer 0-{MAX_COMPONENT_SCORE}")
        for key in ("rationale", "evidence"):
            value = entry.get(key)
            if not isinstance(value, str) or not value.strip():
                raise ScorecardError(
                    f"Component '{name}' requires a non-empty '{key}' quoting or citing the SOW text"
                )
    return record


def score_card(record: dict[str, Any]) -> ScorecardResult:
    """Classify a validated scorecard using the thesis bands and necessity rule."""
    validate_scorecard(record)
    rows: list[ComponentResult] = []
    for name in COMPONENTS:
        entry = record["components"][name]
        rows.append(
            ComponentResult(
                component=name,
                score=entry["score"],
                meaning=SCORE_MEANINGS[entry["score"]],
                rationale=entry["rationale"].strip(),
                evidence=entry["evidence"].strip(),
            )
        )
    total = sum(row.score for row in rows)
    if total >= MEETS_THRESHOLD_TOTAL:
        band: Band = "MEETS_THRESHOLD"
        basis = "Thesis cohort with total >=12 had 0% failure rate (n=30 study)."
    elif total <= HIGH_RISK_TOTAL:
        band = "HIGH_RISK"
        basis = "Thesis cohort with total <=8 had 80% failure rate (n=30 study)."
    else:
        band = "INDETERMINATE_BAND"
        basis = "Totals 9-11 fall between the thesis thresholds; no failure rate was established."
    weak = [
        row.component
        for row in rows
        if row.component in NECESSARY_COMPONENTS and row.score < NECESSARY_MINIMUM
    ]
    necessity_met = not weak
    necessity_detail = (
        "Scope and Objectives both scored >=2 (thesis necessity finding met)."
        if necessity_met
        else (
            "Necessity finding not met: "
            + ", ".join(f"{name} < {NECESSARY_MINIMUM}" for name in weak)
            + ". Thesis: projects can succeed with weaker Timeline/Tasks only when "
            "Scope >=2 and Objectives >=2."
        )
    )
    if band == "MEETS_THRESHOLD" and necessity_met:
        recommendation = "Proceed per thesis guidance; keep the scorecard with the project record."
    else:
        recommendation = (
            "Thesis guidance: delay work authorization until the SOW is strengthened, "
            "or proceed only with explicit written acknowledgment of elevated risk."
        )
    return ScorecardResult(
        project=record["project"].strip(),
        assessor=record["assessor"].strip(),
        assessed_at=record["assessed_at"].strip(),
        components=tuple(rows),
        total=total,
        max_total=MAX_COMPONENT_SCORE * len(COMPONENTS),
        band=band,
        band_basis=basis,
        necessity_met=necessity_met,
        necessity_detail=necessity_detail,
        recommendation=recommendation,
        limits=(
            "Human-assessed scores classified deterministically. High scores are "
            "necessary but not sufficient for success (thesis Limitation 1); bands "
            "are correlational findings from one 30-project study, not guarantees. "
            "This result does not authorize work."
        ),
    )


def blank_template(project: str = "NOT_SUPPLIED") -> dict[str, Any]:
    """Return an empty scorecard document for human completion."""
    return {
        "version": 1,
        "kind": "sow-scorecard",
        "project": project,
        "assessor": "NOT_SUPPLIED",
        "assessed_at": "NOT_SUPPLIED",
        "scale": {str(k): v for k, v in SCORE_MEANINGS.items()},
        "components": {
            name: {"score": 0, "rationale": "", "evidence": ""} for name in COMPONENTS
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="vf-sow-scorecard",
        description="Validate and classify a SOW Bottleneck Effectiveness Scorecard.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    score_cmd = sub.add_parser("score", help="Validate and classify a completed scorecard")
    score_cmd.add_argument("--input", required=True, help="Scorecard JSON file")
    score_cmd.add_argument("--out", help="Optional path for the JSON result (must not exist)")
    template_cmd = sub.add_parser("template", help="Write a blank scorecard for human completion")
    template_cmd.add_argument("--out", required=True, help="Destination file (must not exist)")
    template_cmd.add_argument("--project", default="NOT_SUPPLIED")
    args = parser.parse_args(argv)
    if args.command == "template":
        destination = Path(args.out)
        if destination.exists():
            print(f"ERROR: {destination} already exists")
            return 1
        destination.write_text(json.dumps(blank_template(args.project), indent=2) + "\n")
        print(f"Blank scorecard written to {destination}")
        return 0
    try:
        record = json.loads(Path(args.input).read_text())
        result = score_card(record)
    except (OSError, json.JSONDecodeError, ScorecardError) as error:
        print(f"ERROR: {error}")
        return 1
    payload = asdict(result)
    rendered = json.dumps(payload, indent=2)
    if args.out:
        destination = Path(args.out)
        if destination.exists():
            print(f"ERROR: {destination} already exists")
            return 1
        destination.write_text(rendered + "\n")
    print(rendered)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
