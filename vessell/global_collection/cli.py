"""Command-line interface for the global-collection engine."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from vessell.global_collection.engine import RunSummary, backfill, collect, run_service
from vessell.global_collection.handoff import HandoffError, write_handoff_task
from vessell.global_collection.reports import write_ledger_csv, write_run_summary, write_sitrep
from vessell.global_collection.sources import CatalogError, SourceConfig, load_catalog
from vessell.global_collection.store import EvidenceStore
from vessell.global_collection.transport import SafeTransport

DEFAULT_STATE_DIR = Path.home() / ".vessell" / "global_collection"
DEFAULT_CONFIG = Path("config") / "global_sources.json"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vessell-global",
        description="Bounded open-source metadata collection with provenance and human review.",
    )
    parser.add_argument("--config", default=str(DEFAULT_CONFIG), help="Source catalog JSON path.")
    parser.add_argument(
        "--state-dir", default=str(DEFAULT_STATE_DIR), help="SQLite and reports directory."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("sources", help="List configured sources and enablement.")
    sub.add_parser("init", help="Create the evidence database.")
    for name, cap in (("collect", 25), ("backfill", 35)):
        cmd = sub.add_parser(name, help=f"Run {name} against enabled sources.")
        cmd.add_argument("--max-requests", type=int, default=cap)
    sub.add_parser("report", help="Write draft Markdown/CSV/JSON reports.")
    sub.add_parser("audit", help="Verify stored record SHA-256 hashes.")
    review = sub.add_parser("review", help="Record a named human review for one record.")
    review.add_argument("record_id", type=int)
    review.add_argument("--reviewer", required=True)
    review.add_argument(
        "--decision", required=True, choices=("corroborated", "insufficient", "rejected")
    )
    review.add_argument("--reason", required=True)
    handoff = sub.add_parser("handoff", help="Export corroborated leads as a research task.")
    handoff.add_argument("--theater", required=True)
    handoff.add_argument("--question", required=True)
    handoff.add_argument("--task-path", required=True)
    service = sub.add_parser("run-service", help="Foreground interval collection loop.")
    service.add_argument("--interval-seconds", type=int, default=21600)
    service.add_argument("--max-requests", type=int, default=25)
    service.add_argument("--iterations", type=int, default=None)
    return parser


def _write_reports(
    store: EvidenceStore,
    out_dir: Path,
    summary: RunSummary | None,
    catalog: list[SourceConfig] | None,
) -> None:
    sitrep = write_sitrep(store, out_dir, summary=summary, catalog=catalog)
    ledger = write_ledger_csv(store, out_dir)
    run_summary = write_run_summary(store, out_dir, summary)
    for path in (sitrep, ledger, run_summary):
        print(path)


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    state_dir = Path(args.state_dir)
    db_path = state_dir / "evidence.sqlite"
    reports_dir = state_dir / "reports"
    command = str(args.command)

    catalog: list[SourceConfig] = []
    if command in {"sources", "collect", "backfill", "run-service", "report"}:
        try:
            catalog = load_catalog(args.config)
        except (CatalogError, OSError, json.JSONDecodeError) as exc:
            print(f"Catalog error: {exc}")
            return 2
        if not catalog:
            print("Catalog error: no sources configured.")
            return 2

    if command == "sources":
        for source in catalog:
            state = "ENABLED" if source.enabled else "disabled"
            print(f"{source.source_id} [{state}] kind={source.kind} theater={source.theater}")
            if source.notes:
                print(f"  note: {source.notes}")
        return 0

    with EvidenceStore(db_path) as store:
        if command == "init":
            print(f"Initialized evidence store at {db_path}")
            return 0
        if command == "collect":
            summary = collect(catalog, store, SafeTransport(), max_requests=int(args.max_requests))
            print(json.dumps(summary.as_dict(), indent=2))
            return 0 if not summary.failures else 1
        if command == "backfill":
            summary = backfill(catalog, store, SafeTransport(), max_requests=int(args.max_requests))
            print(json.dumps(summary.as_dict(), indent=2))
            return 0 if not summary.failures else 1
        if command == "report":
            _write_reports(store, reports_dir, None, catalog)
            return 0
        if command == "audit":
            audit = store.audit()
            print(f"{audit.checked} records checked; {len(audit.mismatches)} mismatches.")
            if audit.mismatches:
                print(f"Mismatched record ids: {audit.mismatches}")
            return 0 if not audit.mismatches else 1
        if command == "review":
            try:
                store.add_review(
                    int(args.record_id), str(args.reviewer), str(args.decision), str(args.reason)
                )
            except ValueError as exc:
                print(f"Review error: {exc}")
                return 2
            print(f"Review recorded for record {args.record_id}.")
            return 0
        if command == "handoff":
            try:
                path = write_handoff_task(
                    store, str(args.theater), str(args.question), str(args.task_path)
                )
            except (HandoffError, ValueError) as exc:
                print(f"Handoff error: {exc}")
                return 2
            print(f"Handoff task written to {path}")
            print("Run it with: vessell-research-pipeline " + str(path))
            return 0
        if command == "run-service":
            summaries = run_service(
                catalog,
                store,
                SafeTransport(),
                interval_seconds=int(args.interval_seconds),
                max_requests=int(args.max_requests),
                iterations=args.iterations,
            )
            print(json.dumps([s.as_dict() for s in summaries], indent=2))
            return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
