"""Tests for verified LiveAgent.undo() and platform-aware undo shortcuts."""

from __future__ import annotations

import asyncio
from contextlib import contextmanager

from freefall.capture.ring import FrameRing
from freefall.clock import SessionClock
from freefall.config import Config
from freefall.live.agent import LiveAgent
from freefall.live.fake import FakeLiveBackend


class _StubSession:
    def __init__(self, platform: str = "windows", mode: str = "background", fail_next: str | None = None):
        self.platform = platform
        self.mode = mode
        self.fail_next = fail_next
        self.clock = SessionClock()
        self.ring = FrameRing()
        self.frames_held: str | None = None
        self.act_calls: list[list[str]] = []
        self.emitted: list[tuple[str, dict]] = []

    @contextmanager
    def live_turn(self):
        yield True

    async def emit(self, kind: str, **data):
        self.emitted.append((kind, data))

    async def live_act(self, lines: list[str]) -> list[str]:
        self.act_calls.append(list(lines))
        if self.fail_next is not None:
            err, self.fail_next = self.fail_next, None
            return [f"{lines[0]} (error: {err})"]
        return [f"{line} (ok)" for line in lines]


def _agent(platform: str = "windows", mode: str = "background", fail_next: str | None = None):
    sess = _StubSession(platform=platform, mode=mode, fail_next=fail_next)
    return LiveAgent(sess, FakeLiveBackend(), None, Config(), speak=False), sess


def test_undo_refuses_when_nothing_acted_or_read_only_or_held():
    async def go():
        a, sess = _agent()
        res = await a.undo()
        assert res == {"ok": False, "error": "Nothing to undo.", "remaining": 0}
        assert sess.act_calls == []

        for mode in ("dry-run", "guide"):
            ro, _ = _agent(mode=mode)
            ro.acted_count = 1
            r = await ro.undo()
            assert r["ok"] is False and mode in r["error"]

        held, _ = _agent()
        held.acted_count = 1
        held.s.frames_held = "password field"
        r = await held.undo()
        assert r["ok"] is False and "held" in r["error"].lower()

    asyncio.run(go())


def test_undo_sends_platform_shortcut_and_decrements_acted_count():
    async def go():
        win, wsess = _agent(platform="windows")
        act_res = await win.tool_act(lines=['type "hello"'])
        assert act_res["ok"] is True and win.acted_count == 1

        u1 = await win.undo()
        assert u1 == {"ok": True, "line": "press ctrl+z", "remaining": 0}
        assert wsess.act_calls[-1] == ["press ctrl+z"]

        u2 = await win.undo()
        assert u2 == {"ok": False, "error": "Nothing to undo.", "remaining": 0}

        mac, msess = _agent(platform="macos")
        await mac.tool_act(lines=['type "hello"'])
        um = await mac.undo()
        assert um == {"ok": True, "line": "press cmd+z", "remaining": 0}
        assert msess.act_calls[-1] == ["press cmd+z"]

    asyncio.run(go())


def test_undo_preserves_count_when_client_refuses():
    async def go():
        a, _ = _agent(platform="windows")
        await a.tool_act(lines=['type "hello"'])
        assert a.acted_count == 1
        a.s.fail_next = "off_target_window"
        u = await a.undo()
        assert u["ok"] is False and "off_target_window" in u["error"]
        assert a.acted_count == 1

    asyncio.run(go())
