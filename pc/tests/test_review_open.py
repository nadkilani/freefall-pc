"""Approved opening of apps, folders and links (#18): the request field, the
client flag, the planner note and the hook that binds each `open` line to an
approval the person gave. The client's own rules and the exact-approval check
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


def test_a_target_the_person_named_and_approved_is_bound_to_its_line():
    ctx = make_ctx()
    event = commands('open "Notepad"', 'open "the Downloads folder"', "press enter")
    assert review_open.approve(ctx, event) is None  # changed in place (activity.run_hooks sends it on)
    cmds = event["data"]["cmds"]
    assert [c.get("open_approved") for c in cmds] == ["Notepad", "the Downloads folder", None]
    assert refusals(ctx) == []


def test_anything_else_is_refused_with_a_recoverable_code_and_never_reaches_the_client():
    ctx = make_ctx()
    event = review_open.approve(ctx, commands('open "cmd"', "press enter", 'open "https://example.com"'))
    assert [c["line"] for c in event["data"]["cmds"]] == ["press enter"]
    refused = refusals(ctx)
    assert [r["cmd_id"] for r in refused] == ["c0", "c2"]
    assert all(r["ok"] is False and r["error"].startswith("open_not_approved:") for r in refused)
    from freefall.server.dispatch import RECOVERY_HINTS
    assert "open_not_approved" in RECOVERY_HINTS


def test_a_batch_of_only_refused_opens_is_dropped():
    ctx = make_ctx()
    assert review_open.approve(ctx, commands('open "Paint"')) is hooks.DROP
    assert [r["cmd_id"] for r in refusals(ctx)] == ["c0"]


def test_the_brain_cannot_approve_an_open_itself():
    ctx = make_ctx(open_allowed=[])
    event = review_open.approve(ctx, commands('open "Paint"', "press enter", open_approved="Paint"))
    assert [c["line"] for c in event["data"]["cmds"]] == ["press enter"]
    assert "open_approved" not in event["data"]["cmds"][0]
    assert len(refusals(ctx)) == 1


def test_a_single_use_review_approves_that_one_open():
    """review.py binds the command the person allowed with reviewed_seq; nothing else does."""
    ctx = make_ctx(open_allowed=[])
    event = commands('open "Paint"')
    event["data"]["cmds"][0]["reviewed_seq"] = 3
    assert review_open.approve(ctx, event) is None
    assert event["data"]["cmds"][0]["open_approved"] == "Paint"
    assert refusals(ctx) == []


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


@pytest.mark.parametrize("value, error", [
    (["Paint"], "only what your request names"),
    (["a", "b", "c", "d", "e", "f"], "at most 5"),
    ("Notepad", "at most 5"),
    (["Note\npad"], "not a plain name"),
    ([""], "not a plain name"),
])
def test_open_allowed_must_be_a_short_list_of_what_the_request_names(value, error):
    req = dict(BACKGROUND, open_allowed=value)
    with pytest.raises(ValueError, match=error):
        hooks.registry().validate_fields(req)


@pytest.mark.parametrize("mode", ["guide", "dry-run"])
def test_open_allowed_needs_background(mode):
    with pytest.raises(ValueError, match="needs Background"):
        hooks.registry().validate_fields(dict(BACKGROUND, mode=mode))


def test_a_named_target_validates_with_the_spellings_the_app_sends():
    req = dict(BACKGROUND, task='Open the Downloads folder and https://www.example.com/ then "C:\\Users\\me"',
               open_allowed=["Downloads", "example.com", "C:\\Users\\me"])
    hooks.registry().validate_fields(req)


@pytest.mark.parametrize("changes, flag", [
    ({}, True),
    (dict(mode="guide", open_allowed=[]), False),
    (dict(mode="dry-run", open_allowed=[]), False),
    (dict(desktop=False), False),
])
def test_the_client_may_open_only_in_desktop_background(changes, flag):
    ctx = make_ctx(**changes)
    assert ("--open" in hooks.extra_client_args(ctx)) is flag
    note = review_open.planner_note(ctx)
    assert (note is not None) is flag
    if note:
        assert "Never open a shell, a script" in note and "FixtureApp" in note


def test_an_approved_name_never_approves_a_link_of_the_same_spelling():
    # The person approved the app Notepad. `open "https://notepad"` is a link they never named.
    ctx = make_ctx()
    assert review_open.approve(ctx, commands('open "https://notepad"', 'open "https://www.downloads/"')) is hooks.DROP
    assert [r["error"].split(":")[0] for r in refusals(ctx)] == ["open_not_approved"] * 2
    # And an approved link approves that link, with or without www and a final slash, not an app of that name.
    ctx = make_ctx(task="Open https://example.com/docs and read it", open_allowed=["https://example.com/docs"])
    event = commands('open "https://www.example.com/docs/"', 'open "example.com/docs"')
    assert review_open.approve(ctx, event) is event
    assert [c["line"] for c in event["data"]["cmds"]] == ['open "https://www.example.com/docs/"']
    assert event["data"]["cmds"][0]["open_approved"] == "https://www.example.com/docs/"


@pytest.mark.parametrize("bad", ["   ", "https://", "https://www./", "https:///"])
def test_empty_normalized_open_allowed_targets_are_rejected(bad):
    req = dict(desktop=True, mode="background", task="Open Notepad", open_allowed=[bad])
    with pytest.raises(ValueError, match="Freefall may open only what your request names"):
        hooks.registry().validate_fields(req)
