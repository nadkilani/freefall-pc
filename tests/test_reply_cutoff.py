"""A reply that stops at the model's token limit raises ReplyCutOff after its text.

Every provider yields all the text it received, then raises ReplyCutOff so the
brain does not run the unfinished last line. The streams below have the shape
each service sends; no model service is contacted.
"""

import asyncio
import json

import httpx
import pytest

from freefall.providers import _http, openai_responses
from freefall.providers.anthropic import AnthropicProvider
from freefall.providers.base import Message, ProviderError
from freefall.providers.cutoff import ReplyCutOff
from freefall.providers.gemini import GeminiProvider
from freefall.providers.gemini_computer_use import GeminiComputerUseProvider
from freefall.providers.openai_compatible import OpenAICompatibleProvider
from freefall.providers.openai_responses import OpenAIResponses
from freefall.providers.openrouter import OpenRouterProvider
from freefall.providers.vercel import VercelProvider

ASK = [Message("user", "click the send button")]


class Bytes(httpx.AsyncByteStream):
    """The body one byte at a time, so events split inside UTF-8 and CRLF."""

    def __init__(self, body: bytes):
        self.body = body

    async def __aiter__(self):
        for i in range(len(self.body)):
            yield self.body[i : i + 1]


def sse(events, *, done=False) -> bytes:
    body = "".join(f"data: {json.dumps(e, ensure_ascii=False)}\r\n\r\n" for e in events)
    return (body + ("data: [DONE]\r\n\r\n" if done else "")).encode()


def run(monkeypatch, provider, body: bytes, **kw):
    """(texts yielded, exception raised at the end or None)."""
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(200, stream=Bytes(body), headers={"content-type": "text/event-stream"})

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            monkeypatch.setattr(_http, "client", lambda base_url: client)
            monkeypatch.setattr(openai_responses, "client", lambda base_url: client)
            got = []
            try:
                async for text in provider.stream(ASK, max_tokens=32, **kw):
                    got.append(str(text))
            except Exception as exc:  # noqa: BLE001 - the test inspects it
                return got, exc
            return got, None

    got, exc = asyncio.run(go())
    assert len(requests) == 1  # a cut-off reply is never asked for again
    return got, exc


# ------------------------------------------------------------------ Anthropic


def anthropic(stop_reason):
    return sse(
        [
            {"type": "message_start", "message": {"usage": {"input_tokens": 12}}},
            {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
            {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "press tab\nclick 40"}},
            {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "5 3"}},
            {"type": "content_block_stop", "index": 0},
            {
                "type": "message_delta",
                "delta": {"stop_reason": stop_reason, "stop_sequence": None},
                "usage": {"output_tokens": 32},
            },
            {"type": "message_stop"},
        ]
    )


def test_anthropic_max_tokens_yields_the_text_then_cuts_off(monkeypatch):
    provider = AnthropicProvider("claude-test", "k", "https://api.example.invalid/v1")
    got, exc = run(monkeypatch, provider, anthropic("max_tokens"))
    assert "".join(got) == "press tab\nclick 405 3"
    assert isinstance(exc, ReplyCutOff) and "max_tokens" in str(exc)
    assert not isinstance(exc, ProviderError)
    assert provider.timing.output_tokens == 32


def test_anthropic_end_turn_is_a_whole_reply(monkeypatch):
    provider = AnthropicProvider("claude-test", "k", "https://api.example.invalid/v1")
    got, exc = run(monkeypatch, provider, anthropic("end_turn"))
    assert "".join(got) == "press tab\nclick 405 3" and exc is None


# --------------------------------------------------------------------- Gemini


def gemini(finish, with_text=True):
    last = {"finishReason": finish, "index": 0}
    if with_text:
        last["content"] = {"role": "model", "parts": [{"text": "lick 40"}]}
    usage = {"promptTokenCount": 12, "candidatesTokenCount": 32}
    return sse(
        [
            {"candidates": [{"content": {"role": "model", "parts": [{"text": "café\nc"}]}, "index": 0}]},
            {"candidates": [last], "usageMetadata": usage},
        ]
    )


@pytest.mark.parametrize("with_text", [True, False], ids=["with-last-part", "marker-only"])
def test_gemini_max_tokens_yields_the_text_then_cuts_off(monkeypatch, with_text):
    provider = GeminiProvider("gemini-3.1-flash-lite", "k", "https://api.example.invalid/v1beta")
    got, exc = run(monkeypatch, provider, gemini("MAX_TOKENS", with_text))
    assert "".join(got) == ("café\nclick 40" if with_text else "café\nc")
    assert isinstance(exc, ReplyCutOff) and "MAX_TOKENS" in str(exc)
    assert (provider.timing.input_tokens, provider.timing.output_tokens) == (12, 32)


def test_gemini_stop_is_a_whole_reply(monkeypatch):
    provider = GeminiProvider("gemini-3.1-flash-lite", "k", "https://api.example.invalid/v1beta")
    got, exc = run(monkeypatch, provider, gemini("STOP"))
    assert "".join(got) == "café\nclick 40" and exc is None


def test_gemini_computer_use_max_tokens_cuts_off_after_its_lines(monkeypatch):
    provider = GeminiComputerUseProvider(api_key="k", base_url="https://api.example.invalid/v1beta")
    body = sse(
        [
            {"candidates": [{"content": {"parts": [{"functionCall": {"name": "wait_5_seconds", "args": {}}}]}}]},
            {"candidates": [{"content": {"parts": [{"text": "Now I will"}]}, "finishReason": "MAX_TOKENS"}]},
        ]
    )
    got, exc = run(monkeypatch, provider, body)
    assert got and got[0].startswith("wait")
    assert isinstance(exc, ReplyCutOff)
    got, exc = run(monkeypatch, provider, body.replace(b"MAX_TOKENS", b"STOP"))
    assert exc is None


# ------------------------------------------------ OpenAI-compatible and Vercel


def chat(finish_reason):
    return sse(
        [
            {
                "choices": [
                    {"index": 0, "delta": {"role": "assistant", "content": "press tab\n"}, "finish_reason": None}
                ]
            },
            {"choices": [{"index": 0, "delta": {"content": "click 640 3"}, "finish_reason": None}]},
            {"choices": [{"index": 0, "delta": {}, "finish_reason": finish_reason}]},
            {"choices": [], "usage": {"prompt_tokens": 12, "completion_tokens": 32}},
        ],
        done=True,
    )


COMPATIBLE = {
    "openrouter": lambda: OpenRouterProvider(
        "google/gemini-3.1-flash-lite", "k", "https://openrouter.example.invalid/api/v1"
    ),
    "ollama": lambda: OpenAICompatibleProvider("qwen3-vl", None, "http://127.0.0.1:11434/v1", vendor="ollama"),
    "lmstudio": lambda: OpenAICompatibleProvider("qwen3-vl", None, "http://127.0.0.1:1234/v1", vendor="lmstudio"),
}


@pytest.mark.parametrize("vendor", COMPATIBLE)
def test_openai_compatible_length_yields_the_text_then_cuts_off(monkeypatch, vendor):
    provider = COMPATIBLE[vendor]()
    got, exc = run(monkeypatch, provider, chat("length"))
    assert "".join(got) == "press tab\nclick 640 3"
    assert isinstance(exc, ReplyCutOff) and vendor in str(exc)
    assert provider.timing.output_tokens == 32


@pytest.mark.parametrize("vendor", COMPATIBLE)
def test_openai_compatible_stop_is_a_whole_reply(monkeypatch, vendor):
    got, exc = run(monkeypatch, COMPATIBLE[vendor](), chat("stop"))
    assert "".join(got) == "press tab\nclick 640 3" and exc is None


def vercel_calls(finish_reason):
    def call(index, name, arguments):
        tc = {"index": index, "id": f"c{index}", "type": "function", "function": {"name": name, "arguments": arguments}}
        return {"choices": [{"index": 0, "delta": {"tool_calls": [tc]}, "finish_reason": None}]}

    return sse(
        [
            {"choices": [{"index": 0, "delta": {"content": "ok"}, "finish_reason": None}]},
            call(0, "press", '{"key": "tab"}'),
            call(1, "click", '{"x": 640, "y": 3'),  # cut while writing its arguments
            {"choices": [{"index": 0, "delta": {}, "finish_reason": finish_reason}]},
        ],
        done=True,
    )


def test_vercel_length_drops_the_unfinished_tool_call_then_cuts_off(monkeypatch):
    provider = VercelProvider("google/gemini-3.1-flash-lite", "k", "https://gateway.example.invalid/v1")
    got, exc = run(monkeypatch, provider, vercel_calls("length"))
    assert got == ["ok", '\npress "tab"\n']  # not the unfinished click
    assert isinstance(exc, ReplyCutOff)


def test_vercel_text_length_cuts_off(monkeypatch):
    provider = VercelProvider("google/gemini-3.1-flash-lite", "k", "https://gateway.example.invalid/v1")
    got, exc = run(monkeypatch, provider, chat("length"))
    assert "".join(got) == "press tab\nclick 640 3"
    assert isinstance(exc, ReplyCutOff)


# ------------------------------------------------------------ OpenAI Responses


def responses(status, reason=None):
    response = {"id": "resp_1", "status": status, "incomplete_details": {"reason": reason} if reason else None}
    events = [
        {"type": "response.created", "response": {"id": "resp_1", "status": "in_progress"}},
        {
            "type": "response.output_text.delta",
            "item_id": "m1",
            "output_index": 0,
            "content_index": 0,
            "delta": "press tab\n",
        },
        {
            "type": "response.output_text.delta",
            "item_id": "m1",
            "output_index": 0,
            "content_index": 0,
            "delta": "click 640 3",
        },
        {"type": f"response.{status}", "response": response},
    ]
    return sse(events)


def test_openai_responses_max_output_tokens_yields_the_text_then_cuts_off(monkeypatch):
    provider = OpenAIResponses("gpt-test", api_key="k", base_url="https://api.example.invalid/v1")
    got, exc = run(monkeypatch, provider, responses("incomplete", "max_output_tokens"))
    assert "".join(got) == "press tab\nclick 640 3"
    assert isinstance(exc, ReplyCutOff) and "max_output_tokens" in str(exc)


def test_openai_responses_other_incomplete_reasons_stay_errors(monkeypatch):
    provider = OpenAIResponses("gpt-test", api_key="k", base_url="https://api.example.invalid/v1")
    got, exc = run(monkeypatch, provider, responses("incomplete", "content_filter"))
    assert isinstance(exc, ProviderError) and not isinstance(exc, ReplyCutOff)
    assert "content_filter" in str(exc)


def test_openai_responses_completed_is_a_whole_reply(monkeypatch):
    provider = OpenAIResponses("gpt-test", api_key="k", base_url="https://api.example.invalid/v1")
    got, exc = run(monkeypatch, provider, responses("completed"))
    assert "".join(got) == "press tab\nclick 640 3" and exc is None


# ------------------------------------------------------------- an empty reply


def test_a_reply_with_no_text_at_the_limit_is_not_a_cut_off(monkeypatch):
    # Nothing unfinished to hold back: the brain reports "no text" as before.
    provider = OpenAICompatibleProvider("qwen3-vl", None, "http://127.0.0.1:11434/v1", vendor="ollama")
    empty = sse([{"choices": [{"index": 0, "delta": {"content": " \n"}, "finish_reason": "length"}]}], done=True)
    assert run(monkeypatch, provider, empty) == ([" \n"], None)
    provider = AnthropicProvider("claude-test", "k", "https://api.example.invalid/v1")
    body = sse(
        [
            {"type": "message_start", "message": {"usage": {"input_tokens": 12}}},
            {"type": "message_delta", "delta": {"stop_reason": "max_tokens"}, "usage": {"output_tokens": 32}},
            {"type": "message_stop"},
        ]
    )
    assert run(monkeypatch, provider, body) == ([], None)
    provider = GeminiProvider("gemini-3.1-flash-lite", "k", "https://api.example.invalid/v1beta")
    assert run(monkeypatch, provider, sse([{"candidates": [{"finishReason": "MAX_TOKENS"}]}])) == ([], None)
    provider = OpenAIResponses("gpt-test", api_key="k", base_url="https://api.example.invalid/v1")
    body = sse([{"type": "response.incomplete", "response": {"incomplete_details": {"reason": "max_output_tokens"}}}])
    got, exc = run(monkeypatch, provider, body)
    assert isinstance(exc, ProviderError) and not isinstance(exc, ReplyCutOff)
