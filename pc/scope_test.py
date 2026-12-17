"""Select each of two same-name test apps, then reject stale identities."""
import asyncio
import ctypes
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fixture_test import bridge, root


def spawn():
    return subprocess.Popen([root / "clients/target/debug/freefall-fixture.exe"],
                            stdout=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)


def identify(fixture):
    assert fixture.stdout.readline().startswith(b"ready pid=")
    times = (ctypes.c_uint64 * 4)()
    assert ctypes.windll.kernel32.GetProcessTimes(ctypes.c_void_p(fixture._handle),
        *[ctypes.byref(times, i * 8) for i in range(4)])
    return f"{fixture.pid}-{times[0]}"


async def click(identity):
    return await asyncio.wait_for(bridge.run(dict(task="Click Press me", mode="background",
        vendor="controls", model="controls", app="freefall-fixture", approved=True, identity=identity)), 15)


async def main():
    bridge.job_guard().Detach()
    with spawn() as first:
        try:
            old = identify(first)
            with spawn() as second:
                try:
                    new = identify(second)
                    status = [await click(old), await click(new)]
                    # An older creation time must never fall back to the other process.
                    stale = await click(new.split("-")[0] + "-1")
                    first.terminate()
                    first.wait(timeout=5)
                    closed = await click(old)
                finally:
                    second.terminate()
                counts = [len(first.stdout.read().splitlines()), len(second.stdout.read().splitlines())]
        finally:
            if first.poll() is None:
                first.terminate()
        print("same-name fixture", status, counts, "stale", stale, "closed", closed)
        assert stale != 0 and closed != 0 and status == [0, 0] and counts == [1, 1]


if __name__ == "__main__":
    asyncio.run(main())
