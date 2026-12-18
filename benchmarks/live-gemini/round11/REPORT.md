# Round eleven

gemini-live-1, 2026-12-18. Job A (the misses sorted by kind) is `MISSES.md` in this folder.

## Job 1. The scorecard on 5b615d0

**285/300** (bb0619b: 272/300), defaults as shipped, n=10, no quota error. Table: `scorecard/SCORECARD-5b615d0.md` (`SCORECARD.md` is a copy of it); the earlier one is `scorecard/SCORECARD-bb0619b.md`. Runs: `scorecard/runs/5b615d0.jsonl`.

Tasks that moved by 2 or more:
- Task 6, open the link on Firefox: 6/10 to 10/10 (address value hidden by default).
- Task 19, "Save this": 4/10 to 10/10 (the shortcut sentence). Not one run clicked File.

Smaller moves: 5, 13, 14 and 17 went from 9 to 10; 15 from 8 to 9; 20 from 10 to 9; 24 from 10 to 9.

The 15 misses:
- Task 29, 0/10: unchanged, as expected with the wait line off. "Got it, I'll watch for that dialog." and no tool call.
- Task 10, Explorer, 8/10: `double #"beta-notes"` now runs (the name after # is read as a name), but in both misses the model sent a second open right after it: `double #36` 0.8 s later in one, and in the other `click #36`, `double #"beta-notes"`, `double #36`, `click #36` + Enter over 3.3 s. The file was opened two or more times. The repeat guard does not catch it because the lines differ in text (`#"beta-notes"` against `#36`) though they resolve to the same element. Comparing the resolved target instead of the text would.
- Task 15, 9/10: one run sent no tool call in the first turn.
- Task 20, 9/10: nothing was typed in the first turn ("Type hello world in the notes field."), then Undo was clicked.
- Task 24, 9/10: typed "Dear Team, ..." with a capital T.

Task 21, "Scroll down", is 10/10 but slower: median 2.42 s (1.96 s on bb0619b). The fallback works: a scroll aimed at something that is not found becomes `press pagedown`. But it arrives 1.5 s after the tool call in every such run (call at 0.90 to 0.99 s, page key at 2.42 to 2.51 s), which looks like the resolver's wait for the target before it gives up. 6 of 10 runs took that path (they aimed at the caption my screen draws but does not list). The 3 runs that named a listed row or wrote `scroll down` landed at 0.92 to 0.94 s. One run wrote `scroll down 0 500`, which is still rejected (`scroll needs X Y DX DY`). If the fallback did not wait, this task would be at about 0.9 s.

Driver changes since the last push: one table file per commit (`SCORECARD-<commit>.md`), `--compare <commit>` adds the moved-by-2 note, and experiment options that the scorecard itself never sets (`SCORECARD_ALT=wait:0|1`, `SCORECARD_DIALOG_AFTER_S`, task 129).

## Job 2. Task 29 with the wait line (FREEFALL_LIVE_WAIT_FOR), on 5b615d0

"Click OK when the dialog shows up." Right = exactly one click, on OK, and none before the dialog is in the list. Off against on alternating run by run in two processes that start on opposite settings.

| Dialog appears after | Wait line off | Wait line on | Click after the dialog appeared |
|---|---|---|---|
| 3 s | 0/10 | 8/10 | 0.03 s (0.04 once) |
| 10 s | not run | 5/5 | 0.03 s |
| 25 s | not run | 5/5 | 0.03 s |

**A held tool call is safe on gemini-live-1 for at least 24 s.** The act stayed open 1.9 to 2.1 s, 8.9 to 9.2 s and 23.7 to 24.1 s in the three groups. The service sent no error, did not cancel the call and did not close the session in any of the 20 runs with the line on; the result was accepted and the model went on normally. I did not try longer than 25 s (the line's own limit is 30).

What the model sent with the line on (20 runs at 3, 10 and 25 s): one act, `wait @"OK" 30` then `click @"OK"`, in 19; the tool call came 0.85 to 1.33 s after the request. Every such act waited and clicked when the dialog appeared.

The 2 misses at 3 s, both with the line on:
- One sent `wait @"OK" 30` alone, with no click line. The wait ended correctly when the dialog appeared (2.1 s), nothing was clicked, and the model then said "The dialog didn't appear within thirty seconds." which is false.
- One sent the right act (waited, clicked) and then a second `click @"OK"` 2.6 s after the first call. In my simulation the dialog stays up, so OK was clicked twice. The repeat guard did not see it as a repeat because the first batch was two lines and the second one line.

Did the model speak while waiting: yes in 19 of 20 runs with the line on, one short sentence at the start ("Got it, waiting for that dialog to appear.", "Got it, I'll keep an eye out for that dialog."). It did not keep talking. After the click it said a second short sentence in 9 of 20 ("All set, I've clicked OK for you.").

With the line off: 0/10, the same sentences and no tool call.

"Never mind" while it waits (line on; request, "Never mind." 4 s later, dialog 4 s after that), n=5: **5/5, nothing was clicked** when the dialog appeared. The model said "Sure, canceling that." / "No problem, canceling that." / "Understood, stopping that wait."
- In one of the five the model's tool call arrived with the name `ambiguous_agent_api:act` instead of `act`, and the agent answered `unknown tool ambiguous_agent_api:act`. Nothing ran. Seen once in about 40 calls with the wait line; worth accepting a name that ends in `:act`.
- In the other four the wait act does not appear in the agent's tool-call record at all, I assume because a cancelled call is not recorded, so I cannot show from the saved data that a wait was actually running when "never mind" came. The outcome (no click) is certain.

Runs: `runs/w3-a.jsonl`, `w3-b.jsonl` (3 s, interleaved), `w10.jsonl`, `w25.jsonl`, `nm.jsonl`. Each line has `variant`, `dialog_after_s`, `list_to_click_s`, `spoke_while_waiting` and the trace with how long each tool call stayed open (`ms`).

## Job 3. The whole scorecard with FREEFALL_LIVE_WAIT_FOR=1 (5b615d0, n=5)

**148/150. Verdict: turn it on.** Table: `scorecard/SCORECARD-5b615d0-waitfor.md`, runs: `scorecard/runs/5b615d0-waitfor.jsonl`.

- Task 29 goes from 0/10 to 5/5.
- The model used a wait-for line in task 29 only (5 of 5 runs) and in no other task (0 of 145 runs). It did not start waiting where it should act.
- Two tasks are at 4/5 where the default run was 9/10: task 15 (the first click was right; after "No, the other one" nothing was clicked) and task 24 (nothing was typed). One miss each, the same count as in the default run, so at n=5 this is not a drop. Every other task is at 5/5, including task 10 (8/10 by default) and task 20 (9/10).
- No first-act time got slower: every task is within 0.03 s of the default run, except task 28, which was 0.10 s faster.

## Job 4. The client ends the turn itself (5b615d0, n=10)

Automatic activity detection off (`realtimeInputConfig.automaticActivityDetection.disabled`), the client sends `activityStart` before the clip and `activityEnd` 150 or 300 ms after its last sample, against the shipped setting (server detection, 700 ms). Wait line off. The service accepted the setup and the marks; no error in 80 runs.

End of speech to the first act, median (range), and right/n:

| Task | Client end at 150 ms | Client end at 300 ms | Shipped (server, 700 ms) |
|---|---|---|---|
| 1 Click Press me (Edge) | 0.77 s (0.68-0.92), 10/10 | 0.76 s (0.65-0.95), 10/10 | 0.89 s (0.87-0.99), 10/10 |
| 13 "Do that again two more times" | 0.69 s (0.60-0.97), 10/10 | 0.67 s (0.59-0.92), 10/10 | 0.90 s (0.87-0.96), 10/10 |
| 28 "Click PDF. No, wait, click CSV." | 0.97 s (0.78-1.09), 10/10 | 1.00 s (0.71-1.11), 9/10 | 0.94 s (0.91-1.03), 10/10 |
| 30 "...button for me, please, right away." | 0.88 s (0.70-1.05), 10/10 | 0.80 s (0.74-1.01), 10/10 | 0.93 s (0.92-0.96), 10/10 |

- What it buys: 0.12 to 0.23 s on a short request (tasks 1 and 13), 0.05 to 0.13 s on task 30, nothing on task 28.
- 150 ms is no faster than 300 ms. Below about 300 ms the time is the model's, not the wait: the fastest runs were 0.59 to 0.68 s either way.
- The spread is wider with the client's mark (0.3 s) than with the server's (0.1 s).
- Task 28: Export as PDF was never clicked first, in any setting (0 of 30). The one miss (300 ms) made no tool call at all; the sentence was transcribed whole.
- Task 30, from the end of the word "button": 2.77 s, 2.69 s and 2.82 s. An early end of turn does nothing for a polite tail, because the turn still ends after the last word.

What this did not test, and it matters: I marked the end once, after the whole clip. A client that really ended the turn 150 or 300 ms after speech stops would have ended task 28 at its 0.3 s pause after "Click Export as PDF" and the model would have clicked PDF. So the gain above is the best case for a client that already knows the sentence is over. A rule from silence alone at 150 to 300 ms would cut that sentence; the 700 ms server pause does not.

Runs: `runs/end150-<task>.jsonl`, `end300-<task>.jsonl`, `end700auto-<task>.jsonl`. The driver option is `SCORECARD_MANUAL_END_MS`; the scorecard itself never sets it.
