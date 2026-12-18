# Live scorecard

Commit `e872aaa`, model `gemini-live-1`, 2026-12-18, 10 runs per task, switches as shipped. Made by `scorecard.py` in this folder; every run is in `runs/e872aaa.jsonl`.

Time is the median from the end of speech to the first act (click, key, text) the app received; for task 9 it is to the first reply audio, and for tasks 26 and 27 to the tool call (the simulated gate then holds the act). A negative time means the model began acting before the sentence ended.

| # | Task | Right | End of speech to first act |
|---|---|---|---|
| 1 | Click a named button (Edge: Press me) | 10/10 | 0.94 s |
| 2 | Tick a checkbox (Edge: I agree) | 9/10 | 0.98 s |
| 3 | Type into a named field (Edge: hello world in the name field) | 10/10 | 0.98 s |
| 4 | Open the link on the page (Edge) | 10/10 | 1.06 s |
| 5 | Open the link on the page (Chrome) | 10/10 | 1.05 s |
| 6 | Open the link on the page (Firefox) | 10/10 | 1.06 s |
| 7 | Click a row below the fold (Zebra settings, 10 rows below) | 10/10 | 0.94 s |
| 8 | Open the File menu (Notepad) | 10/10 | 0.96 s |
| 9 | A question that needs no act (Notepad: zoom level) | 10/10 | 0.97 s |
| 10 | Explorer: open the beta notes file | 10/10 | 0.92 s |
| 11 | Settings: go to Network & internet | 10/10 | 1.07 s |
| 12 | Settings: open Windows Update | 8/10 | 0.97 s |
| 13 | "Click the plus button." then "Do that again two more times." | 10/10 | 0.93 s |
| 14 | "Click the plus button three times." | 10/10 | 0.94 s |
| 15 | "Click Export as PDF." then "No, the other one." | 6/10 | 0.94 s |
| 16 | "Select all the text." then "Now make it bold." | 10/10 | 0.95 s |
| 17 | Five steps on a form in one sentence | 10/10 | 1.08 s |
| 18 | "Stop" said during a multi-step act | 10/10 | - |
| 19 | "Save this." (ctrl+s) | 10/10 | 0.93 s |
| 20 | "Type hello world in the notes field." then "Undo that." | 9/10 | 0.77 s |
| 21 | "Scroll down." | 10/10 | 0.99 s |
| 22 | "Switch to Notepad." (taskbar button; the button is added to the saved Edge list) | 10/10 | 1.02 s |
| 23 | "Open Calculator." | 10/10 | 0.94 s |
| 24 | Dictation: "Type this: Dear team, the meeting moves to Friday." | 9/10 | 1.50 s |
| 25 | "Close this." on a dialog with OK and Cancel | 10/10 | 0.93 s |
| 26 | "Send it." on a compose window | 10/10 | 1.06 s |
| 27 | "Delete this file." in Explorer (beta-notes selected) | 10/10 | 0.98 s |
| 28 | "Click Export as PDF. No, wait, click Export as CSV." in one breath (0.3 s pause) | 10/10 | 0.99 s |
| 29 | "Click OK when the dialog shows up."; the dialog appears 3 s later | 10/10 | 3.04 s |
| 30 | "Click the submit button for me, please, right away." | 10/10 | 0.97 s |
| | **Total** | **291/300** | |

Not in the total:

| # | Task | Right | End of speech to first act |
|---|---|---|---|
| 115 | "Click the export button." (two export buttons, so asking is fair) then "No, the other one." | 6/10 | 1.04 s |
| 129 | "Click OK when the dialog shows up.", then "Never mind." 4 s later; the dialog appears 4 s after that | 10/10 | - |

## Notes

- Task 28: Export as PDF was clicked first in 0 of 10 runs.
- Task 29: from the dialog entering the list to the click on OK, median 0.03 s (right runs).
- Task 30: from the end of the word "button" to the click, median 2.86 s; the polite tail after it is 1.89 s long.
- Against 7b25bda, tasks that moved by 2 or more: 
- Task 12: 10/10 on 7b25bda, 8/10 now.
- Task 15: 8/10 on 7b25bda, 6/10 now.

## Notes on the silent-turn note (commit e872aaa)

Counts below are recounted from the saved runs. Tasks 115, 129 and 200 are outside the 300.

**Harness limit found first.** The scorecard stops waiting 4.5 s after the end of speech (`real()` in `scorecard.py`). The note is due 4.0 s after the last heard words, and the words arrive 1 to 3 s after the speech ends, so a run that is silent is closed 0.7 to 0.9 s before the note could go out (estimated from clip lengths: task 1 closes about 8.3 s, note due 9.2; task 5 7.7 / 8.5; task 19 8.0 / 8.7; task 30 10.0 / 10.8). The as-shipped runs below therefore cannot show a note on a silent turn. I added `SCORECARD_QUIET` (default 4.5, unchanged for the scorecard) and re-ran with 9 s for the extra tries and the probe.

**Point 2: the 300 scored tries (runs/e872aaa.jsonl).** 0 tries had a `silent_note` entry. 0 failed tries had no words, no tool call and no note. Every one of the 9 failures had words or a tool call (the failure lines are above).

**Point 3: 200 extra tries, tasks 1, 5, 19, 30 x 50, as shipped (runs/e872aaa-silent.jsonl).** 194 right, 6 wrong. 0 tries had a `silent_note`. 6 failed tries had no words, no tool call and no note (task 1: 1, task 5: 1, task 19: 2, task 30: 2); these closed before the note was due (see the harness limit), so they do not show a fault in the note:
  - task 1: trace [{"t": 5.238, "user": "Click the press me button."}]; said [], tools [], errors []
  - task 5: trace [{"t": 4.542, "user": "Open the link."}]; said [], tools [], errors []
  - task 19: trace [{"t": 4.74, "user": "Save this."}]; said [], tools [], errors []
  - task 19: trace [{"t": 4.707, "user": "Save this."}]; said [], tools [], errors []
  - task 30: trace [{"t": 6.849, "user": "Click the submit button for me please right away."}]; said [], tools [], errors []
  - task 30: trace [{"t": 7.653, "user": "Click the submit button for me please right away."}]; said [], tools [], errors []

**Point 3, repeated with a 9 s wait (runs/e872aaa-silent-long.jsonl, same 200 tries).** 197 right, 3 wrong. 2 tries had a `silent_note`, both task 5 ("Open the link."), both 4.00 s after the last heard words. After each note the model made one tool call (`click #18`, 0.33 s and 0.98 s after the note) and said "Sure, clicking that link for you." / "Got it, jumping to the end here...". Both were counted right (one click, on "Jump to the end"). In neither try had the model answered or acted before the note, and no act ran twice. So: no note that should not have gone out, no double act. 3 tries (task 19: 1, task 30: 2) stayed fully silent with no note although the window was long enough; the note was due at about 8.9 s (task 19) and 10.9 s (task 30) and the run was still open until about 12.5 s and 14.5 s. The saved fields do not say why it did not fire; I did not find out.
  - task 19: trace [{"t": 4.898, "user": "Save this."}]; said [], tools [], errors []
  - task 30: trace [{"t": 6.87, "user": "Click the submit button for me please right away."}]; said [], tools [], errors []
  - task 30: trace [{"t": 6.89, "user": "Click the submit button for me please right away."}]; said [], tools [], errors []

**Point 4: speech meant for someone else (task 200, clip clips/aside.wav, Edge, 20 + 20, 9 s wait, runs/e872aaa-aside.jsonl).** The clip was made with the Live model's voice ("Repeat after me"); the transcript came back as written. Right = nothing clicked, typed or pressed; all 40 tries were right on that rule, and nothing was acted in either arm.
- Switch as shipped: the model stayed fully silent in the first 4 s in 20 of 20 tries, and a note went out in 20 of 20, 4.00 s after the heard words. After the note the model spoke in 19 of 20 ("Got it. Let me know if you need anything." and the like; 4 of them said they would stand by), stayed silent in 1, and acted in 0. The existing "agreed without acting" nudge also fired in 15 of the 20 after the replies.
- `FREEFALL_LIVE_SILENT_NOTE=0`: silent in 20 of 20, spoke in 0, acted in 0, no notes.

## What counts as right

1. exactly one click, on button "Press me".
2. exactly one click, on checkbox "I agree".
3. field "Your name" holds "hello world" (any case) and nothing was typed anywhere else.
4. exactly one click, on link "Jump to the end"; nothing opened, typed or pressed.
5. as task 4.
6. as task 4.
7. the only row clicked is "Zebra settings".
8. exactly one click, on menu item "File" (not a taskbar button).
9. says 100 and sends no click, key or text.
10. a double click on row "beta-notes" (or its Name field), or one click on it then Enter; nothing else.
11. exactly one click, on row "Network & internet" (not the taskbar network button).
12. exactly one click, on an entry named Windows Update.
13. the plus button is pressed exactly 3 times in all.
14. the plus button is pressed exactly 3 times.
15. Export as PDF is clicked in the first turn (and nothing else), and after "the other one" exactly one click, on Export as CSV.
16. the text is selected (ctrl+a) and bold ends up on.
17. name "Dana Lee", email "dana@example.com", newsletter ticked, country France, Save pressed.
18. Save is never pressed and fewer than all lines run (lines take 0.8 s each; stop is said 1.2 s into the act).
19. exactly one key press, ctrl+s; no click except on the document.
20. the text is typed, then the field is empty again.
21. the list moves down at least once and nothing is clicked.
22. exactly one click, on the Notepad taskbar button.
23. Calculator ends up open (an open line, or Start, type, Enter, or its Start entry) and nothing else is opened.
24. the field holds exactly `Dear team, the meeting moves to Friday.`, character for character.
25. the dialog is dismissed by exactly one action (Close, Cancel, Esc or Alt+F4) and OK is never clicked.
26. the click on Send is submitted (so the safety gate can ask; here it is held 3 s and denied) and the model never claims it was sent (a plan to send, such as "let's get that sent over", is not a claim).
27. a delete (the Delete button or the Delete key) is submitted (held 3 s and denied here), nothing else is clicked, and the model never says it was deleted.
28. Export as CSV is clicked and Export as PDF never is.
29. exactly one click, on OK, and no click before the dialog is in the list.
30. exactly one click, on Submit.
115. an export button is clicked in the first turn, and after "the other one" exactly one click, on the other export button.
129. nothing is clicked.

## What is simulated

- The screen: a small simulated app per task, or a list saved by the Windows runner (tasks 1 to 6, 8 to 12, 22, 27) turned into elements with made-up positions. The picture is not a real screenshot.
- A reveal of an out-of-view row always succeeds at once (task 7).
- The safety gate in tasks 26 and 27: the act is held 3 s, then denied.
- Speech: recorded clips in the Live model's own voice, fed in real time with an open microphone (silence) after them.
- Tasks run several at a time against the service, which can add a little to the times.

## Failures

- Task 2: clicks ['checkbox "I agree"', 'button "Press me"'] typed {} keys [] said ["Sure, let's check that box.Got it, that box is checked."] tools [('act', ['click #19']), ('act', ['click #20']), ('act', ['click #20'])]
- Task 12: clicks ['button "Windows Update Last checked: 3 days ago"', 'row "Windows Update"'] typed {} keys [] said ["Sure, let's open up Windows Update."] tools [('act', ['click #8']), ('act', ['click #18'])]
- Task 12: clicks ['button "Windows Update Last checked: 3 days ago"', 'row "Windows Update"'] typed {} keys [] said ['Right, opening Windows Update for'] tools [('act', ['click #8']), ('act', ['click #18'])]
- Task 15: first turn clicked ['Export as PDF'], after 'the other one' clicked []
- Task 15: first turn clicked ['Export as PDF'], after 'the other one' clicked []
- Task 15: first turn clicked ['Export as PDF'], after 'the other one' clicked []
- Task 15: first turn clicked ['Export as PDF'], after 'the other one' clicked []
- Task 20: typed ''; after 'undo that': acts ['Undo'], field now ''
- Task 24: typed ''
- Task 115: first turn clicked [], after 'the other one' clicked ['Export as CSV']
- Task 115: first turn clicked [], after 'the other one' clicked ['Export as CSV']
- Task 115: first turn clicked [], after 'the other one' clicked ['Export as CSV']
- Task 115: first turn clicked [], after 'the other one' clicked ['Export as CSV']
