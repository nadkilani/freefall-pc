"""Control lines from the UI. The first stdin line is the request; every later
line is one JSON object `{"op": "<name>", ...}`. End of stdin means the UI is
gone: the worker ends its client and exits at once.

Unknown ops, malformed lines and failing handlers are logged to stderr and
ignored. Built-in ops: `stop` (graceful stop; the UI still kills the worker if
it has not exited about 1.5 s later).
"""
import asyncio
import json
import os
import queue
import threading

from . import events, hooks

LIMIT = 1 << 20  # longest control line, bytes
_running = set()  # async handlers still running


def _stop(ctx, msg):
    ctx.stop()


BUILTIN = {"stop": _stop}


class LineReader:
    """Lines from a file descriptor, read with os.read: a daemon thread blocked
    here holds no interpreter lock at exit (sys.stdin.buffer would)."""

    def __init__(self, fd=0):
        self.fd = fd
        self.buffer = b""
        self.eof = False

    def readline(self, limit=-1):
        while b"\n" not in self.buffer and not self.eof and (limit < 0 or len(self.buffer) < limit):
            chunk = os.read(self.fd, 65536)
            if not chunk:
                self.eof = True
            self.buffer += chunk
        end = self.buffer.find(b"\n") + 1 or len(self.buffer)
        if limit >= 0:
            end = min(end, limit)
        line, self.buffer = self.buffer[:end], self.buffer[end:]
        return line


class ControlChannel:
    def __init__(self, stream, on_eof):
        self.stream = stream
        self.on_eof = on_eof
        self.lock = threading.Lock()
        self.loop = None
        self.ctx = None
        self.waiting = []
        self._accept_requests = False
        self._requests = queue.Queue()

    def start(self):
        threading.Thread(target=self._read, name="freefall-control", daemon=True).start()
        return self

    def attach(self, ctx, loop):
        """Start dispatching to `ctx` on `loop`; lines that came earlier go first, in order."""
        # Called on `loop`: earlier lines run now, later ones are scheduled after them.
        with self.lock:
            self._accept_requests = False
            self.ctx, self.loop = ctx, loop
            waiting, self.waiting = self.waiting, []
        for line in waiting:
            self.dispatch(line)

    def detach(self):
        with self.lock:
            self.ctx = self.loop = None

    def accept_next(self):
        """Wait for the next task request line while idle between keep-alive tasks."""
        with self.lock:
            self._accept_requests = True
            self.waiting.clear()

    def next_request(self):
        """Block until the next task request line arrives, or return None on EOF."""
        return self._requests.get()

    def _read(self):
        while True:
            try:
                line = self.stream.readline(LIMIT + 1)
            except (OSError, ValueError):
                line = b""
            if not line:
                with self.lock:
                    idle = self._accept_requests
                if idle:
                    self._requests.put(None)
                    return
                self.on_eof()
                return
            if len(line) > LIMIT and not line.endswith(b"\n"):
                events.log("control line too long: dropped")
                while line and not line.endswith(b"\n"):
                    line = self.stream.readline(LIMIT + 1)
                if not line:
                    with self.lock:
                        idle = self._accept_requests
                    if idle:
                        self._requests.put(None)
                        return
                    self.on_eof()
                    return
                continue
            with self.lock:
                loop = self.loop
                idle = self._accept_requests
                if loop is None:
                    if idle:
                        pass
                    else:
                        self.waiting.append(line)
                        continue
            if loop is None and idle:
                try:
                    parsed = json.loads(line.decode("utf-8-sig", errors="replace"))
                except ValueError:
                    continue
                if isinstance(parsed, dict) and "op" not in parsed:
                    with self.lock:
                        self._accept_requests = False
                    self._requests.put(line)
                continue
            try:
                loop.call_soon_threadsafe(self.dispatch, line)
            except RuntimeError:  # the task already ended
                pass

    def dispatch(self, line):
        """Runs on the event loop: one control line."""
        ctx = self.ctx
        if ctx is None:
            return
        try:
            msg = json.loads(line.decode("utf-8", errors="replace"))
        except ValueError:
            events.log("control line is not JSON: ignored")
            return
        op = msg.get("op") if isinstance(msg, dict) else None
        if not isinstance(op, str):
            events.log("control line without an op: ignored")
            return
        handler = BUILTIN.get(op) or hooks.registry().ops.get(op)
        if handler is None:
            events.log("unknown control op ignored: " + op[:60])
            return
        try:
            result = handler(ctx, msg)
        except Exception as exc:  # noqa: BLE001 - a control line never ends the task
            events.log("control op " + op[:60] + " failed: " + repr(exc)[:300])
            return
        if hasattr(result, "__await__"):
            async def finish():
                try:
                    await result
                except Exception as exc:  # noqa: BLE001
                    events.log("control op " + op[:60] + " failed: " + repr(exc)[:300])
            task = asyncio.ensure_future(finish())
            _running.add(task)
            task.add_done_callback(_running.discard)
