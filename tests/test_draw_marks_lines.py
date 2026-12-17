"""The brain and the Windows client agree on the `draw.marks` lines (#12).

clients/core/tests/fixtures/marks_lines.txt lists lines a marks client gets
("ok") and lines it never gets ("no"). The Rust parser test reads the same
file (lines.rs, marks_parse_only_for_a_marks_client). Here: every "ok" line
is exactly what the brain sends (its canonical form) and passes the marks
subset; every "no" line is refused by the brain's parser or by the subset."""
from pathlib import Path

from freefall import draw
from freefall.commands import Command, parse_line

FIXTURE = Path(__file__).resolve().parents[1] / "clients/core/tests/fixtures/marks_lines.txt"


class Table:
    table = "t1"

    def get(self, n):
        return {"role": "button", "title": "Save", "x": 10, "y": 10, "w": 40, "h": 20}


def cases():
    for raw in FIXTURE.read_text(encoding="utf-8").splitlines():
        if raw.strip() and not raw.startswith("//"):
            ok, line = raw.split(" ", 1)
            yield ok, line


def test_the_fixture_is_what_the_brain_sends_a_marks_client():
    seen = 0
    for ok, line in cases():
        cmd = parse_line(line, width=400, height=300, elements=Table())
        if ok == "ok":
            assert isinstance(cmd, Command), line
            assert cmd.raw == line, (cmd.raw, line)
            assert draw.mark_refusal(cmd) is None, line
        else:
            assert ok == "no", line
            assert not isinstance(cmd, Command) or draw.mark_refusal(cmd) is not None, line
        seen += 1
    assert seen >= 20
