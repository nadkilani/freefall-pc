"""The whole desktop: a client with no target app pushes element tables of
the window in front and the taskbar (clients/windows/src/desktop.rs), and
answers ax.query from them. The brain accepts those tables, Live lists them
and clicks `#N` with no lookup and no grounder call, a client that cannot
give the window in front's elements sends the lookup straight to the
grounder, and the planner (whose `press #N` the client would refuse on the
whole desktop) is not given the table."""

import asyncio
import json
import time
from io import BytesIO

import pytest
from PIL import Image

from freefall.config import Config
from freefall.elements import AxAnswer, ElementStore, ax_answer
from freefall.live.resolve import Resolver
from freefall.server.session import Session
from freefall.types import Frame

W, H = 1280, 831


def el(n, role, title, x, y, w=80, h=24):
    return dict(n=n, role=role, title=title, x=x, y=y, w=w, h=h)


# Notepad in front, and the taskbar at the bottom of the frame.
FILE = el(1, "menuitem", "File", 10, 40, 40, 20)  # centre 30 50
EDITOR = el(2, "document", "Text editor", 10, 70, 1200, 600)
START = el(3, "button", "Start", 600, 790, 40, 40)  # centre 620 810
NOTEPAD = el(4, "button", "Notepad - 1 running window", 700, 790, 40, 40)


def table(*elements, name="t1", seq=1, frame=(W, H)):
    return {"table": name, "frame_seq": seq, "frame": list(frame), "elements": list(elements)}


def _jpeg():
    buf = BytesIO()
    Image.new("RGB", (W, H), "black").save(buf, "JPEG")
    return buf.getvalue()


class Client:
    """The client end of a session's socket: answers ax.query with `reply`
    and counts the queries."""

    def __init__(self, reply=None):
        self.session = None
        self.reply = reply
        self.queries = 0
        self.sent = []

    async def send(self, text):
        msg = json.loads(text)
        self.sent.append(msg["type"])
        if msg["type"] == "ax.query" and self.reply is not None:
            self.queries += 1
            qid = msg["data"]["query_id"]
            reply = dict(self.reply, query_id=qid)
            asyncio.get_running_loop().call_soon(self.session.resolve, qid, reply)


def desktop_session(reply=None):
    """A remote session without a target app (the whole desktop)."""
    cfg = Config(provider="fake:scripted", decider="local", grounder="", live_provider="fake:fixture")
    s = Session(cfg)
    ws = Client(reply)
    ws.session = s
    s.ws, s.local = ws, False
    s.capabilities = {"ax.query", "ax.elements"}
    s.ring.push(Frame(_jpeg(), W, H, s.clock.now()))
    return s, ws


async def push(s, data):
    await s.receive(json.dumps(dict(type="ax.elements", data=data)))


def test_a_whole_desktop_client_may_push_tables_and_their_rects_are_checked():
    async def run():
        s, _ = desktop_session()
        assert s.target_app is None
        off = el(9, "button", "Off the frame", W + 10, 10)
        await push(s, table(FILE, START, off))
        t = s.elements.latest
        assert [e["title"] for e in t.elements.values()] == ["File", "Start"], "nothing off the frame"
        # A table for another frame size is kept but fits no frame of this one.
        await push(s, table(FILE, name="t2", frame=(800, 600)))
        assert s.elements.for_frame(W, H) is None
        # A local session (no client) never takes tables.
        local = Session(Config(provider="fake:scripted", decider="local", grounder=""))
        with pytest.raises(ValueError):
            await local.receive(json.dumps(dict(type="ax.elements", data=table(FILE))))

    asyncio.run(run())


def test_the_planner_gets_no_table_on_the_whole_desktop():
    # press #N needs a client bound to one app: the whole-desktop client
    # refuses it (no_target_app), so the planner is never told it can.
    s, _ = desktop_session()
    assert s.brain().elements is None
    s.target_app = "FixtureApp"
    assert s.brain().elements is s.elements


class Grounder:
    name = "fake-grounder"

    def __init__(self):
        self.calls = 0

    async def locate(self, target, frame):
        self.calls += 1
        return (640, 400)


def test_live_on_the_whole_desktop_lists_the_table_and_clicks_a_number_without_asking():
    async def run():
        s, ws = desktop_session(reply={"elements": [], "frame": [W, H]})
        await push(s, table(FILE, EDITOR, START, NOTEPAD))
        await s.live_start()
        try:
            agent = s.live
            grounder = agent.resolver.grounder = Grounder()
            for _ in range(100):
                if agent.backend.contexts:
                    break
                await asyncio.sleep(0.02)
            listed = agent.backend.contexts[0].splitlines()
            # The editor's text area is one line too: the model can click into it.
            assert listed[1:] == [
                '#1 menuitem "File"',
                '#2 document "Text editor"',
                '#3 button "Start"',
                '#4 button "Notepad - 1 running window"',
            ]
            line, err = await agent._resolve_line("click #3")
            assert err is None and line == "click 620 810", (line, err)
            # A description of a listed element is found in the table too.
            found = await agent.resolver.find("the start button")
            assert (found.x, found.y, found.via) == (620, 810, "ax")
            assert ws.queries == 0, "no ax.query round trip"
            assert grounder.calls == 0, "no grounder call"
            # Another window in front: its table follows, and so does the list.
            calc = el(1, "button", "Equals", 300, 300, 60, 40)
            await push(s, table(calc, START, name="t2", seq=2))
            for _ in range(150):
                if len(agent.backend.contexts) > 1:
                    break
                await asyncio.sleep(0.02)
            assert '#5 button "Equals"' in agent.backend.contexts[-1].splitlines()
        finally:
            await s.live_stop()

    asyncio.run(run())


@pytest.mark.parametrize(
    "reply",
    [
        {"elements": [], "frame": [W, H], "unreadable": True},  # a game in front
        {"elements": [], "app": None},  # a client from before `unreadable`
        {"elements": [START], "frame": [W, H], "unreadable": True},  # the taskbar only
    ],
)
def test_a_client_that_cannot_give_the_window_in_front_goes_straight_to_the_grounder(reply):
    async def run():
        s, ws = desktop_session(reply=reply)
        grounder = Grounder()
        r = Resolver(s.ax_query, grounder, s.ring.newest, elements=ElementStore(), ring=s.ring)
        t0 = time.perf_counter()
        found = await r.find("the play button", wait_s=1.5)
        took = time.perf_counter() - t0
        assert (found.x, found.y) == (640, 400) and found.via == "grounder:fake-grounder"
        assert ws.queries == 1, "asked once, never again"
        assert grounder.calls == 1
        assert took < 0.5, f"no retries: {took:.2f} s"
        # What it does give is still matched by name.
        if reply["elements"]:
            hit = await r.find("Start")
            assert hit.via == "ax" and grounder.calls == 1

    asyncio.run(run())


def test_an_empty_answer_with_a_frame_still_retries_for_a_moment():
    # One app (or a window still opening): its control may be about to appear.
    async def run():
        s, ws = desktop_session(reply={"elements": [], "frame": [W, H]})
        r = Resolver(s.ax_query, Grounder(), s.ring.newest)
        t0 = time.perf_counter()
        await r.find("the play button", wait_s=0.6)
        assert time.perf_counter() - t0 >= 0.5 and ws.queries >= 2

    asyncio.run(run())


def test_ax_answer_says_what_the_client_can_give():
    assert ax_answer({"elements": [START], "frame": [W, H]}) == [START]
    assert ax_answer({"elements": [START], "frame": [W, H]}).final is False
    final = ax_answer({"elements": [START, "junk"], "frame": [W, H], "unreadable": True})
    assert isinstance(final, AxAnswer) and final == [START] and final.final is True
    assert ax_answer({"elements": [], "frame": [W, H], "unreadable": True}) is None
    assert ax_answer({"elements": [], "app": None}) is None
    assert ax_answer({"elements": [], "frame": [W, H]}) == []
    assert ax_answer({"elements": "junk", "frame": [W, H]}) == []
