"""A stream can have valid events and still give the planner no text (#832)."""

import asyncio

import httpx
import pytest

from freefall.providers import _http
from freefall.providers.openai_compatible import OpenAICompatibleProvider
from freefall.providers.vercel import VercelProvider
from test_brain import make

ROLE = 'data: {"choices":[{"delta":{"role":"assistant"}}]}\n\n'
BLANK = 'data: {"choices":[{"delta":{"content":" \\t\\n"}}]}\n\n'
COMMAND = 'data: {"choices":[{"delta":{"content":"done \\"ready\\""}}]}\n\n'
USAGE = 'data: {"choices":[],"usage":{"prompt_tokens":7}}\n\n'
EMPTY_AT_LIMIT = 'data: {"choices":[{"delta":{},"finish_reason":"length"}]}\n\n'
END = "data: [DONE]\n\n"


def plan(monkeypatch, body, *, stop=False):
    brain, _, backend, _ = make("", verify_done=False)
    brain.provider = OpenAICompatibleProvider("test", None, "https://example.invalid")
    requests = []

    def reply(request):
        requests.append(request)
        if stop:
            brain.killswitch.trigger("user stop")
        return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            monkeypatch.setattr(_http, "client", lambda base_url: client)
            return await brain.run("read the label")

    result = asyncio.run(run())
    assert len(requests) == 1
    assert not backend.posted
    return result


THINKING = 'data: {"choices":[{"delta":{"reasoning_content":"Let me look"}}]}\n\n'
REASONING = 'data: {"choices":[{"delta":{"reasoning":"Hmm"}}]}\n\n'
THOUGHT_TO_LIMIT = 'data: {"choices":[{"delta":{"reasoning_content":"and"},"finish_reason":"length"}]}\n\n'


@pytest.mark.parametrize(
    ("body", "why"),
    [
        (END, ""),
        (USAGE, ""),
        (ROLE + END, ""),
        (BLANK + BLANK + END, ""),
        (EMPTY_AT_LIMIT, ": the reply hit the token limit before any text"),
        # Local and custom servers stream thinking apart from the reply (upstream pull request 1737).
        (THINKING + END, ": the model only thought and wrote no reply"),
        (REASONING + BLANK + END, ": the model only thought and wrote no reply"),
        (THINKING + THOUGHT_TO_LIMIT, ": the model was still thinking at the token limit"),
    ],
)
def test_empty_plan_stops_without_sending_the_screen_again(monkeypatch, body, why):
    result = plan(monkeypatch, body)
    assert result.status == "error" and result.failed_model == "openai-compatible:test"
    assert result.error == "the planner returned no text" + why
    assert result.commands == 0


def test_text_can_follow_a_role_and_whitespace_and_end_with_usage(monkeypatch):
    result = plan(monkeypatch, ROLE + BLANK + COMMAND + USAGE + END)
    assert result.status == "done" and result.commands == 1 and result.summary == "ready"


@pytest.mark.parametrize("ending", [
    "",
    USAGE,
    'data: {"choices":[{"delta":{},"finish_reason":"content_filter"}]}\n\n' + END,
])
def test_unfinished_action_does_not_run_on_eof_or_filter(monkeypatch, ending):
    brain, _, backend, _ = make("", verify_done=False)
    brain.provider = OpenAICompatibleProvider("test", None, "https://example.invalid")
    replies = iter(['data: {"choices":[{"delta":{"content":"click 10 20"}}]}\n\n' + ending, COMMAND + END])

    async def run():
        transport = httpx.MockTransport(lambda _: httpx.Response(200, text=next(replies)))
        async with httpx.AsyncClient(transport=transport) as client:
            monkeypatch.setattr(_http, "client", lambda base_url: client)
            return await brain.run("operate the test window")

    result = asyncio.run(run())
    assert result.status == "done" and result.commands == 1 and result.summary == "ready"
    assert not backend.posted


@pytest.mark.parametrize("ending", [
    "",
    USAGE,
    'data: {"choices":[{"delta":{},"finish_reason":"content_filter"}]}\n\n' + END,
])
def test_unfinished_action_does_not_run_on_eof_or_filter_through_vercel(monkeypatch, ending):
    brain, _, backend, _ = make("", verify_done=False)
    brain.provider = VercelProvider("test/model", "k", "https://gateway.example.invalid/v1")
    replies = iter(['data: {"choices":[{"delta":{"content":"click 10 20"}}]}\n\n' + ending, COMMAND + END])

    async def run():
        transport = httpx.MockTransport(lambda _: httpx.Response(200, text=next(replies)))
        async with httpx.AsyncClient(transport=transport) as client:
            monkeypatch.setattr(_http, "client", lambda base_url: client)
            return await brain.run("operate the test window")

    result = asyncio.run(run())
    assert result.status == "done" and result.commands == 1 and result.summary == "ready"
    assert not backend.posted


def test_a_command_split_over_chunks_runs_once_through_vercel(monkeypatch):
    brain, _, backend, _ = make("", verify_done=False)
    brain.provider = VercelProvider("test/model", "k", "https://gateway.example.invalid/v1")
    body = (
        'data: {"choices":[{"delta":{"content":"click 10"}}]}\n\n'
        'data: {"choices":[{"delta":{"content":" 20"}}]}\n\n'
        'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\n' + END
    )
    replies = iter([body, COMMAND + END])

    async def run():
        transport = httpx.MockTransport(lambda _: httpx.Response(200, text=next(replies)))
        async with httpx.AsyncClient(transport=transport) as client:
            monkeypatch.setattr(_http, "client", lambda base_url: client)
            return await brain.run("operate the test window")

    result = asyncio.run(run())
    assert result.status == "done" and [e.kind for e in backend.posted].count("mouse_down") == 1


def test_stopping_before_the_first_token_is_not_a_model_failure(monkeypatch):
    result = plan(monkeypatch, END, stop=True)
    assert result.status == "stopped" and result.summary == "user stop"
    assert not result.failed_model
