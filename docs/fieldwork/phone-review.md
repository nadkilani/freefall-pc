# Phone review

In a board with 1–24 items, choose Phone review. Examine the exact plain text excerpts before exporting. Transfer the unencrypted HTML page privately to a browser that supports local JavaScript and downloads. Return feedback.txt and choose Read feedback on the unchanged view. Review the new note before saving. No automatic sync, remote approval or control of your PC. Anyone with the file can read its contents or propose feedback.

## What shaped the design

- [Power Automate mobile](https://learn.microsoft.com/en-us/power-automate/mobile/manage-approvals) offers simple review choices. Present a decision and short comment per item.
- [Remote Desktop](https://learn.microsoft.com/windows-server/remote/remote-desktop-services/remotepc/remote-desktop-allow-access) allows broad access to a running PC. Limit this exchange to a bounded copy of one view.
- [ntfy access controls](https://docs.ntfy.sh/config/) highlight the need to scope remote permissions. No listener or remote execution. A matching fingerprint detects changes to the displayed content but cannot authenticate a reviewer.
