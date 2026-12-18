"""LIVE_SILENT_NOTE: the service sent the words of a request and the model
then sent nothing at all. A few seconds later the model is told once what
was said."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock

from freefall.live import agent as live_agent
from freefall.live import resolve
from freefall.live.base import LiveEvent
from tests.test_live_screen_list import SEND, agent

WAIT = 0.02


def run(*steps, on=True, monkeypatch=None, after=WAIT * 4):
    """Feed the events (a float is a pause in seconds) and return the agent."""
    if monkeypatch is not None:
        monkeypatch.setattr(resolve, "LIVE_SILENT_NOTE", on)

    async def go():
        a, _, _ = agent([SEND])
        a.SILENT_TURN_S = WAIT
        a.backend.send_text = AsyncMock()
        a.s.stop = AsyncMock()
        for step in steps:
            if isinstance(step, float):
                await asyncio.sleep(step)
            else:
                await a._on_event(step)
        await asyncio.sleep(after)
        await asyncio.gather(*a.tasks, return_exceptions=True)
        return a

    return asyncio.run(go())


def heard(text, final=True):
    return LiveEvent("transcript_in", text=text, final=final)


def test_it_is_off_by_default():
    # It answered speech meant for someone else in 19 of 20 scored tries (resolve.py).
    assert resolve.LIVE_SILENT_NOTE is False


def test_words_heard_and_no_answer_get_one_note_with_the_words(monkeypatch):
    a = run(heard("Open the link."), monkeypatch=monkeypatch)
    a.backend.send_text.assert_awaited_once()
    note = a.backend.send_text.await_args.args[0]
    assert note == live_agent.SILENT_NOTE.format(heard="Open the link.")
    assert a.silent_notes == 1
    assert any("silent_note" in e for e in a.trace)


def test_the_switch_turns_it_off(monkeypatch):
    a = run(heard("Open the link."), on=False, monkeypatch=monkeypatch)
    assert a.backend.send_text.await_count == 0


def test_a_spoken_reply_means_no_note(monkeypatch):
    a = run(heard("What's the zoom level?"), LiveEvent("transcript_out", text="It is 100%."), monkeypatch=monkeypatch)
    assert a.backend.send_text.await_count == 0


def test_voice_alone_means_no_note(monkeypatch):
    a = run(heard("What's the zoom level?"), LiveEvent("audio_out", audio=b"\0\0" * 240), monkeypatch=monkeypatch)
    assert a.backend.send_text.await_count == 0


def test_a_tool_call_means_no_note(monkeypatch):
    call = LiveEvent("tool_call", name="act", args={"lines": ["click #1"]}, call_id="c1")
    a = run(heard("Click Send."), call, monkeypatch=monkeypatch)
    assert not [c for c in a.backend.send_text.await_args_list if "have not answered" in c.args[0]]


def test_the_wait_starts_again_with_each_piece_of_the_sentence(monkeypatch):
    a = run(
        heard("Click the submit", final=False),
        WAIT * 0.6,
        heard(" button for me", final=False),
        WAIT * 0.6,
        LiveEvent("transcript_out", text="Sure."),
        monkeypatch=monkeypatch,
    )
    assert a.backend.send_text.await_count == 0


def test_the_note_carries_the_whole_sentence_heard_in_pieces(monkeypatch):
    a = run(heard("Click the submit", final=False), heard(" button", final=False), monkeypatch=monkeypatch)
    a.backend.send_text.assert_awaited_once()
    assert '"Click the submit button"' in a.backend.send_text.await_args.args[0]


def test_a_stop_word_gets_no_note(monkeypatch):
    a = run(heard("Stop."), monkeypatch=monkeypatch)
    assert not [c for c in a.backend.send_text.await_args_list if "have not answered" in c.args[0]]


def test_a_sound_with_no_words_gets_no_note(monkeypatch):
    a = run(heard("..."), monkeypatch=monkeypatch)
    assert a.backend.send_text.await_count == 0


def test_a_request_followed_by_another_is_left_to_the_later_one(monkeypatch):
    a = run(
        heard("Click Export as PDF."),
        WAIT * 0.5,
        LiveEvent("activity", active=True),
        heard("No, the other one."),
        LiveEvent("transcript_out", text="Sure."),
        monkeypatch=monkeypatch,
    )
    assert a.backend.send_text.await_count == 0


def test_one_note_for_each_request_and_a_new_request_can_get_its_own(monkeypatch):
    a = run(
        heard("Open the link."),
        WAIT * 3,
        LiveEvent("activity", active=True),
        heard("Open the link."),
        monkeypatch=monkeypatch,
    )
    assert a.backend.send_text.await_count == 2


def test_a_quote_in_what_was_heard_cannot_close_the_quoted_words(monkeypatch):
    a = run(heard('Type "hello" there.'), monkeypatch=monkeypatch)
    assert "\"Type 'hello' there.\"" in a.backend.send_text.await_args.args[0]


def test_closing_the_session_drops_the_wait(monkeypatch):
    monkeypatch.setattr(resolve, "LIVE_SILENT_NOTE", True)

    async def go():
        a, _, _ = agent([SEND])
        a.SILENT_TURN_S = WAIT
        a.backend.send_text = AsyncMock()
        await a._on_event(heard("Open the link."))
        await a.close()
        await asyncio.sleep(WAIT * 3)
        return a

    a = asyncio.run(go())
    assert a.backend.send_text.await_count == 0
