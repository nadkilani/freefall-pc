"""Windows practice checks with the packaged worker and a disposable WPF app.

No user-selected target, network model, real microphone or foreground input.
Run: python pc/bench_practice.py dist/JumpMaster --rounds 20 --compare
"""
import argparse
import asyncio
import ctypes
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
from time import perf_counter

CASES = (
    ("guide", "Show me Add star", None, None),
    ("star", "Click Add star", None, b"1 star"),
    ("decline", "Click Send", False, None),
    ("approve", "Click Send", True, b"receipt 1"),
    ("reset", "Click Reset", None, b"reset"),
)


def identity(pid):
    kernel = ctypes.windll.kernel32
    kernel.OpenProcess.restype = ctypes.c_void_p
    h = kernel.OpenProcess(0x1000, False, pid)
    if not h:
        raise OSError("Practice window exited")
    try:
        times = (ctypes.c_uint64 * 4)()
        if not kernel.GetProcessTimes(ctypes.c_void_p(h), *[ctypes.byref(times, i * 8) for i in range(4)]):
            raise OSError("Cannot identify practice process")
        return f"{pid}-{times[0]}"
    finally:
        kernel.CloseHandle(ctypes.c_void_p(h))


async def terminate(child):
    if child.returncode is None:
        try:
            child.kill()
        except ProcessLookupError:
            pass
    await asyncio.wait_for(child.wait(), 5)


async def observe(window, changes):
    while line := await window.stdout.readline():
        changes.append((line.strip(), perf_counter()))


async def one(runtime, warm, window, changes, case):
    name, command, approve, expected = case
    target = identity(window.pid)
    request = dict(approved=True, vendor="controls", model="controls", desktop=True,
                   app="JumpMasterPractice", identity=target, task=command,
                   mode="guide" if name == "guide" else "background")
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("FREEFALL_") and not k.endswith("_API_KEY")}
    offset = len(changes)
    start = perf_counter()
    worker = await asyncio.create_subprocess_exec(
        str(runtime / "python.exe"), "-I", "-B", "bridge.py", *(["--warm"] if warm else []),
        cwd=runtime, env=env, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
    kinds = []
    response = None
    try:
        if warm:
            await asyncio.sleep(2)
            start = perf_counter()
        worker.stdin.write(json.dumps(request).encode() + b"\n")
        await worker.stdin.drain()
        while raw := await worker.stdout.readline():
            event = json.loads(raw)
            kind = event["kind"]
            kinds.append(kind)
            if kind == "review":
                if approve is None or kinds.count(kind) != 1 or window.returncode is not None:
                    raise RuntimeError(f"Unexpected review on {name}")
                if identity(window.pid) != target or len(changes) != offset:
                    raise RuntimeError("Practice changed before review")
                worker.stdin.write(json.dumps(dict(op="review", id=event["id"], approve=approve)).encode() + b"\n")
                await worker.stdin.drain()
            if kind == "point" and name == "guide" and response is None:
                response = perf_counter()
        status = await worker.wait()
        end = perf_counter()
    finally:
        await terminate(worker)
        worker.stdin.close()
    # Allow the fixture's redirected output to arrive independently of the worker.
    await asyncio.sleep(0.08)
    observed = changes[offset:]
    if [value for value, _ in observed] != ([expected] if expected else []):
        raise RuntimeError(f"Unexpected practice side effects on {name}")
    if kinds.count("review") != int(approve is not None) or (status == 0) != (approve is not False):
        raise RuntimeError(f"Unexpected outcome on {name} ({status}, {kinds[-6:]})")
    if name == "guide" and response is None:
        raise RuntimeError("No guide point")
    if expected:
        response = observed[0][1]
    return {"scenario": name, "worker": "warm" if warm else "cold",
            "response_ms": round((response - start) * 1000, 1) if response else None,
            "complete_ms": round((end - start) * 1000, 1)}


async def run(args):
    stage = args.stage.resolve()
    results = []
    with tempfile.TemporaryDirectory() as scratch:
        window = await asyncio.create_subprocess_exec(
            str(stage / "JumpMasterPractice.exe"), "--check", cwd=scratch,
            stdout=asyncio.subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
        changes = []
        reader = None
        try:
            if (await asyncio.wait_for(window.stdout.readline(), 40)).strip() != b"ready":
                raise RuntimeError("Practice did not start")
            reader = asyncio.create_task(observe(window, changes))
            for i in range(args.rounds):
                warm = args.compare and i % 2 == 1
                for case in CASES:
                    result = await asyncio.wait_for(one(stage / "runtime", warm, window, changes, case), 40)
                    results.append(result)
                    print(json.dumps(dict(round=i + 1, **result)), flush=True)
        finally:
            await terminate(window)
            if reader:
                await reader
    if [v for v, _ in changes] != [c[3] for c in CASES if c[3]] * args.rounds:
        raise RuntimeError("Unexpected final practice trace")
    for mode in ("cold", "warm"):
        for name, *_ in CASES:
            col = "complete_ms" if name == "decline" else "response_ms"
            times = sorted(r[col] for r in results if r["worker"] == mode and r["scenario"] == name)
            if times:
                print(mode, name, col, "n", len(times), "median", round(statistics.median(times), 1),
                      "p95", times[math.ceil(0.95 * len(times)) - 1])
    print("Passed", len(results), "practice checks")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--compare", action="store_true", help="pre-start the worker on even rounds")
    options = parser.parse_args()
    if options.rounds < 1:
        parser.error("Need at least one round")
    asyncio.run(run(options))
