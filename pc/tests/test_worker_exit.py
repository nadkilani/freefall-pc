"""The worker's exit status is what the desktop app reads to tell a finished
task from one that ended early (pc/App.cs). On Windows the worker holds a
kill-on-close job: letting Python's shutdown release it ended the process with
status 0 after a failed or declined task (seen on the Windows runner with
pc/review_test.py). worker.leave exits while the job is still held."""
import subprocess
import sys
from pathlib import Path

PC = Path(__file__).resolve().parents[1]

PROGRAM = """
import atexit, sys
sys.path.insert(0, {pc!r})
from freefall_pc import worker
atexit.register(lambda: print("handler ran"))
sys.stdout.write("not yet flushed")
worker.leave({code}, {guard})
"""


def run(code, guard):
    return subprocess.run([sys.executable, "-c", PROGRAM.format(pc=str(PC), code=code, guard=guard)],
                          capture_output=True, text=True, timeout=60)


def test_with_a_job_the_worker_leaves_with_its_status_after_handlers_and_a_flush():
    for code in (0, 1):
        done = run(code, "object()")
        assert done.returncode == code
        assert done.stdout == "not yet flushedhandler ran\n"


def test_without_a_job_the_worker_exits_the_usual_way():
    done = run(1, "None")
    assert done.returncode == 1 and done.stdout == "not yet flushedhandler ran\n"


def test_main_leaves_through_the_guarded_exit_on_every_path():
    source = (PC / "freefall_pc" / "worker.py").read_text(encoding="utf-8")
    main = source[source.index("def main():"):]
    assert "sys.exit(" not in main and main.rstrip().endswith("leave(code, guard)")
