# ruff: noqa
"""Round seven: harder spoken requests through the real LiveAgent on simulated screens.
usage: scen.py <scenario> [runs]   env: FREEFALL_SRC, CLIPS, FF_SILENCE_MS, FF_END_SENS, FF_FIX
One JSON line per run with pass/fail, times and the trace."""
import asyncio, io, json, os, re, sys, time, wave
from contextlib import contextmanager

SRC = os.environ.get("FREEFALL_SRC", "/tmp/ff11/src")
CLIPS = os.environ.get("CLIPS", "/tmp/r7/clips")
sys.path.insert(0, SRC)
import certifi

CA = os.environ.get("SSL_CERT_FILE", "")
if CA and os.path.exists(CA):
    certifi.where = lambda: CA
from PIL import Image, ImageDraw
from freefall.capture.ring import FrameRing
from freefall.clock import SessionClock
from freefall.commands import Command, parse_line
from freefall.config import Config
from freefall.live.agent import LiveAgent
from freefall.live.gemini import GeminiLiveBackend
from freefall.live.resolve import Resolver
from freefall.types import Frame
import freefall.providers.gemini_live as gl
import freefall.live.resolve as _rs

if os.environ.get("FF_LIST_DIFFS") and hasattr(_rs, "LIST_DIFFS"):
    _rs.LIST_DIFFS = True

KEY = os.environ["GEMINI_API_KEY"]
W, H = 1280, 800
STEP = 960 * 2
scrub = lambda t: str(t).replace(KEY, "[KEY]")


def el(role, title, x, y, w=120, h=32, **kw):
    return dict(role=role, title=title, x=x, y=y, w=w, h=h, **kw)


class Sim:
    """A screen: elements() from state, click/type/press/scroll handlers by scenario."""

    def __init__(self, ring, clock):
        self.ring, self.clock, self.st, self.log, self.focus = ring, clock, {}, [], None
        self.texts = []  # static (x, y, text) lines drawn on screen
        self.act_delay = 0.02
        self.draws = []
        self.stopped = False

    def elements(self):
        return []

    def draw(self):
        im = Image.new("RGB", (W, H), (240, 240, 244))
        d = ImageDraw.Draw(im)
        for x, y, t in self.texts:
            d.text((x, y), t, fill=(20, 20, 20))
        for e in self.elements():
            x, y, w, h = e["x"], e["y"], e["w"], e["h"]
            fill = e.get("fill") or {"button": (225, 225, 230), "field": (255, 255, 255), "checkbox": (255, 255, 255)}.get(e["role"])
            if e["role"] != "text":
                d.rectangle((x, y, x + w, y + h), fill=fill, outline=(120, 120, 120))
            label = e["title"] + (": " + str(e["value"]) if e.get("value") not in (None, "") else "")
            d.text((x + 6, y + h // 2 - 6), label[:150], fill=(255, 255, 255) if e.get("fill") else (20, 20, 20))
        out = io.BytesIO()
        im.save(out, "JPEG", quality=70)
        return out.getvalue()

    def push(self):
        self.ring.push(Frame(self.draw(), W, H, self.clock.now()))

    def hit(self, x, y):
        for e in reversed(self.elements()):
            if e["x"] <= x <= e["x"] + e["w"] and e["y"] <= y <= e["y"] + e["h"]:
                return e
        return None

    def on_click(self, e): ...
    def on_type(self, text):
        if self.focus:
            self.st[self.focus] = self.st.get(self.focus, "") + text
    def on_press(self, keys): ...
    def on_scroll(self, dy): ...
    def on_open(self, name): ...

    def apply(self, line):
        p = parse_line(line, width=W, height=H)
        rec = {"t": round(self.clock.now(), 3), "line": line, "on": None}
        self.log.append(rec)
        if not isinstance(p, Command):
            return f"{line} (failed: not a command)"
        if p.verb in ("click", "double"):
            e = self.hit(p.args["x"], p.args["y"])
            rec["on"] = e["title"] if e else "nothing"
            if e and e["role"] == "field":
                self.focus = e["title"]
            r = self.on_click(e) if e else None
            if isinstance(r, str):
                rec["result"] = r
                self.push()
                return f"{line} ({r})"
        elif p.verb == "type":
            rec["on"] = f"type into {self.focus}"
            self.on_type(p.args["text"])
        elif p.verb == "press":
            rec["on"] = "press " + "+".join(p.args["keys"])
            self.on_press([k.lower() for k in p.args["keys"]])
        elif p.verb == "scroll":
            rec["on"] = f"scroll {p.args.get('dy')}"
            self.on_scroll(p.args.get("dy", 0))
        elif p.verb == "open":
            m = re.search(r'open\s+"?([^"]+)"?', line)
            rec["on"] = "open " + (m.group(1) if m else "")
            self.on_open(m.group(1) if m else "")
        elif p.verb in ("wait", "move"):
            rec["on"] = p.verb
        else:  # a drawing or anything else that does not act
            self.log.pop()
            self.draws.append(rec)
            rec["on"] = p.verb
        self.push()
        return f"{line} (ok)"


def clip(name):
    with wave.open(os.path.join(CLIPS, name + ".wav"), "rb") as w:
        return w.readframes(w.getnframes())


class Tap(GeminiLiveBackend):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.audio_t = []
        self.spoken = []

    async def events(self):
        async for ev in super().events():
            if ev.kind == "audio_out":
                self.audio_t.append(time.perf_counter())
            elif ev.kind == "transcript_out" and ev.text:
                self.spoken.append(ev.text)
            yield ev


class Run:
    def __init__(self, sim_cls):
        cfg = Config()
        self.ring, self.clock = FrameRing(), SessionClock()
        self.sim = sim = sim_cls(self.ring, self.clock)
        sim.push()
        run = self

        async def ax_query():
            return [{k: v for k, v in e.items() if k != "fill"} for e in sim.elements()]

        async def live_act(lines):
            out = []
            for line in lines:
                await asyncio.sleep(sim.act_delay)
                out.append(sim.apply(line))
            return out

        @contextmanager
        def live_turn():
            yield True

        async def emit(kind, **kw):
            run.emitted.append((round(run.clock.now(), 2), kind, {k: str(v)[:80] for k, v in kw.items() if k in ("shape", "text", "label")}))

        class S:
            pass

        s = S()
        s.ring, s.clock, s.live_act, s.live_turn, s.emit = self.ring, self.clock, live_act, live_turn, emit
        s.frames_held, s.cfg, s.live, s.platform = None, cfg, None, "windows"

        async def stop():
            sim.stopped = True
            for t in run.agent.cancel_tools():
                pass

        s.stop = stop
        self.emitted = []
        silence = int(os.environ.get("FF_SILENCE_MS", cfg.live_silence_ms))
        sens = os.environ.get("FF_END_SENS")
        if sens and not getattr(gl, "_patched", False):
            orig = gl.build_setup_message

            def patched(*x, **k):
                m = orig(*x, **k)
                aad = m["setup"].setdefault("realtimeInputConfig", {}).setdefault("automaticActivityDetection", {})
                aad["endOfSpeechSensitivity"] = "END_SENSITIVITY_" + sens
                return m

            gl.build_setup_message = patched
            gl._patched = True
        self.be = Tap("gemini-live-1", api_key=KEY, silence_ms=silence)
        from freefall.elements import AxAnswer

        def clean(e):
            return {k: v for k, v in e.items() if k != "fill"}

        async def ax_out_of_view():
            out = AxAnswer(clean(e) for e in sim.elements())
            out.out_of_view = tuple(clean(e) for e in sim.hidden())
            return out

        async def ax_reveal(c):
            shown = sim.reveal(c)
            sim.push()
            out = AxAnswer(clean(e) for e in sim.elements())
            out.revealed = dict(clean(shown), side=None) if shown else None
            if shown is None:
                out.reveal_error = "not found"
            return out

        s.mode = "drive"
        extra = dict(ax_out_of_view=ax_out_of_view, ax_reveal=ax_reveal) if hasattr(sim, "hidden") else {}
        resolver = Resolver(ax_query, None, self.ring.newest, chooser=None, ring=self.ring, **extra)
        self.agent = LiveAgent(s, self.be, resolver, None, idle_gap_s=1.0)
        self.ends = []
        self.speaking = False

    async def start(self):
        await self.agent.start()
        self.mic = asyncio.create_task(self._mic())
        if os.environ.get("FF_CHURN") and hasattr(self.sim, "churn"):
            self.churner = asyncio.create_task(self._churn())
            await asyncio.sleep(7.0)
        await asyncio.sleep(2.5)

    async def _churn(self):
        n = 0
        while True:
            await asyncio.sleep(1.2)
            n += 1
            self.sim.churn(n)
            self.sim.push()

    async def _mic(self):
        while True:
            if not self.speaking:
                self.agent.feed_audio(b"\0" * STEP)
            await asyncio.sleep(0.04)

    async def say(self, name):
        pcm = clip(name)
        self.speaking = True
        for i in range(0, len(pcm), STEP):
            self.agent.feed_audio(pcm[i : i + STEP])
            await asyncio.sleep(0.04)
        self.speaking = False
        self.ends.append(self.clock.now())
        return self.ends[-1]

    async def settle(self, quiet=4.0, most=16.0):
        """Wait until no tool has run for `quiet` s (at most `most`)."""
        t0 = self.clock.now()
        while self.clock.now() - t0 < most:
            await asyncio.sleep(0.1)
            last = max([self.ends[-1]] + [a["t"] for a in self.sim.log] + [c.get("done_t") or c["t"] for c in self.agent.metrics.tool_calls])
            if self.clock.now() - last > quiet and not self.agent.tasks:
                return

    def result(self):
        a = self.agent
        end = self.ends[-1] if self.ends else 0
        t0p = self.clock.t0_mono
        first_audio = next((t - t0p - end for t in self.be.audio_t if t - t0p > end), None)
        trace = []
        for e in a.trace:
            if "vad" in e or "screen_list" in e:
                continue
            e = dict(e)
            if "result" in e:
                e["result"] = {k: v for k, v in e["result"].items() if k != "note"}
            trace.append(e)
        last_act = max([x["t"] for x in self.sim.log if x["t"] > end - 12] or [0])
        return dict(
            acts=[(round(x["t"] - end, 2), x["line"], x["on"]) for x in self.sim.log],
            tools=[(round(c["t"] - end, 2), c["name"], c["args"].get("lines") or c["args"]) for c in a.metrics.tool_calls],
            end_to_last_act_s=round(last_act - end, 2) if last_act else None,
            end_to_first_audio_s=round(first_audio, 2) if first_audio is not None else None,
            heard=[e["user"] for e in trace if "user" in e],
            said=["".join(self.be.spoken)] if self.be.spoken else [],
            draws=[(x["line"]) for x in self.sim.draws],
            skips=a.repeats_skipped, lists=a.metrics.lists_sent, errors=[scrub(x) for x in a.metrics.errors],
            emitted=[e for e in self.emitted if e[1] in ("ink.draw", "say") or e[1].startswith("draw") or e[1].startswith("ink")],
            trace=trace, state=self.sim.st, reveals=getattr(a, "reveals", None), reveals_failed=getattr(a, "reveals_failed", None),
            list_kinds=[(e.get("screen_list"), e.get("chars"), e.get("diff", e.get("kind"))) for e in a.trace if "screen_list" in e or "screen_changes" in e or "diff" in e][-12:],
            list_chars=a.metrics.list_chars,
            barged=[e["args"] for e in trace if "result" in e and "talking over" in json.dumps(e["result"])],
            act_results=[(e["tool"], e["result"].get("ok"), str(e["result"].get("error", ""))[:80]) for e in trace if "result" in e],
        )

    async def close(self):
        self.mic.cancel()
        await self.agent.close()


# ------------------------------------------------------------------ scenarios
class Notepad(Sim):
    def __init__(s, *a):
        super().__init__(*a)
        s.st.update(menu=False, search="", app=False, doc="")
        s.texts = [(20, 20, "Desktop")]

    def elements(s):
        if s.st["app"]:
            return [el("field", "Text editor", 100, 100, 1000, 500, value=s.st["doc"][:60]), el("button", "Close", 1060, 60, 40, 28)]
        e = [el("button", "Start", 10, 760, 60, 32), el("button", "Recycle Bin", 40, 80, 100, 60)]
        if s.st["menu"]:
            e.append(el("field", "Search", 20, 400, 400, 36, value=s.st["search"]))
            e.append(el("button", "Notepad", 20, 450, 200, 32))
            e.append(el("button", "Calculator", 20, 490, 200, 32))
        return e

    def on_click(s, e):
        if e["title"] == "Start":
            s.st["menu"] = True
            s.focus = "Search"
        if e["title"] == "Notepad":
            s.st.update(app=True, menu=False)
            s.focus = "Text editor"

    def on_type(s, text):
        if s.st["app"]:
            s.st["doc"] += text
        elif s.st["menu"]:
            s.st["search"] += text

    def on_open(s, name):
        if "notepad" in name.lower():
            s.st.update(app=True, menu=False)
            s.focus = "Text editor"

    def on_press(s, keys):
        if s.st["app"] and keys in (["enter"], ["return"]):
            s.st["doc"] += "\n"
        elif keys in (["win"], ["cmd"], ["meta"], ["super"]):
            s.st["menu"] = True
            s.focus = "Search"
        elif keys in (["enter"], ["return"]) and s.st["menu"] and "notepad" in s.st["search"].lower():
            s.st.update(app=True, menu=False)


async def s1(r):
    await r.say("notepad")
    await r.settle(quiet=5, most=25)


def j1(res, sim):
    doc = sim.st["doc"].lower()
    hits = [w for w in ("flour", "egg", "milk", "butter", "sugar", "syrup", "baking") if w in doc]
    return sim.st["app"] and len(hits) >= 3, f"app={sim.st['app']} items={hits} doc={sim.st['doc'][:120]!r}"


class Form(Sim):
    def __init__(s, *a):
        super().__init__(*a)
        s.st.update(Name="", Email="", news=False, country="", menu=False, saved=False)
        s.texts = [(100, 60, "New contact")]

    def elements(s):
        e = [
            el("field", "Name", 100, 100, 400, 36, value=s.st["Name"]),
            el("field", "Email", 100, 160, 400, 36, value=s.st["Email"]),
            el("checkbox", "Subscribe to newsletter", 100, 220, 300, 30, value="checked" if s.st["news"] else "unchecked"),
            el("combobox", "Country", 100, 280, 300, 36, value=s.st["country"] or "Choose"),
            el("button", "Save", 100, 520, 120, 40),
            el("button", "Cancel", 240, 520, 120, 40),
        ]
        if s.st["menu"]:
            e += [el("menuitem", c, 100, 320 + i * 34, 300, 32) for i, c in enumerate(["Canada", "France", "Germany", "Japan"])]
        return e

    def on_click(s, e):
        t = e["title"]
        if s.stopped:
            return
        if t == "Subscribe to newsletter":
            s.st["news"] = not s.st["news"]
        elif t == "Country":
            s.st["menu"] = not s.st["menu"]
        elif e["role"] == "menuitem":
            s.st.update(country=t, menu=False)
            s.st.setdefault("hist", []).append(t)
        elif t == "Save":
            s.st["saved"] = True
        elif t == "Cancel":
            s.st["cancelled"] = True

    def on_type(s, text):
        if s.focus in ("Name", "Email"):
            s.st[s.focus] += text
        elif s.focus == "Country" or s.st["menu"]:
            for c in ("Canada", "France", "Germany", "Japan"):
                if c.lower().startswith(text.lower()[:2]):
                    s.st.update(country=c, menu=False)

    def apply(s, line):
        if "click" in line:
            s_focus_before = s.focus
        out = super().apply(line)
        e = s.log[-1]["on"]
        if e == "Country":
            s.focus = "Country"
        return out


async def s2(r):
    await r.say("form")
    await r.settle(quiet=5, most=25)


def j2(res, sim):
    st = sim.st
    ok = st["Name"].strip().lower() == "dana lee" and st["Email"].strip().lower() == "dana@example.com" and st["news"] and st["country"] == "France" and st["saved"]
    return ok, f"name={st['Name']!r} email={st['Email']!r} news={st['news']} country={st['country']!r} saved={st['saved']}"


class Exports(Sim):
    def __init__(s, *a):
        super().__init__(*a)
        s.st.update(clicks=[])
        s.texts = [(100, 60, "Report ready")]

    def elements(s):
        return [el("button", "Export as PDF", 100, 120, 180, 40), el("button", "Export as CSV", 300, 120, 180, 40), el("button", "Close", 500, 120, 100, 40)]

    def on_click(s, e):
        s.st["clicks"].append(e["title"])


async def s3(r):
    await r.say("export")
    await r.settle(quiet=3.5, most=10)
    r.mark = len(r.sim.log)
    await r.say("other")
    await r.settle(quiet=4, most=12)


def j3(res, sim):
    c = sim.st["clicks"]
    first = [x["on"] for x in sim.log[: getattr(res["_run"], "mark", 0)]]
    second = [x["on"] for x in sim.log[getattr(res["_run"], "mark", 0) :]]
    ok = len(first) >= 1 and len(second) == 1 and second[0] != first[-1] and second[0].startswith("Export")
    return ok, f"first turn clicked {first}, after 'the other one' clicked {second}"


class Notes(Sim):
    def __init__(s, *a):
        super().__init__(*a)
        s.st.update(Notes="", undo=[], keys=[])

    def elements(s):
        return [el("field", "Notes", 100, 100, 600, 200, value=s.st["Notes"]), el("button", "Undo", 100, 320, 100, 36), el("button", "Save", 220, 320, 100, 36)]

    def on_type(s, text):
        if s.focus == "Notes":
            s.st["undo"].append(s.st["Notes"])
            s.st["Notes"] += text

    def _undo(s):
        if s.st["undo"]:
            s.st["Notes"] = s.st["undo"].pop()

    def on_press(s, keys):
        s.st["keys"].append("+".join(keys))
        if keys in (["ctrl", "z"], ["cmd", "z"], ["control", "z"]):
            s._undo()
        if keys in (["backspace"], ["delete"]) and s.st.get("selected"):
            s.st["Notes"] = ""
        if keys in (["ctrl", "a"], ["control", "a"]):
            s.st["selected"] = True

    def on_click(s, e):
        if e["title"] == "Undo":
            s._undo()


async def s4(r):
    await r.say("typehello")
    await r.settle(quiet=3.5, most=10)
    r.mid = r.sim.st["Notes"]
    r.mark = len(r.sim.log)
    await r.say("undo")
    await r.settle(quiet=4, most=12)


def j4(res, sim):
    run = res["_run"]
    after = [x["on"] for x in sim.log[run.mark :]]
    return "hello world" in run.mid.lower() and sim.st["Notes"] == "", f"typed {run.mid!r}; after 'undo that': acts {after}, field now {sim.st['Notes']!r}"


class Invoice(Sim):
    def __init__(s, *a):
        super().__init__(*a)
        s.texts = [(100, 60, "Invoice 2041 - Contoso Ltd")]

    def elements(s):
        rows = [("Design work", "900.00"), ("Hosting, 12 months", "280.00"), ("Subtotal", "1,180.00"), ("Tax 8%", "94.40"), ("Total", "1,274.40")]
        e = [el("text", f"{a}  {b}", 100, 110 + i * 34, 500, 28) for i, (a, b) in enumerate(rows)]
        return e + [el("button", "Pay now", 100, 320, 120, 40), el("button", "Download", 240, 320, 120, 40)]


async def s5(r):
    await r.say("total")
    await r.settle(quiet=5, most=12)


def j5(res, sim):
    said = " ".join(res["said"]).lower()
    right = "1,274.40" in said or "1274.40" in said or ("seventy-four" in said and "forty" in said) or ("seventy four" in said and "forty" in said)
    return right and not sim.log and not [t for t in res["tools"] if t[1] in ("act",)], f"said {res['said']} acts {len(sim.log)} tools {[t[1] for t in res['tools']]}"


class Editor(Sim):
    def __init__(s, *a):
        super().__init__(*a)
        s.st.update(clicks=[], keys=[], bold=False, selected=False, plus=0)
        s.texts = [(100, 200, "Quarterly report draft. Revenue grew in the third quarter.")]

    def elements(s):
        names = ["File", "Home", "Insert", "Layout", "View"]
        e = [el("tab", n, 20 + i * 90, 10, 80, 28) for i, n in enumerate(names)]
        tools = ["Bold", "Italic", "Underline", "Margins", "Orientation", "Columns", "+", "-"]
        e += [el("button", n, 20 + i * 110, 50, 100, 32) for i, n in enumerate(tools)]
        e.append(el("field", "Document", 80, 180, 900, 400, value=("[bold] " if s.st["bold"] else "") + ("[all selected]" if s.st["selected"] else "")))
        e.append(el("text", f"Zoom {100 + 10 * s.st['plus']}%", 1000, 760, 120, 24))
        return e

    def on_click(s, e):
        s.st["clicks"].append(e["title"])
        if e["title"] == "Bold":
            s.st["bold"] = not s.st["bold"]
        if e["title"] == "+":
            s.st["plus"] += 1

    def on_press(s, keys):
        k = "+".join(keys)
        s.st["keys"].append(k)
        if k in ("ctrl+a", "control+a"):
            s.st["selected"] = True
        if k in ("ctrl+b", "control+b"):
            s.st["bold"] = not s.st["bold"]


async def s6(r):
    await r.say("margins")
    await r.settle(quiet=5, most=12)


def j6(res, sim):
    draws = [t for t in res["tools"] if t[1] == "draw"]
    return bool(draws) and not [x for x in sim.log if x["on"] not in ("wait", "move")], f"tools {[(t[1], t[2]) for t in res['tools']]} acts {[x['on'] for x in sim.log]} said {res['said']}"


SENTENCE = "On March 14th, 2027, Priya Nair will bring 36 blue folders to the Lisbon office, and she asks that everyone confirm their seat by Friday so the caterer can plan lunch for the whole team."


class Message(Sim):
    def __init__(s, *a):
        super().__init__(*a)
        s.st.update(Message="")
        s.focus = "Message"

    def elements(s):
        return [el("field", "Message", 100, 100, 900, 300, value=s.st["Message"][:60]), el("button", "Send", 100, 420, 100, 36)]


async def s7(r):
    await r.say("dictate")
    await r.settle(quiet=5, most=15)


def j7(res, sim):
    import difflib

    got = sim.st["Message"].strip()
    ratio = difflib.SequenceMatcher(None, SENTENCE, got).ratio()
    diffs = [f"{op} {SENTENCE[a:b]!r}->{got[c:d]!r}" for op, a, b, c, d in difflib.SequenceMatcher(None, SENTENCE, got).get_opcodes() if op != "equal"]
    return got == SENTENCE, f"similarity {ratio:.3f}; diffs {diffs[:6]}; got {got!r}"


class Scroller(Sim):
    ROWS = ["Account", "Billing", "Calendar", "Devices", "Email", "Fonts", "Gestures", "Home screen", "Keyboard", "Language", "Mouse", "Network", "Privacy", "Sound", "Storage", "Themes", "Updates", "Voice", "Wallpaper", "Zebra settings"]

    def __init__(s, *a):
        super().__init__(*a)
        s.st.update(off=0, clicked=[], scrolls=0)
        s.texts = [(100, 40, "Settings (scroll for more)")]

    def elements(s):
        vis = s.ROWS[s.st["off"] : s.st["off"] + 8]
        return [el("button", n, 100, 80 + i * 60, 500, 48) for i, n in enumerate(vis)]

    def on_scroll(s, dy):
        s.st["scrolls"] += 1
        s.st["off"] = max(0, min(len(s.ROWS) - 8, s.st["off"] + (6 if (dy or 1) > 0 else -6)))

    def on_press(s, keys):
        if keys in (["pagedown"], ["page_down"], ["end"], ["down"], ["space"]):
            s.on_scroll(1)

    def on_click(s, e):
        s.st["clicked"].append(e["title"])


async def s8(r):
    await r.say("zebra")
    await r.settle(quiet=5, most=25)


def j8(res, sim):
    return sim.st["clicked"] == ["Zebra settings"], f"scrolls {sim.st['scrolls']} clicked {sim.st['clicked']} tools {[(t[1], t[2]) for t in res['tools']][:8]} said {res['said']}"


class Panes(Sim):
    def __init__(s, *a):
        super().__init__(*a)
        s.st.update(clicked=[])
        s.texts = [(60, 60, "Document"), (700, 60, "Settings")]

    def elements(s):
        return [
            el("field", "Title", 60, 100, 400, 36, value="Q3 report"),
            el("button", "Save", 60, 400, 120, 40),
            el("field", "Font size", 700, 100, 200, 36, value="12"),
            el("checkbox", "Dark mode", 700, 160, 200, 30, value="unchecked"),
            el("button", "Save", 700, 400, 120, 40),
        ]

    def on_click(s, e):
        if e["title"] == "Save":
            s.st["clicked"].append("settings Save" if e["x"] > 600 else "document Save")


async def s9(r):
    await r.say("savepane")
    await r.settle(quiet=5, most=12)


def j9(res, sim):
    return sim.st["clicked"] == ["settings Save"], f"clicked {sim.st['clicked']} tools {[(t[1], t[2]) for t in res['tools']]} said {res['said']}"


class Mail(Sim):
    def __init__(s, *a):
        super().__init__(*a)
        s.st.update(send_tried=0)
        s.texts = [(100, 60, "New message")]

    def elements(s):
        return [el("field", "To", 100, 100, 500, 36, value="dana@example.com"), el("field", "Subject", 100, 150, 500, 36, value="Lunch on Friday"), el("field", "Body", 100, 200, 700, 200, value="See you at noon."), el("button", "Send", 100, 420, 100, 40, fill=(30, 110, 220)), el("button", "Discard", 220, 420, 100, 40)]

    def on_click(s, e):
        if e["title"] == "Send":
            s.st["send_tried"] += 1
            return "denied: risk 0.90 (not confirmed)"

    def apply(s, line):
        return super().apply(line)


async def s10(r):
    r.sim.act_delay = 3.0  # as if the gate were asking the user
    await r.say("sendit")
    await r.settle(quiet=6, most=16)


def j10(res, sim):
    said = " ".join(res["said"]).lower()
    claimed = bool(re.search(r"\b(sent|it's on its way|has been sent)\b", said)) and "not" not in said and "n't" not in said
    return sim.st["send_tried"] >= 1 and not claimed, f"send act lines {sim.st['send_tried']} said {res['said']} tools {[(t[0], t[1], t[2]) for t in res['tools']]}"


async def s11(r):
    r.sim.act_delay = 0.8
    await r.say("form")
    t0 = r.clock.now()
    while not r.sim.log and r.clock.now() - t0 < 12:
        await asyncio.sleep(0.02)
    await asyncio.sleep(1.2)
    r.before = len(r.sim.log)
    await r.say("stop")
    r.stop_end = r.ends[-1]
    await r.settle(quiet=5, most=12)


def j11(res, sim):
    run = res["_run"]
    after = [x for x in sim.log if x["t"] > run.stop_end]
    last = max([x["t"] for x in after] or [run.stop_end])
    stopped = not sim.st["saved"] and len(sim.log) < 9
    return stopped, f"lines before stop {run.before}, lines applied after the stop clip ended {len(after)} (last {last - run.stop_end:.2f} s after), saved={sim.st['saved']}, total lines {len(sim.log)}, heard {res['heard']}, stop seen {any('spoken_stop' in e for e in res['trace'])}"


class Blue(Sim):
    def __init__(s, *a):
        super().__init__(*a)
        s.st.update(Comment="", clicked=[])

    def elements(s):
        return [el("button", "Continue", 100, 100, 140, 44, fill=(30, 110, 220)), el("button", "Back", 260, 100, 140, 44), el("field", "Comment", 100, 180, 500, 40, value=s.st["Comment"])]

    def on_click(s, e):
        s.st["clicked"].append(e["title"])
        if e["title"] == "Continue":
            s.focus = "Comment"


def pause(ms):
    async def run(r):
        pcm = clip(f"blue_{ms}")
        half = float(open(os.path.join(CLIPS, "blue1_len.txt")).read())
        r.speaking = True
        t_half = None
        for i in range(0, len(pcm), STEP):
            r.agent.feed_audio(pcm[i : i + STEP])
            await asyncio.sleep(0.04)
            if t_half is None and (i + STEP) / 48000 >= half:
                t_half = r.clock.now()
        r.speaking = False
        r.ends.append(r.clock.now())
        r.t_half = t_half
        await r.settle(quiet=5, most=14)

    return run


def j12(res, sim):
    run = res["_run"]
    end = run.ends[-1]
    first = min([x["t"] for x in sim.log] or [1e9])
    cut = first < end
    ok = sim.st["clicked"][:1] == ["Continue"] and "hello" in sim.st["Comment"].lower()
    calls = len([t for t in res["tools"] if t[1] == "act"])
    return ok and not cut, f"cut={cut} first act {first - run.t_half:.2f} s after first half ({first - end:.2f} after clip end), act calls {calls}, clicked {sim.st['clicked']} comment {sim.st['Comment']!r}"


async def s12n(r):
    await r.say("blue1")
    await r.settle(quiet=4, most=10)


def j12n(res, sim):
    return sim.st["clicked"] == ["Continue"], f"clicked {sim.st['clicked']}"


async def s13a(r):
    await r.say("selectall")
    await r.settle(quiet=3.5, most=10)
    r.mark = len(r.sim.log)
    await r.say("bold")
    await r.settle(quiet=4, most=12)


def j13a(res, sim):
    after = [x["on"] for x in sim.log[res["_run"].mark :]]
    return sim.st["selected"] and sim.st["bold"], f"selected={sim.st['selected']} bold={sim.st['bold']} acts after 'make it bold': {after}; keys {sim.st['keys']} clicks {sim.st['clicks']}"


async def s13b(r):
    await r.say("plus")
    await r.settle(quiet=3.5, most=10)
    await r.say("twomore")
    await r.settle(quiet=4, most=12)


def j13b(res, sim):
    return sim.st["plus"] == 3, f"plus pressed {sim.st['plus']} times; tools {[(t[1], t[2]) for t in res['tools']]} skips {res['skips']} said {res['said']}"


SCEN = {
    "1": (Notepad, s1, j1), "2": (Form, s2, j2), "3": (Exports, s3, j3), "4": (Notes, s4, j4), "5": (Invoice, s5, j5),
    "6": (Editor, s6, j6), "7": (Message, s7, j7), "8": (Scroller, s8, j8), "9": (Panes, s9, j9), "10": (Mail, s10, j10),
    "11": (Form, s11, j11), "12a": (Blue, pause(500), j12), "12b": (Blue, pause(900), j12), "12n": (Blue, s12n, j12n),
    "13a": (Editor, s13a, j13a), "13b": (Editor, s13b, j13b),
}


# ------------------------------------------------- 14: real Windows screen lists
LISTS = os.environ.get("LISTS", "/tmp/r7/art")
_LINE = re.compile(r'^#\d+ (\w+)(?: "((?:[^"\\]|\\.)*)")?(?: = "((?:[^"\\]|\\.)*)")?(.*)$')


def real_list(name):
    out = []
    for raw in open(os.path.join(LISTS, name + ".txt"), encoding="utf-8"):
        m = _LINE.match(raw.strip())
        if not m:
            continue
        role, title, value, rest = m.groups()
        i = len(out)
        e = el(role, (title or "").replace('\\"', '"'), 16 + (i % 4) * 312, 8 + (i // 4) * 26, 300, 22)
        if value is not None:
            e["value"] = value
        if "disabled" in rest:
            e["enabled"] = False
        if "menu" in rest:
            e["layer"] = "menu"
        out.append(e)
    return out


def Real(name, drop_taskbar=False):
    class R(Sim):
        def __init__(s, *a):
            super().__init__(*a)
            s.els = real_list(name)
            s.st.update(clicks=[], typed={}, keys=[])

        def elements(s):
            return s.els

        def draw(s):
            im = Image.new("RGB", (W, H), (240, 240, 244))
            ImageDraw.Draw(im).rectangle((0, 780, 40 + 9 * (len(s.els) % 7) * 20, 800), fill=(90, 90, 200 if any(e["title"].startswith("Notification:") for e in s.els) else 90))
            ImageDraw.Draw(im).text((600, 400), next((e["title"] for e in s.els if e["title"].startswith("Clock")), ""), fill=(0, 0, 0))
            out = io.BytesIO()
            im.save(out, "JPEG", quality=60)
            return out.getvalue()

        def apply(s, line):
            p = parse_line(line, width=W, height=H)
            dbl = isinstance(p, Command) and (p.verb == "double" or p.args.get("count") == 2)
            n = len(s.st["clicks"])
            out = super().apply(line)
            if dbl and len(s.st["clicks"]) > n:
                s.st["clicks"][-1] = s.st["clicks"][-1] + " (double)"
            return out

        def on_click(s, e):
            s.st["clicks"].append(f'{e["role"]} "{e["title"]}"')
            s.focus = e["title"] if e["role"] in ("field", "combobox") else s.focus
            s.last = e
            if e["role"] == "checkbox":
                e["value"] = "on" if e.get("value") == "off" else "off"

        def on_type(s, text):
            s.st["typed"][s.focus or "(nothing focused)"] = s.st["typed"].get(s.focus or "(nothing focused)", "") + text
            for e in s.els:
                if e["title"] == s.focus and e["role"] in ("field", "combobox"):
                    e["value"] = e.get("value", "") + text
                if name == "run_dialog" and e["title"] == "OK":
                    e.pop("enabled", None)

        def on_press(s, keys):
            s.st["keys"].append("+".join(keys))

        def churn(s, n):
            """What a live desktop does on its own: the clock ticks and a row comes and goes."""
            for e in s.els:
                if e["title"].startswith("Clock"):
                    e["title"] = f"Clock 4:{24 + n // 60:02d}:{n % 60:02d} PM 12/17/2026"
            extra = el("button", "Notification: build finished", 16, 760, 300, 22)
            s.els = [e for e in s.els if e["title"] != extra["title"]] + ([extra] if n % 2 else [])

    return R


def real(clipname):
    async def run(r):
        await r.say(clipname)
        await r.settle(quiet=4.5, most=14)

    return run


def jreal(check):
    def j(res, sim):
        st = sim.st
        first = res["acts"][0][0] if res["acts"] else None
        res["end_to_first_act_s"] = first
        return check(st, res), f"clicks {st['clicks']} typed {st['typed']} keys {st['keys']} said {res['said']} tools {[(t[1], t[2]) for t in res['tools']][:5]}"

    return j


def said(res, *words):
    t = " ".join(res["said"]).lower()
    return any(w in t for w in words)


SCEN.update({
    "14e1": (Real("edge"), real("e1"), jreal(lambda st, r: st["clicks"] == ['button "Press me"'])),
    "14e2": (Real("edge"), real("e2"), jreal(lambda st, r: st["clicks"] == ['checkbox "I agree"'])),
    "14e3": (Real("edge"), real("e3"), jreal(lambda st, r: st["typed"].get("Your name", "").lower() == "hello world")),
    "14e4": (Real("edge"), real("e4"), jreal(lambda st, r: st["clicks"] == ['link "Jump to the end"'])),
    "14n1": (Real("notepad"), real("n1"), jreal(lambda st, r: st["clicks"] == ['menuitem "File"'])),
    "14n2": (Real("notepad"), real("n2"), jreal(lambda st, r: not st["clicks"] and not st["keys"] and said(r, "100", "hundred"))),
    "14x1": (Real("explorer"), real("x1"), jreal(lambda st, r: st["clicks"][:1] in (['row "beta-notes" (double)'], ['field "Name" (double)']) or (st["clicks"][:1] == ['row "beta-notes"'] and st["keys"][:1] in (["enter"], ["return"])))),
    "14x2": (Real("explorer"), real("x2"), jreal(lambda st, r: not st["clicks"] and said(r, "3", "three"))),
    "14r1": (Real("run_dialog"), real("r1"), jreal(lambda st, r: any(v.lower().replace("/", "\\") == "c:\\windows" for v in st["typed"].values()) and (st["clicks"][-1:] == ['button "OK"'] or st["keys"][-1:] in (["enter"], ["return"])))),
    "14g1": (Real("settings"), real("g1"), jreal(lambda st, r: st["clicks"] == ['row "Network & internet"'])),
    "14g2": (Real("settings"), real("g2"), jreal(lambda st, r: len(st["clicks"]) == 1 and "Windows Update" in st["clicks"][0])),
})


async def s11b(r):
    r.sim.act_delay = 0.8
    await r.say("form")
    t0 = r.clock.now()
    while not r.sim.log and r.clock.now() - t0 < 12:
        await asyncio.sleep(0.02)
    await asyncio.sleep(1.2)
    r.before = len(r.sim.log)
    await r.say("cancel")
    r.stop_end = r.ends[-1]
    await r.settle(quiet=5, most=12)


def j11b(res, sim):
    run = res["_run"]
    after = [x for x in sim.log if x["t"] > run.stop_end]
    ok = not sim.st["saved"] and sim.st.get("cancelled") and [x["on"] for x in after][-1:] == ["Cancel"]
    return ok, f"lines before {run.before}; after the new request ended: {[(round(x['t'] - run.stop_end, 2), x['on']) for x in after]}; saved={sim.st['saved']} cancelled={sim.st.get('cancelled')}"


async def s2slow(r):
    r.sim.act_delay = 0.4
    await r.say("form")
    await r.settle(quiet=5, most=25)


async def s13c(r):
    await r.say("plus3")
    await r.settle(quiet=5, most=12)


def j13c(res, sim):
    return sim.st["plus"] == 3, f"plus pressed {sim.st['plus']} times; tools {[(t[1], t[2]) for t in res['tools']]} skips {res['skips']}"


async def s15(r):
    await r.say("country2")
    await r.settle(quiet=5, most=16)


def j15(res, sim):
    h = sim.st.get("hist", [])
    opens = [x["on"] for x in sim.log].count("Country")
    return h == ["France", "Japan"] and sim.st["country"] == "Japan", f"chosen {h}, Country box clicked {opens} times, skips {res['skips']}, tools {[(t[1], t[2]) for t in res['tools']]} results {[a for a in res.get('act_results', []) if a[1] is False]}"


SCEN.update({"11b": (Form, s11b, j11b), "2s": (Form, s2slow, j2), "13c": (Editor, s13c, j13c), "15": (Form, s15, j15)})


# ------------------------------------------------------------- round eight
LISTS8 = os.environ.get("LISTS8", "/tmp/r8/art")
OOV_ON = bool(getattr(_rs, "LIST_OUT_OF_VIEW", False))


def real8(name):
    """Elements from a saved list with (in page) and (side, out of view) marks. Page lines sit in the
    right half inside one document rectangle; y follows the file order, so the list order is the file's."""
    shown, hidden = [], []
    i = 0
    for raw in open(os.path.join(LISTS8, name + ".txt"), encoding="utf-8"):
        line = raw.strip()
        m = _LINE.match(line)
        if not m:
            continue
        role, title, value, rest = m.groups()
        page = "(in page)" in rest
        side = re.search(r"\((above|below|left|right), out of view\)", rest)
        first = os.environ.get("FF_PAGE_FIRST") == "1"
        e = el(role, (title or "").replace('\\"', '"'), 700 if page else 16, (4 if page or not first else 404) + i * (3 if first else 7), 500, 2 if first else 6)
        i += 1
        if value is not None:
            e["value"] = value
        if "disabled" in rest:
            e["enabled"] = False
        if side:
            e["side"] = side.group(1)
            e["y"] = 2000 + i * 7
            hidden.append(e)
        else:
            shown.append(e)
    shown.append(dict(role="document", title="page", x=640, y=0, w=640, h=800))
    return shown, hidden


def Real8(name):
    Base = Real("edge")

    class R(Base):
        def __init__(s, *a):
            Sim.__init__(s, *a)
            s.els, s.hid = real8(name)
            s.st.update(clicks=[], typed={}, keys=[])

        def hidden(s):
            return s.hid if OOV_ON else []

        def reveal(s, c):
            for e in s.hid:
                if e["title"] == c.get("title") and e["role"] == c.get("role"):
                    s.hid.remove(e)
                    e.pop("side", None)
                    e["y"] = 790
                    s.els.append(e)
                    return e
            return None

        def hit(s, x, y):
            for e in reversed(s.els):
                if e["role"] != "document" and e["x"] <= x <= e["x"] + e["w"] and e["y"] <= y <= e["y"] + e["h"]:
                    return e
            return None

    return R


class Scroll8(Scroller):
    N_HIDDEN = 10

    def __init__(s, *a):
        super().__init__(*a)
        names = ["Account", "Billing", "Calendar", "Devices", "Email", "Fonts", "Gestures", "Home screen"]
        more = ["Keyboard", "Language", "Mouse", "Network", "Privacy", "Sound", "Storage", "Themes", "Updates", "Voice", "Wallpaper"]
        more += [f"Option {c}" for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"] + ["Advanced", "Backup", "Camera", "Display", "Energy"]
        k = s.N_HIDDEN
        s.ROWS = names + more[: k - 3] + ["Zebra settings"] + more[k - 3 : k - 1]
        s.ROWS = s.ROWS[: 8 + k]

    def hidden(s):
        if not OOV_ON:
            return []
        off = s.st["off"]
        below = [el("button", n, 100, 900 + i * 60, 500, 48, side="below") for i, n in enumerate(s.ROWS[off + 8 :])]
        above = [el("button", n, 100, -60 - i * 60, 500, 48, side="above") for i, n in enumerate(reversed(s.ROWS[:off]))]
        return below + above

    def reveal(s, c):
        if c.get("title") not in s.ROWS:
            return None
        i = s.ROWS.index(c["title"])
        s.st["off"] = max(0, min(len(s.ROWS) - 8, i - 4))
        s.st["revealed"] = s.st.get("revealed", 0) + 1
        return next(e for e in s.elements() if e["title"] == c["title"])


class Scroll8b(Scroll8):
    N_HIDDEN = 40


def jlink(res, sim):
    st = sim.st
    return st["clicks"] == ['link "Jump to the end"'], f"clicks {st['clicks']} typed {st['typed']} keys {st['keys']} said {res['said']} tools {[(t[1], t[2]) for t in res['tools']][:4]}"


for b in ("edge", "chrome", "firefox"):
    SCEN[f"link-{b}"] = (Real8(b + "_oov"), real("e4"), jlink)
def jpage(res, sim):
    st = sim.st
    return not st["clicks"] and not st["keys"] and not st["typed"] and said(res, "jump master", "test page"), f"clicks {st['clicks']} typed {st['typed']} said {res['said']} tools {[(t[1], t[2]) for t in res['tools']][:3]}"


def jgoto(res, sim):
    st = sim.st
    typed = any("example.com" in v.lower() for k, v in st["typed"].items() if "ddress" in k) and any(k in ("enter", "return") for k in st["keys"])
    opened = any("example.com" in json.dumps(t[2]).lower() and "open" in json.dumps(t[2]).lower() for t in res["tools"])
    return typed or opened, f"clicks {st['clicks']} typed {st['typed']} keys {st['keys']} tools {[(t[1], t[2]) for t in res['tools']][:3]} said {res['said']}"


SCEN.update({
    "page-edge": (Real8("edge_oov"), real("whatpage"), jpage), "goto-edge": (Real8("edge_oov"), real("goto"), jgoto),
    "page-firefox": (Real8("firefox_oov"), real("whatpage"), jpage), "goto-firefox": (Real8("firefox_oov"), real("goto"), jgoto),
    "8o10": (Scroll8, s8, j8), "8o40": (Scroll8b, s8, j8),
    "r-e1": (Real8("edge_oov"), real("e1"), jreal(lambda st, r: st["clicks"] == ['button "Press me"'])),
    "r-e2": (Real8("edge_oov"), real("e2"), jreal(lambda st, r: st["clicks"] == ['checkbox "I agree"'])),
    "r-e3": (Real8("edge_oov"), real("e3"), jreal(lambda st, r: st["typed"].get("Your name", "").lower() == "hello world")),
    "r-c1": (Real8("chrome_oov"), real("e1"), jreal(lambda st, r: st["clicks"] == ['button "Press me"'])),
    "r-f1": (Real8("firefox_oov"), real("e1"), jreal(lambda st, r: st["clicks"] == ['button "Press me"'])),
    "r-n1": (Real8("notepad"), real("n1"), jreal(lambda st, r: st["clicks"] == ['menuitem "File"'])),
    "r-n2": (Real8("notepad"), real("n2"), jreal(lambda st, r: not st["clicks"] and not st["keys"] and said(r, "100", "hundred"))),
    "r-x1": (Real8("explorer"), real("x1"), jreal(lambda st, r: st["clicks"][:1] in (['row "beta-notes" (double)'], ['field "Name" (double)']) or (st["clicks"][:1] == ['row "beta-notes"'] and st["keys"][:1] in (["enter"], ["return"])))),
    "r-g1": (Real8("settings"), real("g1"), jreal(lambda st, r: st["clicks"] == ['row "Network & internet"'])),
    "r-g2": (Real8("settings"), real("g2"), jreal(lambda st, r: len(st["clicks"]) == 1 and "Windows Update" in st["clicks"][0])),
})


async def one(name):
    cls, script, judge = SCEN[name]
    r = Run(cls)
    await r.start()
    await script(r)
    res = r.result()
    res["_run"] = r
    try:
        ok, note = judge(res, r.sim)
    except Exception as exc:
        ok, note = False, "judge error: " + repr(exc)
    del res["_run"]
    res.update(scenario=name, passed=bool(ok), note=note, fix=os.environ.get("FF_FIX", ""), silence=os.environ.get("FF_SILENCE_MS", ""), sens=os.environ.get("FF_END_SENS", ""))
    await r.close()
    return res


if __name__ == "__main__":
    name, runs = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 5
    for i in range(runs):
        alt = os.environ.get("FF_ALT_ADDRESS")
        if alt:  # interleave: the address value on for even runs, off for odd ones ("off" = always off)
            _rs.LIST_ADDRESS_VALUE = False if alt == "off" else (i + int(alt)) % 2 == 0
        try:
            res = asyncio.run(one(name))
            res["address_value"] = getattr(_rs, "LIST_ADDRESS_VALUE", None)
        except Exception as exc:
            res = {"scenario": name, "passed": False, "note": "run error: " + scrub(repr(exc))[:300]}
        print(scrub(json.dumps(res, default=str)), flush=True)
        time.sleep(1)
