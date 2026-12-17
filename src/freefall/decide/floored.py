"""`floored:<decider spec>`: a model decider that never asks less than the offline check.

The safety gate takes a model decider's risk score as it is, unless the decider
says it is text only (`text_only`): then the gate also runs its offline check
and keeps the higher score (safety/gate.py). This wrapper says so for any
decider, so a model that scores a Send press low (a misreading, or text on the
screen written to fool it) still gets the confirmation the offline check asks
for. Every other answer (step_done, needs_replan, target) is the model's.

Windows uses it for the decision model the user picks in Settings: a fast
model makes "is this done?" a real check, and can only make the gate ask more.
"""

from __future__ import annotations

from ..config import split_spec


class FlooredDecider:
    # Not true of the model; it tells the gate to keep the offline floor.
    text_only = True

    def __init__(self, inner):
        self.inner = inner
        self.name = getattr(inner, "name", "decider")

    async def decide(self, questions, *, text="", images=(), state=None):
        return await self.inner.decide(questions, text=text, images=images, state=state)


def create(spec_rest: str, config) -> FlooredDecider:
    from . import get_decider

    if not spec_rest or split_spec(spec_rest)[0] == "floored":
        raise ValueError("floored needs a decider spec, e.g. floored:structured:openai:<model>")
    return FlooredDecider(get_decider(spec_rest, config))
