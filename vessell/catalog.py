# Copyright 2026 Christopher R. Vessell. Licensed under the Apache License, Version 2.0. See LICENSE.
"""Build a vetted, metadata-only catalog from a curated "awesome list" README.

This is a reusable Search Gate helper: given any markdown file of
``[name](https://github.com/owner/repo)`` links, it records each linked
repository's primary language, declared license, star count and archived
state, then filters to an allow-listed set of languages. It never clones,
vendors or executes the linked repositories' source code — only their
public repo metadata is recorded, via a caller-supplied lookup function so
this module makes no network calls on its own and can be tested offline.

Each produced catalog is SOURCE-ESTABLISHED evidence about *what a list
links to*, not independent confirmation that a given tool is safe, licensed
compatibly with this project, or fit for any task. Apply
``vessell.search_gate.check_import`` per entry before importing any code.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from vessell.validation import validate_record

_LINK_RE = re.compile(r"\[([^\]]+)\]\((https://github\.com/([^/\s)]+)/([^/\s)]+))\)")

LookupFn = Callable[[str, str], dict[str, Any] | None]


@dataclass(frozen=True)
class LinkedRepo:
    name: str
    url: str
    owner: str
    repo: str


def extract_links(readme_text: str) -> list[LinkedRepo]:
    """Extract unique ``owner/repo`` GitHub links from awesome-list markdown."""
    seen: dict[str, LinkedRepo] = {}
    for match in _LINK_RE.finditer(readme_text):
        name, _url, owner, repo = match.groups()
        repo = repo.rstrip(".")
        key = f"{owner}/{repo}"
        if key not in seen:
            seen[key] = LinkedRepo(name=name, url=f"https://github.com/{owner}/{repo}", owner=owner, repo=repo)
    return list(seen.values())


def gh_api_lookup(owner: str, repo: str) -> dict[str, Any] | None:
    """Look up one repository's metadata via the ``gh`` CLI. Not used in tests."""
    try:
        result = subprocess.run(
            ["gh", "api", f"repos/{owner}/{repo}"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict) or data.get("message") == "Not Found":
        return None
    return data


def build_catalog(
    readme_text: str,
    *,
    source_list: str,
    source_url: str,
    language_filter: Iterable[str],
    lookup: LookupFn,
    rate_limit_seconds: float = 0.0,
    progress: Callable[[int, int], None] | None = None,
) -> dict[str, Any]:
    """Build a vetted catalog. ``lookup`` is injected so this stays network-free in tests."""
    allowed = {language for language in language_filter}
    links = extract_links(readme_text)
    catalog: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    errors: list[str] = []
    for index, link in enumerate(links):
        data = lookup(link.owner, link.repo)
        if data is None:
            errors.append(link.url)
        else:
            license_info = data.get("license") or {}
            entry = {
                "name": link.name,
                "url": link.url,
                "language": data.get("language"),
                "license_spdx": license_info.get("spdx_id"),
                "license_name": license_info.get("name"),
                "stars": data.get("stargazers_count"),
                "description": data.get("description"),
                "archived": bool(data.get("archived", False)),
            }
            if entry["language"] in allowed:
                catalog.append(entry)
            else:
                excluded.append(entry)
        if progress is not None:
            progress(index + 1, len(links))
        if rate_limit_seconds:
            time.sleep(rate_limit_seconds)
    return {
        "source_list": source_list,
        "source_url": source_url,
        "generated_utc": datetime.now(UTC).isoformat(),
        "language_filter": sorted(allowed),
        "total_links_found": len(links),
        "included": len(catalog),
        "excluded_other_language": len(excluded),
        "lookup_errors": len(errors),
        "catalog": sorted(catalog, key=lambda record: record["name"].lower()),
        "excluded": sorted(excluded, key=lambda record: record["name"].lower()),
        "errors": sorted(errors),
    }


def validate_catalog(catalog: dict[str, Any]) -> None:
    validate_record(catalog, "catalog.schema.json")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("readme", type=Path, help="Path to the awesome-list README to parse")
    parser.add_argument("--source-list", required=True, help="Short name for the source list")
    parser.add_argument("--source-url", required=True, help="URL of the source list")
    parser.add_argument(
        "--language",
        action="append",
        dest="languages",
        required=True,
        help="Allowed primary language (repeatable), e.g. --language Python --language JavaScript",
    )
    parser.add_argument("--out", type=Path, required=True, help="Output catalog JSON path")
    parser.add_argument("--rate-limit-seconds", type=float, default=0.05)
    args = parser.parse_args(argv)

    readme_text = args.readme.read_text(encoding="utf-8")

    def progress(done: int, total: int) -> None:
        if total and done % 50 == 0:
            print(f"[{args.source_list}] {done}/{total} processed", file=sys.stderr)

    catalog = build_catalog(
        readme_text,
        source_list=args.source_list,
        source_url=args.source_url,
        language_filter=args.languages,
        lookup=gh_api_lookup,
        rate_limit_seconds=args.rate_limit_seconds,
        progress=progress,
    )
    validate_catalog(catalog)
    args.out.write_text(json.dumps(catalog, indent=2) + "\n", encoding="utf-8")
    print(
        f"[{args.source_list}] done: {catalog['included']} matched, "
        f"{catalog['excluded_other_language']} other-language, {catalog['lookup_errors']} errors",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
