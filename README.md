# Jump Master · Voice control for Windows 11

**An open-source Skydive alternative for Windows.** Ask Jump Master to show you a button, talk you through a task or operate your PC. Start offline with a practice window, or connect Gemini Live or OpenAI Realtime for conversation.

<!-- windows-downloads:start -->
## Windows 11 x64 · Latest preview v0.5.6

**Jump Master is still in preview.** GitHub’s “Latest” badge points to [Freefall PC v0.4.0](https://github.com/nadkilani/jump-master/releases/tag/v0.4.0), an older preview under the previous name. For Jump Master, use the versioned downloads below.

[**Windows installer · MSI**](https://github.com/nadkilani/jump-master/releases/download/v0.5.6/JumpMaster-Setup-x64.msi) · [**Portable ZIP**](https://github.com/nadkilani/jump-master/releases/download/v0.5.6/JumpMaster-Portable-x64.zip) · [Checksums](https://github.com/nadkilani/jump-master/releases/download/v0.5.6/SHA256SUMS.txt) · [Release notes](https://github.com/nadkilani/jump-master/releases/tag/v0.5.6)

> [!WARNING]
> **v0.5.6 is an unsigned preview for Windows 11 x64.** [Check the download](docs/windows/getting-started.md) and try it on disposable work first. Drive can use your real mouse and keyboard. Press **Esc twice** to stop.
<!-- windows-downloads:end -->

[Get started](docs/windows/getting-started.md) · [Voice commands](docs/windows/voice-commands.md) · [Models](docs/windows/supported-models.md) · [Privacy](docs/windows/privacy.md) · [Troubleshooting](docs/windows/troubleshooting.md) · [Full guide](pc/README.md)

## Watch Jump Master control a Windows app

![Jump Master adds a star in a practice window. The user declines Send, and the receipt stays unchanged.](pc/media/windows-demo.gif)

[**Download the 27-second demo with sound**](https://raw.githubusercontent.com/nadkilani/jump-master/2ef5c096c23e27312c8b8b4d4f63cc1657f67188/pc/media/windows-demo.mp4) · [MP4 in this repo](pc/media/windows-demo.mp4) · [Still image](pc/media/windows-demo.png) · [Repeat the steps](docs/windows/getting-started.md#repeat-the-video)

In this scripted recording of v0.5.6, Jump Master uses Local commands to click **Add star** in a separate practice app. When asked to click **Send**, it stops for approval. Choosing **Decline** leaves the practice receipt unchanged. The demo uses no API key. Both windows were recorded in the same session and shown side by side with added highlights and sound effects.

## Try it without a key

1. Choose **Run the demo first** for a simulated task.
2. Choose **Try real controls** to switch to Local commands and Guide. In the practice window, try “Show me Add star.” Guide points. You decide what to click.
3. Or open **Workspace** and choose **Try a sample brief**. Check the total, review the suggested correction, then run **Team → Offline tools → Run team**.

![A sample brief corrected from 210 to 200 and split into an outline, actions and risks](pc/media/workspace.gif)

[Watch the 30-second walkthrough](pc/media/workspace.mp4) · Scripted Windows session with sample data and edited timing.

## What you can ask

![Jump Master during a Live session showing the request, reply and two steps with End and Mute controls](pc/screenshots/home-live.png)

- "Open Notepad and write a shopping list for pancakes." Jump Master opens the app and types.
- "Make the title bold and centre it." It clicks the buttons with the real pointer.
- "Where do I change the page margins?" It puts a labelled arrow on the control and tells you.
- "Show me the steps to export this as a PDF." It lists the steps and touches nothing.

You can type a request too. Press **Ctrl + Space** to open the small companion window, type and press Enter.

## How much it may do

| Mode | What happens |
|---|---|
| **Drive** | Uses the real pointer and keyboard, on the whole desktop or inside one app. This is the mode a new install starts in. |
| **Background** | Acts inside one app you pick and leaves your pointer alone. |
| **Guide** | Explains or points with arrows, circles, boxes and numbered steps. It touches nothing. |
| **Dry run** | Lists the steps it would take. It touches nothing. |

[Compare modes and data sharing](docs/windows/privacy.md) before you start Live.

## How fast it is

Gemini Live chose correctly on **269 of 300 trials** with recorded speech and simulated screens in the v0.5.6 scorecard. It failed all ten requests to wait for a dialog. These results measure model decisions. Real microphone-to-click performance is still an [open test](https://github.com/nadkilani/jump-master/issues/65).

[Benchmarks](docs/windows/benchmarks.md) · [How it compares with OpenAI Skydive](docs/windows/comparisons.md) · [Roadmap](docs/windows/roadmap.md) · [Changelog](CHANGELOG.md)

## Build and contribute

[Architecture](docs/windows/architecture.md) · [Build from source](pc/README.md#developer-rebuild) · [Contribute](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE)

Jump Master was formerly Freefall PC. This independent Windows edition builds on [Freefall](https://github.com/walidboulanouar/freefall/tree/4ddb9ab5ba59b7576f63ae4d8a7423344bd25bee). It has no affiliation with OpenAI. See the [upstream guide](README.upstream.md) for Mac and command-line clients.
