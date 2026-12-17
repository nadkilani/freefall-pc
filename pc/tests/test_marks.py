"""Guide marks (#12) end to end: the real worker, the brain with a scripted
model and the native client's fake backends. The client starts with --marks,
advertises draw.marks, takes the marks lines without posting input, and the
worker tells the UI where each mark goes in the frame's pixels."""
import json

import pytest

from freefall.commands import parse_line
from freefall_pc import hooks
from freefall_pc.features import marks

# The offline demo runs only dry runs. This test feature lets the scripted
# model run Guide (as a cloud model would) without a network or a key.
GUIDE_DEMO = """
from freefall_pc import request
core = request.core_config
def guide_demo(req):
    if req.get("vendor") == "fake" and req.get("mode") == "guide":
        cfg = core(dict(req, mode="dry-run"))
        return cfg
    return core(req)
request.core_config = guide_demo
"""

SCRIPT = (
    'answer "1. Open Format\\n2. Choose a [chart style](https://example.com)"\n'
    'step 1 100 120 "Format"\n'
    'step 2 300 120 "Chart style" @s2 keep\n'
    'circle 640 400 30 "Here"\n'
    'box 500 600 100 50 @b keep\n'
    "erase @b\n"
    "arrow 1 1 50 50\n"
    'done "Shown"\n'
)


def guide(bridge, tmp_path, **fields):
    feature = tmp_path / "guide_demo.py"
    feature.write_text(GUIDE_DEMO, encoding="utf-8")
    fields.setdefault("marks", True)
    return bridge.start(features=[feature], mode="guide", task="Where do I change the chart style?",
                        scripts={"demo": SCRIPT}, **fields)


def test_guide_marks_reach_the_ui_in_frame_pixels(bridge, tmp_path):
    w = guide(bridge, tmp_path)
    assert w.finish() == 0, w.stderr
    frames = [e for e in w.events if e["kind"] == "mark_frame"]
    assert frames and frames[0]["width"] == 1280 and frames[0]["height"] == 800
    assert frames[0]["region"] == [0, 0, 1280, 800] and frames[0]["display"] == 1
    seqs = {f["seq"] for f in frames}
    marks_ = [e for e in w.events if e["kind"] == "mark"]
    adds = [m for m in marks_ if m["op"] == "add"]
    assert [(m["shape"], m["text"]) for m in adds] == [
        ("step", "Format"), ("step", "Chart style"), ("circle", "Here"), ("box", "")]
    step2 = adds[1]
    assert (step2["n"], step2["x"], step2["y"], step2["id"], step2["keep"]) == (2, 300, 120, "s2", True)
    assert (adds[2]["x"], adds[2]["y"], adds[2]["w"], adds[2]["h"]) == (610, 370, 60, 60)
    assert all(m["seq"] in seqs for m in adds)
    # The erase follows; a circle gets no extra `point` ring (the UI draws the circle).
    assert "point" not in w.kinds()
    assert {"op": "erase", "id": "b"}.items() <= next(m for m in marks_ if m["op"] == "erase").items()
    # The written answer is a plain reply: no link survives, and it is not a step row.
    assert w.texts("reply") == ["1. Open Format\n2. Choose a chart style"]
    assert not any(t.startswith("answer") for t in w.texts("step"))
    # Nothing acted, nothing was refused as a bad line, and the arrow never left the brain.
    lines = w.commands()
    assert not any(line.startswith("arrow") for line in lines)
    assert all(r["ok"] for r in w.results()), w.results()
    assert all(r.get("observed", {}).get("via") == "noop" for r in w.results())
    assert "done" in w.kinds() and "error" not in w.kinds()


def test_without_marks_the_client_does_not_advertise_them(bridge, tmp_path):
    w = guide(bridge, tmp_path, marks=False)
    assert w.finish() == 0, w.stderr
    assert "mark" not in w.kinds() and "mark_frame" not in w.kinds()
    # The v1 Guide: shapes with labels are refused in the brain, never sent.
    assert not any(line.startswith(("step", "box", "answer")) for line in w.commands())
    assert "error" not in w.kinds()


@pytest.mark.parametrize("fields", [dict(marks=True, mode="dry-run"), dict(marks="yes")])
def test_marks_are_a_guide_switch(bridge, fields):
    w = bridge.start(**fields)
    assert w.finish() == 1
    assert w.kinds() == ["error"]


class Ctx:
    def __init__(self, frames, mode="guide", on=True):
        self.request = {"mode": mode, "marks": on}
        self.activity = type("A", (), {"frames": frames})()
        self.events = []
        self.sent = []

    def emit(self, kind, text="", **attrs):
        self.events.append(dict(kind=kind, text=text, **attrs))

    def send_to_brain(self, kind, data):
        self.sent.append((kind, data))


META = {"seq": 7, "width": 800, "height": 600, "display": 2, "scale": 1.0, "region": [1920, 0, 800, 600]}


def wire(line, seq=7):
    return {"type": "computer.commands", "data": {"cmds": [{"cmd_id": "c1", "line": line, "frame_seq": seq}]}}


def test_a_mark_on_a_frame_the_worker_no_longer_keeps_is_dropped():
    ctx = Ctx({7: META})
    assert marks.commands(ctx, wire('circle 40 40 10 "Here"', seq=6)) is None
    assert ctx.events == []
    marks.commands(ctx, wire('circle 40 40 10 "Here"'))
    assert [e["shape"] for e in ctx.events] == ["circle"]


def test_full_screen_frames_off_the_first_display_are_not_placed():
    ctx = Ctx({7: dict(META, region=None)})
    marks.commands(ctx, wire('box 1 1 10 10'))
    assert ctx.events == []
    marks.frame(ctx, {"type": "media.frame.meta", "data": dict(META, region=None)})
    assert ctx.events == []
    # A private frame carries its own region: any display.
    marks.frame(ctx, {"type": "media.frame.meta", "data": META})
    assert ctx.events[0]["region"] == [1920.0, 0.0, 800.0, 600.0]


@pytest.mark.parametrize("line", ["arrow 1 1 50 50", "circle 40 40 10 color=red", 'label 10 10 "x"',
                                  'box 1 1 10 10 "Enter your PIN"', "box 700 500 200 200", "circle 40 40 10 \"\u202eevil\""])
def test_lines_outside_the_marks_subset_are_not_drawn(line):
    ctx = Ctx({7: META})
    marks.commands(ctx, wire(line))
    assert all(e["kind"] != "mark" or "\u202e" not in e["text"] for e in ctx.events)
    if not line.startswith("circle 40 40 10 \""):
        assert ctx.events == []


def test_labels_and_answers_are_plain_and_bounded():
    ctx = Ctx({7: META})
    marks.commands(ctx, wire('step 3 10 10 "' + "word " * 20 + '"'))
    assert len(ctx.events[0]["text"]) <= marks.MAX_LABEL
    marks.commands(ctx, wire('answer "See <https://example.com> and [docs](file:///c:/x)\\nthen end"'))
    assert ctx.events[-1] == {"kind": "reply", "text": "See https://example.com and docs\nthen end"}


def test_nothing_happens_when_marks_are_off():
    for ctx in (Ctx({7: META}, on=False), Ctx({7: META}, mode="dry-run")):
        marks.commands(ctx, wire('circle 40 40 10 "Here"'))
        marks.frame(ctx, {"type": "media.frame.meta", "data": META})
        assert ctx.events == [] and marks.client_flags(ctx) == []
    assert marks.client_flags(Ctx({})) == ["--marks"]


def test_the_user_clearing_marks_reaches_the_brain():
    ctx = Ctx({})
    marks.user_marks(ctx, {"op": "marks", "event": "dismissed", "ids": ["s2"]})
    marks.user_marks(ctx, {"op": "marks", "event": "cleared"})
    assert ctx.sent == [("draw.event", {"kind": "dismissed", "ids": ["s2"], "by": "user"}),
                        ("draw.event", {"kind": "cleared", "ids": [], "by": "user"})]
    for bad in ({"event": "moved"}, {"event": "dismissed", "ids": ["no spaces"]}, {"event": "cleared", "ids": "x"}):
        with pytest.raises(ValueError):
            marks.user_marks(ctx, bad)


def test_only_known_flags_reach_the_client():
    old = hooks.use(hooks.Registry())
    try:
        hooks.client_args(lambda ctx: ["--marks", "--marks"])
        assert hooks.extra_client_args(None) == ["--marks"]
        hooks.client_args(lambda ctx: ["--fake"])
        with pytest.raises(ValueError):
            hooks.extra_client_args(None)
    finally:
        hooks.use(old)


def test_mark_events_match_the_brain_parser():
    cmd = parse_line('step 4 20 30 "Save" @s4 keep', width=100, height=100)
    assert marks.mark_event(cmd, 9) == dict(op="add", seq=9, label="Save", keep=True, id="s4", shape="step",
                                            n=4, x=20, y=30, w=0, h=0)
    assert json.dumps(marks.mark_event(parse_line("erase 1 2 3 4", width=100, height=100), 9))


def test_a_step_with_its_controls_rectangle_is_outlined():
    ctx = Ctx({7: META})
    msg = wire('step 2 130 45 "Save"')
    msg["data"]["cmds"][0]["rect"] = [100, 30, 60, 30]
    marks.commands(ctx, msg)
    assert [(e["shape"], e["n"], e["x"], e["y"], e["w"], e["h"]) for e in ctx.events] == [("step", 2, 100, 30, 60, 30)]


@pytest.mark.parametrize("rect", [None, "100 30 60 30", [100, 30, 60], [100, 30, 0, 30], [100, 30, 60.5, 30],
                                  [-1, 30, 60, 30], [790, 30, 60, 30], [0, 0, 20, 20], [100, 30, True, 30]])
def test_a_step_without_a_usable_rectangle_stays_a_ring(rect):
    ctx = Ctx({7: META})
    msg = wire('step 2 130 45 "Save"')
    if rect is not None:
        msg["data"]["cmds"][0]["rect"] = rect
    marks.commands(ctx, msg)
    assert [(e["x"], e["y"], e["w"], e["h"]) for e in ctx.events] == [(130, 45, 0, 0)]


def test_only_a_step_takes_a_rectangle():
    ctx = Ctx({7: META})
    msg = wire("circle 130 45 10")
    msg["data"]["cmds"][0]["rect"] = [100, 30, 60, 30]
    marks.commands(ctx, msg)
    assert [(e["x"], e["y"], e["w"], e["h"]) for e in ctx.events] == [(120, 35, 20, 20)]
