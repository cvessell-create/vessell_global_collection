"""Read-only Flipper USB observations for the local evidence specialist."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import select
import stat
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

from vessell.ambient.models import AgentEvidence
from vessell.ambient.specialist import SpecialistClient, SpecialistClientError, SpecialistTask
from vessell.output_files import validate_output_path, write_output_text

MAX_RESPONSE = 32768
FIELDS = frozenset({
    "hardware_model", "firmware_version", "firmware_commit", "firmware_commit_dirty",
    "firmware_build_date", "firmware_target", "firmware_api_major", "firmware_api_minor",
})
PROMPT = re.compile(rb"(?:^|\n)>: $")
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


class FlipperBridgeError(RuntimeError):
    pass


def select_port(requested: str | None = None) -> Path:
    if sys.platform == "darwin":
        candidates = sorted(Path("/dev").glob("cu.usbmodemflip_*"))
    elif sys.platform.startswith("linux"):
        candidates = sorted(Path("/dev/serial/by-id").glob("*Flipper*"))
    else:
        raise FlipperBridgeError("This USB bridge currently supports macOS and Linux only")
    if requested is not None:
        path = Path(requested)
        if path not in candidates:
            raise FlipperBridgeError("Selected port is not an enumerated Flipper USB port")
        return path
    if len(candidates) != 1:
        raise FlipperBridgeError(
            f"Found {len(candidates)} Flipper USB ports; connect one device or select --port"
        )
    return candidates[0]


def _read_prompt(descriptor: int, timeout: float) -> bytes:
    deadline = time.monotonic() + timeout
    response = bytearray()
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise FlipperBridgeError("Timed out waiting for the Flipper CLI prompt")
        if not select.select([descriptor], [], [], remaining)[0]:
            raise FlipperBridgeError("Timed out waiting for the Flipper CLI prompt")
        chunk = os.read(descriptor, 4096)
        if not chunk:
            raise FlipperBridgeError("Flipper disconnected before completing its response")
        response.extend(chunk)
        if len(response) > MAX_RESPONSE:
            raise FlipperBridgeError("Flipper CLI response exceeds 32 KiB")
        if PROMPT.search(response):
            return bytes(response)


@contextmanager
def open_usb(port: Path) -> Iterator[int]:
    if os.name != "posix":
        raise FlipperBridgeError("POSIX USB serial support is required")
    import fcntl
    import termios
    import tty

    descriptor = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        if not stat.S_ISCHR(os.fstat(descriptor).st_mode):
            raise FlipperBridgeError("USB port must be a character device")
        original = termios.tcgetattr(descriptor)
        fcntl.ioctl(descriptor, termios.TIOCEXCL)
        try:
            tty.setraw(descriptor)
            termios.tcflush(descriptor, termios.TCIFLUSH)
            yield descriptor
        finally:
            try:
                termios.tcsetattr(descriptor, termios.TCSANOW, original)
            finally:
                fcntl.ioctl(descriptor, termios.TIOCNXCL)
    finally:
        os.close(descriptor)


def read_device_info(port: Path, timeout: float = 5.0) -> bytes:
    if not math.isfinite(timeout) or not 0.1 <= timeout <= 30:
        raise ValueError("USB timeout must be finite and between 0.1 and 30 seconds")
    with open_usb(port) as descriptor:
        for command in (b"\r", b"device_info\r"):
            if os.write(descriptor, command) != len(command):
                raise FlipperBridgeError("Incomplete USB command write")
            response = _read_prompt(descriptor, timeout)
        return response


def parse_device_info(raw: bytes) -> dict[str, str]:
    if len(raw) > MAX_RESPONSE:
        raise FlipperBridgeError("Flipper CLI response exceeds 32 KiB")
    try:
        text = ANSI.sub("", raw.decode("utf-8"))
    except UnicodeDecodeError as error:
        raise FlipperBridgeError("Flipper returned invalid UTF-8") from error
    fields: dict[str, str] = {}
    for line in text.splitlines():
        key, separator, value = line.partition(":")
        key, value = key.strip(), value.strip()
        if not separator or key not in FIELDS:
            continue
        if key in fields:
            raise FlipperBridgeError(f"Duplicate device-info field: {key}")
        if not value or len(value) > 128 or any(ord(char) < 32 for char in value):
            raise FlipperBridgeError(f"Invalid device-info field: {key}")
        fields[key] = value
    if fields.get("hardware_model") != "Flipper Zero" or not fields.get("firmware_version"):
        raise FlipperBridgeError("Response lacks Flipper Zero model and firmware version")
    return fields


def build_observation(fields: dict[str, str]) -> dict[str, object]:
    # Reapply the allowlist for callers supplying a dictionary rather than CLI bytes.
    filtered = parse_device_info(
        "\n".join(f"{key}: {value}" for key, value in fields.items()).encode()
    )
    serialized = json.dumps(filtered, sort_keys=True, separators=(",", ":"))
    task = SpecialistTask(
        task_id=f"flipper-{uuid4().hex}",
        caller="flipper-usb-bridge",
        timestamp=datetime.now(UTC),
        question="What does this device-reported firmware observation establish, and not establish?",
        evidence=[AgentEvidence(
            source_id="flipper-device-info",
            description=f"Read-only USB device_info response (self-reported, not attested): {serialized}",
        )],
    )
    return {
        "schema": "vessell.flipper-observation.v1",
        "command": "device_info",
        "fields": filtered,
        "fields_sha256": hashlib.sha256(serialized.encode()).hexdigest(),
        "task": task.model_dump(mode="json"),
        "submission": {"status": "not_requested"},
    }


def local_client(api_url: str, token: str) -> SpecialistClient:
    parsed = urlparse(api_url)
    if parsed.hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("Flipper evidence submission requires a loopback specialist API")
    return SpecialistClient(api_url, token)


def submit_observation(
    observation: dict[str, object], client: SpecialistClient,
) -> dict[str, object]:
    if urlparse(client.base_url).hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("Flipper evidence submission requires a loopback specialist API")
    task = SpecialistTask.model_validate_json(json.dumps(observation["task"]))
    receipt = client.submit(task)
    return {
        "status": "accepted", "job_id": receipt["id"], "state": receipt["state"],
        "released": receipt["state"] == "COMPLETED" and receipt["result"] is not None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vessell-flipper")
    parser.add_argument("--port", help="An enumerated Flipper USB port")
    parser.add_argument("--timeout", type=float, default=5.0)
    parser.add_argument("--output", type=Path, required=True, help="Private local JSON evidence file")
    parser.add_argument("--submit", action="store_true", help="Submit to the local specialist API")
    parser.add_argument("--api-url", default="http://127.0.0.1:8000")
    args = parser.parse_args(argv)
    evidence_saved = False
    try:
        output = validate_output_path(args.output)
        if output.exists():
            raise ValueError("Evidence output already exists; choose a new file")
        client = local_client(
            args.api_url, os.environ.get("VESSELL_AMBIENT_INGEST_TOKEN", ""),
        ) if args.submit else None
        fields = parse_device_info(read_device_info(select_port(args.port), args.timeout))
        observation = build_observation(fields)
        if client is not None:
            observation["submission"] = {"status": "pending"}
        write_output_text(output, json.dumps(observation, indent=2) + "\n")
        evidence_saved = True
        if client is not None:
            observation["submission"] = submit_observation(observation, client)
            write_output_text(output, json.dumps(observation, indent=2) + "\n")
        print(f"Saved read-only Flipper observation: {output}")
        if client is not None:
            print("Local specialist accepted the task; acceptance is not report release.")
        return 0
    except (FlipperBridgeError, SpecialistClientError, ValueError, OSError) as error:
        if evidence_saved and args.submit:
            print("Local evidence was saved; submission/receipt persistence was not confirmed.", file=sys.stderr)
        print(f"FLIPPER BRIDGE FAILED: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
