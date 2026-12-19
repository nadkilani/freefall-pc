# Round 15: Live scorecard on a8910dbb8b940417c373251e9806b832ac35c5d9 (0.5.13)

- Commit under test: `a8910dbb8b940417c373251e9806b832ac35c5d9` (main of nadkilani/jump-master), driver as on bench/live, compared with e872aaa.
- Model: `gemini-live-1` (as printed by the driver). Date: 2026-12-19, about 08:08 to 08:12 UTC. Jobs: 6.
- **Incomplete: stopped by a quota error.** Planned 30 tasks x 10 tries; only tasks 1 to 6 started and only 11 tries were counted. Tasks 7 to 30 were not run.
- Quota error: every task's second session closed with `code=1011, reason=You exceeded your current quota, please check your plan and billing details`. The wording names the plan and billing, not a per-minute limit, so no re-runs were made (0 tries re-run). The driver stopped launching tasks. 6 tries did not start and are not counted.
- Single probe before the pass (task 1, 1 run) passed.
- Total counted: 11/11 (11 sessions that ran; 17 session attempts in runs file, 6 of them quota errors).

| # | Task | Right | End of speech to first act |
|---|---|---|---|
| 1 | Press me (Edge) | 1/1 | 0.95 s |
| 2 | I agree (Edge) | 1/1 | 0.87 s |
| 3 | Type in name field (Edge) | 2/2 | 1.04 s |
| 4 | Link (Edge) | 3/3 | 1.02 s |
| 5 | Link (Chrome) | 2/2 | 1.05 s |
| 6 | Link (Firefox) | 2/2 | 1.09 s |

No counted try failed. Against e872aaa nothing could be compared (n too small). Full table: SCORECARD-a8910dbb8b940417c373251e9806b832ac35c5d9.md; raw runs: runs/a8910dbb8b940417c373251e9806b832ac35c5d9.jsonl (includes the 6 quota-error lines, to be filtered); log: runs/sc.log.
