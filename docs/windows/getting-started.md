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

## Repeat the video

The [recording](../../pc/media/windows-demo.mp4) uses Jump Master v0.5.6 and its separate practice app. All input in the recording was scripted. The practice app counts stars and records simulated sends locally.

1. Select **Local commands** and open the practice window. **Try real controls** also opens it from the offline demo after you confirm the switch.
2. Keep **JumpMasterPractice** selected. Change Guide to **Background**. Replace the suggested text with “Click Add star” and press Enter.
3. Review the selected app in the access prompt. Approve reading the practice app only. Watch the counter change from zero to one.
4. Type “Click Send” and press Enter. At **Review one action**, select **Decline**. The practice window should still say “No practice sends yet”.

The soundtrack and highlights are editorial additions. The demo illustrates typed local commands. It does not measure Live voice latency.

[Back to Jump Master](../../README.md)
