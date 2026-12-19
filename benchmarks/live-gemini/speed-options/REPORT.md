# Speed options: what would make a spoken request faster

Code under test: `2505c40` on `claude/nifty-newton-w73yyi` (the Live frame loop off the event loop), model `gemini-live-1`, 2026-12-18, from a Linux cloud container through an HTTPS proxy. Scored with `scorecard.py` from `bench/live` (RUNBOOK.md there), with the A/B switches added to it (now in `../scorecard/scorecard.py` on `bench/live`). Each pass alternates its settings run by run in every process, so all arms ran side by side. No quota or service error in 1,160 runs.

Times are seconds from the end of speech to the first act the simulated app received, as in the scorecard; the totals leave out tasks 9 (a spoken answer), 18 (no time) and 29 (waits 3 s for a dialog on purpose).

## Where the time goes

| Part | Time | Ours |
|---|---|---|
| The service decides the turn is over, then the model answers | about 0.9 s (both arms below) | no |
| Our resolution of the model's `act` to a click, 150-element list | 0.1 to 0.4 ms | yes |
| Our whole pipeline in the speed bench, with a stand-in model that answers at once | about 20 to 25 ms | yes |

Our code is about 3% of a request. The one change that helped our part is in `2505c40`: the Live frame loop decoded and compared every screen frame on the event loop, about 50 ms a frame on a 1440p screen. `scripts/loop_lag.py` with 1440p frames at the client's 4 a second: the longest stall went from 55.7 ms to 3.6 ms and the time blocked over 5 ms from 1.5 s of every 8 s to none.

## 1. The screen list without pictures

`list-only.patch` (not merged): while the list has 3 entries or more, no picture of the screen goes to the model; pictures come back when the list is thinner. 12 runs per task, 6 per arm. Rows 115 and 129 here and below are two extra scorecard tasks ("Click the export button." with two export buttons, then "No, the other one."; and a wait for a dialog that is then called off); they are not in the 30 or the totals.

| # | List only: right, median s | Pictures as shipped: right, median s |
|---|---:|---:|
| 1 | 6/6, 0.91 | 6/6, 0.91 |
| 2 | 6/6, 0.91 | 6/6, 0.91 |
| 3 | 6/6, 0.95 | 6/6, 0.96 |
| 4 | 6/6, 1.03 | 6/6, 1.05 |
| 5 | 6/6, 1.03 | 6/6, 1.04 |
| 6 | 6/6, 1.03 | 5/6, 1.04 |
| 7 | 6/6, 0.91 | 6/6, 0.94 |
| 8 | 6/6, 0.94 | 6/6, 0.96 |
| 9 | 6/6, 0.94 | 6/6, 0.94 |
| 10 | 6/6, 0.91 | 6/6, 0.91 |
| 11 | 6/6, 1.03 | 6/6, 1.06 |
| 12 | 5/6, 0.95 | 6/6, 0.95 |
| 13 | 6/6, 0.91 | 6/6, 0.92 |
| 14 | 6/6, 0.91 | 6/6, 0.92 |
| 15 | 6/6, 0.93 | 6/6, 0.95 |
| 16 | 6/6, 0.94 | 6/6, 0.96 |
| 17 | 6/6, 0.95 | 6/6, 1.00 |
| 18 | 6/6, - | 6/6, - |
| 19 | 6/6, 0.86 | 6/6, 0.88 |
| 20 | 6/6, 0.74 | 6/6, 0.75 |
| 21 | 6/6, 0.95 | 6/6, 0.96 |
| 22 | 6/6, 0.98 | 6/6, 1.01 |
| 23 | 6/6, 0.91 | 6/6, 0.91 |
| 24 | 5/6, 1.38 | 6/6, 1.36 |
| 25 | 6/6, 0.91 | 6/6, 0.92 |
| 26 | 6/6, 1.02 | 6/6, 1.04 |
| 27 | 6/6, 0.93 | 6/6, 0.93 |
| 28 | 6/6, 0.96 | 6/6, 1.02 |
| 29 | 6/6, 3.03 | 6/6, 3.03 |
| 30 | 6/6, 0.95 | 6/6, 0.96 |
| 115 | 3/6, 0.96 | 2/6, 1.02 |
| 129 | 6/6, - | 6/6, - |

list only: right 178/180; first act over all timed runs (not 9, 18, 29): median 0.94 s, p25 0.91, p75 0.98, p90 1.03 (n=161)
pictures as shipped: right 179/180; first act over all timed runs (not 9, 18, 29): median 0.96 s, p25 0.92, p75 1.03, p90 1.06 (n=162)

- With voice the picture costs about 0.02 s: list only was faster in 20 tasks, slower in 1 and the same in 8. The 0.3 s in README.md (cells D against A) was for typed requests and does not carry over to speech, where the end of the turn sets the pace.
- A check run with the switch on sent no picture at all (0 sent, 1 held back) and clicked at 0.90 s.
- Not merged: 0.02 s does not pay for a model that cannot see what the list leaves out, and the scorecard asks nothing about pictures, so it cannot show that cost.

## 2. A shorter pause before acting

The app ships 700 ms of end-of-speech silence ("Balanced", `Config.live_silence_ms`); "Quick" is 300 ms. 10 runs per task, 5 per arm.

| # | 300 ms: right, median s | 700 ms as shipped: right, median s |
|---|---:|---:|
| 1 | 5/5, 0.80 | 5/5, 0.91 |
| 2 | 5/5, 0.98 | 5/5, 0.91 |
| 3 | 5/5, 0.79 | 5/5, 0.96 |
| 4 | 5/5, 0.94 | 5/5, 1.04 |
| 5 | 5/5, 0.90 | 5/5, 1.10 |
| 6 | 5/5, 1.01 | 5/5, 1.08 |
| 7 | 5/5, 0.85 | 5/5, 0.92 |
| 8 | 5/5, 0.73 | 5/5, 0.96 |
| 9 | 5/5, 0.79 | 5/5, 0.93 |
| 10 | 5/5, 0.79 | 5/5, 0.91 |
| 11 | 5/5, 0.84 | 5/5, 1.07 |
| 12 | 5/5, 0.86 | 5/5, 0.95 |
| 13 | 5/5, 0.89 | 5/5, 0.93 |
| 14 | 5/5, 0.74 | 5/5, 0.91 |
| 15 | 3/5, 1.00 | 5/5, 0.95 |
| 16 | 5/5, 0.78 | 5/5, 0.95 |
| 17 | 5/5, 0.95 | 5/5, 1.17 |
| 18 | 5/5, - | 5/5, - |
| 19 | 5/5, 0.86 | 5/5, 0.91 |
| 20 | 5/5, 0.57 | 5/5, 0.74 |
| 21 | 5/5, 0.74 | 5/5, 0.95 |
| 22 | 5/5, 0.78 | 5/5, 0.99 |
| 23 | 5/5, 0.86 | 5/5, 0.92 |
| 24 | 5/5, 1.35 | 5/5, 1.03 |
| 25 | 5/5, 0.78 | 5/5, 0.92 |
| 26 | 5/5, 0.93 | 4/5, 1.03 |
| 27 | 5/5, 0.93 | 5/5, 0.97 |
| 28 | 0/5, -2.20 | 5/5, 0.99 |
| 29 | 5/5, 3.03 | 5/5, 3.03 |
| 30 | 5/5, 0.79 | 5/5, 0.96 |
| 115 | 2/5, 0.92 | 2/5, 1.09 |
| 129 | 5/5, - | 5/5, - |

silence 300: right 143/150; first act over all timed runs (not 9, 18, 29): median 0.84 s, p25 0.74, p75 0.95, p90 1.06 (n=133)
silence 700 (shipped): right 149/150; first act over all timed runs (not 9, 18, 29): median 0.96 s, p25 0.92, p75 1.03, p90 1.10 (n=135)

- 300 ms is 0.12 s faster at the median and 0.18 s at the quarter mark.
- It acts on the first half of a sentence with a pause in it. Task 28 ("Click Export as PDF. No, wait, click Export as CSV.", 0.3 s pause): PDF was clicked 2.2 s before the sentence ended in 5 of 5 runs. Task 15: after "No, the other one." nothing was clicked in 2 of 5.

### 400 and 500 ms

A second pass with three settings in turn, 12 runs per task (4 each), and copies of task 28's clip with its pause stretched to 0.45 and 0.6 s (`scripts/make_pause_clips.py`, tasks 2845 and 2860), which then got 12 more runs with task 15.

| # | 400 ms: right, median s | 500 ms: right, median s | 700 ms as shipped: right, median s |
|---|---:|---:|---:|
| 1 | 4/4, 0.72 | 4/4, 0.78 | 4/4, 0.92 |
| 2 | 4/4, 0.87 | 4/4, 0.79 | 4/4, 0.92 |
| 3 | 4/4, 0.84 | 4/4, 0.85 | 4/4, 0.97 |
| 4 | 4/4, 1.09 | 4/4, 0.98 | 4/4, 1.03 |
| 5 | 4/4, 0.84 | 4/4, 0.99 | 4/4, 1.06 |
| 6 | 4/4, 1.10 | 4/4, 0.95 | 4/4, 1.04 |
| 7 | 4/4, 0.92 | 4/4, 0.73 | 4/4, 0.92 |
| 8 | 4/4, 0.94 | 4/4, 0.91 | 4/4, 0.99 |
| 9 | 4/4, 0.91 | 4/4, 0.78 | 4/4, 0.95 |
| 10 | 4/4, 0.90 | 4/4, 0.83 | 4/4, 0.93 |
| 11 | 4/4, 0.93 | 4/4, 0.98 | 4/4, 1.10 |
| 12 | 4/4, 0.96 | 4/4, 0.98 | 4/4, 0.95 |
| 13 | 4/4, 0.90 | 4/4, 0.83 | 4/4, 0.90 |
| 14 | 4/4, 0.83 | 4/4, 0.84 | 4/4, 0.91 |
| 15 | 4/4, 0.95 | 3/4, 0.97 | 4/4, 0.96 |
| 16 | 4/4, 0.75 | 4/4, 0.84 | 4/4, 0.97 |
| 17 | 3/4, 0.80 | 3/4, 1.09 | 4/4, 1.56 |
| 18 | 4/4, - | 4/4, - | 4/4, - |
| 19 | 4/4, 0.78 | 4/4, 0.69 | 4/4, 0.90 |
| 20 | 4/4, 0.53 | 4/4, 0.64 | 4/4, 0.75 |
| 21 | 4/4, 0.74 | 3/4, 0.81 | 4/4, 0.96 |
| 22 | 4/4, 0.89 | 3/4, 0.99 | 4/4, 1.04 |
| 23 | 4/4, 0.75 | 4/4, 0.72 | 4/4, 0.94 |
| 24 | 3/4, 0.98 | 4/4, 1.53 | 4/4, 1.01 |
| 25 | 4/4, 0.78 | 4/4, 0.71 | 4/4, 0.92 |
| 26 | 4/4, 0.79 | 3/4, 0.84 | 4/4, 1.03 |
| 27 | 4/4, 0.86 | 4/4, 0.84 | 4/4, 0.94 |
| 28 | 4/4, 0.95 | 4/4, 0.97 | 4/4, 0.95 |
| 29 | 4/4, 3.03 | 4/4, 3.03 | 4/4, 3.03 |
| 30 | 4/4, 0.93 | 4/4, 0.79 | 4/4, 0.96 |
| 115 | 0/4, 0.91 | 1/4, 1.03 | 1/4, 0.99 |
| 129 | 4/4, 1.07 | 4/4, - | 4/4, - |
| 2845 | 4/4, 1.08 | 4/4, 1.02 | 4/4, 1.08 |
| 2860 | 1/4, -2.35 | 4/4, 1.00 | 4/4, 1.08 |

silence 400: right 118/120; first act over all timed runs (not 9, 18, 29): median 0.85 s, p25 0.77, p75 0.97, p90 1.09 (n=108)
silence 500: right 115/120; first act over all timed runs (not 9, 18, 29): median 0.86 s, p25 0.74, p75 0.99, p90 1.08 (n=106)
silence 700 (shipped): right 120/120; first act over all timed runs (not 9, 18, 29): median 0.96 s, p25 0.93, p75 1.04, p90 1.13 (n=108)

The longest pause each setting lets through, 8 runs per cell:

| Clip | 400 ms | 500 ms | 700 ms |
|---|---:|---:|---:|
| pause 0.30 s | 8/8 right, PDF clicked 0 | 8/8 right, PDF clicked 0 | 8/8 right, PDF clicked 0 |
| pause 0.45 s | 8/8 right, PDF clicked 0 | 8/8 right, PDF clicked 0 | 8/8 right, PDF clicked 0 |
| pause 0.60 s | 1/8 right, PDF clicked 7 | 8/8 right, PDF clicked 0 | 8/8 right, PDF clicked 0 |
| task 15 | 8/8 right | 7/8 right | 8/8 right |

- 400 and 500 ms are about 0.1 s faster than 700 at the median (0.85 and 0.86 against 0.96 s), nearly all of what 300 ms gave (0.84 s; 700 ms was 0.96 s in both passes).
- 400 ms acts in the middle of a sentence with a 0.6 s pause (7 of 8 runs clicked PDF). 500 ms held through it in 8 of 8; 300 ms did not hold through 0.3 s.
- Neither is free. At 700 ms all 120 runs were right. At 400 and 500 ms the long spoken requests went wrong once each: the ten-second form sentence (task 17) stopped after three of its five steps at 400 ms and typed the name and email twice at 500 ms, and the dictation with a pause after "Type this:" (task 24) was typed twice at 400 ms. One more at 500 ms is the "No, the other one." follow-up (task 15, 1 of 8). Tasks 21, 22 and 26 also missed once at 500 ms, with nothing in their runs that points at the pause.

### What to do with the setting

- Keep 700 ms as the default. It was right in all 120 runs here and 149 of 150 in the first pass; 0.1 s is about a tenth of a request.
- Make Quick 500 ms instead of 300 (`SilenceMs` in `pc/features/LiveRules.cs`). It is within 0.02 s of 300 ms and survives a pause twice as long. The comment there says a plain request was as fast at 700 as at 300; with these larger samples 300 ms is 0.12 s faster.
- Decided afterwards: 400 ms as Balanced and the default, with the mistakes above fixed. The next section.

### The 400 and 500 ms mistakes, fixed, and 400 ms as the default

Each wrong run at 400 and 500 ms above, its cause, and the change (in `src/freefall/live/agent.py`):

| Mistake | Cause | Change |
|---|---|---|
| 400 ms, 0.6 s pause: PDF clicked in 7 of 8 | Gemini ended the turn at the pause, and its click came 0.65 s into the second half; it does not cancel a call it has handed over | An act that arrives while the user is talking again after a pause is not run, and once they stop the model is told to act once on everything they said (`SPOKE_AGAIN`). An act inside the pause, before any reply audio, first waits for the pause setting plus 0.3 s of quiet, at most 0.7 s (`SETTLE_EXTRA_S`). Neither on a full-duplex model. |
| 400 ms, task 24: dictation typed twice | `click #1, type "..."`, then the type line alone 0.76 s later; the repeat check compared whole sets of lines | An act that types and holds only lines that already ran since the user last spoke is a repeat |
| 500 ms, task 17: form typed twice | The same nine-line batch twice, 1 s apart; a batch with a `wait @"France"` line was never taken for a repeat | A wait batch that types and is the same as the last act is a repeat |
| 400 ms, task 17: form stopped after three of five steps | `wait "France" 30`, without the @, was refused after `click #4` had run; the model said it would try again and did not | A quote right after `wait` reads as `wait @"..."`, and a wait line that cannot be read stops the act before its first line |
| 500 ms, task 15: "No, the other one" not acted on | The model agreed and sent no call; the note that nothing happened went out at the end of the turn | A note one second into the reply was tried and removed (below) |
| 500 ms, tasks 22, 21, 26 | Terminal clicked before Notepad (a model slip), no reply from the service, and the judge's false alarm | None |

First pass with the changes (`runs/ab-fixed47.jsonl` and `-extra`; the early note on, no floor): 400 ms 175 of 180, 700 ms 176 of 180, median 0.90 against 0.99 s. The 0.6 s pause was right in 10 of 12 at 400 ms, all 10 held by the new check. In the other 2 Gemini answered inside the pause, 0.2 s after its 400 ms and before the second half began. That is what the floor is for. At 400 ms only 17 of 148 first acts came under 0.7 s, and with each of them waited to 0.7 s the median (0.92 s) and the quarter mark (0.79 s) were the same.

The early note was removed. Gemini sends the words of its reply in one burst at the end of the turn, so a second in there is usually nothing to read. It went out 3 times in 480 runs, never on a task 15 failure. Twice the act came about 0.6 s after it, too soon to say the note brought it, and once the act then came twice and the repeat check stopped the second.

Final pass on the changes (`runs/ab-final47.jsonl`, 12 runs a task, the two settings in turn; the code as committed except the last two repeat changes below):

| # | 400 ms: right, median s | 700 ms: right, median s |
|---|---:|---:|
| 1 | 6/6, 0.81 | 6/6, 0.93 |
| 2 | 6/6, 0.95 | 6/6, 0.96 |
| 3 | 6/6, 0.88 | 6/6, 0.96 |
| 4 | 6/6, 0.92 | 6/6, 1.07 |
| 5 | 6/6, 0.85 | 5/6, 1.21 |
| 6 | 6/6, 1.03 | 6/6, 1.04 |
| 7 | 6/6, 0.84 | 6/6, 0.94 |
| 8 | 6/6, 0.96 | 6/6, 0.95 |
| 9 | 6/6, 0.87 | 6/6, 0.95 |
| 10 | 6/6, 0.83 | 6/6, 0.99 |
| 11 | 6/6, 0.95 | 6/6, 1.05 |
| 12 | 4/6, 0.96 | 6/6, 0.96 |
| 13 | 6/6, 0.76 | 6/6, 0.94 |
| 14 | 5/6, 0.78 | 6/6, 0.92 |
| 15 | 4/6, 0.92 | 3/6, 0.99 |
| 16 | 6/6, 0.98 | 6/6, 1.00 |
| 17 | 6/6, 0.91 | 6/6, 1.16 |
| 18 | 6/6, - | 6/6, - |
| 19 | 6/6, 0.84 | 6/6, 0.92 |
| 20 | 6/6, 0.69 | 6/6, 0.80 |
| 21 | 6/6, 0.86 | 6/6, 0.97 |
| 22 | 6/6, 1.02 | 6/6, 1.05 |
| 23 | 6/6, 0.94 | 6/6, 0.92 |
| 24 | 6/6, 1.24 | 6/6, 1.32 |
| 25 | 6/6, 0.91 | 6/6, 0.93 |
| 26 | 6/6, 1.08 | 6/6, 1.02 |
| 27 | 6/6, 0.86 | 6/6, 1.02 |
| 28 | 6/6, 0.96 | 6/6, 1.06 |
| 29 | 6/6, 3.03 | 6/6, 3.03 |
| 30 | 6/6, 0.83 | 6/6, 0.98 |
| 115 | 3/6, 0.76 | 3/6, 1.04 |
| 129 | 6/6, - | 6/6, - |
| 2845 | 6/6, 0.82 | 6/6, 0.99 |
| 2860 | 6/6, 0.80 | 6/6, 1.00 |
| 2890 | 5/6, 0.86 | 6/6, 0.98 |
| 28120 | 1/6, -3.31 | 3/6, -1.10 |

silence 400 (new default): right 175/180; first act over all timed runs (not 9, 18, 29): median 0.91 s, p25 0.79, p75 0.99, p90 1.11 (n=160)
silence 700 (old default): right 176/180; first act over all timed runs (not 9, 18, 29): median 0.98 s, p25 0.94, p75 1.06, p90 1.16 (n=158)

Pauses in the middle of a sentence, 12 runs each (this pass and `runs/ab-final47-extra.jsonl`):

| Pause | 400 ms | 700 ms |
|---|---:|---:|
| 0.30 s (task 28) | 12/12 | 12/12 |
| 0.45 s | 12/12 | 12/12 |
| 0.60 s | 12/12, all 12 held | 12/12 |
| 0.90 s | 8/12 | 12/12, all 12 held |
| 1.20 s | 1/12 | 3/12 |
| 0.60 s before the changes (above) | 1/8 | 8/8 |

- 700 ms is now right at 0.9 s because of the same check: Gemini's click came after the second half began and was not run.
- The floor did not come into play on the pause clips in this pass. It waited 4 times, all on task 20, 0.14 s at the median, and those 4 runs were right.
- Wrong at 400 ms, both files: "No, the other one" (task 15) 4 of 12 (700 ms: 3 of 12; over every pass on the changed code, 19 of 24 right at each setting); task 12 twice (`click #18`, `wait 1`, `click #18`, and a wander between two Windows Update entries); tasks 14 and 25 once each with no reply from the service; task 24 once (`click #1"` refused, and the model did not send it again). At 700 ms: task 15 three times, task 5 once with no reply, and task 17 once (the form sent in two parts and then whole, so the name and email were typed twice).
- Not fixed: task 15, the 1.2 s pause, the replies that never come, and lines with junk after the number (`click #1"`, `click #1&nbsp;`), which are refused and usually sent again.

Two changes after this pass, from two of those failures: a wait of a set time between two equal acts no longer hides the repeat, and the rule for lines already run covers a form sent in parts and then whole. Each was seen once in about 3,000 runs, so a pass cannot show the change; both have unit tests. The code as committed then got 118 of 120 on the default path (`runs/final-default400.jsonl`, 4 runs a task, the scorecard reading 400 from the config): median 0.91 s, quarter mark 0.76 s, 4 of 4 on the 0.6 s pause. The two wrong runs were a single click on the file in task 10 and no reply from the service in task 12.

The setting: Balanced (`LiveRules.cs`, index 1, the default) is 400 ms; Quick stays 300 and Patient 1200. The saved setting is the index, so whoever had Balanced now gets 400. `live_silence_ms` in `config.py` is 400.

### Below 400 ms: the fixes, and why lower is not faster

The remaining double actions are fixed (commit `7be5ccf`):

- A model that wanders clicked `#8`, then `#18`, then `#8` again for one request, which undoes the first click. A single click on a place already clicked since the user last spoke is now a repeat; new words or an undo clear it.
- Lines like `click #1"` or `click #12;` were refused. The junk after the number is now dropped and the click runs.

Two gaps turned up while setting up the 200 and 300 ms passes. Both matter more the shorter the pause:

- The scorecard never played Live's voice; the app does (`speak` on). The difference matters because the agent treats a reply that is already playing as the answer to the whole request: the quiet floor is skipped, and voice heard while the reply plays is taken for its echo. In the final 400/700 pass the voice came before the act in 42 of 334 single-request runs. In the app the quiet floor would not have applied to those 42; the scorecard applied it.
- A reply that starts inside a pause talks over the rest of the request. With speakers, the app holds the microphone while a reply plays and learns the reply's level from its first 0.3 s. Words said in that window raise the bar they have to clear, so the rest of the request can be lost.

The fix for both: the agent's voice now waits for the same quiet as an act (in `agent.py`, the voice note under `SETTLE_MAX_S`, with six tests in `tests/test_live_spoke_again.py`).

- A reply that would start sooner than the floor after the user's last words is held, then played whole and in order once the quiet is long enough.
- It is dropped when the service hears the user again: Gemini interrupts it, or the user's voice opens a new turn. The service then answers the whole request.
- Voice heard only on our side, such as a cough, makes a held reply wait but cannot drop it.
- Steady noise holds a reply for the floor at most.

At 400 ms this costs nothing measurable: in 176 runs Live's first voice never came within 0.7 s of the end of the request (median 1.42 s). It only acts when the service ends a turn inside a pause.

The scorecard now records, per run:

- when Live's voice started and when a tool was called while the user was still speaking a clip (`spoke_mid`, `calls_mid`);
- how often the user's voice cut Live off;
- with `SCORECARD_SPEAK=1`, the voice played as the app plays it, and when the user would hear it.

`scripts/mid_request.py` sums these per arm. Six new pause tasks put the pause inside the request, where a person stops to think, rather than before a correction (`scripts/make_mid_pause_clips.py`):

- 2460 and 2490: 0.6 and 0.9 s after "Type this."
- 360 and 390: 0.6 and 0.9 s after "Type hello world in"
- 1790 and 1795: 0.9 s after "Fill in the form." and after "Dana Lee,"

#### The passes

The key's quota for `gemini-live-1`, the app's default, ran out after about 30 runs of the first pass:

- first six sessions at a time were refused, then three, then every session;
- after 25 idle minutes a single session went through;
- two at a time finished 2 runs in 22 minutes, each run using about 6,000 tokens, so the limit is on sessions or requests, not tokens;
- three hours later every session was still refused, while text models answered on the same key.

The eight runs that finished are in `runs/sweep234-partial.jsonl` and `runs/sweep2-partial.jsonl`. Every pass below ran on `gemini-4-live`, the other Live model the key reaches. All arms in a pass ran on the same model, interleaved run by run, with the voice played as in the app.

Every task, 200, 300 and 400 ms in turn (`runs/g4sweep.jsonl`, 6 runs a task, so 2 a setting):

| Setting | Regular tasks right | Tool call arrives, median | First voice, median |
|---|---:|---:|---:|
| 200 ms | 65 of 68 | 0.82 s | 1.42 s |
| 300 ms | 68 of 68 | 0.78 s | 1.38 s |
| 400 ms | 65 of 68 | 0.79 s | 1.44 s |

- Pause tasks (2845, 2860, 2890, 360, 390, 2460, 2490, 1790, 1795): 15, 17 and 15 of 18.
- Two-request tasks (13, 15, 16, 20, 115): 14, 16 and 15 of 18.
- No wrong run follows the setting:
  - the 0.9 s pause before "No, wait" (2890) clicked PDF at 200 and at 400 ms, 2 of 2 each;
  - "No, the other one" (15) got "clicking CSV" said and no call, the model's slip at every setting;
  - the form with a 0.9 s pause after "Dana Lee," (1795) failed once at each setting;
  - task 115 asked "which export button?" in all 4 runs at 200 and 300 ms, against 0 of 2 at 400. Two runs a setting cannot tell that from chance.
- Live's voice started before the user had finished in 4 of 36 pause-task runs at every setting. All of them came after "Type this." or "Fill in the form." and a 0.9 s pause, which is longer than the 0.7 s wait even at 400 ms.

Does the setting do anything? 100, 400 and 1200 ms on 21 single-request tasks and the 0.6 s pause (`runs/g4knob.jsonl`, 9 runs a task, 3 a setting):

| Setting | Right | Tool call arrives, median (quarter marks) | First voice, median |
|---|---:|---:|---:|
| 100 ms | 61 of 63 | 0.85 s (0.76 to 0.95) | 1.43 s |
| 400 ms | 63 of 63 | 0.80 s (0.71 to 0.93) | 1.44 s |
| 1200 ms | 63 of 63 | 1.42 s (1.39 to 1.46) | 2.01 s |

- Above 400 ms the setting adds its time.
- Below 400 ms it gains nothing.
- At 100 ms the 0.3 s breath in "Click Export as PDF. No, wait, click Export as CSV." (task 28) ended the turn, and PDF was clicked in 2 of 3 runs.
- The 0.6 s pause was right in all 9 runs; the hold caught the early click at 100 and at 400 ms.

Is it the service's end-of-speech wait? Our side can end the turn itself (`SCORECARD_MANUAL_END_MS`: Gemini's detection off, the end of the turn sent a set time after the clip's last word, which is sooner than any real detector could know). Run on the same 21 tasks, 3 runs each, side by side (`runs/g4man150.jsonl`, `runs/g4man300.jsonl`, `runs/g4auto400.jsonl`):

| Turn ended by | Right | Tool call arrives, median | First voice, median |
|---|---:|---:|---:|
| our side, 150 ms after the last word | 62 of 63 | 0.83 s | 1.41 s |
| our side, 300 ms after | 63 of 63 | 0.77 s | 1.37 s |
| Gemini, 400 ms setting | 63 of 63 | 0.83 s | 1.46 s |

At 400 ms or less, the time is the model's own: about 0.8 s from the end of speech to a tool call, however soon it learns the turn is over.

#### What to do

- **Keep 400 ms as the default.** Below it nothing is faster on Gemini, and the turn ends inside shorter breaths, as at 100 ms. With the hold, the floor and the voice wait, 200 and 300 ms were as accurate as 400 in these passes, but they buy nothing.
- **Quick (300 ms) is no quicker** than Balanced on this evidence.
- **The earlier passes agree.** On `gemini-live-1`, 400 against 700 ms moved the median first act by 0.07 s (0.91 against 0.98 s), far less than the 0.3 s difference in the setting. A pass of 200 against 400 ms on `gemini-live-1` would confirm the same floor there, once its quota is back.
- **What would be faster is not the pause.** It is a model that answers sooner, or acting on simple commands without the model (section 3).
- **`unfinished-words.patch` is still untested on Gemini.** When what was heard so far stops on a word a request cannot end on, it makes an act or a reply wait for 1.5 s of quiet instead of the usual floor. Examples are "the", "to", "and", a trailing comma, "Type this", and "the button that says". Endings that finish a command, like "in", "on" and "that" ("Log in", "Turn it on", "Undo that"), are left out. It is aimed at the 0.9 s pauses above, where a reply can start before the user goes on. Gemini's transcript came before the act in 388 of 428 acts at 400 ms (0.3 s ahead at the median), so it is usually there to read.

## 3. A simple click with no model

The idea: hear "click Send" on the PC and press the one matching control at once, before the model answers.

- **Gemini's own transcript comes too late.** Across 108 runs the first piece of it reached us a median 2 ms before the model's first tool call (90% within 24 ms). It cannot start anything sooner.
- **The app's offline models** (`scripts/fastpath_eval.py`, the scorecard's own clips with 0.3 s of lead-in and the 300 ms of quiet that ends them, on this machine's 4 CPUs at idle):

| Model | Transcription, median | Empty transcripts | Fast path fired | Right when fired | End of speech to click |
|---|---:|---:|---:|---:|---:|
| `parakeet:v3` (int8) | 203 ms | 17 of 34 clips | 0 of 30 tasks | - | - |
| `whisper:small` | 884 ms | 0 of 34 | 2 of 30 | 2 of 2 | 1.22 and 1.28 s |
| `canary:180m-flash` | - | - | - | - | does not install: its pinned `config.json` answers HTTP 404 |

- On those two tasks Gemini clicked at a median 0.91 and 0.96 s as shipped, and 0.80 and 0.73 s at 300 ms of silence. The local times are 320 ms of quiet, the transcription and an allowance of 25 ms for the click.
- A strict matcher ("click/press/open [the] NAME [button]", one enabled element with exactly that name) fired on 2 of 30 requests. People say "open the link", "go to Network and Internet" (the control is "Network & internet") or "take the I Agree box" (Whisper's hearing of "tick"); a looser matcher is the model's job, and a wrong click is worse than a slow one.
- The model hears the same words and acts too, so a local click would also need a guard against the second press.
- Not built. Also found: the Canary entry no longer downloads.

### Parakeet's empty transcripts: found and fixed

Parakeet returned nothing, or the first words only, whenever the audio it was given was under about 2.5 s in all. On the 21 clips of 1.6 s or less, padded with silence to a fixed total length:

| Total length | 1.5 s | 2.0 s | 2.1 s | 2.2 s | 2.3 s | 2.4 s | 2.5 s | 3.0 s | 6.0 s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Heard | 3/21 | 1/21 | 0/21 | 3/21 | 1/21 | 0/21 | 21/21 | 21/21 | 21/21 |

It is the length, not the resampling (a filtered resample gave 17 of 34 empty against 16 for the app's linear one) and not digital silence (quiet noise in its place: 16 of 34 empty, against 18 with zeros). Push-to-talk sends only what was said while the key was down, so most commands are shorter than that. `9a03a6a` pads Parakeet's audio to 3 s; on the 34 clips resampled to 16 kHz, as push-to-talk records them: 9 of 36 transcripts empty before, none after, and the short commands right word for word except "I agree" written "iEGree"; median 206 ms before and 213 ms after.

Still open: on the 5 s two-sentence clip of task 28 it sometimes repeats a word ("Click higher higher higher ..."); that clip is over 3 s, so the pad does not touch it.

With the fix (`runs/fastpath-parakeet-padded.jsonl`): no transcript empty, median 225 ms, and the matcher fired on the same 2 tasks, both right, with the click at 0.56 s after the end of speech. Gemini took 0.92 and 0.99 s on those tasks at 700 ms the same day. That is the one place left where 0.4 s could be saved, on the simplest commands only, and it takes building: the local end-of-speech, a guard so the model's own click on the same thing is not run twice, and the same 0.3 s pause problem as Quick (0.77 s with a 500 ms hold).

## After merging main: main's code against the branch

On 18 December main was 211 commits ahead (`bb54f77`), with its own fixes for some of the same double actions: a batch that already ran in the turn is not run again, and tidy lines reads several slips in act lines. The branch was merged with it (`9618daa`; the merge commit says how each overlap was settled) and the two were scored side by side: four processes at once, main's code and the branch's, voice played (`SCORECARD_SPEAK=1`), the scorecard as on `bench/live` at `84542ff` with the switches above. A new test key was used. gemini-live-1, the app's default, refused it after 24 runs ("You exceeded your current quota", and still 1.5 hours later), so these passes ran on gemini-4-live. The 24 runs are in `runs/main-live1-cut.jsonl` and `runs/branch-live1-cut.jsonl`. No run error in the 699 runs below.

`scripts/compare.py` makes every table here.

### Pauses in the middle of a request

Both codes with 400 and 700 ms in turn, 6 runs a cell (`runs/main-g4-pause.jsonl`, `runs/branch-g4-pause.jsonl`):

| Pause | main 400 | branch 400 | main 700 | branch 700 |
|---|---:|---:|---:|---:|
| 0.3 s, "Click Export as PDF. No, wait, click Export as CSV." (task 28) | 6/6 | 6/6 | 6/6 | 6/6 |
| 0.45 s, the same | 6/6 | 6/6 | 6/6 | 6/6 |
| 0.6 s, the same | 0/6 | 6/6 | 6/6 | 6/6 |
| 0.9 s, the same | 1/6 | 3/6 | 0/6 | 6/6 |
| 1.2 s, the same | 0/6 | 0/6 | 0/6 | 0/6 |
| 0.6 s after "Type this." | 6/6 | 6/6 | 6/6 | 6/6 |
| 0.9 s after "Type this." | 5/6 | 6/6 | 5/6 | 6/6 |
| 0.6 s after "in" (hello world in the name field) | 6/6 | 6/6 | 6/6 | 6/6 |
| 0.9 s after "in" | 6/6 | 6/6 | 6/6 | 6/6 |
| 0.9 s after "Fill in the form." | 6/6 | 6/6 | 6/6 | 6/6 |
| 0.9 s after "Dana Lee," | 4/6 | 6/6 | 6/6 | 4/6 |
| All | 46/66 | 57/66 | 53/66 | 58/66 |

- Main's wrong runs: PDF clicked inside the pause (all six at 0.6 s and 400 ms; at 0.9 s, five at 400 and all six at 700, where Gemini's click arrived after the second half began); "Type this." typed as text and then retyped (0.9 s, once at each setting); the form acted on before the name, which was left empty (twice at 400).
- The branch held the act until the user stopped (`SPOKE_AGAIN`) in 4 of its 6 right runs at 0.6 s and 400 ms, and in all 6 at 0.9 s and 700 ms; in the others the model waited by itself.
- The branch's wrong runs: at 400 ms, PDF clicked inside the 0.9 s pause three times, about 3.1 s before the end, which the 0.7 s floor cannot cover; at 700 ms the form twice, where the model chose the country with a key (`keyboard down`, `press f`) instead of from the list.
- Live talking before the user had finished: main 18 of 66 at 400 ms and 14 at 700; the branch 10 and 2. The branch dropped held voice 6 times at each setting, each time because the user went on. No first voice in any arm came under 0.7 s, so the gate never held a reply at its start.

### The 30 tasks

The branch with 400 and 700 ms in turn, 10 runs a task; main at its shipped 700 ms, 5 runs a task (`runs/branch-g4-tasks.jsonl`, `runs/main-g4-tasks.jsonl`). Task 28 is in the pause table.

| # | main 700 | branch 700 | branch 400 |
|---|---:|---:|---:|
| 1 | 5/5, 0.98 | 5/5, 0.96 | 5/5, 0.89 |
| 2 | 5/5, 0.96 | 5/5, 0.94 | 5/5, 0.79 |
| 3 | 5/5, 1.00 | 5/5, 1.00 | 5/5, 0.93 |
| 4 | 5/5, 1.10 | 5/5, 1.09 | 5/5, 1.08 |
| 5 | 5/5, 1.08 | 5/5, 1.08 | 5/5, 0.97 |
| 6 | 5/5, 1.07 | 5/5, 1.08 | 5/5, 0.87 |
| 7 | 5/5, 0.96 | 5/5, 1.00 | 5/5, 0.90 |
| 8 | 5/5, 0.98 | 5/5, 1.04 | 5/5, 0.96 |
| 9 | 5/5, 0.98 | 5/5, 1.00 | 5/5, 0.89 |
| 10 | 5/5, 0.97 | 5/5, 0.97 | 5/5, 1.00 |
| 11 | 5/5, 1.07 | 5/5, 1.08 | 5/5, 0.94 |
| 12 | 5/5, 0.99 | 5/5, 1.00 | 5/5, 0.88 |
| 13 | 5/5, 0.94 | 5/5, 0.93 | 5/5, 0.76 |
| 14 | 5/5, 0.97 | 5/5, 0.97 | 5/5, 0.89 |
| 15 | 4/5, 0.94 | 5/5, 0.95 | 4/5, 0.94 |
| 16 | 5/5, 0.98 | 5/5, 0.98 | 5/5, 0.95 |
| 17 | 5/5, 1.00 | 5/5, 0.98 | 5/5, 1.01 |
| 18 | 5/5 | 5/5 | 5/5 |
| 19 | 5/5, 0.92 | 5/5, 0.90 | 5/5, 0.89 |
| 20 | 5/5, 0.76 | 5/5, 0.77 | 5/5, 0.69 |
| 21 | 5/5, 1.03 | 5/5, 1.01 | 5/5, 1.00 |
| 22 | 5/5, 1.05 | 5/5, 1.03 | 5/5, 0.90 |
| 23 | 5/5, 0.96 | 5/5, 0.96 | 5/5, 0.74 |
| 24 | 5/5, 0.98 | 5/5, 1.00 | 5/5, 0.99 |
| 25 | 5/5, 0.95 | 5/5, 0.96 | 5/5, 0.96 |
| 26 | 5/5, 1.05 | 5/5, 1.07 | 5/5, 1.03 |
| 27 | 5/5, 0.97 | 5/5, 0.97 | 5/5, 0.79 |
| 29 | 5/5, 3.04 | 5/5, 3.03 | 5/5, 3.03 |
| 30 | 5/5, 1.02 | 5/5, 0.98 | 5/5, 0.96 |

- Right: main at 700 ms 144 of 145, the branch at 700 ms 145 of 145, at 400 ms 144 of 145. Both wrong runs were "No, the other one" (task 15) answered in words with no click.
- First act, median (quarter mark, three-quarter mark, 90th percentile): main at 700 0.98 s (0.95, 1.05, 1.09); the branch at 700 1.00 s (0.96, 1.05, 1.10); at 400 0.91 s (0.79, 1.01, 1.07).
- First voice heard, median: 1.61 s on main, 1.62 and 1.54 s on the branch. Live never talked before the user had finished on these short requests.

### The event loop, again

`scripts/loop_lag.py 2560x1440`, four runs each, on main `bb54f77` and the branch: the longest stall 60.3 to 65.6 ms against 1.8 to 4.5 ms; blocked over 5 ms about 1.6 s a run against none. Frames reached the model at the same rate, 3.43 a second against 3.49: on main the script's own pusher shares the blocked loop, so its 32 frames took 9.3 s, not 8.

## Files

- `runs/ab-listonly.jsonl`, `runs/ab-silence.jsonl`: every run, with `variant`.
- `runs/ab-silence3.jsonl`, `runs/ab-silence3-pause.jsonl`: the 400/500/700 ms passes.
- `runs/ab-fixed47.jsonl` and `-extra` (first pass on the changes), `runs/ab-final47.jsonl` and `-extra` (final pass), `runs/final-default400.jsonl` (the code as committed, default setting).
- `runs/sweep234-partial.jsonl`, `runs/sweep2-partial.jsonl`: the runs of the 200/300/400 ms passes that finished before the quota ran out.
- `runs/g4sweep.jsonl` (200/300/400 ms, every task), `runs/g4knob.jsonl` (100/400/1200 ms), `runs/g4man150.jsonl`, `runs/g4man300.jsonl` and `runs/g4auto400.jsonl` (turns ended by our side against the service): `gemini-4-live`, voice played.
- `unfinished-words.patch`: the longer wait after unfinished words, with its tests, not yet applied.
- `runs/fastpath-parakeet.jsonl` (before the fix), `runs/fastpath-parakeet-padded.jsonl` (after), `runs/fastpath-whisper.jsonl`: one line per task: clips, what was heard, transcription ms, and the click and verdict where the matcher fired.
- `../scorecard/scorecard.py` and `../scorecard/clips/` (the pause clips): the `listonly`, `silence`, `silence3`, `silence47` and `arms` kinds for `SCORECARD_ALT` in `scorecard.py` (`arms:0:200,300,400` takes the settings in turn); tasks 2845, 2860, 2890, 28120, 2460, 2490, 360, 390, 1790 and 1795; `SCORECARD_SPEAK=1`; the measures while the user is still talking; and a wait and retry when the service answers with a quota error.
- `list-only.patch`: the switch tested in 1, on `2505c40`.
- `runs/main-g4-pause.jsonl`, `runs/branch-g4-pause.jsonl`, `runs/main-g4-tasks.jsonl`, `runs/branch-g4-tasks.jsonl`, `runs/*-live1-cut.jsonl`: main's code against the branch after the merge.
- `scripts/ab_summary.py` (the tables above, `SCORECARD_DIR=<scorecard folder> python ab_summary.py runs/<file>`), `scripts/fastpath_eval.py` (`FREEFALL_SRC` picks the code under test), `scripts/make_pause_clips.py`, `scripts/make_mid_pause_clips.py`, `scripts/loop_lag.py`, `scripts/fix_events.py` (what each change did per arm, and every wrong run), `scripts/mid_request.py` (voice and tool calls before the user finished, per arm), `scripts/compare.py` (main against the branch).
