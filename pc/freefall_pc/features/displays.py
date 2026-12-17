"""Sharing one whole display (issue 23) or the whole desktop.

The app list offers each connected display ("Display 2 · 2560 × 1440") as
well as the primary screen, the whole desktop and the running apps
(pc/features/DisplayShare.cs). When the person picks a display the request
carries

    "display": {"number": 2, "bounds": [-2560, -200, 2560, 1440]}

validated by request.check_display: no app is bound, and the offline demo
and local commands never get it. Every other mode may share a display, as
the original shares the whole screen in every mode. The client starts with
`--display N --display-bounds X,Y,W,H` (hooks.OPTION_FLAGS). It refuses the
run when display N is not connected or the layout changed since the choice,
pins display N to that monitor for the whole run, plans every frame through
the same frame plan (password fields and hidden apps blacked out), and ends
the run when the display is unplugged. Frames of a chosen display carry their
`region`, so Guide pointers and marks land on that display (activity.py,
marks.py).

`"whole": true` shares the whole desktop: the client starts with `--desktop`
and each frame is the display that holds the front window, chosen again for
every frame, so the person and the model can move between apps and displays.
"""
from freefall_pc import hooks, request

hooks.request_field("display", validate=request.check_display)


def check_whole(value, req):
    if value is not True:
        raise ValueError("Choose the whole desktop again.")
    if req.get("app"):
        raise ValueError("Share one app or the whole desktop, not both.")
    if req.get("vendor") in ("fake", "controls"):
        raise ValueError("The whole desktop needs a model service.")


hooks.request_field("whole", validate=check_whole)


def chosen(ctx):
    value = ctx.request.get("display")
    return value if isinstance(value, dict) else None


@hooks.client_options
def display(ctx):
    value = chosen(ctx)
    if value is None:
        return []
    return ["--display", str(value["number"]), "--display-bounds", ",".join(str(v) for v in value["bounds"])]


@hooks.client_args
def whole(ctx):
    return ["--desktop"] if ctx.request.get("whole") is True else []
