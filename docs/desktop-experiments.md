# Jump Master on Windows | Ten experiments

These are development branches. The public release may predate them. Each linked PR includes a field note under `docs/fieldwork` with three product or engineering references, a design decision and a way to try it. Each row describes a running implementation and the test that would justify expanding its scope.

| Area | What you can try | Next test before expanding |
| --- | --- | --- |
| [Teaching #156](https://github.com/nadkilani/jump-master/pull/156) | Give two labels a shared input, review both resolved controls and rehearse. | Move, translate and duplicate controls across supported apps. Require unique targets and verify the resulting app state before adding branches or automatic retries. |
| [Memory #157](https://github.com/nadkilani/jump-master/pull/157) | Search for a decision in an earlier snapshot and use the matching version. | Test opt-in links to tabs and drafts, project exclusions and deletion of every derived entry. A removed document must never reappear from a cache. |
| [Recovery #158](https://github.com/nadkilani/jump-master/pull/158) | Combine selected earlier files with newer ones in a separate verified folder. | Simulate a crash, disk exhaustion and a concurrent external edit. Journal only reversible operations with expected before and after hashes. Show irreversible operations separately. |
| [Native execution #159](https://github.com/nadkilani/jump-master/pull/159) | Snap a selected app left or right, center it and undo the last move. | Benchmark end-to-end spoken requests on real windows with different scaling, slow responses and ambiguous names. Report latency and success rate together. |
| [Background work #160](https://github.com/nadkilani/jump-master/pull/160) | Run three local readers concurrently and stop incomplete work. | Before granting app control, use two disposable guests with separate test accounts. Verify cross-guest access denial, input separation, cancellation and crash cleanup. |
| [Guidance #161](https://github.com/nadkilani/jump-master/pull/161) | Follow a saved lesson one target at a time, repeat or end it. | Detect a confirmed state change in the selected app, then compare it with the learner's confirmation. Never treat a pointer as proof. |
| [Sharing #162](https://github.com/nadkilani/jump-master/pull/162) | Inspect the steps and fingerprint of a local playbook, import without running and bind fresh targets. | Verify a signed package from a trusted author, reject revoked versions and show permission changes on upgrade before starting a catalog. |
| [Daily review #163](https://github.com/nadkilani/jump-master/pull/163) | See overdue checks, open the exact note and review suggestions separately. | Measure missed deadlines and false positives with opt-in calendar samples. Prove quiet hours and dismissal survive restart before delivering reminders. |
| [Boards #164](https://github.com/nadkilani/jump-master/pull/164) | Build a board from a short description, adjust sections, save and reopen. | Add an explicit data-source picker and typed calculations. Test stale data, spreadsheet errors and source deletion before supporting external dashboards. |
| [Phone review #165](https://github.com/nadkilani/jump-master/pull/165) | Exchange a board excerpt and a feedback draft with a mobile browser. | Test physical devices, revocation, expiry, replay resistance and lost-device recovery before any network-based approvals. Treat current files as untrusted text. |

## Review order

The workspace series is #157 → #158 → #160 → #163 → #164 → #165. The playbook series is #155 → #156 → #161 → #162. #159 and the Windows regression fixes in #166 are independent. Use merge commits for stacked branches or rebase their children after a squash.

## First product trial

Start with a weekly report. Give participants two versions of the sample project from the local preview, a planted spreadsheet issue and two practice windows. Ask them to recover one old decision, prepare a report, return a review comment and repeat a routine with a different label. Log completion, corrections, wall time, unwanted clicks and whether the user could recover. A completion message alone is insufficient evidence.

The next investment should follow observed failures in this trial. Stop expanding scope if a wrong target receives input, a user loses an edit or a deleted project remains searchable.
