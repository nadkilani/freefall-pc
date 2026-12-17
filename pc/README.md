# Freefall PC • 0.4.0 • Windows 11 x64

This is a local Windows build based on Freefall 4ddb9ab. It is unsigned; signed releases are built with pc/release.ps1 (pc/RELEASING.md). Use the build you trust and keep Windows protections enabled.

## First run

1. Start FreefallPC.exe from the unpacked portable folder, or install FreefallPC-Setup-x64.msi and open Freefall PC from Start. Keep the runtime folder and freefall-windows.exe beside the desktop executable.
2. Click **Run demo**. The example uses a simulated screen, simulated input and scripted output. It does not need an API key. Entering an arbitrary task in demo mode can still return the same example.
3. Click **Offline demo** or the gear. For simple offline tasks, choose **Local commands**. For flexible language and visual reasoning, choose OpenAI, Anthropic, Google Gemini, OpenRouter, Ollama or LM Studio. Replace the suggested ID with a vision-capable model that your account or server actually serves. Hosted models need their own API key and may incur charges. A ChatGPT subscription alone is insufficient. Local servers use localhost on port 11434 for Ollama or 1234 for LM Studio.
4. Open a nonsensitive app, click refresh, and select its process. The number is the process ID. Private sharing can include all visible windows belonging to that process. If another instance is in front, bring the selected instance forward and refresh. Windows Terminal is excluded. Primary screen shares the entire main display including other applications.
5. Start with **Dry run** and a request like “Find the Name field and show me the steps to fill it.” Review the sharing dialog. Real sessions can send screen images, accessible text and your prompt to your chosen provider even during preview. Avoid sensitive windows. Password values are filtered from accessibility data, but visible secrets can still appear in pixels.
6. **Guide** explains without input. Suggested points on the primary display can show temporary arrows. **Background** can type and activate controls without moving your mouse. It requires one selected app and explicit permission for each task. When the safety gate requests confirmation, check the action and visible fields against the app. Choose Allow once, Decline or Stop task. A changed screen or an expired review requires a fresh request. Test in disposable documents. The gate cannot guarantee every model action is safe.

## The floating companion

Click **Open companion** or press **Ctrl + Space** to bring up the orb. Hover over the button to see the active shortcut. If another program has claimed it, Freefall tries Ctrl + Shift + Space and then Alt + Shift + Space. The tray menu works even if all three are in use.

- Drag the orb toward a top corner to dock it. Click it or the chevron to collapse and expand. Use the square to stop, X to minimize when idle and the pop-out icon to return to the main window.
- Press Enter to submit. Ctrl + D or the microphone button toggles local dictation. The microphone stops after 45 seconds at most. Review the draft before submitting.
- Expand a running task to type a correction. Enter stops the old task before requesting fresh approval. A stopped task may already have made changes. Freefall never rolls those changes back automatically.
- Model sessions can include recent requests and short results for up to ten minutes on the same provider, model and target. Scope changes, Settings, the plus button and Clear reset this in-memory context. The model may receive these notes and your optional custom instructions. Keep secrets out of both.
- Say or type “clear drawings” and submit to dismiss arrows. Guide can display several named pointers at once on the primary display. Labels expire after 12 seconds.

## Local commands

Choose Local commands, save, and pick one running app. This mode requires no model, key or network. It uses the app’s accessibility labels and Freefall’s built-in command grammar. Try “show me Cancel”, “where is Name” or “scroll down” in Dry run first. To activate a named button, select Background and request “click OK” in a disposable test window. Only approve if that is the action you want. Ambiguous or unsupported named controls are refused. Windows applications differ in how they expose controls and accept background actions. For general language requests use a vision model.

## Hands-free requests

Open the companion, select one app, choose Guide or Dry run and click **Hands-free**. Review the provider and sharing details. Say “Freefall, show me Name” and wait for the reply before the next request. Background requires an extra review for each task. The session expires after ten minutes. **Mute** closes speech input and leaves typing available. **End** stops the task and microphone. Hiding the companion, leaving it for the dashboard, losing the target, locking the PC or a failed session ends listening. Starting again requires a new opt-in.

Windows English speech recognition runs locally. The provider gets accepted requests and the selected app’s screen and controls. Hosting charges can apply. No microphone audio goes to the provider. While speaking, a stable named-control request can show a local accessibility preview. Only a final request can start a worker. Playback on the default output suppresses new spoken requests. “Freefall stop” and “Freefall mute” remain available. Anyone within earshot can use the wake phrase. Use push-to-talk around other voices or audio playing on another device.

## Pause and resume

Click **Pause** during Background, or click, scroll or type directly in the target app. The worker exits, dropping queued input and stopping screen sharing. **Resume** requests fresh approval and starts again with the same process identity, current screen and recent acknowledged steps. Review any changes that happened before the pause. A model can still repeat a step. **Stop** discards the paused request. Already completed changes stay in place.

## Controls

- Ctrl + Enter runs your request. Press Stop, use the tray menu, or press Esc twice during a real task. The Esc shortcut can fail while an elevated window has focus. Use Stop in that case.
- Hold the shortcut shown by the mic (Ctrl + Alt + Space, with V or F as fallback keys) or hold the dashboard mic button to dictate using the installed Windows desktop speech recognizer. Release, check the text, then run it. Windows needs a supported speech language and microphone access. Change the shortcut, enable local spoken replies, or opt into sign-in launch in Settings.
- Minimize hides the window in the tray. Double-click the tray icon to reopen. Close the main window or choose Exit to quit.
- Settings and keys are encrypted with Windows user data protection in %LOCALAPPDATA%\FreefallPC\settings.dat. To forget a provider key, clear it and save. To reset all settings, turn off sign-in launch, exit, and remove that file. The installer leaves preferences in place. Each task starts a new session and the activity feed is held in memory.

## Updates

Settings, Updates shows the version you have. Freefall checks for a newer version only when you press Check for updates, or once a day if you turn on "Check for updates once a day" (off by default). It reads only this project's releases on GitHub (github.com/nadkilani/freefall-pc).

This build trusts no update key yet, so a check says "Updates are not set up in this build", sends nothing and offers nothing. Get new versions from the releases page until a signed release says otherwise.

What a check sends, exactly: one HTTPS GET to api.github.com for `/repos/nadkilani/freefall-pc/releases?per_page=20` with three headers, `Host`, `Accept` and `User-Agent: Freefall-update-check`. No cookies, no sign-in, no body, no identifier, no settings and not your version. If a newer release is listed, two more GETs with the same headers fetch its manifest and signature from github.com, which redirects to GitHub's download host. GitHub sees your IP address and the secure connection names the host, as with any web request. Nothing else is sent and nothing is stored except, with the daily check on, the time of the last check in %LOCALAPPDATA%\FreefallPC\update-check.txt.

An update is offered only when its manifest is signed by the key built into Freefall, its version is newer than yours (never the same, never older) and its installer is no larger than 1 GiB. Nothing downloads until you press Install with the version on it. The installer is kept only when its size and SHA-256 match the signed manifest, in %LOCALAPPDATA%\FreefallPC\updates. Freefall checks it again, holds it so it cannot change, opens Windows Installer with its own window, and closes so the installer can replace it. Start Freefall again from the Start menu when the installer is done. Settings stay in place.

## Offline speech

Windows speech is the default and needs no download. For dictation that does not depend on an installed Windows speech language, open Settings, Speech to text, choose Parakeet v3, and press the download button. The button shows the size (639 MB) and the host (huggingface.co). Freefall downloads 4 files of the English Parakeet v3 model, pinned to one revision, into %LOCALAPPDATA%\FreefallPC\models. Each file is checked against a SHA-256 digest written in Freefall's source, when it is saved and again before every load. A file that does not match is deleted, and Settings says so. Transcription runs on this PC with no network connection; your recording is held in memory only. Delete model removes the files. Offline speech needs the Microsoft Visual C++ Redistributable (x64); if it is missing, Settings says so before anything is downloaded.

## Limits

This edition keeps unrestricted Drive disabled. It supports brief pointer highlights on display 1. Full drawing tools, persistent conversations and provider streaming audio are outside this build. App compatibility depends on Windows capture, permissions, UI Automation and monitor layout. Never run as administrator just to control another window. Hosted models, physical microphone input and mixed-DPI layouts require separate verification.

## Developer rebuild

Use PowerShell 7 in the checkout root, Git, Python 3.11+ with pip, a recent Rust MSVC toolchain, Visual Studio C++ Build Tools, a Windows SDK and .NET Framework 4.8. The scripts also recognize project-local Rust in .tools. The first build downloads pinned Python, wheels and WiX. Run these commands in order.

    ./pc/engine.ps1
    ./pc/ui.ps1
    ./pc/package.ps1
    ./pc/verify.ps1 -Fixture

The output is under dist. The installer is per user. For another local build with the same MSI version, uninstall the old one first. Check SHA256SUMS.txt against Get-FileHash for file integrity. Omit -Fixture to skip the temporary window test. On a PC with English Windows speech installed, run FreefallPC.exe --check-voice from a writable test folder to transcribe synthetic speech into voice-check.txt without activating a microphone. Run FreefallPC.exe --check-live to test addressed speech, playback suppression, muted typing and late partial results with synthetic input. This test requires a default Windows audio output. The screen benchmark accepts two native executable paths, for example, runtime/python.exe -I -B pc/bench_screen.py OLD.exe NEW.exe from an appropriately staged checkout.

Foreground input remains unavailable in normal packages. Only development builds with the Rust feature fixture-gestures and the UI switch -GestureTest can request a move, left click or drag in freefall-fixture. Keep this test confined to a disposable isolated desktop. Verify loss of focus, cancellation, emergency stop, interruption, secure UI rejection and worker termination before considering broader access.
