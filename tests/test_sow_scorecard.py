"""Deterministic tests for the SOW Bottleneck Effectiveness Scorecard."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from vessell.sow_scorecard import (
    COMPONENTS,
    ScorecardError,
    blank_template,
    main,
    score_card,
    validate_scorecard,
)


def _card(scores: dict[str, int]) -> dict[str, Any]:
    return {
        "version": 1,
        "kind": "sow-scorecard",
        "project": "Synthetic project",
        "assessor": "Test assessor",
        "assessed_at": "2026-11-17",
        "components": {
            name: {
                "score": scores[name],
                "rationale": f"{name} rationale",
                "evidence": f"SOW section for {name}",
            }
            for name in COMPONENTS
        },
    }


def test_meets_threshold_band_and_necessity() -> None:
    result = score_card(_card({n: 2 for n in COMPONENTS}))
    assert result.total == 12
    assert result.band == "MEETS_THRESHOLD"
    assert result.necessity_met
    assert result.recommendation.startswith("Proceed")
    assert "not sufficient" in result.limits


def test_high_risk_band_recommends_delay() -> None:
    scores = dict.fromkeys(COMPONENTS, 1)
    scores["scope"] = 2
    scores["objectives"] = 2
    result = score_card(_card(scores))
    assert result.total == 8
    assert result.band == "HIGH_RISK"
    assert "80% failure" in result.band_basis
    assert "delay work authorization" in result.recommendation


def test_indeterminate_band_between_thresholds() -> None:
    scores = dict.fromkeys(COMPONENTS, 2)
    scores["tasks"] = 1
    result = score_card(_card(scores))
    assert result.total == 11
    assert result.band == "INDETERMINATE_BAND"
    assert "no failure rate was established" in result.band_basis


def test_necessity_rule_overrides_high_total() -> None:
    scores = dict.fromkeys(COMPONENTS, 3)
    scores["scope"] = 1
    result = score_card(_card(scores))
    assert result.total == 16
    assert result.band == "MEETS_THRESHOLD"
    assert not result.necessity_met
    assert "scope < 2" in result.necessity_detail
    assert "delay work authorization" in result.recommendation


def test_invalid_scores_and_missing_fields_are_rejected() -> None:
    bad_score = _card(dict.fromkeys(COMPONENTS, 2))
    bad_score["components"]["scope"]["score"] = 4
    with pytest.raises(ScorecardError, match="integer 0-3"):
        validate_scorecard(bad_score)

    bool_score = _card(dict.fromkeys(COMPONENTS, 2))
    bool_score["components"]["scope"]["score"] = True
    with pytest.raises(ScorecardError, match="integer 0-3"):
        validate_scorecard(bool_score)

    missing = _card(dict.fromkeys(COMPONENTS, 2))
    del missing["components"]["timeline"]
    with pytest.raises(ScorecardError, match="NOT_SUPPLIED"):
        validate_scorecard(missing)

    unknown = _card(dict.fromkeys(COMPONENTS, 2))
    unknown["components"]["budget"] = {"score": 2, "rationale": "x", "evidence": "y"}
    with pytest.raises(ScorecardError, match="Unknown components"):
        validate_scorecard(unknown)

    no_evidence = _card(dict.fromkeys(COMPONENTS, 2))
    no_evidence["components"]["scope"]["evidence"] = " "
    with pytest.raises(ScorecardError, match="evidence"):
        validate_scorecard(no_evidence)


def test_blank_template_is_not_a_valid_submission() -> None:
    template = blank_template("Demo")
    with pytest.raises(ScorecardError):
        validate_scorecard(template)


def test_cli_template_score_and_overwrite_refusal(tmp_path: Path) -> None:
    template_file = tmp_path / "card.json"
    assert main(["template", "--out", str(template_file), "--project", "Demo"]) == 0
    assert main(["template", "--out", str(template_file)]) == 1

    completed = _card(dict.fromkeys(COMPONENTS, 2))
    card_file = tmp_path / "completed.json"
    card_file.write_text(json.dumps(completed))
    out_file = tmp_path / "result.json"
    assert main(["score", "--input", str(card_file), "--out", str(out_file)]) == 0
    result = json.loads(out_file.read_text())
    assert result["total"] == 12
    assert result["band"] == "MEETS_THRESHOLD"
    assert main(["score", "--input", str(card_file), "--out", str(out_file)]) == 1

    broken = tmp_path / "broken.json"
    broken.write_text("{not json")
    assert main(["score", "--input", str(broken)]) == 1
