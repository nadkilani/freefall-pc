"""Tests for HTTP connection pool tuning and system_prompt caching."""

from __future__ import annotations

import asyncio

from freefall.brain.prompt import _system_prompt_cached, system_prompt
from freefall.providers._http import _POOL_LIMITS, _supports_http2, aclose_all, client


def test_system_prompt_is_cached_across_identical_calls():
    _system_prompt_cached.cache_clear()
    p1 = system_prompt("pixels", elements=True, platform="windows")
    p2 = system_prompt("pixels", elements=True, platform="windows")
    assert p1 is p2
    info = _system_prompt_cached.cache_info()
    assert info.hits >= 1


def test_http_pool_limits_and_loopback_http2_guard():
    assert _POOL_LIMITS.max_keepalive_connections == 10
    assert _POOL_LIMITS.max_connections == 20
    assert _POOL_LIMITS.keepalive_expiry == 60.0
    assert _supports_http2("http://127.0.0.1:11434/v1") is False
    assert _supports_http2("http://localhost:1234/v1") is False
    assert _supports_http2("http://example.com/v1") is False

    async def run():
        c1 = client("https://api.example.com/v1")
        c2 = client("https://api.example.com/v1")
        assert c1 is c2
        await aclose_all()

    asyncio.run(run())
