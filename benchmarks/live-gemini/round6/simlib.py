"""Shared pieces for the round-five drivers: the simulated practice window."""
from __future__ import annotations
import io, os, sys
SRC = os.environ.get("FREEFALL_SRC", "/tmp/ff6/src")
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
from freefall.live.resolve import ProviderGrounder, Resolver
from freefall.types import Frame
from contextlib import contextmanager
import asyncio, wave

KEY = os.environ["GEMINI_API_KEY"]
W, H = 1280, 800
FIELD = dict(role="field", title="Name", x=420, y=300, w=440, h=40)
BUTTON = dict(role="button", title="Press me", x=420, y=380, w=160, h=48)
CLEAR = dict(role="button", title="Clear", x=600, y=380, w=120, h=48)
CLOSE = dict(role="button", title="Close", x=820, y=212, w=40, h=28)
CLIPS = {"a": "click_press_me.wav", "b": "click_press_me.wav", "c": "type_and_press.wav"}


def scrub(text: object) -> str:
    return str(text).replace(KEY, "[KEY]")


class Sim:
    """The practice window: state, drawing, elements, and what an act line does."""

    def __init__(self, ring: FrameRing, clock: SessionClock):
        self.ring, self.clock = ring, clock
        self.name, self.focus, self.presses = "", False, 0
        self.log: list[dict] = []
        self.tick = ""
        self.push()

    def elements(self) -> list[dict]:
        els = [dict(FIELD, value=self.name), dict(BUTTON), dict(CLEAR), dict(CLOSE)]
        if os.environ.get("SIM_STATUS"):  # the status line as a text element, as an accessibility tree would have it
            els.append(dict(role="text", title=f"Pressed {self.presses} times" if self.presses else "Not pressed yet", x=420, y=466, w=200, h=20))
        return els

    def draw(self) -> bytes:
        im = Image.new("RGB", (W, H), (236, 238, 242))
        d = ImageDraw.Draw(im)
        d.rectangle((380, 200, 900, 560), fill=(255, 255, 255), outline=(120, 120, 120))
        d.rectangle((380, 200, 900, 240), fill=(40, 60, 110))
        d.text((396, 214), "Practice window" + self.tick, fill=(255, 255, 255))
        d.rectangle((820, 212, 860, 240), fill=(200, 60, 60))
        d.text((836, 218), "X", fill=(255, 255, 255))
        d.text((420, 280), "Name", fill=(20, 20, 20))
        d.rectangle((420, 300, 860, 340), fill=(250, 250, 250), outline=(30, 110, 220) if self.focus else (150, 150, 150))
        d.text((430, 314), self.name, fill=(20, 20, 20))
        d.rectangle((420, 380, 580, 428), fill=(30, 110, 220))
        d.text((468, 398), "Press me", fill=(255, 255, 255))
        d.rectangle((600, 380, 720, 428), fill=(225, 225, 225))
        d.text((642, 398), "Clear", fill=(20, 20, 20))
        d.text((420, 470), f"Pressed {self.presses} times" if self.presses else "Not pressed yet", fill=(20, 20, 20))
        if self.tick:
            k = sum(map(ord, self.tick)) * 37 % 1000
            d.rectangle((100 + k, 620, 260 + k, 760), fill=(90, 160, 90))
            d.text((110 + k, 630), "clock" + self.tick, fill=(255, 255, 255))
        out = io.BytesIO()
        im.save(out, "JPEG", quality=70)
        return out.getvalue()

    def push(self) -> None:
        self.ring.push(Frame(self.draw(), W, H, self.clock.now()))

    @staticmethod
    def hit(e: dict, x: int, y: int) -> bool:
        return e["x"] <= x <= e["x"] + e["w"] and e["y"] <= y <= e["y"] + e["h"]

    def apply(self, line: str) -> str:
        p = parse_line(line, width=W, height=H)
        rec = {"t": round(self.clock.now(), 3), "line": line, "on": None}
        self.log.append(rec)
        if not isinstance(p, Command):
            return f"{line} (failed: not a command)"
        if p.verb == "click":
            x, y = p.args["x"], p.args["y"]
            self.focus = False
            if self.hit(BUTTON, x, y):
                self.presses += 1
                rec["on"] = "Press me"
            elif self.hit(FIELD, x, y):
                self.focus = True
                rec["on"] = "Name"
            elif self.hit(CLEAR, x, y):
                self.name = ""
                rec["on"] = "Clear"
            elif self.hit(CLOSE, x, y):
                rec["on"] = "Close"
            else:
                rec["on"] = "nothing"
        elif p.verb == "type":
            rec["on"] = "Name" if self.focus else "nothing (no field focused)"
            if self.focus:
                self.name += p.args["text"]
        else:
            rec["on"] = p.verb
        self.push()
        return f"{line} (ok)"




def clip(name: str) -> bytes:
    with wave.open(os.path.join(os.environ.get("CLIPS", "/tmp/bench/clips"), name), "rb") as w:
        return w.readframes(w.getnframes())


def make(model: str, *, table: bool = True, backend_cls=GeminiLiveBackend, agent_kw=None, **bkw):
    """A LiveAgent on the real backend with the simulated session. Returns (agent, sim, session, backend)."""
    cfg = Config()
    ring, clock = FrameRing(), SessionClock()
    sim = Sim(ring, clock)

    async def ax_query():
        return sim.elements()

    async def live_act(lines):
        await asyncio.sleep(0.02)
        return [sim.apply(line) for line in lines]

    @contextmanager
    def live_turn():
        yield True

    emitted = []

    async def emit(kind, **kw):
        emitted.append((round(clock.now(), 3), kind))

    class Session:
        pass

    s = Session()
    s.ring, s.clock, s.live_act, s.live_turn, s.emit = ring, clock, live_act, live_turn, emit
    s.frames_held, s.cfg, s.live, s.emitted = None, cfg, None, emitted
    backend = backend_cls(model, api_key=KEY, silence_ms=cfg.live_silence_ms, **bkw)
    grounder = ProviderGrounder(cfg.grounder, cfg) if cfg.grounder else None
    resolver = Resolver(ax_query if table else None, grounder, ring.newest, chooser=None, ring=ring)
    return LiveAgent(s, backend, resolver, None, **(agent_kw or {})), sim, s, backend
