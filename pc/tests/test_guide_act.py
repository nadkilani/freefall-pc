"""A Guide pointer turned into one confirmed step (#9): the worker side,
pc/freefall_pc/features/guide_act.py. What Guide pointed at reaches the UI as
data; the step request is refused unless it is exactly one approved Background
step; a step task never asks the model and never presses anything the fresh
screen does not show. The step itself against a real brain session (one press,
already on, moved window, replaced app) is in tests/test_pc_guide_act.py; the
UI's rules in test_follow_up_rules.py."""
import sys

import pytest

from freefall.elements import parse_table
from freefall_pc import hooks
from harness import script_client

hooks.load_features()

from freefall_pc.features import guide_act  # noqa: E402

posix = pytest.mark.skipif(sys.platform == "win32", reason="script clients are POSIX")
APP = dict(vendor="controls", model="controls", app="notepad", identity="4242-1")
SPEC = dict(role="checkbox", name="Dark mode", automation_id="DarkMode", want="on", state="off",
            rect=[20, 30, 60, 16], frame=[128, 96], region=[100, 80, 640, 480])


def step(**over):
    s = dict(SPEC, **over)
    return dict(APP, mode="background", task=guide_act.act_text(s), guide_act=s)


def fake_client(bridge, tmp_path):
    return script_client(tmp_path, f"args = [{APP['app']!r} if a.startswith('pid:') else a for a in sys.argv[1:]]\n"
                                   f"os.execv({str(bridge.client)!r}, [{str(bridge.client)!r}] + args + ['--fake'])\n")


@posix
def test_a_step_never_asks_a_model_and_presses_nothing_it_cannot_find(bridge, tmp_path):
    w = bridge.start(client=fake_client(bridge, tmp_path), **step())
    w.finish()
    [result] = [e for e in w.events if e["kind"] == "guide_act"]
    assert result["outcome"] in ("moved", "missing") and result["verified"] is False, w.events
    assert not [c for c in w.commands() if c.startswith(("press", "click", "type", "key"))]
    assert "usage" not in w.kinds()  # no model request was made
    assert w.texts("summary") == [result["text"]]


@pytest.mark.parametrize("over,words", [
    (dict(mode="guide"), "runs in Background"),
    (dict(mode="dry-run"), "runs in Background"),
    (dict(task="Turn on checkbox \"Compact\""), "could not be read"),
    (dict(task="turn that on"), "could not be read"),
    (dict(guide_act=dict(SPEC, want="press")), "turn a checkbox"),
    (dict(guide_act=dict(SPEC, role="field")), "turn a checkbox"),
    (dict(guide_act=dict(SPEC, extra=1)), "could not be read"),
    (dict(guide_act=dict(SPEC, name="Dark\u202emode")), "could not be read"),
    (dict(guide_act=dict(SPEC, rect=[1, 2, 3])), "could not be read"),
    (dict(guide_act=dict(SPEC, region=None)), "could not be read"),
    (dict(guide_act=dict(SPEC, state="maybe")), "could not be read"),
    (dict(guide_act="turn that on"), "could not be read"),
])
def test_a_step_request_is_refused_before_anything_starts(bridge, over, words):
    fields = step()
    if "guide_act" in over and isinstance(over["guide_act"], dict):
        fields["task"] = guide_act.act_text(dict(SPEC, **{k: v for k, v in over["guide_act"].items() if k in SPEC}))
    fields.update(over)
    w = bridge.start(**fields)
    assert w.finish() == 1
    assert w.kinds() == ["error"] and words in w.texts("error")[0], w.events
    assert w.trace("to_brain") == []


# ---- what Guide pointed at

class Activity:
    def __init__(self):
        self.frames = {7: dict(seq=7, width=128, height=96, scale=1.0, display=1, region=[100.0, 80.0, 640.0, 480.0])}


class Ctx:
    def __init__(self, **req):
        self.request = dict(vendor="openai", model="m", app="notepad", identity="4242-1", mode="guide", task="where is dark mode")
        self.request.update(req)
        self.state = {}
        self.stopping = False
        self.activity = Activity()
        self.events = []

    def emit(self, kind, text="", **attrs):
        self.events.append(dict(kind=kind, text=text, **attrs))


ELEMENTS = [dict(n=3, role="checkbox", title="Dark mode", id="DarkMode", value="off", x=20, y=30, w=60, h=16),
            dict(n=4, role="field", title="Password", x=20, y=50, w=60, h=16),
            dict(n=5, role="button", title="Apply", x=20, y=70, w=60, h=16, enabled=False),
            dict(n=6, role="button", title="OK", x=90, y=70, w=30, h=16)]


def table_event(elements=ELEMENTS, table="t1"):
    return {"type": "ax.elements", "data": dict(table=table, frame_seq=7, frame=[128, 96], elements=elements)}


def point(n, table="t1"):
    return {"type": "computer.commands", "data": {"cmds": [
        {"line": f'point #{n} "here"', "frame_seq": 7, "element": {"table": table, "n": n}}]}}


@pytest.mark.parametrize("vendor", ["openai", "controls"])
def test_a_pointer_reaches_the_ui_as_the_table_entry_it_came_from(vendor):
    ctx = Ctx(vendor=vendor)
    guide_act.start(ctx)
    guide_act.tables(ctx, table_event())
    assert guide_act.pointed(ctx, point(3)) is None  # passes unchanged
    [ev] = ctx.events
    assert ev == dict(kind="guide_target", text="Dark mode", role="checkbox", automation_id="DarkMode", state="off",
                      rect=[20, 30, 60, 16], frame=[128, 96], region=[100.0, 80.0, 640.0, 480.0])
    guide_act.pointed(ctx, point(6))
    assert ctx.events[-1]["text"] == "OK" and ctx.events[-1]["state"] is None and ctx.events[-1]["automation_id"] == ""


@pytest.mark.parametrize("n", [4, 5, 9])
def test_fields_disabled_controls_and_unknown_entries_are_not_kept(n):
    ctx = Ctx()
    guide_act.start(ctx)
    guide_act.tables(ctx, table_event())
    guide_act.pointed(ctx, point(n))
    assert ctx.events == []


def test_a_pointer_into_another_table_or_outside_guide_is_not_kept():
    ctx = Ctx()
    guide_act.start(ctx)
    guide_act.tables(ctx, table_event())
    guide_act.pointed(ctx, point(3, table="t0"))
    assert ctx.events == []
    for req in (dict(mode="background"), dict(app=""), dict(vendor="fake")):
        ctx = Ctx(**req)
        guide_act.start(ctx)
        guide_act.tables(ctx, table_event())
        guide_act.pointed(ctx, point(3))
        assert ctx.events == []


def test_a_pointer_keeps_no_more_tables_than_it_needs():
    ctx = Ctx()
    guide_act.start(ctx)
    for i in range(10):
        guide_act.tables(ctx, table_event(table=f"t{i}"))
    assert list(ctx.state["guide_act"]["tables"]) == [f"t{i}" for i in range(4, 10)]


def test_states():
    for value, state in (("on", "on"), ("Off", "off"), ("1", "on"), ("0", "off"), ("mixed", "mixed"), ("", None), (None, None),
                         ("Dark", None)):
        assert guide_act.state_of({"value": value}) == state


def test_the_step_text():
    assert guide_act.act_text(SPEC) == 'Turn on checkbox "Dark mode"'
    assert guide_act.act_text(dict(SPEC, role="button", name="OK", want="press")) == 'Press button "OK"'
    assert parse_table(table_event()["data"]).get(3)["value"] == "off"
