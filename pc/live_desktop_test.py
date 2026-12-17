"""Live voice on the default settings, on this Windows desktop, with no key.

The app's defaults are the whole desktop (no app chosen) and Drive. This runs
that request through the packaged worker (bridge.py in the stage's runtime),
the native client and our disposable fixture window, and once more in
Background with the fixture chosen as the app, and prints both in one table.

Only the Live service is replaced. The request names the real provider
(gemini-live) with a placeholder key, as the app sends it; the worker runs as
a child of this script (`--worker`), which swaps the brain's Live backend
factory (freefall.live.make_backend) for the scripted one in
freefall/live/fake.py and refuses any connection off this machine. The
scripted model behaves as a real one: when it hears a request (a tone sent
as `audio` lines, as the app sends the microphone) it waits for the screen
list it was sent ("[Screen list]"), finds the fixture's button in it by name
and answers `act` `click #N` with that number. The second request types into
the Name field (`click #N`, `type "hello"`, `click #M`), and the fixture
prints `pressed name=hello`.

It prints one RESULT line per mode and a job-summary table: whether a screen
list arrived and how many lines it had, whether the button was in it, the
seconds from Live on to the first list, from the model's act to the
fixture's `pressed` line, whether the real pointer was on the button after
the press, and whether the typed text reached the field. It gates nothing:
every failure prints what happened, and it exits 0.

pc/tests/test_live_desktop.py runs the same script and the same worker child
on Linux against a stand-in client.
"""

import base64
import json
import math
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import threading
import time
from collections import deque

HERE = Path(__file__).resolve().parent
root = HERE.parent
STAGE = root / "dist" / os.getenv("PC_STAGE", "JumpMaster")  # verify.ps1 sets an absolute path
RUNTIME = STAGE / "runtime"
FIXTURE = root / "clients/target/debug/freefall-fixture.exe"
BUTTON = "Press me"
TYPED = "hello"
# The request carries a key, as the app's does; it never leaves this machine.
PLACEHOLDER_KEY = "offline-test-placeholder"
RATE = 24000
CHUNK = RATE * 2 * 40 // 1000  # 40 ms of PCM16 mono, as the app sends
QUIET = b"\0" * CHUNK
LIST_WAIT_S = 15.0  # the scripted model waits this long for a list with what it needs
PRESS_WAIT_S = 15.0
SCRIPTED_NAME = "test-script:desktop"  # what live_state reports as the provider
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# ------------------------------------------------------------ the scripted model
# `#12 button "Press me"`, `#3 field "Name" = "x"`: number, role, name.
LINE = re.compile(r'^#(\d+) (\S+)(?: "((?:[^"\\]|\\.)*)")?')
SECRET = re.compile(r"pass(word|code)?|\bpin\b|secret", re.I)


def entries(text):
    """(number, role, name) for each line of a screen list."""
    out = []
    for line in (text or "").splitlines():
        m = LINE.match(line.strip())
        if m:
            out.append((int(m.group(1)), m.group(2), (m.group(3) or "").replace('\\"', '"')))
    return out


def button_number(text, name=BUTTON):
    """The list number of the button named `name` (exact name first, then a
    name that contains it), or None."""
    found = [(n, nm) for n, role, nm in entries(text) if role == "button" and name.casefold() in nm.casefold()]
    exact = [n for n, nm in found if nm.casefold() == name.casefold()]
    return (exact or [n for n, _ in found] or [None])[0]


def field_number(text):
    """The list number of the fixture's Name field: a text field named like
    "Name", else the first text field that is not named like a secret."""
    fields = [(n, nm) for n, role, nm in entries(text) if role in ("field", "textfield") and not SECRET.search(nm)]
    named = [n for n, nm in fields if "name" in nm.casefold()]
    return (named or [n for n, _ in fields] or [None])[0]


def press_turn(report, wait_s=LIST_WAIT_S):
    """The first request: click the button, by its number in the list."""

    async def turn(backend):
        text = await backend.wait_context(lambda t: button_number(t) is not None, wait_s)
        n = button_number(text)
        if n is None:
            report("test_act", lines=[], reason="no screen list named the button in %.0f s" % wait_s)
            return [("transcript_out", {"text": "I cannot see the button."})]
        lines = [f"click #{n}"]
        report("test_act", lines=lines)
        return [("act", {"lines": lines})]

    return turn


def type_turn(report, wait_s=LIST_WAIT_S, typed=TYPED):
    """The second request: type into the Name field, then press the button."""

    def ready(t):
        return button_number(t) is not None and field_number(t) is not None

    async def turn(backend):
        text = await backend.wait_context(ready, wait_s)
        if text is None:
            report("test_act", lines=[], reason="no screen list named a text field and the button in %.0f s" % wait_s)
            return [("transcript_out", {"text": "I cannot see the field."})]
        lines = [f"click #{field_number(text)}", 'type "%s"' % typed, f"click #{button_number(text)}"]
        report("test_act", lines=lines)
        return [("act", {"lines": lines})]

    return turn


def scripted_backend(report, silence_ms=300):
    """The brain's scripted Live backend with this test's two turns. Every
    screen list it is sent and every tool result is reported."""
    from freefall.live.fake import FakeLiveBackend

    class Backend(FakeLiveBackend):
        async def send_context(self, text):
            ok = await super().send_context(text)
            if ok:
                report(
                    "test_list", text, lines=len(entries(text)), button=button_number(text), field=field_number(text)
                )
            return ok

        async def send_tool_result(self, call_id, name, result):
            report("test_result", json.dumps(result)[:1500], name=name, ok=result.get("ok"))
            await super().send_tool_result(call_id, name, result)

    backend = Backend("desktop", script=[press_turn(report), type_turn(report)], silence_ms=silence_ms)
    # The brain lets a backend named fake:... act only in Dry-run, Guide or a
    # bound Background app (Session.scripted_ok: the offline demo must never
    # drive a real desktop). This one stands in for a real model on our own
    # fixture, so it goes by a name of its own and acts as a real model may.
    backend.name = SCRIPTED_NAME
    return backend


# ------------------------------------------------------------ the worker child
def worker_main(settings, factory=None):
    """`--worker [SETTINGS_JSON]`: the packaged worker, as the app starts it,
    with the scripted Live backend. SETTINGS_JSON (tests only): {"client":
    path of a stand-in native client}. `factory(report, silence_ms)`: the
    scripted backend (pc/live_apps_test.py passes its own), else this test's."""
    if (RUNTIME / "bridge.py").exists():
        sys.path.insert(0, str(RUNTIME))
    else:  # a checkout without a packaged stage (Linux tests): this checkout's worker and brain
        sys.path.append(str(HERE))
        if (root / "src" / "freefall").is_dir():
            sys.path.insert(0, str(root / "src"))
    import bridge
    import freefall.live
    from freefall_pc import events, worker

    def loopback(event, args):
        if (
            event == "socket.connect"
            and len(args) > 1
            and isinstance(args[1], tuple)
            and args[1]
            and args[1][0] not in ("127.0.0.1", "::1", "localhost")
        ):
            events.report("test_network", str(args[1][0])[:100])
            raise ConnectionRefusedError("this test does not leave the machine")

    sys.addaudithook(loopback)
    if settings.get("client"):
        worker._client_path = settings["client"]

    def make_backend(spec, config, silence_ms=300, **kw):
        return (factory or scripted_backend)(lambda kind, text="", **f: events.report(kind, text, **f), silence_ms)

    freefall.live.make_backend = make_backend
    bridge.main()


# ------------------------------------------------------------ this side
class Lines:
    """A process's output as timestamped lines, read on a thread."""

    def __init__(self, stream, on_line=None, keep=None):
        self.items = deque(maxlen=keep) if keep else []
        self.cond = threading.Condition()
        self.on_line = on_line
        threading.Thread(target=self._read, args=(stream,), daemon=True).start()

    def _read(self, stream):
        try:
            for raw in iter(stream.readline, b""):
                self._add(raw)
        except (OSError, ValueError):
            pass  # the pipe was closed while the process ended

    def _add(self, raw):
        line = raw.decode("utf-8", "replace").rstrip()
        with self.cond:
            self.items.append((time.monotonic(), line))
            self.cond.notify_all()
        if self.on_line is not None:
            try:
                self.on_line(line)
            except Exception:  # noqa: BLE001 - a reply that fails is seen in what follows
                pass

    def wait(self, test, after=0, timeout=30.0):
        """The first (index, (time, line)) at index >= after that passes `test`, or None."""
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

    def lines(self):
        with self.cond:
            return [line for _, line in self.items]


def kind(line, name):
    return line.startswith('{"kind": "' + name + '"')


def event(line):
    try:
        data = json.loads(line)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def tone(seconds=0.5, hz=440.0, amp=0.3):
    n = int(seconds * RATE)
    return struct.pack(f"<{n}h", *(int(amp * 32767 * math.sin(2 * math.pi * hz * i / RATE)) for i in range(n)))


def request(mode, app="", identity=""):
    """The request the app sends for Live: whole desktop when no app is chosen."""
    req = dict(
        vendor="gemini",
        model="gemini-test",
        key=PLACEHOLDER_KEY,
        task="",
        context="",
        instructions="",
        desktop=True,
        mode=mode,
        app=app,
        identity=identity,
        approved=True,
        live={"provider": "gemini-live", "speak": True},
        live_key=PLACEHOLDER_KEY,
    )
    if not app:
        req["whole"] = True
    return req


def worker_command(settings=None, script=None):
    """This script (or `script`) as the worker child, in the stage's runtime when there is one."""
    python = RUNTIME / "python.exe"
    exe = str(python) if python.exists() else sys.executable
    cmd = [exe, "-I", "-B", str(Path(script or __file__).resolve()), "--worker"]
    return cmd + ([json.dumps(settings)] if settings else [])


class NotOn(Exception):
    """Live did not turn on."""


def session(label, req, cmd, env=None, fixture=None, log=print):
    """One Live session with two spoken requests. `fixture`: the Win32
    fixture (Fixture), or None where there is none (Linux). Returns a row."""
    row = dict(
        mode=req["mode"],
        scope="one app" if req.get("app") else "whole desktop",
        label=label,
        provider=None,
        live_on_s=None,
        list_s=None,
        list_lines=None,
        first_list_button=None,
        button_listed=False,
        act=None,
        act_to_press_s=None,
        pressed=None,
        pointer_on_button=None,
        cursor_event_on_button=None,
        type_act=None,
        type_to_press_s=None,
        typed=None,
        reviews=0,
        results=[],
        errors=[],
        network=[],
        ended=None,
    )
    started = time.monotonic()
    proc = subprocess.Popen(
        cmd,
        cwd=str(RUNTIME if RUNTIME.exists() else HERE),
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=NO_WINDOW,
    )
    lock = threading.Lock()
    seq = [0]

    def send(op, **fields):
        with lock:
            try:
                proc.stdin.write((json.dumps(dict(op=op, **fields)) + "\n").encode())
                proc.stdin.flush()
            except OSError:
                pass

    def answer_review(line):
        # The gate's review, if it asks: approve it, as the person would (counted).
        if kind(line, "review"):
            row["reviews"] += 1
            send("review", id=event(line).get("id"), approve=True)

    out = Lines(proc.stdout, on_line=answer_review)
    err = Lines(proc.stderr, keep=60)
    stop = threading.Event()
    speaking = threading.Event()

    def audio(pcm):
        seq[0] += 1
        send("audio", pcm=base64.b64encode(pcm).decode(), seq=seq[0])

    def room():
        # The microphone never stops: quiet between requests, at real-time pace.
        while not stop.is_set():
            if not speaking.is_set():
                audio(QUIET)
            time.sleep(0.04)

    def speak():
        pcm = tone()
        speaking.set()
        t0 = time.monotonic()
        for n, i in enumerate(range(0, len(pcm), CHUNK)):
            audio(pcm[i : i + CHUNK].ljust(CHUNK, b"\0"))
            wait = t0 + (n + 1) * 0.04 - time.monotonic()
            if wait > 0:
                time.sleep(wait)
        speaking.clear()

    def pressed_after(act, before):
        """Seconds from the act line to the fixture's pressed line (and the line)."""
        if fixture is None or act is None:
            return None, None
        press = fixture.pressed.wait(lambda s: s.startswith("pressed"), after=before, timeout=PRESS_WAIT_S)
        if press is None:
            return None, None
        return round(press[1][0] - act[1][0], 3), press[1][1]

    try:
        proc.stdin.write((json.dumps(req) + "\n").encode())
        proc.stdin.flush()
        # Live on, or the worker said why not (a refused request ends with `error`).
        on = out.wait(lambda s: kind(s, "live_state") or kind(s, "error") or kind(s, "done"), timeout=60)
        if on is None or event(on[1][1]).get("on") is not True:
            raise NotOn(on[1][1][:300] if on else "no live_state in 60 s")
        row["provider"] = event(on[1][1]).get("provider")
        row["live_on_s"] = round(on[1][0] - started, 3)
        threading.Thread(target=room, daemon=True).start()
        first = out.wait(lambda s: kind(s, "test_list"), timeout=LIST_WAIT_S)
        if first is not None:
            data = event(first[1][1])
            row["list_s"] = round(first[1][0] - on[1][0], 3)
            row["list_lines"] = data.get("lines")
            row["first_list_button"] = data.get("button") is not None
            log(f"FIRST LIST {label}:\n" + str(data.get("text", ""))[:3000])

        # Request 1: click the button by its number.
        before_out = out.count()
        before_press = fixture.pressed.count() if fixture else 0
        cursor_before = fixture.cursor() if fixture else None
        speak()
        act = out.wait(lambda s: kind(s, "test_act"), after=before_out, timeout=LIST_WAIT_S + 10)
        row["act"] = event(act[1][1]).get("lines") if act else None
        if act and not row["act"]:
            row["errors"].append("model: " + str(event(act[1][1]).get("reason")))
        if row["act"]:
            row["act_to_press_s"], row["pressed"] = pressed_after(act, before_press)
            if fixture is not None:
                rect, cursor = fixture.button_rect(), fixture.cursor()
                row["pointer_on_button"] = fixture.inside(cursor, rect)
                row["pointer"] = dict(before=cursor_before, after=cursor, button=rect)
                moved = [event(s) for s in out.lines()[act[0] :] if kind(s, "cursor")]
                if moved:
                    row["cursor_event_on_button"] = fixture.inside((moved[0].get("x"), moved[0].get("y")), rect)
            result = out.wait(lambda s: kind(s, "test_result"), after=act[0], timeout=10)
            row["results"].append(event(result[1][1]).get("text") if result else "no tool result in 10 s")
        lists = [event(s) for s in out.lines() if kind(s, "test_list")]
        row["button_listed"] = any(x.get("button") is not None for x in lists)

        # Request 2: type into the Name field, then press the button.
        time.sleep(2.5)  # past the agent's repeat window and busy hold
        before_out = out.count()
        before_press = fixture.pressed.count() if fixture else 0
        speak()
        act = out.wait(lambda s: kind(s, "test_act"), after=before_out, timeout=LIST_WAIT_S + 10)
        row["type_act"] = event(act[1][1]).get("lines") if act else None
        if act and not row["type_act"]:
            row["errors"].append("model: " + str(event(act[1][1]).get("reason")))
        if row["type_act"]:
            row["type_to_press_s"], line = pressed_after(act, before_press)
            if fixture is not None:
                row["typed"] = line == "pressed name=" + TYPED
                row["typed_line"] = line
            result = out.wait(lambda s: kind(s, "test_result"), after=act[0], timeout=10)
            row["results"].append(event(result[1][1]).get("text") if result else "no tool result in 10 s")
        row["list_count"] = sum(1 for s in out.lines() if kind(s, "test_list"))
        stop.set()
        send("live_stop")
        try:
            proc.wait(15)
            row["ended"] = proc.returncode
        except subprocess.TimeoutExpired:
            row["errors"].append("the worker did not end 15 s after live_stop")
    except NotOn as exc:
        row["errors"].append(f"Live did not turn on: {exc}")
    except Exception as exc:  # noqa: BLE001 - this test reports, it never fails a build
        row["errors"].append(f"{type(exc).__name__}: {exc}"[:300])
    finally:
        stop.set()
        if proc.poll() is None:
            proc.kill()
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                pass
    for line in out.lines():
        if kind(line, "error"):
            row["errors"].append(str(event(line).get("text"))[:300])
        elif kind(line, "test_network"):
            row["network"].append(str(event(line).get("text")))
    row["worker_lines"] = out.lines()
    if row["errors"] or not row["act"] or any('"ok": true' not in r for r in row["results"]):
        row["stderr_tail"] = [s[:300] for s in err.lines()[-20:]]
    return row


# ------------------------------------------------------------ Windows only
class Fixture:
    """The disposable Win32 fixture window: its pressed lines, its button's
    rectangle and the real pointer, in physical pixels."""

    def __init__(self, proc):
        import ctypes
        from ctypes import wintypes

        self.ct, self.wt = ctypes, wintypes
        self.proc = proc
        u = self.user32 = ctypes.windll.user32
        u.FindWindowW.restype = ctypes.c_void_p
        u.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        u.GetDlgItem.restype = ctypes.c_void_p
        u.GetDlgItem.argtypes = [ctypes.c_void_p, ctypes.c_int]
        u.GetForegroundWindow.restype = ctypes.c_void_p
        self.pressed = Lines(proc.stdout)
        ready = self.pressed.wait(lambda s: s.startswith("ready pid="), timeout=20)
        assert ready is not None, "the fixture did not start in 20 s"
        self.hwnd = None
        end = time.monotonic() + 5
        while time.monotonic() < end and not self.hwnd:
            hwnd = u.FindWindowW("FreefallFixture", "Freefall Fixture")
            pid = wintypes.DWORD()
            if hwnd:
                u.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
            if hwnd and pid.value == proc.pid:
                self.hwnd = hwnd
            else:
                time.sleep(0.1)
        assert self.hwnd, "the fixture window was not found"

    def identity(self):
        """`pid-creation time`, as the app's app list names a running app."""
        ct = self.ct
        times = (ct.c_uint64 * 4)()
        assert ct.windll.kernel32.GetProcessTimes(
            ct.c_void_p(self.proc._handle), *[ct.byref(times, i * 8) for i in range(4)]
        )
        return f"{self.proc.pid}-{times[0]}"

    def to_front(self):
        """Bring the fixture to the foreground. True when it is there."""
        u, ct = self.user32, self.ct
        hwnd = ct.c_void_p(self.hwnd)
        u.ShowWindow(hwnd, 9)  # SW_RESTORE
        if not u.SetForegroundWindow(hwnd):
            # A process that is not in front may not take the foreground; a
            # key event (Alt down and up) lifts that lock for this process.
            u.keybd_event(0x12, 0, 0, 0)
            u.keybd_event(0x12, 0, 2, 0)
            u.SetForegroundWindow(hwnd)
        u.BringWindowToTop(hwnd)
        time.sleep(0.3)
        return u.GetForegroundWindow() == self.hwnd

    def button_rect(self):
        child = self.user32.GetDlgItem(self.ct.c_void_p(self.hwnd), 3)  # BUTTON_ID in fixture.rs
        rect = self.wt.RECT()
        if not child or not self.user32.GetWindowRect(self.ct.c_void_p(child), self.ct.byref(rect)):
            return None
        return [rect.left, rect.top, rect.right, rect.bottom]

    def cursor(self):
        point = self.wt.POINT()
        if not self.user32.GetCursorPos(self.ct.byref(point)):
            return None
        return [point.x, point.y]

    @staticmethod
    def inside(point, rect):
        if not point or not rect or None in point:
            return None
        return rect[0] <= point[0] < rect[2] and rect[1] <= point[1] < rect[3]


def table(rows):
    def cell(v):
        return "n/a" if v is None else str(v).replace("|", "/")

    out = ["| | " + " | ".join(f"{r['mode']}, {r['scope']}" for r in rows) + " |", "|---|" + "---|" * len(rows)]
    for key, name in [
        ("provider", "Live service (scripted)"),
        ("foreground", "fixture in front at start"),
        ("live_on_s", "worker start to Live on (s)"),
        ("list_s", "Live on to first screen list (s)"),
        ("list_lines", "lines in first list"),
        ("first_list_button", "button in first list"),
        ("button_listed", "button in any list"),
        ("act", "model's act"),
        ("act_to_press_s", "act to pressed (s)"),
        ("pressed", "fixture said"),
        ("pointer_on_button", "real pointer on the button"),
        ("cursor_event_on_button", "first cursor event on the button"),
        ("type_act", "second act"),
        ("type_to_press_s", "second act to pressed (s)"),
        ("typed", f'"{TYPED}" reached the Name field'),
        ("reviews", "reviews asked"),
        ("errors", "problems"),
    ]:
        out.append(f"| {name} | " + " | ".join(cell(r.get(key)) for r in rows) + " |")
    return "\n".join(out)


def main():
    # A screen list can hold characters the runner's console encoding lacks
    # (the taskbar clock carries U+200E): print them escaped, never fail.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="backslashreplace")
        except (AttributeError, ValueError):
            pass
    if sys.platform != "win32":
        print("Live desktop test skipped: it drives a Win32 window (pc/tests/test_live_desktop.py runs here)")
        return
    if not (RUNTIME / "python.exe").exists() or not FIXTURE.exists():
        print("Live desktop test skipped: no packaged runtime at", RUNTIME, "or no fixture at", FIXTURE)
        return
    import ctypes

    ctypes.windll.user32.SetProcessDPIAware()  # pointer and rectangles in physical pixels, as the client's
    rows = []
    for mode, one_app in (("drive", False), ("background", True)):
        label = f"{mode}-{'app' if one_app else 'desktop'}"
        with subprocess.Popen([str(FIXTURE)], stdout=subprocess.PIPE, creationflags=NO_WINDOW) as proc:
            try:
                fixture = Fixture(proc)
                front = fixture.to_front()
                req = request(mode, "freefall-fixture", fixture.identity()) if one_app else request(mode)
                row = session(label, req, worker_command(), fixture=fixture)
                row["foreground"] = front
            except Exception as exc:  # noqa: BLE001 - this test reports, it never fails a build
                row = dict(
                    mode=mode,
                    scope="one app" if one_app else "whole desktop",
                    errors=[f"{type(exc).__name__}: {exc}"[:300]],
                )
            finally:
                proc.terminate()
        lines = row.pop("worker_lines", [])
        rows.append(row)
        print("RESULT", label, json.dumps(row), flush=True)
        if row.get("errors") or not row.get("pressed"):
            for line in lines:
                if not kind(line, "voice") and not kind(line, "test_list"):
                    print("WORKER", line[:600], flush=True)
    text = "### Live on the default settings (scripted Live service, no key)\n\n" + table(rows) + "\n"
    print(text, flush=True)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(text + "\n")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        worker_main(json.loads(sys.argv[2]) if len(sys.argv) > 2 else {})
    else:
        try:
            main()
        except Exception as exc:  # noqa: BLE001
            print("Live desktop test FAILED to run:", type(exc).__name__, exc, flush=True)
        sys.exit(0)
