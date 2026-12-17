"""The planner is told the user's local date, weekday and time each turn.

Without it a task such as "add a meeting tomorrow at 3" or "what day is
Friday" had no date to start from. No time zone name is sent.
"""

import asyncio
from datetime import datetime, timedelta, timezone

from freefall.brain.prompt import build_context
from freefall.types import Frame
from test_brain import _live


def _context(**kw):
    return build_context(
        task="t", frame=Frame(b"", 100, 100, 0), turn=1, max_turns=3, held="none", confirmed=[], feedback=[], **kw
    )


def test_each_turn_tells_the_planner_the_local_date_weekday_and_time():
    brain, provider, _, _ = _live(["click 10 20\n", 'done "ok"\n'])
    times = iter([datetime(2026, 12, 17, 14, 5), datetime(2026, 12, 18, 0, 1)])
    brain.local_now = lambda: next(times)
    asyncio.run(brain.run("add a meeting tomorrow"))
    first, second = (call["messages"][1].content for call in provider.calls[:2])
    assert "Local date and time: Thursday 2026-12-17 14:05" in first
    assert "Local date and time: Friday 2026-12-18 00:01" in second


def test_the_time_carries_no_time_zone_name():
    aware = datetime(2026, 3, 1, 9, 30, tzinfo=timezone(timedelta(hours=-5), "EST"))
    line = next(x for x in _context(now=aware).splitlines() if x.startswith("Local date and time"))
    assert line == "Local date and time: Sunday 2026-03-01 09:30"
    assert "Local date and time" not in _context()
