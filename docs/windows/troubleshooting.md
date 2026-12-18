# Troubleshooting

| Symptom | First check |
| --- | --- |
| A download fails | Return to the [pinned preview](../../README.md) and verify both the tag and checksum. |
| The app points but never clicks | Guide intentionally leaves the mouse alone. Practice before changing modes. |
| Voice stops mid-request | Try Patient under Pause before acting and use headphones. |
| The wrong app responds | Stop with Esc twice and select a single target window. |

[Check setup](../../pc/README.md#check-setup) · [Full troubleshooting guide](../../pc/README.md#troubleshooting)

## Known limitations in v0.5.6

- The installer is not signed. The update check is built and stays switched off until releases are signed ([#35](https://github.com/nadkilani/jump-master/issues/35)).
- A pause of close to a second in the middle of a sentence can still make Gemini Live act on the first half. Setting **Pause before acting** to Patient covers that and adds about half a second to every request.
- Live acts only after you speak. Asked to "click OK when the dialog shows up", it says it will watch and then does nothing when the dialog appears.
- With speakers, Jump Master may not hear you while it is speaking. Headphones let you talk over it.
- Speech and the built-in commands work in English only.
- Some Windows apps do not tell Windows what their buttons are. Jump Master is slower and less sure in those apps.

No check can catch every mistake a model makes. Try Drive on a copy of your work before you trust it with the original.

[Back to Jump Master](../../README.md)
