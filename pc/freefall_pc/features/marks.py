"""Guide marks (#12): circles, boxes and numbered steps the desktop app draws
over the shared app, and the written answer as a reply.

With the request field `marks` (Guide only) the native client starts with
`--marks` and advertises `draw.marks`, so the brain plans only the marks
subset (freefall.draw.MARK_VERBS). The client draws nothing: it acknowledges
the lines without input. This hook reads each line the brain sends, checks
it again and tells the UI, in the frame's own pixels:

    mark_frame  seq width height region display   (a frame the model may mark;
                                                   region in physical screen pixels)
    mark        op=add shape=circle|box|step x y w h [n] [id] [keep], text = label
                (a step is a point, w = h = 0, unless the brain sent the
                rectangle of the control under it: the command's `rect`)
    mark        op=erase id | op=erase seq x y w h | op=clear
    reply       the written answer (plain text)

The UI maps frame pixels to the screen (pc/features/MarkGeometry.cs). A mark
on a frame the worker no longer keeps (Activity.frames, the last 16) is
dropped, never guessed. The control op `marks` tells the brain the user
cleared or dismissed marks (`draw.event`)."""
import re

from freefall import draw
from freefall.commands import Command, parse_line

from freefall_pc import hooks

MAX_LABEL = 60       # a label is 1-5 words; the UI shows one short line
MAX_ANSWER = 4000    # draw.MAX_ANSWER
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069]")


def check(value, req):
    if type(value) is not bool:
        raise ValueError("Marks are on or off.")
    if value and req.get("mode") != "guide":
        raise ValueError("Jump Master draws marks only in Guide.")


hooks.request_field("marks", validate=check)


def enabled(ctx):
    return ctx.request.get("marks") is True and ctx.request.get("mode") == "guide"


@hooks.on_start
def start(ctx):
    # The UI draws these itself: no `point` ring on a circle's centre as well.
    ctx.state["ui_draws"] = draw.MARK_VERBS if enabled(ctx) else frozenset()


@hooks.client_args
def client_flags(ctx):
    return ["--marks"] if enabled(ctx) else []


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) < 1e7


def frame_region(data):
    """The frame's place on screen in physical pixels, or None. A full-screen
    frame has no region: it is display 1 from its origin (as for `point`)."""
    w, h, scale = data.get("width"), data.get("height"), data.get("scale")
    if type(w) is not int or type(h) is not int or w <= 0 or h <= 0:
        return None
    region = data.get("region")
    if region is None:
        if data.get("display") != 1 or not _num(scale) or scale <= 0:
            return None
        region = [0, 0, w / scale, h / scale]
    if not (isinstance(region, list) and len(region) == 4 and all(_num(v) for v in region)):
        return None
    if region[2] <= 0 or region[3] <= 0:
        return None
    return [float(v) for v in region]


@hooks.on_client_message("media.frame.meta")
def frame(ctx, event):
    if not enabled(ctx):
        return None
    try:
        data = event["data"]
        region = frame_region(data)
        if region is not None and type(data.get("seq")) is int:
            ctx.emit("mark_frame", "", seq=data["seq"], width=data["width"], height=data["height"],
                     region=region, display=data.get("display"))
    except Exception:  # noqa: BLE001 - a mark is never worth ending the task
        pass
    return None


def plain(text, limit):
    """Model text as one plain string: no control or direction characters,
    links reduced to their words, at most `limit` characters."""
    text = _CONTROL.sub("", draw.strip_links(text.replace("\r\n", "\n").replace("\t", " ")))
    return text.strip()[:limit]


def step_rect(rect, x, y, width, height):
    """The command's `rect` (the control a step points at, frame pixels) as
    (x, y, w, h), or None: four whole numbers, a positive size, inside the
    frame, holding the step's point. Anything else keeps the ring."""
    if not isinstance(rect, list) or len(rect) != 4 or not all(type(v) is int for v in rect):
        return None
    rx, ry, rw, rh = rect
    if rw <= 0 or rh <= 0 or rx < 0 or ry < 0 or rx + rw > width or ry + rh > height:
        return None
    if not (rx <= x <= rx + rw and ry <= y <= ry + rh):
        return None
    return rx, ry, rw, rh


def mark_event(cmd, seq, rect=None):
    """The UI event for one checked draw line, or None to drop it. `rect`:
    a checked step_rect for a step."""
    a, verb = cmd.args, cmd.verb
    if verb == "clear":
        return dict(op="clear")
    if verb == "erase":
        if "id" in a:
            return dict(op="erase", id=a["id"])
        return dict(op="erase", seq=seq, x=a["x"], y=a["y"], w=a["w"], h=a["h"])
    label = plain(a.get("label", ""), MAX_LABEL).replace("\n", " ")
    if draw.asks_for_secret(label):
        return None
    out = dict(op="add", seq=seq, label=label, keep=bool(a.get("keep")))
    if "id" in a:
        out["id"] = a["id"]
    if verb in ("box", "highlight"):
        out.update(shape="box", x=a["x"], y=a["y"], w=a["w"], h=a["h"])
    elif verb == "circle":
        r = a["r"]
        out.update(shape="circle", x=a["x"] - r, y=a["y"] - r, w=2 * r, h=2 * r)
    elif verb == "step":
        if rect is not None:
            out.update(shape="step", n=a["n"], x=rect[0], y=rect[1], w=rect[2], h=rect[3])
        else:
            out.update(shape="step", n=a["n"], x=a["x"], y=a["y"], w=0, h=0)
    else:
        return None
    return out


@hooks.on_brain_message("computer.commands")
def commands(ctx, event):
    if not enabled(ctx) or ctx.activity is None:
        return None
    try:
        frames = ctx.activity.frames
        for wire in event["data"].get("cmds", []):
            line = wire.get("line")
            if not isinstance(line, str) or line.split(" ", 1)[0] not in draw.MARK_VERBS:
                continue
            seq = wire.get("frame_seq")
            meta = frames.get(seq)
            if meta is None or frame_region(meta) is None:
                continue  # an older frame than the worker keeps, or one it cannot place: drop
            cmd = parse_line(line, width=meta["width"], height=meta["height"])
            if not isinstance(cmd, Command) or draw.mark_refusal(cmd) is not None:
                continue
            if cmd.verb == "answer":
                text = plain(cmd.args.get("text", ""), MAX_ANSWER)
                if text and not draw.asks_for_secret(text):
                    ctx.emit("reply", text)
                continue
            rect = None
            if cmd.verb == "step":
                rect = step_rect(wire.get("rect"), cmd.args["x"], cmd.args["y"], meta["width"], meta["height"])
            out = mark_event(cmd, seq, rect)
            if out is not None:
                label = out.pop("label", "")
                ctx.emit("mark", label, **out)
    except Exception:  # noqa: BLE001 - a mark is never worth ending the task
        pass
    return None


@hooks.on_op("marks")
def user_marks(ctx, msg):
    """The user cleared (`event: cleared`) or dismissed (`event: dismissed`,
    `ids`) marks: the brain hears it as a draw.event, so it does not draw
    them again unasked."""
    kind = msg.get("event")
    ids = msg.get("ids") or []
    if kind not in ("cleared", "dismissed") or not isinstance(ids, list) or len(ids) > 32:
        raise ValueError("bad marks event")
    if not all(isinstance(i, str) and draw._ID.fullmatch(i) for i in ids):
        raise ValueError("bad mark id")
    if kind == "dismissed" and not ids:
        return
    ctx.send_to_brain("draw.event", {"kind": kind, "ids": ids, "by": "user"})
