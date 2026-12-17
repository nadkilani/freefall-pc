"""Opening apps, folders and links (#18) as the original does: through the
normal gate in Background and Drive, with no list of names and no limit; only
shells, scripts and other kinds of link are refused. The client flag, the
planner note and the hook that binds each `open` line to its target. The client's own rules and the exact-approval check
are tested in clients/core (open.rs, tests/open_session.rs).
pc/freefall_pc/features/review_open.py, pc/features/OpenApproval.cs."""
import json

import pytest

from freefall_pc import hooks
from freefall_pc.context import TaskContext

hooks.load_features()  # into the real registry, before any test swaps it

from freefall_pc.features import review_open  # noqa: E402

BACKGROUND = dict(task="Open Notepad and the Downloads folder, then type hello", vendor="controls",
                  model="controls", desktop=True, mode="background", app="FixtureApp",
                  identity="4312-133700000000000000", open_allowed=["Notepad", "Downloads"])


class Activity:
    def __init__(self):
        self.sent = []

    def inject(self, msg):
        self.sent.append(json.loads(msg))


def make_ctx(**changes):
    req = dict(BACKGROUND)
    req.update(changes)
    ctx = TaskContext(req, None)
    ctx.activity = Activity()
    return ctx


def commands(*lines, **extra):
    cmds = []
    for i, line in enumerate(lines):
        cmd = {"cmd_id": f"c{i}", "line": line, "seq": 3}
        cmd.update(extra)
        cmds.append(cmd)
    return {"type": "computer.commands", "data": {"cmds": cmds}}


def refusals(ctx):
    return [r for m in ctx.activity.sent if m["type"] == "computer.command.results" for r in m["data"]["results"]]


def test_every_open_in_an_acting_mode_is_bound_to_its_line():
    ctx = make_ctx(open_allowed=[])
    lines = ['open "Notepad"', 'open "the Downloads folder"', 'open "Paint"', 'open "https://example.com"',
             'open "http://intranet.example"', 'open "mailto:sam@example.com"', 'open "C:\\Users\\me\\Reports"',
             'open "a"', 'open "b"', 'open "c"', 'open "d"', 'open "e"', 'open "f"', "press enter"]
    event = commands(*lines)
    assert review_open.approve(ctx, event) is None  # changed in place (activity.run_hooks sends it on)
    cmds = event["data"]["cmds"]
    assert [c.get("open_approved") for c in cmds][:6] == ["Notepad", "the Downloads folder", "Paint",
                                                          "https://example.com", "http://intranet.example",
                                                          "mailto:sam@example.com"]
    assert all(c.get("open_approved") for c in cmds[:-1]) and "open_approved" not in cmds[-1]
    assert refusals(ctx) == []


@pytest.mark.parametrize("target", ["cmd", "cmd.exe", "C:\\Windows\\System32\\cmd.exe", "powershell", "pwsh",
                                    "wscript", "mshta", "run.bat", "C:\\x\\setup.ps1", "a.vbs"])
def test_shells_scripts_and_other_links_are_refused_and_never_reach_the_client(target):
    ctx = make_ctx(mode="drive", app="", identity="")
    event = review_open.approve(ctx, commands("press enter", f'open "{target}"'))
    assert [c["line"] for c in event["data"]["cmds"]] == ["press enter"]
    refused = refusals(ctx)
    assert [r["cmd_id"] for r in refused] == ["c1"]
    assert refused[0]["ok"] is False and refused[0]["error"].startswith(("open_refused:", "open_scheme_refused:"))


def test_a_batch_of_only_refused_opens_is_dropped():
    ctx = make_ctx()
    assert review_open.approve(ctx, commands('open "powershell"')) is hooks.DROP
    assert [r["cmd_id"] for r in refusals(ctx)] == ["c0"]


def test_the_brain_cannot_choose_what_is_bound():
    ctx = make_ctx()
    event = commands('open "Paint"', "press enter", open_approved="Notepad")
    assert review_open.approve(ctx, event) is None
    assert event["data"]["cmds"][0]["open_approved"] == "Paint"
    assert "open_approved" not in event["data"]["cmds"][1]


@pytest.mark.parametrize("changes", [dict(mode="guide", open_allowed=[]), dict(mode="dry-run", open_allowed=[])])
def test_guide_and_dry_run_pass_the_line_on_unapproved(changes):
    """The client plans it there and opens nothing (open_session.rs)."""
    ctx = make_ctx(**changes)
    event = commands('open "Paint"', open_approved="Paint")
    assert review_open.approve(ctx, event) is None
    assert "open_approved" not in event["data"]["cmds"][0]
    assert refusals(ctx) == []


def test_a_broken_event_stops_the_task_and_drops_it():
    ctx = make_ctx()
    assert review_open.approve(ctx, {"type": "computer.commands", "data": None}) is hooks.DROP
    assert ctx.stopping


def test_open_allowed_from_an_older_app_is_accepted_and_ignored():
    for value in ([], ["Paint"], ["a", "b", "c", "d", "e", "f"]):
        hooks.registry().validate_fields(dict(BACKGROUND, open_allowed=value, mode="guide"))
    with pytest.raises(ValueError):
        hooks.registry().validate_fields(dict(BACKGROUND, open_allowed="Notepad"))


@pytest.mark.parametrize("changes, flag", [
    ({}, True),
    (dict(mode="drive"), True),
    (dict(mode="guide", open_allowed=[]), False),
    (dict(mode="dry-run", open_allowed=[]), False),
    (dict(desktop=False), False),
])
def test_the_client_may_open_in_background_and_drive(changes, flag):
    ctx = make_ctx(**changes)
    assert ("--open" in hooks.extra_client_args(ctx)) is flag
    note = review_open.planner_note(ctx)
    assert (note is not None) is flag
    if note:
        assert "Never open a shell, a script" in note and "mailto" in note
        assert ("FixtureApp" in note) is (ctx.request["mode"] == "background")
