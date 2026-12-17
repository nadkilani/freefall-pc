"""A local Send button writes to stdout only. No email client or provider."""
import asyncio
import ctypes
import json
import os
import subprocess

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fixture_test import bridge, root
from freefall_pc import events  # noqa: E402
from freefall_pc.features import review  # noqa: E402


async def check(button="Send"):
    bridge.job_guard().Detach()
    with subprocess.Popen([root / "clients/target/debug/freefall-fixture.exe"], stdout=subprocess.PIPE,
                          env=dict(os.environ, FIXTURE_SEND=button.lower()), creationflags=subprocess.CREATE_NO_WINDOW) as fixture:
        try:
            assert fixture.stdout.readline().startswith(b"ready pid=")
            times = (ctypes.c_uint64*4)()
            assert ctypes.windll.kernel32.GetProcessTimes(ctypes.c_void_p(fixture._handle), *[ctypes.byref(times, i*8) for i in range(4)])
            hwnd = ctypes.windll.user32.FindWindowW(None, "Freefall Fixture")
            pid = ctypes.c_uint()
            ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            assert pid.value == fixture.pid
            req = dict(task="Click "+button, approved=True, vendor="controls", model="controls", desktop=True,
                       mode="background", app="freefall-fixture", identity=f"{fixture.pid}-{times[0]}")
            original = events.report
            reviews, changed = [], []
            def capture(kind, text="", **attrs):
                original(kind, text, **attrs)
                if kind == "review":
                    reviews.append(case)
                    if case == "changed":
                        changed.append(ctypes.windll.user32.SendMessageW(hwnd, 0x8001, 0, 0))
                    review.reply(dict(id=attrs["id"], approve=case != "decline"))
                    review.reply(dict(id=attrs["id"], approve=True))
            events.report = capture
            for case in ("decline", "changed", "allow"):
                print(case)
                await asyncio.wait_for(bridge.run(req), 20)
                assert reviews[-1:] == [case]
            assert len(reviews) == 3 and changed == [1], changed
            events.report = original
            # Exercise the actual anonymous pipe, including wrong, late and missing decisions.
            slow = os.getenv("PC_SLOW_REVIEW") == "1"
            for case in ["closed", "declined", "approved"] + (["expired"] if slow else []):
                proc = await asyncio.create_subprocess_exec(sys.executable, "-I", "-B", str(Path(bridge.__file__)),
                    stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
                try:
                    proc.stdin.write(json.dumps(req).encode()+b"\n")
                    while True:
                        packet = json.loads(await asyncio.wait_for(proc.stdout.readline(), 10))
                        if packet["kind"] == "review":
                            break
                    # Answers are control lines on the worker's stdin (pc/ARCHITECTURE.md).
                    proc.stdin.write(b'{"op":"review","id":"wrong","approve":true}\n')
                    if case == "closed":
                        proc.stdin.close()
                    elif case == "expired":
                        start = asyncio.get_running_loop().time()
                        while True:
                            notice = json.loads(await asyncio.wait_for(proc.stdout.readline(), 52))
                            if notice["kind"] == "dismiss":
                                break
                        elapsed = asyncio.get_running_loop().time() - start
                        print("Review expired after", round(elapsed, 2), "seconds")
                        assert 43 <= elapsed <= 51 and notice["id"] == packet["id"]
                    else:
                        if case == "approved" and slow:
                            await asyncio.sleep(32)
                        decision = dict(op="review", id=packet["id"], approve=case=="approved")
                        proc.stdin.write(json.dumps(decision).encode()+b"\n")
                    status=await asyncio.wait_for(proc.wait(), 10)
                    # On a failure, the worker's own event lines say how the task ended.
                    rest = (await proc.stdout.read()).decode(errors="replace")[-3000:] if case != "closed" else ""
                    if case == "approved":
                        print(rest)
                    assert (status == 0) == (case == "approved"), (case,status,rest)
                finally:
                    if proc.returncode is None:
                        proc.kill()
                        await proc.wait()
        finally:
            fixture.terminate()
            print(output := fixture.stdout.read())
        assert output.splitlines() == [b"pressed name=changed"]*2


if __name__ == "__main__":
    asyncio.run(check("Confirm" if "--confirm" in sys.argv else "Send"))
