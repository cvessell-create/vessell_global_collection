"""Incremental SQLite evidence store: records, journal, reviews, cursors."""

from __future__ import annotations

import getpass
import hashlib
import json
import os
import socket
import sqlite3
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import Self

from vessell.global_collection.parsers import Record

REVIEW_DECISIONS: tuple[str, ...] = ("corroborated", "insufficient", "rejected")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS records (
    id INTEGER PRIMARY KEY,
    source_id TEXT NOT NULL,
    theater TEXT NOT NULL,
    record_url TEXT NOT NULL,
    title TEXT NOT NULL,
    published_utc TEXT NOT NULL,
    language TEXT NOT NULL,
    origin TEXT NOT NULL,
    first_seen_utc TEXT NOT NULL,
    last_seen_utc TEXT NOT NULL,
    response_sha256 TEXT NOT NULL,
    row_sha256 TEXT NOT NULL,
    UNIQUE (source_id, record_url)
);
CREATE TABLE IF NOT EXISTS fetch_journal (
    id INTEGER PRIMARY KEY,
    source_id TEXT NOT NULL,
    url TEXT NOT NULL,
    fetched_utc TEXT NOT NULL,
    status TEXT NOT NULL,
    http_status INTEGER,
    response_sha256 TEXT,
    body_bytes INTEGER,
    error TEXT,
    chain_sha256 TEXT
);
CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY,
    record_id INTEGER NOT NULL REFERENCES records (id),
    reviewer TEXT NOT NULL,
    decision TEXT NOT NULL,
    reason TEXT NOT NULL,
    reviewed_utc TEXT NOT NULL,
    record_sha256 TEXT NOT NULL,
    os_user TEXT,
    os_host TEXT
);
CREATE TABLE IF NOT EXISTS cursors (
    name TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS fetch_journal_no_update BEFORE UPDATE ON fetch_journal
BEGIN SELECT RAISE(ABORT, 'fetch_journal is append-only'); END;
CREATE TRIGGER IF NOT EXISTS fetch_journal_no_delete BEFORE DELETE ON fetch_journal
BEGIN SELECT RAISE(ABORT, 'fetch_journal is append-only'); END;
CREATE TRIGGER IF NOT EXISTS reviews_no_update BEFORE UPDATE ON reviews
BEGIN SELECT RAISE(ABORT, 'reviews are append-only'); END;
CREATE TRIGGER IF NOT EXISTS reviews_no_delete BEFORE DELETE ON reviews
BEGIN SELECT RAISE(ABORT, 'reviews are append-only'); END;
"""


def utc_now() -> str:
    return datetime.now(tz=UTC).isoformat()


def row_hash(record: Record) -> str:
    """Canonical SHA-256 over the stored metadata fields of one record."""
    payload = json.dumps(
        {
            "source_id": record.source_id,
            "theater": record.theater,
            "record_url": record.record_url,
            "title": record.title,
            "published_utc": record.published_utc,
            "language": record.language,
            "origin": record.origin,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class StoredRecord:
    """A persisted record row with its review state."""

    record_id: int
    source_id: str
    theater: str
    record_url: str
    title: str
    published_utc: str
    language: str
    origin: str
    row_sha256: str
    review_decision: str | None
    review_valid: bool


def _journal_chain_hash(
    prev: str,
    source_id: str,
    url: str,
    fetched_utc: str,
    status: str,
    http_status: int | None,
    response_sha256: str | None,
    body_bytes: int | None,
    error: str | None,
) -> str:
    """Hash chaining each journal entry to its predecessor (tamper evidence)."""
    payload = json.dumps(
        [
            prev,
            source_id,
            url,
            fetched_utc,
            status,
            http_status,
            response_sha256,
            body_bytes,
            error,
        ],
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class AuditResult:
    checked: int
    mismatches: list[int]
    journal_checked: int = 0
    journal_mismatches: list[int] = field(default_factory=list)
    journal_legacy: int = 0
    records_root: str = ""
    journal_root: str = "genesis"


class EvidenceStore:
    """Idempotent, append-journaled metadata storage with review binding."""

    def __init__(self, path: str | Path) -> None:
        db_path = Path(path)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(db_path.parent, 0o700)
        self._conn = sqlite3.connect(str(db_path))
        self._conn.executescript(_SCHEMA)
        self._migrate()
        self._conn.commit()
        os.chmod(db_path, 0o600)

    def _migrate(self) -> None:
        """Add columns introduced after initial release to pre-existing databases."""
        for statement in (
            "ALTER TABLE fetch_journal ADD COLUMN chain_sha256 TEXT",
            "ALTER TABLE reviews ADD COLUMN os_user TEXT",
            "ALTER TABLE reviews ADD COLUMN os_host TEXT",
        ):
            try:
                self._conn.execute(statement)
            except sqlite3.OperationalError:
                pass  # Column already present.

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    # -- journal ---------------------------------------------------------
    def journal(
        self,
        source_id: str,
        url: str,
        status: str,
        *,
        http_status: int | None = None,
        response_sha256: str | None = None,
        body_bytes: int | None = None,
        error: str | None = None,
    ) -> None:
        """Append one fetch attempt; the journal is trigger-enforced append-only."""
        fetched = utc_now()
        prev_row = self._conn.execute(
            "SELECT chain_sha256 FROM fetch_journal ORDER BY id DESC LIMIT 1"
        ).fetchone()
        prev = str(prev_row[0]) if prev_row is not None and prev_row[0] is not None else "genesis"
        chain = _journal_chain_hash(
            prev, source_id, url, fetched, status, http_status, response_sha256, body_bytes, error
        )
        self._conn.execute(
            "INSERT INTO fetch_journal (source_id, url, fetched_utc, status, http_status,"
            " response_sha256, body_bytes, error, chain_sha256)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                source_id,
                url,
                fetched,
                status,
                http_status,
                response_sha256,
                body_bytes,
                error,
                chain,
            ),
        )
        self._conn.commit()

    # -- records ---------------------------------------------------------
    def upsert_records(self, records: list[Record], response_sha256: str) -> tuple[int, int]:
        """Insert new records and refresh changed ones. Returns (new, updated)."""
        new = 0
        updated = 0
        now = utc_now()
        for record in records:
            digest = row_hash(record)
            row = self._conn.execute(
                "SELECT id, row_sha256 FROM records WHERE source_id = ? AND record_url = ?",
                (record.source_id, record.record_url),
            ).fetchone()
            if row is None:
                self._conn.execute(
                    "INSERT INTO records (source_id, theater, record_url, title, published_utc,"
                    " language, origin, first_seen_utc, last_seen_utc, response_sha256,"
                    " row_sha256) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        record.source_id,
                        record.theater,
                        record.record_url,
                        record.title,
                        record.published_utc,
                        record.language,
                        record.origin,
                        now,
                        now,
                        response_sha256,
                        digest,
                    ),
                )
                new += 1
            elif str(row[1]) != digest:
                # Changed source row: prior reviews bound to the old SHA become invalid.
                self._conn.execute(
                    "UPDATE records SET theater = ?, title = ?, published_utc = ?, language = ?,"
                    " origin = ?, last_seen_utc = ?, response_sha256 = ?, row_sha256 = ?"
                    " WHERE id = ?",
                    (
                        record.theater,
                        record.title,
                        record.published_utc,
                        record.language,
                        record.origin,
                        now,
                        response_sha256,
                        digest,
                        int(row[0]),
                    ),
                )
                updated += 1
            else:
                self._conn.execute(
                    "UPDATE records SET last_seen_utc = ? WHERE id = ?", (now, int(row[0]))
                )
        self._conn.commit()
        return new, updated

    _SELECT_RECORDS = (
        "SELECT r.id, r.source_id, r.theater, r.record_url, r.title, r.published_utc,"
        " r.language, r.origin, r.row_sha256, v.decision, v.record_sha256 FROM records r"
        " LEFT JOIN (SELECT record_id, decision, record_sha256, MAX(id) FROM reviews"
        " GROUP BY record_id) v ON v.record_id = r.id"
    )
    _ORDER_RECORDS = " ORDER BY r.published_utc DESC, r.id DESC"

    def _record_rows(self, theater: str | None = None) -> list[StoredRecord]:
        # Two static statements with bound parameters; no string-built predicates.
        if theater is None:
            rows = self._conn.execute(self._SELECT_RECORDS + self._ORDER_RECORDS).fetchall()
        else:
            rows = self._conn.execute(
                self._SELECT_RECORDS + " WHERE r.theater = ?" + self._ORDER_RECORDS,
                (theater,),
            ).fetchall()
        result: list[StoredRecord] = []
        for row in rows:
            decision = str(row[9]) if row[9] is not None else None
            result.append(
                StoredRecord(
                    record_id=int(row[0]),
                    source_id=str(row[1]),
                    theater=str(row[2]),
                    record_url=str(row[3]),
                    title=str(row[4]),
                    published_utc=str(row[5]),
                    language=str(row[6]),
                    origin=str(row[7]),
                    row_sha256=str(row[8]),
                    review_decision=decision,
                    review_valid=decision is not None and str(row[10]) == str(row[8]),
                )
            )
        return result

    def all_records(self) -> list[StoredRecord]:
        return self._record_rows()

    def theater_records(self, theater: str) -> list[StoredRecord]:
        return self._record_rows(theater)

    def theater_counts(self) -> dict[str, int]:
        rows = self._conn.execute(
            "SELECT theater, COUNT(*) FROM records GROUP BY theater"
        ).fetchall()
        return {str(row[0]): int(row[1]) for row in rows}

    def corroborated_leads(self, theater: str, limit: int = 10) -> list[StoredRecord]:
        """Records whose latest review is 'corroborated' and still SHA-valid."""
        leads = [
            record
            for record in self.theater_records(theater)
            if record.review_decision == "corroborated" and record.review_valid
        ]
        return leads[:limit]

    # -- reviews ---------------------------------------------------------
    def add_review(self, record_id: int, reviewer: str, decision: str, reason: str) -> None:
        """Record a named human review bound to the record's exact current SHA."""
        if not reviewer.strip():
            raise ValueError("A named human reviewer is required.")
        if decision not in REVIEW_DECISIONS:
            raise ValueError(f"Decision must be one of {REVIEW_DECISIONS}.")
        if not reason.strip():
            raise ValueError("A review reason is required.")
        row = self._conn.execute(
            "SELECT row_sha256 FROM records WHERE id = ?", (record_id,)
        ).fetchone()
        if row is None:
            raise ValueError(f"No record with id {record_id}.")
        try:
            os_user = getpass.getuser()
        except OSError:
            os_user = ""
        self._conn.execute(
            "INSERT INTO reviews (record_id, reviewer, decision, reason, reviewed_utc,"
            " record_sha256, os_user, os_host) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                record_id,
                reviewer,
                decision,
                reason,
                utc_now(),
                str(row[0]),
                os_user,
                socket.gethostname(),
            ),
        )
        self._conn.commit()

    # -- cursors ---------------------------------------------------------
    def get_cursor(self, name: str) -> str | None:
        row = self._conn.execute("SELECT value FROM cursors WHERE name = ?", (name,)).fetchone()
        return str(row[0]) if row is not None else None

    def set_cursor(self, name: str, value: str) -> None:
        self._conn.execute(
            "INSERT INTO cursors (name, value) VALUES (?, ?)"
            " ON CONFLICT (name) DO UPDATE SET value = excluded.value",
            (name, value),
        )
        self._conn.commit()

    # -- audit -----------------------------------------------------------
    def audit(self) -> AuditResult:
        """Verify record hashes, the journal hash chain, and compute ledger roots.

        Per-row hashes catch accidental corruption; an informed tamperer who
        recomputes a row hash is caught by comparing the records root against a
        previously exported root (see the ``backup`` command's ROOTS.log).
        """
        mismatches: list[int] = []
        row_hashes: list[str] = []
        rows = self._conn.execute(
            "SELECT id, source_id, theater, record_url, title, published_utc, language, origin,"
            " row_sha256 FROM records"
        ).fetchall()
        for row in rows:
            record = Record(
                source_id=str(row[1]),
                theater=str(row[2]),
                record_url=str(row[3]),
                title=str(row[4]),
                published_utc=str(row[5]),
                language=str(row[6]),
                origin=str(row[7]),
            )
            row_hashes.append(str(row[8]))
            if row_hash(record) != str(row[8]):
                mismatches.append(int(row[0]))
        records_root = hashlib.sha256("\n".join(sorted(row_hashes)).encode()).hexdigest()

        journal_mismatches: list[int] = []
        journal_checked = 0
        journal_legacy = 0
        prev = "genesis"
        journal_root = "genesis"
        journal_rows = self._conn.execute(
            "SELECT id, source_id, url, fetched_utc, status, http_status, response_sha256,"
            " body_bytes, error, chain_sha256 FROM fetch_journal ORDER BY id"
        ).fetchall()
        for jrow in journal_rows:
            chain = jrow[9]
            if chain is None:
                # Pre-chain legacy entry; the chain restarts after it (matches writer).
                journal_legacy += 1
                prev = "genesis"
                continue
            expected = _journal_chain_hash(
                prev,
                str(jrow[1]),
                str(jrow[2]),
                str(jrow[3]),
                str(jrow[4]),
                int(jrow[5]) if jrow[5] is not None else None,
                str(jrow[6]) if jrow[6] is not None else None,
                int(jrow[7]) if jrow[7] is not None else None,
                str(jrow[8]) if jrow[8] is not None else None,
            )
            journal_checked += 1
            if expected != str(chain):
                journal_mismatches.append(int(jrow[0]))
            prev = str(chain)
            journal_root = str(chain)
        return AuditResult(
            checked=len(rows),
            mismatches=mismatches,
            journal_checked=journal_checked,
            journal_mismatches=journal_mismatches,
            journal_legacy=journal_legacy,
            records_root=records_root,
            journal_root=journal_root,
        )

    def backup(self, dest: str | Path) -> Path:
        """Write a consistent copy of the database via ``VACUUM INTO``."""
        dest_path = Path(dest)
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(dest_path.parent, 0o700)
        self._conn.execute("VACUUM INTO ?", (str(dest_path),))
        os.chmod(dest_path, 0o600)
        return dest_path

    def journal_failures(self, limit: int = 20) -> list[tuple[str, str, str]]:
        rows = self._conn.execute(
            "SELECT source_id, url, COALESCE(error, status) FROM fetch_journal"
            " WHERE status != 'ok' ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [(str(r[0]), str(r[1]), str(r[2])) for r in rows]
