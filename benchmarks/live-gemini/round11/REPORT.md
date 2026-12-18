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
