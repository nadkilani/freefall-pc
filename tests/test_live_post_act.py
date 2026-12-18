"""Closed-loop post-action perception in LiveAgent.tool_act."""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
from types import SimpleNamespace

from freefall.capture.ring import FrameRing
from freefall.live.agent import ACT_DONE, LiveAgent
from freefall.live.resolve import Resolver
from freefall.types import Frame


class _Clock:
    def __init__(self):
        self.t = 1.0

    def now(self) -> float:
        return self.t


class _FakeBackend:
    def __init__(self):
        self.contexts: list[str] = []

    async def send_context(self, text: str) -> bool:
        self.contexts.append(text)
        return True


def _make_agent(elements_seq: list[list[dict]], *, mode: str = "background", post_frame_changed: bool | None = None):
    ring = FrameRing(4)
    ring.push(Frame(jpeg=b"f1", width=800, height=600, t=0.0, seq=1, changed=True))
    clock = _Clock()
    idx = {"i": 0}

    async def query_ax():
        i = min(idx["i"], len(elements_seq) - 1)
        return list(elements_seq[i])

    async def live_act(lines):
        if idx["i"] + 1 < len(elements_seq):
            idx["i"] += 1
        if post_frame_changed is not None:
            ring.push(Frame(jpeg=b"f2", width=800, height=600, t=0.05, seq=2, changed=post_frame_changed))
        return [f"{lines[0]} (ok)"]

    @contextmanager
    def live_turn():
        yield True

    session = SimpleNamespace(
        ring=ring,
        clock=clock,
        mode=mode,
        live_turn=live_turn,
        live_act=live_act,
        ax_query=query_ax,
        platform="windows",
    )
    backend = _FakeBackend()
    resolver = Resolver(query_ax, None, ring.newest, ring=ring)
    agent = LiveAgent(session, backend, resolver, None)
    agent.POST_ACT_WAIT_S = 0.01
    return agent, backend


def test_tool_act_returns_screen_changes_when_click_opens_new_controls():
    before = [{"role": "button", "title": "File", "x": 10, "y": 10, "w": 60, "h": 24}]
    after = [
        {"role": "button", "title": "File", "x": 10, "y": 10, "w": 60, "h": 24},
        {"role": "menuitem", "title": "Export PDF", "x": 10, "y": 40, "w": 120, "h": 24},
    ]

    async def run():
        agent, _ = _make_agent([before, after], post_frame_changed=True)
        assert await agent.refresh_list() is True
        res = await agent.tool_act(["click #1"])
        assert res["ok"] is True
        assert res["note"] == ACT_DONE
        assert "screen_changes" in res
        assert "Export PDF" in res["screen_changes"]
        assert "screen_changed" not in res

    asyncio.run(run())


def test_tool_act_flags_no_change_only_when_unchanged_frame_observed():
    same = [{"role": "button", "title": "File", "x": 10, "y": 10, "w": 60, "h": 24}]

    async def run():
        agent, _ = _make_agent([same, same], post_frame_changed=False)
        assert await agent.refresh_list() is True
        res = await agent.tool_act(["click #1"])
        assert res["ok"] is True
        assert res["note"] == ACT_DONE
        assert res.get("screen_changed") is False
        assert "screen_changes" not in res

        # When no post-action frame arrives before timeout, do not falsely claim no change.
        no_frame_agent, _ = _make_agent([same, same], post_frame_changed=None)
        assert await no_frame_agent.refresh_list() is True
        res2 = await no_frame_agent.tool_act(["click #1"])
        assert res2["ok"] is True
        assert "screen_changed" not in res2
        assert "screen_changes" not in res2

    asyncio.run(run())


def test_tool_act_skips_post_refresh_in_dry_run():
    before = [{"role": "button", "title": "File", "x": 10, "y": 10, "w": 60, "h": 24}]
    after = [
        {"role": "button", "title": "File", "x": 10, "y": 10, "w": 60, "h": 24},
        {"role": "menuitem", "title": "Export PDF", "x": 10, "y": 40, "w": 120, "h": 24},
    ]

    async def run():
        agent, _ = _make_agent([before, after], mode="dry-run", post_frame_changed=True)
        assert await agent.refresh_list() is True
        res = await agent.tool_act(["click #1"])
        assert res["ok"] is True
        assert "screen_changes" not in res
        assert "screen_changed" not in res

    asyncio.run(run())
