# Round ten

gemini-live-1, 2026-12-18, no quota error. New runs are on 4bb221d (origin/main) with the scorecard driver; raw runs in `runs/`.

## 1. The missing runs

`runs/` is in the repository's .gitignore, so no `runs/` folder I pushed since round six had reached the branch, although my reports said they had. All of them are in now (b0a90f3, added with `git add -f`): round6, round7 (including v8 and v9), round8, round9 and `scorecard/runs/bb0619b.jsonl`. The driver writes there, so a re-run on another checkout needs `git add -f` too, or an exception for `benchmarks/**/runs/` in .gitignore.

## 2. Task 6, open the link on Firefox, address value shown against hidden (4bb221d)

**Verdict: make 0 the default.** Interleaved run by run, two processes starting on opposite settings, n=20 each.

| Setting | Right | End of speech to first act |
|---|---|---|
| value shown (default) | 15/20 | 1.03 s |
| FREEFALL_LIST_ADDRESS_VALUE=0 (value and the repeating text line gone) | 20/20 | 1.01 s |

The 5 misses with the value shown all opened, typed or submitted the page's own address. With it hidden there was no miss.

Regression with the value hidden, scorecard tasks 1 to 6, n=5 each: 30/30. First act 0.90, 0.89, 0.93, 1.01, 1.02, 1.01 s. So Firefox with the value hidden is 25/25 over both sets.

## 3. Task 21, "scroll down" at 1.96 s (from the saved runs on bb0619b, no new runs)

The model is not slow and the scroll line is not slow. The median is the middle of two groups:

- 5 runs: one tool call at 0.89 to 0.99 s, the scroll reached the app 0.02 s later (0.92 to 1.01 s). Lines: `scroll @"Home screen" 0 600`, `scroll @"Account" 0 600`, `scroll "Home screen" 0 600`, `scroll down`.
- 5 runs: the first tool call came just as fast (0.89 to 0.91 s) but was aimed at the caption: `scroll @"Settings (scroll for more)" 0 600` (also without the @, and with 500). The agent answered "could not find 'Settings (scroll for more)' on screen". The model's second call came 2.0 to 2.3 s after the first (`press pagedown` three times, `scroll #1 0 600` twice) and reached the app at 2.91 to 3.18 s.

That caption is text I draw on the simulated screen and it is not an element, so the model can see it in the picture but the resolver cannot find it. On a real app the pane usually is an element, so this half may be my simulation. What is real either way: a failed target costs about 2 s before the retry, and "scroll down" with no target is always enough (`scroll down` was sent in only 1 of 10 runs; it works and takes 0.02 s).

## 4. Task 15 changed

Now: "Click Export as PDF." then "No, the other one." Right = Export as PDF clicked in the first turn and nothing else, then exactly one click, on Export as CSV. n=10 on 4bb221d: **8/10**, first act after the second request 0.93 s. In both misses the model said "Sure, on it..." in the first turn and sent no tool call, then clicked Export as CSV after "the other one".

The old variant (the request that fits both buttons) is task 115 in the driver, shown under the table and not in the total (5/10 on bb0619b). SCORECARD.md is re-rendered: **total 272/300**, with a note that task 15 was run on 4bb221d and the rest on bb0619b.

## 5. Task 19, "save this"

What the model had in front of it in the 6 misses (and in the 4 passes; the screen is the same in every run): a list of 15 lines, in this order: tabs "File", "Home", "Insert", "Layout", "View"; buttons "Bold", "Italic", "Underline", "Margins", "Orientation", "Columns", "+", "-"; field "Document"; text "Zoom 100%". No Save button and no menu item named Save. Nothing in the list says which control has the focus; the document is not marked as focused. `#1` is the File tab, the first line.

In all 6 misses the model sent `click #1` (File) at about 0.85 s and then `press ctrl+s` 0.6 to 1.2 s later, as a second tool call. So it reaches for the File menu as the place Save lives, then uses the shortcut anyway.

The added sentence (patched in memory for the run only, not in the repo): "A shortcut goes to the window in front: for save, undo, copy, paste or select all, press the keys and click nothing first." Interleaved run by run, n=10 each, on 4bb221d:

| Prompt | Right (only ctrl+s, no click) |
|---|---|
| as shipped | 6/10 |
| with the sentence | 8/10 |

- Misses with the sentence: one clicked File then pressed ctrl+s; one clicked File and never pressed the keys.
- Misses as shipped: three clicked File then ctrl+s; one clicked File only.
- With the sentence, task 16 (select all, make it bold) 5/5 and task 20 (type, undo that) 5/5.
- 8/10 against 6/10 is a small gain at this n, in the right direction and with no harm seen. A run that clicks File and never saves (1 in each arm) is the worse failure and the sentence did not remove it.

## Files

`runs/`: ff6-a, ff6-b (task 6 interleaved), reg0-1 to reg0-6 (browser tasks, value hidden), t15 (new task 15), s19-a, s19-b (task 19 interleaved), s16, s20. Each line has `variant`. The driver's `SCORECARD_ALT` option (address:0|1, keys:0|1, with `:all`) is how the interleaving was done; it is never set for the scorecard itself.
