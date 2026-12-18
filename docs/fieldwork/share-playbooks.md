# Share playbooks

Export a saved playbook to a new local text file. Review the labels before sharing. To import, open New playbook → Import. Review and close, then reopen Playbooks to bind running apps and rehearse. The format accepts one to twelve named presses and whole-label parameters. No scripts, running process IDs, schedules or permissions travel with it. There is no public marketplace or publisher verification.

## What shaped the design

- [Power Automate flow sharing](https://learn.microsoft.com/en-us/power-automate/desktop-flows/manage) distinguishes using a workflow from ownership. Transfer a copy without account access or existing permissions.
- [Firefox legacy extension migration](https://blog.mozilla.org/addons/2018/08/21/timeline-for-disabling-legacy-firefox-add-ons/) shows the cost of evolving extension formats. Require an exact format version and reject unfamiliar steps.
- [GitHub Actions security guidance](https://docs.github.com/en/actions/reference/security/secure-use?learn=getting_started&learnProduct=Actions) encourages immutable references. Display a SHA-256 fingerprint of the exact reviewed file. Verify it independently with a trusted author. A digest alone cannot establish authorship.
