"""Keep the desktop's topmost companion clear of the whole pointer batch."""
import asyncio
import uuid

from freefall_pc import hooks


def validate(value, req):
    if value is not True or req.get("mode") not in ("background", "drive"):
        raise ValueError("Unexpected toolbar setting.")


hooks.request_field("avoid_toolbar", validate)


@hooks.on_op("toolbar_ready")
def ready(ctx, msg):
    pending = ctx.state.get("toolbar", {}).get(msg.get("id"))
    if pending is not None and not pending.done():
        pending.set_result(msg.get("clear") is True)


async def clear(ctx, points):
    token = uuid.uuid4().hex
    tickets = ctx.state.setdefault("toolbar", {})
    pending = tickets[token] = asyncio.get_running_loop().create_future()
    try:
        ctx.emit("toolbar_check", id=token, points=points)
        return await asyncio.wait_for(pending, timeout=1.5) and not ctx.stopping
    except asyncio.TimeoutError:
        return False
    finally:
        tickets.pop(token, None)
