# Security

Freefall can see your screen and, in `--live` mode, control your mouse and keyboard. Treat it like any tool with those powers.

## Reporting a vulnerability

Please report privately to the maintainers (open a private security advisory on the repository once it is public). Do not open a public issue for vulnerabilities. We aim to reply within 7 days.

## What the project guarantees

- **Disclosure first.** The app streams the whole screen to the model you pick by default and says so on one screen, accepted once, before any frame is sent; the menu bar shows what is sent and to whom while it runs. Private mode sends one app only. The command line injects nothing unless you pass `--live` and confirm at the prompt.
- **Kill switch.** Esc twice within 1 s stops the run and releases held keys. Real mouse or keyboard input pauses the agent. `--live` refuses to start if the listen-only input tap cannot be installed.
- **Confirmation for irreversible actions.** Sending a message or email, deleting, purchases and payments, and entering credentials ask first (the user can turn confirmations off). See the Safety section of the README.
- **Passwords stay out.** Password and secure text field values are never read or sent. On macOS the app also blacks out password fields in every frame before it is encoded. The focused password field is always covered, wherever it is: on the whole screen the focused application's focus is checked (so a prompt in another app's panel counts), in Private mode the shared app's. When the app cannot tell whether the focused element is a password field, cannot read its bounds, or does not have Accessibility access, it sends no frame. Other password fields of the front app (or the shared app) are hidden on a best-effort basis, from a scan refreshed at most every half second. Chrome and other Chromium browsers are asked to expose their page content to Accessibility. When a browser reports the page as the focused element, the app asks the page for its focused element and then for the element at the caret. No frame is sent when the page shows no content to Accessibility, when a read fails, or when neither answers and a check of that page has not yet found it free of password fields. While a session runs, these browsers build accessibility trees, which costs them some CPU and memory. This browser path has not yet been checked on a real Mac, so for now treat password fields in Chrome and other Chromium browsers as best effort. While frames are held for more than about 2 s, the app says why and the agent pauses instead of acting on an old screenshot; if the hold lasts, the run stops and names the cause. Fields an app does not report to Accessibility, custom controls, and the Python-only capture of `freefall run` are not covered.
- **No remote telemetry.** Timing logs are local JSONL files under `runs/`. Nothing is sent anywhere except the model and decision providers you configure.
- **No keys on disk (CLI).** In the CLI, keys are read from environment variables at call time. Logs record variable names, never values. Provider error messages are reduced to the error text.
- **Pinned dependencies.** Exact versions in `pyproject.toml`.

## Windows (Jump Master) security model

- **Encrypted local storage (DPAPI).** Saved API keys, settings (`%LOCALAPPDATA%\FreefallPC\settings.dat`), routines (`routines.dat`), and Workspace notes (`workspace.dat`) are encrypted with Windows user data protection (`ProtectedData`, `DataProtectionScope.CurrentUser`). No task history is written to disk by default, and no key is ever sent to a different host or printed in logs or task reports.
- **Password masking and frame holds.** In Background and Drive modes, the Rust Windows client scans UI Automation for password fields, blacks them out in captured frames before encoding, and omits their values from the control list. If a password field cannot be checked or moves during capture, frames are held (`frames_held`) and input is refused until a clean masked frame is verified.
- **Single-use desktop review.** Irreversible steps (Send, Delete, Pay, Confirm, Approve, or typing into a password field) require a one-time review with a random challenge token answered only over the trusted stdin pipe. Approved steps are bound to the reviewed screen state (`reviewed_seq`) and rejected (`stale_target`) if the window, fields, or process change before execution.
- **Authenticated loopback MCP gateway.** Off by default. Listens only on `127.0.0.1` with a fresh 43-character random token per connection, compared in constant time. Five wrong tokens immediately close the gateway and delete the endpoint file. Every MCP task still goes through the user's approval dialog and safety gate.
- **Full Access trade-offs.** Normal installs run per-user without administrator rights and cannot act inside elevated (admin) windows. Opting into Settings → **Full access** (Run as administrator / UAC prompt visibility) grants elevated control and should only be enabled if you understand the risk.

## What you should know

- Screenshots of your screen are sent to the model provider you choose, and to the decision provider for risk and verification checks. Use a local server (`ollama:`, `lmstudio:`) if that is not acceptable.
- `runs/*.jsonl` contains the prompts, typed text and model output. Keep it private.
- Exclude apps from capture with `--exclude-app <bundle id>` (for example a password manager).
- Grant Screen Recording, Accessibility and Input Monitoring only to the terminal you run it from.
