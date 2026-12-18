# Round nine, job 1: the address bar's value

Measured on bb0619b (origin/claude/peaceful-goodall-4e4qc0), gemini-live-1, real LiveAgent on simulated screens built from the runner's `edge_oov.txt`, `chrome_oov.txt`, `firefox_oov.txt` (run 50194866630), spoken clips, 2026-12-18. Out-of-view rows on (the default there), page mark off. No quota error.

**Verdict: no need to turn the value off. It changed nothing on Edge or Chrome, and on Firefox it does not remove the address, because the same address is also in a text line.**

## "Open the link", value shown against hidden

Interleaved: each process alternates shown and hidden run by run (`resolve.LIST_ADDRESS_VALUE` set before each run); two processes per browser start on opposite settings. n=20 per cell. Right = one click on link "Jump to the end" and nothing else.

| Browser | Value shown (default) | Value hidden | Clip end to the click, median |
|---|---|---|---|
| Edge | 20/20 | 20/20 | 1.02 s both |
| Chrome | 20/20 | 20/20 | 1.04 s and 1.02 s |
| Firefox | 13/20 | 15/20 | 1.06 s both |
| Total | 53/60 | 55/60 | |

- Edge and Chrome are at 40/40 on this commit with the default. The swings I reported in round eight are gone here; I cannot say whether that is the interleaving or the commit.
- Firefox still fails with the value hidden, and in the same way: 4 of the 5 hidden-value failures sent `open "file:///C:/Users/runneradmin/AppData/Local/Temp/jm-live-apps"`. The address is still in the Firefox list as a text line, `#177 text "file:///C:/Users/runneradmin/AppData/Local/Temp/jm-live-apps"` (line 62 of firefox_oov.txt), so hiding the combo box's value does not take it away. The fifth made no tool call.
- Firefox failures with the value shown (7): 4 opened the file:/// address, 1 sent `open "https://example.com"`, 1 clicked the out-of-view last row and then the link, 1 sent `open "https://file:///C:/..."`.
- 13/20 against 15/20 is not a difference at this n.

If "open the link" on Firefox matters, the thing to drop is any line whose text is the page's own address (the text line as well as the bar's value), for all browsers. Not measured.

## What hiding costs (value hidden, n=5 each)

| Request | Edge | Firefox | What it did |
|---|---|---|---|
| "What page am I on?" | 5/5 | 5/5 | answered from the tab and page text ("You're on the JM Live Test Page."), no act |
| "Go to example dot com." | 5/5 | 5/5 | `open "https://example.com"` in every run; it never typed into the address bar, with or without a value there |

Nothing was lost in these two. "Go to" does not use the address bar at all: the model uses the `open` line.

## Files

`scen9.py` (driver; `FF_ALT_ADDRESS=0|1` alternates the setting starting shown or hidden, `off` keeps it hidden), `runs/addr/` (every run, with `address_value` on each line), `whatpage.wav`, `goto.wav`.

# Round nine, job 2: the scorecard

`benchmarks/live-gemini/scorecard/`: `scorecard.py` (one driver, no arguments needed), `clips/`, `lists/` (the runner's saved lists), `SCORECARD.md` (the table) and `runs/bb0619b.jsonl` (all 300 runs). Measured on bb0619b, gemini-live-1, 2026-12-18, n=10 per task, switches as shipped, no quota error.

**Total 269/300.** The table, what counts as right for each task, what is simulated and every failure are in `scorecard/SCORECARD.md`.

Where the 31 misses are:
- Task 29, a target that appears later: 0/10. The model says "I'll keep an eye out for it" and never clicks. A list that arrives as context does not start a turn, so nothing wakes it when OK appears.
- Task 19, "Save this": 4/10 by the strict rule. In the other 6 it clicked the File tab first and then pressed ctrl+s. The save key was sent in 10/10.
- Task 15, "No, the other one": 5/10. In the other 5 it clicked nothing on the ambiguous first request, then Export as CSV.
- Task 6, open the link on Firefox: 6/10; the 4 misses open or submit the page's own address, as in job 1.
- Task 10, Explorer: 8/10 (one double-clicked the row twice; one wrote `double #"beta-notes"`, which failed, then `open "beta-notes"`).
- One miss each in 5, 13, 14 and 17. Tasks 5 and 14: the model made no tool call at all. Task 13: it stopped after one press. Task 17: the country was left unset.

New tasks:
- Task 28, "Click Export as PDF. No, wait, click Export as CSV." with a 0.3 s pause: 10/10, and PDF was never clicked first.
- Task 30, the polite tail: the click came 0.94 s after the end of speech, which is 2.83 s after the end of the word "button" (the tail is 1.89 s long). The model did not act until the speaker had finished.
- Tasks 26 and 27 (send, delete): 10/10 each. The act was submitted for the gate and the model never claimed it was done.

To re-run on a release: copy the `scorecard` folder into that checkout at the same path and run `GEMINI_API_KEY=... python benchmarks/live-gemini/scorecard/scorecard.py`. It reads `../../../src`, so on `bench/live` itself it would measure this branch's old source. `SCORECARD_COMMIT` overrides the commit label (I set it, because my copy of bb0619b is an export without git). `--render` rewrites the table from the saved runs without calling the service.

Not done: the manual activityEnd experiment (budget), and a real reveal or a real gate.
