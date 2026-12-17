# Windows 0.4.1 candidate

These checks compare the public v0.4.0 installer with the QA branch on one Windows 11 x64 PC. The branch includes the contributor's [draft patch](https://github.com/nadkilani/jump-master/pull/47) at `1cbd751`. The release and main branch have not been updated by this test.

## Four-hour Windows test

The run lasted **4 h 1 min 3 s**, from 06:48:51 to 10:49:54 UTC on December 17, 2026. I installed the public v0.4.0 MSI after verifying SHA-256. Windows Installer reported success and still identified the installed product as 0.4.0 after testing. I left the candidate separate.

The supervisor ran 164 cycles. The counts below exclude the first six cycles because of the exit status defect in #51. A final standalone demo check passed and is omitted from the table. Each counted cycle includes the desktop demo, Windows capture and action fixture, review, synthetic dictation, addressed speech, and a planner suite. One failed suite counts as one failed check.

| Build | Complete cycles | Passed checks | Failed checks |
|---|---:|---:|---:|
| Installed v0.4.0 | 79 | 395 | 79 |
| QA builds during development | 79 | 474 | 0 |

The installed build failed the planner suite every time. Across these tests, it made **312 unexpected button presses** in the disposable window. The candidate made **zero** unexpected presses in the planner suite. The loopback planner sent deliberately malformed or truncated replies. These counts describe the test cases and do not estimate how frequently a real provider would send such replies.

The test suite grew during the run. Gemini cases joined after the first four counted runs on the installed build. The candidate changed as fixes landed. The last 19 complete candidate cycles from cycle 128 onward used the final desktop executable with version metadata. Windows Installer and portable ZIP extraction checks separately passed on that build.

- All 882 worker checks passed with no surviving native child observed after the two-second deadline. The totals exclude an earlier monitor that counted Windows console hosts as workers.
- Each of the 158 addressed speech checks recognized both intended samples and ignored three distractors. All 47 additional continuous synthetic sessions passed, including mute, typing, unmute and end.
- The final package verification passed 92 Rust tests, six desktop policy tests, the Windows fixtures, and the demo and three speech modes from each extracted package.
- The targeted Python run passed 188 tests. The first broader run passed 885 of 886. A pattern timing test exceeded its ratio limit at 1.14 versus 3.85 ms. It passed unchanged in isolation and the full rerun passed 886 of 886. Treat this timing result as sensitive to load.

## Reproduced defects

| Issue | Installed v0.4.0 | Candidate |
|---|---|---|
| [#48](https://github.com/nadkilani/jump-master/issues/48) | The fixture button was pressed after an invalid click, in either one or two provider events. | Both reply tails were discarded. Only the next plan could act. |
| [#49](https://github.com/nadkilani/jump-master/issues/49) | An unfinished final command ran after a token limit on the LM Studio and Gemini adapters. | Both presses were blocked. A complete command with a normal stop and no newline still ran once. |
| [#50](https://github.com/nadkilani/jump-master/issues/50) | An unchanged single-use review was rejected at 32 seconds despite a 45-second timeout. | The delayed grant worked once. An unanswered request expired after 45.01 seconds without a press. The client tracks a continuous run of equivalent private views and rechecks the app before dispatch. A changed or reverted field invalidates the grant. |
| [#51](https://github.com/nadkilani/jump-master/issues/51) | Dropping a test's Windows job handle caused a zero exit status even after an assertion failure. | Windows closes the job on process exit. Both exit 0 and exit 37 were observed in the subprocess regression. |
| [#52](https://github.com/nadkilani/jump-master/issues/52) | Local commands activated Confirm after task consent without asking separately. | Confirm and Send both require explicit, single-use review. |
| [#53](https://github.com/nadkilani/jump-master/issues/53) | Selecting the lower of two same-name processes failed even though it was still running. | Each selected process received one press. The replacement and closed-process cases received none. |
| [#24](https://github.com/nadkilani/jump-master/issues/24) | Escape hid an unfinished companion draft. The global shortcut could not be disabled independently. | A single Escape preserves the focused draft. Settings offer automatic, explicit or tray-only activation. |
| [#54](https://github.com/nadkilani/jump-master/issues/54) | Both the installed desktop and the initial candidate had blank product names and version 0.0.0.0. | The final build takes its version from `pc/VERSION`. Packaging refused the old executable. The MSI and ZIP both carry Freefall PC with product version 0.4.1 and file version 0.4.1.0. |

## Upstream report checks

For [#36](https://github.com/nadkilani/jump-master/issues/36), the rows above cover upstream 1503, 1483, 1573 and a Windows targeting failure relevant to 1240. The same-name test uses a disposable Win32 window. It does not establish compatibility with every version of Notepad.

- **1220** — The loopback test supplies a synthetic OpenAI key, guards Python socket connections against non-loopback addresses and uses a local mock planner. The test observed no external connection attempt. This check covers calls made by the Python worker, not all network traffic on the PC.
- **1266** — Windows Graphics Capture worked on this machine. Unsupported devices and remote sessions remain untested.
- **1226** — A synthetic Gemini response carried a valid button press through the native client and produced one press. No missing command ID was observed. No hosted account was used.
- **1260** — The Windows desktop worker invokes the Windows Rust client. It does not use the separate upstream live command-line input backend.

## Repeat the checks

After building as described in [the Windows guide](README.md), run `./pc/verify.ps1 -Fixture -Voice` in PowerShell 7. The disposable fixture never sends mail or contacts an external service. For a delayed grant and a real review timeout, set `$env:PC_SLOW_REVIEW="1"` before running `pc/review_test.py` with the bundled Python. Do not run two fixture suites concurrently.

To check worker shutdown, use a Windows developer Python with psutil installed and run `python pc/check_workers.py dist/FreefallPC` from the repository root. Supply the actual folder containing FreefallPC.exe for another build. This starts only the bundled worker in simulation or with intentionally rejected input. It checks completion, Unicode, consent, mode and length limits, disconnects at startup and during a session, and forced worker termination. It tracks native children of each test worker and fails if one is still running after two seconds.

The screen benchmark uses twelve changes per build. It measures from the fixture acknowledging the field change to the accessibility observation, then to acknowledgement of the press. It excludes model latency. On this machine, neither client pressed the replacement button.

| Measurement | Installed | Candidate |
|---|---:|---:|
| Change to observation, median / p95 | 273 / 303 ms | 274 / 303 ms |
| Observation to press result, median / p95 | 18 / 21 ms | 17 / 22 ms |
| Frames over seven idle seconds | 4 | 4 |

## Limits

The MSI and ZIP are unsigned. Administrative MSI extraction tests the payload without changing the registered product. The candidate's full upgrade and uninstall cycle, real microphone, paid services, mixed DPI, secure desktops and foreground gestures are outside these tests. Foreground control stays disabled in the packaged app.
