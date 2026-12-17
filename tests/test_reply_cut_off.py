"""A reply cut off at the model's output limit never runs its unfinished last line.

The provider yields all the text it received, then raises ReplyCutOff
(providers/cutoff.py). The last line is usually half written: `click 640 3`
for `click 640 300`, `type hello wor`, `done "partial`. The lines that
finished still ran; the tail never runs, the rest of that reply is void (the
turn is not an answer, a question or done), and the model is told on its next
turn. Offline: scripted replies, fake and local deciders, dry-run backend.
"""

import asyncio

import pytest

from freefall.decide.fake import FakeDecider
from freefall.decide.local import LocalDecider
from freefall.providers.cutoff import ReplyCutOff
from freefall.providers.fake import FakeProvider
from test_brain import make


class CutOff(FakeProvider):
    """The fake provider, with the replies whose index is in `cut` (0-based)
    ending at the output limit: all their text, then ReplyCutOff."""

    def __init__(self, *args, cut=(0,), **kwargs):
        super().__init__(*args, **kwargs)
        self.cut = set(cut)

    async def stream(self, *args, **kwargs):
        async for chunk in super().stream(*args, **kwargs):
            yield chunk
        if len(self.calls) - 1 in self.cut:
            raise ReplyCutOff()


def _run(scripts, decider=None, cut=(0,), chunk=5, task="t", **cfg):
    brain, _, backend, decider = make(scripts, decider=decider, **cfg)
    brain.provider = provider = CutOff(script=scripts, chunk=chunk, cut=cut)
    logs = []
    log = brain._log
    brain._log = lambda kind, **fields: (logs.append((kind, fields)), log(kind, **fields))
    result = asyncio.run(brain.run(task))
    return brain, result, provider, backend, logs


def _feedback(provider, call):
    return provider.calls[call]["messages"][1].content


@pytest.mark.parametrize("chunk", [1, 5, 4096])
@pytest.mark.parametrize("tail", ["click 640 3", "scroll 400 300 0 -5", "type hello wor", 'type "hello wor'])
def test_finished_lines_run_and_the_unfinished_one_does_not(chunk, tail):
    brain, result, provider, backend, logs = _run([f"click 10 10\n{tail}", 'done "ok"\n'], chunk=chunk)
    assert [t.command for t in result.timings] == ["click 10 10", 'done "ok"']
    assert [e.kind for e in backend.posted].count("mouse_down") == 1
    assert not any(e.kind in ("unicode", "scroll") for e in backend.posted)
    assert result.status == "done" and result.turns == 2 and result.error is None
    told = _feedback(provider, 1)
    assert "cut off at the output limit" in told and repr(tail) in told
    assert [f["unfinished"] for kind, f in logs if kind == "reply_cut_off"] == [tail]


@pytest.mark.parametrize("decider", [FakeDecider({"risk": 0, "step_done": 0.9}), LocalDecider()], ids=["fake", "local"])
def test_a_half_written_done_does_not_end_the_task(decider):
    brain, result, provider, backend, _ = _run(['click 10 10\ndone "Sent the mess', 'done "ok"\n'], decider=decider)
    assert result.status == "done" and result.summary == "ok" and result.turns == 2
    assert len(provider.calls) == 2
    assert "cut off at the output limit" in _feedback(provider, 1)


@pytest.mark.parametrize("decider", [FakeDecider({"risk": 0, "step_done": 0.9}), LocalDecider()], ids=["fake", "local"])
def test_a_finished_done_before_the_cut_still_ends_the_task(decider):
    # done ends the reply: what came after it would never have run anyway.
    brain, result, provider, _, _ = _run(['click 10 10\ndone "ok"\nmore text that was cu'], decider=decider)
    assert result.status == "done" and result.summary == "ok" and result.turns == 1
    assert not any("cut off" in f for f in brain.feedback)


def test_a_cut_off_reply_that_only_said_something_is_not_a_question():
    brain, result, provider, _, _ = _run(['say "Looking for the button"\nclick 64', 'done "ok"\n'])
    assert result.status == "done" and result.turns == 2


def test_a_cut_off_reply_with_nothing_finished_posts_nothing_and_is_not_an_error():
    brain, result, provider, backend, _ = _run(["click 640 3", 'done "ok"\n'])
    assert backend.posted == [] and result.status == "done" and result.turns == 2
    told = _feedback(provider, 1)
    assert "cut off at the output limit" in told and "no valid command lines" not in told


def test_a_cut_off_reply_does_not_start_an_early_completion_check():
    # The next turn's early step_done would judge a plan that only partly ran.
    decider = FakeDecider({"risk": 0, "step_done": 0.99})
    brain, result, provider, backend, _ = _run(
        ["click 10 10\nclick 640 3", 'done "ok"\n'], decider=decider, dry_run=False, app_response_timeout_s=0.01
    )
    assert result.summary == "ok" and result.turns == 2
    assert "verified complete by step_done" not in result.summary


def test_a_reply_that_was_not_cut_still_runs_its_last_line_without_a_newline():
    brain, result, provider, backend, logs = _run(["click 10 10\nclick 20 20", 'done "ok"\n'], cut=())
    assert [t.command for t in result.timings][:2] == ["click 10 10", "click 20 20"]
    assert not any(kind == "reply_cut_off" for kind, _ in logs)
