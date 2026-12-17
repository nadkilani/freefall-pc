"""The 0.4.0 worker features: single-use review (issue 1), pause on takeover
(issue 2), no summary after a stale step (issue 6) and the gesture preview
(issue 10). The hooks are called directly with a stand-in brain session; the
native side is tested in clients/core (session.rs) and on Windows by
pc/review_test.py (verify.ps1 -Fixture)."""
import asyncio
import json

import pytest

from freefall_pc import events, hooks
from freefall_pc.activity import Activity
from freefall_pc.context import TaskContext

hooks.load_features()  # into the real registry, before any test swaps it

from freefall_pc.features import gesture, pause, review  # noqa: E402

DESKTOP = dict(task="Click Send", vendor="controls", model="controls", desktop=True, mode="background",
               app="freefall-fixture", identity="1-2", approved=True)
REGION = [110.0, 120.0, 440.0, 200.0]


class Session:
    """The brain's session for one confirmation (freefall.server.session.Session)."""
    def __init__(self, key, owner=True):
        self.owner, self.pending, self.resolved = owner, {key: object()}, []

    def resolve(self, key, value):
        self.resolved.append((key, value))


class Hub:
    def __init__(self, *sessions):
        self.sessions = set(sessions)


class Frames:
    frames = {7: {"seq": 7, "region": REGION}}


@pytest.fixture
def emitted(monkeypatch):
    out = []
    monkeypatch.setattr(events, "report", lambda kind, text="", **attrs: out.append(dict(kind=kind, text=text, **attrs)))
    return out


def make_ctx(req=DESKTOP, owner=True):
    ctx = TaskContext(req, None)
    ctx.hub = Hub(Session("k1", owner))
    ctx.activity = Frames()
    return ctx


def confirm(cmd_id="c1"):
    return {"type": "confirm.request", "data": {"confirm_id": "k1", "cmd_id": cmd_id, "summary": "press #2 (button \"Send\")"}}


def table(seq=7, elements=None):
    data = {"table": "t1", "frame_seq": seq, "frame": [400, 200]}
    if elements is not None:
        data["elements"] = elements
    return {"type": "ax.elements", "data": data}


async def answer_when_asked(ctx, emitted, decide, fields=None):
    """Run the review hook; send a fresh table, then answer the challenge with `decide(id)`."""
    task = asyncio.ensure_future(review.review(ctx, confirm()))
    await asyncio.sleep(0)
    review.observe(ctx, table(elements=fields or []))
    for _ in range(100):
        asked = [e for e in emitted if e["kind"] == "review"]
        if asked:
            break
        await asyncio.sleep(0.01)
    decide(asked[0]["id"])
    return await task


def test_an_approved_step_is_bound_to_the_reviewed_screen(emitted):
    ctx = make_ctx()
    fields = [{"n": 1, "role": "field", "value": "recipient@example.test"},
              {"n": 2, "role": "field", "value": "hunter2", "secure": True}]

    async def go():
        result = await answer_when_asked(ctx, emitted, lambda token: review.reply({"id": token, "approve": True}), fields)
        assert result is hooks.DROP  # the client never sees the confirmation
        asked = next(e for e in emitted if e["kind"] == "review")
        assert asked["region"] == REGION
        assert "recipient@example.test" in asked["text"] and "hunter2" not in asked["text"]
        assert [e["kind"] for e in emitted][-1] == "dismiss"
        (session,) = ctx.hub.sessions
        assert session.resolved == [("k1", True)]
        # The approved command goes out alone, with the screen it was reviewed on, once.
        cmds = {"type": "computer.commands", "data": {"cmds": [{"cmd_id": "c1", "line": "press #2"}]}}
        bound = review.bind(ctx, cmds)
        assert bound["data"]["cmds"][0]["reviewed_seq"] == 7
        assert review.bind(ctx, {"type": "computer.commands", "data": {"cmds": [{"cmd_id": "c2", "line": "press #3"}]}}) is None
    asyncio.run(go())
    assert not ctx.stopping


@pytest.mark.parametrize("decision", ["decline", "wrong id", "not a bool", "repeat"])
def test_anything_but_one_yes_declines(emitted, decision, monkeypatch):
    monkeypatch.setattr(review, "ANSWER_S", 0.3)
    ctx = make_ctx()

    def decide(token):
        if decision == "decline":
            review.reply({"id": token, "approve": False})
            review.reply({"id": token, "approve": True})  # a repeated answer is ignored
        elif decision == "wrong id":
            review.reply({"id": "wrong", "approve": True})
        elif decision == "not a bool":
            review.reply({"id": token, "approve": "true"})
        else:
            review.reply({"id": token, "approve": False})
            review.answer(ctx, {"op": "review", "id": token, "approve": True})

    async def go():
        assert await answer_when_asked(ctx, emitted, decide) is hooks.DROP
    asyncio.run(go())
    (session,) = ctx.hub.sessions
    assert session.resolved == [("k1", False)]
    assert any(e["kind"] == "error" and "declined" in e["text"] for e in emitted)
    assert review._pending == {}


def test_no_fresh_screen_or_region_declines_without_asking(emitted, monkeypatch):
    monkeypatch.setattr(review, "FRESH_S", 0.05)
    ctx = make_ctx()
    assert asyncio.run(review.review(ctx, confirm())) is hooks.DROP
    (session,) = ctx.hub.sessions
    assert session.resolved == [("k1", False)]
    assert not any(e["kind"] == "review" for e in emitted)


def test_a_changed_batch_after_approval_stops_the_task(emitted):
    ctx = make_ctx()
    review._state(ctx)["reviewed"]["c1"] = 7
    batch = {"type": "computer.commands", "data": {"cmds": [{"cmd_id": "c1", "line": "press #2"},
                                                            {"cmd_id": "c2", "line": "press #3"}]}}
    assert review.bind(ctx, batch) is hooks.DROP
    assert ctx.stopping


def test_review_needs_the_desktop_in_background_and_an_owner_session(emitted):
    for req in (DESKTOP | {"desktop": False}, DESKTOP | {"mode": "guide"}):
        assert asyncio.run(review.review(make_ctx(req), confirm())) is None  # the client declines it
    ctx = make_ctx(owner=False)
    assert asyncio.run(review.review(ctx, confirm())) is hooks.DROP
    assert ctx.stopping


def test_takeover_pauses_and_escape_stops(emitted):
    ctx = make_ctx()
    pause.remember(ctx, {"type": "computer.commands", "data": {"cmds": [
        {"cmd_id": "a", "line": 'type #1 "hello"'}, {"cmd_id": "b", "line": "wait 100"},
        {"cmd_id": "c", "line": "press #2"}]}})
    pause.acknowledged(ctx, {"type": "computer.command.results", "data": {"results": [
        {"cmd_id": "a", "ok": True}, {"cmd_id": "b", "ok": True}, {"cmd_id": "c", "ok": False}]}})
    pause.taken_over(ctx, {"type": "computer.input.nack", "data": {"scope": "user-input", "cmd_ids": []}})
    pause.taken_over(ctx, {"type": "computer.input.nack", "data": {"scope": "escape", "cmd_ids": []}})
    assert [(e["kind"], e["text"]) for e in emitted] == [("completed", 'type #1 "hello"'), ("paused", ""), ("stopped", "")]


def test_no_summary_after_a_stale_step(emitted):
    class Ws:
        request = None

        async def close(self):
            pass

        async def send(self, msg):
            pass
    ctx = make_ctx()
    activity = Activity(Ws(), ctx)
    done = {"type": "task.updated", "data": {"task_id": 1, "state": "done", "notes": ["Sent"]}}
    activity.project(done)
    assert [e["kind"] for e in emitted] == ["summary"]
    activity.observe_client({"type": "computer.command.results", "data": {"results": [
        {"cmd_id": "c1", "ok": False, "error": "stale_target"}]}})
    activity.project(json.loads(json.dumps(done)))
    assert [e["kind"] for e in emitted] == ["summary"]


def test_the_gesture_preview(emitted, monkeypatch):
    slept = []

    async def sleep(s):
        slept.append(s)
    monkeypatch.setattr(gesture.asyncio, "sleep", sleep)
    cmds = {"type": "computer.commands", "data": {"cmds": [{"cmd_id": "1", "line": "click 10 10"},
                                                           {"cmd_id": "2", "line": 'type "x"'}]}}
    assert asyncio.run(gesture.preview(make_ctx(DESKTOP | {"gesture": 0}), cmds)) is None
    assert emitted == [] and slept == []
    assert asyncio.run(gesture.preview(make_ctx(DESKTOP | {"gesture": 42}), cmds)) is None
    assert [(e["kind"], e["text"]) for e in emitted] == [("preview", "click 10 10")] and slept == [.8]
