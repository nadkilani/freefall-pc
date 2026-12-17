"""The time limit per task (issue 28): pc/freefall_pc/features/time_limit.py, end to end
through bridge.py with the fake model and the fake native client. The limits are
shortened by a test feature; the behaviour is the same at minutes."""
import json
import sys
import time

import pytest

from freefall.config import Config
from freefall_pc.features import time_limit

from harness import script_client

posix = pytest.mark.skipif(sys.platform == "win32", reason="stand-in clients are POSIX scripts")
# One step and a 1.5 s wait per turn, never done: runs until the time limit.
STEPS = [f"scroll 10 10 0 {n}\nwait 1500\n" for n in range(1, 13)]


def short(tmp_path, allowance=2, warn=1, grace=1.5, ceiling=1800):
    path = tmp_path / "short.py"
    path.write_text("from freefall_pc.features import time_limit as t\n"
                    f"t.DEFAULT_S, t.WARN_S, t.GRACE_S, t.CEILING_S = {allowance}, {warn}, {grace}, {ceiling}\n",
                    encoding="utf-8")
    return path


def states(w):
    return [e["state"] for e in w.events if e["kind"] == "time_left"]


def test_the_limit_warns_holds_and_ends_cleanly(bridge, tmp_path):
    w = bridge.start(scripts={"demo": STEPS}, features=[short(tmp_path)])
    first = w.wait_kind("time_left")
    assert first["state"] == "running" and first["limit"] == 2 and first["can_continue"] is True
    assert w.finish(timeout=30) == 0
    assert states(w) == ["running", "warning", "holding", "ended"]
    ended = [e for e in w.events if e["kind"] == "time_left"][-1]
    assert ended["text"].startswith("Time limit reached after ")
    assert "scroll 10 10 0 1" in ended["text"] and ended["text"].endswith("The rest of the task did not run.")
    assert ended["steps"][0] == "scroll 10 10 0 1"
    assert w.kinds()[-1] == "stopped" and "done" not in w.kinds()
    # Every step the client got ran and was acknowledged: nothing was cut half way.
    sent = [c["cmd_id"] for m in w.trace("to_client", "computer.commands") for c in m["data"]["cmds"]]
    assert {r["cmd_id"] for r in w.results()} == set(sent)
    assert len(ended["steps"]) == sum(1 for line in w.commands() if line.startswith("scroll"))


def test_continue_extends_the_same_task(bridge, tmp_path):
    w = bridge.start(scripts={"demo": STEPS}, features=[short(tmp_path)])
    w.wait_for(lambda e: e["kind"] == "time_left" and e["state"] == "warning")
    w.send("time_continue")
    assert w.finish(timeout=30) == 0
    # running, warning, then Continue: running again, and the second period ends.
    assert states(w) == ["running", "warning", "running", "warning", "holding", "ended"]
    assert len({m["data"]["task_id"] for m in w.trace("to_client", "task.updated")}) == 1


def test_continue_while_held_sends_the_held_step(bridge, tmp_path):
    w = bridge.start(scripts={"demo": STEPS}, features=[short(tmp_path, allowance=1, warn=0.5, grace=4)])
    w.wait_for(lambda e: e["kind"] == "time_left" and e["state"] == "holding")
    time.sleep(1.8)  # a step comes and is held
    held = len(w.events)
    assert "step" not in [e["kind"] for e in w.events[w.events.index(w.wait_kind("time_left")):]][-3:]
    w.send("time_continue")
    w.wait_for(lambda e: e["kind"] == "step" and w.events.index(e) >= held)
    w.send("stop")
    assert w.finish(timeout=30) == 0
    resumed = w.events[held:]
    assert [e["state"] for e in resumed if e["kind"] == "time_left"][0] == "running"
    assert "held step" not in w.stderr


def test_no_continue_past_the_ceiling(bridge, tmp_path):
    w = bridge.start(scripts={"demo": STEPS}, features=[short(tmp_path, ceiling=3)])
    first = w.wait_kind("time_left")
    assert first["can_continue"] is False
    w.wait_for(lambda e: e["kind"] == "time_left" and e["state"] == "warning")
    w.send("time_continue")  # ignored
    assert w.finish(timeout=30) == 0
    assert states(w) == ["running", "warning", "holding", "ended"]


def test_stop_still_ends_at_once(bridge, tmp_path):
    w = bridge.start(scripts={"demo": STEPS}, features=[short(tmp_path, allowance=60)])
    w.wait_kind("step")
    w.send("stop")
    assert w.finish(timeout=10) == 0
    assert w.kinds()[-1] == "stopped" and states(w) == ["running"]


def test_a_time_limit_outside_the_choices_is_refused(bridge):
    w = bridge.start(time_limit=7)
    assert w.finish() == 1
    assert w.texts("error") == ["Choose a time limit of 2, 5, 10, 15 or 30 minutes."]
    w = bridge.start(time_limit=600.0)
    assert w.finish() == 1


@posix
def test_the_client_gets_the_absolute_ceiling(bridge, tmp_path):
    args = tmp_path / "args"
    client = script_client(tmp_path, f"open({str(args)!r}, 'w').write(json.dumps(sys.argv))\n")
    w = bridge.start(client=client, time_limit=300)
    w.finish(timeout=20)
    argv = json.loads(args.read_text())
    seconds = int(argv[argv.index("--seconds") + 1])
    assert seconds == time_limit.CEILING_S + time_limit.GRACE_S + 5


@pytest.mark.parametrize("limit,turns", [(None, 6), (120, 6), (300, 15), (600, 30), (1800, 90)])
def test_the_brain_limits_agree(limit, turns):
    req = dict(mode="background") if limit is None else dict(mode="background", time_limit=limit)
    cfg = Config()
    time_limit.limits(cfg, req)
    assert cfg.max_turns == turns
    assert cfg.max_seconds >= time_limit.CEILING_S


def test_continue_raises_the_running_brains_turn_budget():
    class Brain:
        def __init__(self):
            self.cfg = Config(max_turns=6)

    class Session:
        planning = Brain()

    class Hub:
        sessions = {Session()}

    class Ctx:
        config = Config(max_turns=6)
        hub = Hub()
    ctx = Ctx()
    time_limit._more_turns(ctx, 15)
    assert ctx.config.max_turns == 21 and next(iter(Hub.sessions)).planning.cfg.max_turns == 21
