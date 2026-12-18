"""First-miss diagnostic feedback and auto-zoom on no-effect clicks in BrainLoop."""

from __future__ import annotations

from io import BytesIO
from types import SimpleNamespace

from PIL import Image

from freefall.brain.loop import Brain, BrainConfig
from freefall.capture.ring import FrameRing
from freefall.providers.fake import FakeProvider
from freefall.types import Frame


def _jpeg_bytes(w: int = 400, h: int = 300) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (w, h), (30, 60, 90)).save(buf, "JPEG", quality=80)
    return buf.getvalue()


def _make_brain(*, dry_run: bool = False, guide: bool = False):
    ring = FrameRing(4)
    ring.push(Frame(jpeg=_jpeg_bytes(), width=400, height=300, t=0.0, seq=1, changed=True))
    brain = Brain(
        provider=FakeProvider([]),
        ring=ring,
        executor=SimpleNamespace(),
        gate=SimpleNamespace(held=set()),
        decider=SimpleNamespace(),
        clock=SimpleNamespace(now=lambda: 1.0),
        killswitch=SimpleNamespace(stopped=False, reason=None),
        config=BrainConfig(dry_run=dry_run, guide=guide),
    )
    return brain, ring


def test_first_miss_click_adds_feedback_and_zoom_crop():
    brain, ring = _make_brain()
    changes0 = ring.changes
    brain._turn_actions = ["click 200 150"]
    brain._turn_click_px = (200, 150)
    brain._turn_mutated = True

    brain._track_repeats(changes0)

    assert len(brain.extra_images) == 1
    assert "missed click zoom" in brain.extra_images[0].label
    assert brain.extra_images[0].width > 0 and brain.extra_images[0].height > 0
    assert any("did not visibly change the screen" in f and "zoomed crop" in f for f in brain.feedback)


def test_changed_screen_does_not_add_miss_feedback_or_zoom():
    brain, ring = _make_brain()
    changes0 = ring.changes
    ring.push(Frame(jpeg=_jpeg_bytes(), width=400, height=300, t=0.1, seq=2, changed=True))
    brain._turn_actions = ["click 200 150"]
    brain._turn_click_px = (200, 150)
    brain._turn_mutated = True

    brain._track_repeats(changes0)

    assert brain.extra_images == []
    assert brain.feedback == []


def test_dry_run_and_guide_never_emit_first_miss_feedback():
    for kwargs in ({"dry_run": True}, {"guide": True}):
        brain, ring = _make_brain(**kwargs)
        changes0 = ring.changes
        brain._turn_actions = ["click 200 150"]
        brain._turn_click_px = (200, 150)
        brain._turn_mutated = True

        brain._track_repeats(changes0)

        assert brain.extra_images == []
        assert brain.feedback == []


def test_non_click_miss_adds_feedback_without_zoom():
    brain, ring = _make_brain()
    changes0 = ring.changes
    brain._turn_actions = ["press return"]
    brain._turn_click_px = None
    brain._turn_mutated = True

    brain._track_repeats(changes0)

    assert brain.extra_images == []
    assert any("did not visibly change the screen" in f and "zoomed crop" not in f for f in brain.feedback)


def test_refused_command_with_existing_feedback_does_not_stack_miss_diagnostic():
    brain, ring = _make_brain()
    changes0 = ring.changes
    brain._turn_actions = ["press ctrl+shift+left"]
    brain._turn_click_px = None
    brain._turn_mutated = True
    brain.feedback.append("press ctrl+shift+left refused (background_modifiers)")

    brain._track_repeats(changes0)

    assert brain.extra_images == []
    assert len(brain.feedback) == 1
    assert "background_modifiers" in brain.feedback[0]


def test_gemini_computer_use_scales_against_full_screen_not_zoom_crop():
    from freefall.providers.gemini_computer_use import action_to_lines

    full = Frame(jpeg=_jpeg_bytes(1920, 1080), width=1920, height=1080, t=0.0, seq=1)
    crop = Frame(jpeg=_jpeg_bytes(640, 640), width=640, height=640, t=0.0, label="missed click zoom (0, 0, 240, 240)")
    images = [full, crop]
    screen_frame = next((img for img in reversed(images) if not img.label), images[-1])
    assert (screen_frame.width, screen_frame.height) == (1920, 1080)
    lines = action_to_lines("click_at", {"x": 500, "y": 500}, width=screen_frame.width, height=screen_frame.height)
    assert lines == ["click 960 540"]
