# Jump Master · Talk to your Windows PC and watch it do the work

**Say what you want. Jump Master sees your screen, moves the pointer, types, and answers out loud.**

Jump Master is an open-source alternative to OpenAI Skydive for Windows 11 x64. OpenAI's Skydive runs on the Mac inside ChatGPT Pro. Jump Master runs on Windows with your own Gemini or OpenAI key. This independent Windows edition builds on [Freefall](https://github.com/walidboulanouar/freefall/tree/4ddb9ab5ba59b7576f63ae4d8a7423344bd25bee). It has no affiliation with OpenAI.

[**Windows installer · MSI**](https://github.com/nadkilani/jump-master/releases/download/v0.5.13/JumpMaster-Setup-x64.msi) · [**Portable ZIP**](https://github.com/nadkilani/jump-master/releases/download/v0.5.13/JumpMaster-Portable-x64.zip) · [Checksums](https://github.com/nadkilani/jump-master/releases/download/v0.5.13/SHA256SUMS.txt) · [Release notes](https://github.com/nadkilani/jump-master/releases/tag/v0.5.13)

> [!NOTE]
> The installer is not signed yet, so Windows shows a warning the first time you open it. Step 2 below gets you past it.

![Jump Master during a Live session: it shows what you said, what it answered and the two steps it took, with End and Mute buttons](pc/screenshots/home-live.png)

[Set up in five minutes](#set-up-in-five-minutes) · [What you can ask](#what-you-can-ask) · [How fast it is](#how-fast-it-is) · [Compared with OpenAI Skydive](#how-it-compares-with-openai-skydive) · [Full guide](pc/README.md) · [Build from source](pc/README.md#developer-rebuild) · [MIT license](LICENSE)

## Set up in five minutes

You need a PC with Windows 11 (64-bit) and a microphone. Live voice needs a Gemini key, which Google gives at no charge with daily limits, or an OpenAI API key. The demo and Local commands need no key and no account.

1. **Download it.** Open the [v0.5.13 release](https://github.com/nadkilani/jump-master/releases/tag/v0.5.13) and download `JumpMaster-Setup-x64.msi`. Open the file, then open **Jump Master** from the Start menu. If you had Freefall PC, the installer upgrades it and keeps your settings and keys. If you would rather not install anything, download `JumpMaster-Portable-x64.zip`, right-click it, choose **Extract All**, and open `JumpMaster.exe` in the new folder.
2. **Get past the Windows warning.** The installer is not signed, so Windows may show a blue box that says "Windows protected your PC". Choose **More info**, then **Run anyway**. Do this only for a file you downloaded from the link above. On a PC with Smart App Control turned on, Windows blocks unsigned apps and gives no way to allow one, so Jump Master will not run there.
3. **Get a free key.** The first screen says **Add your Gemini key**. Click **Get a free key** and Google AI Studio opens in your browser. Sign in, accept Google's terms and copy the key it shows. Come back to Jump Master. It reads the copied key, checks it with Google and saves it encrypted on your PC. If nothing happens, click **Paste**. A ChatGPT Plus or Pro subscription does not include an API key.
4. **Click Start Live and talk.** Say "open Notepad and type hello". Jump Master tells you once what it will share and with which service, then it starts. It keeps listening until you click **End**.
5. **Stop whenever you like.** Press **Esc** twice, or click the square Stop button. Moving your own mouse or typing stops the step that is running.

To look around before you get a key, choose **Run the demo** under More options on the first screen. It plays a practice task on a pretend screen, does not look at your screen and does not use the internet. **Use another service** opens Settings, where you can add an OpenAI key or another model.

With no billing set up on the Gemini key, Google may use what it receives to improve its products, and people there may read it. With billing set up it does not.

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
- In Desks, "find the price of the cheapest paid plan" for three products at once. Each product gets a browser of its own and the answers land in one table.

You can type a request too. Press **Ctrl + Space** to open the small companion window, type and press Enter.

## How much it may do

| Mode | What happens |
|---|---|
| **Drive** | Uses the real pointer and keyboard, on the whole desktop or inside one app. This is the mode a new install starts in. |
| **Background** | Acts inside one app you pick and leaves your pointer alone. |
| **Guide** | Explains or points with arrows, circles, boxes and numbered steps. It touches nothing. |
| **Dry run** | Lists the steps it would take. It touches nothing. |
| **Desks** | Runs several web tasks at once, each in a browser of its own with no window, and puts the answers in one table. Your screen, pointer and keyboard stay yours. [How Desks works](pc/DESKS.md). |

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

Local commands sort a table in Excel and format a heading in Word by voice, with no model. [The Office demo page](docs/windows/office-demo.md) has four commands to try.

## How fast it is

Live acts about a second after you stop speaking.

| Measure | Result |
|---|---|
| End of your sentence to the first action, Gemini Live | 0.9 to 1.0 seconds |
| End of your sentence to the first action, OpenAI Realtime | 1.0 second |
| Right action on 30 spoken requests, Gemini Live | 291 of 300 (version 0.5.9, the last full pass) |
| Right action on the same 30 requests, OpenAI Realtime | 58 of 60 (version 0.5.12) |
| The model's answer to the click, in Chrome, Edge, Firefox, File Explorer and Paint | 19 to 31 milliseconds |
| Pressing Start Live to Live listening | 0.4 seconds, most of it the connection to the service |

Jump Master sends the model a short numbered list of what is on screen alongside the picture. The model answers with a number and Jump Master presses that control at once. In an app that gives no list of its controls, a second model finds the control in the picture, and that adds about a second.

The scores come from recorded speech played to the real services. [How Jump Master is measured](docs/benchmarks.md) has the method, the conditions and every table.

## How it compares with OpenAI Skydive

OpenAI released [Skydive](https://openai.com/index/meet-skydive/) on 14 December 2026. It does the same kind of job from inside the ChatGPT app for Mac.

| | OpenAI Skydive | Jump Master 0.5.13 |
| --- | --- | --- |
| Computer | Mac with macOS 26 or later. OpenAI says Windows is coming "soon". | Windows 11, 64-bit. |
| What you pay | A ChatGPT Pro or Business Premium plan. ChatGPT Plus does not include it. | The app is free. A hosted model bills you for what you use. A model on your own PC costs nothing. |
| Where you can get it | Pro plans exclude the European Economic Area, the United Kingdom and Switzerland. | Anywhere. |
| How much you can use it | It shares your plan's weekly allowance. OpenAI gives about 5 hours a week on Pro 100 and 25 hours on Pro 500 if you spend the whole allowance on Skydive. | The app sets no allowance and a Live session has no time limit. You can set your own limit on requests or minutes. |
| Which model | OpenAI's GPT-6 family. | Gemini Live or OpenAI Realtime for Live voice. For typed requests, OpenAI, Anthropic, Gemini, OpenRouter, DeepSeek, a model on your own PC, or no model at all. |
| Speed | It watches the screen as live video. OpenAI says it reacts 17 to 26 times faster than ChatGPT's earlier computer use. OpenAI gives no time in seconds. | A spoken request reaches its first action in about a second with Gemini Live or OpenAI Realtime. See [How fast it is](#how-fast-it-is). |
| What it can touch | Your desktop and your apps, with its own cursor. | The whole desktop or one app, with the real pointer and keyboard. It can open an app, a folder or a link you name. |
| Showing you how | It draws simple visuals and annotates apps. | Arrows, circles, boxes, numbered steps and answer cards you can pin beside the app. |
| Voice | You speak naturally and the sound goes straight to the model. It often starts working while you are still talking. | You speak naturally and it answers aloud. It acts when you finish the sentence, and you can talk over it when you wear headphones. |
| What leaves your computer | A live video of your screen, and your voice. OpenAI says it does not keep the video or audio and does not train on Skydive data. | With Live voice, your voice and pictures of what you share go to the service you chose. Password fields are blacked out where the app marks them. Nothing is sent with Local commands or a model on your own PC. The app has no account and collects no usage data. |
| Before a risky step | It asks for your review before actions such as sending a message or deleting files. | It asks before sending, deleting, paying or entering a password. |
| Stopping it | Stop button, or Esc twice. | Stop button, or Esc twice. |
| If you start using the PC yourself | Moving the mouse or typing can pause it. | Your mouse or keyboard stops the step that is running and the session goes on. |
| Reading or changing the code | No. | Yes. The code is here under the MIT license. |
| Who makes it | OpenAI. | An open-source project under the MIT license. |

The Skydive column comes from OpenAI's [announcement](https://openai.com/index/meet-skydive/) and its [help article](https://help.openai.com/en/articles/20001745-using-skydive-on-your-mac), as read on 17 December 2026.

If you have a Mac and a ChatGPT Pro plan, use Skydive. Jump Master is for people on Windows, for people who want to pick the model or pay only for what they use, and for people who want to read and change the code.

## What leaves your PC

With a hosted model, Jump Master sends pictures of what you share, the text of its buttons and fields, and your request to that provider. This happens in every mode, including Dry run and Guide. With Live voice, the sound of your voice goes to the Live service too. The provider's own terms decide what it keeps.

Jump Master removes what is typed in password fields from the control text and blacks those fields out in the pictures, in apps that mark them as password fields. A password that is visible anywhere else on screen can still appear in a picture. You can list apps that Jump Master must never share.

Your API keys and settings are stored encrypted on your PC. Jump Master keeps no history of your tasks on disk unless you turn on **Keep a test log** in Settings. That writes each task, without screenshots, audio, passwords or keys, to `Documents\Jump Master\Test log` until you delete it.

## Limits

- Speech and the built-in commands work in English.
- With speakers, Jump Master may not hear you while it is speaking. Headphones let you talk over it.
- Live acts when you finish the sentence. A pause of about a second in the middle of a sentence can make it act on the first half. Set **Pause before acting** to Patient if you pause often. It waits 1.2 seconds and adds about half a second to every request.
- Live can wait for one thing to appear and then act on it ("click OK when the dialog shows up"), for 30 seconds by default and two minutes at most. It does not watch for other events, such as a download finishing.
- Some Windows apps do not tell Windows what their buttons are. Jump Master is slower in those apps.
- The installer is not signed, and the update check stays off until releases are signed ([#35](https://github.com/nadkilani/jump-master/issues/35)).
- It counts requests, tokens and screenshots and shows no cost.

A model can click the wrong thing. Jump Master asks before it sends, deletes, pays or enters a password, and Esc twice stops it.

## More in the full guide

The [full guide](pc/README.md) covers every control and setting. It includes hands-free requests with the wake word "Jump Master", routines you can save and run again, notes that apply to one app, a search for a moment in a video, carrying items from one app to another, a task report you can save, and letting other programs on your PC ask Jump Master for tasks through MCP.

The **Workspace** button opens an optional place for project notes. Notes are encrypted for your Windows account and stay on your PC. You can search them, restore an older version, teach a reusable edit, and run three text jobs side by side offline or with a model on your own PC. See [the Workspace section](pc/README.md#jump-master-workspace-preview) of the full guide.

## How this Windows edition works

The [WPF app](pc) starts a Python worker that connects to the [native Rust client](clients/windows) over authenticated loopback. Windows user data protection encrypts saved settings and API keys.

- [Build and test on Windows](pc/README.md#developer-rebuild) with a disposable window, synthetic speech and an offline demo. [pc/ARCHITECTURE.md](pc/ARCHITECTURE.md) explains how the parts fit together and [pc/DESIGN.md](pc/DESIGN.md) sets how the screens look and read.
- [Compare Windows projects and their release formats](docs/windows-assistants.md) or read the [development plan](PLAN.md).
- [Report a reproducible bug](https://github.com/nadkilani/jump-master/issues/new). Include the app version, Windows build, mode and expected result. Use sample data and omit keys, unredacted screenshots and personal text.

The [upstream documentation](README.upstream.md) covers the original Mac and command-line clients. This repository retains the upstream history and license. Upstream publishing workflows are archived in `upstream-github`.

[![As seen on Open Source Alternatives](https://www.opensourcealternatives.to/badge-osa.svg)](https://www.opensourcealternatives.to)
