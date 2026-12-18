"""A Live model that calls the same act again right after it succeeded (seen with
real Live models: click @"Send", the result, then click @"Send button" half a
second later) does not run it twice. The same act runs again once the model has
been sent a new frame or the user has said or typed something since.

One rule: the same act within REPEAT_WINDOW_S (8 s; 2 s for scrolling and arrow keys) of its success, with no new
user input since, is skipped. After the window it runs, also when no new frame
went out (the person waits for the model to press Next again)."""

import asyncio
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

from freefall.capture.ring import FrameRing
from freefall.clock import SessionClock
from freefall.live.agent import ACT_DONE, ACT_REPEATED, LiveAgent, act_key, live_prompt
from freefall.live.base import LiveEvent
from freefall.live.fake import FakeLiveBackend
from freefall.types import Frame


def agent():
    act = AsyncMock(side_effect=lambda lines: [f"{lines[0]} (ok)"])

    @contextmanager
    def live_turn():
        yield True

    ring = FrameRing()
    clock = SessionClock()
    ring.push(Frame(b"jpeg", 100, 100, clock.now()))
    session = SimpleNamespace(ring=ring, clock=clock, live_act=act, live_turn=live_turn, emit=AsyncMock())
    a = LiveAgent(session, FakeLiveBackend(), None, None)
    a._resolve_line = AsyncMock(side_effect=lambda line: (line, None))
    return a, act


def test_a_successful_act_says_it_is_done_and_must_not_be_repeated():
    a, _ = agent()
    result = asyncio.run(a.tool_act(['click @"Send"']))
    assert result["ok"] is True and result["note"] == ACT_DONE
    assert "Do not run them again" in ACT_DONE


def test_the_same_act_right_after_it_succeeded_is_not_run_and_a_frame_is_sent():
    a, act = agent()

    async def run():
        first = await a.tool_act(['click @"Send"'])
        second = await a.tool_act(['click @"Send button"'])
        return first, second

    first, second = asyncio.run(run())
    assert first["ok"] is True
    assert second == {"ok": True, "done": [], "repeated": True, "note": ACT_REPEATED}
    assert act.await_count == 1, "Send was clicked once"
    assert a.backend.frames_sent == 1, "the model gets the screen as it is now"
    assert a.repeats_skipped == 1


def test_a_repeat_after_new_user_input_runs():
    a, act = agent()

    async def run():
        await a.tool_act(['click @"Send"'])
        await a._on_event(LiveEvent("transcript_in", text="click it again", final=True))
        return await a.tool_act(['click @"Send"'])

    assert asyncio.run(run())["note"] == ACT_DONE
    assert act.await_count == 2


def test_a_repeat_after_the_user_starts_talking_runs():
    a, act = agent()

    async def run():
        await a.tool_act(['click @"Send"'])
        await a._on_event(LiveEvent("activity", active=True))
        return await a.tool_act(['click @"Send"'])

    assert asyncio.run(run())["note"] == ACT_DONE
    assert act.await_count == 2


def test_a_repeat_after_a_new_frame_and_the_window_runs():
    a, act = agent()

    async def run():
        await a.tool_act(['click @"Send"'])
        a.frames_out += 1  # what _frames does when a changed frame goes out
        key, frames, inputs, t = a._last_act
        a._last_act = (key, frames, inputs, t - a.REPEAT_WINDOW_S - 0.1)  # its success was a while ago
        return await a.tool_act(['click @"Send"'])

    assert asyncio.run(run())["note"] == ACT_DONE
    assert act.await_count == 2


def test_a_repeat_after_the_window_runs_even_with_no_new_frame():
    a, act = agent()

    async def run():
        await a.tool_act(['click @"Next"'])
        key, frames, inputs, t = a._last_act
        a._last_act = (key, frames, inputs, t - a.REPEAT_WINDOW_S - 0.1)
        assert a.frames_out == frames  # nothing went out since
        return await a.tool_act(['click @"Next"'])

    assert asyncio.run(run())["note"] == ACT_DONE
    assert act.await_count == 2


def test_a_repeat_inside_the_window_is_skipped_even_after_a_new_frame():
    # Measured: the same act again 0.35 to 1.0 s after "done", by when a new
    # frame has often gone out.
    a, act = agent()

    async def run():
        await a.tool_act(['click @"Send"'])
        a.frames_out += 1
        return await a.tool_act(['click @"Send"'])

    assert asyncio.run(run())["repeated"] is True
    assert act.await_count == 1
    assert LiveAgent.REPEAT_WINDOW_S == 8.0 and LiveAgent.NAV_REPEAT_WINDOW_S == 2.0


def test_a_repeat_after_new_user_input_inside_the_window_runs():
    a, act = agent()

    async def run():
        await a.tool_act(['click @"Send"'])
        a.frames_out += 1
        await a._on_event(LiveEvent("transcript_in", text="again", final=True))
        return await a.tool_act(['click @"Send"'])

    assert asyncio.run(run())["note"] == ACT_DONE
    assert act.await_count == 2


def test_late_pieces_of_the_same_utterance_are_not_new_input():
    # Transcription of the words that caused the act can arrive after it.
    a, act = agent()

    async def run():
        await a._on_event(LiveEvent("transcript_in", text="click", final=False))
        await a.tool_act(['click @"Send"'])
        await a._on_event(LiveEvent("transcript_in", text=" send", final=False))
        return await a.tool_act(['click @"Send"'])

    assert asyncio.run(run())["repeated"] is True
    assert act.await_count == 1


def test_a_batch_with_the_same_line_twice_runs_both():
    a, act = agent()
    result = asyncio.run(a.tool_act(['click @"Next"', 'click @"Next"']))
    assert result["ok"] is True and len(result["done"]) == 2
    assert act.await_count == 2


def test_a_different_line_runs():
    a, act = agent()

    async def run():
        await a.tool_act(['click @"Send"'])
        return await a.tool_act(['click @"Reply"'])

    assert asyncio.run(run())["note"] == ACT_DONE
    assert act.await_count == 2


def test_a_repeat_of_a_failed_act_runs():
    a, act = agent()
    act.side_effect = [["click 1 2 (error: the app did not answer)"], ["click 1 2 (ok)"]]

    async def run():
        first = await a.tool_act(['click @"Send"'])
        second = await a.tool_act(['click @"Send"'])
        return first, second

    first, second = asyncio.run(run())
    assert act.await_count == 2 and second["ok"] is True, (first, second)


def test_the_comparison_ignores_case_quotes_and_a_trailing_target_word():
    assert act_key(['click @"Send"']) == act_key(["Click  @'send button'"])
    assert act_key(['type "hello button"']) != act_key(['type "hello"'])
    assert act_key(['click @"Send"']) != act_key(['click @"Send"', "press enter"])


def test_the_prompt_uses_windows_keys_for_a_windows_client():
    win, mac = live_prompt("windows"), live_prompt("macos")
    assert "press win" in win and "ctrl+n" in win and "alt+tab" in win and "alt+f4" in win
    assert "taskbar" in win and "File Explorer" in win
    assert "press cmd" not in win and "cmd+" not in win
    assert "Mac" in mac and "press cmd+a" in mac and "Windows" not in mac


def test_the_live_session_gets_the_clients_platform():
    a, _ = agent()
    a.s.platform = "windows"

    async def run():
        await a.start()
        await a.close()

    asyncio.run(run())
    assert "press win" in a.backend.system


def test_a_chain_of_repeats_never_gets_through_because_each_skip_restarts_the_window():
    """Seen against the real service: the model retried every few seconds
    after saying the button was not changing, and one retry landed just past
    the window. A skipped repeat now counts as the start of a new window."""
    a, act = agent()

    async def run():
        await a.tool_act(['click @"Send"'])
        results = []
        for _ in range(4):
            key, frames, inputs, t = a._last_act
            a._last_act = (key, frames, inputs, t - (a.REPEAT_WINDOW_S - 1.0))  # 7 s later, each time
            results.append(await a.tool_act(['click @"Send"']))
        return results

    assert all(r.get("repeated") is True for r in asyncio.run(run()))
    assert act.await_count == 1 and a.repeats_skipped == 4


def test_scrolling_again_keeps_the_short_window_and_is_not_held_back_by_skips():
    a, act = agent()

    async def run():
        await a.tool_act(["scroll 400 300 0 5"])
        first = await a.tool_act(["scroll 400 300 0 5"])  # at once: skipped
        key, frames, inputs, t = a._last_act
        a._last_act = (key, frames, inputs, t - a.NAV_REPEAT_WINDOW_S - 0.1)
        return first, await a.tool_act(["scroll 400 300 0 5"])

    first, second = asyncio.run(run())
    assert first.get("repeated") is True and second["note"] == ACT_DONE
    assert act.await_count == 2


def test_the_model_is_told_a_spoken_request_is_new_even_in_the_same_words():
    from freefall.live.agent import ACT_REPEATED

    assert "that is a new request" in ACT_DONE and "even if the screen looks the same" in ACT_DONE
    assert "separate lines of one act" in ACT_REPEATED


def test_the_same_line_sent_once_and_twice_in_turn_is_still_a_repeat():
    # Seen once against the real service: after "do that again two more
    # times" the model sent ['click #12', 'click #12'] and ['click #12'] in
    # turn, and each form ran because only the last batch was compared.
    a, act = agent()

    async def run():
        first = await a.tool_act(['click @"Plus"', 'click @"Plus"'])
        ran = act.await_count
        again = await a.tool_act(['click @"Plus"'])
        twice = await a.tool_act(['click @"Plus"', 'click @"Plus"'])
        return first, ran, again, twice

    first, ran, again, twice = asyncio.run(run())
    assert first["note"] == ACT_DONE
    assert act.await_count == ran, "neither form ran again"
    assert again.get("note") != ACT_DONE and twice.get("note") != ACT_DONE


def test_a_different_act_between_two_equal_ones_is_not_a_repeat():
    a, act = agent()

    async def run():
        await a.tool_act(['click @"File"'])
        await a.tool_act(['click @"Save"'])
        return await a.tool_act(['click @"File"'])

    assert asyncio.run(run())["note"] == ACT_DONE
    assert act.await_count == 3


def test_lines_of_the_act_that_just_ran_sent_again_alone_are_a_repeat():
    # gemini-live-1, dictation at 400 ms of end-of-speech silence: after
    # ['click #1', 'type "Dear team..."'] it sent ['type "Dear team..."']
    # 0.8 s later and the message was typed twice.
    a, act = agent()
    text = 'type "Dear team, the meeting moves to Friday."'

    async def run():
        first = await a.tool_act(['click @"Message"', text])
        ran = act.await_count
        again = await a.tool_act([text])
        return first, ran, again

    first, ran, again = asyncio.run(run())
    assert first["note"] == ACT_DONE and ran == 2
    assert again.get("repeated") is True and act.await_count == ran, "typed once"


def test_a_part_of_the_last_act_runs_after_new_input_or_when_it_failed():
    a, act = agent()
    text = 'type "hello"'

    async def after_input():
        await a.tool_act(['click @"Name"', text])
        a.user_inputs += 1  # the user asked again
        return await a.tool_act([text])

    assert asyncio.run(after_input())["note"] == ACT_DONE and act.await_count == 3
    a, act = agent()
    act.side_effect = [["click 1 2 (ok)"], ["type hello (error: the app did not answer)"], ["type hello (ok)"]]

    async def after_failure():
        await a.tool_act(['click @"Name"', text])
        return await a.tool_act([text])

    assert asyncio.run(after_failure())["ok"] is True and act.await_count == 3


def test_more_than_the_last_act_is_a_new_act():
    a, act = agent()

    async def run():
        await a.tool_act(['type "hello"'])
        return await a.tool_act(['click @"Name"', 'type "hello"'])

    assert asyncio.run(run())["note"] == ACT_DONE and act.await_count == 3


def test_a_wait_of_a_set_time_between_two_equal_clicks_does_not_hide_the_repeat():
    # gemini-live-1 at 400 ms: click #18, wait 1, click #18, and Windows
    # Update was clicked twice.
    a, act = agent()

    async def run():
        await a.tool_act(['click @"Windows Update"'])
        waited = await a.tool_act(["wait 1"])
        again = await a.tool_act(['click @"Windows Update"'])
        with_wait = await a.tool_act(["wait 500", 'click @"Windows Update"'])
        return waited, again, with_wait

    waited, again, with_wait = asyncio.run(run())
    assert waited["note"] == ACT_DONE, "the wait itself runs"
    assert again.get("repeated") is True and with_wait.get("repeated") is True
    assert act.await_count == 2, "one click and the wait"


def test_a_form_sent_in_two_parts_and_then_whole_is_not_typed_twice():
    # gemini-live-1 at 700 ms: six lines, then the last three, then all nine,
    # and the name and email were typed twice.
    a, act = agent()
    first = ['click @"Name"', 'type "Dana Lee"', 'click @"Email"', 'type "dana@example.com"']
    second = ['click @"Newsletter"', 'click @"Save"']

    async def run():
        await a.tool_act(first)
        await a.tool_act(second)
        return await a.tool_act(first + second)

    assert asyncio.run(run()).get("repeated") is True
    assert act.await_count == 6


def test_a_key_pressed_again_between_other_steps_is_a_step_not_a_repeat():
    a, act = agent()

    async def run():
        await a.tool_act(["press tab"])
        await a.tool_act(['type "Dana Lee"'])
        third = await a.tool_act(["press tab"])
        await a.tool_act(['click @"Name"', 'type "x"', "press tab"])
        fifth = await a.tool_act(["press tab"])
        return third, fifth

    third, fifth = asyncio.run(run())
    assert third["note"] == ACT_DONE and fifth["note"] == ACT_DONE
    assert act.await_count == 7


def test_the_same_text_typed_into_the_next_field_is_a_step_not_a_repeat():
    # Two fields that both take 5, filled one step at a time: the focus moved
    # in between, so the second "5" goes somewhere new.
    for move in (["press tab"], ['click @"Price"']):
        a, act = agent()

        async def run(a=a, move=move):
            await a.tool_act(['type "5"'])
            await a.tool_act(move)
            return await a.tool_act(['type "5"'])

        assert asyncio.run(run())["note"] == ACT_DONE and act.await_count == 3, move


def places(a, act):
    """Targets resolve to fixed places, as the screen list does."""
    where = {
        'click @"Update button"': "click 266 56",
        'click @"Update row"': "click 266 126",
        "click #21": "click 950 147",
    }
    a._resolve_line = AsyncMock(side_effect=lambda line, **_: (where.get(line, line), None))


def test_a_place_already_clicked_since_the_user_spoke_is_not_clicked_again():
    # gemini-live-1 at 400 ms: click #8, click #18, click #8 (Windows Update
    # twice), and click #21, press pagedown, click #21 (a link twice).
    a, act = agent()
    places(a, act)

    async def run():
        await a.tool_act(['click @"Update button"'])
        await a.tool_act(['click @"Update row"'])
        third = await a.tool_act(['click @"Update button"'])
        await a.tool_act(["click #21"])
        await a.tool_act(["press pagedown"])
        sixth = await a.tool_act(["click #21"])
        return third, sixth

    third, sixth = asyncio.run(run())
    assert third.get("repeated") is True and sixth.get("repeated") is True
    assert act.await_count == 4, "each place clicked once, and the page key"


def test_the_same_place_is_clicked_again_after_new_input_or_an_undo():
    a, act = agent()
    places(a, act)

    async def run():
        await a.tool_act(['click @"Update button"'])
        await a.tool_act(['click @"Update row"'])
        a.user_inputs += 1  # the user asked again
        return await a.tool_act(['click @"Update button"'])

    assert asyncio.run(run())["note"] == ACT_DONE and act.await_count == 3


FORM = ['click @"Name"', 'type "Dana Lee"', 'click @"Country"']
REST = ['click @"France"', 'click @"Save"']


def test_a_batch_that_ran_earlier_in_the_turn_is_not_run_again_after_another_act():
    # Seen on the real service, 1 of 20 tries at a five-step form: the model
    # sent the form, the rest, then both again, and the name was typed twice.
    a, act = agent()

    async def run():
        return [await a.tool_act(lines) for lines in (FORM, REST, FORM, REST)]

    out = asyncio.run(run())
    assert [r.get("repeated", False) for r in out] == [False, False, True, True]
    assert act.await_count == len(FORM) + len(REST)
    assert a.repeats_skipped == 2


def test_a_batch_from_earlier_runs_again_once_the_person_has_spoken():
    a, act = agent()

    async def run():
        await a.tool_act(FORM)
        await a.tool_act(REST)
        await a._on_event(LiveEvent("transcript_in", text="do the form again", final=True))
        return await a.tool_act(FORM)

    assert asyncio.run(run())["note"] == ACT_DONE
    assert act.await_count == 2 * len(FORM) + len(REST)


def test_a_batch_from_earlier_runs_again_after_the_window():
    a, act = agent()

    async def run():
        await a.tool_act(FORM)
        await a.tool_act(REST)
        a._turn_acts = {k: t - a.REPEAT_WINDOW_S - 1 for k, t in a._turn_acts.items()}
        return await a.tool_act(FORM)

    assert asyncio.run(run())["note"] == ACT_DONE


def test_same_named_target_matches_prefix_and_exact_names():
    from freefall.live.agent import same_named_target

    assert same_named_target("Windows Update Last checked: 3 days ago", "Windows Update")
    assert same_named_target("Windows Update", "Windows Update Last checked: 3 days ago")
    assert same_named_target("System", "System")
    assert not same_named_target("Save", "Save As")
    assert not same_named_target("Export as PDF", "Export as CSV")
    assert not same_named_target("", "System")


def test_second_click_on_same_named_control_before_screen_changes_is_skipped():
    # Settings lists both `button "Windows Update Last checked: 3 days ago"`
    # and `row "Windows Update"`. Clicking both back-to-back in the same turn
    # before the screen list updates is a repeat (Task 12 on e872aaa: 2/10).
    from tests.test_live_screen_list import agent as list_agent, el, number

    elems = [
        el("button", "Windows Update Last checked: 3 days ago", 200, 44, 132, 24),
        el("row", "Windows Update", 200, 114, 132, 24),
        el("button", "Save", 200, 200, 80, 24),
        el("button", "Save As", 300, 200, 80, 24),
    ]
    a, _, act = list_agent(elems)

    async def run():
        await a.refresh_list()
        n1 = number(a, "Windows Update Last checked: 3 days ago")
        n2 = number(a, "Windows Update")
        first = await a.tool_act([f"click #{n1}"])
        second = await a.tool_act([f"click #{n2}"])
        # After the user speaks ("No, the other one"), clicking the second runs.
        await a._on_event(LiveEvent("transcript_in", text="No, the other one.", final=True))
        after_speech = await a.tool_act([f"click #{n2}"])
        return first, second, after_speech

    first, second, after_speech = asyncio.run(run())
    assert first["note"] == ACT_DONE
    assert second.get("repeated") is True
    assert after_speech["note"] == ACT_DONE
    assert act.await_count == 2 and a.repeats_skipped == 1


def test_second_click_on_same_named_control_runs_after_screen_list_changes():
    from tests.test_live_screen_list import agent as list_agent, el, number

    elems = [
        el("button", "Windows Update Last checked: 3 days ago", 200, 44, 132, 24),
        el("row", "Windows Update", 200, 114, 132, 24),
    ]
    a, _, act = list_agent(elems)

    async def run():
        await a.refresh_list()
        n1 = number(a, "Windows Update Last checked: 3 days ago")
        n2 = number(a, "Windows Update")
        first = await a.tool_act([f"click #{n1}"])
        # A new screen list arrives (screen updated after the first click).
        elems.append(el("text", "Checking for updates", 200, 180, 160, 24))
        await a.refresh_list(force=True)
        second = await a.tool_act([f"click #{n2}"])
        return first, second

    first, second = asyncio.run(run())
    assert first["note"] == ACT_DONE and second["note"] == ACT_DONE
    assert act.await_count == 2 and a.repeats_skipped == 0


def test_single_word_prefix_like_save_and_save_as_is_not_skipped():
    from tests.test_live_screen_list import agent as list_agent, el, number

    elems = [
        el("button", "Save", 200, 200, 80, 24),
        el("button", "Save As", 300, 200, 80, 24),
    ]
    a, _, act = list_agent(elems)

    async def run():
        await a.refresh_list()
        n1 = number(a, "Save")
        n2 = number(a, "Save As")
        return await a.tool_act([f"click #{n1}"]), await a.tool_act([f"click #{n2}"])

    first, second = asyncio.run(run())
    assert first["note"] == ACT_DONE and second["note"] == ACT_DONE
    assert act.await_count == 2

