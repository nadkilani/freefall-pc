"""Compare two native clients against the same private, disposable Win32 window."""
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


async def measure(exe, fixture, hwnd, identity):
    done = asyncio.get_running_loop().create_future()
    async def mock(ws):
        async def send(kind, **data):
            await ws.send(json.dumps(dict(type=kind, session="test", data=data)))

        async def receive(kind):
            while True:
                event = await asyncio.wait_for(ws.recv(), 5)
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
            idle = 0
            while True:
                frame = await receive("ax.elements")
                if time.perf_counter()-start > 12:
                    break
                if time.perf_counter()-start > 5:
                    idle += 1
            assert ctypes.windll.user32.SendMessageW(hwnd, 0x8002, 0, 0)
            await asyncio.sleep(.18)
            assert not await press(frame), "stale element acted on"
            await send("task.updated", task_id=1, state="done", title="test")
            stats = lambda xs: (round(statistics.median(xs)), round(statistics.quantiles(xs,n=100,method="inclusive")[94]))
            print(exe, "p50/p95 ms", stats(delay), stats(act), "idle frames in 7s", idle)
            done.set_result(True)
        except Exception as exc:
            done.set_exception(exc)

    async with serve(mock, "127.0.0.1", 0, max_size=8 << 20, logger=ws_logger()) as server:
        port = server.sockets[0].getsockname()[1]
        proc = await asyncio.create_subprocess_exec(exe, "--brain", f"ws://127.0.0.1:{port}/v1/session",
            "--mode", "background", "--private", "freefall-fixture", "--text", "fixture", "--seconds", "65",
            env=dict(os.environ, FREEFALL_PC_TARGET=identity), creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            await asyncio.wait_for(done, 65)
            assert await asyncio.wait_for(proc.wait(), 4) == 0
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()


def main():
    for exe in sys.argv[1:]:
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
                asyncio.run(measure(exe, fixture, hwnd, f"{fixture.pid}-{times[0]}"))
            finally:
                fixture.terminate()
            assert len(fixture.stdout.read().splitlines()) == 12


if __name__ == "__main__":
    main()
