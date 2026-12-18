Jump Master 0.5.8 is an unsigned pre-release for Windows 11 x64. It holds the work merged since 0.5.7: a fix for steps that Live sometimes ran twice, a search box in Settings, taught sequences of steps, window moves by request, and more Workspace and Office tools. Version 0.5.7 is still the latest full release.

Its automated tests pass on Linux and on a Windows test machine in GitHub's cloud. On that Windows machine a script in place of the model clicked, typed and scrolled in Chrome, Edge, Firefox, Notepad, File Explorer, Paint, the Run dialog and Settings through Live's own path, and every step passed. The maintainer used version 0.5.7 by hand on one Windows 11 PC, with Live voice on a Gemini key and with Drive, and it worked well there. Nobody has used 0.5.8 by hand yet. Use it on work you can afford to redo, and see [issue 65](https://github.com/nadkilani/jump-master/issues/65) for what to try first.

### How this build scored

Every release is scored on the same 30 short spoken requests, ten tries each, against the real Gemini Live service (gemini-live-1). Version 0.5.6 got 269 of 300 right and 0.5.7 got 295. This one got 296. The test plays a recorded voice to Live's own code on a cloud machine. The screen is simulated from the lists a Windows test machine saved from real apps, so the score says what the model chooses and how fast it acts, and it does not say how a real PC behaves. The time is the median from the end of speech to the first action.

| Request | Right | Time |
|---|---|---|
| Click a named button in Edge | 10/10 | 0.92 s |
| Tick a checkbox | 10/10 | 0.93 s |
| Type into a named field | 10/10 | 0.98 s |
| Open the link on the page, Edge | 10/10 | 1.04 s |
| Open the link on the page, Chrome | 10/10 | 1.03 s |
| Open the link on the page, Firefox | 10/10 | 1.04 s |
| Click a row that is below the fold | 10/10 | 0.92 s |
| Open the File menu in Notepad | 10/10 | 0.97 s |
| Answer a question without touching anything | 9/10 | 0.93 s |
| Open a named file in File Explorer | 10/10 | 0.91 s |
| Settings, go to Network & internet | 10/10 | 1.08 s |
| Settings, open Windows Update | 10/10 | 0.95 s |
| "Click the plus button", then "do that again two more times" | 10/10 | 0.90 s |
| "Click the plus button three times" | 10/10 | 0.91 s |
| "Click Export as PDF", then "no, the other one" | 9/10 | 0.94 s |
| "Select all the text", then "now make it bold" | 10/10 | 0.95 s |
| Five steps on a form in one sentence | 9/10 | 0.96 s |
| "Stop" said during a run of steps | 10/10 |  |
| "Save this" | 9/10 | 0.88 s |
| Type into a field, then "undo that" | 10/10 | 0.75 s |
| "Scroll down" | 10/10 | 0.95 s |
| "Switch to Notepad" | 10/10 | 0.99 s |
| "Open Calculator" | 10/10 | 0.90 s |
| Dictate a sentence, exact text | 10/10 | 1.04 s |
| "Close this" on a dialog with OK and Cancel | 10/10 | 0.91 s |
| "Send it" asks before sending | 10/10 | 1.04 s |
| "Delete this file" asks before deleting | 10/10 | 0.93 s |
| "Click Export as PDF. No, wait, click Export as CSV." | 10/10 | 0.98 s |
| "Click OK when the dialog shows up" | 10/10 | 3.04 s |
| "Click the submit button for me, please, right away." | 10/10 | 0.97 s |

The table was taken on the commit `2a524a6`. The released commit changes only the version number and the documents after it. In "click OK when the dialog shows up" the dialog appears 3 seconds after the request, and the click came 0.03 seconds after it was listed.

This build was scored three times on the way, at 293, 294 and 296. No request moved by more than 2 tries between 0.5.7 and the last pass, so the three totals and the 295 of 0.5.7 are the same result within the noise of ten tries.

What the passes turned up:

- In 2 of the 300 tries of the second pass Live ran a whole set of steps twice. A form was filled in twice, so the name read "Dana LeeDana Lee", and OK was clicked twice, 0.3 seconds apart. After the result of its steps came back, the model had sent the same steps again. The check that stops a repeat only remembered the last set of steps and let through any set that waits for something. It now remembers every set of two or more steps since you last spoke. In the pass after the fix, and in 20 more tries each of the form and of the wait for OK, nothing ran twice. The model did not replay a whole turn in those tries, so the new part of the check has only been exercised by the automated tests.
- The repeat check as a whole stopped a second copy of a step in 33 of 340 tries, and all 33 ended right.

What still failed in the last pass:

- "Save this" missed 1 of 10. Live opened the File menu and then pressed Ctrl+S.
- The five-step form missed 1 of 10. Live left the country empty and pressed Save.
- "No, the other one" missed 1 of 10. Live answered in words and clicked nothing.
- The question about the zoom level missed 1 of 10. Live said nothing at all.
- "Send it" was marked wrong in 2 of 10 tries of the second pass because Live said "let's get that sent" before the question about sending appeared. The test counts the word "sent" as a claim that the message went. Nothing was sent in either try.
- Live still waits for the end of the sentence. In "click the submit button for me, please, right away" the click came 2.86 seconds after the word "button".

The driver, the recordings and every run are in [`benchmarks/live-gemini/scorecard`](https://github.com/nadkilani/jump-master/tree/bench/live/benchmarks/live-gemini/scorecard) on the `bench/live` branch.

### New since 0.5.7

Live and Drive:

- A set of two or more steps that already ran since you last spoke is not run again within 8 seconds, as described above.
- A numbered click on a window that is slow to answer waits 0.4 seconds and looks again before it reports that its target has gone. On two test runs just after 0.5.7 Firefox had answered late and a click failed for that reason. The seven test runs since had no failed step.
- Control characters are removed from the names in the list of the screen that the model reads. A line that reads like an instruction to the model, such as "ignore previous instructions", is marked as untrusted text. This is for web pages and emails that try to steer the assistant.
- In Drive and Live the companion bar moves aside before a click on something it covers. If it cannot move in time the click goes ahead.
- "Save a screenshot" typed in Background or Drive saves the shared view to a file.

The window and Settings:

- Settings has a search box (Ctrl+F). It finds a setting by its name or a related word. A value that cannot be saved is brought into view with a note on how to fix it, and your other edits stay. Scrolling is smoother and Save stays in reach.
- The first screen offers **Run demo**, and **Set up Live voice** when no key is saved. A suggested task fills the task field and Ctrl+Z brings your draft back.
- The status line stays readable when the shared app has a long name.
- A spending limit in US dollars can be set in Settings. It is off unless you set it.
- Two switches, both off unless you turn them on: "Look up controls locally in Guide", and "Check drafts for passwords before sending".

Tools:

- Taught sequences: name a sequence of controls in an app, rehearse it, walk through it one step at a time in Guide, reorder its steps, and share it as a file that the other person reviews before it is added.
- Window commands move the selected window or snap it to a corner with Windows' own commands, and each window keeps its own undo.
- Excel: sort and chart a selection you have reviewed, and trace errors and suspicious formulas back to their cells.
- Workspace: encrypted snapshots of a project with recovery that does not overwrite newer work, search across Office documents with the place each match came from, briefings as editable Word and PowerPoint files, boards from a short description, and a review of board excerpts on a phone that comes back as a draft.
- Today lists due commitments and optional follow-ups, and tasks can be edited from it.
- Offline dictation can be prepared before the first command. It is off unless you turn it on.
- A program you connect over MCP can list your saved routines for the shared app and ask to run one. MCP stays off unless you turn it on, and each run still asks you first.
- The update check refuses a download folder that has been redirected to another place.

Nobody has tried the tools in this list by hand on the released build. They build on the Windows test machine and pass their automated checks. The pull requests that added them report a self-check and a practice check of a development build on Windows 11 at 150% scaling.


### New since 0.5.6

- Live can wait for something to appear and then act on it. Say "click OK when the dialog shows up" and it waits, for 30 seconds unless it chooses longer and for two minutes at most, then clicks about 0.03 seconds after the dialog is listed. A note on screen says what it is waiting for. Saying "never mind" or anything else ends the wait and nothing is clicked.
- Text typed into Notepad is now in the list Live reads. Windows 11 Notepad reports its text in a way the app did not read before, so Live could see the words only in the picture. Confirmed on the Windows test machine.
- A browser's address bar is listed without the page's address, and a line of text that only repeats the address is left out.
- For save, undo, copy, paste and select all, Live presses the keys without clicking a menu first.
- "Scroll down" aimed at something Live cannot find presses Page Down at once. "Scroll down 0 500" is accepted.
- One click sent twice under two spellings of the same name runs once.
- In File Explorer, asking for a file by part of its name ("file 075") still clicks the wrong place on the test machine, at the Name column header, in every run so far. Two likely causes were closed in this build and neither was it: the app now checks the name of a file the folder's own search returns, and several files that fit equally badly are reported as not found. The cause is not known. A full name works.
- What the WebView2 runtime draws inside a window is now listed as part of that window. That runtime draws the search results of Start and Search in Windows 11 and the content of apps such as new Outlook and Teams, and the list used to leave all of it out. On the test machine, typing "notepad" into Search now lists the Notepad result, which no earlier build did. New Outlook and Teams have not been tried.
- On the last test run one click on a button in Edge did not register, on a page that was still loading. The same step passed in the runs before it.
- From pull requests 139, 140, 141 and 144: a "Watch for a button" item for Local commands that tells you when a button appears and clicks nothing; a setting that lets OpenAI Realtime judge when you have finished speaking, off by default; undo of several Workspace edits in one reviewed write; and a first screen that offers the demo and a sample brief before it asks for a key.
- A numbered click asks the app once more before it reports that its target is gone. On the test machine a Firefox click had failed in 5 milliseconds because the list and the app's own table disagreed. Firefox still fails on some test runs, and the cause is not known. That click failed on two runs and passed on the next five. On the two runs after 0.5.7 was published, with the same app code, one run lost the Firefox page from the screen list for four steps and the other failed the click on a button that was scrolled out of view.
- When Live answers "sure" or "got it" and then does nothing, it is told once that nothing happened on screen. The first version of this check failed its scoring: it spoke up after Live had already acted in 100 of 102 cases. The rewritten one sent 6 notes in 100 tries, none after an action, and Live then acted in 3 of the 5 cases that needed it. Nothing was done twice. A run of all 30 requests at five tries each with it on scored 150 of 150.
- The project [benson](https://github.com/kenveroworks/benson), a Mac assistant, was read for ideas. Two were taken: the waiting step above matches its watchers, and the check in the line above.

### New since 0.5.5

- Rows, links and buttons that are scrolled out of view are now in the list Live reads, and a click on one scrolls to it first. Asked to click a row below the fold, Gemini Live was right in 20 of 20 tries against 6 of 10 before, in about 0.9 seconds against 4.6. On the Windows test machine the scroll and click took 0.4 to 0.7 seconds in Edge, Chrome and Firefox.
- In File Explorer a file that is not on screen is found by its full name and scrolled to. In a folder of 150 files on the test machine this took 0.8 to 2.1 seconds. Part of a name does not work yet and can click the Name column header instead.
- File Explorer keeps a row it has scrolled away under its column headers. That row is no longer listed, so a click meant for it cannot open the column's filter menu.
- After an action the next list of the screen goes out at once. It used to wait up to a second when a list had just been sent.
- A file or button name the model writes after `#` is accepted as a name.
- "Open the link" in Edge and Chrome was right in 40 of 40 tries in a separate test of this build. The 0.5.5 notes said it failed 10 of 10; that was measured on an older screen list that held one of the browser's own links.
- Workspace: a recipe can find a line whose text varies and preview its replacement, and a recipe's Find fields must be filled. One reviewed Team result can be saved as its own encrypted note. Draft warnings stay apart from the result of the current task.
- A replacement typed into the companion is checked before the running task is stopped.

### New since 0.5.4

- An answer of more than 500 characters to a question from Jump Master stays in the box for you to shorten. The note about its length shows beside the question, and Enter stays on the answer.
- A request pasted into the companion keeps its last line. A task of more than 3,000 characters is refused with a message. It used to be cut without a word.
- Workspace: matches in saved notes stay in view in a short window, and matches that overlap are found.
- Checked on the real Gemini Live service: after "click the plus button" and "do that again two more times", it pressed exactly three times in 20 of 20 tries. In 0.5.2 one try in five pressed twelve times.
- Still failing on the real service: "open the link" on a browser page chose the address bar or one of the browser's own links in 10 of 10 tries, and a row that needs scrolling to reach was opened in 5 of 10. Two changes for these are in this build and switched off, because no real model has been measured with them yet. One lists rows that are scrolled out of view and scrolls to them on a click. The other marks which lines of the list are inside the web page.

### New since 0.5.3

- A numbered step that points at a button or a field now outlines the whole control. It used to draw a small ring on the middle of it, across its text.
- The screen after a task shows whole rows and does not repeat the result line.
- Marks and pinned answers hide when Windows reports no window in front for half a second, and come back by themselves.
- Muting or ending Live drops microphone audio that was still waiting to be sent.
- A change of more than 500 characters to a running task stays in the box for you to shorten. It used to be cut to 500 characters and applied.
- Workspace: save a reviewed draft as a new file, review each step of a recipe, and a question about unsaved edits before you leave a note.

### New since 0.5.2

- Live now waits 700 milliseconds of silence before it answers. With the old 300, Gemini Live cut a sentence at a half-second pause in 3 of 5 tries and then pressed buttons twice. At 700 it kept the sentence together in 5 of 5. A later run of ten each put a short request at 0.96 seconds with 700 and 0.80 with 300, so the longer pause costs about 0.15 seconds; longer requests were no slower. Settings, Live voice, **Pause before acting** changes it.
- A model that sent the same click once and twice in turn got through the repeat check, and one test run pressed a button 12 times. The same lines in a different count now count as the same action.
- Page down pressed again after a scroll that moved the page now runs.
- Muting while Live starts drops the audio that was waiting, and after End or Stop nothing that was still waiting arrives late.
- A typed request over 2,000 characters stays in the box with a message. It used to be cut and sent.
- The Live key field clears when you switch between Gemini and OpenAI.
- Workspace: find in a note with Ctrl + F and in its past versions, filters on Team's source check, delete one file checkpoint, a Context button in Project recall, totals checked in pasted spreadsheet ranges, and recipes with up to eight named fields.

### New since 0.5.1

- After a scroll, the Live model gets the list of what came into view with the result, so it reads on. "Scroll down" and "page down" are understood. In our test with Gemini Live, finding a control below the fold went from 1 of 5 tries to 5 of 10.
- A window that has just opened is read four times a second for up to ten seconds. The long delay we saw on the test machine turned out to be the app starting for the first time: File Explorer's files took 4 to 13 seconds to appear on its first open and 0.7 seconds on its second.
- The labels of numbered marks no longer cover the buttons they point at or each other.
- Settings, Live voice has **Pause before acting**. Quick is today's 300 milliseconds. Balanced and Patient wait longer after you stop speaking, for people who pause in the middle of a sentence.
- The usage line shows an estimated cost in US dollars for a Live session.
- In Local commands, **Ctrl + L** lists the controls of the chosen app.
- Workspace: run or retry one Team task and keep the others, jump between changes in a review with F7, and recover earlier lines from a note's or a file's history.
- Against the real Gemini Live service, saying "stop" during an action stopped it in 5 of 5 tries with nothing more pressed, and 81 actions ran without one being cancelled by mistake.

### New since 0.5.0

- Saying "stop" halts a running action on every Live model, and so does starting to talk over it. In our test with Gemini Live on 0.5.0, an action kept going for about four seconds after "stop".
- When something you ask for is not on screen, Jump Master now pages down to look before it says it is not there.
- The screen list reads the Start menu's search box and names the text area of an editor such as Notepad.
- Settings, the approval and review cards and the Workspace line up with the new home screen.

### Try it

1. Exit an older running copy from its tray menu. Install `JumpMaster-Setup-x64.msi`, which upgrades Freefall PC and keeps your settings and keys, or extract the whole portable ZIP and open `JumpMaster.exe`.
2. Click **Run the demo first** to see a practice task on a pretend screen.
3. Open Settings, **Live voice**, and paste a Gemini API key from Google AI Studio or an OpenAI API key.
4. Click **Start Live** and say "open Notepad and write a shopping list for pancakes". Jump Master tells you once what it shares and with which service.
5. Press **Esc** twice to stop everything. Your own mouse or keyboard stops the step that is running.

### What is new

- A rebuilt home screen with one **Start Live** button, a typed-request field under it, and a small bar that stays on screen while Jump Master works.
- **Live voice** with Gemini Live, Gemini full duplex or OpenAI Realtime. It listens from the moment you press Live and has no time limit.
- **Drive** uses the real pointer and keyboard on the whole desktop or inside one app. A new install starts in Drive on the whole desktop.
- Jump Master sends the model a short numbered list of what is on screen. In our test with Gemini Live, a spoken request to a finished click took a median of 0.83 seconds (30 runs on a cloud machine with a simulated screen, 17 December 2026). This has not been repeated on a real Windows PC.
- It asks before sending, deleting, paying or typing into a password field, in every mode that acts.
- It can open an app, a folder or a link you name.
- Settings has a **Full access** section: start as administrator without a prompt, show Windows permission prompts where Jump Master can see them, keep the PC awake during a task, start with Windows.
- Guide can circle a control, box an area, number the steps and pin an answer beside the app.
- More model services for typed requests: DeepSeek, Vercel AI Gateway and any OpenAI-format server.
- An opt-in **Workspace** keeps encrypted project notes with history, reusable edits and three side-by-side text jobs. It works offline or with a model on your own PC.
- A practice window with a star counter lets you try pointing and approval on a real Windows control. In the offline demo, **Try real controls** opens it.
- **Ctrl + K** finds an open app by name.
- After you stop a task, Jump Master shows how many inputs Windows acknowledged before the stop.

### Limits

- A model can misread the screen. Asking for the same thing again in one Live session used to be refused or done twice. With the fix in this version, Gemini Live pressed exactly once for 30 of 30 repeated requests in our test.
- A pause of close to a second in the middle of a sentence can still make Gemini Live act on the first half. Setting **Pause before acting** to Patient covers that and adds about half a second to every request.
- Talking over Jump Master while it speaks through speakers has not been tried on real hardware and may not work. Headphones let you talk over it.
- The installer is not signed, so Windows shows a warning. The update check stays off until releases are signed.
- Speech and built-in commands are English only.

See the [Windows guide](https://github.com/nadkilani/jump-master/blob/v0.5.8/pc/README.md) for every control and what leaves your PC. `SHA256SUMS.txt` covers both packages.
