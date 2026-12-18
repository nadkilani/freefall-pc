"""Export one already validated, privacy-filtered Windows frame on UI request."""
import re

from freefall_pc import hooks
from freefall.providers import fake


def eligible(req):
    return (req.get("approved") is True and req.get("vendor") != "fake"
            and req.get("mode") in ("drive", "background"))


def validate(token, req):
    if (not eligible(req) or req.get("live") or not isinstance(token, str)
            or not re.fullmatch("[a-f0-9]{32}", token)):
        raise ValueError("Choose a real app or display and confirm the screenshot.")


hooks.request_field("screenshot", validate)


@hooks.on_core_config
def configure(cfg, req):
    if req.get("screenshot"):
        # Finish without planning any input or involving a hosted model.
        fake.SCRIPTS["snapshot"] = 'done "Screenshot requested"\n'
        cfg.provider = "fake:snapshot"
        cfg.decider = "local"
        cfg.dry_run = True


@hooks.on_start
def prepare(ctx):
    if ctx.request.get("screenshot"):
        ctx.state["snapshot"] = ctx.request["screenshot"]


@hooks.on_op("screenshot")
def request(ctx, msg):
    token = msg.get("id")
    if (eligible(ctx.request) and ctx.request.get("live") and not ctx.stopping
            and isinstance(token, str) and re.fullmatch("[a-f0-9]{32}", token)):
        ctx.state["snapshot"] = token


@hooks.on_client_message("media.frame.meta")
def capture(ctx, event):
    # The client sends the JPEG before metadata. The authenticated session
    # has already checked its dimensions and the privacy mask before insertion.
    if not ctx.state.get("snapshot") or ctx.stopping or not ctx.hub:
        return
    seq = event["data"].get("seq")
    for session in ctx.hub.sessions:
        if not session.owner or session.frames_held is not None:
            continue
        frame = session.ring.newest()
        if frame is None or type(seq) is not int or frame.seq != seq:
            continue
        token = ctx.state.pop("snapshot")
        if len(frame.jpeg) > 1500000:
            ctx.emit("screenshot", "The image exceeded the capture limit.", id=token)
        else:
            ctx.emit("screenshot", id=token, jpeg=frame.b64())
        return
