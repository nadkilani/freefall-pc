# Jump Master • Windows 11 x64

Based on walidboulanouar/freefall 4ddb9ab, MIT. Independent Windows edition. The development repository is public.

## Local preview delivered

The [Windows guide](pc/README.md) covers first launch, model setup, privacy, controls and rebuilds. Open `dist/JumpMaster/JumpMaster.exe` or use the MSI or ZIP under `dist`. The installer is scoped to the current Windows user. The published Freefall PC preview is 0.4.0. The renamed Windows build is Jump Master 0.4.3.

### 0.4.0 scope and remaining checks

- #1 uses a one-use review over the desktop pipe. The Send fixture checks decline, changed fields, a valid grant, a repeated reply, an unknown ID and a disconnected parent. A conservative screen comparison can also reject harmless animation.
- #2 discards the worker on takeover. Resume is a new approved task with an updated screen and recent results. The queue test injects input events into the core. Test the physical keyboard and mouse with more apps before claiming universal support.
- #6 adds adaptive capture and a pre-dispatch check. Run the embedded Python with `pc/bench_screen.py OLD.exe NEW.exe` after building the disposable fixture. Each client sees twelve changes to a field and a button replacement. Times cover the fixture and native protocol, excluding model latency.
- #10 is restricted to a fixture-only developer build. It has not passed the isolated desktop interruption and termination matrix. Normal builds refuse foreground gestures.
- #3 to #5 use on-device English recognition and per-request workers. The synthetic test checks directed and unrelated speech, a simulated playback flag, mute, a typed turn, cancellation and a delayed preview. Test physical audio, alternate playback devices and actual lock events separately.

### Verification on Windows 11 Pro x64

| Check | Result |
| --- | --- |
| Rust client and core | 66 Windows tests and 24 core tests passed |
| Desktop policies | Five tests passed covering consent, action scope, demo isolation and provider validation |
| Guide and Dry run | Local simulated model received a real private fixture image and accessibility controls. No change to the Name field or button press in either mode |
| Background | The disposable test app received the expected text and one press from each of two independent commands, one from the simulated model and one from Local commands. The test password value was absent from the model request |
| Packaging | Both SHA-256 digests matched. The MSI shortcut targets the app. The administratively extracted MSI and unpacked ZIP each launched the GUI and completed the offline demo |
| Interface | Reviewed the home, settings and results screens. Exercised the floating control and pointer overlay. The normal desktop process launched and responded |

Run `./pc/verify.ps1 -Fixture` to repeat. The fixture opens a temporary test window and acts only on it. The test does not contact external models. Real microphone input, provider credentials, mixed-DPI positioning, login launch, and a full install, upgrade and uninstall cycle remain unverified. The MSI and portable build are unsigned.

## Interaction study and 0.3.0 changes

Reviewed sampled frames from OpenAI’s [short product video](https://www.youtube.com/watch?v=PTuBIC_1tmc) and [launch demonstration](https://www.youtube.com/watch?v=suIHOhNhgao), alongside the [Mac usage guide](https://help.openai.com/en/articles/20001745-using-skydive-on-your-mac). The references informed the following Windows interactions. No video footage, third-party branding or reference graphics ship in the app.

| Observed moment | Windows implementation |
| --- | --- |
| Launch demo, 2:27–3:21. A compact control stays above the application and changes labels as work progresses. | Original animated blue orb, task label, always-visible Stop while busy, top-center and corner docking |
| Launch demo, 3:40–4:39. The assistant asks a question and continues editing the same draft. | Expand without leaving the target app, type or dictate a correction, review sharing again, pass bounded recent context for the same model and target |
| Launch demo, 10:11. Labels with arrows explain several edits in one view. | Guide shows up to five labeled pointers on the primary display. These clear on a timer, a new task or an explicit clear command. |
| Short video, 1:40–2:05. The active app remains the main work surface. | Run and review tasks from the small companion, then return to the dashboard for detail. |

The companion uses Windows desktop dictation with an explicit submission step. The synthetic voice check transcribed “Scroll down” into an editable draft without executing it. A live desktop test confirmed the companion shortcut display, keyboard submission, follow-up input and return to the dashboard. The fixture test exposed a repeated button press on a verification turn. Local commands now emit only a completion line on that turn.

## Goal

Launch from an ordinary Windows shortcut. Type or dictate a request, choose what the model may see, review its proposed steps, and explicitly authorize actions inside a single app. Keep the Stop control visible. A fresh install must be useful without a key, network, microphone or screen access.

## Build sequence and acceptance criteria

1. **Reproduce the engine.** Compile the Rust client with its locked dependencies and the installed MSVC toolchain. Bundle the pinned Python 3.13 x64 embedded runtime and hash-checked Windows wheels. Verify that imports work away from the checkout. Keep build tools local.
2. **Connect one task at a time.** Use a short-lived Python process, private loopback port and authenticated WebSocket. Pass the task and credentials over private process channels. Stream readable steps and errors. Terminate the client and server on Stop, exit or timeout. Test with the scripted planner and synthetic screen before enabling real capture.
3. **Build the desktop experience.** Native WPF, task entry, activity view, model settings, app picker, tray, compact floating companion and optional startup. Default to scripted Demo. Include editable model IDs for OpenAI, Anthropic, Gemini, OpenRouter, Ollama and LM Studio. Store preferences under the current user's profile with Windows data protection for keys. No task history on disk by default.
4. **Add voice and guidance.** Use Windows desktop speech recognition while holding a configurable shortcut or microphone button. Put the transcript in the editor for review. Offer local spoken replies. Preview proposed pointer locations with a temporary click-through highlight and arrow. Keep synthetic coordinates inside the demo. Check high DPI and avoid misleading guidance on unsupported displays.
5. **Bound real actions.** Dry run and Guide never type or click. Identify the provider and capture scope before starting a real session. Background requires a selected application and fresh approval for each run. Keep Freefall's risk gate, password protections and double-Esc emergency stop. Refuse confirmations that cannot be safely shown. Do not enable unrestricted Drive until consent, held-key release and takeover have been tested on a disposable desktop.
6. **Ship a local build.** Produce a portable app and per-user setup with a Start menu shortcut. Include the upstream license, run instructions and checksums. Exercise the built artifacts with offline smoke tests, Rust unit tests, an isolated test window for Windows capture where available, and a visual review. Record what requires user hardware, paid services or manual testing.

## Follow-up gates

- Validate specific hosted models with an authorized test key and a nonsensitive test app. Check cancellation during a slow reply and confirm a refused action cannot be retried as approved.
- Check dictation on the user's installed language and microphone. Test mixed DPI, multi-monitor layouts, sleeping and resuming, Store apps and elevated-window boundaries.
- Extend Guide to full shape/card rendering and drawing dismissal. For Drive, add per-session foreground consent, test interruption of dragging and modifiers, then audit recovery after a crash. Live continuous audio needs separate recording indicators and consent.
- Before wider distribution, test upgrade/uninstall on clean Windows machines, review dependency licenses and sign the binaries. Keep startup opt-in and do not publish or enable automatic updates without release credentials.
