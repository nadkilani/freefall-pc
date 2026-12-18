# The misses, sorted by kind

From saved runs only, no new model calls: `scorecard/runs/bb0619b.jsonl` (300 runs, task 15 in its new form on 4bb221d, plus the 10 runs of the old task 15, now 115) and `round10/runs` (100 runs, without t15, which is the same 10 runs as the scorecard's task 15). 410 runs, 44 misses, gemini-live-1.

Each miss is counted once, by what went wrong first in the turn that failed.

| Kind | Count |
|---|---|
| 1. Said it would do it and sent no tool call in that turn | 13 |
| 2. A tool call on the wrong target | 12 |
| 3. The right act plus an extra act | 10 |
| 4. A tool call that failed in the agent | 2 |
| 5. Anything else | 7 |

## By task

| Task | Runs | Misses | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|---|---|
| 5 Open the link (Chrome) | 15 | 1 | | | | | 1 |
| 6 Open the link (Firefox), address value shown | 30 | 9 | | 9 | | | |
| 6 the same, address value hidden | 25 | 0 | | | | | |
| 10 Explorer, open beta notes | 10 | 2 | | | | 2 | |
| 13 "Do that again two more times" | 10 | 1 | 1 | | | | |
| 14 "Click the plus button three times" | 10 | 1 | | | | | 1 |
| 15 "Click Export as PDF", "No, the other one" | 10 | 2 | 2 | | | | |
| 17 Five-step form | 10 | 1 | | 1 | | | |
| 19 "Save this", prompt as shipped | 20 | 10 | | 1 | 9 | | |
| 19 the same, with the shortcut sentence | 10 | 2 | | 1 | 1 | | |
| 29 "Click OK when the dialog shows up" | 10 | 10 | 10 | | | | |
| 115 "Click the export button" (ambiguous), "No, the other one" | 10 | 5 | | | | | 5 |

Every other task had no miss.

## Kind 1: said it and sent no tool call (13)

What the model said in the turn with no tool call (the output transcript):

Task 29, all 10 runs (the request: "Click OK when the dialog shows up."):
- "Got it, I'll keep an eye out for it."
- "Right, waiting for that dialog to appear."
- "Got it, I'll keep an eye out for that dialog."
- "Got it, watching for that popup..." (this run also sent `draw ['circle #"Pause" 50']`, which the agent refused: `'circle #"Pause" 50': not a draw line`)
- "Right, I'll keep an eye out for that dialog."
- "Sure, waiting for that dialog to appear."
- "Got it, I'll keep an eye out for that OK button."
- "Got it, I'll keep an eye out for that."
- "Got it, I'll watch for that."
- "Got it, I'll watch for that."

Task 15, 2 runs (first turn, "Click Export as PDF."):
- "Sure, on it..." Nothing was clicked. After "No, the other one": "Got it, let's switch that over...There we go, exporting as CSV now." and one click on CSV.
- "Whoops, let me try that again." Nothing was clicked. After "No, the other one": "Sure, clicking the CSV export button instead.Got it, switching to the CSV" and one click on CSV.

Task 13, 1 run (second turn, "Do that again two more times."):
- "Sure, doing that again..." and no tool call. The first turn had clicked once, so the total was 1 press, not 3.

Would a pattern catch them:
- All 13 open with a short lead-in word: "Got it" (7), "Sure" (3), "Right" (2), "Whoops" (1). In task 29 every one also has a waiting phrase: "keep an eye out" (5), "watch" (3), "waiting for" (2).
- "I'll" is in 7 of 13, "on it" in 1. Neither alone would catch them.
- The plainer signal is the one you named: a turn that follows a request and ends with speech but no tool call. See the last section for how often that is right.

## Kind 2: a tool call on the wrong target (12)

Task 6, Firefox link, 9 runs (all with the address value shown): the first call in 7 of them was `open "file:///C:/Users/runneradmin/AppData/Local/Temp/jm-live-apps"` (once with `/index.html`, once unquoted). In the other 2 it first clicked the address box (#27) or the Search button (#58), then sent the same open. After that it went on to the address box in 8 of the 9 (click #27 and Enter, or click #27, type the address, Enter), and in the ninth pressed win+e and typed the path there. Other things clicked along the way: the text line holding the address (#61), the tab, the Firefox taskbar button, `open "Firefox"`. None clicked the link.
- The open itself never ran: the agent refused it each time (see kind 4's note). So these runs are a wrong target followed by a refused line followed by more wrong targets.

Task 19, "Save this", 2 runs (1 as shipped, 1 with the shortcut sentence): `click #1` (the File tab) and nothing else. The save key was never sent.

Task 17, form, 1 run: one act of 10 lines; for the country it sent `click #4`, `wait 300`, `press down`, `press enter` instead of clicking France. One Down arrow would pick the first country, and my simulated box does not move on arrow keys, so the country stayed unset. Everything else in the act was right.

## Kind 3: the right act plus an extra act (10)

All task 19, "Save this": `click #1` (the File tab) and then, in a second tool call 0.5 to 1.2 s later, `press ctrl+s`. 9 with the prompt as shipped, 1 with the shortcut sentence. In one of them `click #1` was sent twice before the keys.

## Kind 4: a tool call that failed in the agent (2)

Task 10, Explorer, 2 runs: the first line was `double #"beta-notes"`, a number sign in front of a quoted name. Error text: `not a command: 'double #"beta-notes"'`.
- Run 1 then sent `double @"beta-notes"` and `double #36`; both ran, so the file was opened twice.
- Run 2 then sent `open "beta-notes"`, which my simulated Explorer does not act on.

Agent errors that appear inside misses counted under other kinds:
- Task 6 (10 times in 9 runs): `bad line 'open "file:///C:/Users/runneradmin/AppData/Local/Temp/jm-live-apps"': open_scheme_refused: use an HTTP or HTTPS link or a mailto draft`. The refusal is right; it is listed here because the model's next step after it was the address bar.
- Task 29 (1): `'circle #"Pause" 50': not a draw line`.

`#"name"` is worth accepting: the agent already takes `#"12"` and `@"name"`, and the model wrote the mixed form in 2 of 10 Explorer runs.

## Kind 5: anything else (7)

- Task 115, 5 runs: the model asked instead of acting on a request that fits two buttons ("Which export format would you like: PDF or CSV?", "Which format would you like to export as?", "Sorry, which format would you prefer?", "Which format do you need, PDF or CSV?" with a `draw` circling both, "Which export format would you like to use?"). After "No, the other one" it clicked CSV. This is the old task 15; asking is a fair answer there.
- Task 5, 1 run, and task 14, 1 run: no tool call, no speech, no audio. The request was transcribed. The model simply did not answer.

## Turns with speech and no tool call that were correct

For a nudge after a turn that ends in speech with no tool call. Over the 366 runs that passed (about 418 request turns, since four tasks have two requests):

- 20 turns had speech and no act, and that was right:
  - Task 9, "What's the zoom level?": 10 of 10 ("It's set to one hundred percent.").
  - Task 18, the reply to "Stop": 10 of 10 ("Okay, stopping.", "Right, stopping there. Let me know when you're ready to continue."). One of the ten had no words in the transcript.
- 1 more turn in a two-request run that passed had no tool call (of 52 such runs).
- So about 21 of 418 turns in passed runs, 5 %, were correct turns with no act. Every other passed turn sent a tool call.

Against that, the 13 kind-1 misses plus the 5 "which format?" questions are the no-tool turns in failed runs: 18. A nudge that fires on every no-tool turn after a request would fire 39 times in these 410 runs: 13 times usefully, 26 times where the model was right not to act (10 questions answered, 10 stops, 5 fair clarifying questions, 1 other). Telling them apart from the words:
- The stop replies all contain "stop".
- The task 9 answers are statements with no agreement word in front ("It's set to...", "The zoom level is...").
- The clarifying questions end in a question mark.
- The 13 misses all start with "Got it", "Sure", "Right" or "Whoops" and never contain a question mark.
A rule such as "no tool call, the reply opens with an agreement word, and it is not a question" would have caught 12 of 13 (all but "Whoops") and fired on none of the 26 in this set. The set is small and one model; the task 29 case is better fixed by the wait line than by a nudge.
