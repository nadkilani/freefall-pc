"""The per-task object every hook gets."""
import asyncio
import json
import struct
import time
import uuid

from . import events


class TaskContext:
    """One task of this worker.

    request   the validated request (a copy; read your own fields from it)
    config    the brain Config the task runs with
    state     a dict for features: use ctx.state.setdefault("my_feature", {})
    task_id   the brain's id of the running task, once the brain announced it
    stopping  True once a stop was asked for (control op `stop` or ctx.stop())
    """

    def __init__(self, request, config):
        self.request = dict(request)
        self.config = config
        self.state = {}
        self.task_id = None
        self.session = None
        self.control_channel = None
        self.stopping = False
        self.outcome = None
        self.activity = None  # the Activity of the client's connection, once it connected
        self.hub = None       # the brain (freefall.server.Hub) of this task, once it started
        # The native client's --seconds (features/time_limit.py sets it); None: no
        # --seconds (a Live session runs until it is turned off).
        self.client_seconds = 125
        self.worker_seconds = 140  # then the worker ends the client; None: never
        self._stop_handlers = []
        self._pending = []    # messages for the brain sent before the client connected

    def emit(self, kind, text="", **attrs):
        """Write an event line for the UI. Unknown kinds are ignored by older UIs."""
        events.report(kind, text, **attrs)

    def send_to_brain(self, kind, data=None):
        """Queue a client-to-brain event, as if the native client had sent it. Not hooked."""
        msg = json.dumps({"type": kind, "data": data or {}})
        if self.activity is None:
            self._pending.append(msg)
        else:
            self.activity.inject(msg)

    def send_media_to_brain(self, kind, payload, seq=0):
        """A binary client-to-brain frame (kind 2: microphone PCM16 24 kHz mono),
        as if the native client had sent it. Dropped before the client connected."""
        if self.activity is None:
            return False
        self.activity.inject(struct.pack(">BdI", kind, time.time(), seq & 0xFFFFFFFF) + payload)
        return True

    def send_to_client(self, kind, data=None):
        """Send a brain-to-client event to the native client. Not hooked; projected
        onto the UI like a brain message. Returns an awaitable (None before the
        client connected, when nothing is sent)."""
        if self.activity is None:
            return None
        msg = json.dumps({"type": kind, "id": "evt_" + uuid.uuid4().hex, "session": self.session,
                          "ts": time.time(), "data": data or {}})
        return asyncio.ensure_future(self.activity.deliver(msg))

    def stop(self):
        """Ask for a graceful stop: the brain stops the task, the client ends,
        the UI gets `stopped`. The worker kills the client if it does not end."""
        if self.stopping:
            return
        self.stopping = True
        for fn in list(self._stop_handlers):
            try:
                fn()
            except Exception as exc:  # noqa: BLE001 - a stop never fails
                events.log("stop handler failed: " + type(exc).__name__)

    def on_stop(self, fn):
        """Internal: the run loop's reaction to stop()."""
        self._stop_handlers.append(fn)
