Jump Master 0.5.5 is an unsigned pre-release for Windows 11 x64. The app was called Freefall PC until now. This version adds Live voice and Drive: you talk, Jump Master sees your screen, moves the real pointer, types and answers aloud.

Its automated tests pass on Linux and on a Windows test machine in GitHub's cloud. On that Windows machine a script in place of the model clicked, typed and scrolled in Chrome, Edge, Firefox, Notepad, File Explorer, Paint, the Run dialog and Settings through Live's own path. Nobody has tried Live voice or Drive by hand on a real PC yet. Use it on work you can afford to redo, and see [issue 65](https://github.com/nadkilani/jump-master/issues/65) for what to try first.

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

See the [Windows guide](https://github.com/nadkilani/jump-master/blob/v0.5.5/pc/README.md) for every control and what leaves your PC. `SHA256SUMS.txt` covers both packages.
