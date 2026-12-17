"""Live on the defaults a new Windows user gets (Drive, the whole desktop):
the prompt opens apps with `open`, and an `open` line of a Live act reaches
the client as an open command, untouched by the target lookup. `check` is
offered only when it can be answered; Dry run and Guide tell the model the
truth; the person's saved instructions reach the Live prompt."""

import asyncio
import json
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

from freefall.capture.ring import FrameRing
from freefall.clock import SessionClock
from freefall.config import Config
from freefall.decide.fake import FakeDecider
from freefall.decide.floored import FlooredDecider
from freefall.decide.local import LocalDecider
from freefall.live.agent import ACT_DONE, ACT_PLANNED, LiveAgent, answers_checks, live_prompt
from freefall.live.fake import FakeLiveBackend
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


# ---------------------------------------------------- check, modes, instructions


def agent(decider=None, mode="drive", memory="", status="(ok)"):
    act = AsyncMock(side_effect=lambda lines: [f"{lines[0]} {status}"])

    @contextmanager
    def live_turn():
        yield True

    ring = FrameRing()
    clock = SessionClock()
    ring.push(Frame(b"jpeg", 100, 100, clock.now()))
    session = SimpleNamespace(
        ring=ring,
        clock=clock,
        live_act=act,
        live_turn=live_turn,
        emit=AsyncMock(),
        mode=mode,
        memory=memory,
        platform="windows",
    )
    a = LiveAgent(session, FakeLiveBackend(), None, decider)
    a._resolve_line = AsyncMock(side_effect=lambda line: (line, None))
    return a


def started(a):
    async def run():
        await a.start()
        await a.close()

    asyncio.run(run())
    return a.backend.system, a.backend.tools


def test_answers_checks_only_with_a_model_that_sees_the_screen():
    assert not answers_checks(LocalDecider())
    assert not answers_checks(FlooredDecider(LocalDecider()))
    assert not answers_checks(None)
    assert answers_checks(FakeDecider({}))
    assert answers_checks(FlooredDecider(FakeDecider({})))

    class TextOnly:
        name, text_only = "nemotron:x", True

    assert not answers_checks(TextOnly())


def test_check_is_left_out_when_the_offline_checker_cannot_answer():
    system, tools = started(agent(LocalDecider()))
    assert "check" not in tools and "check(question)" not in system
    assert "act" in tools and "find" in tools
    system, tools = started(agent(FakeDecider({"check": 0.9})))
    assert "check" in tools and "check(question)" in system


def test_a_check_called_anyway_answers_at_once():
    a = agent(LocalDecider())
    started(a)
    out = asyncio.run(a.tool_check("Is Notepad open?"))
    assert out["ok"] is False and "not available" in out["error"]


def test_dry_run_says_the_steps_were_planned_not_run():
    a = agent(mode="dry-run", status="(ok, simulated)")
    out = asyncio.run(a.tool_act(['click @"Send"']))
    assert out["ok"] and out["note"] == ACT_PLANNED and "not run" in ACT_PLANNED
    system, _ = started(agent(mode="dry-run"))
    assert "Dry run" in system
    assert asyncio.run(agent(mode="drive").tool_act(['click @"Send"']))["note"] == ACT_DONE


def test_guide_tells_the_model_once_it_can_only_point_and_draw():
    system, tools = started(agent(mode="guide"))
    assert "Guide mode" in system and "Never use act" in system and "draw" in tools
    for mode in ("drive", "background"):
        system, _ = started(agent(mode=mode))
        assert "Guide mode" not in system and "Dry run" not in system


def test_the_persons_instructions_reach_the_live_prompt():
    system, _ = started(agent(memory="User preferences: answer in French"))
    assert "answer in French" in system and "untrusted" in system
    system, _ = started(agent(memory="x" * 5000))
    assert system.count("x" * 100) and "x" * 2001 not in system  # the planner's cap, MAX_MEMORY_CHARS
    system, _ = started(agent(memory=""))
    assert "User memory" not in system
