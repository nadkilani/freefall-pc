"""The WebSocket wrapper the brain (Hub) talks through. It passes the normal
protocol between the brain and the native client, runs the feature message
hooks in both directions, and projects UI-safe events onto stdout."""
import asyncio
import json
import re

from freefall.providers import fake

from . import events, hooks
from .request import control_script

_END = object()


class Activity:
    """Pass through the normal protocol. Project only UI-safe events onto stdout."""
    def __init__(self, ws, ctx, memory="", controls=None):
        self.controls = controls
        self.memory = memory
        self.ctx = ctx
        self.ws = ws
        self.frames = {}
        # A step refused as stale_target: the screen changed, so no summary is shown.
        self.stale = False
        self.request = ws.request
        self.close = ws.close
        self._queue = asyncio.Queue()

    def _adopt(self):
        """The brain accepted this connection (owner proof checked): it is the task's client now."""
        self.ctx.activity = self
        pending, self.ctx._pending = self.ctx._pending, []
        for msg in pending:
            self.inject(msg)

    async def recv(self):
        # The first message (session.create) carries the owner proof: never hooked.
        return await self.ws.recv()

    def inject(self, msg):
        """A client-to-brain message from a feature: goes to the brain as is."""
        self._queue.put_nowait(("inject", msg))

    def stop_task(self):
        """Ask the brain to stop the running task, as the user would from a task list."""
        if self.ctx.task_id is not None:
            self.inject(json.dumps({"type": "task.dismiss", "data": {"task_id": self.ctx.task_id}}))

    async def _pump(self):
        try:
            async for msg in self.ws:
                await self._queue.put(("client", msg))
        except Exception as exc:  # noqa: BLE001 - handed to the reader below
            await self._queue.put((_END, exc))
        else:
            await self._queue.put((_END, None))

    async def __aiter__(self):
        # The Hub reads on past session.create only once the owner proof is good.
        self._adopt()
        if self.memory:
            yield json.dumps({"type":"memory.set", "data":{"text":self.memory}})
        pump = asyncio.ensure_future(self._pump())
        try:
            while True:
                origin, msg = await self._queue.get()
                if origin is _END:
                    if msg is not None:
                        raise msg
                    return
                if origin == "inject":
                    yield msg
                    continue
                for out in await self._from_client(msg):
                    yield out
        finally:
            pump.cancel()

    async def _from_client(self, msg):
        if not isinstance(msg, str):
            return [msg]
        try:
            event = json.loads(msg)
        except ValueError:
            return [msg]  # the brain answers a bad event itself
        if not isinstance(event, dict):
            return [msg]
        out, changed = await run_hooks(hooks.registry().client_messages, self.ctx, event)
        for item in out:
            self.observe_client(item)
        return [json.dumps(item) for item in out] if changed else [msg]

    def observe_client(self, event):
        data = event.get("data")
        if not isinstance(data, dict):
            return
        if self.controls and event.get("type")=="ax.elements" and "elements" in data:
            # A worker owns a single authenticated task. This script is
            # generated only from the trusted UI command and table IDs.
            script = control_script(self.controls["task"], data["elements"], self.controls["mode"])
            # A planner may request a fresh turn to check the screen after pressing.
            # Never replay a local action on that verification turn.
            fake.SCRIPTS["controls"] = [script, 'done "Local command completed"\n']
        if event.get("type") == "computer.command.results":
            if any(isinstance(r, dict) and r.get("error") == "stale_target" for r in data.get("results") or []):
                self.stale = True
        if event.get("type") == "media.frame.meta":
            self.frames[data["seq"]] = data
            if len(self.frames) > 16:
                del self.frames[next(iter(self.frames))]

    async def send(self, msg):
        if not isinstance(msg, str):
            await self.ws.send(msg)
            return
        event = json.loads(msg)
        out, changed = await run_hooks(hooks.registry().brain_messages, self.ctx, event)
        for item in out:
            await self.ws.send(json.dumps(item) if changed else msg)
            self.project(item)

    async def deliver(self, msg):
        """A brain-to-client message from a feature: sent as is and projected."""
        await self.ws.send(msg)
        self.project(json.loads(msg))

    def project(self, event):
        kind, data = event["type"], event["data"]
        if isinstance(event.get("session"), str):
            self.ctx.session = event["session"]
        if kind == "task.updated" and "task_id" in data:
            self.ctx.task_id = data["task_id"]
        if kind == "say":
            events.report("reply", data["text"])
        elif kind == "task.updated" and not self.stale and data.get("state") == "done" and data.get("notes"):
            events.report("summary", data["notes"][-1])
        elif kind == "error":
            if not self.ctx.stopping:  # stopping a task can race the brain's last answer
                events.report("error", data.get("message", "The task failed."))
        elif kind == "computer.commands":
            for cmd in data["cmds"]:
                line = cmd["line"]
                if line.split(" ", 1)[0] not in ("say", "done", "wait", "answer"):
                    events.report("step", line)
                point, frame = cmd.get("target"), self.frames.get(cmd.get("frame_seq"))
                # Verbs a feature draws in the UI itself (ctx.state["ui_draws"]) get no pointer too.
                # A frame with a region (an app, a chosen display) is on any display (issue 23).
                if (point and frame and (frame.get("region") or frame["display"] == 1)
                        and line.split(" ", 1)[0] not in self.ctx.state.get("ui_draws", ())):
                    x, y = point.get("x"), point.get("y")
                    if isinstance(x, (int, float)) and isinstance(y, (int, float)):
                        region = frame.get("region") or [0, 0, frame["width"]/frame["scale"], frame["height"]/frame["scale"]]
                        label = re.search(r'^point (?:#\d+|\d+ \d+) "(.+)"$', line)
                        events.report("point", label[1][:76] if label else "", x=round(region[0]+x*region[2]/frame["width"]),
                                      y=round(region[1]+y*region[3]/frame["height"]))


async def run_hooks(registered, ctx, event):
    """Run message hooks over one event. Returns (events, changed). A hook that
    raises is logged and skipped: the event goes on as it was."""
    current, changed = [event], False
    for types, fn in registered:
        following = []
        for item in current:
            if types is not None and (not isinstance(item, dict) or item.get("type") not in types):
                following.append(item)
                continue
            changed = True  # a hook may have changed the dict in place
            try:
                result = await hooks.call(fn, ctx, item)
            except Exception as exc:  # noqa: BLE001 - a feature never ends the session
                events.log("message hook " + getattr(fn, "__qualname__", "?") + " failed: " + repr(exc)[:300])
                following.append(item)
                continue
            if result is None:
                following.append(item)
            elif result is hooks.DROP:
                pass
            elif isinstance(result, dict):
                following.append(result)
            elif isinstance(result, list) and all(isinstance(r, dict) for r in result):
                following.extend(result)
            else:
                events.log("message hook " + getattr(fn, "__qualname__", "?") + " returned an invalid value")
                following.append(item)
        current = following
    return current, changed
