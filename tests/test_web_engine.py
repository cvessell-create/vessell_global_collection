from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from vessell.intake import web
from vessell.intake.store import register_source
from vessell.intake.web import HttpResponse
from vessell.research.web_engine import VessellWebEngine, main, validate_url

DOMAIN = "research.example.test"
URL = f"https://{DOMAIN}/article"


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/",
        "file:///etc/passwd",
        "https://127.0.0.1/",
        "https://[::1]/",
        "https://localhost/",
        "https://user:password@example.com/",
        "https://example.com:8443/",
        "https://example.com/#fragment",
        "https://example..com/",
    ],
)
def test_unsafe_urls_rejected(url: str) -> None:
    with pytest.raises(ValueError):
        validate_url(url)


def test_validate_url_accepts_https_host_on_default_port() -> None:
    assert validate_url("https://example.com/path?q=value") == ("https://example.com/path?q=value")


@pytest.fixture
def engine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> VessellWebEngine:
    database = tmp_path / "research.sqlite3"
    register_source(
        database,
        domain=DOMAIN,
        source_tier="OFFICIAL",
        purpose="Deterministic local fixture",
        approved_by="test operator",
        terms_reviewed_at=datetime.now(UTC).isoformat(),
        minimum_delay_seconds=0,
    )
    responses = {
        f"https://{DOMAIN}/robots.txt": HttpResponse(
            200,
            {"content-type": "text/plain"},
            b"User-agent: VessellResearchBot\nAllow: /\n",
        ),
        URL: HttpResponse(
            200,
            {"content-type": "text/html; charset=utf-8"},
            (
                b"<html><head><title>Research Page</title>"
                b"<script>hidden data</script></head><body>"
                b"<h1>Research evidence</h1><p>Visible source text.</p>"
                b"</body></html>"
            ),
        ),
    }

    def request(url: str, max_bytes: int, timeout_seconds: float) -> HttpResponse:
        del timeout_seconds
        response = responses[url]
        if len(response.body) > max_bytes:
            raise AssertionError("fixture response exceeds configured limit")
        return response

    monkeypatch.setattr(web, "_request_once", request)
    return VessellWebEngine(database)


def test_empty_database(tmp_path: Path) -> None:
    engine = VessellWebEngine(tmp_path / "empty.sqlite3")
    assert engine.list_sources() == []
    assert engine.list_approved_hosts() == []


def test_fetch_stores_source_provenance_and_sha256(engine: VessellWebEngine) -> None:
    record = engine.fetch(URL)

    assert record["title"] == "Research Page"
    assert record["source"] == URL
    assert record["verification_status"] == "UNVERIFIED"
    assert record["untrusted_content"] is True
    assert "Visible source text." in str(record["extracted_text"])
    assert "hidden data" not in str(record["extracted_text"])
    assert (
        record["content_sha256"]
        == hashlib.sha256(
            b"<html><head><title>Research Page</title>"
            b"<script>hidden data</script></head><body>"
            b"<h1>Research evidence</h1><p>Visible source text.</p>"
            b"</body></html>"
        ).hexdigest()
    )

    listed = engine.list_sources()
    assert len(listed) == 1
    assert listed[0]["id"] == record["id"]
    assert listed[0]["content_sha256"] == record["content_sha256"]
    assert listed[0]["fetched_at"]


def test_fetch_requires_registered_host_before_network(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = VessellWebEngine(tmp_path / "research.sqlite3")
    monkeypatch.setattr(
        web,
        "_request_once",
        lambda *_args: pytest.fail("unregistered host must not be fetched"),
    )
    with pytest.raises(ValueError, match="not approved"):
        engine.fetch("https://not-registered.example.test/")


def test_cli_fetch_and_list(engine: VessellWebEngine, capsys: pytest.CaptureFixture[str]) -> None:
    assert (
        main(
            [
                "--database",
                str(engine.database),
                "fetch",
                URL,
            ]
        )
        == 0
    )
    fetched = json.loads(capsys.readouterr().out)
    assert fetched["status"] == "UNVERIFIED"

    assert main(["--database", str(engine.database), "list"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["sources"]) == 1
    assert listed["sources"][0]["requested_url"] == URL


def test_cli_reports_explicit_fetch_failures(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert (
        main(
            [
                "--database",
                str(tmp_path / "research.sqlite3"),
                "fetch",
                "https://not-registered.example.test/",
            ]
        )
        == 1
    )
    assert "not approved" in capsys.readouterr().err
