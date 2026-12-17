"""Action pace (#14): how fast Jump Master's own clicks and typing go out.

Request field `pace`: "normal" (the default, today's timing) or "slow" (a
pause of about a second before each step, typing a character at a time).
Slow reaches the native client as `--pace-slow` in Background and Drive, the
modes that post input; Guide and Dry run post nothing, so there is nothing
to slow down. The pace never changes the provider, the model, confirmations
or any check: the client re-checks the target after each pause and stops a
slow line at once on Esc twice or a takeover (clients/core/src/pace.rs).
"""
from freefall_pc import hooks

PACES = ("normal", "slow")


def check(value, req):
    if value not in PACES:
        raise ValueError("Choose an action pace: normal or slow.")


hooks.request_field("pace", validate=check)


@hooks.client_args
def flags(ctx):
    if ctx.request.get("pace") == "slow" and ctx.request.get("mode") in ("background", "drive"):
        return ["--pace-slow"]
    return []
