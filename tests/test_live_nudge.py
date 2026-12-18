"""LIVE_NUDGE: a Live reply that agrees to act and sends no tool call gets
one note telling the model so. Off by default."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock

import pytest

from freefall.live import agent as live_agent
from freefall.live import resolve
from freefall.live.agent import agrees_without_acting
from freefall.live.base import LiveEvent
from tests.test_live_screen_list import SEND, agent


@pytest.mark.parametrize(
    "reply",
    [
        "Got it, I'll keep an eye out for it.",
        "Right, waiting for that dialog to appear.",
        "Sure, on it...",
        "Sure, doing that again...",
        "Whoops, let me try that again.",
        "Okay, clicking that now.",
    ],
)
def test_a_reply_that_agrees_to_act_is_one(reply):
    assert agrees_without_acting(reply)


@pytest.mark.parametrize(
    "reply",
    [
        "It's set to one hundred percent.",
        "The zoom level is 100%.",
        "Okay, stopping.",
        "Right, stopping there. Let me know when you're ready to continue.",
        "Which export format would you like: PDF or CSV?",
        "Sorry, which format would you prefer?",
        "",
        "   ",
    ],
)
def test_an_answer_a_stop_and_a_question_back_are_not(reply):
    assert not agrees_without_acting(reply)


def turn(a, *events):
    async def run():
        for ev in events:
            await a._on_event(ev)

    asyncio.run(run())


def nudged_agent(monkeypatch, on=True):
    monkeypatch.setattr(resolve, "LIVE_NUDGE", on)
    a, _, _ = agent([SEND])
    a.backend.send_text = AsyncMock()
    a.user_inputs = 1
    return a


SAID = LiveEvent("transcript_out", text="Sure, on it...")
END = LiveEvent("turn_complete")


def test_it_is_on_by_default_and_the_switch_turns_it_off(monkeypatch):
    assert resolve.LIVE_NUDGE is True
    a = nudged_agent(monkeypatch, on=False)
    turn(a, SAID, END)
    assert a.backend.send_text.await_count == 0


def test_agreeing_with_no_tool_call_is_nudged_once_for_each_request(monkeypatch):
    a = nudged_agent(monkeypatch)
    turn(a, SAID, END)
    a.backend.send_text.assert_awaited_once_with(live_agent.NUDGE)
    # The model's answer to the note is its answer: no second note.
    turn(a, LiveEvent("transcript_out", text="Okay."), END)
    assert a.backend.send_text.await_count == 1
    # The user speaks again and the same thing happens: one more.
    a.user_inputs += 1
    turn(a, SAID, END)
    assert a.backend.send_text.await_count == 2


def test_a_turn_with_a_tool_call_is_not_nudged(monkeypatch):
    a = nudged_agent(monkeypatch)
    call = LiveEvent("tool_call", call_id="c1", name="act", args={"lines": ['click @"Send"']})

    async def run():
        await a.refresh_list()
        await a._on_event(SAID)
        await a._on_event(call)
        await asyncio.gather(*a._tool_tasks.values())
        await a._on_event(END)

    asyncio.run(run())
    assert a.backend.send_text.await_count == 0


def test_an_answer_and_a_stop_are_not_nudged(monkeypatch):
    a = nudged_agent(monkeypatch)
    turn(a, LiveEvent("transcript_out", text="It's set to one hundred percent."), END)
    a.user_inputs += 1
    turn(a, LiveEvent("transcript_out", text="Okay, stopping."), END)
    assert a.backend.send_text.await_count == 0


def test_the_spoken_confirmation_after_an_act_is_not_nudged(monkeypatch):
    # gemini-live-1 ends the turn after the tool call and then says "Sure,
    # clicking that now." as a turn with no call in it: 100 of 102 notes in
    # the first scoring went out after the act had already run.
    a = nudged_agent(monkeypatch)
    call = LiveEvent("tool_call", call_id="c1", name="act", args={"lines": ['click @"Send"']})

    async def run():
        await a.refresh_list()
        await a._on_event(call)
        await asyncio.gather(*a._tool_tasks.values())
        await a._on_event(END)
        await a._on_event(SAID)
        await a._on_event(END)

    asyncio.run(run())
    assert a.backend.send_text.await_count == 0


def test_a_late_piece_of_the_same_sentence_does_not_bring_the_note_back(monkeypatch):
    # The transcript of what the user said can arrive after the call it led
    # to, and count as a new thing said. A call a moment ago still means
    # the model acted.
    a = nudged_agent(monkeypatch)
    a._called_inputs, a._called_t = a.user_inputs, a.s.clock.now()
    a.user_inputs += 1
    turn(a, SAID, END)
    assert a.backend.send_text.await_count == 0
    # Long after the last call, an empty agreement to a new request is told.
    a._called_t = a.s.clock.now() - live_agent.NUDGE_QUIET_S - 1
    turn(a, SAID, END)
    assert a.backend.send_text.await_count == 1


def test_a_quick_follow_up_after_the_previous_turn_ended_is_nudged(monkeypatch):
    # "Click Export as PDF." -> click -> "Got it." (turn_complete), then
    # "No, the other one." a few seconds later (within NUDGE_QUIET_S): an
    # empty agreement to the follow-up is nudged at once.
    a = nudged_agent(monkeypatch)
    call = LiveEvent("tool_call", call_id="c1", name="act", args={"lines": ['click @"Send"']})

    async def run():
        await a.refresh_list()
        await a._on_event(LiveEvent("transcript_in", text="Click Export as PDF.", final=True))
        await a._on_event(call)
        await asyncio.gather(*a._tool_tasks.values())
        await a._on_event(LiveEvent("transcript_out", text="Got it, exporting as PDF."))
        await a._on_event(END)
        # User speaks a new request within NUDGE_QUIET_S of the first call.
        await a._on_event(LiveEvent("transcript_in", text="No, the other one.", final=True))
        await a._on_event(LiveEvent("transcript_out", text="Got it, switching to CSV instead."))
        await a._on_event(END)

    asyncio.run(run())
    a.backend.send_text.assert_awaited_once_with(live_agent.NUDGE)


def test_a_quick_follow_up_that_acts_is_still_not_nudged(monkeypatch):
    a = nudged_agent(monkeypatch)
    c1 = LiveEvent("tool_call", call_id="c1", name="act", args={"lines": ['click @"Send"']})
    c2 = LiveEvent("tool_call", call_id="c2", name="act", args={"lines": ['click @"Send"']})

    async def run():
        await a.refresh_list()
        await a._on_event(LiveEvent("transcript_in", text="Click Export as PDF.", final=True))
        await a._on_event(c1)
        await asyncio.gather(*a._tool_tasks.values())
        await a._on_event(END)
        await a._on_event(LiveEvent("transcript_in", text="No, the other one.", final=True))
        await a._on_event(c2)
        await asyncio.gather(*a._tool_tasks.values())
        await a._on_event(END)
        await a._on_event(LiveEvent("transcript_out", text="Got it, switched to CSV."))
        await a._on_event(END)

    asyncio.run(run())
    assert a.backend.send_text.await_count == 0

