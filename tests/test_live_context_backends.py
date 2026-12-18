"""Each Live backend's `send_context`: text the model reads and does not
answer (no turn starts), or False where the API has no such input. Also the
end-of-speech wait from config, and the open_refused hint."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from freefall.config import Config
from freefall.live.gemini import GeminiLiveBackend
from freefall.live.interactions import GeminiInteractionsBackend
from freefall.live.openai import OpenAIRealtimeBackend
from freefall.live.qwen import QwenOmniBackend
from freefall.providers.gemini_live import GeminiLiveSession
from freefall.server.dispatch import RECOVERY_HINTS


def test_gemini_sends_context_as_a_user_turn_that_is_not_complete():
    b = GeminiLiveBackend("m", api_key="k")
    b.session = GeminiLiveSession(model="m", api_key="k")
    b.session._send_json = AsyncMock()
    assert asyncio.run(b.send_context('[Screen list] What is on screen now:\n#1 button "Send"')) is True
    (payload,), _ = b.session._send_json.await_args
    assert payload == {
        "clientContent": {
            "turns": [{"role": "user", "parts": [{"text": '[Screen list] What is on screen now:\n#1 button "Send"'}]}],
            "turnComplete": False,
        }
    }


def test_openai_sends_context_as_an_item_without_a_response_and_keeps_the_newest_two():
    b = OpenAIRealtimeBackend("m", api_key="k")
    sent = []
    b._ws = SimpleNamespace(send=AsyncMock(side_effect=lambda text: sent.append(json.loads(text))))

    async def run():
        for i in range(3):
            assert await b.send_context(f"list {i}") is True

    asyncio.run(run())
    assert not any(p["type"] == "response.create" for p in sent)
    items = [p["item"] for p in sent if p["type"] == "conversation.item.create"]
    assert [i["content"] for i in items] == [[{"type": "input_text", "text": f"list {n}"}] for n in range(3)]
    assert all(i["role"] == "user" and i["type"] == "message" for i in items)
    deleted = [p["item_id"] for p in sent if p["type"] == "conversation.item.delete"]
    assert deleted == [items[0]["id"]]


def test_backends_without_context_input_say_so():
    duplex = GeminiInteractionsBackend(api_key="k")
    duplex._send = AsyncMock()
    qwen = QwenOmniBackend("m", api_key="k")
    qwen._send = AsyncMock()
    assert asyncio.run(duplex.send_context("x")) is False and not duplex._send.await_count
    assert asyncio.run(qwen.send_context("x")) is False and not qwen._send.await_count


def test_the_end_of_speech_wait_comes_from_config(monkeypatch):
    import freefall.live as live
    from freefall.server.session import Session

    assert Config().live_silence_ms == 400
    monkeypatch.setenv("FREEFALL_LIVE_SILENCE_MS", "180")
    from freefall.config import load_config

    assert load_config(overrides={}).live_silence_ms == 180

    seen = {}
    real = live.make_backend

    def make_backend(spec, cfg, **kw):
        seen.update(kw)
        return real("fake:fixture", cfg, **kw)

    monkeypatch.setattr(live, "make_backend", make_backend)
    s = Session(Config(decider="local", grounder="", live_provider="gemini-live:m", live_silence_ms=180))

    async def run():
        await s.live_start()
        await s.live_stop()

    asyncio.run(run())
    assert seen["silence_ms"] == 180
    assert GeminiLiveBackend("m", api_key="k", silence_ms=180).config.silence_duration_ms == 180


def test_the_open_refused_hint_names_what_does_open():
    hint = RECOVERY_HINTS["open_refused"]
    assert "http or https link" in hint and "mailto:" in hint
    assert "an app by the name Start shows" in hint and "network path" in hint


def test_the_frame_resolution_comes_from_config(monkeypatch):
    """Gemini Live reads frames at the configured mediaResolution, medium by
    default (low blurred small text on a whole desktop)."""
    from freefall.config import ConfigError, load_config
    from freefall.live.gemini import create
    from freefall.providers.gemini_live import build_setup_message

    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-used")
    assert Config().live_media_resolution == "medium"
    assert create("m", Config()).config.media_resolution == "MEDIA_RESOLUTION_MEDIUM"
    for value, sent in (("low", "MEDIA_RESOLUTION_LOW"), ("HIGH", "MEDIA_RESOLUTION_HIGH")):
        monkeypatch.setenv("FREEFALL_LIVE_MEDIA_RESOLUTION", value)
        cfg = load_config(overrides={})
        backend = create("m", cfg)
        assert backend.config.media_resolution == sent
        setup = build_setup_message("m", backend.config)
        assert json.dumps(setup).count(sent) == 1  # sent once, in the session setup
    monkeypatch.setenv("FREEFALL_LIVE_MEDIA_RESOLUTION", "ultra")
    with pytest.raises(ConfigError, match="live_media_resolution"):
        load_config(overrides={})
