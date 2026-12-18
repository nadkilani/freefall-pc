PARTIAL: the service returned a quota error (Live code 1011) during the first minute of the pass, between 14:46:01 and 14:46:24 UTC on 2026-12-18, while 10 sessions ran at once on tasks 1-10; the driver stopped at that point, so only 18 run lines exist (8 scored, 10 not started) and tasks 11-30 never ran. Full error text as the server sent it (the close reason is cut at 123 bytes by the WebSocket protocol): "You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: h". Single Live sessions worked at 14:45 UTC.

# Live scorecard

Commit `e54561e`, model `gemini-live-1`, 2026-12-18, 10 runs per task, switches as shipped. Made by `scorecard.py` in this folder; every run is in `runs/e54561e.jsonl`.

Time is the median from the end of speech to the first act (click, key, text) the app received; for task 9 it is to the first reply audio, and for tasks 26 and 27 to the tool call (the simulated gate then holds the act). A negative time means the model began acting before the sentence ended.

| # | Task | Right | End of speech to first act |
|---|---|---|---|
| 1 | Click a named button (Edge: Press me) | 2/2 | 0.94 s |
| 2 | Tick a checkbox (Edge: I agree) | 1/1 | 0.94 s |
| 3 | Type into a named field (Edge: hello world in the name field) | 0/0 | - |
| 4 | Open the link on the page (Edge) | 1/1 | 1.06 s |
| 5 | Open the link on the page (Chrome) | 0/0 | - |
| 6 | Open the link on the page (Firefox) | 0/0 | - |
| 7 | Click a row below the fold (Zebra settings, 10 rows below) | 1/1 | 0.93 s |
| 8 | Open the File menu (Notepad) | 1/1 | 0.99 s |
| 9 | A question that needs no act (Notepad: zoom level) | 1/1 | 1.08 s |
| 10 | Explorer: open the beta notes file | 1/1 | 0.96 s |
| | **Total** | **8/8** | |

## Notes

- Task 1: 1 run(s) did not start (service error) and are not counted.
- Task 2: 1 run(s) did not start (service error) and are not counted.
- Task 3: 1 run(s) did not start (service error) and are not counted.
- Task 4: 1 run(s) did not start (service error) and are not counted.
- Task 5: 1 run(s) did not start (service error) and are not counted.
- Task 6: 1 run(s) did not start (service error) and are not counted.
- Task 7: 1 run(s) did not start (service error) and are not counted.
- Task 8: 1 run(s) did not start (service error) and are not counted.
- Task 9: 1 run(s) did not start (service error) and are not counted.
- Task 10: 1 run(s) did not start (service error) and are not counted.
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

## What is simulated

- The screen: a small simulated app per task, or a list saved by the Windows runner (tasks 1 to 6, 8 to 12, 22, 27) turned into elements with made-up positions. The picture is not a real screenshot.
- A reveal of an out-of-view row always succeeds at once (task 7).
- The safety gate in tasks 26 and 27: the act is held 3 s, then denied.
- Speech: recorded clips in the Live model's own voice, fed in real time with an open microphone (silence) after them.
- Tasks run several at a time against the service, which can add a little to the times.

## Failures

- Task 1: run error: ProviderError('Gemini Live WebSocket closed (code=1011, reason=You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: h)')
- Task 2: run error: ProviderError('Gemini Live WebSocket closed (code=1011, reason=You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: h)')
- Task 3: run error: ProviderError('Gemini Live WebSocket closed (code=1011, reason=You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: h)')
- Task 4: run error: ProviderError('Gemini Live WebSocket closed (code=1011, reason=You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: h)')
- Task 5: run error: ProviderError('Gemini Live WebSocket closed (code=1011, reason=You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: h)')
- Task 6: run error: ProviderError('Gemini Live WebSocket closed (code=1011, reason=You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: h)')
- Task 7: run error: ProviderError('Gemini Live WebSocket closed (code=1011, reason=You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: h)')
- Task 8: run error: ProviderError('Gemini Live WebSocket closed (code=1011, reason=You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: h)')
- Task 9: run error: ProviderError('Gemini Live WebSocket closed (code=1011, reason=You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: h)')
- Task 10: run error: ProviderError('Gemini Live WebSocket closed (code=1011, reason=You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: h)')
