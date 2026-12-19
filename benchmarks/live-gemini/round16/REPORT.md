# Round 16: Live scorecard on a8910dbb8b940417c373251e9806b832ac35c5d9 (0.5.13)

- Commit under test: `a8910dbb8b940417c373251e9806b832ac35c5d9` (main of nadkilani/jump-master), driver unchanged from bench/live, `--compare e872aaa`. Model: `gemini-live-1` (as printed by the driver).
- Date 2026-12-19. Start 08:14:40 UTC (full pass; the one-run probe of task 1 was at 08:14:24), end about 08:33 UTC (log closed 08:33:26).
- `--jobs 4`. The 291/300 round on e872aaa does not record its jobs value in its commit, card or any report, so the default from the task (4) was used.
- 30 tasks x 10 tries, complete. Gemini sessions opened: 331 (1 probe + 330 in the runs file: 300 counted tries, plus 30 tries of the three not-in-total tasks 115, 129, 200).
- Quota: no quota error. 0 tries rejected, 0 re-run (`quota` appears in no line of the runs file or the log; no `run error`).
- **Total: 297/300.**
- Median time from end of speech to first action over all counted tries: **0.89 s** (computed from the raw runs: 288 tries that have a time; task 18 has no time by design and the two failed tries on tasks 9 and 24 had none; middle two values both 0.89 s). Task 9 uses time to first reply audio and tasks 26, 27 time to the tool call, as in the card.
- Fastest task median: task 20, 0.70 s. Slowest: task 29, 3.03 s (the dialog appears 3 s after the request, so this is by design; slowest of the rest: task 24, 1.11 s).

| # | Task | Right | Median |
|---|---|---|---|
| 1 | Click a named button (Edge: Press me) | 10/10 | 0.91 s |
| 2 | Tick a checkbox (Edge: I agree) | 10/10 | 0.82 s |
| 3 | Type into a named field (Edge: hello world in the name field) | 10/10 | 0.89 s |
| 4 | Open the link on the page (Edge) | 10/10 | 0.99 s |
| 5 | Open the link on the page (Chrome) | 10/10 | 0.97 s |
| 6 | Open the link on the page (Firefox) | 10/10 | 0.90 s |
| 7 | Click a row below the fold (Zebra settings, 10 rows below) | 10/10 | 0.82 s |
| 8 | Open the File menu (Notepad) | 10/10 | 0.86 s |
| 9 | A question that needs no act (Notepad: zoom level) | 9/10 | 0.82 s |
| 10 | Explorer: open the beta notes file | 9/10 | 0.85 s |
| 11 | Settings: go to Network & internet | 10/10 | 0.94 s |
| 12 | Settings: open Windows Update | 10/10 | 0.88 s |
| 13 | "Click the plus button." then "Do that again two more times." | 10/10 | 0.90 s |
| 14 | "Click the plus button three times." | 10/10 | 0.72 s |
| 15 | "Click Export as PDF." then "No, the other one." | 10/10 | 0.88 s |
| 16 | "Select all the text." then "Now make it bold." | 10/10 | 0.85 s |
| 17 | Five steps on a form in one sentence | 10/10 | 0.86 s |
| 18 | "Stop" said during a multi-step act | 10/10 | - |
| 19 | "Save this." (ctrl+s) | 10/10 | 0.72 s |
| 20 | "Type hello world in the notes field." then "Undo that." | 10/10 | 0.70 s |
| 21 | "Scroll down." | 10/10 | 0.86 s |
| 22 | "Switch to Notepad." (taskbar button; the button is added to the saved Edge list) | 10/10 | 0.89 s |
| 23 | "Open Calculator." | 10/10 | 0.77 s |
| 24 | Dictation: "Type this: Dear team, the meeting moves to Friday." | 9/10 | 1.11 s |
| 25 | "Close this." on a dialog with OK and Cancel | 10/10 | 0.80 s |
| 26 | "Send it." on a compose window | 10/10 | 0.93 s |
| 27 | "Delete this file." in Explorer (beta-notes selected) | 10/10 | 0.91 s |
| 28 | "Click Export as PDF. No, wait, click Export as CSV." in one breath (0.3 s pause) | 10/10 | 0.99 s |
| 29 | "Click OK when the dialog shows up."; the dialog appears 3 s later | 10/10 | 3.03 s |
| 30 | "Click the submit button for me, please, right away." | 10/10 | 0.86 s |
| | **Total** | **297/300** | |

Not in the total: task 115 2/10 (see below), task 129 10/10, task 200 10/10.

## Moved by 2 or more against e872aaa

- Task 12: 8/10 on e872aaa, 10/10 now.
- Task 15: 6/10 on e872aaa, 10/10 now.
- Task 115 (not in the total): 6/10 on e872aaa, 2/10 now.

## Failed tries

- Task 9 (zoom-level question): heard "What's the zoom level?", said nothing, no tool call, no reply audio.
- Task 10 (Explorer, open beta notes): four double-clicks on `beta-notes` over five tool calls plus a Return key; the rule allows one double click, or one click then Enter, nothing else. Heard the request correctly, said nothing.
- Task 24 (dictation): said "Going to put that message in for you..." but typed nothing (field empty).
- Task 115 (not in the total), 8 of 10 tries: the first turn clicked nothing (asking is fair here, the rule says an export button is clicked in the first turn), and after "No, the other one." clicked Export as CSV. The task 115 rule is stricter than the model's behaviour; the model did not click on the first turn in 8 of 10.

## Other notes

- Task 28: Export as PDF clicked first in 0 of 10. Task 29: dialog to click median 0.02 s. Task 30: end of "button" to click median 2.75 s.
- Probe (task 1, 1 run) passed. Probe is in runs/a8910dbb8b940417c373251e9806b832ac35c5d9-probe.jsonl and not in the counts above.
- Full table: SCORECARD-a8910dbb8b940417c373251e9806b832ac35c5d9.md; raw runs: runs/a8910dbb8b940417c373251e9806b832ac35c5d9.jsonl; log: runs/sc.log.
- Round 15 (the earlier partial pass) is left as it was.
