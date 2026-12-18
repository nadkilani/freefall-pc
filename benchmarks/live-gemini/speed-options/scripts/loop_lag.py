"""How long the event loop is blocked while Live's frame loop handles real-size frames.

    PYTHONPATH=src .venv/bin/python benchmarks/live-gemini/speed-options/scripts/loop_lag.py 2560x1440

The client pushes a changed frame every 0.25 s (its cap while the screen
changes) for 8 s and the agent stays in its post-act burst. A probe wakes every
2 ms and records how late it ran: what a tool call or an audio chunk arriving
at that moment would wait before anything looked at it. Run it with PYTHONPATH
on an older checkout's src/ for the before."""

import asyncio
import contextlib
import random
import sys
import time
from io import BytesIO
from unittest.mock import Mock

from PIL import Image, ImageDraw

from freefall.live.agent import LiveAgent
from freefall.live.fake import FakeLiveBackend
from freefall.types import Frame


def screen(w: int, h: int, seed: int) -> bytes:
    """A busy, text-like screen as a JPEG."""
    rng = random.Random(seed)
    im = Image.new("RGB", (w, h), (245, 245, 245))
    draw = ImageDraw.Draw(im)
    for i in range(400):
        x, y = rng.randrange(w), rng.randrange(h)
        fill = tuple(rng.randrange(256) for _ in range(3))
        draw.rectangle([x, y, x + rng.randrange(20, 200), y + rng.randrange(8, 30)], fill=fill)
        draw.text((x, y), f"Lorem ipsum {i}", fill=(0, 0, 0))
    out = BytesIO()
    im.save(out, "JPEG", quality=80)
    return out.getvalue()


def pct(xs: list[float], q: float) -> float:
    return xs[min(len(xs) - 1, int(len(xs) * q))]


async def main(w: int, h: int) -> None:
    jpegs = [screen(w, h, i) for i in range(6)]
    frames: list[Frame] = []
    new = asyncio.Event()

    async def wait_for(pred, timeout=5):
        while not (frames and pred(frames[-1])):
            new.clear()
            try:
                await asyncio.wait_for(new.wait(), timeout)
            except TimeoutError:
                return None
        return frames[-1]

    session = Mock()
    session.clock.now = time.monotonic
    session.frame_hold = lambda f: None
    session.frames_held = None
    session.ring.newest = lambda: frames[-1] if frames else None
    session.ring.wait_for = wait_for
    backend = FakeLiveBackend()
    backend.burst_fps = backend.max_fps = 4.0  # every changed frame is examined
    sent: list[int] = []

    async def send_frame(f, note=""):
        sent.append(f.seq)
        return True

    backend.send_frame = send_frame
    agent = LiveAgent(session, backend, None, None)
    agent.last_act_t = agent.last_tool_t = time.monotonic() + 1e6  # stay in the burst
    loop_task = asyncio.create_task(agent._frames())

    lags: list[float] = []
    stop = False

    async def probe():
        while not stop:
            t = time.perf_counter()
            await asyncio.sleep(0.002)
            lags.append((time.perf_counter() - t - 0.002) * 1000)

    probing = asyncio.create_task(probe())
    for i in range(32):
        frames.append(Frame(jpegs[i % len(jpegs)], w, h, time.monotonic(), seq=i + 1))
        new.set()
        await asyncio.sleep(0.25)
    stop = True
    await probing
    loop_task.cancel()
    with contextlib.suppress(BaseException):
        await loop_task
    lags.sort()
    blocked = sum(x for x in lags if x > 5)
    print(
        f"{w}x{h}: frames sent {len(sent)}; loop delay p50 {pct(lags, 0.5):.1f} ms, p99 {pct(lags, 0.99):.1f} ms, "
        f"max {lags[-1]:.1f} ms; time blocked over 5 ms: {blocked:.0f} ms of 8000"
    )


if __name__ == "__main__":
    size = sys.argv[1] if len(sys.argv) > 1 else "2560x1440"
    width, height = (int(v) for v in size.split("x"))
    asyncio.run(main(width, height))
