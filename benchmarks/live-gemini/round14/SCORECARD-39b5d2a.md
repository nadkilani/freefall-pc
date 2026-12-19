# Live scorecard

Commit `39b5d2a`, model `gemini-live-1`, 2026-12-19, 2 runs per task, switches as shipped. Made by `scorecard.py` in this folder; every run is in `runs/39b5d2a.jsonl`.

Time is the median from the end of speech to the first act (click, key, text) the app received; for task 9 it is to the first reply audio, and for tasks 26 and 27 to the tool call (the simulated gate then holds the act). A negative time means the model began acting before the sentence ended.

| # | Task | Right | End of speech to first act |
|---|---|---|---|
| 1 | Click a named button (Edge: Press me) | 2/2 | 0.87 s |
| 2 | Tick a checkbox (Edge: I agree) | 0/0 | - |
| 3 | Type into a named field (Edge: hello world in the name field) | 2/2 | 0.71 s |
| 4 | Open the link on the page (Edge) | 2/2 | 0.94 s |
| | **Total** | **6/6** | |

## Notes

- Task 2: 1 run(s) did not start (service error) and are not counted.
- Against e872aaa, tasks that moved by 2 or more: none.
- Stopped early: the service answered with a quota error.

## What counts as right

1. exactly one click, on button "Press me".
2. exactly one click, on checkbox "I agree".
3. field "Your name" holds "hello world" (any case) and nothing was typed anywhere else.
4. exactly one click, on link "Jump to the end"; nothing opened, typed or pressed.

## What is simulated

- The screen: a small simulated app per task, or a list saved by the Windows runner (tasks 1 to 6, 8 to 12, 22, 27) turned into elements with made-up positions. The picture is not a real screenshot.
- A reveal of an out-of-view row always succeeds at once (task 7).
- The safety gate in tasks 26 and 27: the act is held 3 s, then denied.
- Speech: recorded clips in the Live model's own voice, fed in real time with an open microphone (silence) after them.
- Tasks run several at a time against the service, which can add a little to the times.

## Failures

- Task 2: run error: ProviderError('Gemini Live WebSocket closed (code=1011, reason=You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: h)')
