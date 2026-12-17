"""Single-use desktop review of one sensitive action (issue 1).

When the safety gate asks to confirm a step in Background, this worker does not
pass `confirm.request` to the native client (which declines every one). It
waits for the next accessibility table (at most 4 s), sends the UI a `review`
event with the step, up to five visible non-secret field values and the
screen region, and waits up to 45 s for the answer. Only the UI's own stdin
pipe can answer: a control line `{"op": "review", "id": <challenge>,
"approve": true|false}`. A challenge is a fresh random token, used once;
unknown, repeated and late answers are ignored, and no answer is a decline.
`dismiss` tells the UI to close the window.

An approved step is bound to the screen it was reviewed on: its command must
come back alone, with the same id, and is sent to the client with
`reviewed_seq`. The client re-reads that screen before acting and refuses
the step (`stale_target`) if the layout, a form value or the process changed.
Anything else stops the task: the step is never sent unbound.
"""
import asyncio
import secrets

from freefall_pc import events, hooks

ANSWER_S = 45   # the UI shows "expires in 45 seconds"
FRESH_S = 4     # wait for a table of the screen as it is now

# Open challenges of this worker: token -> future. One task per worker.
_pending = {}


def reply(packet):
    """An answer from the UI. Anything but a known, open challenge is ignored."""
    if not isinstance(packet, dict) or not isinstance(packet.get("id"), str):
        return
    future = _pending.pop(packet["id"], None)
    if future and not future.done():
        future.set_result(packet.get("approve") is True)


@hooks.on_op("review")
def answer(ctx, msg):
    reply(msg)


async def ask(ctx, summary, region):
    token = secrets.token_hex(24)
    future = _pending[token] = asyncio.get_running_loop().create_future()
    ctx.emit("review", summary, id=token, region=region)
    try:
        return await asyncio.wait_for(future, ANSWER_S)
    except asyncio.TimeoutError:
        return False
    finally:
        _pending.pop(token, None)
        ctx.emit("dismiss", id=token)


def _state(ctx):
    return ctx.state.setdefault("review", {"latest": None, "elements": [], "reviewed": {},
                                           "fresh": asyncio.Event()})


def _enabled(ctx):
    """The desktop app in Background: the only place a person can answer."""
    return ctx.request.get("desktop") is True and ctx.request.get("mode") == "background"


@hooks.on_client_message("ax.elements")
def observe(ctx, event):
    s = _state(ctx)
    data = event["data"]
    s["latest"] = data.get("frame_seq")
    if "elements" in data and data["elements"] is not None:
        s["elements"] = data["elements"]
    s["fresh"].set()


@hooks.on_brain_message("confirm.request")
async def review(ctx, event):
    if not _enabled(ctx):
        return None  # the client declines it
    try:
        data = event["data"]
        key = data["confirm_id"]
        hub = ctx.hub
        session = next((s for s in (hub.sessions if hub else ()) if s.owner and key in s.pending), None)
        if session is None:
            events.log("review: no authenticated session for a confirmation; stopping")
            ctx.stop()
            return hooks.DROP
        s = _state(ctx)
        approved = False
        try:
            s["fresh"].clear()
            await asyncio.wait_for(s["fresh"].wait(), FRESH_S)
            seq = s["latest"]
            frames = ctx.activity.frames if ctx.activity is not None else {}
            region = frames.get(seq, {}).get("region")
            fields = [str(el["value"])[:140] for el in s["elements"] if el.get("role") == "field"
                      and el.get("value") and not el.get("secure")]
            summary = data["summary"]
            if fields:
                summary += "\n\nVisible fields\n" + "\n".join(fields[:5])
            if region and len(summary) <= 4000 and data.get("cmd_id"):
                approved = await ask(ctx, summary, region)
                if approved:
                    s["reviewed"][data["cmd_id"]] = seq
        except asyncio.TimeoutError:
            pass
        session.resolve(key, approved)
        if not approved:
            ctx.emit("error", "Review cancelled or expired. The action was declined.")
        return hooks.DROP
    except Exception as exc:  # noqa: BLE001 - a safety hook never passes the request on by failing
        events.log("review failed: " + repr(exc)[:300])
        ctx.stop()
        return hooks.DROP


@hooks.on_brain_message("computer.commands")
def bind(ctx, event):
    """The approved step goes out alone, bound to the screen it was reviewed on."""
    reviewed = _state(ctx)["reviewed"]
    if not reviewed:
        return None
    cmds = event["data"].get("cmds") or []
    if len(cmds) != 1 or cmds[0].get("cmd_id") not in reviewed:
        events.log("review: the reviewed command changed; stopping")
        reviewed.clear()
        ctx.stop()
        return hooks.DROP
    cmds[0]["reviewed_seq"] = reviewed.pop(cmds[0]["cmd_id"])
    return event
