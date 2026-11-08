"""Human-controlled Flipper sessions against the separate native Hail test slice."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import select
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import IO, TypedDict
from uuid import uuid4

from vessell.ambient.models import AgentEvidence
from vessell.ambient.specialist import SpecialistTask
from vessell.flipper_bridge import FlipperBridgeError, _read_prompt, open_usb, select_port
from vessell.output_files import validate_output_path, write_output_text

ACTIONS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0), "ok": (0, 0)}
MAX_ACTIONS = 2000
SOURCE_FILES = ("slice.c", "slice.h", "worker.c")
LESSONS = (
    "Find collectibles at (6,1) and (1,6).",
    "A wall blocked that move; choose a different path.",
    "A collectible was reached.",
    "Both collectibles found; extract at (6,6).",
    "Extraction complete; OK starts a new practice round.",
)


class State(TypedDict):
    engine: str
    camera: str
    x: int
    y: int
    ticks: int
    collected: int
    complete: bool


class TransportTimeout(FlipperBridgeError):
    pass


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(game_dir: Path, output: Path) -> dict[str, object]:
    if output.exists():
        raise ValueError("Sandbox output must be a new directory")
    output = validate_output_path(output)
    root = game_dir.resolve()
    source = root / "homebrew"
    sources = {name: digest(source / name) for name in SOURCE_FILES}
    output.mkdir(parents=True, mode=0o700)
    worker = output / "hail-worker"
    result = subprocess.run(
        ["cc", "-std=c99", "-Wall", "-Wextra", "-Werror", "-pedantic",
         str(source / "slice.c"), str(source / "worker.c"), "-o", str(worker)],
        capture_output=True, text=True, timeout=60, check=False,
    )
    if result.returncode:
        raise FlipperBridgeError(f"Native slice compilation failed:\n{result.stdout}\n{result.stderr}")
    if sources != {name: digest(source / name) for name in SOURCE_FILES}:
        raise FlipperBridgeError("Game sources changed during sandbox preparation")
    metadata: dict[str, object] = {
        "schema": "vessell.flipper-sandbox-build.v1",
        "game_dir": str(root),
        "sources": sources,
        "worker_sha256": digest(worker),
        "scope": "Existing native test slice, not the browser campaign",
    }
    write_output_text(output / "build.json", json.dumps(metadata, indent=2) + "\n")
    return metadata


def validate_sandbox(sandbox: Path) -> dict[str, object]:
    validate_output_path(sandbox / "build.json")
    validate_output_path(sandbox / "hail-worker")
    metadata: object = json.loads((sandbox / "build.json").read_text())
    if (
        not isinstance(metadata, dict) or metadata.get("schema") != "vessell.flipper-sandbox-build.v1"
        or not isinstance(metadata.get("game_dir"), str)
        or not isinstance(metadata.get("sources"), dict)
        or metadata.get("worker_sha256") != digest(sandbox / "hail-worker")
    ):
        raise FlipperBridgeError("Sandbox build record or worker hash is invalid")
    source = Path(metadata["game_dir"]) / "homebrew"
    if metadata["sources"] != {name: digest(source / name) for name in SOURCE_FILES}:
        raise FlipperBridgeError("Game sources no longer match the reviewed sandbox build")
    return metadata


class Lines:
    def __init__(self, descriptor: int) -> None:
        self.descriptor = descriptor
        self.buffer = bytearray()

    def read(self, timeout: float) -> str:
        deadline = time.monotonic() + timeout
        while b"\n" not in self.buffer:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not select.select([self.descriptor], [], [], remaining)[0]:
                raise TransportTimeout("Sandbox transport timed out")
            chunk = os.read(self.descriptor, 128)
            if not chunk:
                raise FlipperBridgeError("Sandbox transport disconnected")
            self.buffer.extend(chunk)
            if len(self.buffer) > 1024:
                raise FlipperBridgeError("Sandbox transport line exceeds its bound")
        line, _, rest = self.buffer.partition(b"\n")
        self.buffer = bytearray(rest)
        try:
            return line.decode("ascii").rstrip("\r")
        except UnicodeDecodeError as error:
            raise FlipperBridgeError("Sandbox transport returned non-ASCII data") from error

    def prompt(self) -> None:
        if not re.search(rb"(?:^|\n)>: $", self.buffer):
            self.buffer.extend(_read_prompt(self.descriptor, 5))
        if not re.search(rb"(?:^|\n)>: $", self.buffer):
            raise FlipperBridgeError("Companion did not restore the CLI prompt")
        self.buffer.clear()


def send(descriptor: int, message: str) -> None:
    data = memoryview(message.encode("ascii"))
    deadline = time.monotonic() + 5
    while data:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([], [descriptor], [], remaining)[1]:
            raise FlipperBridgeError("Sandbox transport write timed out")
        count = os.write(descriptor, data)
        if count == 0:
            raise FlipperBridgeError("Sandbox transport write failed")
        data = data[count:]


def _integer(value: object) -> int:
    if type(value) is not int:
        raise FlipperBridgeError("Native worker returned a noninteger telemetry field")
    return value


def validate_state(value: object) -> State:
    expected = {"engine", "camera", "x", "y", "ticks", "collected", "complete"}
    if not isinstance(value, dict) or set(value) != expected:
        raise FlipperBridgeError("Native worker returned an invalid telemetry shape")
    if (
        value["engine"] != "hail-homebrew-slice/v1" or value["camera"] != "third-person-iso"
        or any(type(value[key]) is not int for key in ("x", "y", "ticks", "collected"))
        or type(value["complete"]) is not bool
    ):
        raise FlipperBridgeError("Native worker returned invalid telemetry types")
    for key in ("x", "y"):
        coordinate = value[key]
        if coordinate not in (256, 512, 768, 1024, 1280, 1536):
            raise FlipperBridgeError("Native worker returned an out-of-bounds position")
    ticks, collected = _integer(value["ticks"]), _integer(value["collected"])
    if not 0 <= ticks <= MAX_ACTIONS or not 0 <= collected <= 3:
        raise FlipperBridgeError("Native worker exceeded telemetry bounds")
    if value["complete"] and (
        value["collected"] != 3 or value["x"] != 1536 or value["y"] != 1536
    ):
        raise FlipperBridgeError("Native worker returned inconsistent completion")
    return {
        "engine": "hail-homebrew-slice/v1", "camera": "third-person-iso",
        "x": _integer(value["x"]), "y": _integer(value["y"]),
        "ticks": ticks, "collected": collected, "complete": value["complete"],
    }


class NativeWorker:
    def __init__(self, process: subprocess.Popen[bytes], stdin: IO[bytes], stdout: IO[bytes]) -> None:
        self.process = process
        self.stdin = stdin
        self.lines = Lines(stdout.fileno())

    def action(self, key: str, previous: State | None = None) -> State:
        if key not in ACTIONS:
            raise ValueError("Unknown sandbox action")
        if previous is None or (key == "ok" and previous["complete"]):
            message = "reset\n"
        else:
            dx, dy = ACTIONS[key]
            message = f"step {dx} {dy}\n"
        send(self.stdin.fileno(), message)
        return validate_state(json.loads(self.lines.read(5)))


@contextmanager
def native_worker(sandbox: Path) -> Iterator[NativeWorker]:
    validate_sandbox(sandbox)
    with (sandbox / f"worker-{uuid4().hex}.log").open("xb") as log:
        process = subprocess.Popen(
            [str((sandbox / "hail-worker").absolute())],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, bufsize=0,
        )
        try:
            if process.stdin is None or process.stdout is None:
                raise FlipperBridgeError("Native worker pipes were not created")
            yield NativeWorker(process, process.stdin, process.stdout)
        finally:
            if process.stdin is not None:
                process.stdin.close()
            try:
                code = process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
                raise FlipperBridgeError("Native sandbox worker failed to stop") from None
            finally:
                if process.stdout is not None:
                    process.stdout.close()
            if code:
                raise FlipperBridgeError(f"Native worker exited with status {code}; inspect its local log")


def lesson(previous: State, current: State, key: str) -> int:
    if current["complete"]:
        return 4
    if current["collected"] != previous["collected"]:
        return 3 if current["collected"] == 3 else 2
    if key != "ok" and not previous["complete"] and (
        current["x"], current["y"]
    ) == (previous["x"], previous["y"]):
        return 1
    return 3 if current["collected"] == 3 else 0


def frame(nonce: str, sequence: int, state: State, explanation: int) -> str:
    if not re.fullmatch(r"[0-9a-f]{32}", nonce) or not 0 <= sequence <= MAX_ACTIONS:
        raise ValueError("Invalid sandbox frame identity")
    validate_state(state)
    if explanation not in range(len(LESSONS)):
        raise ValueError("Invalid sandbox lesson")
    x, y = state["x"] // 256, state["y"] // 256
    return (
        f"FRAME {nonce} {sequence} {x} {y} {state['ticks']} "
        f"{state['collected']} {int(bool(state['complete']))} {explanation}\n"
    )


def key_event(line: str, nonce: str, expected_sequence: int) -> str:
    match = re.fullmatch(r"HAIL/1 KEY ([0-9a-f]{32}) ([1-9][0-9]{0,3}) (up|down|left|right|ok)", line)
    if (
        match is None or match[1] != nonce
        or int(match[2]) != expected_sequence or expected_sequence > MAX_ACTIONS
    ):
        raise FlipperBridgeError("Invalid, stale or out-of-order Flipper key event")
    return match[3]


def save_session(path: Path, record: dict[str, object], events: list[dict[str, object]]) -> None:
    wall_hits = sum(event["lesson"] == 1 for event in events)
    task = SpecialistTask(
        task_id=path.stem, caller="flipper-human-sandbox", timestamp=datetime.now(UTC),
        question="What does this fictional human-controlled native-slice practice run demonstrate?",
        evidence=[AgentEvidence(
            source_id="sandbox-telemetry",
            description=f"Fictional game telemetry: {len(events)} human key events, "
                        f"{wall_hits} blocked moves. No live campaign, model training or repository edits.",
        )],
    )
    payload = {
        **record, "events": events, "summary": {"actions": len(events), "wall_hits": wall_hits},
        "task": task.model_dump(mode="json"),
    }
    write_output_text(path, json.dumps(payload, indent=2) + "\n")


def play(sandbox: Path, port: Path, duration: int = 1800) -> Path:
    if type(duration) is not int or not 1 <= duration <= 1800:
        raise ValueError("Sandbox duration must be 1-1800 seconds")
    metadata = validate_sandbox(sandbox)
    path = sandbox / f"session-{uuid4().hex}.json"
    record: dict[str, object] = {
        "schema": "vessell.flipper-human-session.v1", "build": metadata,
        "status": "connecting", "scope": "Fictional native slice; human key input only",
    }
    events: list[dict[str, object]] = []
    save_session(path, record, events)
    try:
        with native_worker(sandbox) as worker, open_usb(port) as descriptor:
            send(descriptor, "\r")
            _read_prompt(descriptor, 5)
            send(descriptor, "hail_sandbox\r")
            lines = Lines(descriptor)
            deadline = time.monotonic() + 5
            for _ in range(16):
                try:
                    line = lines.read(max(0.01, deadline - time.monotonic()))
                except TransportTimeout as error:
                    raise FlipperBridgeError(
                        "Hail companion is absent or did not respond; review/install it first"
                    ) from error
                if line == "HAIL/1 READY":
                    break
                if ">:" in line or line.startswith("HAIL/1 ERROR"):
                    raise FlipperBridgeError("Reviewed Hail companion is not available on this device")
            else:
                raise FlipperBridgeError("Hail companion did not return its protocol greeting")
            nonce = uuid4().hex
            state = worker.action("ok")
            record["initial"] = state
            record["status"] = "running"
            save_session(path, record, events)
            send(descriptor, f"START {nonce}\n" + frame(nonce, 0, state, 0))
            deadline = time.monotonic() + duration
            companion_exited = False
            try:
                while len(events) < MAX_ACTIONS:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        record["status"] = "duration_limit"
                        break
                    try:
                        line = lines.read(min(remaining, 100))
                    except TransportTimeout:
                        record["status"] = (
                            "duration_limit" if time.monotonic() >= deadline else "inactive_timeout"
                        )
                        break
                    if line == "HAIL/1 BYE":
                        record["status"] = "human_exit"
                        companion_exited = True
                        break
                    key = key_event(line, nonce, len(events) + 1)
                    current = worker.action(key, state)
                    explanation = lesson(state, current, key)
                    events.append({
                        "sequence": len(events) + 1, "key": key,
                        "state": current, "lesson": explanation,
                    })
                    state = current
                    save_session(path, record, events)
                    send(descriptor, frame(nonce, len(events), state, explanation))
                    print(LESSONS[explanation])
                else:
                    record["status"] = "action_limit"
            finally:
                if not companion_exited:
                    send(descriptor, "QUIT\n")
                lines.prompt()
    except (FlipperBridgeError, OSError, ValueError, subprocess.SubprocessError) as error:
        record["status"] = "failed"
        record["error"] = str(error)
        save_session(path, record, events)
        raise
    save_session(path, record, events)
    return path


def replay(sandbox: Path, session: Path) -> int:
    if session.resolve().parent != sandbox.resolve():
        raise ValueError("Replay session must be inside the selected sandbox")
    validate_output_path(session)
    if session.stat().st_size > 2 * 1024 * 1024:
        raise ValueError("Replay session exceeds 2 MiB")
    record = json.loads(session.read_text())
    if (
        not isinstance(record, dict) or record.get("schema") != "vessell.flipper-human-session.v1"
        or record.get("build") != validate_sandbox(sandbox)
        or not isinstance(record.get("events"), list) or len(record["events"]) > MAX_ACTIONS
    ):
        raise FlipperBridgeError("Invalid or mismatched replay record")
    with native_worker(sandbox) as worker:
        state = worker.action("ok")
        if validate_state(record.get("initial")) != state:
            raise FlipperBridgeError("Replay initial state differs")
        for sequence, event in enumerate(record["events"], 1):
            if (
                not isinstance(event, dict) or type(event.get("sequence")) is not int
                or event.get("sequence") != sequence
                or not isinstance(event.get("key"), str) or event["key"] not in ACTIONS
            ):
                raise FlipperBridgeError("Replay contains invalid action ordering")
            current = worker.action(event["key"], state)
            if (
                validate_state(event.get("state")) != current
                or type(event.get("lesson")) is not int
                or event.get("lesson") != lesson(state, current, event["key"])
            ):
                raise FlipperBridgeError(f"Replay differs at action {sequence}")
            state = current
    return len(record["events"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vessell-flipper-sandbox")
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("prepare", help="Compile only the separate native test slice")
    build.add_argument("--game-dir", required=True, type=Path)
    build.add_argument("--output", required=True, type=Path)
    live = commands.add_parser("play", help="Accept human buttons from the reviewed companion")
    live.add_argument("--sandbox", required=True, type=Path)
    live.add_argument("--port")
    live.add_argument("--duration", type=int, default=1800)
    check = commands.add_parser("replay", help="Verify recorded actions offline; no device control")
    check.add_argument("--sandbox", required=True, type=Path)
    check.add_argument("--session", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "prepare":
            prepare(args.game_dir, args.output)
            print(f"Prepared separate native test slice: {args.output}")
        elif args.command == "play":
            path = play(args.sandbox, select_port(args.port), args.duration)
            print(f"Saved human-controlled sandbox session: {path}")
        else:
            print(f"Verified {replay(args.sandbox, args.session)} recorded sandbox actions")
        return 0
    except (FlipperBridgeError, OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"FLIPPER SANDBOX FAILED: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
