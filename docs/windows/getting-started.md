# Set up in five minutes

Windows 11 x64 is required. Only voice input needs a microphone. A hosted account is optional.

## Before opening the download

Follow the [Windows download links](../../README.md). Choose the MSI for installation or extract the portable ZIP to its own folder. Preview builds may be unsigned. If you cannot verify the source or your organization blocks unsigned software, stop.

Save the installer or archive and `SHA256SUMS.txt` from the same release in one folder. Open PowerShell there and run the matching command.

```powershell
Get-FileHash -Algorithm SHA256 .\JumpMaster-Setup-x64.msi
Get-FileHash -Algorithm SHA256 .\JumpMaster-Portable-x64.zip
```

Compare the full hash with the entry for that filename. Stop if they differ. A matching checksum checks the downloaded bytes. It does not authenticate the publisher.

## Try the controls

Open Jump Master from Start or run `JumpMaster.exe` from the extracted ZIP.

1. **Run the demo.** Click **Run the demo first** on the home screen. It plays a practice task on a pretend screen. It does not look at your screen and it does not use the internet.
2. **Add a key for Live voice.** Create a Gemini API key in [Google AI Studio](https://aistudio.google.com/apikey), or an OpenAI API key. Click the gear, open **Live voice** and paste the key. Jump Master stores it encrypted on your PC. A ChatGPT Plus or Pro subscription does not include an API key.
3. **Click Start Live and talk.** Say "open Notepad and write a shopping list for pancakes". Jump Master tells you once what it will share and with which service, then it starts. It keeps listening until you click **End**.
4. **Stop whenever you like.** Press **Esc** twice, or click the square Stop button. Moving your own mouse or typing stops the step that is running.

[Practice with a real Windows control](../../pc/README.md#practice-on-a-real-windows-control) · [Review sharing](privacy.md)

[Back to Jump Master](../../README.md)
