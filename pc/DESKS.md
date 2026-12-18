# Desks

Several tasks at once, each in a browser of its own, while you keep your screen, pointer
and keyboard. Open it from **Desks** on the home screen or from the tray.

## What a desk is

A desk is one task. Jump Master starts Microsoft Edge (Chrome if Edge is missing) with no
window and a new, empty profile folder, and starts a worker for that task alone. The
worker's native client is bound to that browser instead of an app: its frames are the
desk's page, its element table is the page's controls, and its clicks and keys go to the
page over the DevTools protocol on 127.0.0.1. Nothing touches your pointer, your keyboard
or your windows, so desks run side by side with your own work and with each other.

You write one task and, if you want more than one desk, a list: one desk per line
("Find the price of the cheapest paid plan" for each of 15 companies). Up to 5 desks work
at once; the rest start as desks end. Each row shows a live picture, the desk's last step,
its time and, when it ends, its result.

- **Take over** stops that desk's task, keeps its browser and gives you the page at full
  size: your clicks and keys go to it. **Hand back** starts a new task on the same page
  that is told the page may have changed and which steps already ran.
- A step that sends, deletes, pays or types into a password field asks first in the desk's
  row and waits 45 seconds. No answer is a no.
- **Save results** writes every ended desk as one CSV file; **Copy results** puts the same
  table on the clipboard for a spreadsheet. Cells that a spreadsheet would run as a
  formula are written as text.
- A result that nothing checked is marked as the model's report.
- A desk ends at its time limit or after 3 model turns for each minute of that limit (30
  turns in 10 minutes), whichever comes first. Its row says which.

## What a desk is not

- **Not a second computer.** Every desk runs in your Windows account on this PC. A page a
  desk opens runs here, as it would in your own browser. Windows lets a PC have one
  Windows Sandbox and one extra session at a time, so a real second desktop per task is
  not something this can offer for more than one task.
- **Not a security boundary.** What keeps a desk apart is: a new profile (signed out, no
  history, no extensions), deleted when the desk closes; no downloads; no apps, folders or
  files; password fields blacked out in what the model receives; and the same gate and
  review as any Background task. A page can still try to steer the model with its text. A desk has
  only its task, your custom instructions and the pages it opened to give away, which is
  why it starts signed out. If you sign in to a site during a takeover, the desk can act
  there as you until it closes.
- **Not Office.** A desk is a browser. Spreadsheets and presentations come from the results
  table for now.

## What goes where

| What | Goes to |
|---|---|
| Each task, your custom instructions, pictures of the desk's page and its list of controls | The model service chosen in Settings, and the step checker if one is set |
| Your screen, your other apps, your files | Nobody. A desk cannot capture or read them |
| The desk's profile (cookies, cache, anything a site stored) | `%LOCALAPPDATA%\FreefallPC\desks\`, deleted when the desk closes and swept at the next start |
| Results | Memory, until you save or copy them or clear the list |

The browser listens on 127.0.0.1 only, on a port it picks, and the address includes a
random id. Other programs running in your Windows account could still connect to it, as
they could to anything else of yours.

## What was measured

On a GitHub Windows runner (4 cores, 16 GB, Edge 159), `pc/desk_probe.py`:

- 5 desks at once: about 10 pictures a second each; 150 to 165 MB of memory each when idle,
  155 to 270 MB on real pages; 1.1 to 1.3 GB for the five.
- A new desk is ready in about 2 s on its own. Five started at the same moment took 15 s,
  so the app starts them one after another.
- A real browser window parked off screen or minimised stops painting and takes the
  foreground when it opens. That is why desks have no window.

## Checks

| Check | Where |
|---|---|
| A session bound to a real browser: read, click, type, keys, dialogs, password fields, new tabs | `clients/windows/tests/desk_browser.rs` |
| The request rules, and a scripted model working at a desk through bridge, brain and client | `pc/tests/test_desk.py` |
| The app's rules, browser start and link (pictures, takeover input, dialogs, tabs, closing) on any OS | `pc/check/desk/`, run by `pc/tests/test_desk_link.py` |
| In the built app on Windows: the same link against Edge, the browser ending with the app, a scripted task from start to result, take over, hand back, Stop, and the window in every state | `--check` (`Check_Desks` in `features/Desks.cs`) |

Not checked yet: a real model on a desk (the checks script the model, so nothing here says
how well a model researches on the web or whether its turns are enough), a desk on a PC
other than the runner, more than one display scale, and pages inside cross-origin frames
(their controls are not listed and their password fields are not blacked out).
