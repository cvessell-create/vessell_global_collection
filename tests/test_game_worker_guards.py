import subprocess
import sys


def test_missing_worker_pipes_raise_and_cleanup_under_optimized_python(tmp_path):
    (tmp_path / "index.html").write_text("fictional fixture")
    script = """
import sys
from pathlib import Path
from unittest.mock import patch
from vessell.game_bridge import framework_play
class Worker:
    stdin = stdout = stderr = None
    killed = waited = False
    def kill(self): self.killed = True
    def wait(self): self.waited = True
worker = Worker()
with patch('vessell.game_bridge.subprocess.Popen', return_value=worker):
    try:
        framework_play(Path(sys.argv[1]), 1)
    except RuntimeError as error:
        if str(error) != 'Game worker pipes could not be opened.':
            raise
    else:
        raise RuntimeError('Missing pipes were accepted')
if not (worker.killed and worker.waited):
    raise RuntimeError('Worker was not cleaned up')
"""
    result = subprocess.run([sys.executable, "-O", "-c", script, str(tmp_path)],
                            capture_output=True, text=True, timeout=30, check=False)
    assert result.returncode == 0, result.stderr
