# Excel and Word by voice

[Short demo with narration](https://raw.githubusercontent.com/nadkilani/jump-master/e3ace6b5a60b7d8ca03aede265fe0c6e6b5f3624/pc/media/voice-office.mp4) · [Both recordings at original speed](https://raw.githubusercontent.com/nadkilani/jump-master/e3ace6b5a60b7d8ca03aede265fe0c6e6b5f3624/pc/media/voice-realtime.mp4) · [Windows preview v0.5.6](https://github.com/nadkilani/jump-master/releases/tag/v0.5.6)

## Try the four commands

Work in new, disposable files. Background controls can change the selected app. Use the English Windows desktop versions of Excel and Word for these labels. If a command stalls, press **Esc twice** to stop.

1. In Excel, enter the table below. Make a column chart from the whole table and select the cell containing **79**. Leave **Home** open.
2. In Jump Master, choose **Local commands** and **Background**. Select the Excel window. For the same recognizer, choose **Parakeet v3** under **Settings → Speech to text** and download the model once. Review any access request before continuing.
3. Hold the dashboard mic button or the shortcut shown beside it for each command. Release after speaking. If the request appears as a draft, check it and run it. Say **“Click Data.”** Wait for the ribbon to change. Say **“Click Sort Largest to Smallest.”** Check that Austin moves to the top and that the chart updates.
4. In Word, type “Where orders grew” as a plain, left-aligned heading. Select the heading and leave **Home** open. Switch Jump Master's target to Word. Say **“Click Bold.”** Wait for the change, then say **“Click Center.”** Both buttons toggle formatting, so check the starting state first.

| Market | Orders |
| --- | ---: |
| Portland | 79 |
| Denver | 172 |
| New York | 53 |
| Austin | 210 |
| Boston | 96 |
| Seattle | 140 |
| Miami | 68 |
| Chicago | 117 |

If a label differs, use **Ctrl + L** in an empty task box to inspect the controls Jump Master can see. This switches to Guide. Return to Background before requesting a click.

## What the recordings show

The test used the published portable build on one Windows 11 PC. A test harness loaded JumpMaster.exe, selected one Office app per session and preset local access for that app. It passed generated speech as 16 kHz mono audio to the app's offline transcription path. Jump Master recognized each request and ran the resulting Local command. No command text was supplied to the planner by the harness. The test bypassed microphone capture and the sharing prompt. It did not exercise Live voice, a cloud provider or the MSI installation flow.

The workbook, linked chart, report and selections were prepared in advance. The two sessions were recorded separately. Jump Master did not switch apps, create the chart or write the report. The short video adds narration, highlights and music and shortens waits. The longer video preserves the timing within each session and adds status captions from the test log. Its clock resets when Word starts.

| Spoken command | Approximate time to visible change | Observed result |
| --- | ---: | --- |
| Click Data | 7.7 s | Excel opened the Data ribbon. |
| Click Sort Largest to Smallest | 4.2 s | The table and chart both showed 210, 172, 140, 117, 96, 79, 68, 53. |
| Click Bold | 16.4 s | Word made the selected heading bold. |
| Click Center | 4.2 s | Word centered the heading and retained bold formatting. |

Times run from the start of each audio clip to the captured change, including speech duration and any model startup. These are individual observations from the recorded takes. We also read back Excel's cells and chart series and Word's bold and paragraph alignment properties to verify the final state.

## What failed in other trials

- Windows speech heard one generated “Click Insert” as “As I write.” Excel stayed unchanged. Parakeet recognized the same clip. Different voices and speech settings can change recognition.
- Excel displayed **Recommended Charts**, but Jump Master couldn't find it by that name. It could open **Insert Column or Bar Chart**, but the individual chart choices were missing from the controls list. This is why the demo starts with an existing chart.

[Voice commands](voice-commands.md) · [Practice without Office](getting-started.md#repeat-the-video) · [Back to Jump Master](../../README.md)
