"""Regression tests for defects found reviewing the worker before release.
Each test names the defect it pins down."""


def test_the_default_report_never_keeps_typed_digits_or_key_names():
    """task_report.safe_step kept every bare number of a line, also the ones
    that were typed text (`type 4821`, the 5678 of `type "card 1234 5678"`) or
    a key name (`press 5`), although the default report says typed text and
    key names are left out."""
    from freefall_pc.features.task_report import safe_step
    for line in ("type 4821", 'type "card 1234 5678 9012"', 'type #3 "pin 4821"', 'say "call 555 0100"',
                 'circle 10 20 5 "step 2 of 3 4821"'):
        assert not any(n in safe_step(line) for n in ("4821", "5678", "9012", "555", "0100")), line
    assert safe_step("press 5") == "press (text left out)"
    assert safe_step("hold 7") == "hold (text left out)"
    # Coordinates and element numbers stay: they are what makes a report useful.
    assert safe_step("click 10 20") == "click 10 20"
    assert safe_step("scroll 10 20 0 -3") == "scroll 10 20 0 -3"
    assert safe_step('type #3 "pin 4821"') == "type #3 (text left out)"
    assert safe_step('point #12 "Save button"') == "point #12 (text left out)"
    assert safe_step('circle 10 20 5 "step 2"') == "circle 10 20 5 (text left out)"


class _RogueWs:
    """A local program that found the worker's loopback port: no owner proof."""

    def __init__(self):
        import types
        self.request = types.SimpleNamespace(path="/v1/session")
        self.closed = None

    async def recv(self):
        import json
        return json.dumps({"type": "session.create", "data": {"modes": ["background"]}})

    async def close(self, code=1000, reason=""):
        self.closed = code

    async def send(self, msg):
        raise AssertionError("the refused connection was sent " + str(msg)[:80])

    def __aiter__(self):
        return self

    async def __anext__(self):
        raise StopAsyncIteration


def test_a_refused_connection_never_becomes_the_tasks_client():
    """Activity.__init__ made every incoming connection the task's client
    (ctx.activity) before the brain checked its owner proof. A local program
    that connected to the worker's port, and was refused, took the messages
    queued for the brain (routines.set) and then everything features send:
    Stop's task.dismiss, review_open's refusals, a question's follow-up."""
    import asyncio
    from freefall.config import Config
    from freefall.server import Hub
    from freefall_pc.activity import Activity
    from freefall_pc.context import TaskContext

    async def main():
        ctx = TaskContext({"task": "t"}, Config())
        ctx.send_to_brain("routines.set", {"routines": []})
        rogue = _RogueWs()
        await Hub(Config(), owner_token="a" * 64).websocket(Activity(rogue, ctx))
        assert rogue.closed == 1008
        assert ctx.activity is None and len(ctx._pending) == 1
        # Mid-task: the client that proved the token stays the task's client.
        client = object()
        ctx.activity = client
        await Hub(Config(), owner_token="a" * 64).websocket(Activity(_RogueWs(), ctx))
        assert ctx.activity is client

    asyncio.run(main())
