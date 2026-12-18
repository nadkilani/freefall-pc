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

## Sort in Excel and format in Word by voice

[![Four spoken commands open Excel’s Data tab, sort the orders and update the chart, then make a Word heading bold and centered.](pc/media/voice-office.gif)](https://raw.githubusercontent.com/nadkilani/jump-master/e3ace6b5a60b7d8ca03aede265fe0c6e6b5f3624/pc/media/voice-office.mp4)

[**27-second demo with sound**](https://raw.githubusercontent.com/nadkilani/jump-master/e3ace6b5a60b7d8ca03aede265fe0c6e6b5f3624/pc/media/voice-office.mp4) · [Original timing, 45 seconds](https://raw.githubusercontent.com/nadkilani/jump-master/e3ace6b5a60b7d8ca03aede265fe0c6e6b5f3624/pc/media/voice-realtime.mp4) · [Repeat the commands and see test results](docs/windows/office-demo.md)

Jump Master v0.5.6 recognized generated speech locally and operated the actual Windows apps. A test harness supplied audio directly to Parakeet and chose each app in advance. The workbook, chart and report were prepared beforehand. The short cut trims waits.

**No Office installed?** [Watch the practice demo](pc/media/windows-demo.gif) or [try the same steps](docs/windows/getting-started.md#repeat-the-video). Add a star, then decline a simulated send and check that the receipt stays unchanged.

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
