"""The screen benchmark (pc/bench_screen.py, run by hand on Windows) prints a
table a person can read, with the caps the client states (#6)."""
import re
from pathlib import Path

import bench_screen

SESSION_RS = Path(__file__).resolve().parents[2] / "clients/core/src/session.rs"

ROWS = [
    dict(client="old\\freefall-windows.exe", change_to_frame_ms=(812, 1010), frame_to_action_ms=(31, 48),
         idle_frames_per_minute=40, idle_bytes_per_minute=812_345),
    dict(client="new\\freefall-windows.exe", change_to_frame_ms=(260, 410), frame_to_action_ms=(30, 44),
         idle_frames_per_minute=40, idle_bytes_per_minute=800_000),
]


def test_one_row_a_client_with_named_columns_and_the_caps():
    lines = bench_screen.table(ROWS).splitlines()
    assert lines[0].split("  ")[0] == "Client" and "Change to frame ms" in lines[0]
    assert "median / 95th" in lines[1]
    assert lines[2].startswith("old\\freefall-windows.exe") and "812 / 1010" in lines[2] and lines[2].endswith("0.8")
    assert lines[3].startswith("new\\freefall-windows.exe") and "260 / 410" in lines[3]
    assert lines[-1] == "Caps: at most 240 frames and 123 MB a minute."
    # Columns line up.
    assert lines[2].index("812") == lines[3].index("260") == lines[0].index("Change")


def test_the_caps_shown_are_the_clients_own():
    src = SESSION_RS.read_text(encoding="utf-8")
    per_sec = int(re.search(r"MAX_FRAME_BYTES_PER_SEC: u64 = ([\d_]+);", src)[1].replace("_", ""))
    min_ms = int(re.search(r"MIN_REFRESH: Duration = Duration::from_millis\((\d+)\);", src)[1])
    assert bench_screen.CAP_BYTES_PER_MINUTE == per_sec * 60
    assert bench_screen.CAP_FRAMES_PER_MINUTE == 60_000 // min_ms


def test_percentiles_are_whole_milliseconds():
    assert bench_screen.stats([10.2, 11.0, 12.6, 30.0]) == (12, 27)
