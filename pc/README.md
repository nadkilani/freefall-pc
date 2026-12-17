# Freefall PC • 0.3.0 • Windows 11 x64

This is a local Windows build based on Freefall 4ddb9ab. It is unsigned. Use the build you trust and keep Windows protections enabled.

## First run

1. Start FreefallPC.exe from the unpacked portable folder, or install FreefallPC-Setup-x64.msi and open Freefall PC from Start. Keep the runtime folder and freefall-windows.exe beside the desktop executable.
2. Click **Run demo**. The example uses a simulated screen, simulated input and scripted output. It does not need an API key. Entering an arbitrary task in demo mode can still return the same example.
3. Click **Offline demo** or the gear. For simple offline tasks, choose **Local commands**. For flexible language and visual reasoning, choose OpenAI, Anthropic, Google Gemini, OpenRouter, DeepSeek, Vercel AI Gateway, Ollama, LM Studio, a custom server or your ChatGPT plan (see Models and services). Replace the suggested ID with a vision-capable model that your account or server actually serves. Hosted models need their own API key and may incur charges. Local servers use localhost on port 11434 for Ollama or 1234 for LM Studio.
4. Open a nonsensitive app, click refresh, and select its process. The number is the process ID. Private sharing can include all visible windows belonging to that process. If another instance is in front, bring the selected instance forward and refresh. Windows Terminal is excluded. Primary screen shares the entire main display including other applications.
5. Start with **Dry run** and a request like “Find the Name field and show me the steps to fill it.” Review the sharing dialog. Real sessions can send screen images, accessible text and your prompt to your chosen provider even during preview. Avoid sensitive windows. Password values are filtered from accessibility data, but visible secrets can still appear in pixels.
6. **Guide** explains without input. Suggested points on the primary display can show temporary arrows. **Background** can type and activate controls without moving your mouse. It requires one selected app and explicit permission for each task. The safety gate declines steps needing further confirmation. Test in disposable documents. The gate cannot guarantee every model action is safe.

## Models and services

- **Choose a model** lists suggested IDs marked not checked. For OpenRouter and Vercel AI Gateway it can also load the provider's public model list, only when you ask. That request sends no key, task or screen, and the list is saved with its date for offline use. A model is marked tested with Freefall only after someone has run a task with it. No model has that mark in this build.
- **Custom server** takes an OpenAI-compatible address: https://, or http:// on this PC only. A key is saved for the address it was entered with. If the address changes, enter the key again. Keys are never sent to another host, and redirects are not followed.
- **Model speed** set to Fast asks Claude models that document the setting to think less. Other models run at their default. It does not change how fast Freefall clicks or types.
- **Step checks by** chooses who checks each step and whether the task is done. The offline check is the default. A model can only make Freefall ask you more often, never less. A model on another service receives your task and screenshots, and the sharing dialog names its host before the task starts.
- **Pointer server** is optional and is used only when you share one app. Use wss://, or ws:// on this PC. It receives images of that app only.
- **ChatGPT plan (Codex CLI)** uses the Codex CLI you installed and signed in to with `codex login`. Freefall never installs, updates or downloads it and never reads its sign-in. It runs only codex.exe from its usual folders or an absolute PATH folder, and only when no other account can change the file or its folders. Codex runs with its shell, web and other tools turned off. Every line it returns goes through the same safety gate and mode limits, and any other tool stops the step. Use **Check sign-in** in Settings to see whether Codex was found and how it is signed in.

## The floating companion

Click **Open companion** or press **Ctrl + Space** to bring up the orb. Hover over the button to see the active shortcut. If another program has claimed it, Freefall tries Ctrl + Shift + Space and then Alt + Shift + Space. The tray menu works even if all three are in use.

- Drag the orb toward a top corner to dock it. Click it or the chevron to collapse and expand. Use the square to stop, X to minimize when idle and the pop-out icon to return to the main window.
- Press Enter to submit. Ctrl + D or the microphone button toggles local dictation. The microphone stops after 45 seconds at most. Review the draft before submitting.
- Expand a running task to type a correction. Enter stops the old task before requesting fresh approval. A stopped task may already have made changes. Freefall never rolls those changes back automatically.
- Model sessions can include recent requests and short results for up to ten minutes on the same provider, model and target. Scope changes, Settings, the plus button and Clear reset this in-memory context. The model may receive these notes and your optional custom instructions. Keep secrets out of both.
- Say or type “clear drawings” and submit to dismiss arrows. Guide can display several named pointers at once on the primary display. Labels expire after 12 seconds.

## Local commands

Choose Local commands, save, and pick one running app. This mode requires no model, key or network. It uses the app’s accessibility labels and Freefall’s built-in command grammar. Try “show me Cancel”, “where is Name” or “scroll down” in Dry run first. To activate a named button, select Background and request “click OK” in a disposable test window. Only approve if that is the action you want. Ambiguous or unsupported named controls are refused. Windows applications differ in how they expose controls and accept background actions. For general language requests use a vision model.

## Controls

- Ctrl + Enter runs your request. Press Stop, use the tray menu, or press Esc twice during a real task. The Esc shortcut can fail while an elevated window has focus. Use Stop in that case.
- Hold the shortcut shown by the mic (Ctrl + Alt + Space, with V or F as fallback keys) or hold the dashboard mic button to dictate using the installed Windows desktop speech recognizer. Release, check the text, then run it. Windows needs a supported speech language and microphone access. Change the shortcut, enable local spoken replies, or opt into sign-in launch in Settings.
- Minimize hides the window in the tray. Double-click the tray icon to reopen. Close the main window or choose Exit to quit.
- Settings and keys are encrypted with Windows user data protection in %LOCALAPPDATA%\FreefallPC\settings.dat. To forget a provider key, clear it and save. To reset all settings, turn off sign-in launch, exit, and remove that file. The installer leaves preferences in place. Each task starts a new session and the activity feed is held in memory.

## Limits

This edition keeps unrestricted Drive disabled. It supports brief pointer highlights on display 1. Full drawing tools, persistent conversations and continuous Live audio are outside this build. App compatibility depends on Windows capture, permissions, UI Automation and monitor layout. Never run as administrator just to control another window. Hosted models, physical microphone input and mixed-DPI layouts require separate verification.

## Developer rebuild

Use PowerShell 7 in the checkout root, Git, Python 3.11+ with pip, a recent Rust MSVC toolchain, Visual Studio C++ Build Tools, a Windows SDK and .NET Framework 4.8. The scripts also recognize project-local Rust in .tools. The first build downloads pinned Python, wheels and WiX. Run these commands in order.

    ./pc/engine.ps1
    ./pc/ui.ps1
    ./pc/package.ps1
    ./pc/verify.ps1 -Fixture

The output is under dist. The installer is per user. For another local build with the same MSI version, uninstall the old one first. Check SHA256SUMS.txt against Get-FileHash for file integrity. Omit -Fixture to skip the temporary window test. On a PC with English Windows speech installed, run FreefallPC.exe --check-voice from a writable test folder to transcribe synthetic speech into voice-check.txt without activating a microphone. See PLAN.md for the release gates.
