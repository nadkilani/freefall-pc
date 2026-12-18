# Try the interaction study on Windows

Use a test profile and the [fictional visit counts](week.tsv). These checks
are for a build containing the full Ask series. The main path works offline.
Only the optional voice step needs a microphone.

## A correction in under a minute

1. Open **Workspace → Visit chart**. The ring starts on Saturday. Type
   **keep half** and press Enter. The dashed alternative is 2,080 and the
   original is 2,460.
2. Open the day list and press Esc once. The list closes. Press Esc again
   to discard the scenario. The chart remains open.
3. Try **remove school visits**, then **keep them and explain**. The slider
   disappears. The proposed caption describes a change of +840 total and
   +760 school visits. Choose another day. The old caption must disappear.
4. Return to Saturday. Choose **Explain original**, **Add caption**, then
   **Undo caption**. Check the source rows against the sample.

## A real file without an overwrite

1. Choose **Paste visits**. Paste the seven rows of the TSV file. Exchange
   two weekdays and confirm that the preview rejects the out-of-order rows.
2. Paste the original values. Preview the week and add the Saturday caption.
   Save a report in a new local folder. Open the HTML file offline. Look for
   the seven totals and the approved sentence. The full school column should
   be absent. The caption explicitly includes Friday and Saturday school counts.
3. Change the selected day after undoing the caption. Add a new caption and
   try the same filename. Verify that the first report stayed intact.

## The room

Choose **Present chart** on a captioned chart. Check the first blank view.
Start the one-minute display. Test each ending in a fresh presentation.
Use Esc, Hide now, Alt+F4, another window, a display change, screen lock,
and expiry. Expect a cleared window with no automatic restart. This test
does not need a conference call, guest detection or external screen sharing.

## Two entrances

Choose **Workspace → Rehearse arrivals**. At the defaults, 24 people stand
beyond the main queue. **Clear walkway** changes the second arrival to
10:06. Reset and use the second entrance. Both queues now hold 32 people.
Nothing in the simulation operates real doors or sets safe occupancy limits.

In Ask with no source, try **What happens here if both school buses
arrive at ten?** In the rehearsal field, enter **move the second bus six
minutes later**, then **Keep the arrivals. Open the side entrance instead.**
Expect the two original arrivals at ten, split between doors. Ask **Who
will be at that door?** Check the unsent staffing draft. Changing a slider
should clear it. No real door, roster or calendar is connected.

## Optional voice and access checks

Use a Windows English recognizer. Choose **Speak once** and say **keep half**.
Repeat and say **keep them and explain**. Check that the microphone is off
before adding a caption. Try Esc, switching apps and changing the day mid-word.
Wait eight seconds in silence. A late result must never affect a new selection.
Repeat the typed flow with no microphone, with Narrator, at 200% scaling and
on a keyboard alone. Record the build, whether the expected outcome occurred
and where the user lost their place. Exclude private text and audio.

## A budget in a meeting

Use an empty Workspace draft and choose **What if**. Type **cut travel by 10%**.
The total should move from 3,000 to 2,940. Repeat the request and verify it
does not compound. Undo once. Try **total 2800** with Travel selected. Confirm
that only Travel moves to 400. Try **total 1**. Expect a warning, unchanged
numbers and disabled review and presentation buttons until the request is
cleared or corrected.

Choose **Present totals**. The first window should have no amounts. Start
the one-minute display. Expect 3,000, 2,800 and −200. Look for any leaked
labels, draft text, filenames, sheet names or instructions. Run the same
clearing checks as for the visit chart. End sharing before closing. Returning
to the preview should leave the scenario intact.

Choose **Review export**. Inspect the unchanged rows too, then save to a new
workbook. Reset the preview. Confirm the saved values are unchanged, with a
frozen header and numeric totals. Try the same path again after another change
and confirm the first file survives. Close the preview without applying the
scenario. The empty draft should still be empty.

With desktop Excel, select the first two columns of the saved workbook,
excluding headings and totals. Choose **Local commands** in Guide, select
Excel and run **preview budget**. Test declining, changing sheet or range
before approval and stopping during a read. Repeat with the companion
collapsed and press Escape twice. No late approval or preview should appear.
Finally approve the same range and retry the meeting exercise. Verify that
Excel never receives edits.

## The original chart question in Excel

1. Open [the test workbook](question.xlsx) in Excel. Select the embedded
   chart. Choose Excel with Local commands in Guide. Type **what if Saturday
   had no school visits?** in the companion. Confirm the chart and range
   A1:C8. The source is 2,460. The alternative is 1,700.
2. Try **keep half** for 2,080, then **wait, keep the numbers, just explain
   the spike**. Inspect the original rows. Confirm +840 and +760, then
   choose **Add caption**. No workbook has changed.
3. Change one source value in Excel, reselect the chart and try **Save
   chart copy**. Expect no file. Repeat after restoring the sample. Check
   the saved sheet against all 21 source values, the caption in E18 and the
   two chart series. The original workbook should have no caption.
4. Close the copy without saving. Try **Undo saved caption**. The copy
   should retain the complete table and chart. Repeat with a fresh export
   and save an edit to it from Excel. Undo should now refuse to touch it.
5. Repeat with the range selected instead of the chart. Try selecting a
   different sheet during approval. No late answer should appear.

## Start without a key

From the home window click **Ask**. Also try Ctrl + J with the companion
focused. Leave the provider and any pending task unchanged. Use the eight
sample questions and check that each produces a different control. Close
and reopen. Pasted text should be gone and no request should be sent.
Repeat with the keyboard alone.

- Paste “Please do not hesitate to call Sam at 15:30.” and ask to make it
  less formal. Toggle the original, reject the replacement, then keep it.
  Save the proposed text to a fresh file. Check the name and time.
- Select the same text in a single visible Word or Notepad window. In
  Local commands choose the app and ask the same question. Change the
  selection before saving. No file should be created.
- Compare New York and Berlin. Check the first highlighted start, then
  move earlier. Verify both offsets, both dates and the exact UTC time in
  a saved .ics draft. There should be no attendees or send operation.

### Optional source mark

Maximize Excel on the primary display with the chart fully visible. Set
100% zoom, A1 at the top left and no frozen panes. Select the sample line
chart. Ask the Saturday question. Inspect the ring and the dashed alternative
against the real data point. Move the slider to 50%. Ask for the caption.
The dashed line should disappear, leaving Excel unchanged.

Test covering the chart, switching windows, resizing Excel, scrolling,
changing zoom, a reversed axis, tied values, swapped series, an offscreen
point and a delayed data read. A missing or uncertain position must leave
the comparison in the preview alone. Check that clicks reach the underlying
window and the mark clears on deactivation and after ten seconds of inactivity.

## One question on your own material

Use fictional data. Each of these paths starts in **Ask** on Windows.

1. Open [the tab-separated rows](question.tsv) in a text editor. Select
   the heading and seven rows. Choose **Point to a selection** in Ask,
   return to the editor, point inside the highlight and press Ctrl + Alt + J
   within 30 seconds. Check the app name and text. If the editor cannot
   expose a single range, try pasting. A paste is a snapshot with no link
   back to the editor.
2. Ask the Saturday question from the Excel check. Turn on **Show me how
   to do that**. Move to 45%, then 50%. The hint should change at 50%.
   Say or type **Keep the groups. Just explain the spike.** Then try
   **Compare it with Thursday**. Check +970 and +600. Shorten the caption.
   Inspect it before adding it to the preview.
3. Choose **Present chart**. The blank window should reveal only the
   approved comparison on request. Check that no other row appears.
   Moving the window should clear it. Test the all-rows option separately.
   Someone entering the room is a cue for you to hide the window manually.
4. Change the selection and try to save. Check that the pointed path refuses
   a stale range, even with identical text elsewhere. Clear the source.
   Ctrl + Z should never resurrect the imported text as a paste.
5. Paste “Expect 120 guests at 18 per ticket.” Try **Explore numbers** or
   type **calculate #1 * #2 with #1 = 150**. Check 2,160 against 2,700.
   Change the operation and reset. This tool takes up to 32 plain numbers
   separated by spaces, with a decimal point and up to four decimal places.
   Check the bracketed values and units. No result is written back.
6. Clear the source. Try **Fit this on one page**. Compare 100% and 105%
   spacing. Increase spacing until the text overflows and saving turns off.
   Reduce it and inspect the new PDF. Expect one Letter page of image data.
7. Try **What needs me?**. Switch projects and open an item to locate
   its exact line. Repeat in **Workspace → Today → What needs me?** for
   saved notes. The view recognizes open checkboxes and lines starting
   with `decision:`, `risk:` or `blocked:`. Use `project:` for group names.
   It shows the first 300 matches and makes no judgment about urgency.

### Optional model and voice

Use a configured Ollama or LM Studio model on this PC. Check **Ask in your
words** with the ticket example. Ask “How much would we take in if another
30 people came?” Inspect the material, then choose **Ask model**. The local
service may retain or forward the text. Check any proposed calculation before
choosing **Preview**. An ordinary answer remains unchecked text. Correct the
question, try **Stop** mid-reply, and check that the old answer cannot open
a preview. Try **Dictate** and stay silent for 12 seconds. A transcript
should only fill the draft. Try again with no model configured and use the
typed calculation.

### What the Windows self-test covers

`Check_ChartJourney` drives the WPF controls using the sample rows. It
simulates a model suggestion, a selection check and a file destination.
It rejects a late reply after changing rows, compares the two scenarios,
returns to the original counts, refuses a changed source, and reads the
saved workbook before and after undo. The test uses a temporary file.

The live provider, microphone, Excel overlay, other apps’ selection
providers, assistive technology, room privacy and interruption timings
all require separate checks. The one-minute display is local. The arrival
model is fictional. Device pairing, audience sensing and the long-term
hardware concepts in the study remain research.

### Optional correction timings

After obtaining study consent, expand **Optional timing** on the chart
and choose **Start timing**. Repeat the scenario, correction, export and
undo. Choose **Stop timing**. The event list contains elapsed milliseconds
from Start and fixed event names. It stops at 256 entries. **Clear timings**
or closing the chart discards the in-memory record. **Save timings** is
a separate choice to create a new unencrypted text file on a local drive.
The file contains JSON Lines, one object with `elapsed_ms` and `event` per line.

For a single correction, subtract the time at `Correct` from the time at
`FileVerified`. The interval begins when the chart switches from a scenario
to an explanation. It includes human review and destination selection.
`Accept` only puts the caption on the local preview. `SourceRejected`
means the current data could not be confirmed. `UndoVerified` means the
saved caption was removed and the file checked again. Keep unsuccessful
trials in the results. Measure speech onset and audio stop separately.
