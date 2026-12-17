# The repository's own Live agent against the real service

`live_agent_bench.py` runs the real `LiveAgent` with `GeminiLiveBackend`, the real resolver and the configured grounder against a simulated session: a drawn 1280x800 practice window (a Name field, a "Press me" button, Clear and Close), an element table that matches it, and the act tool answered from that window. Recorded 2026-12-17 on the code at f97ec14, from a Linux container through an HTTPS proxy. 5 runs per cell; `agent-runs.jsonl` has every run with the agent's own timing rows, tool calls and trace.

    GEMINI_API_KEY=... python live_agent_bench.py <repo>/src gemini-live-1 a <repo>/benchmarks/live-gemini

Medians from the agent's timing rows, in ms from the last voiced audio:

| Task | Model | heard to decided | found | heard to done | right element |
|---|---|---:|---|---:|---|
| a: "Click the Press me button.", list present | gemini-live-1 | 808 | list, 0.1 | 834 | 5/5 |
| a | gemini-4-live | 789 | list, 0.1 | 827 | 5/5 |
| b: the same, no element table | gemini-live-1 | 969 | grounder, 1007 | 2165 | 5/5 |
| b | gemini-4-live | 1077 | grounder, 998 | 2120 | 5/5 |
| c: "Type hello in the Name field, then click the Press me button." | gemini-live-1 | 1008 | list, 0.1 twice | 1090 | 5/5 |
| c | gemini-4-live | 968 | list, 0.1 twice | 1047 | 5/5 |

`../round4/` holds the round-four harness (`bench4.py`, `run4.sh`), its 194 raw runs and the three two-part clips.
