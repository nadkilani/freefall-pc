import asyncio

from freefall.act.executor import Executor
from freefall.act.quartz import DryRunBackend
from freefall.brain import Brain, BrainConfig
from freefall.capture.ring import FrameRing
from freefall.clock import SessionClock
from freefall.decide.fake import FakeDecider
from freefall.providers.base import StreamTiming
from freefall.providers.fake import FakeProvider
from freefall.safety.gate import SafetyGate
from freefall.safety.killswitch import KillSwitch
from freefall.types import DisplayGeometry, Frame

DISPLAY = DisplayGeometry(1, 0, 0, 1512, 982, 2.0)


class _ScriptedTurnsProvider:
    supports_images = True
    supports_audio_in = False
    name = "scripted"

    def __init__(self, turns: list[tuple[list[str], bool, int | None]]) -> None:
        self.turns = list(turns)
        self.calls = 0
        self.timing = StreamTiming()

    async def stream(self, messages, *, images=(), tools=(), max_tokens=600):
        chunks, truncated, output_tokens = self.turns[self.calls]
        self.calls += 1
        self.timing = StreamTiming(output_tokens=output_tokens, truncated=truncated)
        for chunk in chunks:
            self.timing.mark_token()
            yield chunk
        self.timing.mark_done()


def _make_brain(provider, **cfg):
    clock = SessionClock()
    ring = FrameRing()
    ring.push(Frame(b"\xff\xd8jpeg", 1280, 831, clock.now(), display=DISPLAY))
    backend = DryRunBackend()
    ks = KillSwitch()
    decider = FakeDecider({"risk": 0, "step_done": 0.9})
    logs: list[tuple[str, dict]] = []
    brain = Brain(
        provider=provider,
        decider=decider,
        ring=ring,
        executor=Executor(backend, clock, ks),
        gate=SafetyGate(decider),
        clock=clock,
        killswitch=ks,
        config=BrainConfig(**{"max_turns": 3, "verify_done": False, **cfg}),
        printer=lambda msg: None,
    )
    orig_log = brain._log

    def _capture_log(event, **fields):
        logs.append((event, fields))
        orig_log(event, **fields)

    brain._log = _capture_log
    return brain, backend, logs


def test_rejected_line_stops_remaining_actions_in_same_reply():
    provider = FakeProvider(
        script=[
            "click 10 20\nclick 99999 99999\nclick 30 40\n",
            'done "ok"\n',
        ],
        chunk=200,
        delay_s=0.0,
    )
    brain, backend, logs = _make_brain(provider)

    result = asyncio.run(brain.run("test"))

    assert result.status == "done"
    assert [t.command for t in result.timings] == ["click 10 20", 'done "ok"']
    assert [e.kind for e in backend.posted].count("mouse_down") == 1
    assert any(event == "rejected" for event, _ in logs)


def test_rejected_line_stops_subsequent_stream_chunks():
    provider = _ScriptedTurnsProvider(
        [
            (["click 10 20\npress not_a_real_key\n", "click 30 40\n"], False, 20),
            (['done "ok"\n'], False, 5),
        ]
    )
    brain, backend, _ = _make_brain(provider)

    result = asyncio.run(brain.run("test"))

    assert result.status == "done"
    assert [t.command for t in result.timings] == ["click 10 20", 'done "ok"']
    assert [e.kind for e in backend.posted].count("mouse_down") == 1


def test_truncated_reply_drops_half_written_last_line():
    provider = _ScriptedTurnsProvider(
        [
            (["click 10 20\nclick 30 40"], True, 600),
            (['done "ok"\n'], False, 5),
        ]
    )
    brain, backend, logs = _make_brain(provider, max_tokens=600)

    result = asyncio.run(brain.run("test"))

    assert result.status == "done"
    assert [t.command for t in result.timings] == ["click 10 20", 'done "ok"']
    assert [e.kind for e in backend.posted].count("mouse_down") == 1
    # The merged brain logs the cut as `reply_cut_off` with the unfinished line.
    assert ("reply_cut_off", {"turn": 1, "unfinished": "click 30 40"}) in logs


def test_output_tokens_at_max_tokens_also_drops_partial_last_line():
    provider = _ScriptedTurnsProvider(
        [
            (["click 10 20\nclick 30 40"], False, 600),
            (['done "ok"\n'], False, 5),
        ]
    )
    brain, backend, logs = _make_brain(provider, max_tokens=600)

    result = asyncio.run(brain.run("test"))

    assert result.status == "done"
    assert [t.command for t in result.timings] == ["click 10 20", 'done "ok"']
    assert [e.kind for e in backend.posted].count("mouse_down") == 1
    # The merged brain logs the cut as `reply_cut_off` with the unfinished line.
    assert ("reply_cut_off", {"turn": 1, "unfinished": "click 30 40"}) in logs


def test_non_truncated_final_line_without_newline_still_runs():
    provider = _ScriptedTurnsProvider(
        [
            (["click 10 20\nclick 30 40"], False, 12),
            (['done "ok"\n'], False, 5),
        ]
    )
    brain, backend, logs = _make_brain(provider, max_tokens=600)

    result = asyncio.run(brain.run("test"))

    assert result.status == "done"
    assert [t.command for t in result.timings] == ["click 10 20", "click 30 40", 'done "ok"']
    assert [e.kind for e in backend.posted].count("mouse_down") == 2
    assert not any(event == "reply_cut_off" for event, _ in logs)
