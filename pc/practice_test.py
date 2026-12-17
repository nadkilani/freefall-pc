"""Exercise the packaged practice window, never a user's application."""
import asyncio
import ctypes
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fixture_test import bridge


async def check():
    bridge.job_guard().Detach()
    child = await asyncio.create_subprocess_exec(
        str(bridge.ROOT / "JumpMasterPractice.exe"), "--check",
        stdout=asyncio.subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    original = bridge.report
    try:
        assert (await asyncio.wait_for(child.stdout.readline(), 12)).strip() == b"ready"
        ctypes.windll.kernel32.OpenProcess.restype = ctypes.c_void_p
        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, child.pid)
        assert handle
        times = (ctypes.c_uint64 * 4)()
        try:
            assert ctypes.windll.kernel32.GetProcessTimes(
                ctypes.c_void_p(handle), *[ctypes.byref(times, i * 8) for i in range(4)]
            )
        finally:
            ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(handle))
        req = dict(approved=True, vendor="controls", model="controls", app="JumpMasterPractice",
                   identity=f"{child.pid}-{times[0]}")
        for mode, task, approval in [
            ("guide", "Show me Add star", None),
            ("background", "Click Add star", None),
            ("background", "Click Send", False),
            ("background", "Click Send", True),
            ("background", "Click Reset", None),
        ]:
            decisions = bridge.Decisions()
            events = []

            def report(kind, text="", **attrs):
                events.append(kind)
                original(kind, text, **attrs)
                if kind == "review":
                    decisions.reply(dict(id=attrs["id"], approve=approval is True))

            bridge.report = report
            status = await asyncio.wait_for(bridge.run(dict(req, mode=mode, task=task), decisions), 20)
            assert (status == 0) == (approval is not False), (task, status)
            assert events.count("review") == int(approval is not None), (task, events)
            if mode == "guide":
                assert "point" in events
    finally:
        bridge.report = original
        if child.returncode is None:
            child.terminate()
        output, _ = await asyncio.wait_for(child.communicate(), 5)
    assert output.splitlines() == [b"1 star", b"receipt 1", b"reset"], output
    print("Practice passed Guide, Add star, decline, approve once and Reset")


if __name__ == "__main__":
    asyncio.run(check())
