"""Prompt caching (Anthropic ephemeral + OpenAI prompt_cache_key) and Frame.b64 caching."""

from __future__ import annotations

from freefall.providers.anthropic import build_payload as anthropic_payload
from freefall.providers.openai_responses import _prompt_cache_key
from freefall.types import Frame, Message


def test_anthropic_caches_long_system_prompt_only():
    short = anthropic_payload("claude-sonnet-4-6", [Message("system", "short"), Message("user", "hi")], (), 256)
    assert short["system"] == "short"

    long_sys = "System instructions. " * 80
    long_p = anthropic_payload("claude-sonnet-4-6", [Message("system", long_sys), Message("user", "hi")], (), 256)
    assert long_p["system"] == [{"type": "text", "text": long_sys, "cache_control": {"type": "ephemeral"}}]


def test_openai_responses_prompt_cache_key_is_stable_for_long_system_prompts():
    assert _prompt_cache_key([Message("system", "short")]) is None
    long_sys = "System instructions. " * 80
    k1 = _prompt_cache_key([Message("system", long_sys), Message("user", "turn 1")])
    k2 = _prompt_cache_key([Message("system", long_sys), Message("user", "turn 2")])
    assert k1 is not None and k1 == k2 and k1.startswith("ff-")


def test_frame_b64_caches_per_jpeg_bytes():
    f = Frame(jpeg=b"abc123", width=10, height=10, t=0.0)
    first = f.b64()
    second = f.b64()
    assert first == second == "YWJjMTIz"
    assert first is second
    # Replacing jpeg invalidates the cache.
    f.jpeg = b"xyz"
    assert f.b64() == "eHl6"
