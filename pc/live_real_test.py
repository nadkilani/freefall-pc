"""Opt-in: a real Live voice session on this Windows desktop, timed.

Runs only when LIVE_TEST_GEMINI_KEY is set (the workflow passes the repository
secret GEMINI_API_KEY under that name, so nothing else in the build reads it;
without it this prints "skipped" and exits 0). It calls the Gemini Live
service, so each run costs a little.

What runs is what a person's PC runs: the packaged worker (bridge.py in the
stage's runtime), the native client and the real Live model. The microphone is
a recorded request sent as `audio` control lines, exactly as the app sends it.
The target is our own disposable fixture window, never a user's app.

It prints one RESULT line per spoken request: the seconds from the end of the
speech to the fixture reporting the press. It gates nothing: a slow or failed
run prints what happened and still exits 0, so the service being slow never
fails a build.
"""
import base64
import ctypes
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import threading
import time
import wave

root = Path(__file__).resolve().parents[1]
STAGE = root / "dist" / os.getenv("PC_STAGE", "JumpMaster")  # verify.ps1 sets an absolute path
CLIPS = root / "benchmarks" / "live-gemini"
RATE = 24000
CHUNK = RATE * 2 * 40 // 1000  # 40 ms of PCM16 mono, as the app sends
QUIET = b"\0" * CHUNK


def clip(name):
    with wave.open(str(CLIPS / name)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (RATE, 1, 2), name
        return w.readframes(w.getnframes())


class Lines:
    """A process's stdout as timestamped lines, read on a thread."""

    def __init__(self, stream):
        self.items = []
        self.cond = threading.Condition()
        threading.Thread(target=self._read, args=(stream,), daemon=True).start()

    def _read(self, stream):
        for raw in iter(stream.readline, b""):
            with self.cond:
                self.items.append((time.monotonic(), raw.decode("utf-8", "replace").rstrip()))
                self.cond.notify_all()

    def wait(self, test, after=0, timeout=30.0):
        """The first (time, line) at index >= after that passes `test`, or None."""
        end = time.monotonic() + timeout
        with self.cond:
            while True:
                for i in range(after, len(self.items)):
                    if test(self.items[i][1]):
                        return i, self.items[i]
                left = end - time.monotonic()
                if left <= 0:
                    return None
                self.cond.wait(left)

    def count(self):
        with self.cond:
            return len(self.items)


def kind(line, name):
    return line.startswith('{"kind": "' + name + '"')


def session(mode, requests, key, fixture, pressed):
    """One Live session: every clip in `requests` spoken once. Returns rows."""
    times = (ctypes.c_uint64 * 4)()
    assert ctypes.windll.kernel32.GetProcessTimes(
        ctypes.c_void_p(fixture._handle), *[ctypes.byref(times, i * 8) for i in range(4)]
    )
    req = dict(
        desktop=True, approved=True, vendor="controls", model="controls", key="", task="", context="",
        instructions="", mode=mode, app="freefall-fixture", identity=f"{fixture.pid}-{times[0]}",
        live={"provider": "gemini-live", "speak": True}, live_key=key,
    )
    started = time.monotonic()
    worker = subprocess.Popen(
        [str(STAGE / "runtime" / "python.exe"), "-I", "-B", "bridge.py"], cwd=str(STAGE / "runtime"),
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    out = Lines(worker.stdout)
    lock = threading.Lock()
    seq = [0]

    def send(op, **fields):
        with lock:
            worker.stdin.write((json.dumps(dict(op=op, **fields)) + "\n").encode())
            worker.stdin.flush()

    def audio(pcm):
        seq[0] += 1
        send("audio", pcm=base64.b64encode(pcm).decode(), seq=seq[0])

    rows = []
    try:
        worker.stdin.write((json.dumps(req) + "\n").encode())
        worker.stdin.flush()
        on = out.wait(lambda s: kind(s, "live_state") and '"on": true' in s, timeout=60)
        if on is None:
            tail = [s for _, s in out.items[-12:] if "live_key" not in s]
            print("RESULT", mode, "start FAILED: Live did not turn on in 60 s", tail, flush=True)
            return rows
        print(f"RESULT {mode} start {on[1][0] - started:.2f} s from starting the worker to Live on", flush=True)
        # The microphone never stops: quiet goes out between requests, at real-time pace.
        speaking = threading.Event()
        stop = threading.Event()

        def room():
            while not stop.is_set():
                if not speaking.is_set():
                    audio(QUIET)
                time.sleep(0.04)

        threading.Thread(target=room, daemon=True).start()
        time.sleep(1.5)
        for name, want in requests:
            pcm = clip(name)
            before_out, before_press = out.count(), pressed.count()
            speaking.set()
            t0 = time.monotonic()
            for n, i in enumerate(range(0, len(pcm), CHUNK)):
                audio(pcm[i:i + CHUNK].ljust(CHUNK, b"\0"))
                wait = t0 + (n + 1) * 0.04 - time.monotonic()
                if wait > 0:
                    time.sleep(wait)
            spoken = time.monotonic()
            speaking.clear()
            press = pressed.wait(lambda s: s.startswith("pressed"), after=before_press, timeout=25)
            step = out.wait(lambda s: kind(s, "step") or kind(s, "completed"), after=before_out, timeout=0.01)
            voice = out.wait(lambda s: kind(s, "voice"), after=before_out, timeout=0.01)
            row = dict(mode=mode, clip=name,
                       pressed=None if press is None else round(press[1][0] - spoken, 2),
                       first_step=None if step is None else round(step[1][0] - spoken, 2),
                       first_voice=None if voice is None else round(voice[1][0] - spoken, 2),
                       got=None if press is None else press[1][1], want=want)
            row["right"] = press is not None and press[1][1] == want
            rows.append(row)
            print("RESULT", json.dumps(row), flush=True)
            time.sleep(3.0)  # let the reply finish; a second press here would be a repeat
            extra = pressed.count() - before_press - (1 if press else 0)
            if extra:
                print(f"RESULT {mode} {name} EXTRA presses after the first: {extra}", flush=True)
        stop.set()
        send("live_stop")
        try:
            worker.wait(15)
        except subprocess.TimeoutExpired:
            print("RESULT", mode, "the worker did not end 15 s after live_stop", flush=True)
    finally:
        if worker.poll() is None:
            worker.kill()
    for _, line in out.items:
        if kind(line, "usage") and '"phase": "live"' in line or kind(line, "error") or kind(line, "task_report"):
            print("WORKER", line[:1500], flush=True)
    return rows


def main():
    key = os.environ.get("LIVE_TEST_GEMINI_KEY", "").strip()
    if not key:
        print("Live real test skipped: LIVE_TEST_GEMINI_KEY is not set")
        return
    requests = [("click_press_me.wav", "pressed name=")] * 4 + [("type_and_press.wav", "pressed name=hello")]
    missing = [n for n, _ in requests if not (CLIPS / n).exists()]
    if missing:
        print("Live real test skipped: missing clips", sorted(set(missing)))
        return
    rows = []
    for mode in ("background", "drive"):
        with subprocess.Popen([root / "clients/target/debug/freefall-fixture.exe"], stdout=subprocess.PIPE,
                              creationflags=subprocess.CREATE_NO_WINDOW) as fixture:
            try:
                first = fixture.stdout.readline()
                assert first.startswith(b"ready pid="), first
                pressed = Lines(fixture.stdout)
                rows += session(mode, requests, key, fixture, pressed)
            except Exception as exc:  # noqa: BLE001 - this test reports, it never fails a build
                print("RESULT", mode, "FAILED:", type(exc).__name__, str(exc).replace(key, "<key>")[:300], flush=True)
            finally:
                fixture.terminate()
    for mode in ("background", "drive"):
        got = [r["pressed"] for r in rows if r["mode"] == mode and r["clip"] == "click_press_me.wav" and r["pressed"]]
        if got:
            print(f"RESULT {mode} click: median {statistics.median(got):.2f} s from end of speech to the press, "
                  f"{len(got)} of 4 pressed, range {min(got):.2f} to {max(got):.2f}", flush=True)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary and rows:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("### Live voice on this runner, real Gemini Live\n\n| mode | clip | end of speech to press (s) | right |\n|---|---|---|---|\n")
            for r in rows:
                f.write(f"| {r['mode']} | {r['clip']} | {r['pressed']} | {r['right']} |\n")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        print("Live real test FAILED to run:", type(exc).__name__, flush=True)
    sys.exit(0)
