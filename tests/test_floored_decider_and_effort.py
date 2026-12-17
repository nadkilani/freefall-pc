"""floored:<decider> never lets a model make the safety gate ask less than its
offline check, and Config.effort reaches Anthropic only for models documented
to take it."""

import asyncio
import json

import httpx

from freefall.commands import parse_line
from freefall.config import Config
from freefall.decide import base as dq, get_decider
from freefall.decide.base import Answer
from freefall.decide.floored import FlooredDecider
from freefall.providers import _http, get_provider
from freefall.providers.anthropic import effort_for
from freefall.providers.base import Message
from freefall.safety import egress
from freefall.safety.gate import SafetyGate


class Fixed:
    """A model decider with fixed answers."""

    name = "model:test"

    def __init__(self, score=0.0, done=0.9):
        self.score, self.done, self.calls = score, done, []

    async def decide(self, questions, *, text="", images=(), state=None):
        self.calls.append([q.name for q in questions])
        out = []
        for q in questions:
            if q.kind == "score":
                out.append(Answer(q.name, q.kind, score=self.score))
            else:
                out.append(Answer(q.name, q.kind, probability=self.done))
        return out


def risk(decider, line, context=""):
    gate = SafetyGate(decider=decider)
    cmd = parse_line(line)
    score, _ms, backend = asyncio.run(gate.risk(cmd, None, context))
    return score, backend


def test_a_model_that_scores_send_low_cannot_lower_the_offline_check():
    bare, _ = risk(Fixed(score=0.0), 'type "send the payment now"', "Task: pay Bob")
    floored, _ = risk(FlooredDecider(Fixed(score=0.0)), 'type "send the payment now"', "Task: pay Bob")
    offline, _ = risk(get_decider("local"), 'type "send the payment now"', "Task: pay Bob")
    assert bare == 0.0  # the plain model decider is believed
    assert floored == offline and floored > 0.0


def test_a_model_can_still_make_the_gate_ask_more():
    floored, _ = risk(FlooredDecider(Fixed(score=4.0)), "click 10 20", "Task: read the news")
    assert floored == 1.0


def test_other_answers_are_the_models():
    inner = Fixed(done=0.93)
    answers = asyncio.run(FlooredDecider(inner).decide([dq.step_done()], text="x"))
    assert answers[0].probability == 0.93 and inner.calls == [["step_done"]]


def test_floored_specs_resolve_and_stay_local_only_when_the_inner_one_is():
    cfg = Config()
    d = get_decider("floored:local", cfg)
    assert isinstance(d, FlooredDecider) and d.text_only
    assert egress.is_local("decider", "floored:local", cfg)
    assert not egress.is_local("decider", "floored:structured:openai:gpt-x", cfg)
    assert egress.is_local("decider", "floored:structured:ollama:qwen3-vl:8b", cfg)
    for bad in ("floored", "floored:", "floored:floored:local"):
        try:
            get_decider(bad, cfg)
        except ValueError:
            continue
        raise AssertionError(bad)


def test_effort_only_for_documented_models_and_values():
    assert effort_for("claude-sonnet-5-5", "low") == "low"
    assert effort_for("claude-sonnet-4-6", "xhigh") is None  # 4.6 has no xhigh
    assert effort_for("claude-haiku-4-5", "low") is None  # refuses effort
    assert effort_for("claude-future-9", "low") is None  # not checked: nothing sent
    assert effort_for("claude-opus-5-5", "") is None
    assert effort_for("claude-opus-5-5", "turbo") is None


def test_anthropic_payload_carries_effort_only_when_set(monkeypatch):
    bodies = []

    def handler(request):
        bodies.append(json.loads(request.content))
        events = [
            {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "done \"x\"\n"}},
            {"type": "message_stop"},
        ]
        body = "".join(f"data: {json.dumps(e)}\n\n" for e in events)
        return httpx.Response(200, content=body.encode(), headers={"content-type": "text/event-stream"})

    c = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(_http, "client", lambda base_url="": c)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")

    async def run(cfg, model):
        p = get_provider("anthropic:" + model, cfg)
        return [x async for x in p.stream([Message("user", "hi")], max_tokens=50)]

    cfg = Config()
    asyncio.run(run(cfg, "claude-sonnet-5-5"))
    cfg.effort = "low"
    asyncio.run(run(cfg, "claude-sonnet-5-5"))
    asyncio.run(run(cfg, "claude-haiku-4-5"))
    assert "output_config" not in bodies[0]
    assert bodies[1]["output_config"] == {"effort": "low"}
    assert "output_config" not in bodies[2]
    assert all("thinking" not in b for b in bodies)
