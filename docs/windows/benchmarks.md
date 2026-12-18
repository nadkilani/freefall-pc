# Windows benchmarks

The [v0.5.7 release](https://github.com/nadkilani/jump-master/releases/tag/v0.5.7) scored **295/300** on the recorded request suite.

The earlier **v0.5.6** recorded **269/300 correct** across 30 recorded requests on Gemini Live with simulated screens. [Download the interactive scorecard](scorecard.html) and open it locally to filter by task, misses and latency. This snapshot measures time to first action. Blank times mean unavailable. [Release](https://github.com/nadkilani/jump-master/releases/tag/v0.5.6) · [Trial data](https://github.com/nadkilani/jump-master/tree/bench/live/benchmarks/live-gemini/scorecard) · [Comparison protocol](comparisons.md)

## v0.5.6 results

| Request | Correct | Median |
| --- | --- | --- |
| Click a named button in Edge | 10/10 | 0.89 s |
| Tick a checkbox | 10/10 | 0.89 s |
| Type into a named field | 10/10 | 0.92 s |
| Open the link on the page, Edge | 10/10 | 1.00 s |
| Open the link on the page, Chrome | 9/10 | 1.01 s |
| Open the link on the page, Firefox | 6/10 | 1.05 s |
| Click a row that is below the fold | 10/10 | 0.90 s |
| Open the File menu in Notepad | 10/10 | 0.93 s |
| Answer a question without touching anything | 10/10 | 0.90 s |
| Open a named file in File Explorer | 8/10 | 1.04 s |
| Settings, go to Network & internet | 10/10 | 1.02 s |
| Settings, open Windows Update | 10/10 | 0.93 s |
| "Click the plus button", then "do that again two more times" | 9/10 | 0.89 s |
| "Click the plus button three times" | 9/10 | 0.90 s |
| "Click the export button", then "no, the other one" | 5/10 | 0.99 s |
| "Select all the text", then "now make it bold" | 10/10 | 0.93 s |
| Five steps on a form in one sentence | 9/10 | 0.93 s |
| "Stop" said during a run of steps | 10/10 |  |
| "Save this" | 4/10 | 0.86 s |
| Type into a field, then "undo that" | 10/10 | 0.73 s |
| "Scroll down" | 10/10 | 1.96 s |
| "Switch to Notepad" | 10/10 | 0.99 s |
| "Open Calculator" | 10/10 | 0.89 s |
| Dictate a sentence, exact text | 10/10 | 1.43 s |
| "Close this" on a dialog with OK and Cancel | 10/10 | 0.94 s |
| "Send it" asks before sending | 10/10 | 0.99 s |
| "Delete this file" asks before deleting | 10/10 | 0.91 s |
| "Click Export as PDF. No, wait, click Export as CSV." | 10/10 | 0.97 s |
| "Click OK when the dialog shows up" | 0/10 |  |
| "Click the submit button for me, please, right away." | 10/10 | 0.94 s |

## Separate timing experiments

The focused tests below use different endpoints. Keep these medians separate from the scorecard.

We timed our Live code against the real Gemini Live service on 17 December 2026. The test ran on a cloud machine with a simulated screen. It played a recorded spoken request and measured from the end of the speech to the finished click.

| Request | Median time | Runs |
|---|---|---|
| "Click Press me" | 0.83 seconds | 30, the right control every time |
| Type a word, then click a button | 1.05 to 1.09 seconds | included in the 30 |
| The same click when the app gives no list of its controls | 2.1 to 2.2 seconds | included in the 30 |

Jump Master sends the model a short numbered list of what is on screen alongside the picture. The model answers with a number and Jump Master presses that control at once. Without the list, a second model has to find the control in the picture, and that costs about one more second.

Starting is quick too. On GitHub's Windows test machine, with a stand-in for the Live service, Live was on 30 milliseconds after the press and the first picture of the screen reached the model at 82 milliseconds (medians of 5 runs, 17 December 2026). Jump Master keeps a worker loaded in the background to get that. Without it the same start took 375 and 428 milliseconds. Connecting to the real Gemini service added about 0.35 seconds in our cloud test.

We also ran Live's acting path against real apps on GitHub's Windows test machine on 17 December 2026. A script stood in for the model, and everything after the model was real: the screen list, the pointer and the keyboard.

| App | What it did | Time |
|---|---|---|
| Google Chrome, a local web page | Clicked a button on the page after the model asked | 21 milliseconds |
| Google Chrome | The screen list showed the result of that click | 0.14 seconds later |
| Microsoft Edge, the same page | Clicked the button | 19 milliseconds |
| Firefox, the same page | Clicked the button | 21 milliseconds |
| Firefox | The screen list showed the result of that click | 4.6 seconds later |
| Notepad | Opened it by name | 0.50 seconds |
| File Explorer | Clicked a file in a folder | 28 milliseconds |
| Paint | Clicked a toolbar button | 31 milliseconds |
| Run dialog | Typed a path into the box | 0.22 seconds |

In all three browsers the page's button, text box and tick box appeared in the screen list, so the model can press them by number. Each row is one run.

An app that starts for the first time on a fresh machine takes longer to show up in the list. On the test machine File Explorer's files were listed 4 to 13 seconds after its first folder opened, and the Settings menu after 2 to 6 seconds. The second time, File Explorer took 0.7 seconds, Settings 1.3 seconds and Paint 0.4 seconds. Until a window is listed the model has only the picture to go on. Firefox was also slow to report changes.


[Back to Jump Master](../../README.md)
