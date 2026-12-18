"""Live examines each screen frame (decode and compare with the last one sent)
on a worker thread, so a tool call or audio arriving meanwhile is not held up.

The comparison keeps the last sent frame's thumbnail instead of building it
again, and must give exactly what the comparison of two full frames gave. A
hold that starts while a frame is being examined still keeps that frame from
the model."""

import asyncio
import random
from io import BytesIO
from unittest.mock import Mock

from PIL import Image, ImageChops, ImageDraw

from freefall.live.agent import LiveAgent, diff_box, diff_thumbs, frame_thumb
from freefall.live.fake import FakeLiveBackend
from freefall.types import Frame


def full_frame_diff(prev, cur, threshold=24):
    """The comparison as it was before thumbnails were kept."""
    if prev is None or prev.size != cur.size:
        return 1.0, (0, 0, cur.width, cur.height)
    w = 160
    h = max(1, round(cur.height * w / cur.width))
    a = prev.convert("L").resize((w, h))
    b = cur.convert("L").resize((w, h))
    d = ImageChops.difference(a, b).point(lambda v: 255 if v > threshold else 0)
    box = d.getbbox()
    if box is None:
        return 0.0, None
    sx, sy = cur.width / w, cur.height / h
    full = (int(box[0] * sx), int(box[1] * sy), int(box[2] * sx) + 1, int(box[3] * sy) + 1)
    return (box[2] - box[0]) * (box[3] - box[1]) / (w * h), full


def test_kept_thumbnails_compare_exactly_as_full_frames_did():
    rng = random.Random(7)
    for size in [(1280, 800), (873, 577), (160, 3)]:
        base = Image.new("RGB", size, (200, 200, 200))
        for _ in range(25):
            cur = base.copy()
            draw = ImageDraw.Draw(cur)
            for _ in range(rng.randrange(0, 4)):
                x, y = rng.randrange(size[0]), rng.randrange(size[1])
                fill = tuple(rng.randrange(256) for _ in range(3))
                draw.rectangle([x, y, x + rng.randrange(1, 300), y + rng.randrange(1, 100)], fill=fill)
            want = full_frame_diff(base, cur)
            assert diff_box(base, cur) == want
            assert diff_thumbs(frame_thumb(base), base.size, frame_thumb(cur), cur.size) == want


def test_a_new_size_is_a_whole_change_even_with_the_same_thumbnail_size():
    a, b = Image.new("RGB", (1280, 800)), Image.new("RGB", (1281, 800))
    assert frame_thumb(a).size == frame_thumb(b).size
    assert diff_thumbs(frame_thumb(a), a.size, frame_thumb(b), b.size) == (1.0, (0, 0, 1281, 800))
    assert diff_thumbs(None, None, frame_thumb(b), b.size) == (1.0, (0, 0, 1281, 800))


def jpeg(color) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (64, 40), color).save(buf, "JPEG")
    return buf.getvalue()


def test_a_hold_that_starts_while_a_frame_is_examined_keeps_it_from_the_model():
    frames = [Frame(jpeg("black"), 64, 40, 0.0, seq=1)]
    held = []

    async def wait_for(pred, timeout=5):
        while not pred(frames[-1]):
            await asyncio.sleep(0.01)
        return frames[-1]

    session = Mock()
    session.clock.now = lambda: 0.0
    session.ring.wait_for = wait_for
    session.ring.newest = lambda: frames[-1]
    session.frame_hold = lambda f: ("password field", 0.0) if held else None
    backend = FakeLiveBackend()
    sent = []

    async def send_frame(frame, note=""):
        sent.append(frame.seq)
        return True

    backend.send_frame = send_frame
    agent = LiveAgent(session, backend, None, None)
    examine = agent._examine

    def examine_then_hold(f, prev, prev_size):
        out = examine(f, prev, prev_size)
        if f.seq == 2:
            held.append(True)  # the client holds frames while this one is examined
        return out

    agent._examine = examine_then_hold

    async def go():
        loop = asyncio.create_task(agent._frames())
        for _ in range(100):
            await asyncio.sleep(0.01)
            if sent:
                break
        assert sent == [1]  # not held: sent
        agent.last_act_t = None
        frames.append(Frame(jpeg("white"), 64, 40, 0.0, seq=2))
        for _ in range(300):
            await asyncio.sleep(0.01)
            if agent.metrics.frames_skipped:
                break
        loop.cancel()
        try:
            await loop
        except asyncio.CancelledError:
            pass

    asyncio.run(go())
    assert sent == [1]
    assert agent.metrics.frames_skipped >= 1
