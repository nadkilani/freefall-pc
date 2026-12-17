"""How long Live takes to start on this machine, cold and on a pre-started worker.

No key and no network: the offline demo's Live service stands in for the real
one, so this times our own part of the start (the worker, the native client,
the first screen frame, the first audio reaching the model). The real service
adds its own connect time on top.

It runs the packaged worker exactly as the app does (bridge.py in the stage's
runtime), prints a small table and writes it to the job summary. It gates
nothing: any failure prints what happened and exits 0.
"""
import base64
import json
import os
from pathlib import Path
import queue
import statistics
import subprocess
import sys
import threading
import time

root = Path(__file__).resolve().parents[1]
STAGE = root / "dist" / os.getenv("PC_STAGE", "JumpMaster")
RUNS = 5
STAGES = ["worker_ready", "client_connected", "live_on", "first_frame", "first_audio"]
REQUEST = dict(vendor="fake", model="demo", key="", task="", context="", instructions="", desktop=True,
               mode="dry-run", app="", identity="", approved=True, live={"provider": "fake", "speak": False})
AUDIO = json.dumps({"op": "audio", "pcm": base64.b64encode(b"\1\0" * 4800).decode(), "seq": 1}).encode() + b"\n"


def once(runtime, warm):
    """One start. The ms after the request was written at which each stage was reported."""
    args = [str(runtime / "python.exe"), "-I", "-B", "bridge.py"] + (["--warm"] if warm else [])
    child = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             cwd=str(runtime), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    lines = queue.Queue()
    threading.Thread(target=lambda: [lines.put(raw) for raw in iter(child.stdout.readline, b"")] and None,
                     daemon=True).start()
    marks = {}
    try:
        if warm:
            time.sleep(3.0)  # the spare worker has loaded everything, as it has when a person presses Live
        start = time.perf_counter()
        child.stdin.write(json.dumps(REQUEST).encode() + b"\n")
        child.stdin.flush()
        end = start + 25
        while time.perf_counter() < end:
            try:
                raw = lines.get(timeout=0.5)
            except queue.Empty:
                if child.poll() is not None:
                    break
                continue
            try:
                event = json.loads(raw)
            except ValueError:
                continue
            kind = event.get("kind")
            if kind == "live_timing":
                marks.setdefault(event.get("stage"), (time.perf_counter() - start) * 1000)
                if event.get("stage") == "worker_ready":
                    if event.get("startup_ms") is not None:
                        marks["worker own start"] = float(event["startup_ms"])
                    child.stdin.write(AUDIO)
                    child.stdin.flush()
                if event.get("stage") == "first_audio":
                    break
            elif kind == "error":
                marks["error"] = str(event.get("text") or event)[:200]
                break
            elif kind in ("done", "stopped"):
                break
        try:
            child.stdin.write(b'{"op":"live_stop"}\n')
            child.stdin.flush()
            child.stdin.close()
        except OSError:
            pass
        try:
            child.wait(timeout=15)
        except subprocess.TimeoutExpired:
            pass
    finally:
        if child.poll() is None:
            child.kill()
    return marks


def main():
    runtime = STAGE / "runtime"
    if not (runtime / "python.exe").exists() or not (runtime / "bridge.py").exists():
        print("Live start bench skipped: no packaged runtime at", runtime)
        return
    table = ["| Stage (ms after the press) | Cold worker | Pre-started worker |", "|---|---|---|"]
    results = {}
    for warm in (False, True):
        rows = [once(runtime, warm) for _ in range(RUNS)]
        results[warm] = rows
        for row in rows:
            print("RESULT", "warm" if warm else "cold",
                  " ".join("%s=%s" % (k.replace(" ", "_"), v if isinstance(v, str) else round(v))
                           for k, v in row.items()))

    def cell(warm, stage):
        values = [row[stage] for row in results[warm] if isinstance(row.get(stage), float)]
        return "%.0f (%d of %d runs)" % (statistics.median(values), len(values), RUNS) if values else "not reported"

    for stage in ["worker own start"] + STAGES:
        table.append("| %s | %s | %s |" % (stage.replace("_", " "), cell(False, stage), cell(True, stage)))
    text = "\n".join(["### Live start on this machine, demo Live service (medians)", ""] + table) + "\n"
    print(text)
    summary = os.getenv("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as out:
            out.write(text + "\n")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # never fails a build
        print("Live start bench did not finish:", type(error).__name__, error)
    sys.exit(0)
