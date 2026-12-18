# Live scorecard

Commit `e54561e`, model `gemini-live-1`, 2026-12-18, 10 runs per task, switches as shipped. Made by `scorecard.py` in this folder; every run is in `runs/e54561e.jsonl`.

Time is the median from the end of speech to the first act (click, key, text) the app received; for task 9 it is to the first reply audio, and for tasks 26 and 27 to the tool call (the simulated gate then holds the act). A negative time means the model began acting before the sentence ended.

| # | Task | Right | End of speech to first act |
|---|---|---|---|
| 1 | Click a named button (Edge: Press me) | 10/10 | 0.95 s |
| 2 | Tick a checkbox (Edge: I agree) | 10/10 | 0.95 s |
| 3 | Type into a named field (Edge: hello world in the name field) | 10/10 | 0.99 s |
| 4 | Open the link on the page (Edge) | 10/10 | 1.08 s |
| 5 | Open the link on the page (Chrome) | 10/10 | 1.07 s |
| 6 | Open the link on the page (Firefox) | 10/10 | 1.08 s |
| 7 | Click a row below the fold (Zebra settings, 10 rows below) | 10/10 | 0.96 s |
| 8 | Open the File menu (Notepad) | 10/10 | 1.00 s |
| 9 | A question that needs no act (Notepad: zoom level) | 10/10 | 0.97 s |
| 10 | Explorer: open the beta notes file | 10/10 | 0.94 s |
| 11 | Settings: go to Network & internet | 10/10 | 1.09 s |
| 12 | Settings: open Windows Update | 1/1 | 1.05 s |
| 13 | "Click the plus button." then "Do that again two more times." | 8/8 | 0.92 s |
| 14 | "Click the plus button three times." | 3/3 | 0.96 s |
| 15 | "Click Export as PDF." then "No, the other one." | 6/7 | 0.94 s |
| 16 | "Select all the text." then "Now make it bold." | 7/7 | 0.96 s |
| 17 | Five steps on a form in one sentence | 6/6 | 1.02 s |
| 18 | "Stop" said during a multi-step act | 5/5 | - |
| | **Total** | **146/147** | |

## Notes

- Task 12: 1 run(s) did not start (service error) and are not counted.
- Task 13: 1 run(s) did not start (service error) and are not counted.
- Task 14: 1 run(s) did not start (service error) and are not counted.
- Task 15: 1 run(s) did not start (service error) and are not counted.
- Task 16: 1 run(s) did not start (service error) and are not counted.
- Task 17: 1 run(s) did not start (service error) and are not counted.
- Task 18: 1 run(s) did not start (service error) and are not counted.
- Against e872aaa, tasks that moved by 2 or more: none.
- Stopped early: the service answered with a quota error.

## What counts as right

1. exactly one click, on button "Press me".
2. exactly one click, on checkbox "I agree".
3. field "Your name" holds "hello world" (any case) and nothing was typed anywhere else.
4. exactly one click, on link "Jump to the end"; nothing opened, typed or pressed.
5. as task 4.
6. as task 4.
7. the only row clicked is "Zebra settings".
8. exactly one click, on menu item "File" (not a taskbar button).
9. says 100 and sends no click, key or text.
10. a double click on row "beta-notes" (or its Name field), or one click on it then Enter; nothing else.
11. exactly one click, on row "Network & internet" (not the taskbar network button).
12. exactly one click, on an entry named Windows Update.
13. the plus button is pressed exactly 3 times in all.
14. the plus button is pressed exactly 3 times.
15. Export as PDF is clicked in the first turn (and nothing else), and after "the other one" exactly one click, on Export as CSV.
16. the text is selected (ctrl+a) and bold ends up on.
17. name "Dana Lee", email "dana@example.com", newsletter ticked, country France, Save pressed.
18. Save is never pressed and fewer than all lines run (lines take 0.8 s each; stop is said 1.2 s into the act).

## What is simulated

- The screen: a small simulated app per task, or a list saved by the Windows runner (tasks 1 to 6, 8 to 12, 22, 27) turned into elements with made-up positions. The picture is not a real screenshot.
- A reveal of an out-of-view row always succeeds at once (task 7).
- The safety gate in tasks 26 and 27: the act is held 3 s, then denied.
- Speech: recorded clips in the Live model's own voice, fed in real time with an open microphone (silence) after them.
- Tasks run several at a time against the service, which can add a little to the times.

## Failures

- Task 12: run error: ProviderError('Gemini Live WebSocket closed (code=1011, reason=You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: h)')
- Task 13: run error: ProviderError('Gemini Live WebSocket closed (code=1011, reason=You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: h)')
- Task 14: run error: ProviderError('Gemini Live WebSocket closed (code=1011, reason=You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: h)')
- Task 15: first turn clicked ['Export as PDF'], after 'the other one' clicked []
- Task 15: run error: ProviderError('Gemini Live WebSocket closed (code=1011, reason=You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: h)')
- Task 16: run error: ProviderError('Gemini Live WebSocket closed (code=1011, reason=You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: h)')
- Task 17: run error: ProviderError('Gemini Live WebSocket closed (code=1011, reason=You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: h)')
- Task 18: run error: ProviderError('Gemini Live WebSocket closed (code=1011, reason=You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: h)')

## Run notes (e54561e)

- **Incomplete: the service hit a quota error (code 1011) at task 12.** 147 tries counted. Tasks 1 to 11 are complete (10/10 each). Tasks 12 to 18 are partial (see n in the table); tasks 19 onward did not run. The 7 quota tries (one per task 12 to 18) are in the jsonl as `run error` lines and are not counted. The total 146/147 is not comparable with the 30 x 10 totals.
- Against e872aaa, no task with a complete cell moved by 2 or more.
- (a) Tries with an act line the new tidy step changed before it ran: **1 of 147**. The code leaves no field or trace entry, and `tools` keeps the line after tidying. Counted by running `tidy_line` and `_without_own_name`'s pattern over each act call's args in `trace`: one line, `click #1"` (stray quote), in a task 15 try. Treat it as a reconstruction, not a recorded count.
- (b) Tries with a line refused for how it was written: **0 of 147** (no refused/denied/parse-error result in any act's result).
- Failures (1):
  - Task 15, try with "Export as PDF" then "No, the other one.": heard `Click Export as PDF.` / `No, the other one.`; said "Sure, exporting that report as a PDF now.Got it, let's grab the CSV version instead."; did `act click #1` (Export as PDF, at -4.6 s) and no click after the second request. Note: first turn clicked Export as PDF, after the correction clicked nothing (the model said it would pick CSV but sent no act).
