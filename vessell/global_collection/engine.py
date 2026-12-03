"""Collection orchestration: incremental runs, bounded 90-day backfill, service loop."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Protocol
from urllib.parse import urlsplit

from vessell.global_collection.parsers import ParseError, parse_response
from vessell.global_collection.sources import SourceConfig
from vessell.global_collection.store import EvidenceStore
from vessell.global_collection.transport import FetchResult, RateLimitError, TransportError

BACKFILL_DAYS = 90
WINDOW_DAYS = 7
DEFAULT_COOLDOWN_SECONDS = 3600
_STAMP = "%Y%m%d%H%M%S"


class Fetcher(Protocol):
    """Anything that fetches one URL and returns body bytes plus a hash."""

    def fetch(self, url: str, *, respect_robots: bool = True) -> FetchResult: ...


@dataclass
class RunSummary:
    """Measured outcome of one collection run; not an event assessment."""

    started_utc: str
    mode: str
    requests_attempted: int = 0
    requests_succeeded: int = 0
    new_records: int = 0
    updated_records: int = 0
    failures: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "started_utc": self.started_utc,
            "mode": self.mode,
            "requests_attempted": self.requests_attempted,
            "requests_succeeded": self.requests_succeeded,
            "new_records": self.new_records,
            "updated_records": self.updated_records,
            "failures": list(self.failures),
        }


def _now() -> datetime:
    return datetime.now(tz=UTC)


def _fetch_and_store(
    source: SourceConfig, url: str, store: EvidenceStore, transport: Fetcher, summary: RunSummary
) -> str:
    """Run one fetch+parse+store; returns 'ok', 'error', or 'rate_limited'."""
    summary.requests_attempted += 1
    try:
        result = transport.fetch(url, respect_robots=not source.robots_exempt)
    except RateLimitError as exc:
        store.journal(source.source_id, url, "rate_limited", error=str(exc))
        summary.failures.append(f"{source.source_id}: {exc}")
        # Persist the penalty so later runs also back off instead of extending it.
        try:
            seconds = int(exc.retry_after) if exc.retry_after else DEFAULT_COOLDOWN_SECONDS
        except ValueError:
            seconds = DEFAULT_COOLDOWN_SECONDS
        until = _now() + timedelta(seconds=seconds)
        store.set_cursor(f"cooldown:{exc.host}", until.isoformat())
        return "rate_limited"
    except TransportError as exc:
        store.journal(source.source_id, url, "transport_error", error=str(exc))
        summary.failures.append(f"{source.source_id}: {exc}")
        return "error"
    try:
        records = parse_response(result.body, source)
    except ParseError as exc:
        store.journal(
            source.source_id,
            url,
            "parse_error",
            http_status=result.status,
            response_sha256=result.sha256,
            body_bytes=len(result.body),
            error=str(exc),
        )
        summary.failures.append(f"{source.source_id}: {exc}")
        return "error"
    new, updated = store.upsert_records(records, result.sha256)
    store.journal(
        source.source_id,
        url,
        "ok",
        http_status=result.status,
        response_sha256=result.sha256,
        body_bytes=len(result.body),
    )
    summary.requests_succeeded += 1
    summary.new_records += new
    summary.updated_records += updated
    return "ok"


def _host(url: str) -> str:
    return urlsplit(url).hostname or ""


def _cooldown_until(store: EvidenceStore, host: str) -> datetime | None:
    """Return the persisted rate-limit cooldown expiry for a host, if active."""
    raw = store.get_cursor(f"cooldown:{host}")
    if raw is None:
        return None
    until = datetime.fromisoformat(raw)
    return until if _now() < until else None


def collect(
    catalog: list[SourceConfig],
    store: EvidenceStore,
    transport: Fetcher,
    *,
    max_requests: int = 25,
    timespan: str = "1d",
) -> RunSummary:
    """One incremental run across enabled sources, capped at max_requests."""
    summary = RunSummary(started_utc=_now().isoformat(), mode="collect")
    for source in catalog:
        if not source.enabled:
            continue
        if summary.requests_attempted >= max_requests:
            summary.failures.append("request cap reached before all sources ran")
            break
        url = source.incremental_url(timespan)
        host = _host(url)
        until = _cooldown_until(store, host)
        if until is not None:
            # One 429 cools the host down across runs; retries extend penalties.
            store.journal(source.source_id, url, "skipped_rate_limited")
            summary.failures.append(
                f"{source.source_id}: skipped; {host} in cooldown until {until.isoformat()}"
            )
            continue
        if _fetch_and_store(source, url, store, transport, summary) == "ok":
            store.set_cursor(f"incremental:{source.source_id}", _now().strftime(_STAMP))
    return summary


def backfill(
    catalog: list[SourceConfig],
    store: EvidenceStore,
    transport: Fetcher,
    *,
    max_requests: int = 35,
    now: datetime | None = None,
) -> RunSummary:
    """Bounded 90-day backfill in 7-day windows with a cursor separate from collect.

    Source-side truncation means coverage is not exhaustive; gaps stay gaps.
    """
    summary = RunSummary(started_utc=_now().isoformat(), mode="backfill")
    end = now or _now()
    start_default = end - timedelta(days=BACKFILL_DAYS)
    for source in catalog:
        if not source.enabled:
            continue
        cursor_name = f"backfill:{source.source_id}"
        cursor = store.get_cursor(cursor_name)
        window_start = (
            datetime.strptime(cursor, _STAMP).replace(tzinfo=UTC) if cursor else start_default
        )
        while window_start < end:
            if summary.requests_attempted >= max_requests:
                summary.failures.append("request cap reached; backfill resumes from cursor")
                return summary
            window_end = min(window_start + timedelta(days=WINDOW_DAYS), end)
            url = source.window_url(window_start.strftime(_STAMP), window_end.strftime(_STAMP))
            host = _host(url)
            until = _cooldown_until(store, host)
            if until is not None:
                store.journal(source.source_id, url, "skipped_rate_limited")
                summary.failures.append(
                    f"{source.source_id}: skipped; {host} in cooldown until {until.isoformat()}"
                )
                break  # Cursor stays; a later run resumes this window.
            if _fetch_and_store(source, url, store, transport, summary) != "ok":
                break  # Leave the cursor so a rerun retries this window.
            store.set_cursor(cursor_name, window_end.strftime(_STAMP))
            window_start = window_end
    return summary


def run_service(
    catalog: list[SourceConfig],
    store: EvidenceStore,
    transport: Fetcher,
    *,
    interval_seconds: int = 21600,
    max_requests: int = 25,
    iterations: int | None = None,
) -> list[RunSummary]:
    """Foreground loop; runs only while the process is alive (no installed scheduler)."""
    summaries: list[RunSummary] = []
    count = 0
    while iterations is None or count < iterations:
        summaries.append(collect(catalog, store, transport, max_requests=max_requests))
        count += 1
        if iterations is not None and count >= iterations:
            break
        time.sleep(interval_seconds)
    return summaries
