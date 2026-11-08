"""Quality gate for lexical evidence relevance; it does not verify claims."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .quality import rank_passages, split_passages

DEFAULT_MIN_RELEVANT_PASSAGES = 2
DEFAULT_MINIMUM_SCORE = 0.35


@dataclass(frozen=True)
class ResearchAssessment:
    status: str
    relevant_passages: int
    best_score: float
    reasons: list[str]


def assess_research(
    question: str,
    extracted_texts: Sequence[str],
    min_relevant_passages: int = DEFAULT_MIN_RELEVANT_PASSAGES,
    minimum_score: float = DEFAULT_MINIMUM_SCORE,
) -> ResearchAssessment:
    if type(min_relevant_passages) is not int or min_relevant_passages < 1:
        raise ValueError("min_relevant_passages must be a positive integer.")
    if (
        isinstance(minimum_score, bool)
        or not isinstance(minimum_score, (int, float))
        or not 0 <= minimum_score <= 1
    ):
        raise ValueError("minimum_score must be a number between 0 and 1.")
    if not question.strip():
        raise ValueError("Research assessment requires a non-empty question.")
    candidates = [
        passage
        for text in extracted_texts
        for passage in split_passages(text)
    ]
    ranked = rank_passages(question, candidates, minimum_score=minimum_score)
    reasons: list[str] = []
    if not ranked:
        reasons.append("No passages met the lexical relevance threshold.")
    if len(ranked) < min_relevant_passages:
        reasons.append(
            f"Found {len(ranked)} relevant passage(s); "
            f"{min_relevant_passages} are required."
        )
    return ResearchAssessment(
        status="READY_FOR_REVIEW" if not reasons else "INSUFFICIENT_EVIDENCE",
        relevant_passages=len(ranked),
        best_score=ranked[0].score if ranked else 0.0,
        reasons=reasons,
    )
