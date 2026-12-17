"""From a Guide pointer to one confirmed action (issue 9, pc/features/GuideAct.cs).

Guide side. In a Guide task in one app, each `point #N` line the brain sends
names an entry of an element table the client sent. This hook finds that entry
and tells the UI what Guide pointed at, as data:

  worker to UI  `guide_target`  text: the control's name; `role`,
                `automation_id` (the UI Automation id, "" when the app gives
                none), `state` ("on", "off", "mixed" or null when the client
                does not report one), `rect` (frame pixels), `frame`
                ([width, height]) and `region` (the shared app's screen
                region, physical pixels)

Guide stays read-only: this only reads what passes and sends nothing to the
client. The UI keeps the newest pointers as the suggestion and expires it when
the app instance, its window or the scope changes.

Act side. The request field `guide_act` runs one step on that control as a
new Background task, approved like any task:

  {"role", "name", "automation_id", "want": "on" | "off" | "press",
   "state", "rect", "frame", "region"}

The task text must be `act_text(spec)`, what the approval showed. No model is
asked: a planner (model_calls.Calls.planner) writes the lines, and a guard
refuses every model request. Its lines still go through the brain's parser,
the safety gate, the review of sensitive steps and the client's checks.

1. On the first fresh screen, the window must have the size and place it had
   when Guide pointed, and the control (same role, name and id) must be there.
   Several that fit: the one at the place Guide pointed; otherwise it asks
   which one (the clarifying question of features/question.py).
2. Already in the wanted state: it says so and presses nothing.
3. Otherwise one `press #N`. On the next fresh screen it reads the control
   again and says whether it is now in the wanted state.

At most one press per task, on exactly the table entry the planner chose: the
wire guard below drops anything else and stops the task. The person returns
to Guide afterwards (the UI sets the mode back).

  worker to UI  `guide_act`  text: the outcome; `outcome` "done", "already",
                "missing", "moved", "unknown", "unconfirmed" or "stopped";
                `verified` true when the fresh screen shows the wanted state
"""
import asyncio
import re

from freefall.commands import quote
from freefall.elements import ElementStore, element_name, element_role, parse_table

from freefall_pc import events, hooks, model_calls

# Roles Jump Master acts on, and what may be asked of each.
WANTS = {"checkbox": ("on", "off"), "switch": ("on", "off"), "radio": ("on",),
         "radiobutton": ("on",), "button": ("press",)}
ON = {"on", "1", "true", "checked", "selected"}
OFF = {"off", "0", "false", "unchecked", "not selected"}
MIXED = {"mixed", "2", "indeterminate"}
MAX_NAME = 80
MAX_ID = 200
MAX_TABLES = 6
MOVE_PX = 4          # a window that moved or grew by more than this is another layout
TABLE_WAIT_S = 2.0   # for the table of a fresh screen
SETTLE_MS = 500
KEYS = {"role", "name", "automation_id", "want", "state", "rect", "frame", "region"}
QUIET = {"say", "done", "wait", "release", "note", "task"}
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069]")


def state_of(el):
    """"on", "off", "mixed" or None (the client did not say)."""
    value = el.get("value")
    if not isinstance(value, str):
        return None
    v = value.strip().casefold()
    return "on" if v in ON else "off" if v in OFF else "mixed" if v in MIXED else None


def role_of(el):
    return element_role(el).replace(" ", "")


def clean(text, limit):
    return " ".join(_CONTROL.sub(" ", str(text or "")).split())[:limit]


def name_of(el):
    return clean(element_name(el), MAX_NAME)


def act_text(spec):
    """The task text the approval showed for this step."""
    name, want, role = spec["name"], spec["want"], spec["role"]
    if want == "press":
        return "Press " + role + " " + quote(name)
    return "Turn " + want + " " + role + " " + quote(name)


# ---- Guide: what the pointer came from

def guiding(ctx):
    req = ctx.request
    return req.get("mode") == "guide" and bool(req.get("app")) and req.get("vendor") not in ("fake", "controls")


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) < 1e7


def _region(meta):
    region = meta.get("region") if isinstance(meta, dict) else None
    if isinstance(region, list) and len(region) == 4 and all(_num(v) for v in region) and region[2] > 0 and region[3] > 0:
        return [round(float(v), 1) for v in region]
    return None


@hooks.on_start
def start(ctx):
    ctx.state["guide_act"] = {"tables": {}}
    spec = ctx.request.get("guide_act")
    if spec is None:
        return
    controller = ctx.state["guide_act"]["controller"] = Controller(ctx, spec)
    calls = model_calls.install(ctx)
    # No model is asked for this step: a request would be a bug, so it is refused.
    calls.guards.append(lambda _calls: "no model request in a Guide follow-up")

    async def planner(model, messages, kw):
        text = await controller.turn(messages)
        if text:
            yield text
    calls.planner = planner


@hooks.on_client_message("ax.elements")
def tables(ctx, event):
    s = ctx.state.get("guide_act")
    data = event.get("data")
    if s is None or not isinstance(data, dict):
        return None
    controller = s.get("controller")
    if controller is not None:
        controller.table_message(data)
    if guiding(ctx) and data.get("unchanged") is not True:
        try:
            t = parse_table(data)
        except ValueError:
            return None
        kept = s["tables"]
        kept[t.table] = t
        while len(kept) > MAX_TABLES:
            del kept[next(iter(kept))]
    return None


def target_event(el, table, meta):
    """The `guide_target` fields for one element, or None when Jump Master would not act on it."""
    role = role_of(el)
    name = name_of(el)
    if role not in WANTS or not name or el.get("enabled") is False:
        return None
    return dict(role=role, automation_id=clean(el.get("id"), MAX_ID), state=state_of(el),
                rect=[el["x"], el["y"], el["w"], el["h"]], frame=[table.width, table.height],
                region=_region(meta), name=name)


@hooks.on_brain_message("computer.commands")
def pointed(ctx, event):
    if not guiding(ctx) or ctx.activity is None:
        return None
    try:
        kept = ctx.state["guide_act"]["tables"]
        for cmd in event["data"].get("cmds") or []:
            line, ref = cmd.get("line") or "", cmd.get("element")
            if not line.startswith("point #") or not isinstance(ref, dict):
                continue
            table = kept.get(ref.get("table"))
            el = table.get(ref.get("n")) if table is not None else None
            if el is None:
                continue
            out = target_event(el, table, ctx.activity.frames.get(cmd.get("frame_seq")))
            if out is not None and out["region"] is not None:
                ctx.emit("guide_target", out.pop("name"), **out)
    except Exception as exc:  # noqa: BLE001 - Guide goes on without a suggestion
        events.log("guide_act: pointer not kept: " + type(exc).__name__)
    return None


# ---- the step

def _ints(v, n, positive=False):
    return (isinstance(v, list) and len(v) == n and all(type(x) is int and abs(x) < 1e7 for x in v)
            and (not positive or all(x > 0 for x in v)))


def check_act(spec, req):
    if not isinstance(spec, dict) or set(spec) != KEYS:
        raise ValueError("This step could not be read. Ask Guide again.")
    role, want, name, aid, state = spec["role"], spec["want"], spec["name"], spec["automation_id"], spec["state"]
    if role not in WANTS or want not in WANTS[role]:
        raise ValueError("Jump Master can turn a checkbox or switch on or off, select an option or press a button.")
    if not isinstance(name, str) or not name.strip() or len(name) > MAX_NAME or name != clean(name, MAX_NAME):
        raise ValueError("This step could not be read. Ask Guide again.")
    if not isinstance(aid, str) or len(aid) > MAX_ID or aid != clean(aid, MAX_ID):
        raise ValueError("This step could not be read. Ask Guide again.")
    if state not in (None, "on", "off", "mixed"):
        raise ValueError("This step could not be read. Ask Guide again.")
    region = spec["region"]
    if (not _ints(spec["rect"], 4) or not _ints(spec["frame"], 2, positive=True) or not isinstance(region, list)
            or len(region) != 4 or not all(_num(v) for v in region) or region[2] <= 0 or region[3] <= 0):
        raise ValueError("This step could not be read. Ask Guide again.")
    if req.get("mode") != "background" or not req.get("app") or req.get("vendor") == "fake":
        raise ValueError("A step from Guide runs in Background in the app Guide pointed at.")
    if req.get("task") != act_text(spec):
        raise ValueError("This step could not be read. Ask Guide again.")


hooks.request_field("guide_act", validate=check_act)


@hooks.on_config
def turns(cfg, req):
    if "guide_act" in req:
        cfg.max_turns = 3   # check and act, check again, and one to spare


def _same_place(a, b):
    """Two [x, y, w, h] boxes overlap at their centres."""
    ax, ay = a[0] + a[2] / 2, a[1] + a[3] / 2
    bx, by = b[0] + b[2] / 2, b[1] + b[3] / 2
    return b[0] <= ax <= b[0] + b[2] and b[1] <= ay <= b[1] + b[3] and a[0] <= bx <= a[0] + a[2] and a[1] <= by <= a[1] + a[3]


_ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "top": 1, "upper": 1}


def choice(answer, count):
    """The 1-based option an answer picks ("2", "the second one"), or None."""
    words = re.findall(r"[a-z]+|\d+", (answer or "").casefold())
    picked = {int(w) for w in words if w.isdigit()} | {_ORDINALS[w] for w in words if w in _ORDINALS}
    if count == 2 and ("lower" in words or "bottom" in words):
        picked.add(2)
    picked = {p for p in picked if 1 <= p <= count}
    return picked.pop() if len(picked) == 1 else None


_ANSWER = re.compile(r"\nMy answer: ([^\n]*)\n")


class Controller:
    """One step's lines, turn by turn."""

    def __init__(self, ctx, spec):
        self.ctx, self.spec = ctx, spec
        self.store = ElementStore()
        self.arrived = asyncio.Event()
        self.phase = "check"      # check, asking, pressed, over
        self.options = 0          # how many fitted when it asked
        self.pressed = None       # (table id, n, rect) of the one press
        self.pressed_seq = -1
        self.over = False

    def table_message(self, data):
        try:
            self.store.receive(data)
        except ValueError:
            return
        self.arrived.set()

    async def fresh_table(self, after=-1):
        """The newest table, read at or after a frame later than `after` (bounded wait)."""
        loop = asyncio.get_running_loop()
        end = loop.time() + TABLE_WAIT_S
        while True:
            t = self.store.latest
            if t is not None and t.frame_seq > after:
                return t
            left = end - loop.time()
            if left <= 0:
                return None
            self.arrived.clear()
            try:
                await asyncio.wait_for(self.arrived.wait(), left)
            except asyncio.TimeoutError:
                return None

    def fits(self, table):
        """(n, element) of the controls that are the one Guide pointed at, by role, name and id."""
        spec = self.spec
        out = []
        for n, el in table.elements.items():
            if role_of(el) != spec["role"] or name_of(el).casefold() != spec["name"].casefold():
                continue
            if clean(el.get("id"), MAX_ID) != spec["automation_id"]:
                continue
            out.append((n, el))
        return sorted(out, key=lambda e: (e[1]["y"], e[1]["x"]))

    def region_now(self):
        frames = self.ctx.activity.frames if self.ctx.activity is not None else {}
        return _region(frames[max(frames)]) if frames else None

    def moved(self, table):
        spec, now = self.spec, self.region_now()
        if [table.width, table.height] != spec["frame"] or now is None:
            return True
        return any(abs(a - b) > MOVE_PX for a, b in zip(now, spec["region"]))

    def finish(self, text, outcome, verified=False):
        self.over, self.phase = True, "over"
        self.ctx.emit("guide_act", text, outcome=outcome, verified=verified)
        return "done " + quote(text) + "\n"

    async def turn(self, messages):
        if self.over or self.ctx.stopping:
            return ""
        name, want = self.spec["name"], self.spec["want"]
        if self.phase == "pressed":
            return await self.confirm()
        table = await self.fresh_table()
        if table is None:
            return self.finish("Jump Master could not read the app's controls, so nothing was changed.", "unknown")
        if self.moved(table):
            return self.finish("The window moved or changed size since Guide pointed at " + name +
                               ", so nothing was changed. Ask Guide again.", "moved")
        fits = self.fits(table)
        if not fits:
            return self.finish(name + " is not on the screen now, so nothing was changed.", "missing")
        if self.phase == "asking":
            picked = choice(_last_answer(messages), self.options)
            if picked is None or len(fits) != self.options:
                return self.finish("Jump Master could not tell which " + name + " you meant, so nothing was changed.",
                                   "missing")
            return self.act(table, *fits[picked - 1])
        if len(fits) > 1:
            here = [f for f in fits if _same_place([f[1]["x"], f[1]["y"], f[1]["w"], f[1]["h"]], self.spec["rect"])]
            if len(here) != 1 and self.ctx.request.get("vendor") == "controls":
                # Local commands cannot hold a question open (features/question.py): say so and stop.
                return self.finish("More than one control is called " + name + ". Ask Guide to point at the one "
                                   "you mean. Nothing was changed.", "missing")
            if len(here) != 1:
                self.phase, self.options = "asking", len(fits)
                where = " or ".join(str(i + 1) for i in range(len(fits)))
                return "say " + quote("I see " + str(len(fits)) + " controls called " + name +
                                      ", numbered from the top. Which one, " + where + "?") + "\n"
            fits = here
        return self.act(table, *fits[0])

    def act(self, table, n, el):
        name, want = self.spec["name"], self.spec["want"]
        if el.get("enabled") is False:
            return self.finish(name + " cannot be changed right now, so nothing was changed.", "missing")
        if want != "press":
            state = state_of(el)
            if state is None:
                return self.finish("Jump Master cannot read whether " + name + " is on or off, so nothing was changed.",
                                   "unknown")
            if state == want:
                return self.finish(name + " is already " + want + ". Nothing was changed.", "already", verified=True)
        self.phase = "pressed"
        self.pressed = (table.table, n, [el["x"], el["y"], el["w"], el["h"]])
        self.pressed_seq = table.frame_seq
        return f"press #{n}\nwait {SETTLE_MS}\n"

    async def confirm(self):
        name, want = self.spec["name"], self.spec["want"]
        table = await self.fresh_table(self.pressed_seq)
        if want == "press":
            return self.finish("Pressed " + name + " once.", "done")
        el = None
        if table is not None:
            near = [e for _, e in self.fits(table) if _same_place([e["x"], e["y"], e["w"], e["h"]], self.pressed[2])]
            el = near[0] if len(near) == 1 else None
        if el is not None and state_of(el) == want:
            return self.finish(name + " is " + want + " now.", "done", verified=True)
        return self.finish("Jump Master pressed " + name + " once, but the app does not show it " + want +
                           ". Nothing more was done. Check the app.", "unconfirmed")


def _last_answer(messages):
    for m in reversed(list(messages or [])):
        if getattr(m, "role", None) == "user":
            found = _ANSWER.findall(str(getattr(m, "content", "")))
            if found:
                return found[-1]
    return ""


@hooks.on_brain_message("computer.commands")
def one_press(ctx, event):
    """A Guide follow-up runs at most one press, on the table entry the planner chose. Anything else stops it."""
    s = ctx.state.get("guide_act") or {}
    controller = s.get("controller")
    if controller is None:
        return None
    try:
        for cmd in event["data"].get("cmds") or []:
            verb = (cmd.get("line") or "").split(" ", 1)[0]
            if verb in QUIET:
                continue
            ref = cmd.get("element") or {}
            chosen = controller.pressed
            if (verb == "press" and chosen is not None and not s.get("posted")
                    and ref.get("table") == chosen[0] and ref.get("n") == chosen[1]):
                s["posted"] = True
                continue
            events.log("guide_act: refused a line that was not the approved step")
            ctx.emit("error", "The screen changed while Jump Master checked it. Nothing more was done.")
            ctx.stop()
            return hooks.DROP
    except Exception:  # noqa: BLE001 - fail closed
        ctx.stop()
        return hooks.DROP
    return None


@hooks.on_end
def end(ctx, outcome):
    controller = (ctx.state.get("guide_act") or {}).get("controller")
    if controller is not None and not controller.over:
        controller.over = True
        posted = (ctx.state.get("guide_act") or {}).get("posted")
        name = controller.spec["name"]
        ctx.emit("guide_act", "Jump Master pressed " + name + " once and then stopped." if posted else
                 "Nothing was changed.",
                 outcome="stopped", verified=False)
