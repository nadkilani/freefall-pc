"""Sharing one whole display (issue 23).

The app list offers each connected display ("Display 2 · 2560 × 1440") as
well as the primary screen and the running apps (pc/features/DisplayShare.cs).
When the person picks one and approves it, the request carries

    "display": {"number": 2, "bounds": [-2560, -200, 2560, 1440]}

validated by request.check_display: no app is bound, and the offline demo,
local commands and Background (which need one app) never get it. The client
starts with `--display N --display-bounds X,Y,W,H` (hooks.OPTION_FLAGS). It
refuses the run when display N is not connected or the layout changed since
the choice, pins display N to that monitor for the whole run, plans every
frame through the same frame plan (password fields and hidden apps blacked
out), and ends the run when the display is unplugged: it never moves to
another display. Frames of a chosen display carry their `region`, so Guide
pointers and marks land on that display (activity.py, marks.py)."""
from freefall_pc import hooks, request

hooks.request_field("display", validate=request.check_display)


def chosen(ctx):
    value = ctx.request.get("display")
    return value if isinstance(value, dict) else None


@hooks.client_options
def display(ctx):
    value = chosen(ctx)
    if value is None:
        return []
    return ["--display", str(value["number"]), "--display-bounds", ",".join(str(v) for v in value["bounds"])]
