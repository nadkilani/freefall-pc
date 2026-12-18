# Speed options: what would make a spoken request faster

Code under test: `2505c40` on `claude/nifty-newton-w73yyi` (the Live frame loop off the event loop), model `gemini-live-1`, 2026-12-18, from a Linux cloud container through an HTTPS proxy. Scored with `scorecard.py` from `bench/live` (RUNBOOK.md there), with the A/B switches in `scorecard-variants.patch` added to it. Each pass alternates its settings run by run in every process, so all arms ran side by side. No quota or service error in 1,160 runs.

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

## Files

- `runs/ab-listonly.jsonl`, `runs/ab-silence.jsonl`: every run, with `variant`.
- `runs/ab-silence3.jsonl`, `runs/ab-silence3-pause.jsonl`: the 400/500/700 ms passes.
- `runs/fastpath-parakeet.jsonl` (before the fix), `runs/fastpath-parakeet-padded.jsonl` (after), `runs/fastpath-whisper.jsonl`: one line per task: clips, what was heard, transcription ms, and the click and verdict where the matcher fired.
- `scorecard-variants.patch`: the `listonly`, `silence` and `silence3` kinds for `SCORECARD_ALT` in `scorecard.py`, and tasks 2845 and 2860.
- `list-only.patch`: the switch tested in 1, on `2505c40`.
- `scripts/ab_summary.py` (the tables above, `SCORECARD_DIR=<scorecard folder> python ab_summary.py runs/<file>`), `scripts/fastpath_eval.py` (`FREEFALL_SRC` picks the code under test), `scripts/make_pause_clips.py`, `scripts/loop_lag.py`.
