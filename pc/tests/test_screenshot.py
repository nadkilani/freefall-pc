from types import SimpleNamespace

import pytest

from freefall_pc.features import screenshot

TOKEN = "f" * 32
REQ = {"vendor": "controls", "mode": "background", "approved": True, "screenshot": TOKEN}


@pytest.mark.parametrize("change", [{"mode": "guide"}, {"mode": "dry-run"}, {"approved": False},
                                    {"vendor": "fake"}, {"live": {"provider": "fake"}}])
def test_refuse_ineligible_capture(change):
    with pytest.raises(ValueError):
        screenshot.validate(TOKEN, REQ | change)


def test_standalone_capture_uses_no_remote_planner():
    cfg = SimpleNamespace(provider="hosted", decider="hosted")
    screenshot.configure(cfg, REQ)
    assert (cfg.provider, cfg.decider, cfg.dry_run) == ("fake:snapshot", "local", True)
    assert screenshot.fake.SCRIPTS["snapshot"].startswith("done ")


def test_standalone_screenshot_never_installs_model_meter(monkeypatch):
    from freefall_pc.features import usage
    ctx = SimpleNamespace(request=REQ | {"vendor": "gemini", "mode": "drive"}, state={})
    monkeypatch.setattr(usage.model_calls, "install", lambda ctx: pytest.fail("meter installed"))
    usage.start(ctx)


def test_only_one_accepted_frame_and_no_held_or_stale_pixels():
    frame = SimpleNamespace(seq=8, jpeg=b"sample", b64=lambda: "c2FtcGxl")
    session = SimpleNamespace(ring=SimpleNamespace(newest=lambda: frame), owner=True, frames_held=None)
    received = []
    ctx = SimpleNamespace(request=REQ, hub=SimpleNamespace(sessions=[session]), stopping=False,
                          state={}, emit=lambda kind, **data: received.append((kind, data)))
    event = {"data": {"seq": 8}}
    screenshot.capture(ctx, event)
    screenshot.prepare(ctx)
    screenshot.capture(ctx, {"data": {"seq": 7}})
    for session.owner, session.frames_held, ctx.stopping in [(False, None, False), (True, "held", False),
                                                              (True, None, True)]:
        screenshot.capture(ctx, event)
    assert not received
    ctx.stopping = False
    screenshot.capture(ctx, event)
    screenshot.capture(ctx, event)
    assert received == [("screenshot", {"id": TOKEN, "jpeg": "c2FtcGxl"})]


def test_live_request_only_for_a_live_session():
    ctx = SimpleNamespace(request=REQ.copy(), stopping=False, state={})
    screenshot.request(ctx, {"id": TOKEN})
    assert not ctx.state
    ctx.request.update(live={"provider": "gemini-live"})
    screenshot.request(ctx, {"id": TOKEN})
    assert ctx.state["snapshot"] == TOKEN
