"""Pause on manual takeover (issue 2).

In Background the Windows client watches only the selected app. When the user
clicks, scrolls or types in it, the client NACKs what is queued with scope
`user-input` and ends: this worker reports `paused` and the UI shows Resume.
Resume is a new, approved task; the steps that already ran (`completed`, from
acknowledged results) go into its context so the model does not repeat them.
Esc twice NACKs with scope `escape`: that is a stop.
"""
from freefall_pc import hooks


def _state(ctx):
    return ctx.state.setdefault("pause", {"actions": {}})


@hooks.on_brain_message("computer.commands")
def remember(ctx, event):
    """The lines that act, by command id, until the client acknowledges them."""
    actions = _state(ctx)["actions"]
    for cmd in event["data"].get("cmds") or []:
        line = cmd.get("line", "")
        if line.split(" ", 1)[0] not in ("say", "done", "wait"):
            actions[cmd.get("cmd_id")] = line


@hooks.on_client_message("computer.input.nack")
def taken_over(ctx, event):
    ctx.emit("paused" if event["data"].get("scope") == "user-input" else "stopped")


@hooks.on_client_message("computer.command.results")
def acknowledged(ctx, event):
    actions = _state(ctx)["actions"]
    for result in event["data"].get("results") or []:
        action = actions.pop(result.get("cmd_id"), None)
        if action and result.get("ok"):
            ctx.emit("completed", action)
