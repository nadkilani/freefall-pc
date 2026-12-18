"""Adaptive pixels-space vision downscaling and exact coordinate rescaling."""

from __future__ import annotations

from io import BytesIO
from types import SimpleNamespace

from PIL import Image

from freefall.brain.loop import Brain, BrainConfig
from freefall.capture.ring import FrameRing
from freefall.commands import Command
from freefall.elements import parse_table
from freefall.providers.fake import FakeProvider
from freefall.types import Frame


def _big_jpeg(w: int = 1920, h: int = 1080) -> bytes:
    img = Image.new("RGB", (w, h))
    px = img.load()
    for y in range(0, h, 4):
        for x in range(0, w, 4):
            px[x, y] = ((x * 7) % 255, (y * 13) % 255, ((x + y) * 5) % 255)
    buf = BytesIO()
    img.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def _make_brain(space: str = "pixels", *, native_grid: bool = False):
    provider = FakeProvider([])
    provider.native_grid = native_grid
    return Brain(
        provider=provider,
        ring=FrameRing(4),
        executor=SimpleNamespace(),
        gate=SimpleNamespace(held=set()),
        decider=SimpleNamespace(),
        clock=SimpleNamespace(now=lambda: 1.0),
        killswitch=SimpleNamespace(stopped=False, reason=None),
        config=BrainConfig(coordinate_space=space),
    )


def test_fit_pixels_frame_downscales_for_pixels_providers_only():
    raw = _big_jpeg(1920, 1080)
    frame = Frame(jpeg=raw, width=1920, height=1080, t=0.0, seq=1)

    px_brain = _make_brain("pixels")
    with_table = px_brain._fit_pixels_frame(frame, has_table=True)
    assert (with_table.width, with_table.height) == (1024, 576)
    assert len(with_table.jpeg) < len(raw)

    without_table = px_brain._fit_pixels_frame(frame, has_table=False)
    assert (without_table.width, without_table.height) == (1280, 720)

    # norm1000 and native_grid providers are untouched by _fit_pixels_frame.
    assert _make_brain("norm1000")._fit_pixels_frame(frame, has_table=True) is frame
    assert _make_brain("pixels", native_grid=True)._fit_pixels_frame(frame, has_table=True) is frame


def test_rescale_command_maps_pixel_commands_and_leaves_element_commands_intact():
    sx, sy = 1920 / 1024, 1080 / 576
    click = Command("click", {"x": 512, "y": 288, "button": "left", "count": 1}, "click 512 288")
    scaled = Brain._rescale_command(click, sx, sy, 1920, 1080)
    assert scaled.args["x"] == 960 and scaled.args["y"] == 540

    drag = Command("drag", {"x1": 100, "y1": 100, "x2": 512, "y2": 288}, "drag 100 100 512 288")
    scaled_drag = Brain._rescale_command(drag, sx, sy, 1920, 1080)
    assert (scaled_drag.args["x2"], scaled_drag.args["y2"]) == (960, 540)

    inspect = Command("inspect", {"x": 256, "y": 144, "w": 128, "h": 72}, "inspect 256 144 128 72")
    scaled_inspect = Brain._rescale_command(inspect, sx, sy, 1920, 1080)
    assert (scaled_inspect.args["x"], scaled_inspect.args["y"], scaled_inspect.args["w"], scaled_inspect.args["h"]) == (
        480,
        270,
        240,
        135,
    )

    el_cmd = Command("el_press", {"el": 3, "x": 960, "y": 540, "element": {"role": "button"}}, "press #3")
    assert Brain._rescale_command(el_cmd, sx, sy, 1920, 1080) is el_cmd


def test_element_table_lines_scales_centers_when_display_size_given():
    table = parse_table(
        {
            "table": "t1",
            "frame_seq": 1,
            "frame": [1920, 1080],
            "elements": [{"n": 1, "role": "button", "title": "Send", "x": 920, "y": 520, "w": 80, "h": 40}],
        }
    )
    assert table.lines("pixels") == ['#1 button "Send" @960,540']
    assert table.lines("pixels", display_size=(1024, 576)) == ['#1 button "Send" @512,288']
