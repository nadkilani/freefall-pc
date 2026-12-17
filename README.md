# Freefall PC

Freefall PC is an assistant for Windows 11. You tell it what you want in an app, by typing or by speaking. It can answer a question about what is on the screen, point at the button you need, or do the steps for you inside one app that you choose.

Freefall PC is free and open source. It is a Windows edition of [Freefall](https://github.com/walidboulanouar/freefall/tree/4ddb9ab5ba59b7576f63ae4d8a7423344bd25bee) and it is not an OpenAI product. Version 0.4.0 is an early preview, so expect rough edges.

[Download for Windows](https://github.com/nadkilani/freefall-pc/releases/latest) · [Set up](#set-up) · [What comes next](#what-comes-with-the-next-release) · [Compared with OpenAI Skydive](#how-it-compares-with-openai-skydive) · [Full guide](pc/README.md) · [MIT license](LICENSE)

![The Freefall companion with a text field and microphone](pc/screenshots/companion.png)

## What you can ask it

- "Where do I change the page margins?" Freefall puts a labelled arrow on the control.
- "Show me the steps to export this as a PDF." Freefall lists the steps and touches nothing.
- "Make the title bold and centre it." Freefall does it inside the app you picked. Your own mouse stays free while it works.

## Set up

You need a PC with Windows 11 (64-bit). You do not need an account. Once the app is downloaded, the demo works without the internet.

1. **Download it.** Open the [latest release](https://github.com/nadkilani/freefall-pc/releases/latest) and download `FreefallPC-Setup-x64.msi`. Open the file, then open **Freefall PC** from the Start menu. If you would rather not install anything, download `FreefallPC-Portable-x64.zip`, right-click it, choose **Extract All**, and open `FreefallPC.exe` in the new folder.
2. **Get past the Windows warning.** The preview is not signed yet, so Windows may show a blue box that says "Windows protected your PC". Choose **More info**, then **Run anyway**. Do this only for a file you downloaded from the link above.
3. **Run the demo.** Click **Run demo**. It plays a practice task on a pretend screen. It does not look at your screen and it does not use the internet.
4. **Choose what does the thinking.** Click the gear to open Settings and pick one of the three options in the table below.
5. **Choose the app.** Open the app you want help with. For your first try, use one with nothing private in it. In Freefall, click refresh and pick that app from the list.
6. **Choose how much Freefall may do.** Start with **Dry run**. The three modes are explained below.
7. **Ask.** Press **Ctrl + Space** to open the small companion window, type your request and press Enter. Freefall first shows you what it will share and who will receive it. Nothing starts until you approve.
8. **Stop whenever you like.** Click the square Stop button or press **Esc** twice.

### What does the thinking

| Option | Cost | What leaves your PC | What it is good for |
| --- | --- | --- | --- |
| Local commands | Free | Nothing | Simple requests that name a control, such as "show me Cancel", "scroll down" or "click OK" |
| A model on your own PC, through Ollama or LM Studio | Free | Nothing | Everyday requests, if your PC is strong enough to run a model that can read images |
| A hosted model from OpenAI, Anthropic, Google Gemini or OpenRouter | You pay the provider for what you use | Pictures of the chosen app, the text of its controls and your request | The best understanding of what you ask |

A hosted model needs an API key. You create one on the provider's website after adding a payment method, then paste it into Settings. Freefall stores it encrypted on your PC. A ChatGPT Plus or Pro subscription does not include an API key, so it will not work here on its own.

### How much Freefall may do

| Mode | What happens |
| --- | --- |
| Dry run | Freefall lists the steps it would take. It does not type or click. |
| Guide | Freefall explains and points with labelled arrows. It does not type or click. |
| Background | Freefall types and clicks inside the one app you approved. It asks again before each task, and it asks once more before a sensitive step such as sending or deleting. |

### Using your voice

Hold **Ctrl + Alt + Space**, speak, and let go. Check the text Freefall heard, then press Enter. For several requests in a row, open the companion, choose an app and click **Hands-free**. Start each request with "Freefall", for example "Freefall, show me Name". Windows turns your speech into text on your PC, and the sound of your voice is never sent anywhere.

The [full guide](pc/README.md) covers every control, the settings and the limits. It describes the code in this repository, which is ahead of the download. The next section says what that means for you.

![Freefall PC dashboard and safe first-run demo](pc/screenshots/home.png)

## What comes with the next release

The download is version 0.4.0. The code in this repository has moved on since then. The features below are written and pass the project's automated tests, on Linux and on a Windows test machine in GitHub's cloud. Nobody has tried them by hand on a real PC yet. They will be in the next release.

- You can let a task run for 5, 10, 15 or 30 minutes. The download stops a task after 2 minutes.
- Freefall can open an app, a folder or a web link that your request names, after you approve it.
- When you ask for information to go from one app to another, Freefall shows you the items it read. You choose which ones travel and you approve a new task in the second app.
- If a task is missing a detail, Freefall asks you a question and waits for your answer.
- You can change a running task by typing the change. Freefall keeps the steps that are done and plans the rest again.
- After Guide points at a checkbox or a button, you can say "turn that on" and approve that one step.
- Guide can circle a control, draw a box around an area and number the steps. You can pin an answer as a card beside the app.
- Password fields are blacked out in the pictures Freefall sends, in apps that mark them as password fields. You can also list apps that Freefall must never share.
- Pointers and marks work on any display, and you can share one whole second display.
- The home screen shows how many requests, tokens and screenshots a session has used, and you can set a limit on requests or minutes. Freefall does not know the providers' prices, so it shows no cost.
- There are more model choices. They are DeepSeek, Vercel AI Gateway, any server that speaks the OpenAI format, and a ChatGPT plan through OpenAI's Codex tool. The ChatGPT plan route has not been tried with a real account.
- Settings has a setup check that tells you what is missing before your first task.
- There is a slower pace for watching Freefall work, routines you can save and run again, a search for a moment in a video, notes that apply to one app, a report you can save after a task, and dictation that runs fully on your PC.
- Other programs on your PC can ask Freefall for tasks through MCP if you turn that on. You still approve each task.

## How it compares with OpenAI Skydive

OpenAI released [Skydive](https://openai.com/index/meet-skydive/) on 14 December 2026. It does the same kind of job from inside the ChatGPT app for Mac. Skydive is faster and more finished than Freefall PC. Freefall PC runs on Windows, costs nothing itself, lets you choose the model, and works inside one app at a time. The Freefall column describes the 0.4.0 download and says where the next release changes the answer.

| | OpenAI Skydive | Freefall PC 0.4.0 |
| --- | --- | --- |
| Computer | Mac with macOS 26 or later. OpenAI says Windows is coming "soon". | Windows 11, 64-bit. |
| What you pay | A ChatGPT Pro or Business Premium plan. ChatGPT Plus does not include it. | The app is free. A hosted model bills you for what you use. A model on your own PC costs nothing. |
| Where you can get it | Pro plans exclude the European Economic Area, the United Kingdom and Switzerland. | Anywhere. |
| How much you can use it | It shares your plan's weekly allowance. OpenAI gives about 5 hours a week on Pro 100 and 25 hours on Pro 500 if you spend the whole allowance on Skydive. | Freefall sets no allowance. One task stops after 2 minutes. In the next release you can choose up to 30 minutes and set your own limit on requests or minutes. |
| Which model | OpenAI's GPT-6 family. | Your choice of OpenAI, Anthropic, Google Gemini, OpenRouter, a model on your own PC, or no model at all. The next release adds DeepSeek, Vercel AI Gateway, other OpenAI-format servers and a ChatGPT plan through OpenAI's Codex tool. |
| Speed | It watches the screen as live video. OpenAI says it reacts 17 to 26 times faster than ChatGPT's earlier computer use. | It sends a picture for each step and waits for the answer. We have not measured the speed on Windows. Expect a pause of a few seconds between steps with a hosted model. |
| What it can touch | Your desktop and your apps, with its own cursor. | One app that you pick for each task. It cannot open apps or move between them. In the next release it can open an app, folder or link you name, and carry items you have reviewed to a second app. It still shares one app at a time. |
| Showing you how | It draws simple visuals and annotates apps. | It shows up to five labelled arrows. The next release adds circles, boxes, numbered steps and answer cards you can pin beside the app. |
| Voice | You speak naturally and the sound goes straight to the model. It often starts working while you are still talking. | Windows turns your speech into text on your PC. You hold a key to talk or start a ten-minute hands-free session. |
| What leaves your computer | A live video of your screen, and your voice. OpenAI says it does not keep the video or audio and does not train on Skydive data. It may keep a transcript and a text summary of the screen if a safety check flags a concern. | Pictures and control text of the one app you chose, sent to the provider you chose. Nothing is sent with Local commands or a model on your own PC. Freefall has no account and collects no usage data. The next release blacks out password fields in those pictures when the app marks them as password fields. |
| Before a risky step | It asks for your review and pauses for a few seconds before actions such as sending a message or deleting files. | It asks before every task. A sensitive step waits until you choose Allow once, Decline or Stop task. |
| Stopping it | Stop button, or Esc twice. | Stop button, or Esc twice. |
| If you start using the app yourself | Moving the mouse or typing can pause it. It may take the pointer back when you stop. | It pauses. It continues only when you click Resume and approve again. In the next release you can also type a change while it works, without starting over. |
| Trying it safely | Not described in OpenAI's pages. | A demo on a pretend screen, and a Dry run mode that only lists steps. |
| Reading or changing the code | No. | Yes. The code is here under the MIT license. |
| Who makes it | OpenAI. | One developer, as a preview. The installer is not signed yet. |

The Skydive column comes from OpenAI's [announcement](https://openai.com/index/meet-skydive/) and its [help article](https://help.openai.com/en/articles/20001745-using-skydive-on-your-mac), read on 17 December 2026. OpenAI may have changed the product since then.

If you have a Mac and a ChatGPT Pro plan, Skydive will feel quicker and smoother. Freefall PC is for people on Windows, for people who want to pick the model or keep everything on their own PC, and for people who want the assistant kept to one app.

## What leaves your PC

With a hosted model, Freefall sends pictures of the app you chose, the text of its buttons and fields, and your request to that provider. This happens in every mode, including Dry run and Guide. The provider's own terms decide what it keeps.

Freefall removes what is typed in password fields from the control text. A password that is visible on screen can still appear in a picture, so close anything private before you start.

Your API keys and settings are stored encrypted on your PC. Freefall keeps no history of your tasks on disk.

## What it cannot do yet

The 0.4.0 download lacks everything in [What comes with the next release](#what-comes-with-the-next-release). These limits stay after that release.

- It does not move your real mouse pointer. An app that only reacts to real mouse movement, such as a drawing app or a game, will not respond ([#10](https://github.com/nadkilani/freefall-pc/issues/10)).
- It works from still pictures and from the text Windows makes of your speech. It does not watch live video or hear your voice directly, so it is slower than Skydive.
- The installer is not signed. The update check is built and stays switched off until releases are signed ([#35](https://github.com/nadkilani/freefall-pc/issues/35)).
- It counts requests, tokens and screenshots and shows no cost ([#15](https://github.com/nadkilani/freefall-pc/issues/15)).
- Speech and the built-in commands work in English only.
- Store apps that Windows draws inside a shared frame, such as Calculator and Settings, cannot be chosen as the shared app.
- It has been tried on a small number of apps. Some Windows apps do not expose their controls and will not respond.

No check can catch every mistake a model makes. Try Background on a copy of your work before you trust it with the original.

## For developers

The Windows interface and packaging are in [pc](pc). The [full guide](pc/README.md#developer-rebuild) lists what you need to rebuild it, [pc/ARCHITECTURE.md](pc/ARCHITECTURE.md) explains how the parts fit together and [pc/DESIGN.md](pc/DESIGN.md) sets how the screens look and read. [PLAN.md](PLAN.md) records what has been checked on a real Windows 11 PC and what has not.

The [original project documentation](README.upstream.md) covers the Mac and command-line clients this edition grew from. Upstream's GitHub automation is archived in `upstream-github` so that this repository does not run its publishing jobs. This fork keeps the original license and Git history.
