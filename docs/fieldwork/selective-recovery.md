# Selective recovery

In Project history → Recover files, choose earlier files. Optionally include the other supported files currently on disk. Recovery writes a separate unencrypted folder and checks its contents against the chosen bytes. The same project size limits apply. Interrupted writes may leave a partial folder. External actions such as sending mail cannot be rolled back here.

## What shaped the design

- [Windows File History](https://support.microsoft.com/en-us/windows/experience/backup-recovery/backup-and-restore-with-file-history) recovers older versions. Offer a separate destination and file-level selection.
- [Git revert](https://git-scm.com/docs/git-revert.html) keeps earlier work accessible. Build a new combined copy and leave both inputs intact.
- [restic restore](https://restic.readthedocs.io/en/stable/050_restore.html) offers a preview before restoration. Show the chosen paths and sizes and verify output bytes after writing.
