"""Every line the brain accepts and sends to a Rust client parses there to the same action.

The brain sends a command's `raw` line (computer.commands; a Backspace or
Delete key line spelled out, dispatch.client_line); the Windows and
Linux clients parse it again with clients/core/src/lines.rs. A line the
brain checked and the client refuses, or reads as other coordinates, text
or keys, would act differently from what the gate saw. This test renders
the lines (model-written lines through parse_line, and instant plans) into
clients/core/tests/fixtures/brain_lines.json; clients/core/tests/brain_lines.rs
parses each one in Rust and compares. Regenerate after a grammar change with

    .venv/bin/python tests/test_client_line_roundtrip.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from freefall import instant
from freefall.commands import Command, parse_line
from freefall.server.dispatch import client_line

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "clients/core/tests/fixtures/brain_lines.json"
# Which Windows key the brain's gate reads for each name, on a Windows brain
# and on any other: clients/windows/tests/brain_keys.rs checks the Windows
# client presses that key, or refuses a name the two hosts read differently.
KEY_FIXTURE = ROOT / "clients/core/tests/fixtures/brain_keys.txt"
KEY_NAMES = ["delete", "Delete", "backspace", "bksp", "del", "forwarddelete", "return", "escape", "tab", "a"]

# As models write them; the brain sends each one as cleaned, not rewritten.
MODEL_LINES = [
    "move 640 360",
    "hover 3 4",
    "click 10 20",
    "CLICK 10, 20",
    "click(10, 20)",
    "click 10.6 20.5",
    "click 10 20 right x2",
    "right_click 3 4",
    "double 10 20",
    "double_click 3 4",
    "drag 1 2 300 400",
    "scroll 100 200 0 -360",
    'type "hello"',
    'type "hello \\"you\\"\\n"',
    "type 'it\\'s'",
    'type "C:\\\\temp\\\\new"',
    'type: "a"',
    "type hello world",
    "write 'hi'",
    'type "a\\tb"',
    "press return",
    "press enter",
    "press cmd+shift+t",
    "hotkey ctrl + t",
    "press cmd++",
    "press ctrl+,",
    "press ctrl+`",
    "press backspace",
    "press escape",
    "press f5",
    "hold shift",
    "release shift",
    "hold mouse",
    "hold mouse right",
    "release mouse",
    "release all",
    "wait 500",
    "sleep 250 ms",
    'open "Notepad"',
    'open "https://example.org"',
    'say "done soon"',
    'done "finished"',
    'note "remember"',
    "inspect 10 10 20 20",
    'open "C:\\\\Users\\\\me"',
]
# Instant commands, as instant.plan writes them.
SPOKEN = [
    "press backspace",
    "press ctrl+backspace",
    "press delete",
    "press ctrl++",
    "press plus",
    "press comma",
    "press ctrl+,",
    "press ctrl+.",
    "press backtick",
    "press ctrl+`",
    "press ctrl shift t",
    "zoom in",
    "zoom out",
    "next tab",
    "scroll down",
    "scroll up 3 lines",
    'type "She said "hi" twice"',
    "type hello world",
    "open Notepad",
]


def expected(cmd: Command) -> dict:
    a = cmd.args
    out: dict = {"line": client_line(cmd, "windows"), "verb": cmd.verb}
    if cmd.verb in {"move", "double", "click", "scroll"}:
        out["xy"] = [a["x"], a["y"]]
    if cmd.verb == "drag":
        out["xy"] = [a["x1"], a["y1"], a["x2"], a["y2"]]
    if cmd.verb == "scroll":
        out["xy"] += [a["dx"], a["dy"]]
    if cmd.verb == "click":
        out["button"], out["count"] = a["button"], a["count"]
    if cmd.verb in {"type", "open"}:
        out["text"] = a["text"]
    if cmd.verb == "press":
        out["keys"] = len(a["keys"])
    if cmd.verb == "wait":
        out["ms"] = a["ms"]
    return out


def render() -> list[dict]:
    lines = [parse_line(line, width=1280, height=800) for line in MODEL_LINES]
    for spoken in SPOKEN:
        intent = instant.match(spoken, platform="windows")
        assert intent is not None, spoken
        lines += [parse_line(line, width=1280, height=800) for line in instant.plan(intent, 1280, 800, (5, 6))]
    assert all(isinstance(c, Command) for c in lines), [c for c in lines if not isinstance(c, Command)]
    return [expected(c) for c in lines]


def render_keys(monkeypatch) -> str:
    """name<TAB>key on a Windows brain<TAB>key on a Mac or Linux brain, as hex virtual keys."""
    from brain_host import as_brain_host

    from freefall.act import keys
    from freefall.act.windows import VK_NAMES

    read = {}
    for host in ("windows", "macos"):
        as_brain_host(monkeypatch, host)
        read[host] = {name: VK_NAMES[keys.normalize_key(name)] for name in KEY_NAMES}
    rows = [f"{name}\t{read['windows'][name]:#04x}\t{read['macos'][name]:#04x}" for name in KEY_NAMES]
    return "# Written by tests/test_client_line_roundtrip.py; checked by clients/windows/tests/brain_keys.rs\n" + \
        "\n".join(rows) + "\n"


def test_the_windows_key_fixture_is_what_the_brain_reads(monkeypatch):
    assert KEY_FIXTURE.read_text(encoding="utf-8") == render_keys(monkeypatch), (
        "regenerate: python tests/test_client_line_roundtrip.py"
    )


def dump(rows: list[dict]) -> str:
    return json.dumps(rows, ensure_ascii=False, indent=1) + "\n"


def test_the_rust_client_fixture_is_what_the_brain_sends(monkeypatch):
    from brain_host import as_brain_host

    as_brain_host(monkeypatch, "windows")
    assert FIXTURE.read_text(encoding="utf-8") == dump(render()), (
        "regenerate: python tests/test_client_line_roundtrip.py"
    )


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent))
    import pytest

    from brain_host import as_brain_host

    mp = pytest.MonkeyPatch()
    as_brain_host(mp, "windows")
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(dump(render()), encoding="utf-8")
    mp.undo()
    KEY_FIXTURE.write_text(render_keys(mp), encoding="utf-8")
    mp.undo()
    print(f"wrote {FIXTURE.relative_to(ROOT)}")
