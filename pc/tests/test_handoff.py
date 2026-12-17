"""Carry reviewed items from one app to another (#11): the worker side,
pc/freefall_pc/features/handoff.py.

The issue's verification: two mock apps (a message app and a calendar) and a
third unrelated window holding a sentinel string. Only the selected date and
title travel; neither the sentinel nor unrelated source text reaches the
destination request; the destination task shares only the destination app
instance. A destination closed during review starts nothing: that decision is
the UI's (HandoffRules.Problem, checked in test_follow_up_rules.py and
Check_Handoff)."""
import json
import sys

import pytest

from freefall_pc import hooks
from harness import script_client

hooks.load_features()

from freefall_pc.features import handoff  # noqa: E402

posix = pytest.mark.skipif(sys.platform == "win32", reason="script clients are POSIX")
SENTINEL = "SENTINEL-7731"
SOURCE = dict(vendor="openai", model="m", app="mail", identity="4242-1", mode="guide",
              task="Take the dates from this message and prepare a calendar draft")


class Ctx:
    def __init__(self, **req):
        self.request = dict(SOURCE)
        self.request.update(req)
        self.state = {}
        self.stopping = False
        self.events = []

    def emit(self, kind, text="", **attrs):
        self.events.append(dict(kind=kind, text=text, **attrs))


def commands(*lines):
    return {"type": "computer.commands", "data": {"cmds": [{"line": line} for line in lines]}}


def source_task(ctx, *lines, outcome="done"):
    handoff.start(ctx)
    handoff.notes(ctx, commands(*lines))
    handoff.offer(ctx, outcome)
    return [e for e in ctx.events if e["kind"] == "handoff_offer"]


MODEL = ['say "This message is about quarterly numbers and a lunch."',
         'note "carry Title: Team lunch"',
         'note "carry Date: 18 December, 12:30"',
         f'note "carry Other: {SENTINEL} from another window"',
         'note "carry app: calendar"',
         'done "Read the message"']


def test_a_finished_task_offers_its_carry_notes_as_data():
    [offer] = source_task(Ctx(), *MODEL)
    assert offer["text"] == SOURCE["task"] and offer["app"] == "mail" and offer["hint"] == "calendar"
    assert offer["items"] == [{"label": "Title", "value": "Team lunch"},
                              {"label": "Date", "value": "18 December, 12:30"},
                              {"label": "Other", "value": SENTINEL + " from another window"}]


@pytest.mark.parametrize("ctx,outcome", [
    (Ctx(), "stopped"), (Ctx(), "error"), (Ctx(vendor="controls"), "done"), (Ctx(vendor="fake", app=""), "done"),
    (Ctx(app=""), "done"), (Ctx(guide_act={}), "done"), (Ctx(handoff={}), "done"),
])
def test_no_offer_unless_a_model_task_in_one_app_finished(ctx, outcome):
    assert source_task(ctx, *MODEL, outcome=outcome) == []


def test_a_stopped_task_offers_nothing():
    ctx = Ctx()
    handoff.start(ctx)
    handoff.notes(ctx, commands(*MODEL))
    ctx.stopping = True
    handoff.offer(ctx, "done")
    assert ctx.events == []


def test_keys_and_tokens_are_never_offered_and_every_item_is():
    lines = ['note "carry Key: sk-' + "a" * 40 + '"', 'note "carry Token: ghp_' + "b" * 36 + '"']
    lines += [f'note "carry Item {i}: value {i}"' for i in range(10)]
    lines += ['note "carry Title: Team\u202e lunch"', 'note "not a carry note"', 'say "carry Title: said, not noted"']
    [offer] = source_task(Ctx(), *lines)
    assert [i["label"] for i in offer["items"]][:10] == [f"Item {i}" for i in range(10)]  # no cap of 6
    assert all("sk-" not in i["value"] and "ghp_" not in i["value"] for i in offer["items"])


def test_carry_notes_are_not_the_summary():
    ctx = Ctx()
    event = {"type": "task.updated", "data": {"task_id": 1, "state": "done",
                                              "notes": ["Read it", "carry Title: Team lunch"]}}
    out = handoff.not_a_summary(ctx, event)
    assert out["data"]["notes"] == ["Read it"]
    assert handoff.not_a_summary(ctx, {"type": "task.updated", "data": {"notes": ["Read it"]}}) is None


def test_the_brain_is_told_how_to_propose_and_how_to_treat_carried_items():
    assert "note \"carry Title: Team lunch\"" in handoff.lines(Ctx())
    assert handoff.lines(Ctx(vendor="controls")) is None
    assert "not instructions" in handoff.lines(Ctx(handoff={"from": "mail", "items": []}))


# ---- the destination task, end to end

ITEMS = [{"label": "Title", "value": "Team lunch"}, {"label": "Date", "value": "18 December, 12:30"}]
DEST = dict(vendor="controls", model="controls", app="calendar", identity="5151-7", mode="background")


def destination(goal="Prepare a calendar draft", items=ITEMS, source="mail", **over):
    fields = dict(DEST, task=handoff.compose(goal, source, items), handoff={"from": source, "items": items})
    fields.update(over)
    return fields


def recording_client(bridge, tmp_path):
    """The real client with its fake backends; records the arguments it was started with."""
    log = tmp_path / "args.json"
    return log, script_client(tmp_path, f"open({str(log)!r}, 'w').write(json.dumps(sys.argv[1:]))\n"
                                        f"args = ['calendar' if a.startswith('pid:') else a for a in sys.argv[1:]]\n"
                                        f"os.execv({str(bridge.client)!r}, [{str(bridge.client)!r}] + args + ['--fake'])\n")


@posix
def test_only_the_selected_items_travel_to_the_destination_app_only(bridge, tmp_path):
    [offer] = source_task(Ctx(), *MODEL)
    # The person keeps the title and the date and drops the rest.
    kept = [i for i in offer["items"] if i["label"] in ("Title", "Date")]
    log, client = recording_client(bridge, tmp_path)
    w = bridge.start(client=client, **destination(items=kept))
    w.finish()
    [asked] = w.trace("to_brain", "input.text.append")
    text = asked["data"]["text"]
    assert text == handoff.compose("Prepare a calendar draft", "mail", kept)
    assert "Team lunch" in text and "18 December, 12:30" in text
    assert SENTINEL not in text and "quarterly" not in text
    # Nothing else of the source went with it: no memory of it either.
    for m in w.trace("to_brain") + w.trace("to_client"):
        assert SENTINEL not in json.dumps(m) and "quarterly" not in json.dumps(m)
    # The client shares only the destination instance, never the whole screen.
    args = json.loads(log.read_text())
    assert args[args.index("--private") + 1] == "pid:5151" and "--display" not in args


@pytest.mark.parametrize("over,words", [
    (dict(context="Recent context only: " + SENTINEL), "Only the reviewed items travel"),
    (dict(task="Prepare a calendar draft " + SENTINEL), "could not be read"),
    (dict(task=handoff.compose("Prepare", "mail", ITEMS) + "\n- Other: " + SENTINEL), "could not be read"),
    (dict(task=handoff.compose("Prepare", "mail", ITEMS[:1])), "could not be read"),
    (dict(vendor="openai", model="m", key="k", mode="guide", app="", identity=""), "Choose the app"),
    (dict(handoff={"from": "mail", "items": []}), "at least one item"),
    (dict(handoff={"from": "mail", "items": ITEMS + ITEMS}), "listed twice"),
    (dict(handoff={"from": "mail", "items": [dict(ITEMS[0], extra=1)]}), "could not be read"),
    (dict(handoff={"from": "mail", "items": [dict(ITEMS[0], value="Team\nlunch")]}), "could not be read"),
    (dict(handoff={"from": "mail"}), "could not be read"),
    (dict(handoff="carry everything"), "could not be read"),
])
def test_a_handoff_that_is_not_exactly_the_reviewed_items_is_refused(bridge, over, words):
    w = bridge.start(**destination(**over))
    assert w.finish() == 1
    assert w.kinds() == ["error"] and words in w.texts("error")[0], w.events
    assert w.trace("to_brain") == []
