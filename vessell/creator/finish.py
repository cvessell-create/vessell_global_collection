# Copyright 2026 Christopher R. Vessell. Licensed under the Apache License, Version 2.0. See LICENSE.
"""Prepare a bounded implementation packet and evidence-based repair request."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from vessell.creator.context import MAX_CONTEXT_TOKENS, build_context
from vessell.intake.store import DEFAULT_DATABASE
from vessell.task_workflow import build_task_plan, verify_task


def _repair_packet(
    task: dict[str, Any],
    plan: dict[str, Any],
    verification: dict[str, Any],
) -> dict[str, Any] | None:
    failed_checks = [
        {"requirement": name, "observed": status}
        for name, status in verification["checks"].items()
        if status not in {"PASS", "NOT_REQUIRED"}
    ]
    failed_acceptance = [
        {
            "checkId": run["checkId"],
            "commandId": run["commandId"],
            "status": run["status"],
            "result": run["result"]["status"],
            "exitCode": run["result"].get("exitCode"),
        }
        for run in verification.get("acceptanceRuns", [])
        if run["required"] and run["status"] != "PASS"
    ]
    if not failed_checks and not failed_acceptance:
        return None
    return {
        "schemaVersion": 1,
        "status": "REPAIR_REQUIRED",
        "taskId": task["taskId"],
        "objective": f"Repair unresolved requirements for: {task['objective']}",
        "failedRequirements": failed_checks,
        "failedAcceptanceChecks": failed_acceptance,
        "relevantFiles": plan["relevantFiles"],
        "relationships": plan["relationships"],
        "references": plan["references"],
        "approvedVerificationCommands": plan["approvedVerificationCommands"],
        "repairAttempt": 0,
        "executionAuthority": "NONE; implementation and verification require separate explicit actions.",
        "limits": [
            "Failure details contain recorded statuses only; test output was not retained.",
            "A repair packet is a scoped handoff, not an automatic code change or test rerun.",
        ],
    }


def finish_task(
    task: dict[str, Any],
    root: str | Path,
    *,
    database: str | Path = DEFAULT_DATABASE,
    token_budget: int = 3_000,
    command_registry_path: str | Path | None = None,
    run_acceptance: bool = False,
) -> dict[str, Any]:
    """Prepare context and optionally run only the task's registered checks."""
    if type(token_budget) is bool or not 1 <= token_budget <= MAX_CONTEXT_TOKENS:
        raise ValueError(f"token_budget must be between 1 and {MAX_CONTEXT_TOKENS}.")
    plan = build_task_plan(
        task,
        root,
        command_registry_path=command_registry_path,
    )
    task_packet = dict(plan["copilotTaskPacket"])
    task_packet["context"] = None
    task_packet["finishStatus"] = "READY_FOR_IMPLEMENTATION"
    byte_budget = token_budget * 4
    task_packet["packetBudget"] = {
        "requested_tokens": token_budget,
        "method": "UTF-8 JSON byte cap at four bytes per requested token; token count is approximate.",
        "serialized_bytes": byte_budget,
    }
    base_bytes = len(
        json.dumps(
            task_packet,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
    )
    context_token_budget = (byte_budget - base_bytes + len("null")) // 4
    if context_token_budget < 1:
        raise ValueError(
            f"Base Copilot task packet exceeds the requested {token_budget}-token "
            "approximate budget."
        )
    context = build_context(
        root,
        plan["objective"],
        project=plan["project"],
        database=database,
        token_budget=context_token_budget,
        relevant_paths=[item["path"] for item in plan["relevantFiles"]],
    )
    task_packet["context"] = context
    verification = verify_task(
        task,
        root,
        command_registry_path=command_registry_path,
        run_acceptance=run_acceptance,
    )
    if run_acceptance:
        status = (
            "READY_FOR_HUMAN_REVIEW"
            if verification["status"] == "PASS"
            else "INCOMPLETE"
        )
    else:
        status = "READY_FOR_IMPLEMENTATION"
    repair = (
        _repair_packet(task, plan, verification)
        if run_acceptance else None
    )
    task_packet["finishStatus"] = status
    task_packet["packetBudget"]["serialized_bytes"] = 0
    for _ in range(len(str(byte_budget)) + 1):
        packet_bytes = len(
            json.dumps(
                task_packet,
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode("utf-8")
        )
        if packet_bytes == task_packet["packetBudget"]["serialized_bytes"]:
            break
        task_packet["packetBudget"]["serialized_bytes"] = packet_bytes
    else:
        raise RuntimeError("Could not stabilize the Copilot task packet byte count.")
    if packet_bytes > byte_budget:
        raise RuntimeError("Copilot task packet exceeded its calculated byte budget.")
    return {
        "schemaVersion": 1,
        "status": status,
        "taskId": plan["taskId"],
        "plan": plan,
        "context": context,
        "verification": verification,
        "copilotTaskPacket": task_packet,
        "repairPacket": repair,
        "authority": {
            "copilotExecution": "NOT_IMPLEMENTED",
            "repositoryWrites": "NOT_PERFORMED",
            "testExecution": "RUN" if run_acceptance else "NOT_RUN",
            "reportRelease": "NOT_AUTHORIZED",
        },
    }
