"""Inspectable lexical relevance ranking for extracted research passages."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "be",
    "can",
    "does",
    "for",
    "from",
    "in",
    "is",
    "it",
    "of",
    "on",
    "one",
    "or",
    "the",
    "this",
    "to",
    "was",
    "what",
    "when",
    "where",
    "which",
    "with",
}
NOISE_PATTERNS = (
    r"skip to content",
    r"cookie preferences",
    r"accept all cookies",
    r"socialize linkedin",
    r"smaller larger reset",
    r"menu search this site",
)
_NOISE = tuple(re.compile(pattern, re.IGNORECASE) for pattern in NOISE_PATTERNS)
_WORD = re.compile(r"[a-z0-9]+")
_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")


@dataclass(frozen=True)
class RankedPassage:
    text: str
    score: float


def terms(text: str) -> set[str]:
    """Return normalized, non-stopword terms for transparent lexical matching."""
    return {
        word
        for word in _WORD.findall(text.lower())
        if len(word) > 2 and word not in STOPWORDS
    }


def is_noise(text: str) -> bool:
    return any(pattern.search(text) for pattern in _NOISE)


def split_passages(text: str) -> list[str]:
    """Split extracted text into bounded sentence-like passages, dropping page furniture."""
    passages: list[str] = []
    for candidate in _SENTENCE.split(text):
        passage = " ".join(candidate.split()).strip()
        if passage and not is_noise(passage):
            passages.append(passage)
    return passages


def rank_passages(
    question: str,
    passages: Iterable[str],
    *,
    minimum_score: float = 0.35,
) -> list[RankedPassage]:
    """Rank by the fraction of question terms found in each non-noise passage."""
    if not 0 <= minimum_score <= 1:
        raise ValueError("minimum_score must be between 0 and 1.")
    question_terms = terms(question)
    if not question_terms:
        return []
    ranked: list[RankedPassage] = []
    seen: set[str] = set()
    for candidate in passages:
        for passage in split_passages(candidate):
            normalized = " ".join(passage.split())
            if normalized in seen:
                continue
            seen.add(normalized)
            passage_terms = terms(normalized)
            score = len(question_terms & passage_terms) / len(question_terms)
            if score >= minimum_score:
                ranked.append(RankedPassage(normalized, score))
    return sorted(ranked, key=lambda item: (-item.score, item.text.casefold()))
