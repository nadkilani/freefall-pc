"""OpenRouter: one key, most models. Any model id OpenRouter lists works,
e.g. openrouter:google/gemini-3.1-flash-lite or openrouter:qwen/qwen2.5-vl-72b-instruct.

Reasoning is off by default for latency. Some models cannot turn it off and
answer HTTP 400 "Reasoning is mandatory". Then the request is sent once more
at effort `low`, its text excluded, with `max_tokens` raised by
REASONING_HEADROOM: reasoning tokens count against `max_tokens`, so without
it a 600-token turn can spend everything thinking and return no command. The
provider remembers it for later turns.
"""

from __future__ import annotations

from typing import AsyncIterator, Sequence

from .base import Frame, Message, ProviderError
from .openai_compatible import OpenAICompatibleProvider

NO_REASONING = {"enabled": False}
LOW_REASONING = {"effort": "low", "exclude": True}
REASONING_MANDATORY = "reasoning is mandatory"
# Reasoning tokens a mandatory-reasoning model may spend at effort "low" on
# top of the turn's own max_tokens. Billed only when used.
REASONING_HEADROOM = 2048


def reasoning_mandatory(exc: ProviderError) -> bool:
    """OpenRouter refused `reasoning: {enabled: false}` for this model (an
    HTTP 400 that says so; any other failure is not this)."""
    text = str(exc)
    return text.startswith("HTTP 400 from ") and REASONING_MANDATORY in text.lower()


class OpenRouterProvider(OpenAICompatibleProvider):
    vendor = "openrouter"

    def headers(self) -> dict[str, str]:
        if not self._key:
            raise ProviderError("no OpenRouter API key (set OPENROUTER_API_KEY)")
        h = super().headers()
        h["x-title"] = "Freefall"
        return h

    reasoning_required = False

    def payload(self, messages: list[Message], images: Sequence[Frame], max_tokens: int) -> dict:
        if self.reasoning_required:
            p = super().payload(messages, images, max_tokens + REASONING_HEADROOM)
            p["reasoning"] = dict(LOW_REASONING)
        else:
            p = super().payload(messages, images, max_tokens)
            # Keep latency low: no reasoning tokens unless the model requires them.
            p["reasoning"] = dict(NO_REASONING)
        p["usage"] = {"include": True}
        return p

    async def stream(self, messages: list[Message], **kwargs) -> AsyncIterator[str]:
        """Some models (e.g. gemini-4-neon) refuse reasoning off; remember that and retry once with low effort."""
        yielded = False
        try:
            async for text in super().stream(messages, **kwargs):
                yielded = True
                yield text
        except ProviderError as e:
            if yielded or self.reasoning_required or not reasoning_mandatory(e):
                raise
            self.reasoning_required = True
            async for text in super().stream(messages, **kwargs):
                yield text


async def list_models(base_url: str = "https://openrouter.ai/api/v1") -> list[dict]:
    """Public model list (no key needed)."""
    from ._http import client

    resp = await client(base_url).get(f"{base_url}/models")
    resp.raise_for_status()
    return resp.json().get("data", [])


def create(model: str, config) -> OpenRouterProvider:
    return OpenRouterProvider(model, config.api_key("openrouter"), config.base_url("openrouter"))
