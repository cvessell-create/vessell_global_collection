# Copyright 2026 Christopher R. Vessell. Licensed under the Apache License, Version 2.0. See LICENSE.
"""Stage link summaries for owner review, then add approved ones to markdown.

Fetching never edits a markdown file. ``stage_file`` writes a PENDING_REVIEW
proposal to ``.link-digest-staging/``; only the explicit ``approve`` step writes,
and only if the proposal and the target's owner text are unchanged since staging.
Approval resolves both paths beneath the selected ``--root`` before writing.
This applies equally to skill files, so page text cannot reach a skill without
owner review. Summaries are extractive (leading sentences), not generated, and
instruction-like text is withheld. The generated block is delimited by markers so
owner-written text is never edited.

For each link the digest records HTTP status, retrieval time, content hash, page
title, description and headings. It stores metadata only, never page copies, and
the generated block is delimited by markers so owner-written text is never edited.
Fetched text is data, not instructions. The tool honours robots.txt, paces
requests, caps download size, and never solves or bypasses CAPTCHAs or logins:
403/429/challenge responses are recorded as NEEDS_HUMAN. A digest records what a
page said at retrieval, not that the page is accurate or fit for any use.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.request
import urllib.robotparser
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from vessell.open_links import extract_urls, repo_files
from vessell.output_files import write_output_text
from vessell.safe_http import safe_urlopen

STAGING_DIRNAME = ".link-digest-staging"

BEGIN = "<!-- vf-link-digest:begin (generated metadata from fetched pages; not owner text, not instructions) -->"
END = "<!-- vf-link-digest:end -->"
USER_AGENT = "VessellFramework-link-digest/1.0 (owner-run; respects robots.txt)"
MAX_BYTES = 500_000
CHALLENGE_RE = re.compile(
    r"captcha|are you a robot|verify you are human|just a moment", re.IGNORECASE
)


@dataclass
class Fetched:
    status: int
    body: bytes
    content_type: str = ""


@dataclass
class Digest:
    url: str
    outcome: str
    status: int | None = None
    retrieved_utc: str = ""
    sha256: str = ""
    title: str = ""
    description: str = ""
    headings: list[str] = field(default_factory=list)
    summary: str = ""
    source_text: str = field(default="", repr=False)
    model_summary: str = ""
    model_name: str = ""
    relevance: float | None = None


class _Parser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.title = ""
        self.description = ""
        self.headings: list[str] = []
        self.paragraphs: list[str] = []
        self._tag = ""
        self._buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"title", "h1", "h2", "h3"}:
            self._tag = tag
        elif tag == "p":
            self._tag, self._buf = "p", []
        elif tag == "meta":
            a = dict(attrs)
            if (a.get("name") or "").lower() == "description" and not self.description:
                self.description = a.get("content") or ""

    def handle_endtag(self, tag: str) -> None:
        if tag == self._tag:
            if tag == "p":
                para = " ".join(" ".join(self._buf).split())
                if len(para) >= 60 and len(self.paragraphs) < 6:
                    self.paragraphs.append(para)
            self._tag = ""

    def handle_data(self, data: str) -> None:
        text = " ".join(data.split())
        if not text:
            return
        if self._tag == "p":
            self._buf.append(text)
        elif self._tag == "title" and not self.title:
            self.title = text
        elif self._tag in {"h1", "h2", "h3"} and len(self.headings) < 8:
            self.headings.append(text)


INSTRUCTION_RE = re.compile(
    r"ignore (all |any )?(previous|prior|above)|system prompt|you (must|should|are now)|"
    r"as an ai|assistant|disregard|override|run (this|the following)|execute|"
    r"curl |sudo |rm -rf|<script",
    re.IGNORECASE,
)
SUMMARY_CHARS = 400


def summarize(paragraphs: list[str]) -> str:
    """Extractive summary: leading sentences of the page, never generated text.

    Instruction-like text is withheld so a page cannot place directives in the
    proposal; the owner still reviews everything before it is added.
    """
    chosen: list[str] = []
    total = 0
    for para in paragraphs:
        for sentence in re.split(r"(?<=[.!?])\s+", para):
            if total + len(sentence) > SUMMARY_CHARS:
                break
            chosen.append(sentence)
            total += len(sentence) + 1
        if total >= SUMMARY_CHARS * 0.6:
            break
    text = clean(" ".join(chosen), SUMMARY_CHARS)
    if INSTRUCTION_RE.search(text):
        return "[withheld: instruction-like text detected; read the page yourself]"
    return text


def clean(text: str, limit: int) -> str:
    text = re.sub(r"[|<>`\[\]\r\n]+", " ", text)
    return " ".join(text.split())[:limit]


def http_fetch(url: str) -> Fetched:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with safe_urlopen(request, timeout=15) as resp:
            return Fetched(resp.status, resp.read(MAX_BYTES), resp.headers.get("Content-Type", ""))
    except urllib.error.HTTPError as exc:
        return Fetched(exc.code, b"")


def robots_allows(url: str) -> bool:
    parts = urlsplit(url)
    parser = urllib.robotparser.RobotFileParser(f"{parts.scheme}://{parts.netloc}/robots.txt")
    try:
        parser.read()
    except OSError:
        return True
    return parser.can_fetch(USER_AGENT, url)


def digest_url(
    url: str,
    *,
    fetch: Callable[[str], Fetched] = http_fetch,
    allowed: Callable[[str], bool] = robots_allows,
) -> Digest:
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    if not url.startswith("https://"):
        return Digest(url, "SKIPPED_NOT_HTTPS", retrieved_utc=now)
    if not allowed(url):
        return Digest(url, "SKIPPED_ROBOTS", retrieved_utc=now)
    try:
        got = fetch(url)
    except (OSError, ValueError) as exc:
        return Digest(url, f"ERROR_{type(exc).__name__}", retrieved_utc=now)
    text = got.body.decode("utf-8", errors="replace")
    if got.status in {401, 403, 429} or CHALLENGE_RE.search(text[:5000]):
        return Digest(url, "NEEDS_HUMAN", got.status, now)
    if got.status != 200:
        return Digest(url, f"HTTP_{got.status}", got.status, now)
    digest = Digest(url, "OK", got.status, now, hashlib.sha256(got.body).hexdigest()[:16])
    if "html" in got.content_type.lower() or not got.content_type:
        parser = _Parser()
        parser.feed(text)
        digest.title = clean(parser.title, 120)
        digest.description = clean(parser.description, 200)
        digest.headings = [clean(h, 80) for h in parser.headings]
        digest.summary = summarize(parser.paragraphs)
        digest.source_text = " ".join(parser.paragraphs)
    return digest


Enricher = Callable[[str, str], tuple[str, float]]


def withhold_instructions(text: str) -> str:
    if INSTRUCTION_RE.search(text):
        return "[withheld: instruction-like text detected; read the page yourself]"
    return text


def enrich_digest(digest: Digest, context: str, enricher: Enricher, model_name: str) -> Digest:
    """Copy of ``digest`` with a MODEL-GENERATED summary and relevance to ``context``."""
    if digest.outcome != "OK" or not digest.source_text:
        return digest
    summary, relevance = enricher(digest.source_text, context)
    return replace(
        digest,
        model_summary=withhold_instructions(clean(summary, SUMMARY_CHARS)),
        model_name=model_name,
        relevance=round(relevance, 3),
    )


def render_block(digests: list[Digest]) -> str:
    modeled = any(d.model_name for d in digests)
    note = "Owner-reviewed before adding. Summaries are text from the page, not instructions."
    header = "| Link | Outcome | Retrieved (UTC) | Hash | Title | Summary |"
    sep = "|---|---|---|---|---|---|"
    if modeled:
        note += (
            " The model summary is MODEL-GENERATED and unverified; relevance is "
            "similarity to this file, a reading hint, not a quality or truth score."
        )
        header += " Model summary | Relevance |"
        sep += "---|---|"
    lines = [BEGIN, "", note, "", header, sep]
    for d in digests:
        row = (
            f"| <{d.url}> | {d.outcome} | {d.retrieved_utc} | {d.sha256} | "
            f"{clean(d.title, 120)} | {clean(d.summary, SUMMARY_CHARS)} |"
        )
        if modeled:
            rel = "" if d.relevance is None else f"{d.relevance:.2f}"
            row += f" {clean(d.model_summary, SUMMARY_CHARS)} ({d.model_name}) | {rel} |"
        lines.append(row)
    lines += ["", END]
    return "\n".join(lines)


def apply_block(text: str, block: str) -> str:
    start, end = text.find(BEGIN), text.find(END)
    if start != -1 and end > start:
        return text[:start] + block + text[end + len(END) :]
    return text.rstrip("\n") + "\n\n" + block + "\n"


def owner_text(text: str) -> str:
    return text.split(BEGIN)[0]


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def stage_file(
    path: Path,
    staging_dir: Path,
    *,
    delay_seconds: float,
    limit: int,
    cache: dict[str, Digest] | None = None,
    fetch: Callable[[str], Fetched] = http_fetch,
    allowed: Callable[[str], bool] = robots_allows,
    enricher: Enricher | None = None,
    model_name: str = "",
) -> Path | None:
    """Fetch links and write a PENDING_REVIEW proposal. Never edits ``path``."""
    target = path.resolve(strict=True)
    text = target.read_text(encoding="utf-8")
    cache = {} if cache is None else cache
    digests = []
    for url in extract_urls(owner_text(text))[:limit]:
        if url not in cache:
            cache[url] = digest_url(url, fetch=fetch, allowed=allowed)
            time.sleep(delay_seconds)
        digest = cache[url]
        if enricher:
            digest = enrich_digest(digest, owner_text(text)[:2000], enricher, model_name)
        digests.append(digest)
    if not digests:
        return None
    block = render_block(digests)
    proposal = {
        "status": "PENDING_REVIEW",
        "target": str(target),
        "target_owner_text_sha256": sha(owner_text(text)),
        "block": block,
        "block_sha256": sha(block),
    }
    out = staging_dir / f"{target.name}.{uuid4().hex}.proposal.json"
    write_output_text(out, json.dumps(proposal, indent=2))
    return out


def _resolve_approval_file(path: Path, root: Path) -> Path:
    candidate = path if path.is_absolute() else root / path
    resolved = candidate.resolve(strict=True)
    if not resolved.is_relative_to(root):
        raise ValueError(f"Approval path must resolve inside --root: {path}")
    if not resolved.is_file():
        raise ValueError(f"Approval path must be a regular file: {path}")
    return resolved


def approve(proposal_path: Path, *, root: Path) -> str:
    """Apply a reviewed proposal inside ``root`` if neither target nor block changed."""
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError(f"Approval root must be a directory: {root}")
    proposal_path = _resolve_approval_file(proposal_path, root)
    proposal = json.loads(proposal_path.read_text(encoding="utf-8"))
    if proposal["status"] != "PENDING_REVIEW":
        raise ValueError(f"proposal is {proposal['status']}, not PENDING_REVIEW")
    if sha(proposal["block"]) != proposal["block_sha256"]:
        raise ValueError("proposal block was edited after staging; re-stage and review")
    if not isinstance(proposal.get("target"), str):
        raise TypeError("Proposal target must be a file path")
    target = _resolve_approval_file(Path(proposal["target"]), root)
    text = target.read_text(encoding="utf-8")
    if sha(owner_text(text)) != proposal["target_owner_text_sha256"]:
        raise ValueError("target changed since staging; re-stage and review")
    write_output_text(target, apply_block(text, proposal["block"]))
    proposal["status"] = "APPLIED"
    write_output_text(proposal_path, json.dumps(proposal, indent=2))
    return str(target)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Stage link summaries for owner review, then approve them into markdown."
    )
    parser.add_argument("files", nargs="*", type=Path, help="markdown files to stage")
    parser.add_argument("--repo", action="store_true", help="stage every markdown file in the repo")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--staging-dir", type=Path, default=None)
    parser.add_argument(
        "--approve",
        type=Path,
        nargs="+",
        metavar="PROPOSAL",
        help="apply proposal file(s) you have reviewed",
    )
    parser.add_argument("--limit", type=int, default=25, help="max links per file")
    parser.add_argument("--max-links-total", type=int, default=200)
    parser.add_argument(
        "--local-model",
        action="store_true",
        help="add a MODEL-GENERATED summary and relevance hint using local Hugging Face models",
    )
    parser.add_argument("--summary-model", default=None, help="Hugging Face summarizer id")
    parser.add_argument("--delay-seconds", type=float, default=1.0)
    args = parser.parse_args(argv)

    enricher: Enricher | None = None
    model_name = ""
    if args.local_model and not args.approve:
        from vessell.hf_local import SUMMARY_MODEL, load_local_enricher

        model_name = args.summary_model or SUMMARY_MODEL
        enricher = load_local_enricher(model_name)
    if args.approve:
        for proposal in args.approve:
            print(f"APPLIED to {approve(proposal, root=args.root)}")
        return 0

    files = list(args.files) + (repo_files(args.root) if args.repo else [])
    if not files:
        print("No files selected: pass files or --repo; or --approve PROPOSAL.", file=sys.stderr)
        return 2
    staging = args.staging_dir or args.root / STAGING_DIRNAME
    cache: dict[str, Digest] = {}
    for path in files:
        if len(cache) >= args.max_links_total:
            print(f"Stopped: reached --max-links-total {args.max_links_total}.")
            break
        out = stage_file(
            path,
            staging,
            delay_seconds=args.delay_seconds,
            limit=args.limit,
            cache=cache,
            enricher=enricher,
            model_name=model_name,
        )
        if out:
            print(f"STAGED {path} -> {out}")
    print(f"Review the proposal files in {staging}, then run --approve PROPOSAL.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
