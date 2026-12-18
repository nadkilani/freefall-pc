# Jump Master · Talk to your Windows PC and watch it do the work

**Say what you want. Jump Master sees your screen, moves the pointer, types, and answers out loud.**

Jump Master (formerly Freefall PC) is an open-source alternative to OpenAI Skydive for Windows 11 x64. OpenAI's Skydive runs on the Mac inside ChatGPT Pro. Jump Master runs on Windows with your own Gemini or OpenAI key. This independent Windows edition builds on [Freefall](https://github.com/walidboulanouar/freefall/tree/4ddb9ab5ba59b7576f63ae4d8a7423344bd25bee). It has no affiliation with OpenAI.

<!-- windows-downloads:start -->
## Latest Windows release · v0.5.7

[**Windows installer · MSI**](https://github.com/nadkilani/jump-master/releases/download/v0.5.7/JumpMaster-Setup-x64.msi) · [**Portable ZIP**](https://github.com/nadkilani/jump-master/releases/download/v0.5.7/JumpMaster-Portable-x64.zip) · [Checksums](https://github.com/nadkilani/jump-master/releases/download/v0.5.7/SHA256SUMS.txt) · [Release notes](https://github.com/nadkilani/jump-master/releases/tag/v0.5.7)

> [!WARNING]
> **The Windows 11 x64 packages are unsigned.** [Verify the download](docs/windows/getting-started.md) and try disposable work first. Drive can use your real mouse and keyboard. Press **Esc twice** to stop. [Known limitations](https://github.com/nadkilani/jump-master/issues/65)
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

![Jump Master during a Live session: it shows what you said, what it answered and the two steps it took, with End and Mute buttons](pc/screenshots/home-live.png)

[Set up in five minutes](#set-up-in-five-minutes) · [What you can ask](#what-you-can-ask) · [How fast it is](#how-fast-it-is) · [Compared with OpenAI Skydive](#how-it-compares-with-openai-skydive) · [Full guide](pc/README.md) · [Build from source](pc/README.md#developer-rebuild) · [MIT license](LICENSE)

## Set up in five minutes

You need a PC with Windows 11 (64-bit) and a microphone. Live voice needs a Gemini or OpenAI API key. Everything else can be tried with no key and no account.

1. **Download it.** Open the [v0.5.7 release](https://github.com/nadkilani/jump-master/releases/tag/v0.5.7) and download `JumpMaster-Setup-x64.msi`. Open the file, then open **Jump Master** from the Start menu. If you had Freefall PC, the installer upgrades it and keeps your settings and keys. If you would rather not install anything, download `JumpMaster-Portable-x64.zip`, right-click it, choose **Extract All**, and open `JumpMaster.exe` in the new folder.
2. **Get past the Windows warning.** The release is not signed, so Windows may show a blue box that says "Windows protected your PC". Choose **More info**, then **Run anyway**. Do this only for a file you downloaded from the link above.
3. **Run the demo.** Click **Run the demo first** on the home screen. It plays a practice task on a pretend screen. It does not look at your screen and it does not use the internet.
4. **Add a key for Live voice.** Create a Gemini API key in [Google AI Studio](https://aistudio.google.com/apikey), or an OpenAI API key. Click the gear, open **Live voice** and paste the key. Jump Master stores it encrypted on your PC. A ChatGPT Plus or Pro subscription does not include an API key.
5. **Click Start Live and talk.** Say "open Notepad and write a shopping list for pancakes". Jump Master tells you once what it will share and with which service, then it starts. It keeps listening until you click **End**.
6. **Stop whenever you like.** Press **Esc** twice, or click the square Stop button. Moving your own mouse or typing stops the step that is running.

<details>
<summary>Check the downloaded file before opening it</summary>

Save the installer or archive and `SHA256SUMS.txt` from the same release in one folder. Open PowerShell there and run the matching command.

```powershell
Get-FileHash -Algorithm SHA256 .\JumpMaster-Setup-x64.msi
Get-FileHash -Algorithm SHA256 .\JumpMaster-Portable-x64.zip
```

Compare the full hash with the entry for that filename. Stop if they differ. A matching checksum checks the downloaded bytes. It does not authenticate the publisher.

</details>

## What you can ask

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

Jump Master asks before sending a message, deleting something, paying, or typing into a password field. You choose Allow once, Decline or Stop.

Settings has a **Full access** section for people who want the fewest interruptions. It can start Jump Master as administrator without a prompt, show Windows permission prompts where Jump Master can see them, keep the PC awake during a task, and start with Windows.

## Which model does the thinking

| What you want | Choose | What happens |
|---|---|---|
| Talk to it and have it act | Live voice with Gemini Live or OpenAI Realtime | The service hears your voice, sees what you share and answers aloud. You pay the provider for what you use. |
| Type requests to a hosted model | OpenAI, Anthropic, Gemini, OpenRouter, DeepSeek, Vercel AI Gateway or any OpenAI-format server | The provider receives your request, screenshots and control text. |
| Keep everything on your PC | Ollama or LM Studio | A local vision model receives the request and the screen. Nothing leaves your PC. |
| Find a named button with no model | Local commands | Windows reads the app's controls locally. No model and no cloud request. |
| See a safe example | Offline demo | A simulated screen and a fixed script. |

## How fast it is

We timed our Live code against the real Gemini Live service on 17 December 2026. The test ran on a cloud machine with a simulated screen. It played a recorded spoken request and measured from the end of the speech to the finished click.

| Request | Median time | Runs |
|---|---|---|
| "Click Press me" | 0.83 seconds | 30, the right control every time |
| Type a word, then click a button | 1.05 to 1.09 seconds | included in the 30 |
| The same click when the app gives no list of its controls | 2.1 to 2.2 seconds | included in the 30 |

Jump Master sends the model a short numbered list of what is on screen alongside the picture. The model answers with a number and Jump Master presses that control at once. Without the list, a second model has to find the control in the picture, and that costs about one more second.

Starting is quick too. On GitHub's Windows test machine, with a stand-in for the Live service, Live was on 30 milliseconds after the press and the first picture of the screen reached the model at 82 milliseconds (medians of 5 runs, 17 December 2026). Jump Master keeps a worker loaded in the background to get that. Without it the same start took 375 and 428 milliseconds. Connecting to the real Gemini service added about 0.35 seconds in our cloud test.

We also ran Live's acting path against real apps on GitHub's Windows test machine on 17 December 2026. A script stood in for the model, and everything after the model was real: the screen list, the pointer and the keyboard.

| App | What it did | Time |
|---|---|---|
| Google Chrome, a local web page | Clicked a button on the page after the model asked | 21 milliseconds |
| Google Chrome | The screen list showed the result of that click | 0.14 seconds later |
| Microsoft Edge, the same page | Clicked the button | 19 milliseconds |
| Firefox, the same page | Clicked the button | 21 milliseconds |
| Firefox | The screen list showed the result of that click | 4.6 seconds later |
| Notepad | Opened it by name | 0.50 seconds |
| File Explorer | Clicked a file in a folder | 28 milliseconds |
| Paint | Clicked a toolbar button | 31 milliseconds |
| Run dialog | Typed a path into the box | 0.22 seconds |

In all three browsers the page's button, text box and tick box appeared in the screen list, so the model can press them by number. Each row is one run.

An app that starts for the first time on a fresh machine takes longer to show up in the list. On the test machine File Explorer's files were listed 4 to 13 seconds after its first folder opened, and the Settings menu after 2 to 6 seconds. The second time, File Explorer took 0.7 seconds, Settings 1.3 seconds and Paint 0.4 seconds. Until a window is listed the model has only the picture to go on. Firefox was also slow to report changes.

We then gave those real screen lists to the real Gemini Live model with spoken requests such as "click Submit" and "tick the box". It chose the right control in 50 of 55 tries, and its first action came 0.70 to 0.99 seconds after the speech ended. The five misses were one request, "open the link" on a browser page, where it chose the address bar or one of the browser's own buttons every time.

Since 18 December 2026 every release is scored on the same 30 short spoken requests, ten tries each, against the real Gemini Live service. Version 0.5.6 got 269 of 300 right. Version 0.5.7 got 295 of 300, with most first actions 0.9 to 1.0 seconds after the speech ended. "Click OK when the dialog shows up" went from 0 of 10 to 10 of 10, "save this" from 4 to 9, and "open the link" in Firefox from 6 to 10. The screen in this test is simulated from lists saved from real apps, so it measures what the model chooses and how fast, and it does not measure a real PC. The full table is at the top of the [Windows release history](pc/RELEASE_NOTES.md).

Nobody has timed the whole chain, from a voice to a click, on a real Windows PC yet. The driver and the raw results for the Gemini test are on the [`bench/live`](https://github.com/nadkilani/jump-master/tree/bench/live) branch.

## How it compares with OpenAI Skydive

OpenAI released [Skydive](https://openai.com/index/meet-skydive/) on 14 December 2026. It does the same kind of job from inside the ChatGPT app for Mac.

| | OpenAI Skydive | Jump Master 0.5.7 |
| --- | --- | --- |
| Computer | Mac with macOS 26 or later. OpenAI says Windows is coming "soon". | Windows 11, 64-bit. |
| What you pay | A ChatGPT Pro or Business Premium plan. ChatGPT Plus does not include it. | The app is free. A hosted model bills you for what you use. A model on your own PC costs nothing. |
| Where you can get it | Pro plans exclude the European Economic Area, the United Kingdom and Switzerland. | Anywhere. |
| How much you can use it | It shares your plan's weekly allowance. OpenAI gives about 5 hours a week on Pro 100 and 25 hours on Pro 500 if you spend the whole allowance on Skydive. | The app sets no allowance and a Live session has no time limit. You can set your own limit on requests or minutes. |
| Which model | OpenAI's GPT-6 family. | Gemini Live or OpenAI Realtime for Live voice. For typed requests, OpenAI, Anthropic, Gemini, OpenRouter, DeepSeek, a model on your own PC, or no model at all. |
| Speed | It watches the screen as live video. OpenAI says it reacts 17 to 26 times faster than ChatGPT's earlier computer use. OpenAI gives no time in seconds. | A spoken request to a finished click took a median of 0.83 seconds in our test with Gemini Live. See [How fast it is](#how-fast-it-is) for the conditions. |
| What it can touch | Your desktop and your apps, with its own cursor. | The whole desktop or one app, with the real pointer and keyboard. It can open an app, a folder or a link you name. |
| Showing you how | It draws simple visuals and annotates apps. | Arrows, circles, boxes, numbered steps and answer cards you can pin beside the app. |
| Voice | You speak naturally and the sound goes straight to the model. It often starts working while you are still talking. | The same with Live voice. It answers aloud and you can talk over it when you wear headphones. |
| What leaves your computer | A live video of your screen, and your voice. OpenAI says it does not keep the video or audio and does not train on Skydive data. | With Live voice, your voice and pictures of what you share go to the service you chose. Password fields are blacked out where the app marks them. Nothing is sent with Local commands or a model on your own PC. The app has no account and collects no usage data. |
| Before a risky step | It asks for your review before actions such as sending a message or deleting files. | It asks before sending, deleting, paying or entering a password. |
| Stopping it | Stop button, or Esc twice. | Stop button, or Esc twice. |
| If you start using the PC yourself | Moving the mouse or typing can pause it. | Your mouse or keyboard stops the step that is running and the session goes on. |
| Reading or changing the code | No. | Yes. The code is here under the MIT license. |
| Who makes it | OpenAI. | One developer, as a pre-release. The installer is not signed yet. |

The Skydive column comes from OpenAI's [announcement](https://openai.com/index/meet-skydive/) and its [help article](https://help.openai.com/en/articles/20001745-using-skydive-on-your-mac), read on 17 December 2026. OpenAI may have changed the product since then.

Skydive is a finished product from a large team and it has been used by real people. Jump Master 0.5.7 has passed automated tests only. If you have a Mac and a ChatGPT Pro plan, use Skydive. Jump Master is for people on Windows, for people who want to pick the model or pay only for what they use, and for people who want to read and change the code.

## What leaves your PC

With a hosted model, Jump Master sends pictures of what you share, the text of its buttons and fields, and your request to that provider. This happens in every mode, including Dry run and Guide. With Live voice, the sound of your voice goes to the Live service too. The provider's own terms decide what it keeps.

Jump Master removes what is typed in password fields from the control text and blacks those fields out in the pictures, in apps that mark them as password fields. A password that is visible anywhere else on screen can still appear in a picture. You can list apps that Jump Master must never share.

Your API keys and settings are stored encrypted on your PC. Jump Master keeps no history of your tasks on disk.

## What it cannot do yet

- Nobody has tried Live voice or Drive by hand on a real PC yet ([#65](https://github.com/nadkilani/jump-master/issues/65) lists what to try).
- The installer is not signed. The update check is built and stays switched off until releases are signed ([#35](https://github.com/nadkilani/jump-master/issues/35)).
- A pause of close to a second in the middle of a sentence can still make Gemini Live act on the first half. Setting **Pause before acting** to Patient covers that and adds about half a second to every request.
- Live can wait for one thing to appear and then act on it ("click OK when the dialog shows up"), for 30 seconds by default and two minutes at most. It cannot yet watch for anything else, such as a download finishing or a page changing, and it does not start acting before you finish the sentence.
- With speakers, Jump Master may not hear you while it is speaking. Headphones let you talk over it.
- Speech and the built-in commands work in English only.
- Some Windows apps do not tell Windows what their buttons are. Jump Master is slower and less sure in those apps.
- It counts requests, tokens and screenshots and shows no cost.

No check can catch every mistake a model makes. Try Drive on a copy of your work before you trust it with the original.

## More in the full guide

[Benchmarks](docs/windows/benchmarks.md) · [How it compares with OpenAI Skydive](docs/windows/comparisons.md) · [Roadmap](docs/windows/roadmap.md) · [Changelog](CHANGELOG.md) · [Architecture](docs/windows/architecture.md)

The [full guide](pc/README.md) covers every control and setting. It includes hands-free requests with the wake word "Jump Master", routines you can save and run again, notes that apply to one app, a search for a moment in a video, carrying items from one app to another, a task report you can save, and letting other programs on your PC ask Jump Master for tasks through MCP.

The **Workspace** button opens an optional place for project notes. Notes are encrypted for your Windows account and stay on your PC. You can search them, restore an older version, teach a reusable edit, and run three text jobs side by side offline or with a model on your own PC. See [the Workspace section](pc/README.md#jump-master-workspace-preview) of the full guide.

## How this Windows edition works

The [WPF app](pc) starts a Python worker that connects to the [native Rust client](clients/windows) over authenticated loopback. Windows user data protection encrypts saved settings and API keys.

- [Build and test on Windows](pc/README.md#developer-rebuild) with a disposable window, synthetic speech and an offline demo. [pc/ARCHITECTURE.md](pc/ARCHITECTURE.md) explains how the parts fit together and [pc/DESIGN.md](pc/DESIGN.md) sets how the screens look and read.
- [Compare Windows projects and their release formats](docs/windows-assistants.md) or read the [development plan](PLAN.md).
- [Report a reproducible bug](https://github.com/nadkilani/jump-master/issues/new). Include the app version, Windows build, mode and expected result. Use sample data and omit keys, unredacted screenshots and personal text.

The [upstream documentation](README.upstream.md) covers the original Mac and command-line clients. This repository retains the upstream history and license. Upstream publishing workflows are archived in `upstream-github`.
