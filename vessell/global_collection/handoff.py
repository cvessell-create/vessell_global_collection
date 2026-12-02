"""Export human-corroborated leads as a bounded research-pipeline task.

The handoff exports at most ten leads whose latest named-human review is
``corroborated`` and still bound to the record's exact current SHA-256. It
produces the existing ``vessell.research.cli`` task format and cannot bypass
registered-source policy or issue autonomous publication.
"""

from __future__ import annotations

import json
from pathlib import Path

from vessell.global_collection.sources import THEATERS
from vessell.global_collection.store import EvidenceStore

MAX_LEADS = 10


class HandoffError(ValueError):
    """Raised when no human-corroborated leads exist for the requested theater."""


def build_handoff_task(store: EvidenceStore, theater: str, question: str) -> dict[str, object]:
    """Build a research task dict from corroborated, SHA-valid leads only."""
    if theater not in THEATERS:
        raise ValueError(f"Unknown theater {theater!r}; expected one of {THEATERS}.")
    if not question.strip():
        raise ValueError("A substantive research question is required.")
    leads = store.corroborated_leads(theater, limit=MAX_LEADS)
    if not leads:
        raise HandoffError(
            f"No human-corroborated leads for theater {theater!r}; review records first."
        )
    return {
        "name": f"global-collection handoff: {theater}",
        "question": question,
        "urls": [lead.record_url for lead in leads],
        "mode": "research",
    }


def write_handoff_task(
    store: EvidenceStore, theater: str, question: str, task_path: str | Path
) -> Path:
    task = build_handoff_task(store, theater, question)
    path = Path(task_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(task, indent=2, ensure_ascii=False), encoding="utf-8")
    return path
