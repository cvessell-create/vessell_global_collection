# Copyright 2026 Christopher R. Vessell. Licensed under the Apache License, Version 2.0. See LICENSE.
"""Local SQLite storage for approved sources, fetched material, and decisions."""

from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import sqlite3
import uuid
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

DEFAULT_DATABASE = Path.home() / ".vessell" / "creator.sqlite3"
MAX_DOCUMENTS_PER_QUERY = 20
MAX_DECISIONS_PER_QUERY = 50
SOURCE_TIERS = ("OFFICIAL", "UPSTREAM", "ACADEMIC", "GENERAL")
REVIEW_STATES = ("CORROBORATION_RECORDED", "OWNER_REVIEW_RECORDED")
_SEARCH_WORD = re.compile(r"[^\W_]+", re.UNICODE)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def normalize_domain(value: str) -> str:
    if not value.strip() or len(value) > 253:
        raise ValueError("Source domain must be a non-empty hostname of at most 253 characters.")
    candidate = value.strip().rstrip(".")
    if any(char in candidate for char in "/:@?#[]*"):
        raise ValueError("Register a hostname only; schemes, ports, paths, and wildcards are not allowed.")
    try:
        address = ipaddress.ip_address(candidate)
    except ValueError:
        try:
            domain = candidate.encode("idna").decode("ascii").lower()
        except UnicodeError as error:
            raise ValueError("Source domain is not a valid IDNA hostname.") from error
        labels = domain.split(".")
        if any(
            not label
            or len(label) > 63
            or not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", label)
            for label in labels
        ):
            raise ValueError("Source domain is not a valid hostname.")
        return domain
    if not address.is_global:
        raise ValueError("A source registry cannot contain a non-public IP address.")
    return address.compressed


def connect_database(database: str | Path = DEFAULT_DATABASE) -> sqlite3.Connection:
    path = Path(database).expanduser()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    existed = path.exists()
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS source_hosts (
                domain TEXT PRIMARY KEY
            );
            CREATE TABLE IF NOT EXISTS source_registry (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                domain TEXT NOT NULL REFERENCES source_hosts(domain),
                source_tier TEXT NOT NULL CHECK(
                    source_tier IN ('OFFICIAL', 'UPSTREAM', 'ACADEMIC', 'GENERAL')
                ),
                purpose TEXT NOT NULL CHECK(length(trim(purpose)) > 0),
                approved_by TEXT NOT NULL CHECK(length(trim(approved_by)) > 0),
                terms_reviewed_at TEXT NOT NULL,
                max_bytes INTEGER NOT NULL CHECK(max_bytes BETWEEN 1 AND 1000000),
                minimum_delay_seconds REAL NOT NULL
                    CHECK(minimum_delay_seconds BETWEEN 0 AND 60),
                robots_required INTEGER NOT NULL DEFAULT 1 CHECK(robots_required = 1),
                is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0, 1)),
                created_at TEXT NOT NULL
            );
            CREATE UNIQUE INDEX IF NOT EXISTS one_active_source_per_domain
                ON source_registry(domain) WHERE is_active = 1;
            CREATE TABLE IF NOT EXISTS host_schedule (
                domain TEXT PRIMARY KEY,
                next_request_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS research_documents (
                id TEXT PRIMARY KEY,
                source_domain TEXT NOT NULL,
                requested_url TEXT NOT NULL,
                final_url TEXT NOT NULL,
                fetched_at TEXT NOT NULL,
                http_status INTEGER NOT NULL,
                content_type TEXT NOT NULL,
                title TEXT NOT NULL,
                content_sha256 TEXT NOT NULL,
                raw_content BLOB NOT NULL,
                extracted_text TEXT NOT NULL,
                source_tier TEXT NOT NULL,
                verification_status TEXT NOT NULL DEFAULT 'UNVERIFIED'
                    CHECK(verification_status = 'UNVERIFIED'),
                FOREIGN KEY(source_domain) REFERENCES source_hosts(domain)
            );
            CREATE TABLE IF NOT EXISTS research_document_pages (
                document_id TEXT NOT NULL REFERENCES research_documents(id),
                locator TEXT NOT NULL,
                page_number INTEGER,
                text TEXT NOT NULL,
                text_sha256 TEXT NOT NULL,
                ocr_required INTEGER NOT NULL CHECK(ocr_required IN (0, 1)),
                PRIMARY KEY(document_id, locator)
            );
            CREATE VIRTUAL TABLE IF NOT EXISTS research_fts USING fts5(
                document_id UNINDEXED,
                title,
                extracted_text
            );
            CREATE TABLE IF NOT EXISTS research_reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id TEXT NOT NULL REFERENCES research_documents(id),
                review_state TEXT NOT NULL CHECK(
                    review_state IN ('CORROBORATION_RECORDED', 'OWNER_REVIEW_RECORDED')
                ),
                reviewer TEXT NOT NULL CHECK(length(trim(reviewer)) > 0),
                note TEXT NOT NULL CHECK(length(trim(note)) > 0),
                evidence_json TEXT NOT NULL,
                occurred_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS engineering_decisions (
                id TEXT PRIMARY KEY,
                project TEXT NOT NULL CHECK(length(trim(project)) > 0),
                topic TEXT NOT NULL CHECK(length(trim(topic)) > 0),
                decision TEXT NOT NULL CHECK(length(trim(decision)) > 0),
                evidence_json TEXT NOT NULL,
                commit_ref TEXT,
                test_result_json TEXT,
                status TEXT NOT NULL CHECK(
                    status IN ('PENDING', 'APPROVED', 'REJECTED', 'SUPERSEDED')
                ),
                supersedes_id TEXT REFERENCES engineering_decisions(id),
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS engineering_decision_reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                decision_id TEXT NOT NULL REFERENCES engineering_decisions(id),
                status TEXT NOT NULL,
                reviewer TEXT NOT NULL,
                note TEXT NOT NULL,
                occurred_at TEXT NOT NULL
            );
            CREATE VIRTUAL TABLE IF NOT EXISTS engineering_decisions_fts USING fts5(
                decision_id UNINDEXED,
                project UNINDEXED,
                topic,
                decision,
                evidence_text UNINDEXED
            );
            """
        )
        if not existed:
            path.chmod(0o600)
        return connection
    except sqlite3.Error:
        connection.close()
        raise


@contextmanager
def database_connection(
    database: str | Path = DEFAULT_DATABASE,
) -> Generator[sqlite3.Connection]:
    connection = connect_database(database)
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def register_source(
    database: str | Path,
    *,
    domain: str,
    source_tier: str,
    purpose: str,
    approved_by: str,
    terms_reviewed_at: str,
    max_bytes: int = 1_000_000,
    minimum_delay_seconds: float = 2.0,
) -> dict[str, Any]:
    domain = normalize_domain(domain)
    if source_tier not in SOURCE_TIERS:
        raise ValueError(f"source_tier must be one of: {', '.join(SOURCE_TIERS)}.")
    for label, value in (("purpose", purpose), ("approved_by", approved_by)):
        if not value.strip():
            raise ValueError(f"{label} must be a non-empty string.")
    if not terms_reviewed_at.strip():
        raise ValueError("terms_reviewed_at must record the operator's terms review.")
    try:
        terms_review_time = datetime.fromisoformat(terms_reviewed_at)
    except ValueError as error:
        raise ValueError("terms_reviewed_at must be an ISO-8601 timestamp.") from error
    if terms_review_time.tzinfo is None:
        raise ValueError("terms_reviewed_at must include a timezone.")
    if type(max_bytes) is bool or not 1 <= max_bytes <= 1_000_000:
        raise ValueError("max_bytes must be between 1 and 1000000.")
    if (
        type(minimum_delay_seconds) is bool
        or not 0 <= minimum_delay_seconds <= 60
    ):
        raise ValueError("minimum_delay_seconds must be between 0 and 60.")
    now = _now()
    with database_connection(database) as connection:
        connection.execute("INSERT OR IGNORE INTO source_hosts(domain) VALUES (?)", (domain,))
        connection.execute("UPDATE source_registry SET is_active = 0 WHERE domain = ?", (domain,))
        cursor = connection.execute(
            """INSERT INTO source_registry
               (domain, source_tier, purpose, approved_by, terms_reviewed_at, max_bytes,
                minimum_delay_seconds, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                domain, source_tier, purpose.strip(), approved_by.strip(),
                terms_reviewed_at, max_bytes, float(minimum_delay_seconds), now,
            ),
        )
        result = dict(connection.execute(
            "SELECT * FROM source_registry WHERE id = ?", (cursor.lastrowid,)
        ).fetchone())
    return result


def list_sources(database: str | Path, *, active_only: bool = True) -> list[dict[str, Any]]:
    query = "SELECT * FROM source_registry"
    if active_only:
        query += " WHERE is_active = 1"
    query += " ORDER BY domain, id"
    with database_connection(database) as connection:
        return [dict(row) for row in connection.execute(query)]


def get_source_policy(database: str | Path, domain: str) -> dict[str, Any]:
    canonical = normalize_domain(domain)
    with database_connection(database) as connection:
        row = connection.execute(
            "SELECT * FROM source_registry WHERE domain = ? AND is_active = 1",
            (canonical,),
        ).fetchone()
    if row is None:
        raise ValueError(f"Source is not approved in the local registry: {canonical}")
    return dict(row)


def reserve_host_request(
    database: str | Path,
    domain: str,
    delay_seconds: float,
) -> float:
    """Reserve a serialized request slot and return seconds until it is available."""
    import time

    canonical = normalize_domain(domain)
    now = time.time()
    with database_connection(database) as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT next_request_at FROM host_schedule WHERE domain = ?", (canonical,)
        ).fetchone()
        scheduled = max(now, float(row["next_request_at"]) if row else now)
        connection.execute(
            """INSERT INTO host_schedule(domain, next_request_at) VALUES (?, ?)
               ON CONFLICT(domain) DO UPDATE SET next_request_at = excluded.next_request_at""",
            (canonical, scheduled + delay_seconds),
        )
    return max(0.0, scheduled - now)


def store_document(
    database: str | Path,
    *,
    source_domain: str,
    requested_url: str,
    final_url: str,
    http_status: int,
    content_type: str,
    content_sha256: str,
    raw_content: bytes,
    extracted_text: str,
    source_tier: str,
    title: str,
    fetched_at: str | None = None,
    pages: Sequence[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    identifier = str(uuid.uuid4())
    document_fetched_at = fetched_at or _now()
    with database_connection(database) as connection:
        connection.execute(
            """INSERT INTO research_documents
               (id, source_domain, requested_url, final_url, fetched_at, http_status,
                content_type, title, content_sha256, raw_content, extracted_text, source_tier)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                identifier, source_domain, requested_url, final_url, document_fetched_at,
                http_status, content_type, title, content_sha256, raw_content, extracted_text,
                source_tier,
            ),
        )
        if pages:
            connection.executemany(
                """INSERT INTO research_document_pages
                   (document_id, locator, page_number, text, text_sha256, ocr_required)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                [
                    (
                        identifier,
                        str(page["locator"]),
                        page.get("page_number"),
                        str(page["text"]),
                        hashlib.sha256(str(page["text"]).encode("utf-8")).hexdigest(),
                        int(bool(page.get("ocr_required", False))),
                    )
                    for page in pages
                ],
            )
        connection.execute(
            """INSERT INTO research_fts(document_id, title, extracted_text)
               VALUES (?, ?, ?)""",
            (identifier, title, extracted_text),
        )
    return get_document(database, identifier)


def _latest_review(connection: sqlite3.Connection, identifier: str) -> dict[str, Any] | None:
    row = connection.execute(
        """SELECT review_state, reviewer, note, evidence_json, occurred_at
           FROM research_reviews WHERE document_id = ?
           ORDER BY id DESC LIMIT 1""",
        (identifier,),
    ).fetchone()
    if row is None:
        return None
    return {
        "state": row["review_state"],
        "reviewer": row["reviewer"],
        "note": row["note"],
        "evidence": json.loads(row["evidence_json"]),
        "occurred_at": row["occurred_at"],
    }


def _document_dict(
    connection: sqlite3.Connection, row: sqlite3.Row, *, include_content: bool
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "id": row["id"],
        "source_domain": row["source_domain"],
        "requested_url": row["requested_url"],
        "final_url": row["final_url"],
        "fetched_at": row["fetched_at"],
        "http_status": row["http_status"],
        "content_type": row["content_type"],
        "title": row["title"],
        "content_sha256": row["content_sha256"],
        "source_tier": row["source_tier"],
        "source": row["final_url"],
        "observed_at": row["fetched_at"],
        "status": "UNVERIFIED",
        "verification_status": "UNVERIFIED",
        "review": _latest_review(connection, row["id"]),
    }
    if include_content:
        result["raw_content"] = bytes(row["raw_content"])
        result["extracted_text"] = row["extracted_text"]
    return result


def get_document(
    database: str | Path, identifier: str, *, include_content: bool = True
) -> dict[str, Any]:
    with database_connection(database) as connection:
        row = connection.execute(
            "SELECT * FROM research_documents WHERE id = ?", (identifier,)
        ).fetchone()
        if row is None:
            raise ValueError(f"Research document not found: {identifier}")
        return _document_dict(connection, row, include_content=include_content)


def list_research_documents(
    database: str | Path,
    *,
    limit: int = 20,
) -> list[dict[str, Any]]:
    if type(limit) is bool or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100.")
    with database_connection(database) as connection:
        rows = connection.execute(
            """SELECT * FROM research_documents
               ORDER BY fetched_at DESC, id DESC
               LIMIT ?""",
            (limit,),
        ).fetchall()
        return [_document_dict(connection, row, include_content=False) for row in rows]


def review_document(
    database: str | Path,
    identifier: str,
    *,
    review_state: str,
    reviewer: str,
    note: str,
    evidence: list[str],
    confirm_owner_review: bool = False,
) -> None:
    if review_state not in REVIEW_STATES:
        raise ValueError(f"review_state must be one of: {', '.join(REVIEW_STATES)}.")
    if not reviewer.strip() or not note.strip():
        raise ValueError("A reviewer label and review note are required.")
    if not evidence or any(not item.strip() for item in evidence):
        raise ValueError("Review requires at least one evidence reference.")
    if review_state == "CORROBORATION_RECORDED" and len(set(evidence)) < 2:
        raise ValueError("Corroboration review requires at least two distinct evidence references.")
    if review_state == "OWNER_REVIEW_RECORDED" and not confirm_owner_review:
        raise ValueError("Owner review requires the explicit --confirm-owner-review option.")
    with database_connection(database) as connection:
        if connection.execute(
            "SELECT 1 FROM research_documents WHERE id = ?", (identifier,)
        ).fetchone() is None:
            raise ValueError(f"Research document not found: {identifier}")
        connection.execute(
            """INSERT INTO research_reviews
               (document_id, review_state, reviewer, note, evidence_json, occurred_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                identifier,
                review_state,
                reviewer.strip(),
                note.strip(),
                json.dumps(evidence),
                _now(),
            ),
        )


def _fts_query(query: str) -> str:
    terms = _SEARCH_WORD.findall(query)
    if not terms:
        raise ValueError("Search query must contain at least one searchable word.")
    return " OR ".join(f'"{term}"*' for term in terms[:32])


def search_documents(
    database: str | Path,
    query: str,
    *,
    limit: int = 10,
    max_excerpt_chars: int = 2_000,
) -> list[dict[str, Any]]:
    if type(limit) is bool or not 1 <= limit <= MAX_DOCUMENTS_PER_QUERY:
        raise ValueError(f"limit must be between 1 and {MAX_DOCUMENTS_PER_QUERY}.")
    if type(max_excerpt_chars) is bool or not 1 <= max_excerpt_chars <= 20_000:
        raise ValueError("max_excerpt_chars must be between 1 and 20000.")
    match_query = _fts_query(query)
    with database_connection(database) as connection:
        rows = connection.execute(
            """SELECT d.*, snippet(research_fts, 2, '', '', ' … ', 32) AS excerpt
               FROM research_fts
               JOIN research_documents AS d ON d.id = research_fts.document_id
               WHERE research_fts MATCH ?
               ORDER BY bm25(research_fts), d.fetched_at DESC
               LIMIT ?""",
            (match_query, limit),
        ).fetchall()
        results: list[dict[str, Any]] = []
        for row in rows:
            item = _document_dict(connection, row, include_content=False)
            item["excerpt"] = row["excerpt"][:max_excerpt_chars]
            item["content_chars"] = len(row["extracted_text"])
            results.append(item)
        return results


def remember_decision(
    database: str | Path,
    *,
    project: str,
    topic: str,
    decision: str,
    evidence: list[str],
    commit_ref: str | None = None,
    test_result: dict[str, Any] | None = None,
    supersedes_id: str | None = None,
) -> dict[str, str]:
    for label, value in (("project", project), ("topic", topic), ("decision", decision)):
        if not value.strip():
            raise ValueError(f"{label} must be a non-empty string.")
    if not evidence or any(not item.strip() for item in evidence):
        raise ValueError("At least one evidence reference is required.")
    if commit_ref is not None and not re.fullmatch(r"[0-9a-fA-F]{7,64}", commit_ref):
        raise ValueError("commit_ref must be a 7-64 character hexadecimal identifier.")
    test_json = None
    if test_result is not None:
        test_json = json.dumps(test_result, sort_keys=True, allow_nan=False)
        if len(test_json.encode("utf-8")) > 16_384:
            raise ValueError("test_result must not exceed 16384 UTF-8 bytes.")
    identifier = str(uuid.uuid4())
    now = _now()
    with database_connection(database) as connection:
        connection.execute("BEGIN IMMEDIATE")
        if supersedes_id is not None:
            prior = connection.execute(
                "SELECT project, status FROM engineering_decisions WHERE id = ?",
                (supersedes_id,),
            ).fetchone()
            if prior is None or prior["project"] != project:
                raise ValueError("supersedes_id must identify a decision in the same project.")
            if prior["status"] not in {"APPROVED", "PENDING"}:
                raise ValueError("Only a pending or approved decision can be superseded.")
            connection.execute(
                "UPDATE engineering_decisions SET status = 'SUPERSEDED' WHERE id = ?",
                (supersedes_id,),
            )
        evidence_json = json.dumps(evidence)
        connection.execute(
            """INSERT INTO engineering_decisions
               (id, project, topic, decision, evidence_json, commit_ref, test_result_json,
                status, supersedes_id, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'PENDING', ?, ?)""",
            (
                identifier, project.strip(), topic.strip(), decision.strip(), evidence_json,
                commit_ref, test_json, supersedes_id, now,
            ),
        )
        connection.execute(
            """INSERT INTO engineering_decisions_fts
               (decision_id, project, topic, decision, evidence_text)
               VALUES (?, ?, ?, ?, ?)""",
            (identifier, project.strip(), topic.strip(), decision.strip(), " ".join(evidence)),
        )
        connection.execute(
            """INSERT INTO engineering_decision_reviews
               (decision_id, status, reviewer, note, occurred_at)
               VALUES (?, 'PENDING', 'system', '', ?)""",
            (identifier, now),
        )
    return {"id": identifier, "status": "PENDING"}


def review_decision(
    database: str | Path,
    identifier: str,
    *,
    decision: str,
    reviewer: str,
    note: str,
) -> None:
    statuses = {"approve": "APPROVED", "reject": "REJECTED"}
    if decision not in statuses:
        raise ValueError("decision must be approve or reject.")
    if not reviewer.strip():
        raise ValueError("reviewer must not be empty.")
    with database_connection(database) as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT status FROM engineering_decisions WHERE id = ?", (identifier,)
        ).fetchone()
        if row is None:
            raise ValueError(f"Engineering decision not found: {identifier}")
        if row["status"] != "PENDING":
            raise ValueError(f"Cannot review a decision with status {row['status']}.")
        status = statuses[decision]
        connection.execute(
            "UPDATE engineering_decisions SET status = ? WHERE id = ?",
            (status, identifier),
        )
        connection.execute(
            """INSERT INTO engineering_decision_reviews
               (decision_id, status, reviewer, note, occurred_at)
               VALUES (?, ?, ?, ?, ?)""",
            (identifier, status, reviewer.strip(), note.strip(), _now()),
        )


def list_decisions(
    database: str | Path,
    project: str,
    *,
    status: str | None = None,
) -> list[dict[str, Any]]:
    allowed_statuses = {"PENDING", "APPROVED", "REJECTED", "SUPERSEDED"}
    if status is not None and status not in allowed_statuses:
        raise ValueError(f"status must be one of: {', '.join(sorted(allowed_statuses))}.")
    query = "SELECT * FROM engineering_decisions WHERE project = ?"
    parameters: tuple[str, ...] = (project,)
    if status is not None:
        query += " AND status = ?"
        parameters = (project, status)
    query += " ORDER BY created_at, id"
    with database_connection(database) as connection:
        rows = connection.execute(query, parameters).fetchall()
        results: list[dict[str, Any]] = []
        for row in rows:
            reviews = connection.execute(
                """SELECT status, reviewer, note, occurred_at
                   FROM engineering_decision_reviews
                   WHERE decision_id = ? ORDER BY id""",
                (row["id"],),
            ).fetchall()
            results.append({
                "id": row["id"],
                "project": row["project"],
                "topic": row["topic"],
                "decision": row["decision"],
                "evidence": json.loads(row["evidence_json"]),
                "commit_ref": row["commit_ref"],
                "test_result": (
                    json.loads(row["test_result_json"])
                    if row["test_result_json"] is not None else None
                ),
                "status": row["status"],
                "supersedes_id": row["supersedes_id"],
                "created_at": row["created_at"],
                "review_history": [dict(review) for review in reviews],
            })
        return results


def search_decisions(
    database: str | Path,
    query: str,
    project: str,
    *,
    limit: int = 5,
) -> list[dict[str, Any]]:
    if type(limit) is bool or not 1 <= limit <= MAX_DECISIONS_PER_QUERY:
        raise ValueError(f"limit must be between 1 and {MAX_DECISIONS_PER_QUERY}.")
    match_query = _fts_query(query)
    with database_connection(database) as connection:
        rows = connection.execute(
            """SELECT d.*, bm25(engineering_decisions_fts) AS rank
               FROM engineering_decisions_fts
               JOIN engineering_decisions AS d
                 ON d.id = engineering_decisions_fts.decision_id
               WHERE engineering_decisions_fts MATCH ? AND d.project = ?
                 AND d.status = 'APPROVED'
               ORDER BY rank, d.created_at DESC
               LIMIT ?""",
            (match_query, project, limit),
        ).fetchall()
        results: list[dict[str, Any]] = [
            {
                "id": row["id"],
                "project": row["project"],
                "topic": row["topic"],
                "decision": row["decision"],
                "evidence": json.loads(row["evidence_json"]),
                "commit_ref": row["commit_ref"],
                "test_result": (
                    json.loads(row["test_result_json"])
                    if row["test_result_json"] is not None else None
                ),
                "status": row["status"],
                "supersedes_id": row["supersedes_id"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]
        return results
