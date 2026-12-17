"""Pause on manual takeover (issue 2).

In Drive the person's own input takes over: the client NACKs what is queued
with scope `user-input`, releases what it held and the session goes on, so
this worker reports nothing that would end it (the UI stops the worker on
`paused`). Background acts in the app without the pointer and has no takeover;
a client that still ends a Background run on the person's input gets `paused`
and the UI shows Resume, a new task whose context holds the steps that already
ran (`completed`, from acknowledged results). Esc twice NACKs with scope
`escape`: that is a stop, in every mode.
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
    if event["data"].get("scope") != "user-input":
        ctx.emit("stopped")
    elif ctx.request.get("mode") != "drive":
        ctx.emit("paused")


@hooks.on_client_message("computer.command.results")
def acknowledged(ctx, event):
    actions = _state(ctx)["actions"]
    for result in event["data"].get("results") or []:
        action = actions.pop(result.get("cmd_id"), None)
        if action and result.get("ok"):
            ctx.emit("completed", action)
