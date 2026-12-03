"""Parse source responses into normalized metadata records (no truth claims)."""

from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime

from defusedxml import ElementTree

from vessell.global_collection.sources import SourceConfig


class ParseError(ValueError):
    """Raised when a response body cannot be parsed as the expected format."""


@dataclass(frozen=True)
class Record:
    """Publisher-provided metadata for one lead; not independently verified."""

    source_id: str
    theater: str
    record_url: str
    title: str
    published_utc: str
    language: str
    origin: str


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text).strip()


def _gdelt_date(raw: str) -> str:
    try:
        parsed = datetime.strptime(raw, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
    except ValueError:
        return raw
    return parsed.isoformat()


def parse_gdelt(body: bytes, source: SourceConfig) -> list[Record]:
    """Parse a GDELT DOC 2.0 ArtList JSON response."""
    try:
        data = json.loads(body.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        raise ParseError(f"GDELT response is not JSON for {source.source_id}") from exc
    articles = data.get("articles", []) if isinstance(data, dict) else []
    records: list[Record] = []
    for article in articles:
        if not isinstance(article, dict):
            continue
        url = article.get("url")
        if not isinstance(url, str) or not url:
            continue
        records.append(
            Record(
                source_id=source.source_id,
                theater=source.theater,
                record_url=url,
                title=_norm(str(article.get("title", ""))),
                published_utc=_gdelt_date(str(article.get("seendate", ""))),
                language=str(article.get("language", "")),
                origin=str(article.get("domain", "")),
            )
        )
    return records


def parse_usgs(body: bytes, source: SourceConfig) -> list[Record]:
    """Parse a USGS FDSN GeoJSON event catalog response."""
    try:
        data = json.loads(body.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        raise ParseError(f"USGS response is not JSON for {source.source_id}") from exc
    features = data.get("features", []) if isinstance(data, dict) else []
    records: list[Record] = []
    for feature in features:
        if not isinstance(feature, dict):
            continue
        props = feature.get("properties")
        if not isinstance(props, dict):
            continue
        url = props.get("url")
        if not isinstance(url, str) or not url:
            continue
        when = props.get("time")
        published = (
            datetime.fromtimestamp(int(when) / 1000, tz=UTC).isoformat()
            if isinstance(when, int | float)
            else ""
        )
        records.append(
            Record(
                source_id=source.source_id,
                theater=source.theater,
                record_url=url,
                title=_norm(str(props.get("title", props.get("place", "")))),
                published_utc=published,
                language="en",
                origin="earthquake.usgs.gov",
            )
        )
    return records


def parse_feed(body: bytes, source: SourceConfig) -> list[Record]:
    """Parse RSS 2.0, Atom, or JSON Feed metadata."""
    text = body.decode("utf-8", errors="replace").lstrip()
    if text.startswith("{"):
        return _parse_jsonfeed(text, source)
    try:
        root = ElementTree.fromstring(text)
    except Exception as exc:
        raise ParseError(f"Feed is neither JSON nor XML for {source.source_id}") from exc
    records: list[Record] = []
    atom = "{http://www.w3.org/2005/Atom}"
    for item in root.iter("item"):
        link = item.findtext("link") or ""
        if link:
            records.append(
                _feed_record(source, link, item.findtext("title") or "", item.findtext("pubDate"))
            )
    for entry in root.iter(f"{atom}entry"):
        link_el = entry.find(f"{atom}link")
        link = link_el.get("href", "") if link_el is not None else ""
        if link:
            records.append(
                _feed_record(
                    source,
                    link,
                    entry.findtext(f"{atom}title") or "",
                    entry.findtext(f"{atom}updated"),
                )
            )
    return records


def _parse_jsonfeed(text: str, source: SourceConfig) -> list[Record]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ParseError(f"JSON Feed invalid for {source.source_id}") from exc
    items = data.get("items", []) if isinstance(data, dict) else []
    records: list[Record] = []
    for item in items:
        if isinstance(item, dict) and isinstance(item.get("url"), str) and item["url"]:
            records.append(
                _feed_record(
                    source,
                    str(item["url"]),
                    str(item.get("title", "")),
                    str(item.get("date_published", "")),
                )
            )
    return records


def _feed_record(source: SourceConfig, url: str, title: str, published: str | None) -> Record:
    return Record(
        source_id=source.source_id,
        theater=source.theater,
        record_url=url.strip(),
        title=_norm(title),
        published_utc=(published or "").strip(),
        language="",
        origin=source.source_id,
    )


def parse_cdx(body: bytes, source: SourceConfig) -> list[Record]:
    """Parse Common Crawl CDX NDJSON index lines (bounded index queries only)."""
    records: list[Record] = []
    for line in body.decode("utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(row, dict):
            continue
        url = row.get("url")
        if not isinstance(url, str) or not url:
            continue
        records.append(
            Record(
                source_id=source.source_id,
                theater=source.theater,
                record_url=url,
                title=_norm(str(row.get("urlkey", ""))),
                published_utc=str(row.get("timestamp", "")),
                language="",
                origin="index.commoncrawl.org",
            )
        )
    return records


def parse_reliefweb(body: bytes, source: SourceConfig) -> list[Record]:
    """Parse an official ReliefWeb API v2 reports response (data[].fields)."""
    try:
        data = json.loads(body.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        raise ParseError(f"ReliefWeb response is not JSON for {source.source_id}") from exc
    items = data.get("data", []) if isinstance(data, dict) else []
    records: list[Record] = []
    for item in items:
        fields = item.get("fields") if isinstance(item, dict) else None
        if not isinstance(fields, dict):
            continue
        url = fields.get("url")
        if not isinstance(url, str) or not url:
            continue
        date = fields.get("date")
        published = str(date.get("created", "")) if isinstance(date, dict) else ""
        language = ""
        langs = fields.get("language")
        if isinstance(langs, list) and langs and isinstance(langs[0], dict):
            language = str(langs[0].get("code", ""))
        origin = fields.get("origin")
        records.append(
            Record(
                source_id=source.source_id,
                theater=source.theater,
                record_url=url,
                title=_norm(str(fields.get("title", ""))),
                published_utc=published,
                language=language,
                origin=origin if isinstance(origin, str) and origin else "reliefweb.int",
            )
        )
    return records


def parse_response(body: bytes, source: SourceConfig) -> list[Record]:
    """Dispatch to the parser for the source kind."""
    if source.kind == "gdelt_doc":
        return parse_gdelt(body, source)
    if source.kind == "usgs_fdsn":
        return parse_usgs(body, source)
    if source.kind == "rss":
        return parse_feed(body, source)
    if source.kind == "cdx":
        return parse_cdx(body, source)
    if source.kind == "reliefweb_api":
        return parse_reliefweb(body, source)
    raise ParseError(f"No parser for source kind {source.kind!r}.")
