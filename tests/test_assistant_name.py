"""The assistant's name in the planner and Live prompts (Config.assistant_name).

The product is Jump Master and that is the name when none is set (pull request
202). Another name, the upstream "Freefall" included, changes only the words
that say who the assistant is.
"""

import asyncio

from freefall.brain.prompt import guide_prompt, named, system_prompt
from freefall.config import Config
from freefall.live.agent import live_prompt
from freefall.live.fake import FakeLiveBackend
from freefall.providers.fake import FakeProvider
from brain_host import as_brain_host
from test_live import local_session
from test_server import ack, client, send, until


def test_named_changes_only_who_the_assistant_is():
    for prompt in (system_prompt(), guide_prompt("windows"), live_prompt("windows")):
        assert prompt.startswith("You are Jump Master")
        assert named(prompt, None) == prompt and named(prompt, "") == prompt and named(prompt, "Jump Master") == prompt
        renamed = named(prompt, "Freefall")
        assert renamed.startswith("You are Freefall") and "You are Jump Master" not in renamed
        assert renamed.replace("You are Freefall", "You are Jump Master") == prompt
    assert Config().assistant_name == "Jump Master"


def test_the_planner_prompt_uses_the_configured_name(monkeypatch):
    as_brain_host(monkeypatch, "macos")
    seen = []

    class Planner(FakeProvider):
        async def stream(self, messages, *a, **kw):
            seen.append(messages[0].content)
            yield 'done "ok"\n'

    monkeypatch.setattr("freefall.server.session.get_provider", lambda *_: Planner())
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    async def run(name):
        async with client("background", platform="macos") as (ws, s):
            s.cfg.provider = "openrouter:test/planner"
            if name:
                s.cfg.assistant_name = name
            await send(ws, "input.text.append", text="say hello")
            await ack(ws, (await until(ws, "computer.commands"))["cmds"][0])
            await until(ws, "task.updated", state="done")

    asyncio.run(run(None))
    asyncio.run(run("Freefall"))
    assert seen[0].startswith("You are Jump Master")
    assert seen[1].startswith("You are Freefall") and "You are Jump Master" not in seen[1]


def test_the_live_prompt_uses_the_configured_name(monkeypatch):
    prompts = []

    async def connect(self, system, tools):
        prompts.append(system)

    monkeypatch.setattr(FakeLiveBackend, "connect", connect)

    async def run(name):
        s, _ = local_session()
        if name:
            s.cfg.assistant_name = name
        try:
            await s.live_start()
        finally:
            await s.close()

    asyncio.run(run(None))
    asyncio.run(run("Freefall"))
    assert prompts[0].startswith("You are Jump Master")
    assert prompts[1].startswith("You are Freefall")
