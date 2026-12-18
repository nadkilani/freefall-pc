# Undo several Workspace file edits

Open **Workspace → Files** and choose the oldest change you want to undo. **Preview undo** shows the number of saved changes on that file. Review the combined difference before choosing **Write file**.

Jump Master checks each link in the file history, then checks the file identity and current bytes again while it holds exclusive access. One write restores the earlier version and records the previous contents for recovery. A gap, external change or full history can prevent restoration. Use **Open original as draft** to inspect a checkpoint safely.

This applies to local Workspace text and Markdown edits. It cannot undo arbitrary app actions, sends or purchases.
