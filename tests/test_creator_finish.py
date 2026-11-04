from __future__ import annotations

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from vessell.cli import main
from vessell.creator.finish import finish_task


def _task() -> dict[str, object]:
    return {
        "schemaVersion": 1,
        "taskId": "network-handler",
        "project": "sample-network-project",
        "objective": "Implement a secure network handler",
        "relationship": "A_TO_B",
        "components": {"A": "client.py", "B": "feature.py"},
        "inputs": ["client.py"],
        "expectedOutputs": ["feature.py"],
        "evidence": ["tests/test_feature.py"],
        "acceptanceChecks": [{
            "id": "network-tests",
            "commandId": "network-tests",
            "required": True,
        }],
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


def _project(root: Path, *, passing: bool) -> Path:
    (root / "tests").mkdir(parents=True)
    (root / "client.py").write_text(
        "def send(payload):\n    return payload\n",
        encoding="utf-8",
    )
    (root / "feature.py").write_text(
        "def handle(payload):\n    return payload.strip()\n",
        encoding="utf-8",
    )
    (root / "tests" / "test_feature.py").write_text(
        "from feature import handle\n\n"
        "def test_handler_strips_payload():\n"
        + ("    assert handle(' hello ') == 'hello'\n" if passing else "    assert False\n"),
        encoding="utf-8",
    )
    registry = root / "commands.json"
    registry.write_text(json.dumps({
        "schemaVersion": 1,
        "commands": [{
            "id": "network-tests",
            "projectRoot": ".",
            "argv": [sys.executable, "-m", "pytest", "-q", "tests/test_feature.py"],
            "timeoutSeconds": 10,
            "expectedExitCode": 0,
        }],
    }), encoding="utf-8")
    return registry


def test_finish_prepares_context_without_running_tests_or_writing_project_files(
    tmp_path: Path,
) -> None:
    registry = _project(tmp_path, passing=True)
    original_files = {path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*")}

    with TemporaryDirectory(dir=tmp_path.parent) as data_dir:
        result = finish_task(
            _task(),
            tmp_path,
            database=Path(data_dir) / "creator.sqlite3",
            token_budget=2_000,
            command_registry_path=registry,
        )

    final_files = {path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*")}
    assert result["status"] == "READY_FOR_IMPLEMENTATION"
    assert result["verification"]["testRun"]["status"] == "NOT_RUN"
    assert result["verification"]["checks"]["behaviorDemonstrated"] == "NOT_VERIFIED"
    assert result["repairPacket"] is None
    assert result["authority"]["copilotExecution"] == "NOT_IMPLEMENTED"
    assert result["authority"]["repositoryWrites"] == "NOT_PERFORMED"
    assert result["copilotTaskPacket"]["context"]["project"] == "sample-network-project"
    serialized_packet = json.dumps(
        result["copilotTaskPacket"],
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    assert len(serialized_packet) <= 2_000 * 4
    assert result["copilotTaskPacket"]["packetBudget"]["serialized_bytes"] == len(
        serialized_packet
    )
    assert final_files == original_files


def test_finish_pass_requires_acceptance_checks_and_stops_at_human_review(
    tmp_path: Path,
) -> None:
    registry = _project(tmp_path, passing=True)

    result = finish_task(
        _task(),
        tmp_path,
        database=tmp_path / "creator.sqlite3",
        token_budget=2_000,
        command_registry_path=registry,
        run_acceptance=True,
    )

    assert result["status"] == "READY_FOR_HUMAN_REVIEW"
    assert result["verification"]["status"] == "PASS"
    assert result["verification"]["checks"]["behaviorDemonstrated"] == "PASS"
    assert result["repairPacket"] is None
    assert result["authority"]["reportRelease"] == "NOT_AUTHORIZED"


def test_finish_creates_repair_packet_when_required_behavior_test_fails(
    tmp_path: Path,
) -> None:
    registry = _project(tmp_path, passing=False)

    result = finish_task(
        _task(),
        tmp_path,
        database=tmp_path / "creator.sqlite3",
        token_budget=2_000,
        command_registry_path=registry,
        run_acceptance=True,
    )

    repair = result["repairPacket"]
    assert result["status"] == "INCOMPLETE"
    assert result["verification"]["checks"]["testsPass"] == "FAIL"
    assert result["verification"]["checks"]["behaviorDemonstrated"] == "FAIL"
    assert repair["status"] == "REPAIR_REQUIRED"
    assert repair["failedAcceptanceChecks"][0]["commandId"] == "network-tests"
    assert repair["executionAuthority"].startswith("NONE")
    assert repair["repairAttempt"] == 0


def test_finish_cli_uses_explicit_acceptance_flag(tmp_path: Path, capsys) -> None:
    registry = _project(tmp_path, passing=True)
    task_path = tmp_path / "task.json"
    task_path.write_text(json.dumps(_task()), encoding="utf-8")

    status = main([
        "finish", str(task_path),
        "--root", str(tmp_path),
        "--database", str(tmp_path / "creator.sqlite3"),
        "--command-registry", str(registry),
        "--tokens", "2000",
    ])
    prepared = json.loads(capsys.readouterr().out)
    assert status == 0
    assert prepared["status"] == "READY_FOR_IMPLEMENTATION"
    assert prepared["verification"]["testRun"]["status"] == "NOT_RUN"

    status = main([
        "finish", str(task_path),
        "--root", str(tmp_path),
        "--database", str(tmp_path / "creator.sqlite3"),
        "--command-registry", str(registry),
        "--tokens", "2000",
        "--run-acceptance",
    ])
    checked = json.loads(capsys.readouterr().out)
    assert status == 0
    assert checked["status"] == "READY_FOR_HUMAN_REVIEW"
