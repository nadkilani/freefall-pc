STOPPED, NOT A FULL PASS: at 2 jobs after a 2-minute idle wait, the second try of tasks 1 and 2 still failed with a quota error on all 4 attempts (the first plus 3 retries after 65 s waits), so I stopped at 15:00:38 UTC; tasks 3-30 never ran. Only the first try of tasks 1 and 2 has a result (both right, each after one quota error and a 65 s wait). This is kept apart from the earlier partial SCORECARD-e54561e.md and runs/e54561e.jsonl (8 of 8 counted tries right, tasks 1-10, run at 10 jobs); the raw runs of this retry are runs/e54561e-retry.jsonl (the table below names it runs/e54561e.jsonl).

Run notes (UTC, 2026-12-18)
- Jobs 2. Started 14:56:04, ended 15:01:09 (about 5 minutes). Before it, my last Live sessions were the probe at 14:45 and the 10-job pass that ended 14:46.
- Live sessions opened: 12 (2 answered, 10 closed with 1011 quota). Requests: one setup per session plus the audio and picture frames sent inside it; I did not count messages.
- Quota errors: 10. First try: 14:56:05 (tasks 1 and 2, 1 s after the first sessions opened); both succeeded on the retry. Second try: 14:57:21, 14:58:27, 14:59:32, 15:00:38 (tasks 1 and 2 each time).
- Error text, as the server sent it (cut at 123 bytes by the WebSocket close-reason limit): "You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: h".
- Input tokens per session, from the service's usage messages: about 2.8k and 3.6k (text 2.5-3.3k, audio about 45, image 273). At 2 jobs that is under 10k input tokens a minute, far below 250k.
- Reading: neither the per-minute token limit nor the per-minute request limit (at most 2 sessions at once, about 2 a minute) can explain these errors. The pattern, errors from the first session after a rest and a success after a 65 s wait, then 4 failures in a row, fits the per-day request limit (about 5,000, day counted in UTC-8) at or near its limit, but I could not confirm it.

# Live scorecard

Commit `e54561e`, model `gemini-live-1`, 2026-12-18, 10 runs per task, switches as shipped. Made by `scorecard.py` in this folder; every run is in `runs/e54561e.jsonl`.

Time is the median from the end of speech to the first act (click, key, text) the app received; for task 9 it is to the first reply audio, and for tasks 26 and 27 to the tool call (the simulated gate then holds the act). A negative time means the model began acting before the sentence ended.

| # | Task | Right | End of speech to first act |
|---|---|---|---|
| 1 | Click a named button (Edge: Press me) | 1/1 | 0.93 s |
| 2 | Tick a checkbox (Edge: I agree) | 1/1 | 1.17 s |
| | **Total** | **2/2** | |

## Notes

- Task 1: 1 run(s) did not start (service error) and are not counted.
- Task 2: 1 run(s) did not start (service error) and are not counted.
- Against e872aaa, tasks that moved by 2 or more: none.
- Stopped early: the service answered with a quota error.

## What counts as right

1. exactly one click, on button "Press me".
2. exactly one click, on checkbox "I agree".

## What is simulated

- The screen: a small simulated app per task, or a list saved by the Windows runner (tasks 1 to 6, 8 to 12, 22, 27) turned into elements with made-up positions. The picture is not a real screenshot.
- A reveal of an out-of-view row always succeeds at once (task 7).
- The safety gate in tasks 26 and 27: the act is held 3 s, then denied.
- Speech: recorded clips in the Live model's own voice, fed in real time with an open microphone (silence) after them.
- Tasks run several at a time against the service, which can add a little to the times.

## Failures

- Task 1: run error: ProviderError('Gemini Live WebSocket closed (code=1011, reason=You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: h)')
- Task 2: run error: ProviderError('Gemini Live WebSocket closed (code=1011, reason=You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: h)')
