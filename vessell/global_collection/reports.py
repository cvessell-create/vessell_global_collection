"""Draft report generation: Markdown situation report, CSV ledger, JSON summary.

Reports describe collection coverage and preserved uncertainty. They never
manufacture events, forecasts, threat scores, intent attribution, or IC
confidence levels, and they are drafts pending human review and release gates.
"""

from __future__ import annotations

import csv
import json
from datetime import UTC, datetime
from pathlib import Path

from vessell.global_collection.engine import RunSummary
from vessell.global_collection.sources import THEATERS, SourceConfig
from vessell.global_collection.store import EvidenceStore

_GDELT_ATTRIBUTION = (
    "**GDELT attribution:** News discovery metadata sourced from "
    "[the GDELT Project](https://www.gdeltproject.org/); linked publishers "
    "retain their own rights."
)

_ALTERNATIVES = (
    "- Parallel crises can share reporting attention without causal connections.",
    "- Similar wording may result from syndicated reporting, not coordinated messaging.",
    (
        "- Missing records may reflect access limits, latency, geographic source bias or"
        " source unavailability rather than absence of events."
    ),
    (
        "- Documented cooperation does not establish a current financial transfer or"
        " operational tasking."
    ),
)

_HARM_GATE = (
    (
        "- Do not export private-person dossiers, exact tactical targeting data or"
        " operational payment routes."
    ),
    (
        "- Preserve contradicted and unresolved hypotheses. Source metadata does not"
        " create IC confidence levels."
    ),
    (
        "- Publication requires human source/preview-bound review through existing"
        " VessellFramework release controls."
    ),
)


def _label(theater: str) -> str:
    return theater.replace("_", " ").title()


def write_sitrep(
    store: EvidenceStore,
    out_dir: Path,
    *,
    summary: RunSummary | None = None,
    catalog: list[SourceConfig] | None = None,
) -> Path:
    """Write GLOBAL_SITREP_DRAFT.md plus per-theater briefs. Returns the sitrep path."""
    out_dir.mkdir(parents=True, exist_ok=True)
    counts = store.theater_counts()
    audit = store.audit()
    total = sum(counts.values())
    covered = sum(1 for theater in THEATERS if counts.get(theater, 0) > 0)
    uses_gdelt = catalog is None or any(
        source.kind == "gdelt_doc" and source.enabled for source in catalog
    )
    lines: list[str] = [
        "# VessellFramework — Global Collection / Situational Awareness",
        "",
        f"**Generated UTC:** {datetime.now(tz=UTC).isoformat(timespec='seconds')}",
        "**Standing:** RESEARCH DRAFT — NOT HUMAN-REVIEWED / NOT RELEASED",
        (
            "**Scope:** Dated open-source metadata; descriptions are original publisher"
            " claims, not independently verified facts."
        ),
        "**No probability forecast or attribution of intent is produced by this collector.**",
        "",
        "## Bottom Line Up Front",
        (
            f"{total} unique metadata records are currently stored across {covered} of seven"
            " theaters. This measures collection coverage, not geopolitical escalation or"
            " independent corroboration."
        ),
        "",
        (
            f"**Ledger integrity:** {audit.checked} records checked;"
            f" {len(audit.mismatches)} SHA-256 mismatches."
        ),
        "",
        "## Theater collection briefs",
    ]
    for theater in THEATERS:
        count = counts.get(theater, 0)
        lines += [
            "",
            f"### {_label(theater)} — {count} records",
            "Collection status is an evidence lead, not a verified event assessment.",
        ]
        if count == 0:
            lines.append("- COLLECTION GAP: no dated metadata received for this theater.")
        else:
            for record in store.theater_records(theater)[:5]:
                title = record.title or "(untitled)"
                lines.append(f"- {record.published_utc or 'undated'} — {title} ({record.origin})")
        _write_theater_brief(store, out_dir, theater, count)
    if uses_gdelt:
        lines += ["", _GDELT_ATTRIBUTION]
    lines += [
        "",
        "## Cross-theater relationship and verification gate",
        (
            "No relation, shared command, influence campaign, funding transfer, or causal"
            " cascade is automatically inferred from coincident terms, sources, geography,"
            " or timestamps."
        ),
        (
            "Source independence is NOT VERIFIED until an analyst reviews original evidence"
            " streams and their ultimate reporting roots."
        ),
        "",
        "## Source access and collection failures",
    ]
    failures = store.journal_failures()
    if summary is not None and summary.failures:
        lines += [f"- {failure}" for failure in summary.failures]
    elif failures:
        lines += [f"- {source}: {error}" for source, _url, error in failures]
    else:
        lines.append("- No live run attached; existing records and historical fetch logs only.")
    lines += ["", "## Alternative hypotheses / disconfirmers", *_ALTERNATIVES]
    lines += ["", "## Harm Gate and publication authority", *_HARM_GATE]
    lines += [
        "",
        "## Operational boundaries",
        (
            "This local report is *not* an accredited U.S. government intelligence product;"
            " no official classification, approval or source verification is claimed."
        ),
        "",
    ]
    path = out_dir / "GLOBAL_SITREP_DRAFT.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def _write_theater_brief(store: EvidenceStore, out_dir: Path, theater: str, count: int) -> None:
    lines = [
        f"# Theater brief — {_label(theater)} (DRAFT, not released)",
        "",
        (
            f"{count} stored metadata records. Collection coverage only;"
            " not a verified event assessment."
        ),
        "",
    ]
    for record in store.theater_records(theater):
        valid = "valid" if record.review_valid else "none/stale"
        lines.append(
            f"- [{record.record_id}] {record.published_utc or 'undated'} —"
            f" {record.title or '(untitled)'} | {record.record_url}"
            f" | review: {record.review_decision or 'none'} ({valid})"
        )
    (out_dir / f"THEATER_{theater.upper()}.md").write_text("\n".join(lines), encoding="utf-8")


def write_ledger_csv(store: EvidenceStore, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "EVIDENCE_LEDGER.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "record_id",
                "source_id",
                "theater",
                "record_url",
                "title",
                "published_utc",
                "language",
                "origin",
                "row_sha256",
                "review_decision",
                "review_valid",
            ]
        )
        for record in store.all_records():
            writer.writerow(
                [
                    record.record_id,
                    record.source_id,
                    record.theater,
                    record.record_url,
                    record.title,
                    record.published_utc,
                    record.language,
                    record.origin,
                    record.row_sha256,
                    record.review_decision or "",
                    str(record.review_valid).lower(),
                ]
            )
    return path


def write_run_summary(store: EvidenceStore, out_dir: Path, summary: RunSummary | None) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    audit = store.audit()
    payload: dict[str, object] = {
        "generated_utc": datetime.now(tz=UTC).isoformat(timespec="seconds"),
        "theater_counts": store.theater_counts(),
        "records_total": sum(store.theater_counts().values()),
        "audit_checked": audit.checked,
        "audit_mismatches": audit.mismatches,
        "run": summary.as_dict() if summary is not None else None,
    }
    path = out_dir / "RUN_SUMMARY.json"
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return path
