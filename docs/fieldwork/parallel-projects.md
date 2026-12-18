# Parallel projects

Choose Project history → Run in parallel. Three background processes examine one saved version for evidence, workbook problems and potential next steps. Each has one minute. Stop cancels outstanding processes and leaves completed results available. These readers run as your Windows user and provide no sandbox boundary. There is no guest desktop or unattended app control.

## What shaped the design

- [Windows Sandbox](https://learn.microsoft.com/en-us/windows/security/application-security/application-isolation/windows-sandbox/windows-sandbox-configure-using-wsb-file?cid=kerryherger) can restrict network access and mapped folders. Reserve untrusted code and desktop control for a future isolated guest.
- [Sysinternals Desktops](https://learn.microsoft.com/en-us/sysinternals/downloads/desktops) separates the visible desktop, with limits on moving windows. Avoid switching user desktops for a document task.
- [Playwright browser contexts](https://github.com/microsoft/playwright/blob/main/docs/src/browser-contexts.md) separate state for parallel tests. Give each job its own process, result and time limit.
