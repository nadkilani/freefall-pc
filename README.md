# Freefall PC

A Windows 11 x64 assistant for asking questions about the screen, pointing out controls and running tasks inside a selected app. This independent Windows edition builds on [Freefall](https://github.com/walidboulanouar/freefall/tree/4ddb9ab5ba59b7576f63ae4d8a7423344bd25bee). It is unaffiliated with OpenAI.

[Download the Windows preview](https://github.com/nadkilani/freefall-pc/releases/latest) · [Setup and controls](pc/README.md) · [Development plan](PLAN.md) · [MIT license](LICENSE)

![The Freefall companion with a text field and microphone](pc/screenshots/companion.png)

## Run your first task

1. Download the portable ZIP and extract it before opening **FreefallPC.exe**. Alternatively install the per-user MSI and open **Freefall PC** from Start. This preview is unsigned.
2. Click **Run demo**. A simulated task previews typing and clicking without capturing the desktop or contacting a provider.
3. Open the companion with **Ctrl + Space** or the dashboard button. Type **scroll down** and press Enter. Try **Ctrl + D** to switch dictation on and off. Review your draft before submitting.
4. Choose **Local commands** to point out or activate a uniquely named control in a real app without a key. For general requests, configure a vision model from OpenAI, Anthropic, Gemini, OpenRouter, Ollama or LM Studio.

## Choose what the assistant can do

| Mode | Behavior |
| --- | --- |
| Dry run | Displays proposed steps without posting input |
| Guide | Replies with explanations and temporary labeled arrows |
| Background | Acts inside one approved app using Windows UI Automation and targeted input |

Even read-only modes can share screenshots and control text when a real provider is selected. Start with a nonsensitive window. Use the square Stop button or double Esc during a task. Use Stop when an elevated window has focus. Unrestricted Drive stays disabled. Sensitive steps can request one-time approval. Background pauses when you interact directly with the selected app. Resume starts from a fresh screen and asks permission again.

In the companion, choose one running app and **Hands-free** to try local English speech recognition. Start with “Freefall, show me Name” in Guide. Use **Mute** to switch to typing, or **End** to disconnect. Read [the sharing and microphone details](pc/README.md#hands-free-requests) before enabling it.

![Freefall PC dashboard and safe first-run demo](pc/screenshots/home.png)

## Source and tests

The WPF interface and packaging live in [pc](pc). A short-lived Python worker connects to the native Rust client using an authenticated loopback session. Each task starts with a fresh client. Short follow-up context is held in memory and scoped to the selected model and target. Settings and API keys use Windows user data protection.

See the [build prerequisites and PowerShell commands](pc/README.md#developer-rebuild). The optional fixture suite opens a disposable window, exercises private screen capture and controls, and checks that its password value never appears in the mock model request. Offline checks also cover the packaged application, simulated requests, cancellation and restart.

The [original project documentation](README.upstream.md) covers the upstream Mac and command-line clients. Its GitHub automation is archived in `upstream-github` so this repo does not run the upstream publishing jobs. This fork retains the original license and Git history.
