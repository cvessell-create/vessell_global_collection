from __future__ import annotations

from vessell.research.acceptance import assess_research
from vessell.research.quality import rank_passages, split_passages


def test_navigation_noise_is_rejected() -> None:
    question = "Python documentation"
    passages = [
        "Skip to content Menu Search This Site Python documentation",
        "The Python documentation describes the language and provides reference materials for developers.",
    ]
    ranked = rank_passages(question, passages, minimum_score=0.35)
    assert len(ranked) == 1
    assert "reference materials" in ranked[0].text


def test_irrelevant_evidence_is_rejected() -> None:
    result = assess_research(
        question="software supply chain security risks",
        extracted_texts=[
            "The Python documentation describes lists, tuples, and dictionaries."
        ],
    )
    assert result.status == "INSUFFICIENT_EVIDENCE"
    assert result.relevant_passages == 0
    assert result.best_score == 0
    assert result.reasons


def test_relevant_passages_meet_review_gate_but_not_verification() -> None:
    result = assess_research(
        question="software supply chain security risks",
        extracted_texts=[
            (
                "Software supply chain security reviews dependencies before release. "
                "Teams inspect supply chain risks and secure dependencies during development."
            )
        ],
    )
    assert result.status == "READY_FOR_REVIEW"
    assert result.relevant_passages == 2
    assert result.best_score >= 0.35


def test_split_passages_removes_common_page_furniture() -> None:
    passages = split_passages(
        "Skip to content. Main guidance explains secure dependency updates."
    )
    assert passages == ["Main guidance explains secure dependency updates."]
