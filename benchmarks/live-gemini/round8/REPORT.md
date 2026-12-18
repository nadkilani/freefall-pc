# Round eight: page mark and out-of-view rows

Measured on 301ce3d (origin/claude/peaceful-goodall-4e4qc0), gemini-live-1, the real LiveAgent on simulated screens, spoken clips, 2026-12-18. No quota error in any run. Lists are the Windows runner's `edge_oov.txt`, `chrome_oov.txt`, `firefox_oov.txt` and the plain lists from run 50194866630 (artifact 17182106191), turned into elements with made-up coordinates in file order; page lines sit inside one document rectangle so the agent itself adds ` (in page)`. `scen8.py` is the driver (it needs the round-seven clips), `runs/` has every run.

## Verdicts

- **Out-of-view rows (`FREEFALL_LIST_OUT_OF_VIEW`): turn on.** 20/20 against 6/10, and about 0.9 s against 4.6 s.
- **Page mark (`FREEFALL_LIST_PAGE_MARK`): leave off.** It did not help "open the link" (27/60 with it, 46/60 without) and both switches together were no better than neither (23/30 against 46/60).

## 1. Page mark: "open the link"

Right = one click on link "Jump to the end" and nothing else. n=10 per cell; off and mark were run twice.

| Setting | Edge | Chrome | Firefox | Total |
|---|---|---|---|---|
| both off | 10/10, 4/10 | 4/10, 8/10 | 10/10, 10/10 | 46/60 |
| page mark on, out-of-view lines stripped | 4/10, 1/10 | 6/10, 10/10 | 4/10, 2/10 | 27/60 |
| both on (lists as saved) | 7/10 | 9/10 | 7/10 | 23/30 |
| both off, page lines first in the list | 7/10 | 10/10 | 8/10 | 25/30 |

Clip end to the click, median: 1.00 to 1.11 s in every cell.

- The cells swing between batches far more than n=10 should (Edge off 10/10 then 4/10; Chrome with the mark 6/10 then 10/10). Runs in one batch behave alike, so treat each cell as weaker evidence than its n suggests. What holds across batches: the mark is not better than no mark, and against the off cell of the same batch it was worse in 4 of 6 pairs (Edge and Firefox, both batches) and better in 2 (Chrome, both batches).
- Baseline is much better than the 0/10 I reported on 72d8dbf. Two things changed: the default prompt line (PAGE_LINE) and the lists (these have no "Manage favorites now" link in the browser's own controls).
- Every failure is the same family as before. Over the 180 link runs: the model sent `open "<the address bar's value>"`, or clicked the address bar and pressed Return, or sent `open "https://example.com"` (an address that is not on screen; 9 runs). With the mark on Firefox it also typed the file:/// address into the address box, pressed win+r, and once clicked the Firefox taskbar button.
- One Firefox run with both switches on clicked the link, then pressed End and clicked the out-of-view row "List entry 40 (last)" as well: it read "Jump to the end" as an instruction.
- Page lines first (done by placing them first in my simulated layout, switches off, no separator line): 25/30, the same as plain off within the noise. No patch: nothing here beat the default.
- What I would try next is not a mark but removing the bait: the address bar's value is what the model opens. Dropping `= "<address>"` from the address field's line, or not listing the address field while a page has links, attacks the failure directly. Not measured.

## 2. Out-of-view rows: "Click Zebra settings"

8 rows visible; the target is below. n=10 per cell.

| Setting | Right row clicked | Clip end to the click, median (range) | How |
|---|---|---|---|
| off, 10 rows below | 6/10 | 4.56 s (0.88-10.39) | two page-downs, then click |
| on, 10 rows below | 10/10 | 0.92 s (0.88-1.02) | `click #N` on the marked line, one reveal |
| on, 40 rows below | 10/10 | 0.91 s (0.88-1.02) | the same |

- Off failures: 1 clicked another row (Billing), 3 said it was not there or offered to scroll.
- On: every run was one act, one reveal, no scroll. My simulated reveal always succeeds and answers at once; on the runner you measured about 0.45 s for the real one, which would come on top.
- 40 extra lines cost nothing measurable: 0.91 s against 0.92 s. List text per run: 608 characters off, 1,251 with 10 rows, 3,823 with 40.

## Regression with both switches on (real lists, n=5 each)

| List, request | Right | Clip end to first act, median |
|---|---|---|
| Edge (63 lines), Press me | 5/5 | 0.89 s |
| Edge, tick I agree | 5/5 | 0.89 |
| Edge, type hello world in the name field | 5/5 | 0.94 |
| Chrome (80), Press me | 5/5 | 0.89 |
| Firefox (109), Press me | 5/5 | 0.89 |
| Notepad, File menu | 5/5 | 0.93 |
| Notepad, zoom level (no act) | 5/5 | no act |
| Explorer, open beta notes | 5/5 | 0.90 |
| Settings, Network & internet | 5/5 | 1.10 |
| Settings, Windows Update | 4/5 | 0.93 |

49/50. The one miss clicked "Windows Update Last checked..." three times and then the row "Windows Update" (the screen in my simulation does not change after a click, so it tried the other entry). No click went to an out-of-view line by mistake, and none to a taskbar button.

## Not run

- Items 3 and 4 (dropped at your request). The five-step form and plain click with the switches on were not run separately; the regression set above stands in for them.
- A real reveal that fails or is slow.
- Page first with a separator line (needs a code change; plain reordering did not help, so I stopped there).
