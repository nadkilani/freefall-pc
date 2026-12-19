# Round 17: where the 0.89 s goes, and what cuts it

- Commit under test: `origin/main` = `3ae0da236152c4b36c39996496459e61bb5405b9` (its Live code is the same as `a8910db`). Model `gemini-live-1`. Date 2026-12-19. Linux cloud container, through the HTTPS proxy.
- Goal set by the product owner: act about 0.50 s after the person stops talking, with at least 285 of 300 right.
- **Not reached.** The built change (`speed.patch`) scored 285 of 290 on a full pass with task 3 missing (see "The full pass"). Median 0.90 s, against 0.89 s on round 16. The service's turn end moved 0.2 s earlier, and the model took 0.2 s longer after it.
- The ruler is unchanged: the judges and the timing in `scorecard.py` are as on `bench/live` before this round. Driver changes are listed at the end.
- Quota: no quota error was seen in any saved run. Three workers of the full pass never reported back. The driver's quota retry loop is the likely cause; it is not confirmed. See "Sessions used".

## 1. Where the time goes

Round 16's raw runs (`../round16/runs/a8910dbb….jsonl`, 288 timed tries). Times are seconds after the end of speech. Square brackets give the quarter marks.

| Step | Median [quarters] |
|---|---|
| End of speech to the service's tool call | 0.86 [0.74–0.96] (n=269; leaves out tasks 9, 18, 29) |
| Tool call to the act running | 0.02 [0.02–0.02] (n=249; the simulated app's per-line delay) |
| First acts held by the settle wait | 1 of 269, for 20 ms |
| Scorecard time (all counted tries) | 0.89 [0.76–0.99] |

Round 16's trace dropped the service's own turn-end signal. The driver hid the agent's `vad` rows, and the Gemini session does send `voiceActivity: ACTIVITY_END`. The driver now records every server message by kind (`server`) and the turn ends (`vad`). At the shipped 400 ms, the `sil=400` arms of A/Bs 1, 4 and 5 (51 tries) split like this:

| Step | Median [quarters] |
|---|---|
| End of speech to the service's ACTIVITY_END | 0.59 [0.55–0.61] |
| ACTIVITY_END to the tool call | 0.30 [0.17–0.37] |
| Tool call to the act | 0.02 |
| First acts held by the settle wait | 1 of 51 |

- The settle hold costs nothing today. It counts quiet from the last *voiced* 40 ms chunk. The clips go unvoiced 0.12 s before they end (median over 45 clips), so the hold only touches calls that arrive before 0.58 s, and almost none do.
- The whole 0.87 s is the service: about 0.6 s to end the turn, then about 0.3 s for the model.
- The model's part is not fixed. With a shorter silence the service ends the turn sooner, but the model then takes longer (section 2a). The model seems to start work before it sends ACTIVITY_END.

## 2. Levers

All A/Bs alternate the settings run by run inside each process (RUNBOOK). Each process handled one task, with the start arm rotated across tasks.
- Speed subset: tasks 1, 3, 8, 14, 19, 23.
- Pause subset: tasks 13, 15, 24, 28, 30 and 2860. 2860 is the 0.6 s pause clip; 129 is not a pause clip.
- "10 runs per arm" is read as at least 10 per arm per subset, spread over its tasks: 12 to 36 on the speed subset, 16 on the pause subset (6 of them on 2860), 24 in the check on 12 other tasks.
- `hold` is the agent's `settle_s`, in seconds of quiet after the last voiced audio. Where it is not given, it is the shipped formula, silence + 0.3 s with a 0.7 s cap. That gives 0.7 at 400 ms, 0.5 at 200, 0.4 at 100 and 0.3 at 1 ms.
- Median is the scorecard time.
- At n=12 the median moves by about ±0.07 s between identical arms: `sil=100` was 0.78, 0.87, 0.73 and 0.86 in four A/Bs, and `res=LOW` was 0.77 and 0.88.

| Lever | Arm | Subset | Runs | Median s | Right | What went wrong |
|---|---|---|---:|---:|---:|---|
| a. silence | 400 (shipped) | speed | 12 | 0.92 | 12/12 | |
| a | 200 | speed | 12 | 0.87 | 12/12 | |
| a | 100 | speed (A/Bs 1–3) | 36 | 0.80 | 35/36 | task 19: clicked File before ctrl+s (a model slip seen at every setting) |
| a | 1 (lowest tried; 0 and 20 were also accepted) | speed | 12 | 0.94 | 12/12 | turn end 0.36 s, but the model took 0.57 s after it |
| b. end sensitivity | 100, LOW | speed | 12 | 0.78 | 12/12 | the same as 100 within noise (0.86 in the same A/B) |
| b. sensitivity, padding | 100, HIGH, prefixPaddingMs 0 | speed | 12 | 0.86 | 12/12 | same as 100 |
| c. client end, oracle | activityEnd exactly at the clip's end | speed | 12 | 0.72 | 11/12 | tool call 0.70 s: the model alone. Task 19 as above. |
| c. client end | energy detector, 120 ms hangover | speed | 12 | 0.66 | 12/12 | |
| c | energy detector, 200 ms hangover | speed | 12 | 0.79 | 12/12 | |
| c | 120 ms, hold 0.8 | pause | 16 | 0.73 | 16/16 | 2860 6/6 |
| c | 120 ms, hold 0.8 | 12 other tasks | 24 | 0.67 | 22/24 | task 17 twice: the turn ended inside the long form sentence, and the model typed `danalee@example.com`, then left name and email empty |
| d. turnCoverage | 100, TURN_INCLUDES_ONLY_ACTIVITY | speed | 12 | 0.88 | 12/12 | none (0.87 for 100 in the same A/B) |
| d. mediaResolution | 100, LOW | speed | 24 | 0.83 | 24/24 | 0.77 then 0.88: noise |
| d. thinkingLevel | 100, MINIMAL set explicitly (the documented default) | speed | 12 | 0.85 | 12/12 | none |
| e. no hold | 100, hold 0 (act at once; spoke-again guard only) | pause | 16 | 0.78 | 12/16 | 2860 3/6 and task 28 1/2: PDF clicked inside the pause, before the user went on |
| e | 100, hold 0.7 | pause | 16 | 0.86 | 16/16 | 2860 6/6, two of them saved by the hold |
| e | 100, hold 0.8 | pause | 16 | 0.93 | 15/16 | task 15: "No, the other one" answered with no click (known slip) |
| e | 400 (shipped) | pause | 16 | 0.86 | 15/16 | task 24: typed nothing |
| a+e (the build) | 100, hold 0.8 | 12 other tasks | 24 | 0.83 | 24/24 | |
| shipped | 400 | 12 other tasks | 24 | 0.89 | 24/24 | |

The turn-end split by arm (A/Bs 1 to 3 and 6, speed subset):

| Arm | Service turn end | Turn end to tool call | Tool call |
|---|---:|---:|---:|
| silence 400 | 0.55 | 0.34 | 0.90 |
| silence 200 | 0.38 | 0.50 | 0.85 |
| silence 100 (n=36) | 0.35 | 0.40 | 0.77 |
| silence 1 | 0.36 | 0.57 | 0.92 |
| client end, 120 ms | −0.02 | 0.66 | 0.64 |
| client end, 200 ms | 0.08 | 0.71 | 0.77 |
| oracle end at 0 | 0.00 | 0.70 | 0.70 |

What this says:

- **The service will not end a turn sooner than about 0.33 s after the clip ends**, whatever `silenceDurationMs` is. That floor is about 0.45 s after the last voiced audio, and from 100 ms down to 0 the end time does not move.
- **The model needs about 0.55–0.7 s after the true end of the turn.** Even the oracle, which ends the turn exactly at the clip's end (no real detector can), gets the tool call at 0.70 s. The client-end runs got 0.55 to 0.64 s.
- **No setting on the model's side moved it.** End sensitivity, prefix padding, turnCoverage, media resolution and explicit MINIMAL thinking were all within noise. All of those fields were accepted. Thinking is already at MINIMAL by default on `gemini-live-1` (Gemini docs), so it cannot go lower. Frames are sent only when the screen changes, and the system instruction (about 4.3 k characters) and tools (1.6 k) go at setup, so none of them is on the critical path.
- **The hold cannot go below about 0.75 s of quiet without breaking the 0.6 s pause case.** The 0.6 s clip (2860) has 0.72 s without voice between "Click Export as PDF." and "Wait…". Task 28 has gaps of 0.44 and 0.56 s. The first half is a whole sentence, so a hold that depends on whether the words so far finish a sentence cannot tell this pause from the end. With no hold, PDF was clicked in 3 of 6 tries of 2860 and 1 of 2 of task 28. The spoke-again guard alone does not catch a call that comes *inside* the pause.
- So **0.50 s is out of reach while 2860 stays right**:
  - A 0.75 s hold after the last voiced audio is about 0.63 s after the clip ends.
  - The fastest real turn end (client end) gets the tool call at a 0.55 s median, and the 0.8 s hold then delayed 15 of 24 first acts. Its scorecard time was 0.67 s.

## 3. The change built (`speed.patch`)

What it does:
- `src/freefall/config.py`: the default `live_silence_ms` goes from 400 to 100.
- `src/freefall/live/agent.py`: the settle hold is a fixed `SETTLE_S = 0.8` s of quiet after the last voiced audio, for any known silence. It replaces `min(silence + 0.3, 0.7)`, which would have shrunk to 0.4 s at 100 ms. It still does not apply to full-duplex models or when the silence is unknown.
- Comments are updated in `gemini.py`.

Tests:
- `tests/test_live_spoke_again.py`:
  - the floor test now asserts 0.8 at 100, 300, 400, 700 and 1200 ms;
  - new: at 100 ms, an act that arrives 0.5 s into a 0.72 s pause is held, and is not run when the user goes on. It fails on the old code.
  - Timing bounds moved from 0.7 to 0.8 s of quiet. Two "no wait after long quiet" cases moved from 0.8 to 0.9 s of quiet so they stay outside the new hold.
  - No safety assertion was loosened.
- `tests/test_live_context_backends.py` asserts the 100 ms default.
- `pytest tests -k live`: 614 passed. Both new or changed floor tests fail on `3ae0da2`.
- The patch applies with `git apply` at the root of a clean export of `3ae0da2`.

What it changes for a person using the app:
- The agent waits 0.8 s of quiet after your last words before a first act that comes early, instead of 0.7 s. In practice this delays few acts: 19 of 257 first acts in the full pass, most by 20–100 ms.
- The Python default end-of-speech silence becomes 100 ms. The Windows app does **not** change with this patch. It always sends its own value, Balanced = 400 ms, from `pc/features/LiveRules.cs` (C#, outside `src/` and `pc/freefall_pc/`), and `pc/freefall_pc/features/live.py` refuses anything under 200 ms.
- `windows-default.patch` (not applied, and its C# check not compiled here) would make Balanced 100 ms and allow 100 in the request check. Quick (300 ms) would then be slower than Balanced. It would also apply to the OpenAI and Qwen Live backends, which were not measured.
- Untouched: the risk gate, stop words, Esc handling, barge-in, and the spoke-again guard (it is only fed a longer hold).

**Recommendation: do not merge either patch on this evidence.** The A/Bs gave 100 ms a 0.05–0.1 s edge (0.83 against 0.89 s on 24 tries each). The full pass, run later the same day against round 16, did not show it.

## 4. The full pass

`3ae0da2` + `speed.patch`, 10 tries a task, `--jobs 4`, `--compare a8910db…` (`runs/3ae0da236152c4b36c39996496459e61bb5405b9-speed.jsonl`, card `SCORECARD-3ae0da236152c4b36c39996496459e61bb5405b9-speed.md`).

- **Total: 285 of 290 counted tries. Task 3 is missing.** Its worker never reported, and was killed with the extra tasks below. A later single try of task 3 passed (`runs/task3-after.jsonl`, not counted). At 300 tries the total would be 285 to 295.
- **Median: 0.90 s** (277 timed tries; the middle two are both 0.90). Round 16: 0.89 s, and also 0.89 s with task 3 left out.
- The split:
  - service turn end 0.37 s [0.33–0.43];
  - turn end to tool call 0.52 s [0.36–0.60];
  - tool call to act 0.02 s;
  - end of speech to tool call 0.87 s [0.75–0.98];
  - 19 of 257 first acts held by the 0.8 s hold (median 61 ms; three of about 0.33 s).
- Moved by 2 or more against a8910db:
  - task 15: 10/10, now 7/10;
  - task 115 (not in the total): 2/10, now 4/10.
- Failed tries:
  - Task 5: clicked the link, then the same click came back, then three Page Down keys and a click on "List entry 40 (last)" ("I've scrolled down to the end of the page").
  - Task 15: no click in the first turn and none after "the other one".
  - Task 15, twice: PDF clicked in the first turn, then no click after "No, the other one" (the known slip, 4 of 16 in earlier passes at 400 ms).
  - Task 19: clicked File, then pressed ctrl+s (one click too many).
  - Task 115 (not in the total), 6 tries: no click in the first turn, then Export as CSV after "the other one".
- Not in the total: 115 4/10, 129 10/10, 200 10/10, and 1790 10/10. The driver ran 1790 by mistake: without `--tasks` it runs every task, including the speed-options pause tasks. I stopped it there.

## 5. Was 0.50 s at 285 or better reached?

No.
- The best honest pair *with the 0.6 s pause kept right* is the client end (120 ms hangover) with a 0.8 s hold: 0.67 s median on 24 tries of 12 tasks, 22 of 24 right. It broke the long form sentence (task 17) twice, so it is not safe to ship as it is.
- The safe change built here reaches 0.90 s at 285 of 290.

What going further would need:

1. **A model that answers sooner after the turn ends.** Even with the turn ended exactly at the clip's end, `gemini-live-1` needs 0.55–0.7 s to send a tool call. Nothing in the setup moved that.
2. **A trade on the pause rule.** Acting at 0.5 s means acting about 0.62 s after the last voiced audio. That is inside the 0.72 s gap of the 0.6 s pause clip, so either that case is allowed to fail, or the act must be undoable.
3. **For the client end:** a detector that survives real rooms (noise, the agent's own voice), and a guard for long sentences with natural pauses (task 17).
   - With the service's detection off, a fixed energy threshold that never sees quiet never ends the turn.
   - `activityStart` on echo would cut off the agent's own reply.
   - Neither was tested here.

## Sessions used

| What | Sessions |
|---|---:|
| Probes (`runs/probes.jsonl`: task 1 trace check; silence 0, 1, 20; client end, incl. one setup the service refused because silenceDurationMs sat next to `disabled`) | 6 |
| A/B 1 to 6 (`runs/ab-e1.jsonl` … `ab-e6.jsonl`) | 344 |
| Full pass, saved tries | 330 |
| Task 3 single try afterwards | 1 |
| **Counted** | **681** |
| Four workers killed with no output: task 3 (from the start of the pass), 360 and 390 (stalled while 1790 finished), and 1795 (just started) | at least 4; up to about 31 |

The total is 685 to about 712. **It may have gone over the 700 limit.**
- The stalled workers most likely sat in the driver's quota loop: on a `quota` answer a worker sleeps 45–105 s and tries again, up to 30 times. That loop opens a session on every try, and nothing is printed until the worker ends.
- No saved line contains `quota` or `run error`, and the try of task 3 afterwards went through.
- I stopped all Gemini use there and did not re-run task 3.

## What was not checked

- Task 3 in the full pass (above), and the C# side of `windows-default.patch` (no .NET here).
- The client end in the product:
  - only built in the driver (`Tap`, `cvad=`);
  - not with a real microphone, noise or the agent's voice playing;
  - not barge-in or "stop" while it is on.
- Any provider other than `gemini-live-1`, and `SCORECARD_SPEAK=1` (the voice played as in the app).
- `../speed-options/unfinished-words.patch` (a longer hold after unfinished words). It cannot help the 2860 case, whose first half is a whole sentence.
- Whether the A/B edge for 100 ms (0.05–0.1 s) is real. The full pass did not show it.

## Driver changes (`../scorecard/scorecard.py`, committed in place)

- Every server message is logged by kind and time (`server`), and so is the service's turn start and end (`vad`, which the trace used to drop). `end_t` and `settle_s` are saved per run.
- `SCORECARD_ALT=combo:START:arm/arm/...` takes arms of several settings in turn, run by run, for example `combo:0:sil=400/sil=100,hold=0.8/cvad=120,hold=0.8`.
- Keys:
  - `sil` silenceDurationMs;
  - `hold` the agent's settle_s;
  - `sens` endOfSpeechSensitivity;
  - `pad` prefixPaddingMs;
  - `cov` turnCoverage;
  - `res` mediaResolution;
  - `think` thinkingLevel;
  - `manual` the old oracle end;
  - `cvad` the client end;
  - `fix`.
- The setup overrides are read per run, so the arms can alternate within one process. The oracle end (`SCORECARD_MANUAL_END_MS`) is now read per run too.
- `cvad=N`: Gemini's detection is off, and the agent's `voiced` energy check sends `activityStart` (with the two chunks before it again) and `activityEnd` after N ms without voice. It gives the agent the same activity events. It is an experiment, never on for the scorecard.
- The scorecard's judges and timing are unchanged.

## Files

- `speed.patch`: the build. `windows-default.patch`: the app side, not applied.
- `runs/3ae0da236152c4b36c39996496459e61bb5405b9-speed.jsonl`, `runs/sc.log`, `SCORECARD-3ae0da236152c4b36c39996496459e61bb5405b9-speed.md`: the full pass.
- `runs/ab-e1.jsonl` … `ab-e6.jsonl`: every A/B try, with `variant`. `runs/probes.jsonl`, `runs/task3-after.jsonl`.
- `scripts/breakdown.py <runs.jsonl>`: section 1. `scripts/arms.py "<glob>"`: the per-arm tables.
