import json
import os
import shutil
import threading
from pathlib import Path

import pytest

import vessell.flipper_sandbox as sandbox
from vessell.ambient.specialist import SpecialistTask
from vessell.flipper_bridge import FlipperBridgeError

NONCE = "0123456789abcdef0123456789abcdef"


def state(**changes):
    return {
        "engine": "hail-homebrew-slice/v1", "camera": "third-person-iso",
        "x": 256, "y": 256, "ticks": 0, "collected": 0, "complete": False, **changes,
    }


@pytest.fixture
def prepared(tmp_path):
    if not shutil.which("cc"):
        pytest.skip("Native C compiler required for synthetic worker fixture")
    source = tmp_path / "game" / "homebrew"
    source.mkdir(parents=True)
    (source / "slice.c").write_text("/* Synthetic adapter fixture. */\nint synthetic_fixture;\n")
    (source / "slice.h").write_text("/* Synthetic adapter fixture. */\n")
    (source / "worker.c").write_text(r'''
#include <stdio.h>
#include <string.h>
int main(void) {
    int x=1,y=1,ticks=0,collected=0,complete=0,dx,dy;
    char line[128];
    while(fgets(line,sizeof(line),stdin)) {
        if(!strcmp(line,"reset\n")) {x=1;y=1;ticks=0;collected=0;complete=0;}
        else if(sscanf(line,"step %d %d",&dx,&dy)==2 && !complete) {
            ++ticks;
            if(x+dx>=1 && x+dx<=6 && y+dy>=1 && y+dy<=6) {x+=dx;y+=dy;}
            if(x==6 && y==1) collected|=1;
            if(x==1 && y==6) collected|=2;
            if(x==6 && y==6 && collected==3) complete=1;
        }
        printf("{\"engine\":\"hail-homebrew-slice/v1\",\"camera\":\"third-person-iso\","
               "\"x\":%d,\"y\":%d,\"ticks\":%d,\"collected\":%d,\"complete\":%s}\n",
               x*256,y*256,ticks,collected,complete?"true":"false");
        fflush(stdout);
    }
    return 0;
}
''')
    output = tmp_path / "sandbox"
    sandbox.prepare(tmp_path / "game", output)
    return output, source


@pytest.mark.parametrize("changes", [
    {"x": True}, {"complete": 1}, {"x": 257}, {"y": 0}, {"ticks": 2001},
    {"collected": 4}, {"engine": "other"}, {"complete": True},
])
def test_invalid_telemetry_is_rejected(changes):
    with pytest.raises(FlipperBridgeError):
        sandbox.validate_state(state(**changes))


@pytest.mark.parametrize("line", [
    f"HAIL/1 KEY {NONCE} 2 up", f"HAIL/1 KEY {NONCE} 01 up",
    "HAIL/1 KEY ffffffffffffffffffffffffffffffff 1 up",
    f"HAIL/1 KEY {NONCE} 1 shell", f"HAIL/1 KEY {NONCE} 1 up extra",
])
def test_stale_duplicate_and_unknown_actions_are_rejected(line):
    with pytest.raises(FlipperBridgeError):
        sandbox.key_event(line, NONCE, 1)


def test_frame_and_lessons():
    assert sandbox.key_event(f"HAIL/1 KEY {NONCE} 1 up", NONCE, 1) == "up"
    assert sandbox.frame(NONCE, 0, state(), 0) == f"FRAME {NONCE} 0 1 1 0 0 0 0\n"
    assert sandbox.lesson(state(), state(ticks=1), "left") == 1
    assert sandbox.lesson(state(), state(x=1536, collected=1), "right") == 2
    assert sandbox.lesson(state(collected=1), state(y=1536, collected=3), "down") == 3
    assert sandbox.lesson(state(), state(x=1536, y=1536, collected=3, complete=True), "right") == 4


def test_source_or_worker_changes_block_execution(prepared):
    output, source = prepared
    assert sandbox.validate_sandbox(output)["scope"].startswith("Existing native")
    with pytest.raises(ValueError, match="new directory"):
        sandbox.prepare(source.parent, output)
    (source / "slice.c").write_text("/* changed */")
    with pytest.raises(FlipperBridgeError, match="sources no longer match"):
        sandbox.validate_sandbox(output)


def test_worker_tampering_blocks_execution(prepared):
    output, _ = prepared
    (output / "hail-worker").write_bytes(b"changed")
    with pytest.raises(FlipperBridgeError, match="worker hash"):
        sandbox.validate_sandbox(output)


@pytest.mark.skipif(os.name != "posix", reason="POSIX USB emulator")
def test_human_usb_protocol_full_session_and_offline_replay(prepared):
    import pty

    output, _ = prepared
    master, slave = pty.openpty()
    errors = []
    actions = ["right"] * 5 + ["left"] * 5 + ["down"] * 5 + ["right"] * 5

    def companion():
        try:
            lines = sandbox.Lines(master)

            def command():
                data = bytearray()
                while not data.endswith(b"\r"):
                    import select

                    assert select.select([master], [], [], 5)[0]
                    data.extend(os.read(master, 1))
                return bytes(data)

            assert command() == b"\r"
            os.write(master, b"\r\n>: ")
            assert command() == b"hail_sandbox\r"
            os.write(master, b"\r\nHAIL/1 READY\r\n")
            start = lines.read(5)
            nonce = start.removeprefix("START ")
            assert lines.read(5).startswith(f"FRAME {nonce} 0 ")
            for sequence, key in enumerate(actions, 1):
                os.write(master, f"HAIL/1 KEY {nonce} {sequence} {key}\r\n".encode())
                assert lines.read(5).startswith(f"FRAME {nonce} {sequence} ")
            os.write(master, b"HAIL/1 BYE\r\n\r\n>: ")
        except (AssertionError, OSError, FlipperBridgeError) as error:
            errors.append(error)

    thread = threading.Thread(target=companion)
    thread.start()
    try:
        path = sandbox.play(output, Path(os.ttyname(slave)), duration=30)
        thread.join(5)
        assert not thread.is_alive() and not errors
        record = json.loads(path.read_text())
        assert record["status"] == "human_exit"
        assert record["events"][-1]["state"]["complete"] is True
        assert sandbox.replay(output, path) == 20
        task = SpecialistTask.model_validate_json(json.dumps(record["task"]))
        assert task.caller == "flipper-human-sandbox"
        assert "Fictional" in task.evidence[0].description
        record["events"][0]["state"]["x"] = 1536
        path.write_text(json.dumps(record))
        with pytest.raises(FlipperBridgeError, match="Replay differs"):
            sandbox.replay(output, path)
    finally:
        thread.join(6)
        os.close(master)
        os.close(slave)


def test_bounded_lines_and_partial_disconnect():
    read, write = os.pipe()
    try:
        os.write(write, b"x" * 1100)
        with pytest.raises(FlipperBridgeError, match="bound"):
            sandbox.Lines(read).read(1)
    finally:
        os.close(read)
        os.close(write)
    read, write = os.pipe()
    os.write(write, b"partial")
    os.close(write)
    try:
        with pytest.raises(FlipperBridgeError, match="disconnected"):
            sandbox.Lines(read).read(1)
    finally:
        os.close(read)


def test_prepare_cli_and_failed_input_report_explicitly(tmp_path, capsys):
    assert sandbox.main(["prepare", "--game-dir", str(tmp_path), "--output", str(tmp_path / "out")]) == 2
    assert "FAILED" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()
