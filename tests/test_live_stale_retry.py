"""A Live act line the client refuses as stale_target is found again and tried
again. Seen on the Windows runner in one-app mode: `click #1`, `type "hello"`,
`click #2` in one act failed on the last line, because typing changed the
app's elements after the frame the click's place came from. The client posts
nothing for a stale line, so trying again cannot press twice."""

import asyncio
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

from freefall.capture.ring import FrameRing
from freefall.clock import SessionClock
from freefall.live import agent as live_agent
from freefall.live.agent import ACT_DONE, STALE_RETRIES, LiveAgent
from freefall.live.fake import FakeLiveBackend
from freefall.types import Frame


def make(statuses, push_frame=True):
    """An agent whose client answers each sent line with the next status."""
    ring = FrameRing()
    clock = SessionClock()
    ring.push(Frame(b"jpeg", 100, 100, clock.now()))
    left = list(statuses)
    sent = []

    async def act(lines):
        sent.append(lines[0])
        status = left.pop(0)
        if push_frame and status == "stale":
            # The frame showing the app after the change arrives a moment later.
            asyncio.get_running_loop().call_later(0.01, lambda: ring.push(Frame(b"jpeg", 100, 100, clock.now())))
        return [f"{lines[0]} ({'error: stale_target' if status == 'stale' else status})"]

    @contextmanager
    def live_turn():
        yield True

    session = SimpleNamespace(ring=ring, clock=clock, live_act=act, live_turn=live_turn, emit=AsyncMock())
    a = LiveAgent(session, FakeLiveBackend(), None, None)
    places = iter(["click 10 10", "click 20 20", "click 30 30", "click 40 40"])
    a._resolve_line = AsyncMock(side_effect=lambda line: (next(places) if line.startswith("click") else line, None))
    return a, sent


def test_a_stale_line_is_found_again_on_the_next_frame_and_runs():
    a, sent = make(["ok", "ok", "stale", "ok"])
    result = asyncio.run(a.tool_act(["click #1", 'type "hello"', "click #2"]))
    assert result["ok"] is True and result["note"] == ACT_DONE
    assert sent == ["click 10 10", 'type "hello"', "click 20 20", "click 30 30"], "the place was worked out again"
    assert result["done"] == ["click 10 10 (ok)", 'type "hello" (ok)', "click 30 30 (ok)"], "one result a line"
    assert a.stale_retries == 1


def test_a_line_that_stays_stale_fails_after_the_retries(monkeypatch):
    monkeypatch.setattr(live_agent, "STALE_WAIT_S", 0.02)
    a, sent = make(["stale"] * (STALE_RETRIES + 1), push_frame=False)
    result = asyncio.run(a.tool_act(["click #1"]))
    assert result["ok"] is False and result["error"].endswith("(error: stale_target)")
    assert len(sent) == STALE_RETRIES + 1


def test_typed_text_that_mentions_the_word_is_not_tried_again():
    a, sent = make(["ok"])
    result = asyncio.run(a.tool_act(['type "stale_target"']))
    assert result["ok"] is True and sent == ['type "stale_target"'] and a.stale_retries == 0
