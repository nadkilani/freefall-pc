# Round twelve

de0c006 (origin/claude/peaceful-goodall-4e4qc0), gemini-live-1, 2026-12-18, FREEFALL_LIVE_WAIT_FOR=1 in every run, no quota error. Runs in `runs/`; each line has `variant` and, with the nudge on, `nudged` (time and the reply that set it off).

## Job 1. The nudge (FREEFALL_LIVE_NUDGE=1)

**Verdict: do not turn it on as it is. It fires after the model has already acted.** Of 102 notes sent, 100 came after a tool call for that same request had already run. Job 2 was therefore not run.

Nudge off against on, alternating run by run in two processes that start on opposite settings.

| Task | Nudge off | Nudge on | Runs (of 20) in which a note was sent | Notes sent | Notes sent after the act had already run |
|---|---|---|---|---|---|
| 13 "do that again two more times" | 20/20 | 20/20 | 19 | 33 | 33 |
| 15 "Click Export as PDF", "No, the other one" | 16/20 | 20/20 | 19 | 33 | 32 |
| 20 type, then "Undo that" | 20/20 | 18/20 | 15 | 23 | 22 |
| 24 dictation | 18/20 | 19/20 | 13 | 13 | 13 |
| 9 zoom level (no act is right), n=10 | 10/10 | 10/10 | 0 | 0 | |
| 18 "stop" (no act is right), n=10 | 10/10 | 10/10 | 0 | 0 | |

Why it fires: the service ends a turn after the tool call, and then the model speaks its short confirmation as a further turn ("Sure, clicking that now.", "Got it."). That turn has no tool call, opens with a word of agreement and has no question mark, so the rule matches. The check needs to be "no tool call since the user's last request", not "no tool call in the turn that just ended".

What the model did after a note:
- Most often it sent the same act again, sometimes many times: up to 9 more calls after one note in task 13 (25 act calls in one run). The repeat guard skipped them, so the count on screen stayed right: task 13 was exactly 3 presses in 20 of 20, and task 15 exactly one click per turn in 20 of 20.
- Something was done twice or done extra in these runs:
  - Task 20, 1 run: "hello world" was typed twice ("hello worldhello world"), so Undo left one copy. A fail caused by the note.
  - Task 24, 7 of 20 runs clicked the Send button after the dictation (`click #2`), against 2 of 20 with the nudge off. In 6 of the 7 the click came after the note. My rule for task 24 only checks the typed text, so these count as right in the table, but a note that makes the model press Send on a dictated message is the worst effect seen.
  - Task 20, 1 run: the first turn typed nothing ("Got it... uh... let's see..."), the note was sent, and the model still did not type. A fail the note did not repair.
- Where the note was needed, it helped once: task 15, one run where the first turn had no tool call; after the note the model clicked Export as PDF. Task 15's gain (16/20 to 20/20) is larger than that one run: with the nudge off, 3 of the 4 misses were "No, the other one" answered with no click, and with it on that did not happen. But those turns show a tool call before the note in my data, so I cannot credit the note for them.
- Tasks 9 and 18: no note in 20 runs. The exclusions for questions and for stopping hold.

A tool call arriving after the turn has ended, which was your worry: I did not see a first tool call arrive after a note. What I saw is the reverse order: the act, the end of turn, the spoken confirmation, then the note.

## Job 2

Not run: Job 1 shows extra and double acts.

## Job 3. Re-score on de0c006, nudge off, n=10

| Task | bb0619b | 5b615d0 | de0c006 | End of speech to first act |
|---|---|---|---|---|
| 10 Explorer, open beta notes | 8/10 | 8/10 | 9/10 | 0.90 s |
| 21 "Scroll down" | 10/10 | 10/10 | 10/10 | 0.94 s (was 2.42 s) |
| 29 "Click OK when the dialog shows up", 3 s | 0/10 | 0/10 (8/10 with the wait line) | 9/10 | click 0.02 to 0.04 s after the dialog appears |

- Task 10: the second open is skipped now. One run sent `double #36` twice 0.4 s apart and the second came back as a repeat; the file opened once. The one miss sent `click #36`, then 1.3 s later `double #36`: a select followed by an open, which opens the file once but is two acts, so it fails the strict rule. No run opened the file twice.
- Task 21: the page key now comes at once. First act 0.93 to 0.96 s in 9 runs and 1.39 s in the one that first wrote `scroll the page down` (still rejected: `scroll needs X Y DX DY`) and then a listed row. `scroll down 0 600` is accepted now. The five runs aimed at the unlisted caption took 0.92 to 0.94 s.
- Task 29: 9 runs sent `wait @"OK" 30` then `click @"OK"` and clicked when the dialog appeared. No run clicked twice. The one miss sent the wait with no click line again; this time the model made no false claim afterwards (it had said only "Got it, keeping an eye on that installer."), but nothing was clicked.
