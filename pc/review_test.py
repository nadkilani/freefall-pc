"""A local Send button writes to stdout only. No email client or provider."""
import asyncio
import ctypes
import os
import subprocess

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fixture_test import bridge, root


async def check():
    guard = bridge.job_guard()
    with subprocess.Popen([root / "clients/target/debug/freefall-fixture.exe"], stdout=subprocess.PIPE,
                          env=dict(os.environ, FIXTURE_SEND="1"), creationflags=subprocess.CREATE_NO_WINDOW) as fixture:
        try:
            assert fixture.stdout.readline().startswith(b"ready pid=")
            times = (ctypes.c_uint64*4)()
            assert ctypes.windll.kernel32.GetProcessTimes(ctypes.c_void_p(fixture._handle), *[ctypes.byref(times, i*8) for i in range(4)])
            hwnd = ctypes.windll.user32.FindWindowW(None, "Freefall Fixture")
            pid = ctypes.c_uint()
            ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            assert pid.value == fixture.pid
            req = dict(task="Click Send", approved=True, vendor="controls", model="controls",
                       mode="background", app="freefall-fixture", identity=f"{fixture.pid}-{times[0]}")
            decisions = bridge.Decisions()
            original = bridge.report
            reviews, changed = [], []
            def capture(kind, text="", **attrs):
                original(kind, text, **attrs)
                if kind == "review":
                    reviews.append(case)
                    if case == "changed":
                        changed.append(ctypes.windll.user32.SendMessageW(hwnd, 0x8001, 0, 0))
                    decisions.reply(dict(id=attrs["id"], approve=case != "decline"))
                    decisions.reply(dict(id=attrs["id"], approve=True))
            bridge.report = capture
            for case in ("decline", "changed", "allow"):
                print(case)
                await asyncio.wait_for(bridge.run(req, decisions), 20)
                assert reviews[-1:] == [case]
            assert len(reviews) == 3 and changed == [1], changed
        finally:
            fixture.terminate()
            print(output := fixture.stdout.read())
        assert output.splitlines() == [b"pressed name=changed"]


if __name__ == "__main__":
    asyncio.run(check())
