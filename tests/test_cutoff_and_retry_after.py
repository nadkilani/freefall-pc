"""A reply cut at its token limit never crashes the ping, the structured
decider or the live grounder, and a busy server's Retry-After is honoured
within a bound."""

import asyncio
import json

import httpx
import pytest

from freefall.config import Config
from freefall.decide import base as dq
from freefall.decide.base import MalformedDecision
from freefall.decide.structured import StructuredDecider
from freefall.providers import _http, get_provider
from freefall.providers.base import Message, ProviderError
from freefall.providers.cutoff import ReplyCutOff
from freefall.types import Frame

FRAME = Frame(b"jpg", 400, 200, 0.0)


class CutProvider:
    """Yields `text`, then stops as a provider does at its token limit."""

    name = "cut:test"
    supports_images = True

    def __init__(self, text):
        self.text = text

    async def stream(self, messages, *, images=(), tools=(), max_tokens=800):
        yield self.text
        raise ReplyCutOff("cut off")


def test_a_cut_off_decision_is_malformed_so_the_gate_asks():
    decider = StructuredDecider(CutProvider('{"answers":[{"name":"risk","type":"sc'))
    with pytest.raises(MalformedDecision):
        asyncio.run(decider.decide([dq.risk()], text="press #3"))


def test_the_ping_counts_a_reply_cut_at_its_limit_as_an_answer(monkeypatch):
    from freefall import cli

    monkeypatch.setattr("freefall.providers.get_provider", lambda spec, cfg: CutProvider("ok"))
    ok, detail = asyncio.run(cli._ping("x:y", Config()))
    assert ok, detail
    monkeypatch.setattr("freefall.providers.get_provider", lambda spec, cfg: CutProvider(""))
    ok, detail = asyncio.run(cli._ping("x:y", Config()))
    assert not ok and "ReplyCutOff" not in detail


def test_the_grounder_uses_only_complete_lines_of_a_cut_reply(monkeypatch):
    from freefall.live import resolve

    g = resolve.ProviderGrounder.__new__(resolve.ProviderGrounder)
    g.spec = g.name = "cut:test"
    g.calls = g.input_tokens = g.output_tokens = 0
    g.provider = CutProvider("click 41")  # `click 412 130` cut short: never a click at x=41
    assert asyncio.run(g.locate("Apply", FRAME)) is None
    g.provider = CutProvider("click 120 80\nsay \"also")
    assert asyncio.run(g.locate("Apply", FRAME)) == (120, 80)


# ------------------------------------------------------------- Retry-After
def sse(events):
    body = "".join(f"data: {json.dumps(e)}\n\n" for e in events) + "data: [DONE]\n\n"
    return httpx.Response(200, content=body.encode(), headers={"content-type": "text/event-stream"})


def run_with(monkeypatch, answers):
    answers = iter(answers)
    seen = []

    def handler(request):
        seen.append(request)
        return next(answers)

    c = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(_http, "client", lambda base_url="": c)
    slept = []

    async def fake_sleep(s):
        slept.append(s)

    monkeypatch.setattr(_http.asyncio, "sleep", fake_sleep)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "d")
    p = get_provider("deepseek:deepseek-flash", Config())

    async def go():
        return [x async for x in p.stream([Message("user", "hi")], images=(), max_tokens=20)]

    return go, seen, slept


def test_retry_after_within_the_bound_is_waited_for(monkeypatch):
    go, seen, slept = run_with(
        monkeypatch,
        [httpx.Response(429, text="slow down", headers={"retry-after": "3"}), sse([{"choices": [{"delta": {"content": "ok\n"}}]}])],
    )
    assert asyncio.run(go()) == ["ok\n"]
    assert len(seen) == 2 and slept == [3.0]


def test_a_retry_after_past_the_bound_fails_at_once(monkeypatch):
    go, seen, slept = run_with(monkeypatch, [httpx.Response(429, text="later", headers={"retry-after": "120"})])
    with pytest.raises(ProviderError, match="HTTP 429"):
        asyncio.run(go())
    assert len(seen) == 1 and slept == []


def test_without_retry_after_the_short_delays_apply(monkeypatch):
    go, seen, slept = run_with(
        monkeypatch, [httpx.Response(503, text="busy"), sse([{"choices": [{"delta": {"content": "ok\n"}}]}])]
    )
    assert asyncio.run(go()) == ["ok\n"]
    assert slept == [_http.RETRY_DELAYS_S[0]]


@pytest.mark.parametrize(
    "value, expected",
    [("2", 2.0), ("0.5", 0.5), ("-4", 0.0), ("", None), (None, None), ("soon", None), ("nan", None),
     ("Wed, 21 Oct 2015 07:28:05 GMT", 5.0)],
)
def test_retry_after_values(value, expected):
    from email.utils import parsedate_to_datetime

    now = parsedate_to_datetime("Wed, 21 Oct 2015 07:28:00 GMT").timestamp()
    assert _http.retry_after_s(value, now=now) == expected
