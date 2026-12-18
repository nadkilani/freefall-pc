# How we review the Windows experience

Before someone presses a button, they should know what will happen, which app Jump Master can see, and how to stop. After a mistake, they should still have their work.

The links below point to Apple's design guidance. The tests are ours, using Windows conventions and the [Jump Master design brief](DESIGN.md). Some steps need the development preview.

## Ten things to try

| Principle | What to try in Jump Master | What a good result looks like |
| --- | --- | --- |
| [Learn by doing](https://developer.apple.com/design/human-interface-guidelines/onboarding) | Start with no keys. Ask a new user what Run demo does, then let them try it. | They can predict that the example is simulated. No real app changes and no provider is contacted. |
| [Name the action](https://developer.apple.com/videos/play/wwdc2022/10037/) | Switch to Local commands without a Live key. Read the primary action and both examples. | Set up Live leads to setup. Each example works in the selected mode. A suggestion fills the draft and waits. |
| [Keep a clear hierarchy](https://developer.apple.com/design/human-interface-guidelines/layout) | Shrink Settings to its minimum. Switch between a provider and Offline demo. | The search field stays put. Irrelevant key fields disappear. Save and Cancel remain reachable. |
| [Make search predictable](https://developer.apple.com/design/human-interface-guidelines/search-fields) | Scroll halfway down. Search for “mic”, “Pointer server”, a unique phrase from a draft instruction, then clear the search. | Related words and exact labels find their sections. Private values give no matches. Clearing restores the scroll position. |
| [Separate focus from activation](https://developer.apple.com/design/human-interface-guidelines/focus-and-selection/) | Use Ctrl + F, type “voice” and press Enter. Repeat with Escape while typing. | Enter moves focus into the results without making a change. Escape clears the query first. Leaving Settings preserves recent activity. |
| [Make edits reversible](https://developer.apple.com/design/human-interface-guidelines/undo-and-redo) | Type “Draft”, pick “List controls”, then press Ctrl + Z. Repeat and type one more character. | One undo restores “Draft”. The extra character lands at the end of the example. No request runs. |
| [Help people fix errors](https://developer.apple.com/design/human-interface-guidelines/entering-data) | Change two fields. Enter 601 minutes, search for “marks” and save. Correct the limit to 60. | The filter clears and the minutes field receives focus. The error gives the valid range. The other edit survives. |
| [Use motion to explain movement](https://developer.apple.com/design/human-interface-guidelines/motion) | Scroll in small increments, then reverse direction. Repeat with Windows animation effects off. | Small movements track the input. A new gesture takes over immediately. With effects off, content goes straight to its destination. |
| [Give timely feedback](https://developer.apple.com/design/human-interface-guidelines/feedback/) | Start a practice task, decline a proposed action, then try stopping a task while it waits. | The person can tell what is pending and which window is involved. Declined actions never run. A late response cannot restart a stopped task. |
| [Support different ways to interact](https://developer.apple.com/design/human-interface-guidelines/accessibility) | Repeat the correction by keyboard with Narrator. Try both palettes, Windows contrast themes and larger text. | Focus stays visible. The field name, error and correction are understandable without relying on colour. No clipped controls or keyboard traps. |

## How to record a pass

Use an isolated preview profile and disposable sample windows. Keep real credentials and personal files out of screen captures. Record the build, Windows version, display scale, theme and input method.

1. Run `JumpMasterDesktopPreview.exe --check` from a writable test folder. Check the exit code and the last line of `check.log`. Look at the light and dark screenshots. The automated checks cover specific cases, including filtering, validation, motion and undo.
2. Run `JumpMasterDesktopPreview.exe --check --practice-test` separately. It opens two copies of the sample app. Verify exit code zero and inspect `practice-launcher.png` for the selected target.
3. Try the table with a person who has never used the build. Ask them to describe the next action before they press it. Write down the first label they misread, where they lose their place, and whether they can recover without coaching.
4. Repeat at 100%, 150% and 200% scaling. Move the window between differently scaled displays. Check a physical wheel and touchpad, Narrator, and animation effects off. Record any combinations you skipped.

For a defect, include the starting state, the gesture or keystroke, the expected result and what actually happened. If an action touches the wrong app, discards a draft or shares unexpected data, fix that before spending time on appearance.
