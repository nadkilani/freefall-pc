"""Capability `draw.marks`: a client that draws only circles, boxes, numbered
steps and the written answer (the Windows app's Guide overlay). The brain
offers only those and refuses the rest with feedback, so the client never
gets a line it cannot draw (#12)."""

import asyncio

from freefall import draw
from freefall.brain.prompt import DRAW_SECTION, DRAW_VISIBLE_NOTE, GUIDE_PROMPT_MARKS, system_prompt
from freefall.commands import Command, parse_line
from freefall.providers.fake import FakeProvider

from brain_host import as_brain_host
from test_draw import answer_all, client
from test_protocol_spec import envelope, errors
from test_elements import FIELD, RESULT, SEARCH, SEND, payload
from test_server import send, until

W, H = 400, 300


def line(text):
    return parse_line(text, width=W, height=H)


def test_the_subset_is_circles_boxes_steps_and_the_answer():
    for ok in ('circle 40 40 10 "Here"', "box 10 10 50 20 @a keep", 'step 2 100 100 "Then"', "highlight 1 1 5 5",
               "erase @a", "clear", 'answer "1. Open it\\n2. Save"'):
        cmd = line(ok)
        assert isinstance(cmd, Command), ok
        assert draw.mark_refusal(cmd) is None, ok
    for refused in ("arrow 1 1 50 50", 'label 10 10 "x"', 'card 10 10 "x"', "pen 10 10 5 5", "line 1 1 9 9",
                    "ellipse 1 1 20 20"):
        assert "draws only" in draw.mark_refusal(line(refused)), refused
    for option in ("circle 40 40 10 color=red", "box 10 10 50 20 width=4"):
        assert "one colour" in draw.mark_refusal(line(option)), option


def test_the_marks_prompt_offers_only_what_the_client_draws():
    prompt = system_prompt(guide=True, platform="windows", draw=True, draw_marks=True, elements=True)
    assert prompt.startswith(GUIDE_PROMPT_MARKS.replace("their Mac", "their Windows 11 PC"))
    for verb in ("answer \"text\"", "circle X Y R", "box X Y W H", "step K X Y", "erase @id"):
        assert verb in prompt
    for absent in ("arrow X1", "pen X Y", "card X Y", "label X Y", "color=", "box #N", "step K #N"):
        assert absent not in prompt, absent
    assert DRAW_VISIBLE_NOTE not in system_prompt(guide=True, draw=True, draw_marks=True, draw_visible=True)
    # Outside Guide the client draws nothing while acting: no drawing section.
    assert DRAW_SECTION not in system_prompt(platform="windows", draw=True, draw_marks=True)
    # On the 0-1000 grid the radius is on the grid too.
    assert "radius R (on the grid)" in system_prompt("norm1000", guide=True, draw=True, draw_marks=True)


def test_a_marks_client_gets_marks_and_feedback_for_the_rest(monkeypatch):
    as_brain_host(monkeypatch, "windows")
    planner = FakeProvider(
        script=[
            'answer "1. Type in the field\\n2. Click Search"\nstep 1 4 10 "Type"\nstep 2 #2 "Then"\n'
            'box 90 10 30 16 "Search" @go keep\ncircle 40 18 12 color=red\narrow 1 1 40 40\npen 10 40 30 0\n',
        ]
    )
    monkeypatch.setattr("freefall.server.session.get_provider", lambda *_: planner)

    async def run():
        async with client(capabilities=("ax.query", "ax.elements", "draw.marks"), platform="windows") as (ws, s):
            await send(ws, "ax.elements", **payload(FIELD, SEARCH, SEND, RESULT))
            await asyncio.sleep(0.05)
            await send(ws, "input.text.append", text="how do I search")
            lines = await answer_all(ws, 3)
            await until(ws, "task.updated", state="done")
            assert lines == [
                'answer "1. Type in the field\\n2. Click Search"',
                'step 1 4 10 "Type"',
                'box 90 10 30 16 "Search" @go keep',
            ]
            prompt = planner.calls[0]["messages"][0].content
            assert prompt.startswith(system_prompt(guide=True, platform="windows", draw=True, draw_marks=True))
            assert "box #N" not in prompt
            assert not s.acted

    asyncio.run(run())


def test_full_draw_wins_over_marks(monkeypatch):
    """A client with both draws everything (the subset is only for marks alone)."""
    as_brain_host(monkeypatch, "macos")
    planner = FakeProvider(script=['arrow 1 1 40 40 "There"\nsay "ok"\n'])
    monkeypatch.setattr("freefall.server.session.get_provider", lambda *_: planner)

    async def run():
        async with client(capabilities=("ax.query", "draw", "draw.marks"), target=None) as (ws, s):
            await send(ws, "input.text.append", text="where")
            lines = await answer_all(ws, 2)
            assert lines[0] == 'arrow 1 1 40 40 "There"'

    asyncio.run(run())


def test_a_step_on_a_control_carries_the_controls_rectangle(monkeypatch):
    """The model writes `step K X Y`; the line stays a point, and the command
    takes the rectangle of the control-sized element under it from the
    turn's table, for the app to outline. Nowhere near one, or on a pane,
    it stays a point."""
    as_brain_host(monkeypatch, "windows")
    pane = dict(n=5, role="AXGroup", title="Pane", id="pane", x=0, y=50, w=128, h=46)  # frame 128x96
    planner = FakeProvider(
        script=['step 1 44 18 "Type"\nstep 2 110 85 "Then"\nstep 3 120 5 "Last"\ndone "Shown"\n']
    )
    monkeypatch.setattr("freefall.server.session.get_provider", lambda *_: planner)

    async def run():
        async with client(capabilities=("ax.query", "ax.elements", "draw.marks"), platform="windows") as (ws, s):
            await send(ws, "ax.elements", **payload(FIELD, SEARCH, SEND, RESULT, pane))
            await asyncio.sleep(0.05)
            await send(ws, "input.text.append", text="how do I search")
            cmds = []
            for _ in range(3):
                c = (await until(ws, "computer.commands"))["cmds"][0]
                cmds.append(c)
                await send(ws, "computer.command.results", results=[dict(cmd_id=c["cmd_id"], at=1, ok=True)])
            assert [c["line"] for c in cmds] == ['step 1 44 18 "Type"', 'step 2 110 85 "Then"', 'step 3 120 5 "Last"']
            assert cmds[0]["rect"] == [4, 10, 80, 16]
            assert "rect" not in cmds[1] and "rect" not in cmds[2]
            assert not errors(envelope("computer.commands", {"cmds": cmds}))  # the protocol knows `rect`

    asyncio.run(run())
