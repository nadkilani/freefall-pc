"""Time fresh offline workers. Pass one or more folders containing JumpMaster.exe."""
import argparse
import json
import os
from pathlib import Path
import statistics
import subprocess
import threading
import time


def measure(stage):
    runtime = stage / "runtime"
    request = dict(approved=True, vendor="fake", mode="dry-run", model="demo",
                   task="Show a simulated example", desktop=True)
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("FREEFALL_") and not k.endswith("_API_KEY")}
    start = time.perf_counter()
    with subprocess.Popen(
        [runtime / "python.exe", "-I", "-B", "-u", "bridge.py"], cwd=runtime, env=env,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW,
    ) as worker:
        timeout = threading.Timer(25, worker.kill)
        timeout.start()
        try:
            worker.stdin.write(json.dumps(request).encode() + b"\n")
            worker.stdin.flush()  # Keep the desktop connection open until done.
            events = []
            first = None
            for raw in worker.stdout:
                kind = json.loads(raw)["kind"]
                events.append(kind)
                if first is None and kind in {"step", "reply", "point", "preview"}:
                    first = time.perf_counter()
            if worker.wait() or first is None or "error" in events or events[-1] != "done":
                raise RuntimeError(f"Worker failed in {stage}: {events}")
            return (first - start) * 1000, (time.perf_counter() - start) * 1000
        finally:
            timeout.cancel()
            if worker.poll() is None:
                worker.kill()


def stats(samples):
    return round(statistics.median(samples)), round(
        statistics.quantiles(samples, n=100, method="inclusive")[94]
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stages", nargs="+", type=Path)
    parser.add_argument("--runs", type=int, default=12)
    args = parser.parse_args()
    if args.runs < 2:
        parser.error("Need at least two measured runs")
    results = {stage.resolve(): [] for stage in args.stages}
    for stage in results:
        measure(stage)  # Warm filesystem caches equally.
    for i in range(args.runs):
        for stage in (results if i % 2 == 0 else reversed(results)):
            results[stage].append(measure(stage))
    for stage, samples in results.items():
        first, total = zip(*samples)
        print(stage, len(samples), "runs, p50/p95 ms, first", stats(first), "exit", stats(total))
