# Windows 0.4.2 upgrade and planner checks

On December 17, 2026 I upgraded a Windows 11 x64 PC from the public 0.4.0 release to the local 0.4.1 candidate, then to the corrected 0.4.2 candidate. Both per-user MSI upgrades returned zero. Windows Installer reported only 0.4.2 installed among these three versions. The Start menu shortcut resolved to the upgraded app. Each installation matched all 1,487 files in its staged build by SHA-256.

## Buffered commands at the end of a reply

[Issue #57](https://github.com/nadkilani/jump-master/issues/57) extends the [previous safety tests](QA-0.4.1.md). A loopback planner sent a syntactically valid button press without a final newline and ended the reply in several ways. The table counts presses observed by the disposable Windows button in one run per installed build.

| Reply ending | 0.4.1 | 0.4.2 |
|---|---:|---:|
| Chat Completions content filter | 1 | 0 |
| Chat Completions disconnect without a finish event | 1 | 0 |
| Gemini safety block | 1 | 0 |
| Gemini disconnect without a finish event | 1 | 0 |
| Responses stream with only a sentinel after the command | 1 | 0 |
| Anthropic refusal followed by message stop | 1 | 0 |

The installed 0.4.2 build passed all 15 planner cases, including valid split commands and normal completions. The first patch also dropped a valid Chat Completions reply ending in usage and `[DONE]` without a finish reason. The corrected build accepts this marker on that adapter. A filter or token limit still takes precedence. The Responses adapter requires a completion event.

The fix affects the final buffered line. Commands already delivered with a newline may have run before the last event arrived. The planner may request a new turn after dropping an unfinished instruction.

## Verification

- The Python provider and planning suites passed 254 tests. Four Codex-specific checks skipped on Windows.
- Package verification passed 92 Rust tests, six desktop policy tests, eight separate worker checks, and the Windows fixtures. Both the extracted MSI and the portable ZIP passed the offline demo and three synthetic speech modes.
- After the second upgrade, I repeated the policy, capture, process selection, planner, Send and Confirm review, worker, desktop and speech checks against the installed files. All passed. The dashboard opened in Offline demo.
- To repeat the Windows checks after a rebuild, run `./pc/verify.ps1 -Fixture -Voice` from the repository root. Use `python pc/check_workers.py dist/FreefallPC` for the worker checks with psutil installed.

These local builds are unsigned. These checks used synthetic voice input, a disposable test window and simulated provider replies. No live provider or physical microphone was tested.
