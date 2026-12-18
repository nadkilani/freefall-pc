"""Adaptive vision frame downscaling in Brain._fit_for_model."""

from __future__ import annotations

from io import BytesIO
from types import SimpleNamespace

from PIL import Image

from freefall.brain.loop import Brain, BrainConfig
from freefall.capture.ring import FrameRing
from freefall.providers.fake import FakeProvider
from freefall.types import Frame


def _big_jpeg(w: int = 1920, h: int = 1080) -> bytes:
    # Draw high-frequency stripes so downscaling genuinely shrinks JPEG size.
    img = Image.new("RGB", (w, h))
    px = img.load()
    for y in range(0, h, 4):
        for x in range(0, w, 4):
            px[x, y] = ((x * 7) % 255, (y * 13) % 255, ((x + y) * 5) % 255)
    buf = BytesIO()
    img.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def _make_brain(space: str = "norm1000", *, native_grid: bool = False):
    provider = FakeProvider([])
    provider.native_grid = native_grid
    ring = FrameRing(4)
    return Brain(
        provider=provider,
        ring=ring,
        executor=SimpleNamespace(),
        gate=SimpleNamespace(held=set()),
        decider=SimpleNamespace(),
        clock=SimpleNamespace(now=lambda: 1.0),
        killswitch=SimpleNamespace(stopped=False, reason=None),
        config=BrainConfig(coordinate_space=space),
    )


def test_downscales_oversized_frame_for_norm1000_and_preserves_logical_size():
    brain = _make_brain("norm1000")
    raw = _big_jpeg(1920, 1080)
    frame = Frame(jpeg=raw, width=1920, height=1080, t=0.0, seq=1)

    with_table = brain._fit_for_model(frame, has_table=True)
    assert (with_table.width, with_table.height) == (1920, 1080)
    assert len(with_table.jpeg) < len(raw)
    decoded = Image.open(BytesIO(with_table.jpeg))
    assert max(decoded.width, decoded.height) == 1024

    without_table = brain._fit_for_model(frame, has_table=False)
    assert (without_table.width, without_table.height) == (1920, 1080)
    decoded2 = Image.open(BytesIO(without_table.jpeg))
    assert max(decoded2.width, decoded2.height) == 1280


def test_downscales_for_native_grid_provider_even_in_pixels_space():
    brain = _make_brain("pixels", native_grid=True)
    raw = _big_jpeg(1920, 1080)
    frame = Frame(jpeg=raw, width=1920, height=1080, t=0.0, seq=1)

    out = brain._fit_for_model(frame, has_table=True)
    assert (out.width, out.height) == (1920, 1080)
    decoded = Image.open(BytesIO(out.jpeg))
    assert max(decoded.width, decoded.height) == 1024


def test_leaves_pixels_space_and_small_frames_untouched():
    px_brain = _make_brain("pixels", native_grid=False)
    raw = _big_jpeg(1920, 1080)
    big = Frame(jpeg=raw, width=1920, height=1080, t=0.0, seq=1)
    assert px_brain._fit_for_model(big, has_table=True) is big

    norm_brain = _make_brain("norm1000")
    small = Frame(jpeg=b"not-needed", width=960, height=540, t=0.0, seq=2)
    assert norm_brain._fit_for_model(small, has_table=True) is small
