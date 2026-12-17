"""Check a built Jump Master worker with developer Python and psutil on Windows."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

import psutil


def exercise(runtime, case, **changes):
    request = dict(approved=True, vendor="fake", mode="dry-run", model="demo",
                   task="Show a simulated example", desktop=True)
    request.update(changes)
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("FREEFALL_") and not k.endswith("_API_KEY")}
    seen = set()
    interrupted = False
    args = [runtime / "python.exe", "-I", "-B", "-u", "bridge.py"]
    with tempfile.TemporaryFile() as output, subprocess.Popen(
        args, cwd=runtime, env=env, stdin=subprocess.PIPE, stdout=output,
        creationflags=subprocess.CREATE_NO_WINDOW
    ) as worker:
        try:
            parent = psutil.Process(worker.pid)
            deadline = time.monotonic() + 25
            worker.stdin.write(json.dumps(request, ensure_ascii=False).encode() + b"\n")
            worker.stdin.flush()
            if case == "startup":
                worker.stdin.close()
            while worker.poll() is None:
                try:
                    # CREATE_NO_WINDOW can still give the worker a console host.
                    for child in parent.children():
                        if child.name().lower() == "freefall-windows.exe":
                            seen.add(child)
                except psutil.NoSuchProcess:
                    pass
                if seen and not interrupted and case in ("disconnect", "terminate"):
                    if case == "terminate":
                        worker.kill()
                    else:
                        worker.stdin.close()
                    interrupted = True
                if time.monotonic() > deadline:
                    raise TimeoutError(case)
                time.sleep(0.01)
        finally:
            if worker.poll() is None:
                worker.kill()
                worker.wait(timeout=5)
            _, alive = psutil.wait_procs(list(seen), timeout=2)
            for child in alive:
                try:
                    child.kill()
                except psutil.NoSuchProcess:
                    pass
            if alive:
                raise AssertionError(f"{case} left a native child running")
        output.seek(0)
        events = [json.loads(line)["kind"] for line in output]
        if case in ("no-consent", "bad-mode", "too-long"):
            passed = not seen and worker.returncode != 0 and events == ["error"]
        elif case in ("disconnect", "terminate", "startup"):
            passed = (interrupted or case == "startup") and worker.returncode != 0
        else:
            passed = worker.returncode == 0 and "done" in events and "error" not in events
        if not passed:
            raise AssertionError(f"{case} exit={worker.returncode} events={events} children={len(seen)}")
        print(f"PASS {case}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path, help="Folder containing JumpMaster.exe")
    runtime = parser.parse_args().stage.resolve() / "runtime"
    exercise(runtime, "normal")
    exercise(runtime, "no-consent", vendor="lmstudio", approved=False)
    exercise(runtime, "disconnect")
    exercise(runtime, "bad-mode", mode="drive")
    exercise(runtime, "terminate")
    exercise(runtime, "too-long", task="z" * 3001)
    exercise(runtime, "startup")
    exercise(runtime, "unicode", task="Écran — test 漢字")
