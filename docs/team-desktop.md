# Jump Master · a team on one PC

This is the delivery plan. A row describes a proposed change until its code is merged, packaged and verified. Keep this work separate from the older installer rename. Start on Windows 11 x64 and preserve the current account's settings and routines.

## One end-to-end acceptance test

On Monday, open the workspace and find Friday's saved project brief. Have a researcher, analyst and writer work concurrently with independently approved inputs. Watch progress, cancel one job, edit another answer yourself and ask an independent reviewer to compare their conclusions. Preview an updated report and restore yesterday's version. Demonstrate the recurring steps once, change the client name and rehearse the next run. An optional coach catches a duplicate action. No email goes out until the user sees the recipient, attachments and final body and approves that exact send.

## PR sequence

Each row is a reviewable unit. Build a narrow, usable path across the five features first. Extend the boundary from workspace documents to other apps only after the corresponding privacy and recovery tests pass.

| Order | Build | Exit test |
|---|---|---|
| 1 | A workspace in the existing Windows app. An explicit save stores a named project note or an answer under Windows user encryption. Search and reopen after restart. Delete one item or clear everything. | A second launch finds a phrase. Inspect the encrypted file for the sample phrase. Denied writes and corrupt data leave the prior file untouched. |
| 2 | Time Machine for workspace documents. Preview old and new content. Track authorship and revision order. Restore a chosen revision as a new edit. | Edit twice, preview, cancel and restore. An old preview cannot overwrite a newer version. Deletion removes retained versions too. |
| 3 | Teach by example. Record only supported edits the user explicitly demonstrates. Expose variables and an ordered recipe, rehearse on a fresh document and save only after review. | Apply to two different clients. Missing input, an ambiguous match or a failed step aborts without writing. Undo the approved result. |
| 4 | Optional coach for the open document. Surface concrete problems while editing, explain the evidence, allow dismissal and keep the default quiet. | Seed a mistake, correct it and verify the hint disappears. No observation outside the open editor. Disabling stops all advice. |
| 5 | Parallel desk for text work. Choose a model and review what will be sent. Run separate workers, show status, cancel and edit outputs. Transfer an answer into another job explicitly. | Overlapping jobs produce separate results. One worker fails without taking down the others. Closing leaves no processes or partial automatic writes. |
| 6 | Connect all five paths. Turn a worker draft into a versioned brief, revise with a saved recipe and recall it by project. Document an offline walkthrough and support keyboard-only use. | Repeat the walkthrough with no credentials, then with a local test provider. Check light and dark themes, screen scaling and upgrade compatibility. |

## Expansion after the first usable paths

| Order | Work and dependencies | Proof required before enabling |
|---|---|---|
| 7 | File checkpoints after 2. Add user-selected text files, diff view, atomic replacements, expected hashes and crash recovery. Later add folder moves with a per-item journal. | Race an external edit, simulate disk full, interrupt mid-batch, test links and collisions. Preserve newer work and offer selective recovery. |
| 8 | Permissioned recall after 1. Import selected folders and meeting notes with source links, retention controls and exclusions. Build a local index and optional semantic retrieval. | Removing a source purges derived entries and indexes. Test private mode, screen lock, encrypted backups and deletion. Never send matches to a provider implicitly. |
| 9 | Teach across apps after 3. Opt-in recording with an always-visible stop control. Convert UI Automation events to named controls and variables. Reuse the existing routine gate and fresh target validation. | Move controls and change windows. Stop on duplicate, hidden or changed targets. Suppress passwords and sensitive entry. Rehearse without input before replay. |
| 10 | Screen coach after 4 and 9. Limit observation to explicitly shared apps. Add spreadsheet range checks, unsaved work warnings and source-linked meeting preparation. | Fixture workbooks with known errors, false-positive review, no feedback while presenting or locked, measurable CPU and notification budgets. |
| 11 | Isolated desktops after 5. Capability-check the Windows host. Start with two disposable guest environments with separate files, identities and browsers. Provide live thumbnails, takeover, pause and a kill switch. | No sharing by default. Demonstrate cross-guest denial, cleanup after a host crash, separate input, bounded memory and no data remaining in a recycled guest. |
| 12 | Delegation after 5 and 11. Turn a goal into an editable graph with dependencies, budgets, handoffs and independent verification. | Rejection blocks dependent actions. Test cycles, retries, duplicate completions, conflicting evidence and one failed guest. |
| 13 | Scheduling after 7, 9 and 12. Per-skill triggers, expiry, skip on lock, disable all, dry-run by default and a morning review queue. | No duplicated run after a restart or time change. Never replay approvals or run an irreversible step unattended. |
| 14 | Sharing after 9. Export declarative recipes with a manifest and sample inputs. Review imports, version and sign releases, add revocation before a community catalog. | Reject embedded code and unexpected permissions. No captured personal data or credentials in the export. |
| 15 | Weekly briefing after 8, 10 and 12. Add read-only calendar and mail adapters with separately granted access. Generate drafts with evidence links and a change preview. | A revoked connector stops immediately. Untrusted content cannot approve a tool call. Send and purchase always require final review. |

## Release rules

- Local first. No background screen history, global input hook, cloud account, model spend, scheduled job or connector grant as a consequence of opening the workspace.
- Stop cancels pending work and shows what already happened. Distinguish a reversible local change, a compensating action and an irreversible external action before starting.
- Treat model output and imported material as data. Keep prompts, keys, recordings and labels out of diagnostics. Test with synthetic projects and disposable windows.
- Measure time to first useful output, completion, cancellations, idle CPU and memory against main on the same machine. Compare other products only with equivalent tasks, permissions and reported failure rates.
- Each PR describes the boundary it implements, reproduction steps and remaining limitations. The release gate includes a clean Windows install, upgrade, offline run, accessibility checks and recovery drills.

