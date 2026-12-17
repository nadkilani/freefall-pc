# Jump Master · Voice and screen assistant for Windows 11

**Ask where a button is. Get an arrow. Decide whether to click it yourself.**

Jump Master (formerly Freefall PC) is an open-source alternative to OpenAI Skydive for Windows 11 x64. Type or speak a request from a floating companion. Use **Local commands** without an API key, or connect a vision model for questions about what you see. This independent Windows edition builds on [Freefall](https://github.com/walidboulanouar/freefall/tree/4ddb9ab5ba59b7576f63ae4d8a7423344bd25bee). It has no affiliation with OpenAI.

The public Windows preview still uses the Freefall PC name. The download links below are for v0.4.0.

[**Windows installer · MSI**](https://github.com/nadkilani/jump-master/releases/download/v0.4.0/FreefallPC-Setup-x64.msi) · [**Portable ZIP**](https://github.com/nadkilani/jump-master/releases/download/v0.4.0/FreefallPC-Portable-x64.zip) · [Checksums](https://github.com/nadkilani/jump-master/releases/download/v0.4.0/SHA256SUMS.txt) · [Release notes](https://github.com/nadkilani/jump-master/releases/latest)

> [!WARNING]
> **Using the unsigned v0.4.0 preview? Stay in Dry run or Guide.** An interrupted or invalid model reply can cause an unintended click in Background. [PR #58](https://github.com/nadkilani/jump-master/pull/58) includes the fixes and [Windows test results](https://github.com/nadkilani/jump-master/blob/d770c316c5e0bbc89369df89fede119872f3a43d/pc/QA-0.4.2.md). Check the release notes before using Background. Keep Windows protections enabled.

![Jump Master companion in Offline demo, showing its task field, microphone and simulated screen](pc/screenshots/companion.png)

[Setup and controls](pc/README.md) · [Set up step by step](#set-up-step-by-step) · [What comes next](#what-comes-with-the-next-release) · [Compared with OpenAI Skydive](#how-it-compares-with-openai-skydive) · [Compare Windows assistants](docs/windows-assistants.md) · [Build from source](pc/README.md#developer-rebuild) · [MIT license](LICENSE)

## Jump Master builds

Open **Jump Master** from Start or run `JumpMaster.exe` from the unpacked portable folder. The Windows MSI upgrades Freefall PC in place and reuses your encrypted settings. For hands-free sessions, say **“Jump Master, show me Cancel.”** The previous wake phrase no longer starts tasks.

Choose **Local commands** and **Open practice window** to try pointing and single-use approval on a star counter. [See the practice steps](pc/README.md#practice-on-a-real-windows-control). No message leaves the practice window.

## Try the public preview without an account

1. **Open the app.** Install the MSI for your Windows account and launch **Freefall PC** from Start. For the portable build, extract the entire ZIP and open **FreefallPC.exe** inside the folder.
2. **Run the offline demo.** The scripted example simulates typing and clicking. It needs no network, microphone, model or desktop capture. Your own requests come next.
3. **Find a real control.** Open a nonsensitive app with a clearly labeled button. In Freefall PC choose **Offline demo → Local commands**, save, refresh the app list and choose that app. Select **Guide**. If the button says Cancel, type `Show me Cancel`, then review the sharing prompt. The app looks for one enabled control with that exact label. Keep the window visible on your primary display.
4. **Try voice when ready.** Open the companion with **Ctrl + Space** or **Open companion**. Use **Ctrl + D** for local Windows dictation and check the words before pressing Enter. [Hands-free mode](pc/README.md#hands-free-requests) requires separate approval.

<details>
<summary>Check the downloaded file before opening it</summary>

Save the installer or archive and `SHA256SUMS.txt` from the same release in one folder. Open PowerShell there and run the matching command.

```powershell
Get-FileHash -Algorithm SHA256 .\FreefallPC-Setup-x64.msi
Get-FileHash -Algorithm SHA256 .\FreefallPC-Portable-x64.zip
```

Compare the full hash with the entry for that filename. Stop if they differ. A matching checksum checks the downloaded bytes. It does not authenticate the publisher.

</details>

## What you can ask it

- "Where do I change the page margins?" Jump Master puts a labelled arrow on the control.
- "Show me the steps to export this as a PDF." Jump Master lists the steps and touches nothing.
- "Make the title bold and centre it." Jump Master does it inside the app you picked.

## Set up step by step

You need a PC with Windows 11 (64-bit). You do not need an account. Once the app is downloaded, the demo works without the internet. These steps are for the v0.4.0 download, which still carries the Freefall PC name.

1. **Download it.** Open the [v0.4.0 release](https://github.com/nadkilani/jump-master/releases/tag/v0.4.0) and download `FreefallPC-Setup-x64.msi`. Open the file, then open **Freefall PC** from the Start menu. If you would rather not install anything, download `FreefallPC-Portable-x64.zip`, right-click it, choose **Extract All**, and open `FreefallPC.exe` in the new folder.
2. **Get past the Windows warning.** The preview is not signed yet, so Windows may show a blue box that says "Windows protected your PC". Choose **More info**, then **Run anyway**. Do this only for a file you downloaded from the link above.
3. **Run the demo.** Click **Run demo**. It plays a practice task on a pretend screen. It does not look at your screen and it does not use the internet.
4. **Choose what does the thinking.** Click the gear to open Settings and pick one of the options in the table under [Choose how much to share](#choose-how-much-to-share).
5. **Choose the app.** Open the app you want help with. For your first try, use one with nothing private in it. In the main window, click refresh and pick that app from the list.
6. **Choose how much it may do.** Start with **Dry run**. The modes are explained below.
7. **Ask.** Press **Ctrl + Space** to open the small companion window, type your request and press Enter. The app first shows you what it will share and who will receive it. Nothing starts until you approve.
8. **Stop whenever you like.** Click the square Stop button or press **Esc** twice.

## Choose how much to share

| What you want | Choose | What happens |
|---|---|---|
| See a safe example | Offline demo | A simulated screen and a fixed script. No account or key. |
| Find a named button | Local commands | The Windows client reads the selected app locally. No model or cloud request. |
| Ask an open-ended question on your own hardware | Ollama or LM Studio | A compatible local vision model receives your prompt and screen context. Check your server and model configuration. |
| Use a hosted vision model | OpenAI, Anthropic, Gemini or OpenRouter | The provider receives your request, screenshots and control text. An API key and usage charges may apply. |

A hosted model needs an API key. You create one on the provider's website after adding a payment method, then paste it into Settings. Jump Master stores it encrypted on your PC. A ChatGPT Plus or Pro subscription does not include an API key, so it will not work here on its own.

**Dry run** previews steps. **Guide** explains or points. Neither posts input to the selected app. With a real provider, both can share screen content. Choose a single process to limit sharing. That process may own several visible windows. **Whole desktop** (called **Primary screen** in the v0.4.0 download) can include unrelated apps. Keep secrets out of view.

**Background** acts in one approved app. A sensitive step may require one-time review. Manual input in that app pauses the task. Resuming asks again and reads a fresh screen. Stop with the square button or press **Esc twice** during a real task. Use the button if an elevated window has focus. Stopping cannot undo completed actions.

**Drive** uses the real pointer and keyboard, on the whole desktop or inside one app, as the original Freefall does on the Mac. Your own mouse or keyboard stops the step that is running and releases any held keys, and Esc twice stops everything. The same review still comes before sending, deleting, paying or entering a password. Drive is in the code in this repository. The v0.4.0 download does not have it.

![Jump Master dashboard showing the task field, the model, the mode and the shared app on one line](pc/screenshots/home.png)

## Using your voice

Hold **Ctrl + Alt + Space**, speak, and let go. Check the text it heard, then press Enter. For several requests in a row, open the companion, choose an app and click **Hands-free**. Start each request with the wake word: "Jump Master, show me Name" in this repository's code, or "Freefall, show me Name" in the v0.4.0 download. Windows turns your speech into text on your PC, and the sound of your voice is not sent. Only Live voice, in this repository's code, sends your voice to a model.

**Live voice** is in the code in this repository and not in the v0.4.0 download. With a Gemini or OpenAI key, a realtime model hears the microphone, watches what you share and speaks its replies while you talk. Your voice and the shared screen then go to that service. See [Live voice](pc/README.md#live-voice) in the full guide.

The [full guide](pc/README.md) covers every control, the settings and the limits. It describes the code in this repository, which is ahead of the download. The next section says what that means for you.

## What comes with the next release

The download is version 0.4.0. The code in this repository has moved on since then and is now Jump Master 0.5.0. The features below are written and pass the project's automated tests, on Linux and on a Windows test machine in GitHub's cloud. Nobody has tried them by hand on a real PC yet. They will be in the next release.

- The app is called Jump Master. The installer upgrades Freefall PC in place and keeps your settings and keys.
- **Drive** moves the real pointer and types with the real keyboard, on the whole desktop or in one app. **Whole desktop** is a choice in the app list, and so is each display.
- **Live voice** talks with Gemini Live, Gemini full duplex or OpenAI Realtime. It hears you, watches what you share, acts and answers aloud. It has no time limit.
- What is shared, and with which service, is asked once for each service and kind of scope, not before every task. Sending, deleting, paying and entering a password still ask every time.
- Settings has a **Full access** section: run as administrator without a prompt at every start, show Windows permission prompts where Jump Master can see them, let desktop apps use the microphone, keep the PC awake during a task, and start with Windows.
- A practice window with a star counter lets you try Local commands on a real Windows control.
- You can let a task run for 5, 10, 15 or 30 minutes. The download stops a task after 2 minutes.
- Jump Master can open an app, a folder or a web link that your request names, after you approve it.
- When you ask for information to go from one app to another, Jump Master shows you the items it read. You choose which ones travel and you approve a new task in the second app.
- If a task is missing a detail, Jump Master asks you a question and waits for your answer.
- You can change a running task by typing the change. Jump Master keeps the steps that are done and plans the rest again.
- After Guide points at a checkbox or a button, you can say "turn that on" and approve that one step.
- Guide can circle a control, draw a box around an area and number the steps. You can pin an answer as a card beside the app.
- Password fields are blacked out in the pictures Jump Master sends, in apps that mark them as password fields. You can also list apps that Jump Master must never share.
- Pointers and marks work on any display, and you can share one whole second display.
- The home screen shows how many requests, tokens and screenshots a session has used, and you can set a limit on requests or minutes. Jump Master does not know the providers' prices, so it shows no cost.
- There are more model choices. They are DeepSeek, Vercel AI Gateway, any server that speaks the OpenAI format, and a ChatGPT plan through OpenAI's Codex tool. The ChatGPT plan route has not been tried with a real account.
- Settings has a setup check that tells you what is missing before your first task.
- There is a slower pace for watching Jump Master work, routines you can save and run again, a search for a moment in a video, notes that apply to one app, a report you can save after a task, and dictation that runs fully on your PC.
- Other programs on your PC can ask Jump Master for tasks through MCP if you turn that on. You still approve each task.

## How it compares with OpenAI Skydive

OpenAI released [Skydive](https://openai.com/index/meet-skydive/) on 14 December 2026. It does the same kind of job from inside the ChatGPT app for Mac. Skydive is faster and more finished than the 0.4.0 download. Jump Master runs on Windows, costs nothing itself and lets you choose the model. The second column describes the 0.4.0 download and says where the next release changes the answer.

| | OpenAI Skydive | Freefall PC 0.4.0 download |
| --- | --- | --- |
| Computer | Mac with macOS 26 or later. OpenAI says Windows is coming "soon". | Windows 11, 64-bit. |
| What you pay | A ChatGPT Pro or Business Premium plan. ChatGPT Plus does not include it. | The app is free. A hosted model bills you for what you use. A model on your own PC costs nothing. |
| Where you can get it | Pro plans exclude the European Economic Area, the United Kingdom and Switzerland. | Anywhere. |
| How much you can use it | It shares your plan's weekly allowance. OpenAI gives about 5 hours a week on Pro 100 and 25 hours on Pro 500 if you spend the whole allowance on Skydive. | The app sets no allowance. One task stops after 2 minutes. In the next release you can choose up to 30 minutes and set your own limit on requests or minutes, and a Live voice session has no time limit. |
| Which model | OpenAI's GPT-6 family. | Your choice of OpenAI, Anthropic, Google Gemini, OpenRouter, a model on your own PC, or no model at all. The next release adds DeepSeek, Vercel AI Gateway, other OpenAI-format servers, a ChatGPT plan through OpenAI's Codex tool, and Gemini Live and OpenAI Realtime for Live voice. |
| Speed | It watches the screen as live video. OpenAI says it reacts 17 to 26 times faster than ChatGPT's earlier computer use. | It sends a picture for each step and waits for the answer. Expect a pause of a few seconds between steps with a hosted model. In the next release Live voice keeps sending frames while you talk. We have not measured the speed of either on Windows. |
| What it can touch | Your desktop and your apps, with its own cursor. | One app that you pick for each task. It cannot open apps or move between them. In the next release Drive works on the whole desktop or in one app with the real pointer and keyboard, and it can open an app, folder or link you name. |
| Showing you how | It draws simple visuals and annotates apps. | It shows up to five labelled arrows. The next release adds circles, boxes, numbered steps and answer cards you can pin beside the app. |
| Voice | You speak naturally and the sound goes straight to the model. It often starts working while you are still talking. | Windows turns your speech into text on your PC. You hold a key to talk or start a ten-minute hands-free session. In the next release Live voice sends your voice straight to Gemini or OpenAI and answers aloud, and hands-free has no time limit. |
| What leaves your computer | A live video of your screen, and your voice. OpenAI says it does not keep the video or audio and does not train on Skydive data. It may keep a transcript and a text summary of the screen if a safety check flags a concern. | Pictures and control text of the one app you chose, sent to the provider you chose. Nothing is sent with Local commands or a model on your own PC. The app has no account and collects no usage data. The next release blacks out password fields in those pictures when the app marks them as password fields. With Live voice, your voice and the shared screen go to the Live service you chose. |
| Before a risky step | It asks for your review and pauses for a few seconds before actions such as sending a message or deleting files. | It asks before every task. A sensitive step waits until you choose Allow once, Decline or Stop task. In the next release it asks about sharing once for each service and kind of scope, and still asks before every sensitive step. |
| Stopping it | Stop button, or Esc twice. | Stop button, or Esc twice. |
| If you start using the app yourself | Moving the mouse or typing can pause it. It may take the pointer back when you stop. | It pauses. It continues only when you click Resume and approve again. In the next release, in Drive, your mouse or keyboard stops the step that is running and the session goes on, and you can type a change while a task works. |
| Trying it safely | Not described in OpenAI's pages. | A demo on a pretend screen, and a Dry run mode that only lists steps. The next release adds a practice window with a star counter. |
| Reading or changing the code | No. | Yes. The code is here under the MIT license. |
| Who makes it | OpenAI. | One developer, as a preview. The installer is not signed yet. |

The Skydive column comes from OpenAI's [announcement](https://openai.com/index/meet-skydive/) and its [help article](https://help.openai.com/en/articles/20001745-using-skydive-on-your-mac), read on 17 December 2026. OpenAI may have changed the product since then.

If you have a Mac and a ChatGPT Pro plan, Skydive will feel quicker and smoother. Jump Master is for people on Windows, for people who want to pick the model or keep everything on their own PC, and for people who want to read and change the code.

## What leaves your PC

With a hosted model, Jump Master sends pictures of what you share, the text of its buttons and fields, and your request to that provider. This happens in every mode, including Dry run and Guide. With Live voice, the sound of your voice goes to the Live service too. The provider's own terms decide what it keeps.

Jump Master removes what is typed in password fields from the control text. A password that is visible on screen can still appear in a picture, so close anything private before you start.

Your API keys and settings are stored encrypted on your PC. Jump Master keeps no history of your tasks on disk.

## What it cannot do yet

The 0.4.0 download lacks everything in [What comes with the next release](#what-comes-with-the-next-release). These limits stay after that release.

- Drive and Live voice have passed automated tests only. Nobody has tried them by hand on a real PC yet ([#65](https://github.com/nadkilani/jump-master/issues/65) lists what to try).
- Hands-free requests and dictation work from the text Windows makes of your speech. Only Live voice sends your voice to a model.
- The installer is not signed. The update check is built and stays switched off until releases are signed ([#35](https://github.com/nadkilani/jump-master/issues/35)).
- It counts requests, tokens and screenshots and shows no cost ([#15](https://github.com/nadkilani/jump-master/issues/15)).
- Speech and the built-in commands work in English only.
- Store apps that Windows draws inside a shared frame, such as Calculator and Settings, cannot be chosen as the shared app.
- It has been tried on a small number of apps. Some Windows apps do not expose their controls and will not respond.

No check can catch every mistake a model makes. Try Background and Drive on a copy of your work before you trust them with the original.

## How this Windows edition works

The [WPF app](pc) starts a short-lived Python worker that connects to the [native Rust client](clients/windows) over authenticated loopback. Windows user data protection encrypts saved settings and API keys. Short follow-up context stays in memory and is scoped to the model and target.

- [Build and test on Windows](pc/README.md#developer-rebuild) with a disposable window, synthetic speech and an offline demo. [pc/ARCHITECTURE.md](pc/ARCHITECTURE.md) explains how the parts fit together and [pc/DESIGN.md](pc/DESIGN.md) sets how the screens look and read.
- [Compare Windows projects and their release formats](docs/windows-assistants.md) or read the [development plan](PLAN.md), which records what has been checked on a real Windows 11 PC and what has not.
- [Report a reproducible bug](https://github.com/nadkilani/jump-master/issues/new). Include the app version, Windows build, mode and expected result. Use sample data and omit keys, unredacted screenshots and personal text.

The [upstream documentation](README.upstream.md) covers the original Mac and command-line clients. This repository retains the upstream history and license. Upstream publishing workflows are archived in `upstream-github`.
