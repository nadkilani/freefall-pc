"""Sharing one whole display (#23): the request field `display` is checked,
reaches the native client as `--display N --display-bounds X,Y,W,H` and
nothing else, a display that is not connected refuses the task, and Guide
pointers land on the display the frame came from.
pc/freefall_pc/features/displays.py, request.check_display, activity.py."""
import json
import sys

import pytest

from harness import script_client

posix = pytest.mark.skipif(sys.platform == "win32", reason="stand-in clients are POSIX scripts")

SECOND = {"number": 2, "bounds": [-1920, 0, 1920, 1080]}


def screen(**fields):
    req = dict(vendor="openai", model="gpt-4.1-mini", key="sk-test", task="What is on this display?",
               mode="guide", app="", identity="")
    req.update(fields)
    return req


def argv_client(tmp_path):
    seen = tmp_path / "argv.json"
    return script_client(tmp_path, f"json.dump(sys.argv[1:], open({str(seen)!r}, 'w'))\n"), seen


@posix
def test_the_chosen_display_reaches_the_client_and_binds_no_app(bridge, tmp_path):
    client, seen = argv_client(tmp_path)
    w = bridge.start(client=client, display=SECOND, **screen())
    assert w.finish() == 0, w.events
    argv = json.loads(seen.read_text())
    assert argv[argv.index("--display") + 1] == "2"
    assert argv[argv.index("--display-bounds") + 1] == "-1920,0,1920,1080"
    assert "--private" not in argv
    assert argv.count("--display") == 1


@posix
@pytest.mark.parametrize("mode", ["background", "drive"])
def test_a_display_in_the_acting_modes_reaches_the_client(bridge, tmp_path, mode):
    # The original shares the whole screen in every mode.
    client, seen = argv_client(tmp_path)
    w = bridge.start(client=client, display=SECOND, **screen(mode=mode))
    assert w.finish() == 0, w.events
    argv = json.loads(seen.read_text())
    assert argv[argv.index("--display") + 1] == "2" and "--private" not in argv
    assert argv[argv.index("--mode") + 1] == mode


@posix
@pytest.mark.parametrize("mode", ["dry-run", "guide", "background", "drive"])
def test_the_whole_desktop_reaches_the_client(bridge, tmp_path, mode):
    client, seen = argv_client(tmp_path)
    w = bridge.start(client=client, whole=True, **screen(mode=mode))
    assert w.finish() == 0, w.events
    argv = json.loads(seen.read_text())
    assert "--desktop" in argv and "--display" not in argv and "--private" not in argv
    assert argv[argv.index("--ui-pid") + 1].isdigit()


@pytest.mark.parametrize("fields, words", [
    (dict(whole=False), "whole desktop again"),
    (dict(whole=True, app="notepad", identity="4312-1"), "not both"),
    (dict(whole=True, display=SECOND), "not both"),
    (dict(whole=True, vendor="fake", model="demo", key="", mode="dry-run"), "model service"),
])
def test_the_whole_desktop_is_one_choice(bridge, fields, words):
    w = bridge.start(**screen(**fields))
    assert w.finish() == 1
    assert words in w.texts("error")[0], w.texts("error")


@posix
def test_without_a_choice_the_primary_screen_is_shared_as_before(bridge, tmp_path):
    client, seen = argv_client(tmp_path)
    w = bridge.start(client=client, **screen())
    assert w.finish() == 0, w.events
    argv = json.loads(seen.read_text())
    assert "--display" not in argv and "--display-bounds" not in argv


@pytest.mark.parametrize("value", [
    2,
    "2",
    {"number": 2},
    {"number": 2, "bounds": [0, 0, 10, 10], "extra": 1},
    {"number": 0, "bounds": [0, 0, 10, 10]},
    {"number": 17, "bounds": [0, 0, 10, 10]},
    {"number": True, "bounds": [0, 0, 10, 10]},
    {"number": 2.0, "bounds": [0, 0, 10, 10]},
    {"number": 2, "bounds": [0, 0, 10]},
    {"number": 2, "bounds": [0, 0, 0, 10]},
    {"number": 2, "bounds": [0, 0, 10, -5]},
    {"number": 2, "bounds": [0.5, 0, 10, 10]},
    {"number": 2, "bounds": ["0", 0, 10, 10]},
    {"number": 2, "bounds": [0, 0, True, 10]},
    {"number": 2, "bounds": [2_000_000, 0, 10, 10]},
])
def test_a_malformed_display_is_refused(bridge, value):
    w = bridge.start(display=value, **screen())
    assert w.finish() == 1
    assert w.kinds() == ["error"], value
    assert "display" in w.texts("error")[0].lower()


@pytest.mark.parametrize("fields, words", [
    (dict(app="notepad", identity="4312-133700000000000000"), "one app or one display"),
    (dict(mode="background", app="notepad", identity="4312-133700000000000000"), "one app or one display"),
    (dict(vendor="fake", model="demo", key="", mode="dry-run"), "offline demo"),
    (dict(vendor="controls", model="local", key=""), "one app"),
])
def test_a_display_is_never_shared_with_an_app_or_where_one_app_is_needed(bridge, fields, words):
    w = bridge.start(display=SECOND, **screen(**fields))
    assert w.finish() == 1
    assert w.kinds() == ["error"]
    assert words in w.texts("error")[0], w.texts("error")


# The scripted model runs only in the offline demo, which never takes a
# display: this test feature lets the demo name one, so the real native
# client (--fake, one 1280x800 display) gets the flags.
DEMO_DISPLAY = """
from freefall_pc import hooks, request
def demo_display(value, req):
    request.check_display(value, dict(req, vendor="openai"))
hooks.registry().fields["display"] = demo_display
"""


def demo(bridge, tmp_path, value):
    feature = tmp_path / "demo_display.py"
    feature.write_text(DEMO_DISPLAY, encoding="utf-8")
    return bridge.start(features=[feature], display=value, scripts={"demo": 'done "Looked"\n'})


def test_a_display_that_is_not_connected_refuses_the_task(bridge, tmp_path):
    w = demo(bridge, tmp_path, SECOND)
    assert w.finish() == 1
    errors = w.texts("error")
    assert any("Display 2 is not connected" in e for e in errors), errors
    assert not w.commands(), "nothing reached the brain's commands"


def test_a_display_that_moved_since_it_was_chosen_refuses_the_task(bridge, tmp_path):
    w = demo(bridge, tmp_path, {"number": 1, "bounds": [0, 0, 1920, 1080]})
    assert w.finish() == 1
    assert any("displays changed" in e for e in w.texts("error")), w.texts("error")


def test_the_chosen_display_is_captured_with_its_region(bridge, tmp_path):
    w = demo(bridge, tmp_path, {"number": 1, "bounds": [0, 0, 1280, 800]})
    assert w.finish() == 0, (w.events, w.stderr)
    metas = [m["data"] for m in w.trace("to_brain", "media.frame.meta")]
    assert metas and all(m["display"] == 1 and m["region"] == [0, 0, 1280, 800] for m in metas), metas


# ---- Guide pointers on the display the frame came from (activity.py)

class Ctx:
    def __init__(self):
        self.state = {}
        self.session = None


def project(monkeypatch, frame, line, target):
    from freefall_pc import activity, events
    seen = []
    monkeypatch.setattr(events, "report", lambda kind, text="", **attrs: seen.append(dict(kind=kind, text=text, **attrs)))
    a = activity.Activity.__new__(activity.Activity)
    a.ctx, a.stale, a.frames = Ctx(), False, {7: frame}
    a.project({"type": "computer.commands", "data": {"cmds": [
        {"cmd_id": "c1", "line": line, "frame_seq": 7, "target": target}]}})
    return [e for e in seen if e["kind"] == "point"]


def test_a_pointer_on_display_2_at_a_negative_origin_is_in_its_physical_pixels(monkeypatch):
    # The issue's desk: display 2 is 1920 x 1080 physical pixels left of display 1.
    frame = {"seq": 7, "width": 1280, "height": 720, "display": 2, "scale": 1280 / 1920,
             "region": [-1920, 0, 1920, 1080]}
    points = project(monkeypatch, frame, 'point 640 360 "Middle"', {"x": 640, "y": 360, "display": 2})
    assert points == [{"kind": "point", "text": "Middle", "x": -960, "y": 540}]
    corner = project(monkeypatch, frame, 'point 0 0 "Corner"', {"x": 0, "y": 0, "display": 2})
    assert (corner[0]["x"], corner[0]["y"]) == (-1920, 0)


def test_a_frame_of_another_display_without_a_region_gets_no_pointer(monkeypatch):
    frame = {"seq": 7, "width": 1280, "height": 720, "display": 2, "scale": 1280 / 1920}
    assert project(monkeypatch, frame, 'point 640 360 "Middle"', {"x": 640, "y": 360, "display": 2}) == []


def test_the_primary_screen_pointer_is_unchanged(monkeypatch):
    frame = {"seq": 7, "width": 1280, "height": 720, "display": 1, "scale": 1280 / 1920}
    points = project(monkeypatch, frame, 'point 640 360 "Middle"', {"x": 640, "y": 360, "display": 1})
    assert (points[0]["x"], points[0]["y"]) == (960, 540)
