# Copyright 2026 Christopher R. Vessell. Licensed under the Apache License, Version 2.0. See LICENSE.
"""Open the https links in this repo's markdown files in the owner's own browser.

Scope is chosen by the owner: one file, one skill (``*SKILL*.md``), or the whole
repository. Pages open in the default browser under the owner's own session so a
human completes any sign-in or CAPTCHA; this module never solves, bypasses or
automates those challenges and never fetches page content. Link lists such as
``docs/reference-catalogs`` and ``archive`` are skipped unless named explicitly,
and a per-run limit prevents opening hundreds of tabs by accident.
"""

from __future__ import annotations

import argparse
import re
import sys
import time
import webbrowser
from collections.abc import Callable, Iterable
from pathlib import Path

LINK_RE = re.compile(r"\]\((https://[^\s)]+)\)|<(https://[^\s>]+)>")
SKIPPED_DIRS = {
    "archive",
    "reference-catalogs",
    ".git",
    ".venv",
    "node_modules",
    ".link-digest-staging",
    "models",
    "awesome-hacking",
}


def extract_urls(text: str) -> list[str]:
    seen: dict[str, None] = {}
    for match in LINK_RE.finditer(text):
        seen.setdefault((match.group(1) or match.group(2)).rstrip(".,;"), None)
    return list(seen)


def skill_files(root: Path, name: str) -> list[Path]:
    needle = name.lower()
    return sorted(p for p in root.glob("*SKILL*.md") if needle in p.name.lower())


def repo_files(root: Path) -> list[Path]:
    return sorted(
        p for p in root.rglob("*.md") if not SKIPPED_DIRS.intersection(p.relative_to(root).parts)
    )


def collect_urls(files: Iterable[Path]) -> list[str]:
    seen: dict[str, None] = {}
    for path in files:
        for url in extract_urls(path.read_text(encoding="utf-8", errors="replace")):
            seen.setdefault(url, None)
    return list(seen)


def open_urls(
    urls: list[str],
    *,
    limit: int,
    delay_seconds: float = 0.5,
    opener: Callable[[str], bool] = webbrowser.open_new_tab,
) -> list[str]:
    opened = []
    for url in urls[:limit]:
        if opener(url):
            opened.append(url)
        time.sleep(delay_seconds)
    return opened


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Open links from repo markdown in your browser.")
    parser.add_argument("files", nargs="*", type=Path, help="markdown files to open links from")
    parser.add_argument("--skill", help="open links from skill files whose name contains this text")
    parser.add_argument("--repo", action="store_true", help="use every markdown file in the repo")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--limit", type=int, default=10, help="maximum tabs to open (default 10)")
    parser.add_argument("--dry-run", action="store_true", help="list links without opening")
    args = parser.parse_args(argv)

    files = list(args.files)
    if args.skill:
        files += skill_files(args.root, args.skill)
    if args.repo:
        files += repo_files(args.root)
    if not files:
        print("No files selected: pass a file, --skill NAME or --repo.", file=sys.stderr)
        return 2

    urls = collect_urls(files)
    print(f"{len(urls)} link(s) found in {len(files)} file(s); opening up to {args.limit}.")
    if args.dry_run:
        for url in urls[: args.limit]:
            print(url)
        return 0
    opened = open_urls(urls, limit=args.limit)
    print(f"Opened {len(opened)} tab(s); {max(len(urls) - args.limit, 0)} not opened (limit).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
