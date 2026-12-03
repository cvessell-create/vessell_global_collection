"""Deterministic offline tests for vessell.global_collection."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from vessell.global_collection.engine import backfill, collect
from vessell.global_collection.handoff import HandoffError, write_handoff_task
from vessell.global_collection.parsers import Record, parse_feed, parse_gdelt, parse_usgs
from vessell.global_collection.reports import write_ledger_csv, write_run_summary, write_sitrep
from vessell.global_collection.sources import CatalogError, SourceConfig, load_catalog
from vessell.global_collection.store import EvidenceStore
from vessell.global_collection.transport import (
    FetchResult,
    RateLimitError,
    SafeTransport,
    TransportError,
)
from vessell.research.cli import load_task

REPO_CATALOG = Path(__file__).resolve().parents[1] / "config" / "global_sources.json"

GDELT_SOURCE = SourceConfig(
    source_id="gdelt_africa",
    kind="gdelt_doc",
    theater="africa",
    enabled=True,
    base_url="https://api.gdeltproject.org/api/v2/doc/doc",
    query="Sahel",
)

GDELT_BODY = json.dumps(
    {
        "articles": [
            {
                "url": "https://example.org/a1",
                "title": "Reported convoy movement",
                "seendate": "20261201T120000Z",
                "domain": "example.org",
                "language": "English",
            },
            {
                "url": "https://example.org/a2",
                "title": "Aid corridor statement",
                "seendate": "20261201T130000Z",
                "domain": "example.org",
                "language": "French",
            },
        ]
    }
).encode()


class StubTransport:
    """Offline fetcher returning queued bodies per URL-substring match."""

    def __init__(
        self, body: bytes = GDELT_BODY, fail: bool = False, limit_429: bool = False
    ) -> None:
        self.body = body
        self.fail = fail
        self.limit_429 = limit_429
        self.urls: list[str] = []
        self.robots_flags: list[bool] = []

    def fetch(self, url: str, *, respect_robots: bool = True) -> FetchResult:
        self.urls.append(url)
        self.robots_flags.append(respect_robots)
        if self.limit_429:
            raise RateLimitError(url, "api.gdeltproject.org", "60")
        if self.fail:
            raise TransportError("stub transport failure")
        return FetchResult(
            url=url, status=200, body=self.body, sha256=hashlib.sha256(self.body).hexdigest()
        )


@pytest.fixture
def store(tmp_path: Path) -> EvidenceStore:
    with EvidenceStore(tmp_path / "evidence.sqlite") as evidence:
        yield evidence


def test_repo_catalog_loads_with_expected_enablement() -> None:
    catalog = load_catalog(REPO_CATALOG)
    enabled = {s.source_id for s in catalog if s.enabled}
    assert len([s for s in catalog if s.kind == "gdelt_doc" and s.enabled]) == 7
    # All ten sources owner-enabled 2026-12-02 (NASA/CDX verified live first).
    assert {"usgs_homeland_quakes", "nasa_news_rss", "commoncrawl_cdx"} <= enabled


def test_cdx_and_rss_incremental_urls_carry_params() -> None:
    catalog = load_catalog(REPO_CATALOG)
    cdx = next(s for s in catalog if s.source_id == "commoncrawl_cdx")
    url = cdx.incremental_url()
    assert "url=www.cisa.gov" in url and "output=json" in url and "limit=50" in url
    rss = next(s for s in catalog if s.source_id == "nasa_news_rss")
    assert rss.incremental_url() == rss.base_url  # no params configured


def test_robots_exempt_is_scoped_to_commoncrawl_cdx() -> None:
    catalog = load_catalog(REPO_CATALOG)
    exempt = {s.source_id for s in catalog if s.robots_exempt}
    assert exempt == {"commoncrawl_cdx"}


RELIEFWEB_SOURCE = SourceConfig(
    source_id="reliefweb_sudan_api",
    kind="reliefweb_api",
    theater="africa",
    enabled=False,
    base_url="https://api.reliefweb.int/v2/reports",
    params={"appname": "test-app", "primary_country_iso3": "SDN", "limit": "75"},
)


def test_reliefweb_api_urls_carry_appname_and_filters() -> None:
    inc = RELIEFWEB_SOURCE.incremental_url()
    assert inc.startswith("https://api.reliefweb.int/v2/reports?appname=test-app")
    assert "profile=list" in inc and "limit=75" in inc
    assert "filter%5Bfield%5D=primary_country.iso3" in inc and "filter%5Bvalue%5D=SDN" in inc
    win = RELIEFWEB_SOURCE.window_url("20260902000000", "20260909000000")
    assert "filter%5Boperator%5D=AND" in win
    assert "filter%5Bconditions%5D%5B0%5D%5Bvalue%5D=SDN" in win
    assert "filter%5Bconditions%5D%5B1%5D%5Bfield%5D=date.created" in win
    assert "2026-09-02T00%3A00%3A00%2B00%3A00" in win  # ISO date, '+' encoded per API docs


def test_reliefweb_catalog_entry_disabled_pending_appname() -> None:
    catalog = load_catalog(REPO_CATALOG)
    rw = next(s for s in catalog if s.source_id == "reliefweb_sudan_api")
    assert rw.enabled is False
    assert rw.params.get("appname") == "NOT_SUPPLIED"
    assert "NOT_SUPPLIED" in rw.incremental_url()


def test_parse_reliefweb_records() -> None:
    from vessell.global_collection.parsers import parse_reliefweb

    body = json.dumps(
        {
            "totalCount": 2,
            "count": 2,
            "data": [
                {
                    "id": "101",
                    "fields": {
                        "title": "Sudan: Fuel logistics update",
                        "url": "https://reliefweb.int/report/sudan/fuel-logistics-update",
                        "date": {"created": "2026-11-25T10:00:00+00:00"},
                        "language": [{"code": "en", "name": "English"}],
                        "origin": "https://logcluster.org/en/documents/example",
                    },
                },
                {"id": "102", "fields": {"title": "no url, skipped"}},
            ],
        }
    ).encode()
    records = parse_reliefweb(body, RELIEFWEB_SOURCE)
    assert len(records) == 1
    assert records[0].record_url == "https://reliefweb.int/report/sudan/fuel-logistics-update"
    assert records[0].published_utc == "2026-11-25T10:00:00+00:00"
    assert records[0].language == "en"
    assert records[0].origin == "https://logcluster.org/en/documents/example"


def test_engine_passes_robots_exemption_to_transport(store: EvidenceStore) -> None:
    exempt_source = SourceConfig(
        source_id="cdx",
        kind="cdx",
        theater="homeland",
        enabled=True,
        base_url="https://index.commoncrawl.org/x-index",
        robots_exempt=True,
    )
    transport = StubTransport(body=b'{"url": "https://e.org/1", "timestamp": "20261201"}')
    collect([exempt_source, GDELT_SOURCE], store, transport, max_requests=5)
    assert transport.robots_flags == [False, True]


def test_catalog_rejects_http_url(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "id": "x",
                        "kind": "rss",
                        "theater": "space",
                        "enabled": True,
                        "base_url": "http://insecure.example/feed",
                    }
                ]
            }
        )
    )
    with pytest.raises(CatalogError, match="https"):
        load_catalog(bad)


def test_parse_gdelt_and_usgs_records() -> None:
    records = parse_gdelt(GDELT_BODY, GDELT_SOURCE)
    assert [r.record_url for r in records] == ["https://example.org/a1", "https://example.org/a2"]
    assert records[0].published_utc == "2026-12-01T12:00:00+00:00"

    usgs_source = SourceConfig(
        source_id="usgs",
        kind="usgs_fdsn",
        theater="homeland",
        enabled=True,
        base_url="https://earthquake.usgs.gov/fdsnws/event/1/query",
    )
    body = json.dumps(
        {
            "features": [
                {
                    "properties": {
                        "url": "https://earthquake.usgs.gov/ev/1",
                        "title": "M 5.0 - somewhere",
                        "time": 1764590400000,
                    }
                },
                {"properties": {"title": "no url, skipped"}},
            ]
        }
    ).encode()
    usgs = parse_usgs(body, usgs_source)
    assert len(usgs) == 1 and usgs[0].origin == "earthquake.usgs.gov"
    assert usgs[0].published_utc.startswith("2025-12-01")


def test_parse_rss_feed() -> None:
    source = SourceConfig(
        source_id="nasa",
        kind="rss",
        theater="space",
        enabled=False,
        base_url="https://www.nasa.gov/feed",
    )
    xml = (
        b"<?xml version='1.0'?><rss><channel><item><title>Launch note</title>"
        b"<link>https://www.nasa.gov/item1</link><pubDate>Mon, 01 Dec 2026 12:00:00 GMT"
        b"</pubDate></item></channel></rss>"
    )
    records = parse_feed(xml, source)
    assert records[0].record_url == "https://www.nasa.gov/item1"
    assert records[0].title == "Launch note"


def test_collect_upserts_idempotently_and_journals(store: EvidenceStore) -> None:
    transport = StubTransport()
    first = collect([GDELT_SOURCE], store, transport, max_requests=5)
    second = collect([GDELT_SOURCE], store, transport, max_requests=5)
    assert first.new_records == 2 and second.new_records == 0
    assert store.theater_counts() == {"africa": 2}
    assert store.get_cursor("incremental:gdelt_africa") is not None
    # journal is append-only: one 'ok' row per run
    assert store.journal_failures() == []


def test_collect_failure_is_journaled_not_fabricated(store: EvidenceStore) -> None:
    summary = collect([GDELT_SOURCE], store, StubTransport(fail=True), max_requests=5)
    assert summary.requests_succeeded == 0 and summary.new_records == 0
    assert store.theater_counts() == {}
    assert any("stub transport failure" in error for _s, _u, error in store.journal_failures())


def test_backfill_windows_and_separate_cursor(store: EvidenceStore) -> None:
    transport = StubTransport()
    now = datetime(2026, 12, 1, tzinfo=UTC)
    summary = backfill([GDELT_SOURCE], store, transport, max_requests=4, now=now)
    # 90 days / 7-day windows, capped at 4 requests; cursor persists for resume.
    assert summary.requests_attempted == 4
    assert "request cap reached" in summary.failures[0]
    cursor = store.get_cursor("backfill:gdelt_africa")
    assert cursor == "20260930000000"  # 2026-09-02 + 4 * 7 days
    assert store.get_cursor("incremental:gdelt_africa") is None
    assert all("startdatetime" in url for url in transport.urls)
    resumed = backfill([GDELT_SOURCE], store, transport, max_requests=100, now=now)
    assert resumed.requests_attempted == 9  # remaining ~62 days
    assert store.get_cursor("backfill:gdelt_africa") == "20261201000000"


def test_rate_limit_blocks_host_for_rest_of_run(store: EvidenceStore) -> None:
    """One 429 must stop further same-host requests; retries extend GDELT penalties."""
    second = SourceConfig(
        source_id="gdelt_space",
        kind="gdelt_doc",
        theater="space",
        enabled=True,
        base_url="https://api.gdeltproject.org/api/v2/doc/doc",
        query="satellite",
    )
    other_host = SourceConfig(
        source_id="usgs",
        kind="usgs_fdsn",
        theater="homeland",
        enabled=True,
        base_url="https://earthquake.usgs.gov/fdsnws/event/1/query",
    )
    transport = StubTransport(limit_429=True)
    summary = collect([GDELT_SOURCE, second, other_host], store, transport, max_requests=9)
    # One real request to the limited host; the second gdelt source is skipped
    # without a request; the different host is still attempted.
    assert len(transport.urls) == 2
    assert "gdeltproject.org" in transport.urls[0] and "usgs.gov" in transport.urls[1]
    assert any("Retry-After: 60" in f for f in summary.failures)
    assert any("skipped" in f and "gdelt_space" in f for f in summary.failures)
    statuses = {s for _s, _u, s in store.journal_failures(limit=10)}
    assert "skipped_rate_limited" in statuses or any("rate-limited this run" in s for s in statuses)


def test_rate_limit_cooldown_persists_across_runs(store: EvidenceStore) -> None:
    """The 429 penalty is stored; a later run backs off without re-requesting."""
    limited = StubTransport(limit_429=True)
    collect([GDELT_SOURCE], store, limited, max_requests=5)
    assert len(limited.urls) == 1
    assert store.get_cursor("cooldown:api.gdeltproject.org") is not None
    fresh = StubTransport()
    second = collect([GDELT_SOURCE], store, fresh, max_requests=5)
    assert fresh.urls == []  # no request while the persisted cooldown is active
    assert any("cooldown" in f for f in second.failures)
    # Expired cooldown allows collection again.
    store.set_cursor("cooldown:api.gdeltproject.org", datetime(2020, 1, 1, tzinfo=UTC).isoformat())
    third = collect([GDELT_SOURCE], store, fresh, max_requests=5)
    assert len(fresh.urls) == 1 and third.new_records == 2


def test_backfill_stops_host_after_rate_limit(store: EvidenceStore) -> None:
    now = datetime(2026, 12, 1, tzinfo=UTC)
    transport = StubTransport(limit_429=True)
    summary = backfill([GDELT_SOURCE], store, transport, max_requests=10, now=now)
    assert summary.requests_attempted == 1  # no window retries after 429
    assert store.get_cursor("backfill:gdelt_africa") is None  # window preserved for rerun


def test_review_binding_invalidated_by_changed_record(store: EvidenceStore) -> None:
    collect([GDELT_SOURCE], store, StubTransport(), max_requests=5)
    record = store.theater_records("africa")[0]
    store.add_review(record.record_id, "Christopher Vessell", "corroborated", "Checked original.")
    assert store.corroborated_leads("africa")[0].record_id == record.record_id
    # Source metadata changes: same URL, new title -> review becomes stale.
    changed = json.loads(GDELT_BODY)
    for article in changed["articles"]:
        article["title"] += " (updated)"
    collect([GDELT_SOURCE], store, StubTransport(body=json.dumps(changed).encode()))
    assert store.corroborated_leads("africa") == []


def test_review_requires_named_reviewer_and_valid_decision(store: EvidenceStore) -> None:
    collect([GDELT_SOURCE], store, StubTransport(), max_requests=5)
    record_id = store.theater_records("africa")[0].record_id
    with pytest.raises(ValueError, match="reviewer"):
        store.add_review(record_id, "  ", "corroborated", "reason")
    with pytest.raises(ValueError, match="Decision"):
        store.add_review(record_id, "Reviewer", "approved", "reason")
    with pytest.raises(ValueError, match="No record"):
        store.add_review(9999, "Reviewer", "rejected", "reason")


def test_audit_detects_tampered_row(store: EvidenceStore, tmp_path: Path) -> None:
    collect([GDELT_SOURCE], store, StubTransport(), max_requests=5)
    assert store.audit().mismatches == []
    store._conn.execute("UPDATE records SET title = 'tampered' WHERE id = 1")
    store._conn.commit()
    audit = store.audit()
    assert audit.checked == 2 and audit.mismatches == [1]


def test_reports_disclose_gaps_and_attribution(store: EvidenceStore, tmp_path: Path) -> None:
    collect([GDELT_SOURCE], store, StubTransport(), max_requests=5)
    out = tmp_path / "reports"
    sitrep = write_sitrep(store, out).read_text(encoding="utf-8")
    assert "COLLECTION GAP" in sitrep  # six theaters still empty
    assert "2 unique metadata records are currently stored across 1 of seven" in sitrep
    assert "GDELT attribution" in sitrep
    assert "NOT HUMAN-REVIEWED" in sitrep
    assert (out / "THEATER_AFRICA.md").exists()
    ledger = write_ledger_csv(store, out).read_text(encoding="utf-8")
    assert "https://example.org/a1" in ledger
    payload = json.loads(write_run_summary(store, out, None).read_text(encoding="utf-8"))
    assert payload["records_total"] == 2 and payload["audit_mismatches"] == []


def test_handoff_exports_only_corroborated_leads(store: EvidenceStore, tmp_path: Path) -> None:
    collect([GDELT_SOURCE], store, StubTransport(), max_requests=5)
    task_path = tmp_path / "task.json"
    with pytest.raises(HandoffError):
        write_handoff_task(store, "africa", "What is documented and dated?", task_path)
    records = store.theater_records("africa")
    store.add_review(records[0].record_id, "Christopher Vessell", "corroborated", "Verified.")
    store.add_review(records[1].record_id, "Christopher Vessell", "insufficient", "Unverified.")
    write_handoff_task(store, "africa", "What is documented and dated?", task_path)
    task = load_task(task_path)  # must satisfy the existing research-pipeline format
    assert task["mode"] == "research"
    assert task["urls"] == [records[0].record_url]


def test_robots_fetch_follows_one_same_host_redirect(monkeypatch: pytest.MonkeyPatch) -> None:
    """A same-host HTTPS robots.txt redirect (e.g. news.un.org 308) is followed once."""
    from vessell.global_collection.transport import RedirectError

    transport = SafeTransport()
    calls: list[str] = []

    def fake_request(url: str, host: str) -> FetchResult:
        calls.append(url)
        if url == "https://news.un.org/robots.txt":
            raise RedirectError(url, "https://news.un.org/en/robots.txt", 308)
        return FetchResult(url=url, status=200, body=b"User-agent: *\nAllow: /", sha256="x")

    monkeypatch.setattr(transport, "_request", fake_request)
    assert transport._robots_allowed("https://news.un.org/feed", "news.un.org") is True
    assert calls == ["https://news.un.org/robots.txt", "https://news.un.org/en/robots.txt"]

    # Cross-host robots redirects still fail closed.
    other = SafeTransport()

    def cross_host(url: str, host: str) -> FetchResult:
        raise RedirectError(url, "https://evil.example/robots.txt", 308)

    monkeypatch.setattr(other, "_request", cross_host)
    with pytest.raises(TransportError, match="robots.txt unavailable"):
        other._robots_allowed("https://news.un.org/feed", "news.un.org")


def test_transport_refuses_http_and_private_hosts(monkeypatch: pytest.MonkeyPatch) -> None:
    transport = SafeTransport()
    with pytest.raises(TransportError, match="https"):
        transport.validate_host("http://example.org/x")
    monkeypatch.setattr(
        "socket.getaddrinfo",
        lambda *a, **k: [(2, 1, 6, "", ("127.0.0.1", 443))],
    )
    with pytest.raises(TransportError, match="non-public"):
        transport.validate_host("https://localhost-mapped.example/x")


def test_journal_and_reviews_are_trigger_enforced_append_only(store: EvidenceStore) -> None:
    import sqlite3

    collect([GDELT_SOURCE], store, StubTransport(), max_requests=5)
    store.add_review(store.theater_records("africa")[0].record_id, "Reviewer", "corroborated", "ok")
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        store._conn.execute("UPDATE fetch_journal SET status = 'forged'")
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        store._conn.execute("DELETE FROM fetch_journal")
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        store._conn.execute("UPDATE reviews SET reviewer = 'someone else'")
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        store._conn.execute("DELETE FROM reviews")


def test_journal_hash_chain_detects_informed_tamper(store: EvidenceStore) -> None:
    collect([GDELT_SOURCE], store, StubTransport(), max_requests=5)
    collect([GDELT_SOURCE], store, StubTransport(), max_requests=5)
    clean = store.audit()
    assert clean.journal_checked >= 2 and clean.journal_mismatches == []
    assert clean.journal_root != "genesis"
    # Informed tamper: drop the trigger and edit a journaled row in place.
    store._conn.execute("DROP TRIGGER fetch_journal_no_update")
    store._conn.execute("UPDATE fetch_journal SET url = 'https://forged.example' WHERE id = 1")
    store._conn.commit()
    tampered = store.audit()
    assert 1 in tampered.journal_mismatches


def test_records_root_changes_under_rehash_tamper(store: EvidenceStore) -> None:
    """A tamperer who also recomputes row_sha256 passes per-row audit but moves the root."""
    from vessell.global_collection.parsers import Record
    from vessell.global_collection.store import row_hash

    collect([GDELT_SOURCE], store, StubTransport(), max_requests=5)
    before = store.audit()
    forged = Record(
        source_id="gdelt_africa",
        theater="africa",
        record_url="https://example.org/a1",
        title="FORGED",
        published_utc="2026-12-01T12:00:00+00:00",
        language="English",
        origin="example.org",
    )
    store._conn.execute(
        "UPDATE records SET title = ?, row_sha256 = ? WHERE record_url = ?",
        ("FORGED", row_hash(forged), "https://example.org/a1"),
    )
    store._conn.commit()
    after = store.audit()
    assert after.mismatches == []  # per-row audit is blind to a consistent rehash
    assert after.records_root != before.records_root  # the exported root is not


def test_state_files_are_owner_only(tmp_path: Path) -> None:
    db = tmp_path / "state" / "evidence.sqlite"
    with EvidenceStore(db) as evidence:
        collect([GDELT_SOURCE], evidence, StubTransport(), max_requests=5)
        out = tmp_path / "state" / "reports"
        sitrep = write_sitrep(evidence, out)
        ledger = write_ledger_csv(evidence, out)
    assert (db.parent.stat().st_mode & 0o777) == 0o700
    assert (db.stat().st_mode & 0o777) == 0o600
    assert (out.stat().st_mode & 0o777) == 0o700
    assert (sitrep.stat().st_mode & 0o777) == 0o600
    assert (ledger.stat().st_mode & 0o777) == 0o600


def test_catalog_rejects_enabled_reliefweb_without_appname(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "id": "rw",
                        "kind": "reliefweb_api",
                        "theater": "africa",
                        "enabled": True,
                        "base_url": "https://api.reliefweb.int/v2/reports",
                        "params": {"appname": "NOT_SUPPLIED"},
                    }
                ]
            }
        )
    )
    with pytest.raises(CatalogError, match="appname"):
        load_catalog(bad)


def test_review_records_os_identity(store: EvidenceStore) -> None:
    collect([GDELT_SOURCE], store, StubTransport(), max_requests=5)
    store.add_review(
        store.theater_records("africa")[0].record_id, "Christopher Vessell", "corroborated", "ok"
    )
    row = store._conn.execute("SELECT os_user, os_host FROM reviews").fetchone()
    assert row is not None and str(row[1])  # hostname always present


def test_backup_produces_consistent_copy(store: EvidenceStore, tmp_path: Path) -> None:
    import sqlite3

    collect([GDELT_SOURCE], store, StubTransport(), max_requests=5)
    dest = store.backup(tmp_path / "backups" / "copy.sqlite")
    assert (dest.stat().st_mode & 0o777) == 0o600
    copy = sqlite3.connect(dest)
    assert copy.execute("SELECT COUNT(*) FROM records").fetchone()[0] == 2
    copy.close()


def test_collection_lock_prevents_overlap(tmp_path: Path) -> None:
    from vessell.global_collection.cli import _acquire_lock

    first = _acquire_lock(tmp_path)
    with pytest.raises(RuntimeError, match="refusing to overlap"):
        _acquire_lock(tmp_path)
    first.close()
    second = _acquire_lock(tmp_path)  # released lock can be re-acquired
    second.close()


def test_fetch_retries_once_on_server_error(monkeypatch: pytest.MonkeyPatch) -> None:
    from vessell.global_collection.transport import ServerError

    transport = SafeTransport()
    monkeypatch.setattr(transport, "validate_host", lambda url: "api.example")
    monkeypatch.setattr(transport, "_robots_allowed", lambda url, host: True)
    monkeypatch.setattr("time.sleep", lambda s: None)
    attempts: list[str] = []

    def flaky(url: str, host: str) -> FetchResult:
        attempts.append(url)
        if len(attempts) == 1:
            raise ServerError(url, 504)
        return FetchResult(url=url, status=200, body=b"{}", sha256="x")

    monkeypatch.setattr(transport, "_request", flaky)
    assert transport.fetch("https://api.example/x").status == 200
    assert len(attempts) == 2
    # A second consecutive 5xx is not retried again.
    attempts.clear()

    def always_down(url: str, host: str) -> FetchResult:
        attempts.append(url)
        raise ServerError(url, 504)

    monkeypatch.setattr(transport, "_request", always_down)
    with pytest.raises(ServerError):
        transport.fetch("https://api.example/x")
    assert len(attempts) == 2


def test_validate_host_pins_first_public_address(monkeypatch: pytest.MonkeyPatch) -> None:
    transport = SafeTransport()
    monkeypatch.setattr(
        "socket.getaddrinfo",
        lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 443))],
    )
    assert transport.validate_host("https://pinned.example/x") == "pinned.example"
    assert transport._pinned["pinned.example"] == "93.184.216.34"


def test_pinned_handler_refuses_unvalidated_host() -> None:
    import ssl
    import urllib.request

    from vessell.global_collection.transport import _PinnedHTTPSHandler

    handler = _PinnedHTTPSHandler({}, ssl.create_default_context())
    with pytest.raises(TransportError, match="pinned"):
        handler.https_open(urllib.request.Request("https://never-validated.example/x"))


def test_store_record_hash_is_canonical() -> None:
    record = Record(
        source_id="s",
        theater="africa",
        record_url="https://example.org/x",
        title="T",
        published_utc="2026-12-01",
        language="en",
        origin="example.org",
    )
    from vessell.global_collection.store import row_hash

    assert row_hash(record) == row_hash(record)
    assert len(row_hash(record)) == 64
