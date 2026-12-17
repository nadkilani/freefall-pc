"""Drive the real LiveAgent against the real Gemini Live service with a simulated session.

    python live_agent_bench.py <repo-src-dir> <model> <task> <clip-dir> [--runs 5]

The session is simulated: a drawn 1280x800 practice window (a Name field and a
"Press me" button) that changes when an act line runs, an element table that
matches it (answered to ax.query), and the act tool answered from that window.
The agent, its frame pacing, its screen lists, its resolver and the backend
are the repository's own code. GEMINI_API_KEY is read from the environment
and never printed. One JSON line per run.

Tasks:
  a  spoken "Click the Press me button.", element table present
  b  the same with no element table (no ax.query), so descriptions go to the grounder
  c  spoken "Type hello in the Name field, then click the Press me button.", table present
"""

from __future__ import annotations

import argparse
import asyncio
import io
import json
import os
import sys
import time
import wave
from contextlib import contextmanager
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("src")
ap.add_argument("model")
ap.add_argument("task", choices=["a", "b", "c"])
ap.add_argument("clips")
ap.add_argument("--runs", type=int, default=5)
args = ap.parse_args()
sys.path.insert(0, args.src)

import certifi  # noqa: E402

CA = os.environ.get("SSL_CERT_FILE", "")
if CA and os.path.exists(CA):
    certifi.where = lambda: CA  # a proxy that re-terminates TLS

from PIL import Image, ImageDraw  # noqa: E402

from freefall.capture.ring import FrameRing  # noqa: E402
from freefall.clock import SessionClock  # noqa: E402
from freefall.commands import Command, parse_line  # noqa: E402
from freefall.config import Config  # noqa: E402
from freefall.live.agent import LiveAgent  # noqa: E402
from freefall.live.gemini import GeminiLiveBackend  # noqa: E402
from freefall.live.resolve import ProviderGrounder, Resolver  # noqa: E402
from freefall.types import Frame  # noqa: E402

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
        self.push()

    def elements(self) -> list[dict]:
        return [dict(FIELD, value=self.name), dict(BUTTON), dict(CLEAR), dict(CLOSE)]

    def draw(self) -> bytes:
        im = Image.new("RGB", (W, H), (236, 238, 242))
        d = ImageDraw.Draw(im)
        d.rectangle((380, 200, 900, 560), fill=(255, 255, 255), outline=(120, 120, 120))
        d.rectangle((380, 200, 900, 240), fill=(40, 60, 110))
        d.text((396, 214), "Practice window", fill=(255, 255, 255))
        d.rectangle((820, 212, 860, 240), fill=(200, 60, 60))
        d.text((836, 218), "X", fill=(255, 255, 255))
        d.text((420, 280), "Name", fill=(20, 20, 20))
        d.rectangle(
            (420, 300, 860, 340), fill=(250, 250, 250), outline=(30, 110, 220) if self.focus else (150, 150, 150)
        )
        d.text((430, 314), self.name, fill=(20, 20, 20))
        d.rectangle((420, 380, 580, 428), fill=(30, 110, 220))
        d.text((468, 398), "Press me", fill=(255, 255, 255))
        d.rectangle((600, 380, 720, 428), fill=(225, 225, 225))
        d.text((642, 398), "Clear", fill=(20, 20, 20))
        d.text((420, 470), f"Pressed {self.presses} times" if self.presses else "Not pressed yet", fill=(20, 20, 20))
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


async def run(model: str, task: str) -> dict:
    cfg = Config()
    ring, clock = FrameRing(), SessionClock()
    sim = Sim(ring, clock)
    emitted: list[str] = []

    async def ax_query():
        return sim.elements()

    async def live_act(lines):
        await asyncio.sleep(0.02)  # the client acknowledges in about 20 ms
        return [sim.apply(line) for line in lines]

    @contextmanager
    def live_turn():
        yield True

    async def emit(kind, **kw):
        emitted.append(kind)

    class Session:
        pass

    s = Session()
    s.ring, s.clock, s.live_act, s.live_turn, s.emit = ring, clock, live_act, live_turn, emit
    s.frames_held, s.cfg, s.live = None, cfg, None
    backend = GeminiLiveBackend(model, api_key=KEY, silence_ms=cfg.live_silence_ms)
    grounder = ProviderGrounder(cfg.grounder, cfg) if cfg.grounder else None
    resolver = Resolver(ax_query if task != "b" else None, grounder, ring.newest, chooser=None, ring=ring)
    agent = LiveAgent(s, backend, resolver, None)
    out: dict = {"model": model, "task": task, "errors": []}
    try:
        await agent.start()
    except Exception as exc:
        out["errors"].append("start: " + scrub(exc))
        return out
    await asyncio.sleep(2.5)  # the first frame and the first screen list go out
    with wave.open(str(Path(args.clips) / CLIPS[task]), "rb") as w:
        pcm = w.readframes(w.getnframes())
    step = 960 * 2  # 40 ms at 24 kHz
    for i in range(0, len(pcm), step):
        agent.feed_audio(pcm[i : i + step])
        await asyncio.sleep(0.04)
    speech_end = clock.now()
    want = 1 if task != "c" else 2  # act lines that must land
    deadline = speech_end + 14
    while clock.now() < deadline:  # the microphone stays open: silence
        agent.feed_audio(b"\0" * step)
        await asyncio.sleep(0.04)
        quiet = clock.now() - max(agent.last_tool_t, speech_end)
        if len(sim.log) >= want and not agent.tasks and quiet > 4.0:
            break
    rows = [r.row() for r in agent.metrics.requests]
    lines = [r.line() for r in agent.metrics.requests]
    out.update(
        speech_end_t=round(speech_end, 3),
        requests=rows,
        request_lines=lines,
        tool_calls=agent.metrics.tool_calls,
        acts=sim.log,
        final={"name": sim.name, "presses": sim.presses},
        lists_sent=agent.metrics.lists_sent,
        list_chars=agent.metrics.list_chars,
        frames_sent=agent.metrics.frames_sent,
        repeats_skipped=agent.repeats_skipped,
        repeated_calls=agent.repeated_calls,
        finds=dict(resolver.stats),
        grounder_calls=getattr(grounder, "calls", 0),
        heard=agent.user_text,
        said=agent.agent_text,
        trace=agent.trace[-40:],
        emitted=emitted,
    )
    out["errors"] += [scrub(e) for e in agent.metrics.errors]
    try:
        await agent.close()
    except Exception as exc:
        out["errors"].append("close: " + scrub(exc))
    return out


for n in range(args.runs):
    try:
        res = asyncio.run(run(args.model, args.task))
    except Exception as exc:
        res = {"model": args.model, "task": args.task, "errors": ["run: " + scrub(repr(exc))[:400]]}
    print(scrub(json.dumps(res, default=str)), flush=True)
    if n + 1 < args.runs:
        time.sleep(3)
