"""Command-line interface for the global-collection engine."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

from vessell.global_collection.engine import RunSummary, backfill, collect, run_service
from vessell.global_collection.handoff import HandoffError, write_handoff_task
from vessell.global_collection.reports import write_ledger_csv, write_run_summary, write_sitrep
from vessell.global_collection.sources import CatalogError, SourceConfig, load_catalog
from vessell.global_collection.store import EvidenceStore
from vessell.global_collection.transport import SafeTransport

DEFAULT_STATE_DIR = Path.home() / ".vessell" / "global_collection"
DEFAULT_CONFIG = Path("config") / "global_sources.json"


def _acquire_lock(state_dir: Path) -> BinaryIO:
    """Take an exclusive non-blocking lock so collection runs never overlap."""
    state_dir.mkdir(parents=True, exist_ok=True)
    lock_path = state_dir / ".collection.lock"
    handle: BinaryIO = lock_path.open("wb")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        handle.close()
        raise RuntimeError(
            f"Another collection run already holds {lock_path}; refusing to overlap."
        ) from exc
    return handle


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
    sub.add_parser("audit", help="Verify record hashes, journal chain, and print roots.")
    backup_cmd = sub.add_parser("backup", help="VACUUM INTO backup plus ROOTS.log entry.")
    backup_cmd.add_argument("--dest", default=None, help="Backup file path (default: timestamped).")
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
        lock: BinaryIO | None = None
        if command in {"collect", "backfill", "run-service"}:
            try:
                lock = _acquire_lock(state_dir)
            except RuntimeError as exc:
                print(exc)
                return 3
        try:
            if command == "init":
                print(f"Initialized evidence store at {db_path}")
                return 0
            if command == "collect":
                summary = collect(
                    catalog, store, SafeTransport(), max_requests=int(args.max_requests)
                )
                print(json.dumps(summary.as_dict(), indent=2))
                return 0 if not summary.failures else 1
            if command == "backfill":
                summary = backfill(
                    catalog, store, SafeTransport(), max_requests=int(args.max_requests)
                )
                print(json.dumps(summary.as_dict(), indent=2))
                return 0 if not summary.failures else 1
            if command == "report":
                _write_reports(store, reports_dir, None, catalog)
                return 0
            if command == "audit":
                audit = store.audit()
                print(f"{audit.checked} records checked; {len(audit.mismatches)} mismatches.")
                print(
                    f"journal: {audit.journal_checked} chained entries verified;"
                    f" {len(audit.journal_mismatches)} chain mismatches;"
                    f" {audit.journal_legacy} legacy unchained."
                )
                print(f"records_root={audit.records_root}")
                print(f"journal_root={audit.journal_root}")
                if audit.mismatches:
                    print(f"Mismatched record ids: {audit.mismatches}")
                if audit.journal_mismatches:
                    print(f"Broken journal chain at ids: {audit.journal_mismatches}")
                return 0 if not audit.mismatches and not audit.journal_mismatches else 1
            if command == "backup":
                stamp = datetime.now(tz=UTC).strftime("%Y%m%d%H%M%S")
                dest = (
                    Path(args.dest)
                    if args.dest
                    else state_dir / "backups" / f"evidence-{stamp}.sqlite"
                )
                try:
                    path = store.backup(dest)
                except (OSError, sqlite3.Error) as exc:
                    print(f"Backup failed: {exc}")
                    return 2
                audit = store.audit()
                roots_path = state_dir / "ROOTS.log"
                with roots_path.open("a", encoding="utf-8") as handle:
                    handle.write(
                        f"{datetime.now(tz=UTC).isoformat()}"
                        f" records_root={audit.records_root}"
                        f" journal_root={audit.journal_root} backup={path.name}\n"
                    )
                os.chmod(roots_path, 0o600)
                print(path)
                print(f"Roots appended to {roots_path}")
                return 0
            if command == "review":
                try:
                    store.add_review(
                        int(args.record_id),
                        str(args.reviewer),
                        str(args.decision),
                        str(args.reason),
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
        finally:
            if lock is not None:
                lock.close()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
