# Try the interaction study on Windows

Use a test profile and the [fictional visit counts](week.tsv). These checks
are for a build containing all five changes. Nothing here needs a model key.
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

## Optional voice and access checks

Use a Windows English recognizer. Choose **Speak once** and say **keep half**.
Repeat and say **keep them and explain**. Check that the microphone is off
before adding a caption. Try Esc, switching apps and changing the day mid-word.
Wait eight seconds in silence. A late result must never affect a new selection.
Repeat the typed flow with no microphone, with Narrator, at 200% scaling and
on a keyboard alone. Record the build, whether the expected outcome occurred
and where the user lost their place. Exclude private text and audio.
