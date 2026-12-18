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
