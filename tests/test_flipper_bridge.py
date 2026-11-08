import json
import os
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from vessell.ambient.api import Settings, create_app
from vessell.ambient.specialist import SpecialistTask
from vessell.flipper_bridge import (
    MAX_RESPONSE,
    FlipperBridgeError,
    build_observation,
    local_client,
    main,
    parse_device_info,
    read_device_info,
    select_port,
    submit_observation,
)

RAW = (
    b"device_info\r\nhardware_model                : Flipper Zero\r\n"
    b"hardware_uid                  : private-uid\r\n"
    b"hardware_name                 : private-name\r\n"
    b"firmware_version              : 1.5.1\r\n"
    b"firmware_commit               : 9e810dc3\r\n>: "
)


def test_filtered_observation_is_valid_specialist_task_without_identifiers():
    observation = build_observation(parse_device_info(RAW))
    encoded = json.dumps(observation)
    assert "private-uid" not in encoded and "private-name" not in encoded
    assert "hardware_uid" not in encoded and "hardware_name" not in encoded
    task = SpecialistTask.model_validate_json(json.dumps(observation["task"]))
    assert task.caller == "flipper-usb-bridge"
    assert len(task.evidence) == 1
    assert task.timestamp.utcoffset().total_seconds() == 0
    assert observation["submission"] == {"status": "not_requested"}
    assert observation["fields_sha256"] == build_observation(parse_device_info(RAW))["fields_sha256"]


@pytest.mark.parametrize("raw", [
    b"Unknown command\r\n>: ", b"hardware_model: Other\r\nfirmware_version: 1\r\n>: ",
    RAW + b"\nfirmware_version: duplicate", RAW.replace(b"1.5.1", b""),
    RAW.replace(b"1.5.1", b"x" * 129), RAW.replace(b"1.5.1", b"x\x00"),
    b"\xff", b"x" * (MAX_RESPONSE + 1),
])
def test_malformed_responses_fail_explicitly(raw):
    with pytest.raises(FlipperBridgeError):
        parse_device_info(raw)


@pytest.mark.parametrize("url", [
    "https://example.com", "http://127.0.0.1.evil", "http://user:pass@localhost",
    "http://localhost/other", "file:///tmp/anything", "http://localhost?token=private",
])
def test_submission_rejects_nonlocal_or_unsafe_origins(url):
    with pytest.raises(ValueError):
        local_client(url, "test-only-token-" * 3)


@pytest.mark.parametrize("timeout", [0, -1, 31, float("nan"), float("inf")])
def test_invalid_timeout_is_rejected_before_opening_port(timeout):
    with pytest.raises(ValueError):
        read_device_info(Path("/not-a-device"), timeout)


def test_port_selection_requires_unambiguous_enumerated_device(monkeypatch):
    monkeypatch.setattr("vessell.flipper_bridge.sys.platform", "darwin")
    ports = [Path("/dev/cu.usbmodemflip_one"), Path("/dev/cu.usbmodemflip_two")]
    monkeypatch.setattr(Path, "glob", lambda self, pattern: iter(ports))
    with pytest.raises(FlipperBridgeError, match="Found 2"):
        select_port()
    assert select_port(str(ports[0])) == ports[0]
    with pytest.raises(FlipperBridgeError, match="not an enumerated"):
        select_port("/dev/arbitrary")


@pytest.mark.skipif(os.name != "posix", reason="POSIX serial transport")
def test_real_serial_transport_sends_only_allowlisted_command_and_restores_terminal():
    import pty
    import termios

    master, slave = pty.openpty()
    original = termios.tcgetattr(slave)
    commands = []

    def device():
        import select

        buffer = bytearray()
        for reply in (b"\r\n>: ", RAW):
            while not buffer.endswith(b"\r"):
                assert select.select([master], [], [], 3)[0]
                buffer.extend(os.read(master, 128))
            commands.append(bytes(buffer))
            buffer.clear()
            os.write(master, reply)

    thread = threading.Thread(target=device)
    thread.start()
    try:
        result = read_device_info(Path(os.ttyname(slave)), timeout=2)
        assert parse_device_info(result)["firmware_version"] == "1.5.1"
        restored = termios.tcgetattr(slave)
        # macOS sets PENDIN when returning to canonical input mode.
        restored[3] &= ~termios.PENDIN
        original[3] &= ~termios.PENDIN
        assert restored == original
        thread.join(3)
        assert not thread.is_alive()
        assert commands == [b"\r", b"device_info\r"]
    finally:
        thread.join(3)
        os.close(master)
        os.close(slave)


@pytest.mark.skipif(os.name != "posix", reason="POSIX serial transport")
def test_silent_serial_device_times_out_and_restores_terminal():
    import pty
    import termios

    master, slave = pty.openpty()
    original = termios.tcgetattr(slave)
    try:
        with pytest.raises(FlipperBridgeError, match="Timed out"):
            read_device_info(Path(os.ttyname(slave)), timeout=0.1)
        restored = termios.tcgetattr(slave)
        restored[3] &= ~termios.PENDIN
        original[3] &= ~termios.PENDIN
        assert restored == original
    finally:
        os.close(master)
        os.close(slave)


def test_cli_export_and_submission_failure_preserve_local_evidence(tmp_path, monkeypatch, capsys):
    import vessell.flipper_bridge as bridge

    monkeypatch.setattr(bridge, "select_port", lambda requested: Path("/fake"))
    monkeypatch.setattr(bridge, "read_device_info", lambda port, timeout: RAW)
    output = tmp_path / "observation.json"
    assert main(["--output", str(output)]) == 0
    assert json.loads(output.read_text())["submission"] == {"status": "not_requested"}
    assert output.stat().st_mode & 0o777 == 0o600
    assert main(["--output", str(output)]) == 2
    monkeypatch.setenv("VESSELL_AMBIENT_INGEST_TOKEN", "test-only-token-" * 3)

    def fail(self, task):
        raise OSError("Local API unavailable")

    monkeypatch.setattr(bridge.SpecialistClient, "submit", fail)
    failed = tmp_path / "failed.json"
    assert main(["--output", str(failed), "--submit"]) == 2
    assert json.loads(failed.read_text())["submission"] == {"status": "pending"}
    assert "not confirmed" in capsys.readouterr().err
    assert "test-only-token" not in failed.read_text()


def test_cli_submission_saves_receipt_and_does_not_claim_release(tmp_path, monkeypatch, capsys):
    import vessell.flipper_bridge as bridge

    monkeypatch.setattr(bridge, "select_port", lambda requested: Path("/fake"))
    monkeypatch.setattr(bridge, "read_device_info", lambda port, timeout: RAW)
    monkeypatch.setenv("VESSELL_AMBIENT_INGEST_TOKEN", "test-only-token-" * 3)
    monkeypatch.setattr(bridge.SpecialistClient, "submit", lambda self, task: {
        "id": "a" * 32, "state": "PENDING", "result": None,
    })
    output = tmp_path / "accepted.json"
    assert main(["--output", str(output), "--submit"]) == 0
    assert json.loads(output.read_text())["submission"] == {
        "status": "accepted", "job_id": "a" * 32, "state": "PENDING", "released": False,
    }
    assert "not report release" in capsys.readouterr().out


def test_missing_ingest_token_fails_before_device_access(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("VESSELL_AMBIENT_INGEST_TOKEN", raising=False)
    output = tmp_path / "missing-token.json"
    assert main(["--output", str(output), "--submit"]) == 2
    assert not output.exists()
    assert "at least 32" in capsys.readouterr().err
    assert "evidence was saved" not in capsys.readouterr().err


def test_direct_submission_also_rejects_remote_client():
    from vessell.ambient.specialist import SpecialistClient

    with pytest.raises(ValueError, match="loopback"):
        submit_observation(
            build_observation(parse_device_info(RAW)),
            SpecialistClient("https://example.com", "test-only-token-" * 3),
        )


def test_bridge_task_integrates_with_actual_specialist_api(tmp_path, monkeypatch):
    settings = Settings(tmp_path / "bridge.sqlite", "admin-test-only-" * 3, "ingest-test-only-" * 3)
    app = create_app(settings)
    observation = build_observation(parse_device_info(RAW))
    with TestClient(app) as api:
        def submit(self, task):
            response = api.post(
                "/api/v1/agent/tasks", json=task.model_dump(mode="json"),
                headers={"Authorization": f"Bearer {settings.ingest_token}"},
            )
            assert response.status_code in (200, 202)
            return response.json()

        monkeypatch.setattr("vessell.flipper_bridge.SpecialistClient.submit", submit)
        client = local_client("http://127.0.0.1:8000", settings.ingest_token)
        receipt = submit_observation(observation, client)
        assert receipt["status"] == "accepted" and receipt["released"] is False
        replay = submit_observation(observation, client)
        assert receipt["job_id"] == replay["job_id"]
        app.state.store.work_once()
        job = app.state.store.get(receipt["job_id"])
        assert job["state"] == "AWAITING_APPROVAL" and job["result"] is None
        assert job["preview"]["pipeline"]["counts"]["working_hypothesis"] == 1
