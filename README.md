# Jump Master · Voice and screen assistant for Windows 11

**Ask where a button is. Get an arrow. Decide whether to click it yourself.**

Jump Master (formerly Freefall PC) is an open-source alternative to OpenAI Skydive for Windows 11 x64. Type or speak a request from a floating companion. Use **Local commands** without an API key, or connect a vision model for questions about what you see. This independent Windows edition builds on [Freefall](https://github.com/walidboulanouar/freefall/tree/4ddb9ab5ba59b7576f63ae4d8a7423344bd25bee). It has no affiliation with OpenAI.

The public Windows preview still uses the Freefall PC name. The download links below are for v0.4.0.

[**Windows installer · MSI**](https://github.com/nadkilani/jump-master/releases/download/v0.4.0/FreefallPC-Setup-x64.msi) · [**Portable ZIP**](https://github.com/nadkilani/jump-master/releases/download/v0.4.0/FreefallPC-Portable-x64.zip) · [Checksums](https://github.com/nadkilani/jump-master/releases/download/v0.4.0/SHA256SUMS.txt) · [Release notes](https://github.com/nadkilani/jump-master/releases/latest)

> [!WARNING]
> **Using the unsigned v0.4.0 preview? Stay in Dry run or Guide.** An interrupted or invalid model reply can cause an unintended click in Background. [PR #58](https://github.com/nadkilani/jump-master/pull/58) includes the fixes and [Windows test results](https://github.com/nadkilani/jump-master/blob/d770c316c5e0bbc89369df89fede119872f3a43d/pc/QA-0.4.2.md). Check the release notes before using Background. Keep Windows protections enabled.

![Jump Master companion in Offline demo, showing its task field, microphone and simulated screen](pc/screenshots/companion.png)

[Setup and controls](pc/README.md) · [Compare Windows assistants](docs/windows-assistants.md) · [Build from source](pc/README.md#developer-rebuild) · [MIT license](LICENSE)

## Jump Master builds

Open **Jump Master** from Start or run `JumpMaster.exe` from the unpacked portable folder. The Windows MSI upgrades Freefall PC in place and reuses your encrypted settings. For hands-free sessions, say **“Jump Master, show me Cancel.”** The previous wake phrase no longer starts tasks.

Choose **Local commands** and **Open practice window** to try pointing and single-use approval on a star counter. [See the practice steps](pc/README.md#practice-on-a-real-windows-control). No message leaves the practice window.

## Try the public preview without an account

1. **Open the app.** Install the MSI for your Windows account and launch **Freefall PC** from Start. For the portable build, extract the entire ZIP and open **FreefallPC.exe** inside the folder.
2. **Run the offline demo.** The scripted example simulates typing and clicking. It needs no network, microphone, model or desktop capture. Your own requests come next.
3. **Find a real control.** Open a nonsensitive app with a clearly labeled button. In Freefall PC choose **Offline demo → Local commands**, save, refresh the app list and choose that app. Select **Guide**. If the button says Cancel, type `Show me Cancel`, then review the sharing prompt. Freefall looks for one enabled control with that exact label. Keep the window visible on your primary display.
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

## Choose how much to share

| What you want | Choose | What happens |
|---|---|---|
| See a safe example | Offline demo | A simulated screen and a fixed script. No account or key. |
| Find a named button | Local commands | The Windows client reads the selected app locally. No model or cloud request. |
| Ask an open-ended question on your own hardware | Ollama or LM Studio | A compatible local vision model receives your prompt and screen context. Check your server and model configuration. |
| Use a hosted vision model | OpenAI, Anthropic, Gemini or OpenRouter | The provider receives your request, screenshots and control text. An API key and usage charges may apply. |

**Dry run** previews steps. **Guide** explains or points. Neither posts input to the selected app. With a real provider, both can share screen content. Choose a single process to limit sharing. That process may own several visible windows. **Primary screen** can include unrelated apps. Keep secrets out of view.

**Background** acts in one approved app. A sensitive step may require one-time review. Manual input in that app pauses the task. Resuming asks again and reads a fresh screen. Stop with the square button or press **Esc twice** during a real task. Use the button if an elevated window has focus. Stopping cannot undo completed actions. Unrestricted Drive is disabled.

![Jump Master dashboard showing Dry run, Guide and Background next to the capture selector](pc/screenshots/home.png)

## How this Windows edition works

The [WPF app](pc) starts a short-lived Python worker that connects to the [native Rust client](clients/windows) over authenticated loopback. Windows user data protection encrypts saved settings and API keys. Short follow-up context stays in memory and is scoped to the model and target.

- [Build and test on Windows](pc/README.md#developer-rebuild) with a disposable window, synthetic speech and an offline demo.
- [Compare Windows projects and their release formats](docs/windows-assistants.md) or read the [development plan](PLAN.md).
- [Report a reproducible bug](https://github.com/nadkilani/jump-master/issues/new). Include the app version, Windows build, mode and expected result. Use sample data and omit keys, unredacted screenshots and personal text.

The [upstream documentation](README.upstream.md) covers the original Mac and command-line clients. This repository retains the upstream history and license. Upstream publishing workflows are archived in `upstream-github`.
