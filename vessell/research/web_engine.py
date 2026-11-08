"""Direct, owner-scoped HTTPS research using Vessell's existing intake controls."""

from __future__ import annotations

import argparse
import ipaddress
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from vessell.intake.store import (
    DEFAULT_DATABASE,
    list_research_documents,
    list_sources,
    normalize_domain,
)
from vessell.intake.web import fetch_document

MAX_URL_LENGTH = 2_048


def validate_url(url: str) -> str:
    """Validate URL syntax and destination shape before intake policy checks.

    The fetch path additionally resolves and pins all network connections to
    validated public addresses. DNS and connection validation are not delegated
    to an unpinned third-party HTTP client.
    """
    if not isinstance(url, str) or not url or len(url) > MAX_URL_LENGTH:
        raise ValueError(f"URL must be between 1 and {MAX_URL_LENGTH} characters.")
    if any(ord(char) < 32 for char in url):
        raise ValueError("URL must not contain control characters.")
    try:
        parsed = urlsplit(url)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as error:
        raise ValueError(f"Malformed URL: {error}") from error
    if (
        parsed.scheme.lower() != "https"
        or hostname is None
        or parsed.username is not None
        or parsed.password is not None
        or port not in (None, 443)
        or parsed.fragment
    ):
        raise ValueError(
            "Only credential-free HTTPS URLs on port 443 without fragments are allowed."
        )
    canonical_host = hostname.lower().rstrip(".")
    if canonical_host == "localhost" or canonical_host.endswith((".localhost", ".local")):
        raise ValueError("Local hostnames are not permitted.")
    try:
        ipaddress.ip_address(canonical_host)
    except ValueError:
        try:
            canonical_host = normalize_domain(canonical_host)
        except ValueError as error:
            raise ValueError(f"URL hostname is invalid: {error}") from error
    else:
        raise ValueError("IP-literal URLs are not supported; use a registered public hostname.")
    return url


class VessellWebEngine:
    """Fetch manually selected, approved HTTPS pages into the local research DB."""

    def __init__(self, database: str | Path = DEFAULT_DATABASE) -> None:
        self.database = Path(database).expanduser()

    def fetch(self, url: str, *, timeout_seconds: float = 10.0) -> dict[str, object]:
        """Fetch one page after source registration and robots checks."""
        checked_url = validate_url(url)
        return fetch_document(
            checked_url,
            database=self.database,
            timeout_seconds=timeout_seconds,
        )

    def list_sources(self, *, limit: int = 20) -> list[dict[str, Any]]:
        """List saved page records, newest first."""
        return list_research_documents(self.database, limit=limit)

    def list_approved_hosts(self, *, active_only: bool = True) -> list[dict[str, Any]]:
        """List the explicitly reviewed domain policies that permit fetches."""
        return list_sources(self.database, active_only=active_only)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m vessell.research.web_engine")
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser("fetch", help="fetch one approved public HTTPS page")
    fetch.add_argument("url")
    fetch.add_argument("--timeout", type=float, default=10.0)
    listing = commands.add_parser("list", help="list saved research pages")
    listing.add_argument("--limit", type=int, default=20)
    hosts = commands.add_parser("hosts", help="list approved source host policies")
    hosts.add_argument("--include-inactive", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    engine = VessellWebEngine(args.database)
    try:
        if args.command == "fetch":
            result: object = engine.fetch(args.url, timeout_seconds=args.timeout)
        elif args.command == "list":
            result = {"sources": engine.list_sources(limit=args.limit)}
        else:
            result = {
                "approved_hosts": engine.list_approved_hosts(active_only=not args.include_inactive)
            }
    except (OSError, RuntimeError, sqlite3.Error, TypeError, ValueError) as error:
        print(f"Vessell Research Engine failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
