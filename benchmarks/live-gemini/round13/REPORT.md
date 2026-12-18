# Round thirteen

30df655 (origin/claude/peaceful-goodall-4e4qc0, version 0.5.7), gemini-live-1, 2026-12-18.

## Job 1. The release scorecard

**295/300**, all 30 tasks, n=10, default switches, no quota error. Table: `scorecard/SCORECARD-30df655.md` (`SCORECARD.md` is a copy). Runs: `scorecard/runs/30df655.jsonl`. Earlier: 285/300 on 5b615d0, 272/300 on bb0619b.

27 tasks are at 10/10. End of speech to first act is 0.73 to 1.03 s on every task except dictation (task 24, 1.3 s).

Moved by 2 or more against 5b615d0:
- Task 29, "Click OK when the dialog shows up": 0/10 to 10/10 (the wait line is on by default). The click lands 0.03 s after the dialog is in the list.
- Task 10, Explorer: 8/10 to 10/10.
- Task 17, the five-step form: 10/10 to 8/10 (see below).

The 5 misses:
- Task 17, 2 runs, the same in both: one act with six lines (name, email, the newsletter box, then `click #4` to open the Country box) and then nothing. No second act to choose France or press Save, and no speech. The act returned ok for all six lines. The model stopped after opening the box, as if waiting for the list of countries, and the turn ended. In the 8 right runs it either put everything in one act or sent a second act after the box opened.
- Task 15, 2 runs: Export as PDF was clicked in the first turn. After "No, the other one" the model said "Sure, switching to the CSV export instead." / "Right, switching to the CSV export instead." and sent no tool call. This is the case the note is meant for.
- Task 19, "Save this", 1 run: it clicked the File tab, then pressed ctrl+s.

Not in the total, task 115 (the request that fits two buttons): 2/10; in 8 it asked which format, which is a fair answer.

Task 21, "Scroll down": 10/10 at 0.94 s. Task 28: Export as PDF was never clicked first. Task 30: the click came 0.93 s after the end of speech, 2.84 s after the word "button".
