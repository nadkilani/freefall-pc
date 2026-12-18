"""LIST_OUT_OF_VIEW: the Live screen list may also hold the rows, links,
buttons and fields the app has scrolled out of view, after everything on
screen and marked "(below, out of view)", and `click #N` on one scrolls it
into view first. Off by default; off, nothing the model sees changes and the
client is never asked for them."""

import asyncio
import functools
from contextlib import contextmanager
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from PIL import Image

from freefall.capture.ring import FrameRing
from freefall.clock import SessionClock
from freefall.elements import AxAnswer, ax_answer
from freefall.live import resolve
from freefall.live.agent import OUT_OF_VIEW_LINE, LiveAgent, live_prompt
from freefall.live.fake import FakeLiveBackend
from freefall.live.resolve import LIST_MAX_CHARS, LIST_MAX_LINES, Resolver, ScreenList
from freefall.server.session import REVEAL_WAIT_S, Session
from freefall.types import Frame


def el(role, title, x, y, w=200, h=24, **more):
    return dict(role=role, title=title, x=x, y=y, w=w, h=h, **more)


SHOWN = [el("row", f"Entry {i}", 40, 100 + 30 * i) for i in range(10)]
# Nearest to the view first, as the client sends them.
BELOW = [el("row", f"Entry {i}", 40, 100 + 30 * i, side="below") for i in range(10, 40)]
ABOVE = [el("row", "Entry top", 40, -40, side="above")]
ZEBRA = el("row", "Zebra settings", 40, 1900, side="below")


def answer(shown, hidden):
    out = AxAnswer(dict(e) for e in shown)
    out.out_of_view = tuple(dict(e) for e in hidden)
    return out


@pytest.fixture
def switch(monkeypatch):
    def turn(on: bool):
        monkeypatch.setattr(resolve, "LIST_OUT_OF_VIEW", on)

    return turn


def _jpeg(w=1280, h=831):
    buf = BytesIO()
    Image.new("RGB", (w, h), "black").save(buf, "JPEG")
    return buf.getvalue()


def agent(shown, hidden, *, reveal=None, mode="drive"):
    """A Live agent whose client answers ax.query with `shown`, and, when
    asked for what is out of view, with `hidden` too. `reveal(element)`
    answers a reveal; every call to the client is logged in order."""
    log = []

    async def ax_query():
        log.append("query")
        return answer(shown, ())

    async def ax_out_of_view():
        log.append("query+out_of_view")
        return answer(shown, hidden)

    async def ax_reveal(c):
        log.append(("reveal", c["title"]))
        return reveal(c)

    async def act(lines, rects=None):
        log.append(("act", list(lines)))
        return [f"{line} (ok)" for line in lines]

    @contextmanager
    def live_turn():
        yield True

    ring = FrameRing()
    clock = SessionClock()
    ring.push(Frame(_jpeg(), 1280, 831, clock.now()))
    session = SimpleNamespace(
        ring=ring,
        clock=clock,
        live_act=AsyncMock(side_effect=act),
        live_turn=live_turn,
        emit=AsyncMock(),
        frames_held=None,
        mode=mode,
    )
    resolver = Resolver(ax_query, None, ring.newest, ring=ring, ax_out_of_view=ax_out_of_view, ax_reveal=ax_reveal)
    return LiveAgent(session, FakeLiveBackend(), resolver, None), log


def number(a, title):
    return next(n for n, e in a.resolver.screen.newest.items() if e.name == title)


# ---------------------------------------------------------------- switch off


def test_off_the_list_text_is_byte_identical_and_the_client_is_not_asked(switch):
    switch(False)
    plain, _ = ScreenList().build([dict(e) for e in SHOWN])
    with_hidden, entries = ScreenList().build(answer(SHOWN, BELOW + ABOVE))
    assert with_hidden == plain
    assert "out of view" not in with_hidden and len(entries) == len(SHOWN)

    a, log = agent(SHOWN, [*BELOW, ZEBRA], reveal=lambda c: pytest.fail("no reveal with the switch off"))

    async def run():
        await a.refresh_list()
        return await a._resolve_line(f"click #{number(a, 'Entry 3')}"), await a._resolve_line('click @"Zebra settings"')

    (line, err), (far, far_err) = asyncio.run(run())
    assert err is None and line == "click 140 202"
    assert far is None and "could not find" in far_err
    assert "query+out_of_view" not in log and not any(isinstance(x, tuple) for x in log)
    assert a.backend.contexts[0].count("\n") == len(SHOWN)
    assert not a.resolver.lists_out_of_view and a.resolver.hidden() == []


def test_off_the_prompt_is_as_before(switch):
    switch(False)
    for platform in ("windows", "macos"):
        p = live_prompt(platform)
        assert p == live_prompt(platform, out_of_view=False) and OUT_OF_VIEW_LINE not in p
        assert "press pagedown (or pageup)" in p
        on = live_prompt(platform, out_of_view=True)
        assert on.replace(OUT_OF_VIEW_LINE, "") == p
        assert "press pagedown (or pageup)" in on and "out of view" in on


def test_off_an_answer_with_out_of_view_reads_as_the_same_elements():
    # Other modes read ax.query answers too: the hidden ones stay apart.
    reply = {"elements": [dict(e) for e in SHOWN], "frame": [1280, 831], "out_of_view": [dict(e) for e in BELOW]}
    out = ax_answer(reply)
    assert list(out) == [dict(e) for e in SHOWN]
    assert len(out.out_of_view) == len(BELOW) and all(e["side"] == "below" for e in out.out_of_view)
    reply["out_of_view"] = [{"role": "row", "x": 0, "y": 900, "w": 10, "h": 10, "side": "below"}]  # no name
    assert ax_answer(reply).out_of_view == ()


# ----------------------------------------------------------------- switch on


def test_on_entries_come_last_with_their_side_in_reading_order(switch):
    switch(True)
    text, entries = ScreenList().build(answer(SHOWN, [ZEBRA, *ABOVE]))
    lines = text.splitlines()[1:]
    assert lines[: len(SHOWN)] == [f'#{i + 1} row "Entry {i}"' for i in range(len(SHOWN))]
    assert lines[len(SHOWN) :] == [
        '#12 row "Entry top" (above, out of view)',
        '#11 row "Zebra settings" (below, out of view)',
    ]
    assert entries[11].side == "below" and entries[12].side == "above" and entries[1].side == ""


def test_on_a_number_stays_with_its_element_and_its_side(switch):
    switch(True)
    screen = ScreenList()
    _, first = screen.build(answer(SHOWN, [ZEBRA]))
    screen.record("a", first, 0)
    # Scrolled: Zebra shows now, so it is a new entry with its own number.
    _, second = screen.build(answer([*SHOWN, dict(ZEBRA, y=700, side=None)], []))
    zebra = [e for e in second.values() if e.name == "Zebra settings"]
    assert len(zebra) == 1 and zebra[0].side == "" and zebra[0].n not in first
    _, third = screen.build(answer(SHOWN, [ZEBRA]))
    assert [n for n, e in third.items() if e.name == "Zebra settings"] == [n for n, e in first.items() if e.side]


def test_on_the_caps_hold_and_what_is_on_screen_is_never_pushed_out(switch):
    switch(True)
    hidden = [el("row", f"Hidden {i}", 40, 900 + 30 * i, side="below") for i in range(200)]
    text, entries = ScreenList().build(answer(SHOWN, hidden))
    assert sum(1 for e in entries.values() if e.side) == resolve.LIST_OUT_OF_VIEW_MAX == 60
    # Nearest first: the first 60 the client sent.
    assert {e.name for e in entries.values() if e.side} == {f"Hidden {i}" for i in range(60)}

    many = [el("button", f"Button {i}", 10, 10 + i) for i in range(LIST_MAX_LINES)]
    text, entries = ScreenList().build(answer(many, hidden))
    assert len(entries) == LIST_MAX_LINES and not any(e.side for e in entries.values())

    wide = [el("button", f"Button {i} " + "y" * 50, 10, 10 + i) for i in range(70)]
    long_hidden = [el("row", f"Hidden {i} " + "z" * 50, 40, 900 + i, side="below") for i in range(60)]
    text, entries = ScreenList().build(answer(wide, long_hidden))
    assert len(text) <= LIST_MAX_CHARS and len(text.splitlines()) - 1 <= LIST_MAX_LINES
    shown = [e for e in entries.values() if not e.side]
    assert len(shown) == len(wide), "every element on screen is listed"
    assert 0 < sum(1 for e in entries.values() if e.side) < 60


def test_on_the_list_asks_for_what_is_out_of_view_and_the_prompt_says_so(switch):
    switch(True)
    a, log = agent(SHOWN, [ZEBRA])

    async def run():
        await a.refresh_list()

    asyncio.run(run())
    assert log == ["query+out_of_view"]
    assert a.backend.contexts[0].endswith('#11 row "Zebra settings" (below, out of view)')
    assert a.resolver.lists_out_of_view
    prompt = live_prompt("windows", out_of_view=a.resolver.lists_out_of_view)
    assert OUT_OF_VIEW_LINE in prompt and "#57 row" in prompt


# --------------------------------------------------------------- acting on it


def revealed_at(x, y):
    def reveal(c):
        out = answer([*SHOWN, dict(c, x=x, y=y, side=None)], [])
        out.revealed = dict(c, x=x, y=y, side=None)
        return out

    return reveal


def test_click_on_an_entry_out_of_view_scrolls_it_into_view_then_clicks_its_new_centre(switch):
    switch(True)
    a, log = agent(SHOWN, [ZEBRA], reveal=revealed_at(40, 500))

    async def run():
        await a.refresh_list()
        n = number(a, "Zebra settings")
        a.s.ring.push(Frame(_jpeg(), 1280, 831, a.s.clock.now()))  # the frame after the scroll
        return await a.tool_act([f"click #{n}"])

    result = asyncio.run(run())
    assert result["ok"] is True, result
    steps = [x for x in log if isinstance(x, tuple)]
    assert steps == [("reveal", "Zebra settings"), ("act", ["click 140 512"])]
    assert a.reveals == 1 and a.reveals_failed == 0


def test_double_and_a_name_that_is_out_of_view_reveal_too(switch):
    switch(True)
    a, log = agent(SHOWN, [ZEBRA], reveal=revealed_at(40, 400))

    async def run():
        await a.refresh_list()
        n = number(a, "Zebra settings")
        double = await a._resolve_line(f"double #{n}", reveal=True)
        # Once it shows, its name finds it where it is: no second scroll.
        again = await a._resolve_line('click @"Zebra settings"', reveal=True)
        return double, again

    assert asyncio.run(run()) == (("double 140 412", None), ("click 140 412", None))
    assert [x for x in log if isinstance(x, tuple)] == [("reveal", "Zebra settings")]

    b, log = agent(SHOWN, [ZEBRA], reveal=revealed_at(40, 300))

    async def by_name():
        await b.refresh_list()
        return await b._resolve_line('click @"Zebra settings"', reveal=True)

    assert asyncio.run(by_name()) == ("click 140 312", None)
    assert [x for x in log if isinstance(x, tuple)] == [("reveal", "Zebra settings")]


def test_a_failed_reveal_is_not_ok_and_nothing_is_clicked(switch):
    switch(True)

    def fails(c):
        out = answer(SHOWN, [ZEBRA])
        out.reveal_error = "not in view after 8 tries: nothing was clicked"
        return out

    a, log = agent(SHOWN, [ZEBRA], reveal=fails)

    async def run():
        await a.refresh_list()
        return await a.tool_act([f"click #{number(a, 'Zebra settings')}"])

    result = asyncio.run(run())
    assert result["ok"] is False
    assert "could not be scrolled into view: not in view after 8 tries" in result["error"]
    assert not any(x[0] == "act" for x in log if isinstance(x, tuple))
    assert a.reveals == 0 and a.reveals_failed == 1


def test_no_answer_to_a_reveal_is_not_ok(switch):
    switch(True)
    a, log = agent(SHOWN, [ZEBRA], reveal=lambda c: None)

    async def run():
        await a.refresh_list()
        return await a.tool_act([f"click #{number(a, 'Zebra settings')}"])

    result = asyncio.run(run())
    assert result["ok"] is False and "the app did not answer" in result["error"]
    assert not any(x[0] == "act" for x in log if isinstance(x, tuple))


@pytest.mark.parametrize("mode", ["dry-run", "guide"])
def test_modes_that_never_act_do_not_scroll(switch, mode):
    switch(True)
    a, log = agent(SHOWN, [ZEBRA], reveal=lambda c: pytest.fail("no reveal"), mode=mode)

    async def run():
        await a.refresh_list()
        return await a._resolve_line(f"click #{number(a, 'Zebra settings')}", reveal=True)

    line, err = asyncio.run(run())
    assert line is None and "nothing scrolls in this mode" in err


def test_only_a_click_scrolls(switch):
    switch(True)
    a, log = agent(SHOWN, [ZEBRA], reveal=lambda c: pytest.fail("no reveal"))

    async def run():
        await a.refresh_list()
        n = number(a, "Zebra settings")
        return await a._resolve_line(f"click #{n}"), await a._resolve_line(f"scroll #{n} 0 600", reveal=True)

    (line, err), (scroll, err2) = asyncio.run(run())
    assert line is None and "out of view (below): click it" in err
    assert scroll is None and "out of view" in err2


def test_an_entry_the_person_scrolled_to_is_clicked_where_it_shows(switch):
    switch(True)
    shown = list(SHOWN)
    hidden = [ZEBRA]
    a, log = agent(shown, hidden, reveal=lambda c: pytest.fail("no reveal"))

    async def run():
        await a.refresh_list()
        n = number(a, "Zebra settings")
        hidden.clear()
        shown.append(el("row", "Zebra settings", 40, 600))
        await a.resolver.refresh()
        return await a._resolve_line(f"click #{n}", reveal=True)

    assert asyncio.run(run()) == ("click 140 612", None)


# ---------------------------------------------------------------- the wire


def test_the_session_asks_for_out_of_view_only_when_told_and_reveals_with_the_element():
    sent = []

    async def request(key, kind, timeout, **fields):
        sent.append((kind, timeout, fields))
        reply = {"elements": [dict(e) for e in SHOWN], "frame": [1280, 831]}
        if fields.get("reveal"):
            reply["revealed"] = dict(fields["reveal"], y=500, side=None)
        return reply

    s = SimpleNamespace(request=request, frame_guard=None)
    s._ax_reply = functools.partial(Session._ax_reply, s)

    async def run():
        plain = await Session.ax_query(s)
        asked = await Session.ax_query(s, out_of_view=True)
        shown = await Session.ax_reveal(s, dict(ZEBRA, value="secret"))
        return plain, asked, shown

    plain, asked, shown = asyncio.run(run())
    assert set(sent[0][2]) == {"query_id"} and sent[0][1] == 2.0
    assert sent[1][2]["out_of_view"] is True and sent[1][1] == 2.0
    kind, timeout, fields = sent[2]
    assert kind == "ax.query" and timeout == REVEAL_WAIT_S and fields["out_of_view"] is True
    assert fields["reveal"] == {k: ZEBRA[k] for k in ("role", "title", "x", "y", "w", "h", "side")}
    assert shown.revealed["y"] == 500 and shown.reveal_error is None
    assert plain.revealed is None and asked.revealed is None


def test_a_fresh_process_lists_out_of_view_unless_told_not_to():
    import os
    import subprocess
    import sys

    def started(value):
        env = {k: v for k, v in os.environ.items() if k != "FREEFALL_LIST_OUT_OF_VIEW"}
        if value is not None:
            env["FREEFALL_LIST_OUT_OF_VIEW"] = value
        code = "from freefall.live import resolve; print(resolve.LIST_OUT_OF_VIEW, resolve.LIST_PAGE_MARK)"
        return subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True).stdout.split()

    assert started(None) == ["True", "False"]
    assert started("1") == ["True", "False"]
    assert started("0") == ["False", "False"]
