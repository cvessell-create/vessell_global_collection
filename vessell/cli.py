# Copyright 2026 Christopher R. Vessell. Licensed under the Apache License, Version 2.0. See LICENSE.
"""Small command-line surface for validating framework records."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

from .creator.context import build_context
from .creator.finish import finish_task
from .intake.store import (
    DEFAULT_DATABASE,
    REVIEW_STATES,
    SOURCE_TIERS,
    list_decisions,
    list_sources,
    register_source,
    remember_decision,
    review_decision,
    review_document,
    search_documents,
)
from .intake.web import fetch_document
from .task_workflow import (
    build_repository_context,
    build_repository_graph,
    build_task_plan,
    load_task_definition,
    report_task,
    verify_task,
)
from .validation import validate_record


def _legacy_validate(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="vf")
    parser.add_argument("record", type=Path)
    parser.add_argument("--schema", default="case.schema.json")
    args = parser.parse_args(argv)
    try:
        with args.record.open("r", encoding="utf-8") as file:
            record = json.load(file)
        validate_record(record, args.schema)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"VALIDATION FAILED: {error}")
        return 1
    except RuntimeError as error:
        print(f"VALIDATION UNAVAILABLE: {error}")
        return 2
    print(f"VALIDATION PASSED: {args.record}")
    return 0


def _write_or_print(text: str, output: Path | None) -> None:
    if output is None:
        print(text, end="")
        return
    with output.open("x", encoding="utf-8") as file:
        file.write(text)


def _write_json(value: dict[str, Any], output: Path | None) -> None:
    _write_or_print(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n", output)


def _read_json_object(path: Path, *, max_bytes: int = 16_384) -> dict[str, Any]:
    content = path.read_bytes()
    if len(content) > max_bytes:
        raise ValueError(f"JSON input exceeds the {max_bytes}-byte limit: {path}")
    value = json.loads(content.decode("utf-8"))
    if not isinstance(value, dict):
        raise TypeError(f"JSON input must be an object: {path}")
    return value


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vessell")
    commands = parser.add_subparsers(dest="command", required=True)

    scan = commands.add_parser("scan", help="discover repository files and project markers")
    scan.add_argument("root", nargs="?", type=Path, default=Path("."))
    scan.add_argument("--max-files", type=int, default=10_000)
    scan.add_argument(
        "--graph",
        action="store_true",
        help="include static source dependency and explicit documentation-reference edges",
    )
    scan.add_argument("--output", type=Path)

    plan = commands.add_parser("plan", help="validate a task and produce a repository-aware plan")
    plan.add_argument("task", type=Path)
    plan.add_argument("--root", type=Path, default=Path("."))
    plan.add_argument("--max-files", type=int, default=10_000)
    plan.add_argument("--command-registry", type=Path)
    plan.add_argument("--output", type=Path)

    verify = commands.add_parser("verify", help="check outputs and optionally run a test command")
    verify.add_argument("task", type=Path)
    verify.add_argument("--root", type=Path, default=Path("."))
    verify.add_argument("--evidence", action="append", default=[])
    verify.add_argument(
        "--changed-file",
        action="append",
        default=[],
        help="record a caller-reported changed file in the verification artifact",
    )
    verify.add_argument("--timeout", type=float, default=120)
    verify.add_argument("--command-registry", type=Path)
    verify.add_argument(
        "--run-acceptance",
        action="store_true",
        help="execute only task-selected commands from the project registry",
    )
    verify.add_argument("--output", type=Path)
    verify.add_argument("--test-command", nargs=argparse.REMAINDER)

    report = commands.add_parser("report", help="render a report from matching task artifacts")
    report.add_argument("task", type=Path)
    report.add_argument("--plan", type=Path)
    report.add_argument("--verification", type=Path)
    report.add_argument("--output", type=Path)

    context = commands.add_parser(
        "context",
        help="create a bounded packet from repository files, local research, and approved decisions",
    )
    context.add_argument("objective")
    context.add_argument("--root", type=Path, default=Path("."))
    context.add_argument("--project")
    context.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    context.add_argument("--tokens", "--token-budget", dest="token_budget", type=int, default=3_000)
    context.add_argument("--relevant-path", action="append", default=[])
    context.add_argument("--exclude", action="append", default=[])
    context.add_argument("--output", type=Path)

    remember = commands.add_parser(
        "remember",
        help="record a project-scoped engineering decision as pending human review",
    )
    remember.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    remember.add_argument("--project", required=True)
    remember.add_argument("--topic", required=True)
    remember.add_argument("--decision", required=True)
    remember.add_argument("--evidence", action="append", required=True)
    remember.add_argument("--commit")
    remember.add_argument("--test-result", type=Path)

    memory = commands.add_parser("memory", help="review and list engineering decisions")
    memory_commands = memory.add_subparsers(dest="memory_command", required=True)
    memory_review = memory_commands.add_parser("review")
    memory_review.add_argument("id")
    memory_review.add_argument("decision", choices=("approve", "reject"))
    memory_review.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    memory_review.add_argument("--reviewer", required=True)
    memory_review.add_argument("--note", default="")
    memory_list = memory_commands.add_parser("list")
    memory_list.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    memory_list.add_argument("--project", required=True)
    memory_list.add_argument(
        "--status",
        choices=("PENDING", "APPROVED", "REJECTED", "SUPERSEDED"),
    )

    intake = commands.add_parser(
        "intake",
        help="manage explicitly approved public source domains and local research records",
    )
    intake_commands = intake.add_subparsers(dest="intake_command", required=True)
    source_add = intake_commands.add_parser("add-source")
    source_add.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    source_add.add_argument("--domain", required=True)
    source_add.add_argument("--tier", choices=SOURCE_TIERS, required=True)
    source_add.add_argument("--purpose", required=True)
    source_add.add_argument("--approved-by", required=True)
    source_add.add_argument("--terms-reviewed-at", required=True)
    source_add.add_argument("--max-bytes", type=int, default=1_000_000)
    source_add.add_argument("--delay-seconds", type=float, default=2.0)
    source_list = intake_commands.add_parser("list-sources")
    source_list.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    source_list.add_argument("--include-inactive", action="store_true")
    intake_fetch = intake_commands.add_parser("fetch")
    intake_fetch.add_argument("url")
    intake_fetch.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    intake_fetch.add_argument("--timeout", type=float, default=10.0)
    intake_search = intake_commands.add_parser("search")
    intake_search.add_argument("query")
    intake_search.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    intake_search.add_argument("--limit", type=int, default=10)
    intake_review = intake_commands.add_parser("review")
    intake_review.add_argument("id")
    intake_review.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    intake_review.add_argument("--state", choices=REVIEW_STATES, required=True)
    intake_review.add_argument("--reviewer", required=True)
    intake_review.add_argument("--note", required=True)
    intake_review.add_argument("--evidence", action="append", required=True)
    intake_review.add_argument("--confirm-owner-review", action="store_true")

    finish = commands.add_parser(
        "finish",
        help="prepare bounded Creator context and optionally run registered acceptance checks",
    )
    finish.add_argument("task", type=Path)
    finish.add_argument("--root", type=Path, default=Path("."))
    finish.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    finish.add_argument("--tokens", "--token-budget", dest="token_budget", type=int, default=3_000)
    finish.add_argument("--command-registry", type=Path)
    finish.add_argument(
        "--run-acceptance",
        action="store_true",
        help="explicitly execute the task's required project-registered checks",
    )
    finish.add_argument("--output", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    commands = {
        "scan", "plan", "verify", "report", "context", "remember", "memory", "intake", "finish",
    }
    if arguments and arguments[0] not in commands and arguments[0] not in {"-h", "--help"}:
        return _legacy_validate(arguments)

    parser = _build_parser()
    args = parser.parse_args(arguments)
    try:
        if args.command == "scan":
            result = build_repository_context(args.root, max_files=args.max_files)
            if args.graph:
                result["graph"] = build_repository_graph(args.root, files=result["files"])
            _write_json(result, args.output)
            return 0
        if args.command == "context":
            result = build_context(
                args.root,
                args.objective,
                project=args.project,
                database=args.database,
                token_budget=args.token_budget,
                relevant_paths=args.relevant_path,
                excluded_paths=args.exclude,
            )
            _write_json(result, args.output)
            return 0
        if args.command == "remember":
            test_result = _read_json_object(args.test_result) if args.test_result else None
            result = remember_decision(
                args.database,
                project=args.project,
                topic=args.topic,
                decision=args.decision,
                evidence=args.evidence,
                commit_ref=args.commit,
                test_result=test_result,
            )
            _write_json(result, None)
            return 0
        if args.command == "memory":
            if args.memory_command == "list":
                _write_json(
                    {"decisions": list_decisions(args.database, args.project, status=args.status)},
                    None,
                )
            else:
                review_decision(
                    args.database,
                    args.id,
                    decision=args.decision,
                    reviewer=args.reviewer,
                    note=args.note,
                )
                _write_json({
                    "id": args.id,
                    "status": {"approve": "APPROVED", "reject": "REJECTED"}[args.decision],
                }, None)
            return 0
        if args.command == "intake":
            if args.intake_command == "add-source":
                result = register_source(
                    args.database,
                    domain=args.domain,
                    source_tier=args.tier,
                    purpose=args.purpose,
                    approved_by=args.approved_by,
                    terms_reviewed_at=args.terms_reviewed_at,
                    max_bytes=args.max_bytes,
                    minimum_delay_seconds=args.delay_seconds,
                )
                _write_json(result, None)
            elif args.intake_command == "list-sources":
                _write_json(
                    {"sources": list_sources(
                        args.database,
                        active_only=not args.include_inactive,
                    )},
                    None,
                )
            elif args.intake_command == "fetch":
                _write_json(fetch_document(
                    args.url,
                    database=args.database,
                    timeout_seconds=args.timeout,
                ), None)
            elif args.intake_command == "search":
                _write_json(
                    {"results": search_documents(args.database, args.query, limit=args.limit)},
                    None,
                )
            else:
                review_document(
                    args.database,
                    args.id,
                    review_state=args.state,
                    reviewer=args.reviewer,
                    note=args.note,
                    evidence=args.evidence,
                    confirm_owner_review=args.confirm_owner_review,
                )
                _write_json(
                    {"id": args.id, "review_state": args.state, "status": "UNVERIFIED"},
                    None,
                )
            return 0
        if args.command == "finish":
            task = load_task_definition(args.task)
            result = finish_task(
                task,
                args.root,
                database=args.database,
                token_budget=args.token_budget,
                command_registry_path=args.command_registry,
                run_acceptance=args.run_acceptance,
            )
            _write_json(result, args.output)
            return 0 if result["status"] in {
                "READY_FOR_IMPLEMENTATION", "READY_FOR_HUMAN_REVIEW",
            } else 1
        task = load_task_definition(args.task)
        if args.command == "plan":
            result = build_task_plan(
                task,
                args.root,
                max_files=args.max_files,
                command_registry_path=args.command_registry,
            )
            _write_json(result, args.output)
            return 0
        if args.command == "verify":
            result = verify_task(
                task,
                args.root,
                test_command=args.test_command,
                evidence=args.evidence,
                changed_files=args.changed_file,
                timeout_seconds=args.timeout,
                command_registry_path=args.command_registry,
                run_acceptance=args.run_acceptance,
            )
            _write_json(result, args.output)
            return 0 if result["status"] == "PASS" else 1
        report_text = report_task(
            task,
            plan_path=args.plan,
            verification_path=args.verification,
        )
        _write_or_print(report_text, args.output)
        return 0
    except (OSError, RuntimeError, TypeError, ValueError, sqlite3.Error) as error:
        print(f"VESSELL {args.command.upper()} FAILED: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
