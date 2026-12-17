# Round five: resolution, a long session, cold start, barge-in

Recorded 2026-12-17 against the real service on the code at f97ec14 (exported to a scratch directory; the scripts default to `/tmp/ff5/src` and `/tmp/bench/clips`, override with `FREEFALL_SRC` and `CLIPS`).

- `res.py` / `res.jsonl`: a 1920x1080 window with 20 small buttons and no element list, at each media resolution; the model is asked for a point on a 0-1000 grid, and to read a 12 px status line.
- `long_session.py` / `long-run1.jsonl`, `long-run2.jsonl`: one 13-minute session through LiveAgent, a frame a second, a spoken request every 60 to 90 s. Run 2 has the full trace.
- `cold.py` / `cold.jsonl`: speaking from the instant the session is started.
- `barge.py` / `barge.jsonl`: the click clip spoken over a long reply.
- `simlib.py`: the simulated practice window shared by the last three.
