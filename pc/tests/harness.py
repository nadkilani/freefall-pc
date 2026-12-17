"""End-to-end harness: runs pc/bridge.py as a subprocess exactly as the desktop
app does (a JSON request line on stdin, event lines on stdout, control lines on
stdin), with the offline fake provider and the native client's fake backends.

    def test_something(bridge):
        w = bridge.start(task="scroll down", scripts={"demo": 'say "hi"\\ndone "ok"\\n'})
        w.wait_kind("reply")
        w.send("stop")
        assert w.finish() == 0
        assert "stopped" in w.kinds()

See pc/ARCHITECTURE.md, "Testing".
"""
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time

PC = Path(__file__).resolve().parents[1]
REPO = PC.parent
LAUNCH = Path(__file__).resolve().parent / "launch.py"
EXE = ".exe" if sys.platform == "win32" else ""


def build_client():
    """Build the native client once (debug, fake backends work on any OS). Returns its path."""
    cargo = ["cargo"]
    toolchain = os.environ.get("RUST_TOOLCHAIN")
    if toolchain:
        cargo = ["rustup", "run", toolchain, "cargo"]
    subprocess.run(cargo + ["build", "--quiet", "--manifest-path", str(REPO / "clients/Cargo.toml"),
                            "-p", "freefall-windows", "--bin", "freefall-windows"], check=True)
    path = REPO / "clients/target/debug" / ("freefall-windows" + EXE)
    assert path.exists(), path
    return compatible(path)


def compatible(path):
    """The worker always passes `--ui-pid N` (the desktop app's own windows are
    never a takeover). A client built before it knew that flag refuses it; on
    POSIX, a stand-in script then drops it and runs that client, so the rest of
    the worker is still tested against the real native client."""
    if b"--ui-pid" in Path(path).read_bytes() or sys.platform == "win32":
        return path
    shim = Path(path).with_name("freefall-windows-no-ui-pid")
    shim.write_text(
        "#!" + sys.executable + " -I\nimport os, sys\nargs = sys.argv[1:]\n"
        "while '--ui-pid' in args:\n    i = args.index('--ui-pid')\n    del args[i:i + 2]\n"
        f"os.execv({str(path)!r}, [{str(path)!r}] + args)\n", encoding="utf-8")
    shim.chmod(0o755)
    return shim


def request(**fields):
    """The request the desktop app sends, for the offline demo unless changed."""
    req = dict(vendor="fake", model="demo", key="", task="Show a simulated example", context="",
               instructions="", desktop=True, mode="dry-run", app="", identity="", approved=True)
    req.update(fields)
    return req


class Worker:
    """One running bridge.py."""

    def __init__(self, proc, trace):
        self.proc = proc
        self.trace_path = trace
        self.events = []
        self.stderr = ""
        self._lines = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        self._err = threading.Thread(target=self._read_err, daemon=True)
        self._err.start()

    def _read(self):
        for raw in self.proc.stdout:
            self._lines.put(raw)
        self._lines.put(None)

    def _read_err(self):
        self.stderr = self.proc.stderr.read().decode(errors="replace")

    def _take(self, timeout):
        try:
            raw = self._lines.get(timeout=timeout)
        except queue.Empty:
            return False
        if raw is None:
            self._lines.put(None)  # stay at the end
            return None
        self.events.append(json.loads(raw))
        return self.events[-1]

    # ---- control channel
    def send(self, op, **fields):
        """Write one control line `{"op": op, ...}` to the worker's stdin."""
        self.send_raw(json.dumps(dict(op=op, **fields)))

    def send_raw(self, line):
        self.proc.stdin.write(line.encode() + b"\n")
        self.proc.stdin.flush()

    def close_stdin(self):
        """What the worker sees when the desktop app dies."""
        self.proc.stdin.close()

    # ---- events
    def wait_for(self, predicate, timeout=30):
        """Read events until `predicate(event)` is true. Returns that event; fails on timeout or exit."""
        for event in self.events:
            if predicate(event):
                return event
        deadline = time.monotonic() + timeout
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                raise AssertionError(f"no matching event in {timeout}s: {self.events}\n{self.stderr}")
            event = self._take(left)
            if event is None:
                raise AssertionError(f"worker ended without a matching event: {self.events}\n{self.stderr}")
            if event and predicate(event):
                return event

    def wait_kind(self, kind, timeout=30):
        return self.wait_for(lambda e: e["kind"] == kind, timeout)

    def finish(self, timeout=60):
        """Wait for the worker to exit; collects every event. Returns the exit code."""
        try:
            code = self.proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.kill()
            raise AssertionError(f"worker still running after {timeout}s: {self.events}") from None
        while self._take(5) not in (None, False):
            pass
        self._err.join(5)
        return code

    def kinds(self):
        return [e["kind"] for e in self.events]

    def texts(self, kind):
        return [e["text"] for e in self.events if e["kind"] == kind]

    def kill(self):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()

    # ---- what passed between brain and client
    def trace(self, direction=None, kind=None):
        """Messages between brain and client: direction "to_brain" or "to_client", kind a message type."""
        if not self.trace_path.exists():
            return []
        out = []
        for line in self.trace_path.read_text(encoding="utf-8").splitlines():
            item = json.loads(line)
            if direction and item["dir"] != direction:
                continue
            if kind and item.get("event", {}).get("type") != kind:
                continue
            out.append(item.get("event", item))
        return out

    def commands(self):
        """Every command line the brain sent the client."""
        return [c["line"] for m in self.trace("to_client", "computer.commands") for c in m["data"]["cmds"]]

    def results(self):
        """Every command result the client sent back."""
        return [r for m in self.trace("to_brain", "computer.command.results") for r in m["data"]["results"]]

    def ended(self):
        """The worker's end record: outcome, FREEFALL_*/key variable names in its environment, pid."""
        ends = self.trace("end")
        return ends[-1] if ends else None


class Bridge:
    """Starts workers for one test and kills any left running."""

    def __init__(self, client, tmp):
        self.client = Path(client).resolve()
        self.tmp = Path(tmp)
        self.workers = []

    def start(self, scripts=None, client=None, env=None, features=None, control=(), raw_request=None,
              live_scripts=None, args=(), send=True, **fields):
        """Start bridge.py with a request (see `request()` for defaults; keyword
        fields override). `scripts`: fake provider replies by model ("demo" for
        the offline demo), a string or a list (one per turn, the last repeats).
        `client`: another native client path. `env`: extra environment variables.
        `features`: extra feature files (paths) loaded after pc/freefall_pc/features.
        `control`: control messages (dicts) written right after the request, so the
        worker reads them before the task starts. `raw_request`: send this first
        line instead of a request. `live_scripts`: scripts for the fake Live
        backend by name (Live spec fake:<name>). `args`: bridge.py arguments
        (`["--warm"]` starts the worker ahead of the request, as the app does).
        `send=False`: write nothing yet (use Worker.send_raw for the request)."""
        trace = self.tmp / f"trace-{len(self.workers)}.jsonl"
        settings = dict(client=str(client or self.client), scripts=scripts or {}, trace=str(trace),
                        live_scripts=live_scripts or {},
                        features=[str(Path(f).resolve()) for f in features or []])
        child_env = dict(os.environ)
        if os.name == "posix":
            # The acting lock is per user (~/.freefall/acting.lock): a home folder of the
            # test's own, so another test run on this machine cannot hold it.
            child_env["HOME"] = str(self.tmp / "home")
        child_env.update(env or {})
        proc = subprocess.Popen([sys.executable, "-I", "-B", str(LAUNCH), json.dumps(settings), *args],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                cwd=str(self.tmp), env=child_env)
        lines = [raw_request if raw_request is not None else json.dumps(request(**fields))]
        lines += [json.dumps(c) for c in control]
        if send:
            proc.stdin.write("".join(x + "\n" for x in lines).encode())
            proc.stdin.flush()
        w = Worker(proc, trace)
        self.workers.append(w)
        return w

    def close(self):
        for w in self.workers:
            w.kill()


def script_client(directory, code, name="client.py"):
    """A stand-in native client: a Python script (POSIX only) that runs `code`.
    The bridge starts it like freefall-windows with the same arguments and environment."""
    path = Path(directory) / name
    path.write_text("#!" + sys.executable + " -I\nimport json, os, sys, time\n" + code, encoding="utf-8")
    path.chmod(0o755)
    return path


def alive(pid):
    """True while `pid` runs (a zombie counts as ended). Linux only."""
    try:
        state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
    except (OSError, IndexError):
        return False
    return state not in ("Z", "X")
