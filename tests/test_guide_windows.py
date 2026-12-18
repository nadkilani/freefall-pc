"""Guide on Windows (#22): the Guide prompts take the client platform and teach
Windows 11; macOS and Linux keep their text byte for byte. Speech errors name
the PC on Windows and keep their Mac text on the Mac."""

import hashlib
import itertools
import re

import pytest

from freefall.audio import local_speech, stt
from freefall.brain.prompt import GUIDE_PROMPT, GUIDE_PROMPT_V1, guide_prompt, system_prompt
from freefall.platforms import this_computer

# sha256 of the prompts before #22 (git b7b5742), so any change to them fails here.
# They were taken when the prompts said "You are Freefall". Pull request 202 made
# the name Jump Master, so the name is put back before the comparison (sha below)
# and everything else in the text is still held to the same bytes.
MAC_GUIDE = "01611d578e2929f995583666e32a21864fce86f8658fcd08444d3c9d3633aa91"
MAC_GUIDE_V1 = "f22792deec3786867b3aa782c34dc29d29ebef53ca6b3dde569582b5d4da3ffd"
# Every Guide variant (draw, elements, grid, visible drawings) in this order.
ALL_VARIANTS = {
    "macos": "e9ade3ec71c269354b5a6de7cafc5588c27fca7fa131531531b88c1a6f18c1cc",
    "linux": "4def7e6a6acb69f0569c28614ba41b2c958babfece7eeae830a7caa4ce615d7c",
}
VARIANTS = list(itertools.product((True, False), (True, False), ("pixels", "norm1000"), (True, False)))
# Words a Windows user must never be taught: macOS keys, places and apps.
MAC_WORDS = re.compile(
    r"\bMac\b|macOS|\b[Cc]md\b|\bCMD\b|Command key|\u2318|Option key|System Settings|System Preferences|"
    r"Spotlight|Finder|Mission Control|\bDock\b"
)


def old_name(text):
    return text.replace("You are Jump Master", "You are Freefall")


def sha(text):
    return hashlib.sha256(old_name(text).encode()).hexdigest()


def variants(platform):
    for draw, elements, space, visible in VARIANTS:
        yield system_prompt(space, guide=True, platform=platform, draw=draw, elements=elements, draw_visible=visible)


def test_mac_guide_prompts_are_unchanged_byte_for_byte():
    assert sha(GUIDE_PROMPT) == MAC_GUIDE and sha(GUIDE_PROMPT_V1) == MAC_GUIDE_V1
    assert guide_prompt("macos") == GUIDE_PROMPT and guide_prompt("macos", draw=False) == GUIDE_PROMPT_V1
    for platform, digest in ALL_VARIANTS.items():
        combo = hashlib.sha256()
        for prompt in variants(platform):
            combo.update(old_name(prompt).encode())
        assert combo.hexdigest() == digest, platform


@pytest.mark.parametrize("draw", [True, False])
def test_windows_guide_teaches_windows_11_with_ctrl_alt_and_win(draw):
    prompt = guide_prompt("windows", draw=draw)
    assert "on their Windows 11 PC" in prompt and "This PC runs Windows 11" in prompt
    for words in ("Start", "taskbar", "File Explorer", "Settings app (Win+I)", "Ctrl+C", "Alt+Tab", "Win+E"):
        assert words in prompt
    assert "Ctrl, Alt, Shift and Win" in prompt


def test_no_windows_guide_variant_mentions_the_mac_or_its_keys():
    for prompt in variants("windows"):
        assert not MAC_WORDS.search(prompt), MAC_WORDS.search(prompt)[0]
        assert "This PC runs Windows 11" in prompt
    # Each variant still carries its own parts after the Windows section.
    assert "Element ids" in system_prompt(guide=True, platform="windows", elements=True)
    assert "0-1000 grid" in system_prompt("norm1000", guide=True, platform="windows")


def test_the_windows_section_is_only_for_windows_and_only_in_guide():
    assert "Windows 11" not in guide_prompt("macos") and "Windows 11" not in guide_prompt("linux")
    assert "This PC runs Windows 11" not in system_prompt(platform="windows")


def test_speech_errors_name_the_pc_on_windows_and_the_mac_on_the_mac():
    assert this_computer("windows") == "this PC" and this_computer("macos") == "this Mac"
    win = stt.no_server_detail("127.0.0.1:8178", OSError(), "windows")
    mac = stt.no_server_detail("127.0.0.1:8178", OSError(), "macos")
    assert "Mac" not in win and "this PC" in win and "Jump Master" in win
    assert "Voice that stays on your Mac" in mac and "Settings > Voice" in mac
    for text in (local_speech.unsupported("windows"), local_speech.no_runtime("windows")):
        assert "Mac" not in text and "make app" not in text and "Jump Master" in text
    assert local_speech.unsupported("macos") == local_speech.UNSUPPORTED
    assert local_speech.no_runtime("macos") == local_speech.NO_RUNTIME


def test_a_missing_model_says_where_to_download_it_on_each_platform(monkeypatch, tmp_path):
    monkeypatch.setattr(local_speech, "python_supported", lambda: True)
    monkeypatch.setattr(local_speech, "runtime_available", lambda: True)
    monkeypatch.setenv("FREEFALL_MODELS_DIR", str(tmp_path))
    win = local_speech.problem("parakeet:v3", "windows")
    mac = local_speech.problem("parakeet:v3", "macos")
    assert "Jump Master's Settings" in win and "Mac" not in win and "Settings > Voice" not in win
    assert mac.endswith("Download it in Settings > Voice, or run: freefall speech-model install parakeet:v3")


def test_the_loopback_refusal_names_the_computer(monkeypatch):
    from brain_host import as_brain_host

    from freefall.server import session

    as_brain_host(monkeypatch, "macos")
    with pytest.raises(stt.LocalURLError, match=r"this Mac only"):
        stt.loopback_url("http://10.0.0.2:8178/v1")
    assert session._voice_settings() == "Settings > Voice"
    as_brain_host(monkeypatch, "windows")
    with pytest.raises(stt.LocalURLError, match=r"this PC only"):
        stt.loopback_url("http://10.0.0.2:8178/v1")
    assert session._voice_settings() == "Jump Master's Settings"


def test_a_guide_session_from_a_windows_client_gets_the_windows_prompt(monkeypatch):
    """The issue's check: a Guide session whose client says platform windows
    plans with a system prompt that names Windows and Ctrl, not the Mac."""
    import asyncio

    from brain_host import as_brain_host
    from freefall.providers.fake import FakeProvider
    from test_elements import FIELD, SEARCH, client, send_table
    from test_server import send, until

    as_brain_host(monkeypatch, "windows")  # a Windows client's brain runs on the same PC
    planner = FakeProvider(script=['say "Press Win+I to open Settings."\n'])
    monkeypatch.setattr("freefall.server.session.get_provider", lambda *_: planner)

    async def run():
        async with client(mode="guide", decider="fake", platform="windows") as (ws, s):
            await send_table(ws, s, FIELD, SEARCH)
            await send(ws, "input.text.append", text="how do I change my wallpaper")
            c = (await until(ws, "computer.commands"))["cmds"][0]
            await send(ws, "computer.command.results", results=[dict(cmd_id=c["cmd_id"], at=1, ok=True)])
            await until(ws, "task.updated", state="done")

    asyncio.run(run())
    system = planner.calls[0]["messages"][0].content
    assert "This PC runs Windows 11" in system and "Ctrl+C" in system
    assert not MAC_WORDS.search(system)
