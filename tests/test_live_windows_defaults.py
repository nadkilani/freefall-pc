"""Live on the defaults a new Windows user gets (Drive, the whole desktop):
the prompt opens apps with `open`, and an `open` line of a Live act reaches
the client as an open command, untouched by the target lookup."""

import asyncio
import json

from freefall.config import Config
from freefall.live.agent import live_prompt
from freefall.server import dispatch
from freefall.server.session import Session
from freefall.types import Frame

from brain_host import as_brain_host
from test_live import jpeg


def test_the_windows_prompt_opens_apps_with_open():
    prompt = live_prompt("windows")
    assert 'open "Notepad"' in prompt
    # The Start menu stays the fallback, after open.
    assert prompt.index('open "Notepad"') < prompt.index("press win")


def drive_session(monkeypatch):
    as_brain_host(monkeypatch, "windows")
    monkeypatch.setattr(dispatch, "SCRIPTED_VENDORS", set())
    s = Session(Config(provider="fake:scripted", decider="local", grounder="", live_provider="fake:fixture"))
    s.platform = "windows"
    s.ring.push(Frame(jpeg(), 1280, 831, s.clock.now()))
    s.local, s.modes, s.consent = False, {"dry-run", "background", "drive"}, True
    s.mode = "drive"
    return s


def test_an_open_line_in_a_live_act_reaches_the_client_as_an_open_command(monkeypatch):
    async def run():
        s = drive_session(monkeypatch)
        sent = []

        async def emit(kind, **data):
            if kind == "computer.commands":
                cmd = data["cmds"][0]
                sent.append(cmd)
                ack = dict(cmd_id=cmd["cmd_id"], at=1, ok=True, observed={"opened_app": "Notepad"})
                asyncio.get_running_loop().call_soon(
                    asyncio.ensure_future,
                    s.receive(json.dumps(dict(type="computer.command.results", data=dict(results=[ack])))),
                )

        s.emit = emit
        await s.live_start()
        try:
            async with asyncio.timeout(5):
                out = await s.live.tool_act(['open "Notepad"'])
        finally:
            await s.close()
        return out, sent

    out, sent = asyncio.run(run())
    assert [c["line"] for c in sent] == ['open "Notepad"'], sent
    assert out["ok"], out
