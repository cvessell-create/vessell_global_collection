"""Run bounded, source-registered research tasks without an AI service."""

from __future__ import annotations

import argparse
import asyncio
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from vessell.intake.store import DEFAULT_DATABASE, get_source_policy

from .acceptance import DEFAULT_MIN_RELEVANT_PASSAGES, DEFAULT_MINIMUM_SCORE
from .pipeline import MAX_TASK_BYTES, MAX_TASK_URLS, run_research
from .safe_fetch import validate_url

DEFAULT_REPORTS = Path.home() / ".vessell" / "reports" / "research"


def load_task(task_path: str | Path) -> dict[str, Any]:
    path = Path(task_path)
    if path.stat().st_size > MAX_TASK_BYTES:
        raise ValueError(f"Task file exceeds {MAX_TASK_BYTES} bytes.")
    content = path.read_bytes()
    if len(content) > MAX_TASK_BYTES:
        raise ValueError(f"Task file exceeds {MAX_TASK_BYTES} bytes.")
    task = json.loads(content.decode("utf-8"))
    if not isinstance(task, dict):
        raise TypeError("Task must be a JSON object.")
    name = task.get("name")
    urls = task.get("urls")
    question = task.get("question", "")
    mode = task.get("mode", "research")
    min_relevant_passages = task.get(
        "min_relevant_passages", DEFAULT_MIN_RELEVANT_PASSAGES
    )
    minimum_score = task.get("minimum_score", DEFAULT_MINIMUM_SCORE)
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Task requires a non-empty name.")
    if not isinstance(urls, list) or not 1 <= len(urls) <= MAX_TASK_URLS:
        raise ValueError(f"Task requires 1..{MAX_TASK_URLS} URLs.")
    if any(not isinstance(url, str) for url in urls):
        raise ValueError("Every task URL must be a string.")
    if not isinstance(question, str):
        raise TypeError("Task question must be a string.")
    if mode not in {"research", "connectivity"}:
        raise ValueError("Task mode must be 'research' or 'connectivity'.")
    if type(min_relevant_passages) is not int or min_relevant_passages < 1:
        raise ValueError("min_relevant_passages must be a positive integer.")
    if (
        isinstance(minimum_score, bool)
        or not isinstance(minimum_score, (int, float))
        or not 0 <= minimum_score <= 1
    ):
        raise ValueError("minimum_score must be a number between 0 and 1.")
    if mode == "research" and not question.strip():
        raise ValueError("Research mode requires a substantive research question.")
    if mode == "connectivity" and len(urls) != 1:
        raise ValueError("Connectivity mode requires exactly one URL.")
    return {
        "name": name,
        "question": question,
        "urls": urls,
        "mode": mode,
        "min_relevant_passages": min_relevant_passages,
        "minimum_score": float(minimum_score),
    }


async def execute_task(
    task_path: str | Path,
    *,
    database: str | Path = DEFAULT_DATABASE,
    output_dir: str | Path = DEFAULT_REPORTS,
) -> dict[str, object]:
    task = load_task(task_path)
    urls = [validate_url(url) for url in task["urls"]]
    # Verify all sources before any requests so mixed-approved tasks cannot partially run.
    for url in urls:
        hostname = urlsplit(url).hostname
        if hostname is None:
            raise ValueError(f"URL is missing a hostname: {url}")
        get_source_policy(database, hostname)
    return await run_research(
        task["name"],
        urls,
        question=task["question"],
        mode=task["mode"],
        min_relevant_passages=task["min_relevant_passages"],
        minimum_score=task["minimum_score"],
        database=database,
        output_dir=output_dir,
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vessell-research-pipeline")
    parser.add_argument("task", type=Path, help="JSON file containing name, question, and URLs")
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_REPORTS)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        result = asyncio.run(
            execute_task(
                args.task,
                database=args.database,
                output_dir=args.output_dir,
            )
        )
    except (OSError, RuntimeError, sqlite3.Error, TypeError, ValueError) as error:
        print(f"Vessell research task failed: {error}", file=sys.stderr)
        return 1
    summary = {
        "report_path": result["report_path"],
        "metadata_path": result["record_path"],
        "status": result["status"],
        "run_status": result["run_status"],
        "mode": result["mode"],
        "source_count": result["source_count"],
        "succeeded_count": result["succeeded_count"],
        "failed_count": result["failed_count"],
        "extracted_source_count": result["extracted_source_count"],
        "assessment": result["assessment"],
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False))
    return 0 if result["status"] in {"PROVENANCE_OK", "READY_FOR_REVIEW"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
