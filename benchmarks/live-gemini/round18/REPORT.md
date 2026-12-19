# Round 18: other Live models, and the service's floor on gemini-live-1

- Commit under test: `3ae0da236152c4b36c39996496459e61bb5405b9` (exported to a scratch folder, `speed.patch` not applied). Date 2026-12-19. Linux cloud container, through the HTTPS proxy. Default model `gemini-live-1`.
- Driver changes (in `scorecard/scorecard.py`, nothing else touched, no product code): combo keys `model=`, `bare=1`, `text=1` and `maxtok=N`; a `SCORECARD_NO_QUOTA_RETRY=1` switch that turns the 30-try quota loop into one try; the run records `model`, `bare`, `aend_off_s` (when the client sent `activityEnd`, seconds after the clip's end) and `aend_to_toolcall_s` (from that send to the first `toolCall` message).
- **Quota:** no quota answer in any run (`grep -i quota` over every raw file of the round prints nothing). No run was retried.
- **Sessions used: 86 of 90**, counted by hand: 1 quota check, 3 model probes, 48 in job B, 24 in job C, 1 probe of `text=1`, 1 probe of `maxtok=32`, 8 in the extra arm.
- Raw runs are in `runs/` (one file per job and task, each line has `variant`). The model list is `models.json`. `scripts/arms.py` is round 17's reader, unchanged.

## Job A: Live models this key can list

The model list request returned 75 models; 12 support `bidiGenerateContent` (`models.json` has name, display name, description and methods; every description is just the model's name):

`gemini-3.5-transcribe-live`, `gemini-2.5-flash-native-audio-latest`, `gemini-2.5-flash-native-audio-preview-09-2025`, `gemini-2.5-flash-native-audio-preview-12-2025`, `gemini-3.1-flash-live-preview`, `gemini-3.8-live`, `gemini-3.8-live-extended-thinking`, `gemini-4-live`, `gemini-robotics-er-2-streaming-preview`, `gemini-3.5-live-translate-preview`, `gemini-4-live-translate`, `gemini-transcribe-live-1`.

`gemini-live-1`, the model the product uses and the one that answered all baseline runs, is not in this list, although sessions on it work. I chose `gemini-4-live`, `gemini-3.8-live` and `gemini-3.1-flash-live-preview`. I skipped the transcribe, translate and robotics models (not for tool-driven control), the 2.5 native-audio models (older) and `gemini-3.8-live-extended-thinking` (extra thinking is slower by design). I did not test any skipped model.

## Job B: is another Live model faster?

Speed subset (tasks 1, 3, 8, 14, 19, 23), at the shipped settings (silence 400 ms, hold as shipped). One process per task rotated four arms run by run, so each model has 2 tries per task = 12 tries, and `gemini-live-1` has the same 12 in the same processes. **Departure from the brief:** the four arms share one baseline instead of a separate alternation per model, to stay inside 90 sessions. All three models accepted the setup as it is; no field was removed. Numbers come from `scripts/arms.py` over `runs/jobB-task*.jsonl`. Quarter marks in square brackets, seconds after the end of speech.

| Arm | Right | Scorecard time (median) | Service turn end | Turn end to tool call | Tool call (first) | Failed tries |
|---|---:|---|---|---|---|---|
| gemini-live-1 | 12/12 | 0.98 [0.76–1.02] | 0.59 [0.58–0.63] | 0.36 [0.18–0.42] | 0.96 [0.73–1.00] | none |
| gemini-4-live | 12/12 | 0.97 [0.83–1.05] | 0.59 [0.58–0.62] | 0.34 [0.23–0.45] | 0.96 [0.81–1.03] | none |
| gemini-3.8-live | 12/12 | 0.85 [0.76–0.99] | 0.62 [0.61–0.63] | 0.19 [0.13–0.35] | 0.83 [0.74–0.97] | none; made a second tool call in all 12 tries (the one I looked at repeated the first click) |
| gemini-3.1-flash-live-preview | 12/12 | 0.86 [0.78–1.03] | 0.75 [0.72–0.76] | 0.09 [0.05–0.25] | 0.84 [0.75–1.01] | none |

Reading it: at n=12 the median moves about ±0.07 s between identical arms (round 17), so `gemini-3.8-live` and `gemini-3.1-flash-live-preview` are at most about 0.1 s ahead of `gemini-live-1`, which is the edge of that noise, and `gemini-4-live` is the same as `gemini-live-1`. The fastest single tool call of any arm was 0.67 s (`gemini-live-1` and `gemini-4-live`), then 0.69 (3.8) and 0.73 (3.1 flash). The flash preview's service ends the turn later (0.75 s) and then acts almost at once, so its total is the same as the others. Nobody comes near the goal of 0.50 s.

## Job C: the floor on gemini-live-1

`bare=1`: system instruction "You control a PC. Call the tool to do what the user says." and one tool, the product's `act` declaration (the product has no separate click tool; clicks are `act` lines), no screen frame, no screen text, no notes to the model. Input transcription is still on, as in the product. The client ends the turn itself (`manual=0`, activityStart before the clip, `activityEnd` 0.05 s after the clip's last audio). Time is from the moment `activityEnd` is sent to the first `toolCall` message from the server (`aend_to_toolcall_s`). Tasks 1 and 8, alternated run by run, 6 tries per arm per task, 12 per arm. Source: `runs/jobC-task1.jsonl`, `runs/jobC-task8.jsonl` (the extra arm's control runs are in separate files and are not counted here).

| Arm | Tries with a tool call | `activityEnd` to tool call, median [quarter marks] | Fastest and slowest | Under 0.45 s | Judge |
|---|---:|---|---|---:|---|
| `bare=1,manual=0` | 12 of 12 | 0.46 [0.43–0.48] | 0.43 and 0.51 | 4 of 12 | 7/12 right (task 1: 6/6; task 8: 1/6) |
| `manual=0` (full shipped setup, oracle end) | 12 of 12 | 0.74 [0.55–0.91] | 0.53 and 0.97 | 0 of 12 | 12/12 right |

By task: bare 0.44 [0.43–0.47] on task 1 and 0.47 [0.45–0.49] on task 8; full setup 0.64 [0.53–0.80] on task 1 and 0.90 [0.58–0.95] on task 8. The judge fails the bare arm on task 8 because with no screen the model presses `Alt+F` (five of six tries) instead of clicking the File menu item; the time is unaffected. The bare tool call came a median 0.46 s after `activityEnd`, which is about 0.51 s after the end of the clip.

**The setup is on the critical path.** With nothing of ours in the context the same service answers 0.28 s sooner at the median (0.46 against 0.74 s) and with a much tighter spread. Round 17's 0.70 s oracle figure was therefore not the service's own floor. About 0.3 s of it is the instruction, the tool list and the screen content, or the fact that a frame and screen text arrive in the same session. This job cannot say which of those three; I did not split them.

### Extra arm: reply length (budget allowed one try each)

- `text=1` (`responseModalities` set to `["TEXT"]`): the service closed the socket with code 1007, "The requested combination of response modalities (TEXT) is not supported by the model. models/gemini-live-1 accepts the fol…" (the library cut the rest). So audio answers cannot be switched off on this model. `runs/probe-text-modality-refused.jsonl`.
- `maxtok=32` (`maxOutputTokens` 32, the only reply-length field I tried): accepted without an error, but **no tool call came in any of the 5 tries** (1 probe, plus 2 each on tasks 1 and 8 alternated with plain `bare=1,manual=0`; the plain bare control arm gave a tool call in 4 of 4). So a short output cap stops the tool call instead of speeding it. I did not try other values. `runs/probe-maxtok32.jsonl`, `runs/jobC-extra-maxtok-task*.jsonl`.

## Verdict

No model got the first tool call under 0.45 s after the end of speech at the shipped setup: the fastest single try in job B was 0.67 s, and medians were 0.83 to 0.96 s. Measured the way round 17 did from the service's own turn end, every model, `gemini-live-1` included, is already under 0.45 s at the median (0.09 to 0.36 s), but that is only because the service ends the turn late; it is the end-of-speech figure that counts for the goal. The one setup that got near is the bare one with the client ending the turn: the tool call came a median 0.46 s after `activityEnd` and under 0.45 s in 4 of 12 tries, all on task 1, none on task 8. That is a service floor of about 0.5 s after the end of the clip with an empty context, not a setup the product can use, because the model then has no screen to act on (task 8 fails). Everything above that floor, about 0.3 s, is context we send. A faster model is not the lever; slimming the context (system instruction, tool text, screen text and frames) is, and this round did not find out which part costs most. The turn end itself still needs the client to end the turn, which round 17 showed costs accuracy on long sentences.

## Not checked

- Which of the instruction, the tools, the screen text or the frames makes up the 0.3 s (one at a time).
- Tasks other than 1 and 8 for job C, and any accuracy cost of slimming; the bare arm is not a product.
- `gemini-3.8-live-extended-thinking`, the 2.5 native-audio models and any non-tool model.
- The other models with `manual=0` or `bare=1`, and larger n: arms of 12 tries move about ±0.07 s by chance, and job C's arms have 6 tries per task.
- `maxOutputTokens` values other than 32; any other reply-length field.
- Why `gemini-3.8-live` makes a second call, and whether `gemini-live-1` is absent from the list because it is an alias.
