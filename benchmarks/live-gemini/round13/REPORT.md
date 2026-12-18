# Round thirteen

30df655 (origin/claude/peaceful-goodall-4e4qc0, version 0.5.7), gemini-live-1, 2026-12-18.

## Job 1. The release scorecard

**295/300**, all 30 tasks, n=10, default switches, no quota error. Table: `scorecard/SCORECARD-30df655.md` (`SCORECARD.md` is a copy). Runs: `scorecard/runs/30df655.jsonl`. Earlier: 285/300 on 5b615d0, 272/300 on bb0619b.

27 tasks are at 10/10. End of speech to first act is 0.72 to 1.03 s on every task except dictation (task 24, 1.31 s) and task 29 (3.04 s, because the act waits for the dialog, which appears at 3 s).

Moved by 2 or more against 5b615d0:
- Task 29, "Click OK when the dialog shows up": 0/10 to 10/10 (the wait line is on by default). The click lands 0.03 s after the dialog is in the list.
- Task 10, Explorer: 8/10 to 10/10.
- Task 17, the five-step form: 10/10 to 8/10 (see below).

The 5 misses:
- Task 17, 2 runs, the same in both: one act with six lines (name, email, the newsletter box, then `click #4` to open the Country box) and then nothing. No second act to choose France or press Save, and no speech. The act returned ok for all six lines. The model stopped after opening the box, as if waiting for the list of countries, and the turn ended. In the 8 right runs it either put everything in one act or sent a second act after the box opened.
- Task 15, 2 runs: Export as PDF was clicked in the first turn. After "No, the other one" the model said "Sure, switching to the CSV export instead." / "Right, switching to the CSV export instead." and sent no tool call. This is the case the note is meant for.
- Task 19, "Save this", 1 run: it clicked the File tab, then pressed ctrl+s.

Not in the total, task 115 (the request that fits two buttons): 2/10; in 8 it asked which format, which is a fair answer.

Task 21, "Scroll down": 10/10 at 0.93 s. Task 28: Export as PDF was never clicked first. Task 30: the click came 0.93 s after the end of speech, 2.84 s after the word "button".

## Job 2. The rewritten note (FREEFALL_LIVE_NUDGE=1)

**It now does what it was meant to: no note after an act, nothing done twice. Safe to turn on; the gain is small.**

Off against on, alternating run by run in two processes that start on opposite settings. No quota error.

| Task | Note off | Note on | Runs with a note | Notes sent | Notes after a tool call for the same request |
|---|---|---|---|---|---|
| 13 "do that again two more times" | 20/20 | 20/20 | 0 | 0 | 0 |
| 15 "Click Export as PDF", "No, the other one" | 18/20 | 18/20 | 5 | 5 | 0 |
| 20 type, then "Undo that" | 20/20 | 20/20 | 0 | 0 | 0 |
| 24 dictation | 20/20 | 20/20 | 1 | 1 | 0 |
| 9 zoom level (no act is right), n=10 | 10/10 | 10/10 | 0 | 0 | 0 |
| 18 "stop" (no act is right), n=10 | 10/10 | 10/10 | 0 | 0 | 0 |

In round twelve the same cells had 102 notes, 100 of them after an act. Now 6 notes, none after an act.

What the model did after each of the 6 notes:
- Task 15, after "No, the other one" answered with words and no click, 4 runs ("Got it, switching to the CSV export.", "Got it, clicking the CSV export instead.", "Got it, switching to CSV instead.", "Got it, switching to export as CSV."). The note went out 3.5 to 3.8 s after the request. In 2 of the 4 the model then clicked Export as CSV (0.3 to 0.4 s after the note) and the run was right. In the other 2 it still sent no tool call, and those are the 2 misses with the note on.
- Task 15, first turn, 1 run: the note went out after "Sure, let's grab that PDF..." and the model's click on Export as PDF came 0.4 s later, followed by the same click twice more, both skipped by the repeat guard. PDF was clicked once. This is the nearest thing to your worry (an act arriving just after the note): I cannot tell whether that first click was already on its way. Nothing was done twice.
- Task 24, 1 run: "Sure, putting that in for you..." with no tool call; after the note the model clicked the field and typed the sentence. Right. (Its first act aimed at #12, which is not in the list, and failed; the second was correct. The text was typed once.)

So the note was needed 5 times in 100 runs and repaired 3 of them. With the note off, the same failure appears as the 2 task 15 misses in that arm. 18/20 in both arms: the note saved 2 runs and 2 others failed anyway.

Anything done twice: no. No text typed twice, no press count wrong, no extra click.

Task 24, runs that pressed Send after the dictation: 2 of 20 with the note off, 0 of 20 with it on. (Round twelve: 2 and 7.)

### The whole scorecard with the note on, n=5

**150/150.** Table: `scorecard/SCORECARD-30df655-nudge.md`, runs: `scorecard/runs/30df655-nudge.jsonl`. No note was sent in any of the 150 runs: the model never ended a turn on an agreement with no tool call, so the switch had nothing to do and changed nothing. Every task 5/5, including 15, 17 and 19, which each lost runs in the n=10 default pass; at n=5 that is luck, not the note.

## Job 3. Task 10 again, n=20 (default switches)

**17/20.** End of speech to first act 0.89 s. "Click then double" on the same row did not happen in 20 runs.

What the model sent:
- 15 runs: one double click and nothing else (`double #36` 7, `double #"beta-notes"` 5, `double @"beta-notes"` 3). Right.
- 1 run: `click #36`, `press enter` in one act. Right.
- 1 run: `double #"beta-notes"`, then `double #36` 0.4 s later, which the guard skipped. Right, opened once.
- 2 runs: `click #36` alone. The row was selected and never opened, while the model said "Sure, opening that file now." / "Opening beta notes now." Misses.
- 1 run: `double #"beta-notes"`, `double #36` 0.4 s later (skipped), then `click #36`, `press enter` 1.5 s after that, which ran. The file was opened twice. A miss, and the guard cannot see it as a repeat because a click plus Enter is a different act from a double click on the same row.

So the remaining faults in this task are a single click taken for an open (2 of 20) and a second open by another route (1 of 20).

Runs: `runs/n<task>-a.jsonl` and `-b.jsonl` (the note, interleaved; `variant` and `nudged` on each line), `runs/t10-a.jsonl`, `t10-b.jsonl`.
