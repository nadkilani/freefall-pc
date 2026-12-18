# Speed options: what would make a spoken request faster

Code under test: `2505c40` on `claude/nifty-newton-w73yyi` (the Live frame loop off the event loop), model `gemini-live-1`, 2026-12-18, from a Linux cloud container through an HTTPS proxy. Scored with `scorecard.py` from `bench/live` (RUNBOOK.md there), with the two A/B switches in `scorecard-variants.patch` added to it. Each pass alternates its two settings run by run in every process, so both arms ran side by side. No quota or service error in 704 runs.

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
- Keep 700 ms as the default. Quick stays a setting for people who never pause mid-sentence.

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
- Not built. Worth a look on their own: Parakeet returning nothing for half of these short commands (this CPU has AVX-512 VNNI), and the Canary entry that no longer downloads.

## Files

- `runs/ab-listonly.jsonl`, `runs/ab-silence.jsonl`: every run, with `variant`.
- `runs/fastpath-parakeet.jsonl`, `runs/fastpath-whisper.jsonl`: one line per task: clips, what was heard, transcription ms, and the click and verdict where the matcher fired.
- `scorecard-variants.patch`: the `listonly` and `silence` kinds for `SCORECARD_ALT` in `scorecard.py`.
- `list-only.patch`: the switch tested in 1, on `2505c40`.
- `scripts/ab_summary.py` (the tables above, `SCORECARD_DIR=<scorecard folder> python ab_summary.py runs/<file>`), `scripts/fastpath_eval.py`, `scripts/loop_lag.py`.
