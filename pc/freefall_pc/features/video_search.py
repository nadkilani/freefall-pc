"""Find a moment in a video from a visual description (#16, pc/features/VideoSearch.cs).

Request field `video_search` (optional), only for a Background task in one app:

  {"what": "the settings dialog", "from": 0 or null, "to": 600 or null}
      search: read the player's position, duration and play state from its
      accessibility table, pause it, then sample frames in the range and
      refine around the earliest match; leave the video paused at the match,
      or put it back where it was (and playing, if it was) when nothing
      matched reliably
  {"seek": 190}
      jump: put the video at that time (the "Back to 3:10" control)

The search writes the task's lines itself (model_calls.Calls.planner). Every
seek is a normal step: `click X Y` on the player's own timeline and `press #N`
on its play button, through the brain's parser, the safety gate, the per-task
approval and the client's checks, like any model reply. Nothing here posts
input. The model is asked one question per sample, "is this in the frame?",
with the one frame the task's screen share already sends it, through
Metered.request, so the usage limit (#15) and Stop apply to every request.
Frames are never kept: only times, verdicts and one short reason.

Bounds: at most MAX_FRAMES model requests, MAX_FRAMES + 2 seeks, and
DEADLINE_S seconds, then the search ends with what it has.

Supported player: one whose accessibility table has a timeline slider and its
position and duration as m:ss text, in the slider's value ("0:24 of 10:00")
or as two text elements beside it. Built for the Windows 11 Media Player app
and not yet checked on a real PC.
"""
import re
import time

from freefall.commands import NORM1000, coordinate_space, quote
from freefall.elements import ElementStore
from freefall.types import Message

from freefall_pc import hooks, model_calls

MAX_FRAMES = 16      # model requests (one frame each) for one search
REFINE = 4           # of those, kept for refining around the earliest match
DEADLINE_S = 95.0    # the brain gives a task 120 s; leave time to put the video back
SETTLE_MS = 700      # after a seek, before the next frame
RESOLUTION_S = 1.0   # refine until the first match is known to within this
MAX_RANGE_S = 6 * 3600

_CLOCK = re.compile(r"(?<![\d:])(?:(\d{1,2}):)?(\d{1,2}):(\d{2})(?![\d:])")
_PAIR = re.compile(r"(\d{1,2}(?::\d{2}){1,2})\s*(?:/|of)\s*(\d{1,2}(?::\d{2}){1,2})")
_TIMELINE = re.compile(r"seek|position|progress|timeline|time|scrub", re.I)

JUDGE = ("You check one frame of a paused video. Answer on one line: yes, no or unsure, then a "
         "short reason of at most 12 words. Say yes only when the described thing is clearly "
         "visible in this frame.")


# ---- times

def parse_clock(text):
    """Seconds from "1:02:03", "2:03" or "0:24"; None when it is not one clock."""
    if not isinstance(text, str):
        return None
    m = _CLOCK.fullmatch(text.strip())
    if not m:
        return None
    h, mins, secs = int(m[1] or 0), int(m[2]), int(m[3])
    if secs >= 60 or (m[1] and mins >= 60):
        return None
    return h * 3600 + mins * 60 + secs


def clock(seconds):
    """0:24, 10:05, 1:02:03."""
    s = max(0, int(round(seconds)))
    h, rest = divmod(s, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


# ---- the player, from its accessibility table

class Player:
    def __init__(self, position, duration, slider, toggle=None, playing=None):
        self.position, self.duration, self.slider = position, duration, slider
        self.toggle, self.playing = toggle, playing   # the play/pause button's id; None: not known


def _texts(el):
    return [el.get(k) for k in ("title", "label", "value", "id") if el.get(k)]


def read_player(table):
    """The player's timeline from an ElementTable, or None when it cannot be read."""
    if table is None:
        return None
    sliders = [(n, el) for n, el in table.elements.items() if el["role"] == "slider" and el.get("enabled", True)]
    if not sliders:
        return None
    named = [s for s in sliders if any(_TIMELINE.search(t) for t in _texts(s[1]))]
    n, slider = max(named or sliders, key=lambda s: s[1]["w"])
    position = duration = None
    for t in _texts(slider):
        m = _PAIR.search(t)
        if m and parse_clock(m[1]) is not None and parse_clock(m[2]) is not None:
            position, duration = parse_clock(m[1]), parse_clock(m[2])
            break
    if duration is None:
        # Two clocks beside the slider: the left one is the position, the right one the duration.
        cy = slider["y"] + slider["h"] / 2
        clocks = []
        for el in table.elements.values():
            if el is slider:
                continue
            for t in _texts(el):
                m = _PAIR.search(t)
                if m:
                    clocks.append((abs(el["y"] + el["h"] / 2 - cy), el["x"], parse_clock(m[1])))
                    clocks.append((abs(el["y"] + el["h"] / 2 - cy), el["x"] + 1, parse_clock(m[2])))
                    break
                value = parse_clock(t)
                if value is not None:
                    clocks.append((abs(el["y"] + el["h"] / 2 - cy), el["x"], value))
                    break
        near = sorted(c for c in clocks if c[2] is not None and c[0] <= max(80, slider["h"] * 4))[:2]
        if len(near) == 2:
            left, right = sorted(near, key=lambda c: c[1])
            position, duration = left[2], right[2]
    if duration is None or position is None or duration <= 0 or not 0 <= position <= duration:
        return None
    toggle = playing = None
    for bn, el in table.elements.items():
        if el["role"] != "button":
            continue
        name = (el.get("title") or el.get("label") or "").strip().lower()
        if re.match(r"pause\b", name):
            toggle, playing = bn, True
            break
        if re.match(r"play\b", name):
            toggle, playing = bn, False
            break
    return Player(position, duration, {"n": n, **slider}, toggle, playing)


def seek_point(player, seconds, space, width, height):
    """Where on the timeline to click for `seconds`, in the model's coordinates."""
    s = player.slider
    frac = min(1.0, max(0.0, seconds / player.duration))
    x = s["x"] + 1 + frac * max(0, s["w"] - 3)
    y = s["y"] + s["h"] / 2
    if space == NORM1000:
        return round(x * 1000 / max(1, width)), round(y * 1000 / max(1, height))
    return round(x), round(y)


# ---- the search

def verdict_of(reply):
    """("yes"|"no"|"unsure", reason) from the model's one-line answer."""
    text = " ".join(str(reply).split())
    m = re.match(r"\W*(yes|no|unsure)\b[\s.,:;-]*(.*)", text, re.I)
    if not m:
        return "unsure", ""
    reason = re.sub(r"[\"\\]", "", m[2])[:120].strip()
    return m[1].lower(), reason


class Search:
    """Coarse samples over [start, end], then halving toward the earliest match."""

    def __init__(self, start, end, max_frames=MAX_FRAMES):
        self.start, self.end, self.max_frames = start, end, max_frames
        span = end - start
        n = max(2, min(max_frames - REFINE, int(span // RESOLUTION_S) + 1))
        self.coarse = [start + span * i / (n - 1) for i in range(n)]
        self.samples = {}     # seconds the player showed -> (verdict, reason)
        self.asked = set()    # times already sent to (the player may land a little off)

    def record(self, seconds, verdict, reason):
        self.samples[round(seconds, 1)] = (verdict, reason)

    def first(self, wanted):
        hits = sorted(t for t, (v, _) in self.samples.items() if v == wanted)
        return hits[0] if hits else None

    def next_time(self):
        """The next time to sample, or None when the search is over."""
        if len(self.samples) >= self.max_frames:
            return None
        for t in self.coarse:
            if round(t, 1) not in self.asked:
                return self.ask(t)
        hit = self.first("yes")
        if hit is None:
            return None
        # Before the earliest match, the latest sample that did not match.
        before = [t for t, (v, _) in self.samples.items() if t < hit and v != "yes"]
        low = max(before) if before else None
        if low is None or hit - low <= RESOLUTION_S or round((low + hit) / 2, 1) in self.asked:
            return None
        return self.ask((low + hit) / 2)

    def ask(self, seconds):
        self.asked.add(round(seconds, 1))
        return seconds

    def result(self):
        """(seconds, reason) of the earliest reliable match, or None."""
        hit = self.first("yes")
        return (hit, self.samples[hit][1]) if hit is not None else None


class Controller:
    """One task's video search: writes its lines turn by turn."""

    def __init__(self, ctx, spec):
        self.ctx, self.spec = ctx, spec
        self.store = ElementStore()
        self.started = time.perf_counter()
        self.turns = 0
        self.seeks = 0
        self.origin = None        # (position, playing) before the search
        self.player = None
        self.search = None
        self.intended = None
        self.over = False

    def table_message(self, data):
        try:
            self.store.receive(data)
        except ValueError:
            pass

    def seek(self, seconds, space, width, height):
        self.seeks += 1
        self.intended = seconds
        x, y = seek_point(self.player, seconds, space, width, height)
        return [f"click {x} {y}", f"wait {SETTLE_MS}"]

    def finish(self, lines, text):
        self.over = True
        return "\n".join(lines + ["done " + quote(text)]) + "\n"

    async def turn(self, model, images):
        """The lines for this turn ("" when stopping)."""
        if self.over or self.ctx.stopping:
            return ""
        self.turns += 1
        table = self.store.latest
        player = read_player(table)
        space = coordinate_space(model)
        width, height = (table.width, table.height) if table is not None else (1, 1)
        if self.turns == 1:
            if player is None:
                return self.finish(['say "I could not read this player\'s timeline, so I did not seek."'],
                                   "No timeline found. Nothing was changed.")
            self.player = player
            self.origin = (player.position, player.playing)
            if "seek" in self.spec:
                target = min(player.duration, max(0.0, float(self.spec["seek"])))
                lines = []
                if player.playing and player.toggle is not None:
                    lines.append(f"press #{player.toggle}")
                return self.finish(lines + self.seek(target, space, width, height), "Moved to " + clock(target) + ".")
            start = max(0.0, float(self.spec.get("from") or 0))
            end = min(float(player.duration), float(self.spec["to"]) if self.spec.get("to") is not None else player.duration)
            if end - start < 1:
                return self.finish([], "The time range is outside this video. Nothing was changed.")
            self.search = Search(start, end)
            # Said first, so a search that is stopped part way can still be put back.
            self.ctx.emit("video_start", "", start=player.position)
            lines = []
            if player.playing and player.toggle is not None:
                lines.append(f"press #{player.toggle}")      # pause, so each frame is the moment sampled
            return "\n".join(lines + self.seek(self.search.next_time(), space, width, height)) + "\n"
        if player is not None:
            self.player = player
        # The time of this frame: what the player says now, else where it was sent.
        at = player.position if player is not None else self.intended
        frame = list(images)[-1:] if images else []
        reply = []
        if frame:
            question = "Described thing: " + self.spec["what"] + "\nIs it visible in this frame?"
            async for delta in model.request([Message("system", JUDGE), Message("user", question)],
                                             images=frame, max_tokens=60):
                reply.append(str(delta))
        self.search.record(at, *verdict_of("".join(reply)))
        late = time.perf_counter() - self.started > DEADLINE_S or self.seeks >= MAX_FRAMES + 1
        nxt = None if late else self.search.next_time()
        if nxt is not None:
            return "\n".join(self.seek(nxt, space, width, height)) + "\n"
        found = self.search.result()
        if found is not None:
            t, reason = found
            lines = [] if abs(t - at) < 0.5 else self.seek(t, space, width, height)
            self.ctx.emit("video_moment", "Found at " + clock(t) + ".", found=True, at=t, start=self.origin[0],
                          reason=reason)
            return self.finish(lines, "Found at " + clock(t) + ". " + reason if reason else "Found at " + clock(t) + ".")
        start, playing = self.origin
        lines = self.seek(start, space, width, height)
        if playing and self.player.toggle is not None:
            lines.append(f"press #{self.player.toggle}")
        self.ctx.emit("video_moment", "No reliable match.", found=False, at=None, start=start, reason="")
        return self.finish(lines, "No reliable match. The video is back at " + clock(start) + ".")


def check_search(value, req):
    if not isinstance(value, dict):
        raise ValueError("The video search could not be read.")
    if req.get("mode") != "background" or not req.get("app") or req.get("vendor") in ("fake", "controls"):
        raise ValueError("Searching a video moves it, so it runs only in Background with one app.")
    if set(value) == {"seek"}:
        seek = value["seek"]
        if type(seek) not in (int, float) or not 0 <= seek <= MAX_RANGE_S:
            raise ValueError("The video search could not be read.")
        return
    if set(value) - {"what", "from", "to"} or not isinstance(value.get("what"), str):
        raise ValueError("The video search could not be read.")
    what = value["what"]
    if not what.strip() or len(what) > 300 or not what.isprintable():
        raise ValueError("Describe what to find in up to 300 characters.")
    start, end = value.get("from"), value.get("to")
    for v in (start, end):
        if v is not None and (type(v) not in (int, float) or not 0 <= v <= MAX_RANGE_S):
            raise ValueError("Enter the time range as minutes and seconds, like 1:30.")
    if start is not None and end is not None and end - start < 1:
        raise ValueError("End the time range after it starts.")


hooks.request_field("video_search", validate=check_search)


@hooks.on_config
def turns(cfg, req):
    if "video_search" in req:
        # One turn per sample, plus pausing and putting the video back.
        cfg.max_turns = max(cfg.max_turns, MAX_FRAMES + 3)


@hooks.on_start
def start(ctx):
    spec = ctx.request.get("video_search")
    if spec is None:
        return
    controller = ctx.state["video_search"] = Controller(ctx, spec)
    calls = model_calls.install(ctx)

    async def planner(model, messages, kw):
        text = await controller.turn(model, kw.get("images") or ())
        if text:
            yield text
    calls.planner = planner


@hooks.on_client_message("ax.elements")
def elements(ctx, event):
    controller = ctx.state.get("video_search")
    if controller is not None and isinstance(event.get("data"), dict):
        controller.table_message(event["data"])
