"""`wait @"OK" 30` in a Live act: the act waits until the target is on screen,
then runs its next line. Asked to "click OK when the dialog shows up" with no
OK on screen yet, gemini-live-1 said it would keep an eye out and never acted
in 10 of 10 tries: it only gets a turn when the user speaks.

The wait reads the accessibility elements only (never a vision model), stops
at once when the user talks over it, and is never sent to the client. Only the
prompt depends on resolve.LIVE_WAIT_FOR (off until measured)."""

import asyncio
import os
import time
from contextlib import contextmanager
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from PIL import Image

from freefall.capture.ring import FrameRing
from freefall.clock import SessionClock
from freefall.live import agent as live_agent
from freefall.live import resolve
from freefall.live.agent import (
    BARGED_IN,
    WAIT_FOR_EXAMPLE,
    WAIT_FOR_LINE,
    LiveAgent,
    WaitFor,
    live_prompt,
    wait_for_line,
)
from freefall.live.base import LiveEvent
from freefall.live.fake import FakeLiveBackend
from freefall.live.resolve import Resolver
from freefall.types import Frame


def el(role, title, x, y, w=80, h=24, **more):
    return dict(role=role, title=title, x=x, y=y, w=w, h=h, **more)


NAME = el("field", "Name", 40, 60)
OK = el("button", "OK", 600, 400)  # centre 640 412
CANCEL = el("button", "Cancel", 700, 400)


def _jpeg(w=1280, h=831):
    buf = BytesIO()
    Image.new("RGB", (w, h), "black").save(buf, "JPEG")
    return buf.getvalue()


@pytest.fixture(autouse=True)
def quick_polls(monkeypatch):
    monkeypatch.setattr(live_agent, "WAIT_FOR_POLL_S", 0.02)


def agent(elements, *, appear_after=None, appear=()):
    """A Live agent on the fake backend whose client answers ax.query with
    `elements` (a list the test may change). With `appear_after`, the
    elements in `appear` join the screen from that query on."""
    calls = []

    async def ax_query():
        calls.append(1)
        if appear_after is not None and len(calls) >= appear_after:
            for e in appear:
                if e not in elements:
                    elements.append(e)
        return [dict(e) for e in elements]

    act = AsyncMock(side_effect=lambda lines: [f"{lines[0]} (ok)"])

    @contextmanager
    def live_turn():
        yield True

    ring = FrameRing()
    clock = SessionClock()
    ring.push(Frame(_jpeg(), 1280, 831, clock.now()))
    session = SimpleNamespace(
        ring=ring, clock=clock, live_act=act, live_turn=live_turn, emit=AsyncMock(), frames_held=None
    )
    resolver = Resolver(ax_query, None, ring.newest, ring=ring)
    a = LiveAgent(session, FakeLiveBackend(), resolver, None)
    return a, calls, act


def sent(act):
    return [c.args[0][0] for c in act.await_args_list]


# --------------------------------------------------------------- the line


def test_the_line_is_read_and_a_bare_number_is_the_old_wait():
    assert wait_for_line("wait 300") is None
    assert wait_for_line("sleep 300") is None
    assert wait_for_line('click @"OK"') is None
    assert wait_for_line('wait @"OK" 30') == WaitFor("OK", None, 30.0)
    assert wait_for_line('wait @"OK"') == WaitFor("OK", None, live_agent.WAIT_FOR_DEFAULT_S)
    assert wait_for_line("wait #12 5") == WaitFor(None, 12, 5.0)
    assert wait_for_line('Wait @"OK button" 2s') == WaitFor("OK button", None, 2.0)
    assert wait_for_line('wait @"OK" 900').seconds == live_agent.WAIT_FOR_MAX_S == 120
    for bad in ('wait @"OK" soon', "wait @930,633", "wait @t1"):
        assert "bad line" in wait_for_line(bad)
    # The @ left out, as gemini-live-1 wrote it in a form batch.
    assert wait_for_line('wait "France" 30') == WaitFor("France", None, 30.0)
    assert wait_for_line("wait 'France'") == WaitFor("France", None, live_agent.WAIT_FOR_DEFAULT_S)
    assert wait_for_line("wait \u201cFrance\u201d 5") == WaitFor("France", None, 5.0)
    # A wait the client cannot run either is refused before the act starts.
    for bad in ("wait France 30", "wait 2s", "Wait for the dialog", "wait"):
        assert "bad line" in wait_for_line(bad) and "wait @" in wait_for_line(bad)
    assert wait_for_line("waiting room") is None


def test_a_bad_wait_line_stops_the_act_before_anything_runs():
    a, _, act = agent([NAME])
    out = asyncio.run(a.tool_act(['click @"Name"', 'wait @"OK" later', 'click @"OK"']))
    assert out["ok"] is False and "bad line" in out["error"] and out["done"] == []
    assert act.await_count == 0


def test_a_wait_the_client_cannot_run_stops_the_act_before_its_first_line():
    # The form batch clicked Country, then failed on `wait "France" 30`
    # with "wait needs MS", and the model never sent the rest.
    a, _, act = agent([NAME])
    out = asyncio.run(a.tool_act(['click @"Name"', "wait France 30", 'click @"OK"']))
    assert out["ok"] is False and "bad line" in out["error"] and out["done"] == []
    assert act.await_count == 0


def test_a_form_typed_after_a_wait_is_not_filled_twice():
    # gemini-live-1 sent this nine-line batch twice, 1 s apart, with no new
    # input: the name and email were typed twice and Save pressed twice.
    a, _, act = agent([NAME, OK])
    lines = ['click @"Name"', 'type "Dana Lee"', 'wait @"OK" 2', 'click @"OK"']

    async def run():
        return await a.tool_act(lines), await a.tool_act(lines)

    first, second = asyncio.run(run())
    assert first["ok"] is True and second.get("repeated") is True
    assert sent(act) == ["click 80 72", 'type "Dana Lee"', "click 640 412"]


def test_wait_300_is_unchanged():
    a, calls, act = agent([NAME])
    out = asyncio.run(a.tool_act(["wait 300"]))
    assert out["ok"] is True and sent(act) == ["wait 300"] and calls == []


# --------------------------------------------------------------- the wait


def test_the_target_appears_after_some_polls_and_the_click_runs_at_its_centre():
    a, calls, act = agent([NAME], appear_after=4, appear=[OK])
    out = asyncio.run(a.tool_act(['wait @"OK" 5', 'click @"OK"']))
    assert out["ok"] is True, out
    assert len(calls) >= 4
    assert sent(act) == ["click 640 412"]  # the wait line never goes to the client
    assert out["done"][0].startswith('wait @"OK" 5 (ok: on screen after ')
    assert any("waited_for" in t for t in a.trace)


def test_a_target_already_there_returns_at_once():
    a, calls, act = agent([NAME, OK])
    t0 = time.perf_counter()
    out = asyncio.run(a.tool_act(['wait @"OK" 30', 'click @"OK"']))
    assert out["ok"] is True and time.perf_counter() - t0 < 0.5
    assert sent(act) == ["click 640 412"]


def test_the_wait_wakes_on_a_new_frame_before_the_poll_is_due(monkeypatch):
    monkeypatch.setattr(live_agent, "WAIT_FOR_POLL_S", 5.0)
    elements = [NAME]
    a, calls, act = agent(elements)

    async def run():
        task = asyncio.create_task(a.tool_act(['wait @"OK" 10', 'click @"OK"']))
        await asyncio.sleep(0.05)
        elements.append(OK)
        a.s.ring.push(Frame(_jpeg(1280, 831)[:-4] + b"\x00\x00\xff\xd9", 1280, 831, a.s.clock.now(), changed=True))
        t0 = time.perf_counter()
        out = await task
        return out, time.perf_counter() - t0

    out, took = asyncio.run(run())
    assert out["ok"] is True and took < 1.0
    assert sent(act) == ["click 640 412"]


def test_a_timeout_stops_the_act_and_nothing_after_it_runs():
    a, _, act = agent([NAME])
    out = asyncio.run(a.tool_act(['click @"Name"', 'wait @"OK" 0.2', 'click @"OK"', 'type "done"']))
    assert out["ok"] is False
    assert out["error"] == "OK did not appear in 0.2 s: nothing was clicked"
    assert sent(act) == ["click 80 72"]
    assert len(out["done"]) == 1


def test_a_timeout_before_other_lines_says_they_did_not_run():
    a, _, act = agent([NAME])
    out = asyncio.run(a.tool_act(['wait @"OK" 0.1', "press enter"]))
    assert out["error"] == "OK did not appear in 0.1 s: nothing after the wait ran"
    out = asyncio.run(a.tool_act(['wait @"OK" 0.1']))
    assert out["error"] == "OK did not appear in 0.1 s"
    assert act.await_count == 0


def test_a_weak_partial_row_does_not_satisfy_the_wait():
    shown = el("row", "jm-file-001.txt", 40, 200, 300, 22)
    wanted = el("row", "jm-file-140.txt", 40, 222, 300, 22)  # centre 190 233
    a, _, act = agent([shown])
    out = asyncio.run(a.tool_act(['wait @"jm-file-140.txt" 0.2', 'double @"jm-file-140.txt"']))
    assert out["ok"] is False and "did not appear" in out["error"] and act.await_count == 0

    a, _, act = agent([shown], appear_after=3, appear=[wanted])
    out = asyncio.run(a.tool_act(['wait @"jm-file-140.txt" 5', 'double @"jm-file-140.txt"']))
    assert out["ok"] is True and sent(act) == ["double 190 233"]


def test_an_element_out_of_view_has_not_appeared():
    below = dict(OK, y=2000, side="below")
    a, _, act = agent([NAME, below])
    out = asyncio.run(a.tool_act(['wait @"OK" 0.15', 'click @"OK"']))
    assert out["ok"] is False and act.await_count == 0


def test_wait_for_a_list_number():
    elements = [NAME, OK]
    a, _, act = agent(elements)

    async def run():
        assert await a.refresh_list()
        n = next(n for (role, name, _), n in a.resolver.screen.numbers.items() if name == "OK")
        first = await a.tool_act([f"wait #{n} 30", f"click #{n}"])
        missing = await a.tool_act(["wait #99 30", 'click @"OK"'])
        elements.remove(OK)
        gone = await a.tool_act([f"wait #{n} 0.15", f"click #{n}"])
        return n, first, missing, gone

    n, first, missing, gone = asyncio.run(run())
    assert first["ok"] is True and sent(act) == ["click 640 412"]
    assert missing["ok"] is False and "#99 is not in the screen list" in missing["error"]
    assert gone["ok"] is False and gone["error"] == f'#{n} (button "OK") did not appear in 0.15 s: nothing was clicked'
    assert act.await_count == 1


# --------------------------------------------------------------- stopping


def _barge_agent():
    a, calls, act = agent([NAME])
    a._reply = AsyncMock()
    return a, calls, act


def test_talking_over_the_wait_ends_the_act_at_once_and_leaves_no_task():
    a, _, act = _barge_agent()

    async def run():
        await a._on_event(
            LiveEvent("tool_call", call_id="c1", name="act", args={"lines": ['wait @"OK" 30', 'click @"OK"']})
        )
        await asyncio.sleep(0.1)
        assert a.tasks, "still waiting"
        t0 = time.perf_counter()
        await a._on_event(LiveEvent("activity", active=True))
        while a.tasks:
            await asyncio.sleep(0.005)
        took = time.perf_counter() - t0
        await asyncio.sleep(0.05)
        others = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
        return took, others

    took, others = asyncio.run(run())
    assert took < 0.5 and others == []
    assert a._reply.await_args.args[1] == {"ok": False, "error": BARGED_IN}
    assert act.await_count == 0


def test_a_stop_ends_the_wait_as_it_ends_any_act():
    a, _, act = _barge_agent()

    async def run():
        await a._on_event(LiveEvent("tool_call", call_id="c1", name="act", args={"lines": ['wait @"OK" 30']}))
        await asyncio.sleep(0.05)
        a.cancel_tools()
        while a.tasks:
            await asyncio.sleep(0.005)

    asyncio.run(run())
    assert a._reply.await_args.args[1] == {"ok": False, "error": "stopped by the user"}


# --------------------------------------------------------------- repeats


def test_the_same_act_after_a_timeout_runs_again():
    elements = [NAME]
    a, _, act = agent(elements)
    lines = ['wait @"OK" 0.1', 'click @"OK"']

    async def run():
        first = await a.tool_act(lines)
        elements.append(OK)
        second = await a.tool_act(lines)
        return first, second

    first, second = asyncio.run(run())
    assert first["ok"] is False and "did not appear" in first["error"]
    assert second["ok"] is True and "repeated" not in second and sent(act) == ["click 640 412"]


def test_a_wait_and_click_that_already_ran_is_not_run_again_until_the_person_speaks():
    # Seen on the real service, 1 of 30 tries: after the result of
    # `wait @"OK" 30` + `click @"OK"` the model sent the same act again, the
    # wait was met at once and OK was clicked twice, 0.3 s apart.
    a, _, act = agent([NAME, OK])
    lines = ['wait @"OK" 1', 'click @"OK"']

    async def run():
        first, second = await a.tool_act(lines), await a.tool_act(lines)
        await a._on_event(LiveEvent("transcript_in", text="and the next one too", final=True))
        return first, second, await a.tool_act(lines)

    first, second, third = asyncio.run(run())
    assert first["ok"] is True and second.get("repeated") is True
    assert third["ok"] is True and "repeated" not in third
    assert sent(act) == ["click 640 412", "click 640 412"]


def test_the_request_is_named_by_what_it_does_after_the_wait():
    a, _, _ = agent([NAME])
    row = a._request_for(LiveEvent("tool_call", call_id="c1", name="act", args={"lines": ['wait @"OK"', 'click @"OK"']}))
    assert row.action == "click"


# --------------------------------------------------------------- the prompt


def test_off_the_prompt_is_as_before(monkeypatch):
    assert resolve.LIVE_WAIT_FOR is True  # on by default since it was measured
    monkeypatch.setattr(resolve, "LIVE_WAIT_FOR", False)
    for platform in ("windows", "macos"):
        for checks in (True, False):
            p = live_prompt(platform, checks)
            assert p == live_prompt(platform, checks, wait_for=False)
            assert WAIT_FOR_LINE not in p and 'wait @"target"' not in p
            on = live_prompt(platform, checks, wait_for=True)
            assert on.replace(WAIT_FOR_LINE, "").replace(WAIT_FOR_EXAMPLE, "") == p


def test_on_the_prompt_says_how_to_wait(monkeypatch):
    monkeypatch.setattr(resolve, "LIVE_WAIT_FOR", True)
    for platform in ("windows", "macos"):
        p = live_prompt(platform)
        assert WAIT_FOR_LINE in p and 'wait 300           wait @"target" 30' in p
        assert 'wait for it first in the same act: wait @"OK" 30, then click @"OK"' in p
        assert "stops if the user speaks" in p
        assert live_prompt(platform, wait_for=False) == live_prompt(platform).replace(WAIT_FOR_LINE, "").replace(
            WAIT_FOR_EXAMPLE, ""
        )


def test_the_switch_is_read_from_the_environment_once():
    import subprocess
    import sys

    def started(value):
        env = {k: v for k, v in os.environ.items() if k != "FREEFALL_LIVE_WAIT_FOR"}
        if value is not None:
            env["FREEFALL_LIVE_WAIT_FOR"] = value
        code = "from freefall.live import resolve; print(resolve.LIVE_WAIT_FOR)"
        return subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True).stdout.strip()

    assert started(None) == "True"
    assert started("0") == "False"
    assert started("1") == "True"


def test_a_wait_for_a_name_written_after_a_hash_waits_for_that_name():
    w = live_agent.wait_for_line('wait #"OK" 20')
    assert isinstance(w, live_agent.WaitFor)
    assert (w.desc, w.number, w.seconds) == ("OK", None, 20.0)


def test_a_scroll_whose_described_target_is_not_found_is_the_page_key():
    line = 'scroll @"Settings (scroll for more)" 0 600'
    assert live_agent.scroll_as_keys(line, len("scroll")) == "press pagedown"
    assert live_agent.scroll_as_keys('scroll "Home screen" 0 -600', len("scroll")) == "press pageup"
    assert live_agent.scroll_as_keys("scroll #4 0 600", len("scroll")) is None
    assert live_agent.scroll_as_keys("scroll @t1 0 600", len("scroll")) is None
    assert live_agent.scroll_as_keys('scroll @"Photos" 600 0', len("scroll")) is None
    assert live_agent.scroll_as_keys('scroll @"Photos"', len("scroll")) is None


def test_an_act_that_scrolls_at_something_not_on_screen_pages_the_window_in_front():
    a, _, act = agent([NAME])
    t0 = time.perf_counter()
    out = asyncio.run(a.tool_act(['scroll @"Settings (scroll for more)" 0 600']))
    assert out["ok"] is True, out
    assert sent(act) == ["press pagedown"]
    assert time.perf_counter() - t0 < 0.5  # no wait for the target to appear
    assert any(t.get("scroll_as_keys") == "press pagedown" for t in a.trace)


def test_a_click_at_something_not_on_screen_still_fails():
    a, _, act = agent([NAME])
    out = asyncio.run(a.tool_act(['click @"Settings (scroll for more)"']))
    assert out["ok"] is False and act.await_count == 0


def test_scroll_down_with_amounts_after_it_is_the_page_key():
    a, _, act = agent([NAME])
    out = asyncio.run(a.tool_act(["scroll down 0 500"]))
    assert out["ok"] is True and sent(act) == ["press pagedown"]


def test_a_scroll_at_something_on_screen_still_scrolls_there():
    a, _, act = agent([NAME])
    out = asyncio.run(a.tool_act(['scroll @"Name" 0 600']))
    assert out["ok"] is True and sent(act) == ["scroll 80 72 0 600"]


def test_a_wait_with_no_line_after_it_says_nothing_was_clicked():
    a, _, act = agent([NAME, OK])
    out = asyncio.run(a.tool_act(['wait @"OK" 30']))
    assert out["ok"] is True and act.await_count == 0
    assert "OK is on screen now" in out["note"] and "nothing was clicked" in out["note"]


def test_a_click_sent_again_after_a_wait_and_click_is_not_run_twice():
    a, _, act = agent([NAME, OK])

    async def run():
        return await a.tool_act(['wait @"OK" 30', 'click @"OK"']), await a.tool_act(['click @"OK"'])

    first, again = asyncio.run(run())
    assert first["ok"] and again.get("repeated") is True and act.await_count == 1


def test_a_tool_named_with_a_prefix_is_that_tool():
    a, _, act = agent([NAME, OK])
    a.backend.send_tool_result = AsyncMock()

    async def run():
        await a._on_event(LiveEvent("tool_call", call_id="c9", name="ambiguous_agent_api:act", args={"lines": ['click @"OK"']}))
        await asyncio.gather(*a._tool_tasks.values())

    asyncio.run(run())
    assert sent(act) == ["click 640 412"]


def test_the_person_is_told_what_is_being_waited_for_once():
    a, _, _ = agent([NAME], appear_after=4, appear=[OK])
    asyncio.run(a.tool_act(['wait @"OK" 5', 'click @"OK"']))
    says = [c for c in a.s.emit.await_args_list if c.args and c.args[0] == "say"]
    assert len(says) == 1 and says[0].kwargs["text"] == 'Waiting for "OK" to appear. Say "never mind" to stop.'
    # Already there: nothing to tell.
    b, _, _ = agent([NAME, OK])
    asyncio.run(b.tool_act(['wait @"OK" 5', 'click @"OK"']))
    assert not [c for c in b.s.emit.await_args_list if c.args and c.args[0] == "say"]
