"""Routines as Jump Master uses them (#41): Windows control roles, one press
per step, a stop (not a planner hand-off) when a control changed, no routine
from a task that typed into a password field, and replays that stop cleanly."""

import asyncio
import json

import pytest

from freefall.tasks.routines import Recording, Routine
from test_routine_steps import command, table
from test_routines import App, app

NOTEPAD = "notepad"
EXPORT = dict(n=4, role="button", title="Export", x=90, y=60, w=30, h=16)
SAVE = dict(n=5, role="button", title="Save", x=90, y=80, w=30, h=16)
PASSWORD = dict(n=6, role="field", title="Password", x=4, y=30, w=80, h=16)


def two_steps():
    rec = Recording("export the weekly report", NOTEPAD)
    rec.acknowledge(command("press #4", EXPORT))
    rec.acknowledge(command("press #5", SAVE))
    return rec.candidate("done")


def test_windows_buttons_are_recorded_by_role_and_label_and_replay():
    plan = two_steps()
    assert plan.payload()["steps"] == [
        dict(action="press", role="button", label="Export"),
        dict(action="press", role="button", label="Save"),
    ]
    encoded = json.dumps(plan.payload())
    assert '"x"' not in encoded and "#" not in encoded
    restored = Routine.read(json.loads(encoded))
    live = table(dict(EXPORT, n=9, x=10), dict(SAVE, n=2), seq=3)
    assert [s.resolve(live, restored.request).raw for s in restored.steps] == ["press #9", "press #2"]


@pytest.mark.parametrize("line", ['type #6 "hunter2"', 'type "hunter2"'])
def test_typing_into_a_password_field_offers_no_routine(line):
    rec = Recording("sign in to the report site", NOTEPAD)
    rec.acknowledge(command("press #4", EXPORT, PASSWORD))
    rec.acknowledge(command(line, EXPORT, PASSWORD))
    rec.acknowledge(command("press #5", SAVE))
    assert rec.candidate("done") is None


class PcApp(App):
    def __init__(self, tmp_path):
        super().__init__(tmp_path)
        self.session.cfg.routine_handoff = False


async def _registered(client, plan):
    await client.receive("routines.set", routines=[dict(name="weekly report", plan=plan)])


def test_a_two_step_replay_presses_each_control_exactly_once(tmp_path, monkeypatch):
    async def run():
        monkeypatch.setattr("test_routines.App", PcApp)
        async with app(tmp_path, monkeypatch, mode="background") as client:
            await _registered(client, dict(two_steps().payload(), target="FixtureApp"))
            client.frame(EXPORT, SAVE)
            client.after = lambda c: c.frame(EXPORT, SAVE)
            done = await client.ask("run weekly report")
            assert done["state"] == "done"
            assert client.lines == ["press #4", "press #5"]

    asyncio.run(run())


def test_a_renamed_control_stops_the_routine_with_a_clear_message(tmp_path, monkeypatch):
    async def run():
        monkeypatch.setattr("test_routines.App", PcApp)
        async with app(tmp_path, monkeypatch, mode="background") as client:
            await _registered(client, dict(two_steps().payload(), target="FixtureApp"))
            client.frame(EXPORT, SAVE)
            # After the first press the app renamed Save: no guess, no planner.
            client.after = lambda c: c.frame(EXPORT, dict(SAVE, title="Save as"))
            client.session.cfg.routine_handoff = False
            done = await client.ask("run weekly report")
            assert done["state"] == "stopped"
            assert client.lines == ["press #4"]
            message = client.data("error")[-1]["message"]
            assert "step 2 of 2" in message and "Save" in message and "1 of 2 steps ran" in message

    asyncio.run(run())


def test_a_changed_first_control_does_nothing(tmp_path, monkeypatch):
    async def run():
        monkeypatch.setattr("test_routines.App", PcApp)
        async with app(tmp_path, monkeypatch, mode="background") as client:
            await _registered(client, dict(two_steps().payload(), target="FixtureApp"))
            client.frame(dict(EXPORT, title="Export all"), SAVE)
            done = await client.ask("run weekly report")
            assert done["state"] == "stopped"
            assert client.lines == []
            assert "nothing was done" in client.data("error")[-1]["message"]

    asyncio.run(run())


def test_interrupt_while_waiting_for_the_next_frame_stops_without_planning(tmp_path, monkeypatch):
    async def run():
        async with app(tmp_path, monkeypatch, mode="background") as client:
            await client.register()
            client.after = lambda c: c.session.planning.interrupted.set()
            done = await client.ask()
            assert done["state"] == "stopped"
            assert client.lines == ['type #1 "Jev"']

    asyncio.run(run())


def test_a_step_stopped_before_it_was_sent_ends_the_replay(tmp_path, monkeypatch):
    from freefall.act.executor import ExecResult
    from freefall.server.dispatch import WireSink

    real = WireSink.execute
    stopped = []

    async def execute(self, cmd, frame):
        if not stopped:
            stopped.append(cmd)
            return ExecResult(cmd, error="stopped_before_send")
        return await real(self, cmd, frame)

    monkeypatch.setattr(WireSink, "execute", execute)

    async def run():
        async with app(tmp_path, monkeypatch) as client:
            await client.register()
            done = await client.ask()
            assert done["state"] == "stopped"
            assert client.lines == []

    asyncio.run(run())
