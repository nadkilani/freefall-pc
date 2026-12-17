"""Fixture-only foreground gestures (issue 10): a pointer preview.

Only a development build (UI `-GestureTest`, Rust feature `fixture-gestures`)
sends a non-zero `gesture` field, and the core accepts it only for the
disposable fixture window with a local model (request.core_config) and only
while that window is in front (worker.session). Before each move, click or
drag reaches the client, the UI shows the line for 0.8 s.
"""
import asyncio

from freefall_pc import hooks


@hooks.on_brain_message("computer.commands")
async def preview(ctx, event):
    if not ctx.request.get("gesture"):
        return None
    for cmd in event["data"].get("cmds") or []:
        if cmd.get("line", "").split(" ")[0] in ("move", "click", "drag"):
            ctx.emit("preview", cmd["line"])
            await asyncio.sleep(.8)
    return None
