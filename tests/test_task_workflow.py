"""Tests for bounded repository scanning and reusable task verification."""

from __future__ import annotations

import json
import sys
from importlib.resources import files
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from vessell.cli import main
from vessell.task_workflow import (
    build_repository_context,
    build_repository_graph,
    build_task_plan,
    render_task_report,
    validate_task_definition,
    verify_task,
)
from vessell.validation import load_schema


def _task(**updates: object) -> dict[str, object]:
    task: dict[str, object] = {
        "schemaVersion": 1,
        "taskId": "task-001",
        "project": "fixture",
        "objective": "Create a tested feature",
        "relationship": "A_B_BIDIRECTIONAL",
        "inputs": [],
        "expectedOutputs": ["src/feature.py"],
        "evidence": ["tests/test_feature.py"],
        "constraints": {
            "reuseExistingCode": True,
            "preserveExistingBehavior": True,
            "requireTests": True,
            "requireEvidence": True,
        },
        "completion": {
            "implementationExists": True,
            "testsPass": True,
            "behaviorDemonstrated": True,
        },
    }
    task.update(updates)
    return task


def test_scan_is_sorted_classified_and_skips_generated_and_symlink_paths(
    tmp_path: Path,
) -> None:
    (tmp_path / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "feature.py").write_text("pass\n", encoding="utf-8")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "hidden.js").write_text("", encoding="utf-8")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("", encoding="utf-8")
    (tmp_path / "linked.py").symlink_to(tmp_path / "src" / "feature.py")

    result = build_repository_context(tmp_path)

    assert result["files"] == ["pyproject.toml", "src/feature.py"]
    assert result["languages"] == {"configuration": 1, "python": 1}
    assert result["projectMarkers"] == ["pyproject.toml"]


def test_scan_rejects_file_and_directory_limit_overflows(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("", encoding="utf-8")
    (tmp_path / "b.py").write_text("", encoding="utf-8")

    with pytest.raises(ValueError, match="file limit"):
        build_repository_context(tmp_path, max_files=1)
    with pytest.raises(ValueError, match="max_files"):
        build_repository_context(tmp_path, max_files=0)


def test_task_definition_rejects_unknown_relationship_and_path_traversal() -> None:
    invalid_relationship = _task(relationship="A_TO_C")
    with pytest.raises(ValueError):
        validate_task_definition(invalid_relationship)

    traversal = _task(expectedOutputs=["../outside.py"])
    with pytest.raises(ValueError, match="traversal"):
        validate_task_definition(traversal)


def test_plan_reports_missing_components_without_inference(tmp_path: Path) -> None:
    plan = build_task_plan(_task(), tmp_path)

    assert plan["status"] == "PLANNED"
    assert plan["relationship"] == "A_B_BIDIRECTIONAL"
    assert plan["components"] == "NOT_SUPPLIED"
    assert plan["discovery"]["fileCount"] == 0


def test_verify_passes_only_with_outputs_evidence_and_successful_test(
    tmp_path: Path,
) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "src" / "feature.py").write_text("answer = 42\n", encoding="utf-8")
    (tmp_path / "tests" / "test_feature.py").write_text("assert True\n", encoding="utf-8")
    task = _task()

    result = verify_task(
        task,
        tmp_path,
        test_command=[sys.executable, "-c", "assert 2 + 2 == 4"],
    )

    assert result["status"] == "INCOMPLETE"
    assert result["checks"] == {
        "implementationExists": "PASS",
        "testsPass": "PASS",
        "behaviorDemonstrated": "NOT_VERIFIED",
        "evidenceAvailable": "PASS",
    }
    assert result["testRun"]["exitCode"] == 0


def test_verify_does_not_infer_test_success_when_no_command_was_run(
    tmp_path: Path,
) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "src" / "feature.py").write_text("answer = 42\n", encoding="utf-8")
    (tmp_path / "tests" / "test_feature.py").write_text("assert True\n", encoding="utf-8")

    result = verify_task(_task(), tmp_path)

    assert result["status"] == "INCOMPLETE"
    assert result["checks"]["testsPass"] == "NOT_RUN"
    assert result["checks"]["behaviorDemonstrated"] == "NOT_VERIFIED"


def test_verify_records_failing_and_timed_out_commands(tmp_path: Path) -> None:
    failed = verify_task(
        _task(),
        tmp_path,
        test_command=[sys.executable, "-c", "raise SystemExit(7)"],
    )
    timed_out = verify_task(
        _task(),
        tmp_path,
        test_command=[sys.executable, "-c", "import time; time.sleep(2)"],
        timeout_seconds=0.1,
    )

    assert failed["status"] == "FAIL"
    assert failed["testRun"]["exitCode"] == 7
    assert timed_out["status"] == "FAIL"
    assert timed_out["testRun"]["status"] == "TIMED_OUT"


def test_verify_rejects_symlinked_expected_outputs(tmp_path: Path) -> None:
    outside = tmp_path.parent / f"{tmp_path.name}-outside.py"
    outside.write_text("pass\n", encoding="utf-8")
    (tmp_path / "linked.py").symlink_to(outside)

    result = verify_task(
        _task(expectedOutputs=["linked.py"], evidence=[]),
        tmp_path,
        test_command=[sys.executable, "-c", "raise SystemExit(0)"],
    )

    assert result["expectedOutputs"] == [
        {"path": "linked.py", "status": "UNSAFE_SYMLINK"}
    ]
    assert result["status"] == "INCOMPLETE"


def test_report_keeps_missing_verification_explicit() -> None:
    report = render_task_report(_task())

    assert "- Recorded verification artifact status: NOT_SUPPLIED" in report
    assert "- testsPass: NOT_CHECKED" in report
    assert "- NOT_SUPPLIED" in report
    assert "testsPass: NOT_CHECKED" in report
    assert "not reported as passed" in report
    assert "does not rerun or authenticate them" in report


def test_report_lists_caller_reported_files_test_failures_and_unresolved_checks(
    tmp_path: Path,
) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "feature.py").write_text("answer = 42\n", encoding="utf-8")
    task = _task()
    verification = verify_task(
        task,
        tmp_path,
        test_command=[sys.executable, "-c", "raise SystemExit(7)"],
        changed_files=["src/feature.py"],
    )

    report = render_task_report(task, verification=verification)

    assert "`src/feature.py`: PRESENT (caller-reported; change provenance not verified)" in report
    assert "Generic test command: FAILED (exit 7)" in report
    assert "- testsPass: FAIL" in report
    assert "- behaviorDemonstrated: NOT_VERIFIED" in report


def test_cli_keeps_legacy_record_validation_entrypoint(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    record = tmp_path / "record.json"
    record.write_text(json.dumps({"fixture": True}), encoding="utf-8")
    validated: list[tuple[object, str]] = []

    def fake_validate(value: object, schema: str) -> None:
        validated.append((value, schema))

    monkeypatch.setattr("vessell.cli.validate_record", fake_validate)

    assert main([str(record)]) == 0
    assert validated == [({"fixture": True}, "case.schema.json")]
    assert "VALIDATION PASSED" in capsys.readouterr().out


def test_cli_scan_emits_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "main.py").write_text("pass\n", encoding="utf-8")

    assert main(["scan", str(tmp_path), "--graph"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["fileCount"] == 1
    assert result["files"] == ["main.py"]
    assert result["graph"]["status"] == "STATIC_SOURCE_GRAPH"


def test_cli_runs_scan_plan_verify_and_report_end_to_end(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "src" / "feature.py").write_text("answer = 42\n", encoding="utf-8")
    (tmp_path / "tests" / "test_feature.py").write_text("assert True\n", encoding="utf-8")
    task_path = tmp_path / "task.json"
    task_path.write_text(json.dumps(_task()), encoding="utf-8")
    scan_path = tmp_path / "scan.json"
    plan_path = tmp_path / "plan.json"
    verification_path = tmp_path / "verification.json"
    report_path = tmp_path / "report.md"

    assert main(["scan", str(tmp_path), "--output", str(scan_path)]) == 0
    assert main([
        "plan", str(task_path), "--root", str(tmp_path), "--output", str(plan_path),
    ]) == 0
    assert main([
        "verify",
        str(task_path),
        "--root",
        str(tmp_path),
        "--changed-file",
        "src/feature.py",
        "--output",
        str(verification_path),
    ]) == 1
    assert main([
        "report",
        str(task_path),
        "--plan",
        str(plan_path),
        "--verification",
        str(verification_path),
        "--output",
        str(report_path),
    ]) == 0

    verification = json.loads(verification_path.read_text(encoding="utf-8"))
    assert verification["status"] == "INCOMPLETE"
    assert verification["changedFiles"] == [
        {"path": "src/feature.py", "status": "PRESENT"}
    ]
    report = report_path.read_text(encoding="utf-8")
    assert "Recorded verification artifact status: INCOMPLETE" in report
    assert "`src/feature.py`: PRESENT (caller-reported; change provenance not verified)" in report
    assert "does not rerun or authenticate them" in report


def _acceptance_task() -> dict[str, object]:
    return _task(acceptanceChecks=[{
        "id": "feature-behavior",
        "commandId": "feature-tests",
        "required": True,
    }])


def _write_registry(tmp_path: Path, argv: list[str]) -> Path:
    path = tmp_path / "verification-commands.json"
    path.write_text(json.dumps({
        "schemaVersion": 1,
        "commands": [{
            "id": "feature-tests",
            "projectRoot": ".",
            "argv": argv,
            "timeoutSeconds": 5,
            "expectedExitCode": 0,
        }],
    }), encoding="utf-8")
    return path


def test_behavior_requires_explicitly_run_registered_acceptance_test(
    tmp_path: Path,
) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "src" / "feature.py").write_text("answer = 42\n", encoding="utf-8")
    (tmp_path / "tests" / "test_feature.py").write_text(
        "assert answer == 42\n", encoding="utf-8",
    )
    registry = _write_registry(
        tmp_path,
        [sys.executable, "-c", "assert 40 + 2 == 42"],
    )

    not_run = verify_task(
        _acceptance_task(),
        tmp_path,
        command_registry_path=registry,
    )
    passed = verify_task(
        _acceptance_task(),
        tmp_path,
        command_registry_path=registry,
        run_acceptance=True,
    )

    assert not_run["status"] == "INCOMPLETE"
    assert not_run["checks"]["behaviorDemonstrated"] == "NOT_VERIFIED"
    assert not_run["acceptanceRuns"][0]["status"] == "NOT_RUN"
    assert passed["status"] == "PASS"
    assert passed["checks"]["behaviorDemonstrated"] == "PASS"
    assert passed["acceptanceRuns"][0]["result"]["command"] == [
        sys.executable, "-c", "assert 40 + 2 == 42",
    ]


def test_generic_passing_command_cannot_override_failed_acceptance_test(
    tmp_path: Path,
) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "src" / "feature.py").write_text("answer = 42\n", encoding="utf-8")
    (tmp_path / "tests" / "test_feature.py").write_text("assert False\n", encoding="utf-8")
    registry = _write_registry(
        tmp_path,
        [sys.executable, "-c", "raise SystemExit(4)"],
    )

    result = verify_task(
        _acceptance_task(),
        tmp_path,
        command_registry_path=registry,
        run_acceptance=True,
    )

    assert result["status"] == "FAIL"
    assert result["checks"]["testsPass"] == "FAIL"
    assert result["checks"]["behaviorDemonstrated"] == "FAIL"
    assert result["acceptanceRuns"][0]["result"]["exitCode"] == 4


def test_task_cannot_supply_an_unregistered_executable(tmp_path: Path) -> None:
    task = _acceptance_task()
    task["acceptanceChecks"] = [{
        "id": "feature-behavior",
        "commandId": "arbitrary-agent-command",
        "required": True,
    }]
    with pytest.raises(ValueError, match="unregistered command"):
        verify_task(task, tmp_path, command_registry_path=_write_registry(
            tmp_path, [sys.executable, "-c", "raise SystemExit(0)"],
        ))


def test_task_schemas_are_valid_and_included_as_package_resources() -> None:
    task_schema = load_schema("task-definition.schema.json")
    registry_schema = load_schema("verification-command-registry.schema.json")
    Draft202012Validator.check_schema(task_schema)
    Draft202012Validator.check_schema(registry_schema)

    package_files = files("vessell").joinpath("schemas")
    assert package_files.joinpath("task-definition.schema.json").is_file()
    assert package_files.joinpath("verification-command-registry.schema.json").is_file()
    registry_data = files("vessell").joinpath(
        "knowledge", "verification-commands.json"
    )
    assert registry_data.is_file()
    Draft202012Validator(registry_schema).validate(json.loads(registry_data.read_text()))


def test_source_graph_records_imports_calls_tests_and_does_not_infer_equivalence(
    tmp_path: Path,
) -> None:
    (tmp_path / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "src" / "service.py").write_text(
        "def answer():\n    return 42\n", encoding="utf-8",
    )
    (tmp_path / "src" / "client.py").write_text(
        "from .service import answer\n\nresult = answer()\n", encoding="utf-8",
    )
    (tmp_path / "tests" / "test_client.py").write_text(
        "from src.client import result\nassert result == 42\n", encoding="utf-8",
    )
    (tmp_path / "docs.md").write_text(
        "See [service](src/service.py).\n", encoding="utf-8",
    )

    graph = build_repository_graph(tmp_path)

    assert any(
        edge["source"] == "file:src/client.py"
        and edge["target"] == "file:src/service.py"
        and edge["kind"] == "call"
        and edge["sourceLocation"]["line"] == 3
        for edge in graph["edges"]
    )
    assert any(
        edge["source"] == "file:docs.md"
        and edge["target"] == "file:src/service.py"
        and edge["kind"] == "documentation_reference"
        for edge in graph["edges"]
    )
    assert "A_EQUALS_B" in graph["unresolvedRelationshipTypes"]


def test_plans_are_project_specific_for_python_and_javascript_components() -> None:
    from pathlib import Path as FilePath

    repository = FilePath(__file__).parents[1]
    python_task = _task(
        taskId="ambient-specialist",
        project="vessell/ambient",
        components={
            "A": "vessell/ambient/api.py",
            "B": "vessell/ambient/specialist.py",
        },
        expectedOutputs=["vessell/ambient/api.py"],
        evidence=["docs/specialist-agent.md"],
        acceptanceChecks=[{
            "id": "ambient-tests",
            "commandId": "vessell-ambient-tests",
            "required": True,
        }],
    )
    javascript_task = _task(
        taskId="authentication-orchestrator",
        project="cybersecurity/authentication",
        components={
            "A": "cybersecurity/authentication/authentication-orchestrator.mjs",
            "B": "cybersecurity/authentication/authentication-gate.mjs",
        },
        expectedOutputs=["cybersecurity/authentication/authentication-orchestrator.mjs"],
        evidence=["cybersecurity/authentication/README.md"],
        acceptanceChecks=[{
            "id": "authentication-tests",
            "commandId": "authentication-node-tests",
            "required": True,
        }],
    )
    registry = "vessell/knowledge/verification-commands.json"

    python_plan = build_task_plan(
        python_task,
        repository,
        command_registry_path=registry,
    )
    javascript_plan = build_task_plan(
        javascript_task,
        repository,
        command_registry_path=registry,
    )

    python_files = {item["path"] for item in python_plan["relevantFiles"]}
    javascript_files = {item["path"] for item in javascript_plan["relevantFiles"]}
    packet = python_plan["copilotTaskPacket"]
    assert packet["objective"] == python_task["objective"]
    assert packet["expectedOutputs"] == python_task["expectedOutputs"]
    assert packet["evidence"] == python_task["evidence"]
    assert packet["projectContext"]["projectRoot"] == "vessell/ambient"
    assert "tests/test_ambient.py" in python_plan["projectContext"]["relevantTests"]
    assert (
        "cybersecurity/authentication/test/authentication-orchestrator.test.mjs"
        in javascript_plan["projectContext"]["relevantTests"]
    )
    assert "vessell/ambient/models.py" in python_files
    assert "cybersecurity/authentication/totp.mjs" in javascript_files
    assert python_files != javascript_files
    assert python_plan["projectContext"]["projectRoot"] == "vessell/ambient"
    assert javascript_plan["projectContext"]["projectRoot"] == "cybersecurity/authentication"
    assert python_plan["copilotTaskPacket"]["approvedVerificationCommands"][0]["argv"]
    assert javascript_plan["copilotTaskPacket"]["limitations"][-1].endswith(
        "the CLI does not control Copilot."
    )
