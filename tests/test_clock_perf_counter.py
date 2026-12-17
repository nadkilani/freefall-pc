"""The six clocks and stream timings run on time.perf_counter (#45): on Windows
time.monotonic moves in 15.6 ms steps, so a step's dispatch or transport time
would read 0 or 15.6. The two must share a base, because the loop converts
stream marks with SessionClock.from_mono."""

import time

from freefall.clock import SessionClock
from freefall.providers.base import StreamTiming


def test_session_clock_and_stream_timing_share_perf_counter(monkeypatch):
    ticks = iter([100.0, 100.25, 100.5, 100.75, 101.0])
    monkeypatch.setattr(time, "perf_counter", lambda: next(ticks))
    monkeypatch.setattr(time, "monotonic", lambda: 5.0)  # a coarse clock that never moves
    clock = SessionClock()  # 100.0
    timing = StreamTiming()  # request_start 100.25
    timing.mark_headers()  # 100.5
    assert clock.from_mono(timing.request_start) == 0.25
    assert clock.from_mono(timing.headers_at) == 0.5
    assert clock.now() == 0.75
