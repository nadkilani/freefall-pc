"""Compare two native clients against the same private, disposable Win32 window.

    runtime/python.exe -I -B pc/bench_screen.py OLD.exe NEW.exe [--json results.json]

For each client: how long from a visible change in the window to the first
frame that shows it, how long from that frame to the action being done
(median and 95th percentile over 12 changes), and how many screen frames
and bytes it sends a minute while the window does not change. The table
ends with the client's stated caps (clients/core/src/session.rs). --json
also writes the numbers to a file, to compare runs later."""
import asyncio
import ctypes
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time

from freefall.server import ws_logger
from websockets.asyncio.server import serve

ROOT = Path(__file__).resolve().parents[1]
IDLE_SECONDS = 7
TASK = "fixture"
# clients/core/src/session.rs MAX_CAPTURES_PER_MINUTE, MAX_FRAME_BYTES_PER_MINUTE
CAP_FRAMES_PER_MINUTE = 240
CAP_BYTES_PER_MINUTE = 2_048_000 * 60


def stats(xs):
    """(median, 95th percentile), whole milliseconds."""
    return round(statistics.median(xs)), round(statistics.quantiles(xs, n=100, method="inclusive")[94])


def table(rows):
    """The results as a plain table a person can read, one client a row."""
    head = ["Client", "Change to frame ms", "Frame to action ms", "Idle frames a minute", "Idle MB a minute"]
    lines = [head, ["", "median / 95th", "median / 95th", "", ""]]
    for r in rows:
        lines.append([r["client"], "{} / {}".format(*r["change_to_frame_ms"]),
                      "{} / {}".format(*r["frame_to_action_ms"]), str(r["idle_frames_per_minute"]),
                      "{:.1f}".format(r["idle_bytes_per_minute"] / 1e6)])
    width = [max(len(line[i]) for line in lines) for i in range(len(head))]
    out = ["  ".join(cell.ljust(w) for cell, w in zip(line, width)).rstrip() for line in lines]
    out.append("Caps: at most {} frames and {:.0f} MB a minute.".format(
        CAP_FRAMES_PER_MINUTE, CAP_BYTES_PER_MINUTE / 1e6))
    return "\n".join(out)


async def measure(exe, fixture, hwnd, identity):
    done = asyncio.get_running_loop().create_future()
    media = {"on": False, "frames": 0, "bytes": 0}

    async def mock(ws):
        async def send(kind, **data):
            await ws.send(json.dumps(dict(type=kind, session="test", data=data)))

        async def receive(kind):
            while True:
                event = await asyncio.wait_for(ws.recv(), 5)
                if isinstance(event, bytes) and media["on"]:
                    media["frames"] += 1
                    media["bytes"] += len(event)
                if isinstance(event, str) and (packet := json.loads(event))["type"] == kind:
                    return packet["data"]

        async def press(frame):
            await send("computer.commands", cmds=[dict(cmd_id=str(frame["frame_seq"]), line="press #2",
                       frame_seq=frame["frame_seq"], mode="background", element=dict(table=frame["table"], n=2))])
            return (await receive("computer.command.results"))["results"][0]["ok"]

        try:
            await receive("session.create")
            await send("session.created", session="test", brain="fixture")
            first = await receive("ax.elements")
            assert any(el["n"] == 2 and "Press me" in str(el) for el in first["elements"])
            delay, act = [], []
            for n in range(12):
                await asyncio.sleep(.04 + .02 * (n % 4))
                ctypes.windll.user32.SendMessageW(hwnd, 0x8001, n % 2, 0)
                changed = time.perf_counter()
                while True:
                    frame = await receive("ax.elements")
                    value = "next" if n % 2 else "changed"
                    if any(el.get("value") == value for el in frame.get("elements", [])):
                        break
                observed = time.perf_counter()
                delay.append((observed - changed)*1000)
                assert await press(frame)
                act.append((time.perf_counter() - observed)*1000)
            # Warm up the backoff before measuring steady-state idle traffic.
            await asyncio.sleep(4)
            await receive("ax.elements")
            start = time.perf_counter()
            while True:
                frame = await receive("ax.elements")
                if time.perf_counter()-start > 5 + IDLE_SECONDS:
                    break
                media["on"] = time.perf_counter()-start > 5
            media["on"] = False
            assert ctypes.windll.user32.SendMessageW(hwnd, 0x8002, 0, 0)
            await asyncio.sleep(.18)
            assert not await press(frame), "stale element acted on"
            # RunEnd ignores completion for a different request on this session.
            await send("task.updated", task_id=1, state="done", title=TASK)
            done.set_result({
                "client": str(exe), "change_to_frame_ms": stats(delay), "frame_to_action_ms": stats(act),
                "idle_frames_per_minute": round(media["frames"] * 60 / IDLE_SECONDS),
                "idle_bytes_per_minute": round(media["bytes"] * 60 / IDLE_SECONDS)})
        except Exception as exc:
            done.set_exception(exc)

    async with serve(mock, "127.0.0.1", 0, max_size=8 << 20, logger=ws_logger()) as server:
        port = server.sockets[0].getsockname()[1]
        proc = await asyncio.create_subprocess_exec(exe, "--brain", f"ws://127.0.0.1:{port}/v1/session",
            "--mode", "background", "--private", "freefall-fixture", "--text", TASK, "--seconds", "65",
            env=dict(os.environ, FREEFALL_PC_TARGET=identity), creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            result = await asyncio.wait_for(done, 65)
            assert await asyncio.wait_for(proc.wait(), 4) == 0
            return result
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()


def main():
    args, save = sys.argv[1:], None
    if "--json" in args:
        i = args.index("--json")
        save, args = Path(args[i + 1]), args[:i] + args[i + 2:]
    rows = []
    for exe in args:
        with subprocess.Popen([ROOT/"clients/target/debug/freefall-fixture.exe"], stdout=subprocess.PIPE,
                              creationflags=subprocess.CREATE_NO_WINDOW) as fixture:
            try:
                assert fixture.stdout.readline().startswith(b"ready pid=")
                times = (ctypes.c_uint64*4)()
                assert ctypes.windll.kernel32.GetProcessTimes(ctypes.c_void_p(fixture._handle), *[ctypes.byref(times, i*8) for i in range(4)])
                hwnd = ctypes.windll.user32.FindWindowW(None, "Freefall Fixture")
                pid = ctypes.c_uint()
                ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                assert pid.value == fixture.pid
                rows.append(asyncio.run(measure(exe, fixture, hwnd, f"{fixture.pid}-{times[0]}")))
            finally:
                fixture.terminate()
            assert len(fixture.stdout.read().splitlines()) == 12
    print(table(rows))
    if save:
        save.write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
