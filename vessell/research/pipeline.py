"""Page-aware evidence storage and citation-preserving extractive briefs."""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol
from urllib.parse import quote, urlsplit

from bs4 import BeautifulSoup
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from vessell.intake.store import (
    DEFAULT_DATABASE,
    database_connection,
    get_source_policy,
    store_document,
)

from .acceptance import (
    DEFAULT_MIN_RELEVANT_PASSAGES,
    DEFAULT_MINIMUM_SCORE,
    ResearchAssessment,
    assess_research,
)
from .quality import rank_passages, split_passages, terms
from .safe_fetch import FetchError, FetchResult, SafeFetcher, validate_url

MAX_PDF_PAGES = 500
MAX_PAGE_CHARS = 100_000
MAX_TOTAL_CHARS = 1_000_000
MAX_TASK_URLS = 10
MAX_TASK_BYTES = 16_384
MAX_PASSAGES_PER_SOURCE = 3
MAX_PASSAGE_CHARS = 600


class ExtractionError(ValueError):
    """Raised when a supported document cannot be extracted within limits."""


class ResearchFetcher(Protocol):
    async def fetch(self, url: str) -> FetchResult: ...


@dataclass(frozen=True)
class ExtractedPage:
    locator: str
    page_number: int | None
    text: str
    ocr_required: bool = False


@dataclass(frozen=True)
class ExtractedDocument:
    title: str
    pages: tuple[ExtractedPage, ...]
    method: str

    @property
    def text(self) -> str:
        return "\n\n".join(page.text for page in self.pages if page.text)


def now_utc() -> str:
    return datetime.now(UTC).isoformat()


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def extract_html(raw: bytes, url: str) -> ExtractedDocument:
    soup = BeautifulSoup(raw, "html.parser")
    title = clean(soup.title.get_text(" ", strip=True)) if soup.title else url
    for element in soup(
        [
            "script",
            "style",
            "nav",
            "footer",
            "header",
            "aside",
            "noscript",
            "form",
            "template",
            "svg",
            "iframe",
        ]
    ):
        element.decompose()
    for element in soup.select(
        "[role='navigation'], [role='banner'], .sidebar, .menu, .breadcrumb, "
        ".site-header, .site-footer"
    ):
        element.decompose()
    main = soup.select_one("main") or soup.select_one("article")
    text = clean((main or soup.body or soup).get_text(" ", strip=True))
    if len(text) > MAX_PAGE_CHARS:
        raise ExtractionError(f"HTML extracted text exceeds {MAX_PAGE_CHARS} characters.")
    return ExtractedDocument(
        title=title[:500] or url,
        pages=(ExtractedPage("document", None, text),),
        method="html-visible-text",
    )


def extract_pdf(raw: bytes, url: str) -> ExtractedDocument:
    try:
        reader = PdfReader(io.BytesIO(raw), strict=True)
    except PdfReadError as error:
        raise ExtractionError(f"PDF parse failed: {error}") from error
    if reader.is_encrypted:
        raise ExtractionError("Encrypted PDFs are not supported.")
    if len(reader.pages) > MAX_PDF_PAGES:
        raise ExtractionError(f"PDF exceeds the {MAX_PDF_PAGES}-page limit.")
    if not reader.pages:
        raise ExtractionError("PDF contains no pages.")
    metadata_title = (
        clean(str(reader.metadata.title)) if reader.metadata and reader.metadata.title else ""
    )
    title = metadata_title[:500] or Path(urlsplit(url).path).name or url
    pages: list[ExtractedPage] = []
    total_chars = 0
    for number, page in enumerate(reader.pages, start=1):
        text = clean(page.extract_text() or "")
        if len(text) > MAX_PAGE_CHARS:
            raise ExtractionError(
                f"PDF page {number} exceeds the {MAX_PAGE_CHARS}-character limit."
            )
        total_chars += len(text)
        if total_chars > MAX_TOTAL_CHARS:
            raise ExtractionError(f"PDF extracted text exceeds {MAX_TOTAL_CHARS} characters.")
        pages.append(
            ExtractedPage(
                locator=f"page-{number}",
                page_number=number,
                text=text,
                ocr_required=not bool(text),
            )
        )
    return ExtractedDocument(title, tuple(pages), "pypdf-text-layer")


def extract_document(result: FetchResult) -> ExtractedDocument:
    if result.content_type in {"text/html", "application/xhtml+xml"}:
        return extract_html(result.body, result.final_url)
    if result.content_type == "application/pdf":
        return extract_pdf(result.body, result.final_url)
    if result.content_type == "text/plain":
        text = result.body.decode("utf-8", errors="replace")
        if len(text) > MAX_PAGE_CHARS:
            raise ExtractionError(f"Text exceeds the {MAX_PAGE_CHARS}-character limit.")
        return ExtractedDocument(
            Path(urlsplit(result.final_url).path).name or result.final_url,
            (ExtractedPage("document", None, clean(text)),),
            "plain-text",
        )
    raise ExtractionError(f"Unsupported document type: {result.content_type}")


class ResearchStore:
    """Use the existing local evidence database and add task/report history."""

    def __init__(self, database: str | Path = DEFAULT_DATABASE) -> None:
        self.database = Path(database).expanduser()
        with database_connection(self.database) as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS research_pipeline_runs (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    question TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('COMPLETED', 'PARTIAL', 'FAILED')),
                    started_at TEXT NOT NULL,
                    completed_at TEXT NOT NULL,
                    report_path TEXT NOT NULL,
                    record_path TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS research_pipeline_sources (
                    run_id TEXT NOT NULL REFERENCES research_pipeline_runs(id),
                    ordinal INTEGER NOT NULL,
                    requested_url TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN (
                        'STORED', 'FETCH_FAILED', 'EXTRACTION_FAILED', 'INTEGRITY_FAILED'
                    )),
                    document_id TEXT REFERENCES research_documents(id),
                    error TEXT,
                    PRIMARY KEY(run_id, ordinal)
                );
                """
            )

    def store_source(
        self,
        result: FetchResult,
        document: ExtractedDocument | None,
    ) -> dict[str, object]:
        policy = get_source_policy(self.database, urlsplit(result.final_url).hostname or "")
        if digest(result.body) != result.sha256:
            raise ValueError("Fetched body does not match the reported SHA-256.")
        page_records = [
            {
                "locator": page.locator,
                "page_number": page.page_number,
                "text": page.text,
                "ocr_required": page.ocr_required,
            }
            for page in (document.pages if document is not None else ())
        ]
        return store_document(
            self.database,
            source_domain=str(policy["domain"]),
            requested_url=result.requested_url,
            final_url=result.final_url,
            http_status=result.status,
            content_type=result.content_type,
            content_sha256=result.sha256,
            raw_content=result.body,
            extracted_text=document.text if document is not None else "",
            source_tier=result.source_tier,
            title=document.title if document is not None else result.final_url,
            fetched_at=result.fetched_at,
            pages=page_records,
        )

    def store_run(
        self,
        *,
        run_id: str,
        name: str,
        question: str,
        status: str,
        started_at: str,
        completed_at: str,
        report_path: Path,
        record_path: Path,
        sources: Sequence[dict[str, object]],
    ) -> None:
        source_rows: list[tuple[str, int, str, str, object, object]] = []
        for source in sources:
            ordinal = source.get("ordinal")
            if type(ordinal) is not int:
                raise ValueError("Research source ordinal must be an integer.")
            source_rows.append(
                (
                    run_id,
                    ordinal,
                    str(source["url"]),
                    str(source["status"]),
                    source.get("document_id"),
                    source.get("error"),
                )
            )
        with database_connection(self.database) as connection:
            connection.execute(
                """INSERT INTO research_pipeline_runs
                   (id, name, question, status, started_at, completed_at, report_path, record_path)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    run_id,
                    name,
                    question,
                    status,
                    started_at,
                    completed_at,
                    str(report_path),
                    str(record_path),
                ),
            )
            connection.executemany(
                """INSERT INTO research_pipeline_sources
                   (run_id, ordinal, requested_url, status, document_id, error)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                source_rows,
            )


def create_research_brief(
    name: str,
    question: str,
    sources: Sequence[dict[str, object]],
    *,
    mode: str = "research",
    assessment: ResearchAssessment | None = None,
    outcome_status: str | None = None,
    minimum_score: float = DEFAULT_MINIMUM_SCORE,
) -> tuple[str, list[dict[str, object]]]:
    if mode not in {"research", "connectivity"}:
        raise ValueError("mode must be either 'research' or 'connectivity'.")
    selected: list[dict[str, object]] = []
    candidate_sources: dict[str, list[dict[str, str]]] = {}
    if mode == "research":
        candidates: list[str] = []
        for source in sources:
            if source.get("extraction_status") != "EXTRACTION_OK":
                continue
            pages = source.get("pages", [])
            if not isinstance(pages, list):
                continue
            for page in pages:
                if not isinstance(page, dict):
                    continue
                page_text = str(page.get("text", ""))
                locator = (
                    f"p. {page['page_number']}"
                    if page.get("page_number") is not None
                    else "document"
                )
                source_ref = str(source.get("source_ref", "S?"))
                for passage in split_passages(page_text):
                    candidates.append(passage)
                    candidate_sources.setdefault(passage, []).append(
                        {"source_ref": source_ref, "locator": locator}
                    )
        ranked = rank_passages(
            question or name, candidates, minimum_score=minimum_score
        )
        used_per_source: dict[str, int] = {}
        for candidate in ranked:
            for reference in candidate_sources.get(candidate.text, []):
                source_ref = reference["source_ref"]
                if used_per_source.get(source_ref, 0) >= MAX_PASSAGES_PER_SOURCE:
                    continue
                selected.append(
                    {
                        "source_ref": source_ref,
                        "citation": f"[{source_ref}, {reference['locator']}]",
                        "text": candidate.text,
                        "score": candidate.score,
                        "lexical_match_count": len(
                            terms(question or name) & terms(candidate.text)
                        ),
                    }
                )
                used_per_source[source_ref] = used_per_source.get(source_ref, 0) + 1
    result_status = outcome_status or (
        assessment.status if assessment is not None else "NOT_ASSESSED"
    )
    lines = [
        f"# Research brief: {_escape_markdown(name)}",
        "",
        f"**Outcome:** {result_status}",
        "**Claim verification:** NOT_PERFORMED",
        "**Human review:** PENDING",
        f"**Research question:** {_escape_markdown(question or name)}",
        "",
    ]
    if mode == "connectivity":
        lines.extend(
            [
                (
                    "Connectivity mode checks retrieval, non-empty extraction, and recorded provenance. "
                    "Relevance is NOT_ASSESSED."
                ),
                "",
            ]
        )
    else:
        lines.extend(
            [
                (
                    "Passages are selected by inspectable lexical overlap only; "
                    "this is not semantic understanding or claim verification."
                ),
                "",
                "## Evidence assessment",
                "",
                (
                    f"Relevant passages: {assessment.relevant_passages}; "
                    f"best score: {assessment.best_score:.3f}"
                    if assessment is not None
                    else "Relevant passages: NOT_ASSESSED"
                ),
            ]
        )
        if assessment is not None:
            lines.extend(f"- {_escape_markdown(reason)}" for reason in assessment.reasons)
        lines.extend(["", "## Selected passages", ""])
        if not selected:
            lines.extend(["No passages met the lexical relevance threshold.", ""])
        else:
            for selected_passage in selected:
                passage_text = str(selected_passage["text"])
                if len(passage_text) > MAX_PASSAGE_CHARS:
                    passage_text = passage_text[:MAX_PASSAGE_CHARS].rstrip() + "... [truncated]"
                    selected_passage["text"] = passage_text
                lines.append(
                    f"- {_escape_markdown(passage_text)} "
                    f"(score {selected_passage['score']:.3f}) "
                    f"{selected_passage['citation']}"
                )
            lines.append("")
    lines.extend(["## Sources", ""])
    for source in sources:
        source_ref = str(source.get("source_ref", "S?"))
        lines.append(
            f"- [{source_ref}](<{_markdown_link_target(str(source.get('url', '')))}>) "
            f"{_escape_markdown(str(source.get('title', 'Untitled')))} — "
            f"fetch `{source.get('fetch_status', 'NOT_RUN')}`, "
            f"extraction `{source.get('extraction_status', 'NOT_RUN')}`, "
            f"provenance `{source.get('provenance_status', 'NOT_RUN')}`"
        )
        if source.get("sha256"):
            lines.append(
                f"  SHA-256 `{source['sha256']}`; retrieved {source.get('fetched_at')}; "
                "source claims UNVERIFIED."
            )
        if source.get("error"):
            lines.append(f"  {_escape_markdown(str(source['error']))}")
    lines.extend(
        [
            "",
            "A successful fingerprint identifies retrieved bytes; it does not establish that the source's claims are true.",
            "",
        ]
    )
    return "\n".join(lines), selected


def _escape_markdown(value: str) -> str:
    return re.sub(r"([\\`*_{}\[\]<>&|])", r"\\\1", value)


def _markdown_link_target(url: str) -> str:
    return quote(url, safe=":/?#[]@!$&'()*+,;=%")


def _safe_name(value: str) -> str:
    name = re.sub(r"[^a-zA-Z0-9_-]+", "_", value).strip("_")
    return name[:70] or "research"


def _report_paths(output_dir: Path, name: str) -> tuple[Path, Path, int]:
    output_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    stem = _safe_name(name)
    for number in range(1, 100_001):
        report_path = output_dir / f"{stem}_{number}.md"
        record_path = output_dir / f"{stem}_{number}.json"
        if not report_path.exists() and not record_path.exists():
            return report_path, record_path, number
    raise OSError("Unable to allocate a unique research report filename.")


def _write_private_text(output_dir: Path, path: Path, content: str) -> None:
    resolved_dir = output_dir.resolve()
    resolved_path = path.resolve()
    if resolved_path.parent != resolved_dir:
        raise ValueError("Report path must remain directly inside the selected output directory.")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(resolved_path, flags, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", errors="strict") as stream:
        stream.write(content)


def _execution_source_record(source: dict[str, object]) -> dict[str, object]:
    result = {key: value for key, value in source.items() if key != "pages"}
    page_data = source.get("pages")
    pages = page_data if isinstance(page_data, list) else []
    result["page_count"] = len(pages)
    result["ocr_required_pages"] = [
        page["page_number"] for page in pages if isinstance(page, dict) and page.get("ocr_required")
    ]
    return result


async def run_research(
    name: str,
    urls: Sequence[str],
    *,
    question: str = "",
    mode: str = "research",
    min_relevant_passages: int = DEFAULT_MIN_RELEVANT_PASSAGES,
    minimum_score: float = DEFAULT_MINIMUM_SCORE,
    database: str | Path = DEFAULT_DATABASE,
    output_dir: str | Path | None = None,
    fetcher: ResearchFetcher | None = None,
) -> dict[str, object]:
    if not isinstance(name, str) or not name.strip() or len(name) > 120:
        raise ValueError("Research task name must be 1..120 characters.")
    if not isinstance(question, str) or len(question) > 500:
        raise ValueError("Research question must be at most 500 characters.")
    if not urls or len(urls) > MAX_TASK_URLS:
        raise ValueError(f"Task must contain between 1 and {MAX_TASK_URLS} URLs.")
    if mode not in {"research", "connectivity"}:
        raise ValueError("mode must be either 'research' or 'connectivity'.")
    if mode == "connectivity" and len(urls) != 1:
        raise ValueError("Connectivity mode accepts exactly one URL.")
    if mode == "research" and not question.strip():
        raise ValueError("Research mode requires a substantive research question.")
    if type(min_relevant_passages) is not int or min_relevant_passages < 1:
        raise ValueError("min_relevant_passages must be a positive integer.")
    if (
        isinstance(minimum_score, bool)
        or not isinstance(minimum_score, (int, float))
        or not 0 <= minimum_score <= 1
    ):
        raise ValueError("minimum_score must be a number between 0 and 1.")
    checked_urls = [validate_url(url) for url in urls]
    if len(set(checked_urls)) != len(checked_urls):
        raise ValueError("Task contains duplicate URLs.")

    database_path = Path(database).expanduser()
    store = ResearchStore(database_path)
    for url in checked_urls:
        host = urlsplit(url).hostname
        if host is None:
            raise ValueError(f"URL is missing a hostname: {url}")
        get_source_policy(database_path, host)

    selected_fetcher: ResearchFetcher = fetcher or SafeFetcher(database_path)
    target_dir = (
        Path(output_dir).expanduser()
        if output_dir is not None
        else Path.home() / ".vessell" / "reports" / "research"
    )
    report_path, record_path, sequence = _report_paths(target_dir, name.strip())
    run_id = str(uuid.uuid4())
    started_at = now_utc()
    source_records: list[dict[str, object]] = []
    for ordinal, url in enumerate(checked_urls, start=1):
        source_ref = f"S{ordinal}"
        try:
            fetched = await selected_fetcher.fetch(url)
        except (FetchError, OSError, TimeoutError, ValueError) as error:
            source_records.append(
                {
                    "ordinal": ordinal,
                    "source_ref": source_ref,
                    "url": url,
                    "status": "FETCH_FAILED",
                    "fetch_status": "FETCH_FAILED",
                    "extraction_status": "NOT_RUN",
                    "provenance_status": "NOT_RUN",
                    "quality_status": "NOT_ASSESSED",
                    "error": f"{type(error).__name__}: {error}",
                }
            )
            continue
        if digest(fetched.body) != fetched.sha256:
            source_records.append(
                {
                    "ordinal": ordinal,
                    "source_ref": source_ref,
                    "url": fetched.final_url,
                    "status": "INTEGRITY_FAILED",
                    "fetch_status": "FETCH_OK",
                    "extraction_status": "NOT_RUN",
                    "provenance_status": "PROVENANCE_FAILED",
                    "quality_status": "NOT_ASSESSED",
                    "error": "Fetched body does not match the reported SHA-256.",
                }
            )
            continue
        try:
            extracted = extract_document(fetched)
        except (ExtractionError, PdfReadError, ValueError) as error:
            stored = store.store_source(fetched, None)
            source_records.append(
                {
                    "ordinal": ordinal,
                    "source_ref": source_ref,
                    "url": fetched.final_url,
                    "status": "EXTRACTION_FAILED",
                    "fetch_status": "FETCH_OK",
                    "extraction_status": "EXTRACTION_FAILED",
                    "provenance_status": "PROVENANCE_OK",
                    "quality_status": "NOT_ASSESSED",
                    "document_id": stored["id"],
                    "title": fetched.final_url,
                    "content_type": fetched.content_type,
                    "sha256": fetched.sha256,
                    "fetched_at": fetched.fetched_at,
                    "source_tier": fetched.source_tier,
                    "error": f"{type(error).__name__}: {error}",
                }
            )
            continue
        stored = store.store_source(fetched, extracted)
        extraction_ok = bool(extracted.text.strip())
        pages = [
            {
                "locator": page.locator,
                "page_number": page.page_number,
                "text": page.text,
                "text_sha256": digest(page.text.encode("utf-8")),
                "ocr_required": page.ocr_required,
            }
            for page in extracted.pages
        ]
        source_records.append(
            {
                "ordinal": ordinal,
                "source_ref": source_ref,
                "url": fetched.final_url,
                "status": "STORED" if extraction_ok else "EXTRACTION_FAILED",
                "fetch_status": "FETCH_OK",
                "extraction_status": "EXTRACTION_OK" if extraction_ok else "EXTRACTION_FAILED",
                "provenance_status": "PROVENANCE_OK",
                "quality_status": "NOT_ASSESSED",
                "document_id": stored["id"],
                "title": extracted.title,
                "content_type": fetched.content_type,
                "sha256": fetched.sha256,
                "fetched_at": fetched.fetched_at,
                "source_tier": fetched.source_tier,
                "extraction_method": extracted.method,
                "pages": pages,
                **(
                    {}
                    if extraction_ok
                    else {"error": "Document extraction produced no usable text."}
                ),
            }
        )

    fetch_ok = sum(source.get("fetch_status") == "FETCH_OK" for source in source_records)
    extraction_ok_count = sum(
        source.get("extraction_status") == "EXTRACTION_OK" for source in source_records
    )
    provenance_ok = sum(
        source.get("provenance_status") == "PROVENANCE_OK" for source in source_records
    )
    extracted_texts: list[str] = []
    for source in source_records:
        source_pages = source.get("pages")
        if (
            source.get("extraction_status") != "EXTRACTION_OK"
            or not isinstance(source_pages, list)
        ):
            continue
        extracted_texts.extend(
            str(page.get("text", "")) for page in source_pages if isinstance(page, dict)
        )
    assessment = (
        assess_research(
            question,
            extracted_texts,
            min_relevant_passages=min_relevant_passages,
            minimum_score=minimum_score,
        )
        if mode == "research"
        else None
    )
    for source in source_records:
        if source.get("extraction_status") != "EXTRACTION_OK":
            continue
        source["quality_status"] = (
            assessment.status if assessment is not None else "NOT_APPLICABLE"
        )
    if fetch_ok == 0:
        outcome_status = "FETCH_FAILED"
    elif provenance_ok != len(source_records):
        outcome_status = "PROVENANCE_FAILED"
    elif extraction_ok_count == 0:
        outcome_status = "EXTRACTION_FAILED"
    elif mode == "connectivity":
        outcome_status = "PROVENANCE_OK"
    else:
        if assessment is None:
            raise RuntimeError("Research assessment was not produced for research mode.")
        outcome_status = assessment.status
    succeeded = sum(
        source.get("extraction_status") == "EXTRACTION_OK"
        and source.get("provenance_status") == "PROVENANCE_OK"
        for source in source_records
    )
    failed = len(source_records) - succeeded
    run_status = "FAILED" if succeeded == 0 else "PARTIAL" if failed else "COMPLETED"
    report, passages = create_research_brief(
        name.strip(),
        question,
        source_records,
        mode=mode,
        assessment=assessment,
        outcome_status=outcome_status,
        minimum_score=minimum_score,
    )
    completed_at = now_utc()
    execution_record: dict[str, object] = {
        "schema_version": 1,
        "run_id": run_id,
        "task_name": name.strip(),
        "question": question,
        "mode": mode,
        "status": outcome_status,
        "run_status": run_status,
        "fetch_status": "FETCH_OK" if fetch_ok == len(source_records) else (
            "FETCH_FAILED" if fetch_ok == 0 else "PARTIAL"
        ),
        "extraction_status": "EXTRACTION_OK" if extraction_ok_count == len(source_records) else (
            "EXTRACTION_FAILED" if extraction_ok_count == 0 else "PARTIAL"
        ),
        "provenance_status": "PROVENANCE_OK" if provenance_ok == len(source_records) else (
            "PROVENANCE_FAILED" if provenance_ok == 0 else "PARTIAL"
        ),
        "started_at": started_at,
        "completed_at": completed_at,
        "report_number": sequence,
        "report_path": str(report_path),
        "record_path": str(record_path),
        "source_count": len(source_records),
        "succeeded_count": succeeded,
        "failed_count": failed,
        "extracted_source_count": extraction_ok_count,
        "passages": passages,
        "assessment": (
            {
                "status": assessment.status,
                "relevant_passages": assessment.relevant_passages,
                "best_score": assessment.best_score,
                "minimum_relevant_passages": min_relevant_passages,
                "minimum_score": minimum_score,
                "reasons": assessment.reasons,
            }
            if assessment is not None
            else {"status": "NOT_APPLICABLE"}
        ),
        "sources": [_execution_source_record(source) for source in source_records],
        "human_review": "PENDING",
        "ai_generation": "NOT_USED; extractive brief only",
    }
    _write_private_text(target_dir, report_path, report)
    _write_private_text(
        target_dir,
        record_path,
        json.dumps(execution_record, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
    )
    store.store_run(
        run_id=run_id,
        name=name.strip(),
        question=question,
        status=run_status,
        started_at=started_at,
        completed_at=completed_at,
        report_path=report_path,
        record_path=record_path,
        sources=source_records,
    )
    execution_record["report_path"] = str(report_path)
    return execution_record
