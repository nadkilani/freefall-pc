"""A step whose effect is unknown after the person changed a running task
(issue 7, Jump Master): Session.expect_recheck and WireGate. Repeating such a
step exactly asks first, whatever the risk and even with confirmations off;
anything else is checked as before. The list only ever adds questions."""
import asyncio

import pytest

from brain_host import as_brain_host
from freefall.commands import parse_line
from freefall.config import Config
from freefall.decide.fake import FakeDecider
from freefall.safety.gate import Verdict
from freefall.server.dispatch import RECHECK_REASON, RETRY_REASON, WireGate, _activation
from freefall.server.session import RECHECK_KEPT, RECHECK_MAX, Session


@pytest.fixture(autouse=True)
def windows_brain(monkeypatch):
    as_brain_host(monkeypatch, "windows")


def gate_run(recheck, lines, confirmations=True, answer=False, platform="windows", mode="background"):
    async def go():
        s = Session(Config(decider="fake", confirmations=confirmations))
        try:
            s.mode = mode
            s.platform = platform
            s.cmd_id = "c_test"
            s.expect_recheck(recheck)
            g = WireGate(s, FakeDecider({"risk": 0}))
            asked = []

            async def confirm(cmd, verdict):
                asked.append((cmd.raw, verdict.reason))
                return answer

            g.confirm = confirm
            return [await g.check(parse_line(line)) for line in lines], asked, set(s.recheck)
        finally:
            s.tasks.close()

    return asyncio.run(go())


def test_an_exact_repeat_asks_and_other_steps_do_not():
    verdicts, asked, left = gate_run(['click 200 150'], ["click 900 300", "click 200 150"])
    assert verdicts[0].action == "allow"
    assert verdicts[1].action == "deny" and verdicts[1].reason.startswith(RECHECK_REASON)
    assert asked == [("click 200 150", RECHECK_REASON)]
    assert left == {"click 200 150"}  # declined: still asks next time


def test_windows_button_retry_across_input_methods_needs_one_review():
    s = Session(Config(decider="fake", confirmations=False))
    try:
        s.mode, s.platform, s.current, s.target_app = "background", "windows", 42, "Sample"
        g = WireGate(s, FakeDecider({"risk": 0}))
        click = parse_line("click 167 422 left")
        button = parse_line("press #5", elements={5: dict(role="button", x=67, y=391, w=203, h=64)})
        for first, second in ((click, button), (button, click)):
            s.last_activation = (42, "Sample", s.clock.now(), _activation(first))
            v = g.ordered_verdict(second, Verdict("allow", "ordinary button"))
            assert v.action == "confirm" and v.reason == RETRY_REASON
            assert g.ordered_verdict(second, v).reason == RETRY_REASON
            assert g.ordered_verdict(second, Verdict("deny", "blocked")).action == "deny"
        assert g.ordered_verdict(parse_line("click 270 422"), Verdict("allow", "")).action == "allow"
        s.current = 43
        assert g.ordered_verdict(click, Verdict("allow", "")).action == "allow"
        s.current = 42
        s.last_activation = (42, "Sample", s.clock.now()-16, _activation(button))
        assert g.ordered_verdict(click, Verdict("allow", "")).action == "allow"
    finally:
        s.tasks.close()


def test_an_allowed_repeat_runs_once_and_is_not_asked_again():
    verdicts, asked, left = gate_run(["click 200 150"], ["click 200 150"], answer=True)
    assert verdicts[0].action == "allow" and "confirmed by user" in verdicts[0].reason
    assert len(asked) == 1 and left == set()


def test_a_step_that_asks_anyway_also_says_it_may_have_run():
    # Typing with no focused field asks already; the question says both reasons.
    verdicts, asked, left = gate_run(['type "Q3 sales"'], ['type "Q3 sales"'], answer=True)
    assert len(asked) == 1 and asked[0][1].endswith("; " + RECHECK_REASON)
    assert verdicts[0].action == "allow" and left == set()


def test_confirmations_off_still_asks_before_a_repeat():
    verdicts, asked, _ = gate_run(['click 200 150'], ["click 200 150", "click 10 10"], confirmations=False)
    assert verdicts[0].action == "deny" and asked == [("click 200 150", RECHECK_REASON)]
    assert verdicts[1].action == "allow"


def test_the_line_is_compared_as_the_client_gets_it():
    # The client gets `press backspace` for the model's `press Backspace`.
    verdicts, asked, _ = gate_run(["press backspace"], ["press Backspace"])
    assert asked and asked[0][1] == RECHECK_REASON


def test_reading_and_saying_never_ask():
    verdicts, asked, _ = gate_run(['say "Checking the chart"', "wait 200"], ['say "Checking the chart"', "wait 200"])
    assert [v.action for v in verdicts] == ["allow", "allow"] and asked == []


def test_a_deny_is_never_softened():
    s = Session(Config(decider="fake"))
    try:
        s.platform = "windows"
        s.expect_recheck(["click 200 150"])
        g = WireGate(s, FakeDecider({"risk": 0}))
        denied = Verdict("deny", "blocked")
        assert g.ordered_verdict(parse_line("click 200 150"), denied).action == "deny"
    finally:
        s.tasks.close()


@pytest.mark.parametrize("bad", [
    "click 1 2", [1], [""], ["x" * 2001], ["click 1 2"] * (RECHECK_MAX + 1), None,
])
def test_a_malformed_list_is_refused_whole(bad):
    s = Session(Config(decider="fake"))
    try:
        with pytest.raises(ValueError):
            s.expect_recheck(bad)
        assert s.recheck == set()
    finally:
        s.tasks.close()


def test_the_list_never_drops_a_line_to_make_room():
    s = Session(Config(decider="fake"))
    try:
        for n in range(RECHECK_KEPT // RECHECK_MAX):
            s.expect_recheck([f"click {n} {i}" for i in range(RECHECK_MAX)])
        before = set(s.recheck)
        with pytest.raises(ValueError):
            s.expect_recheck(["click 999 999"])
        assert s.recheck == before
    finally:
        s.tasks.close()
