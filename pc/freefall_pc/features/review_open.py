"""Approved opening of apps, folders and links (#18).

Opening something is how an assistant could leave the one app the person
shared, so nothing opens unless the person approved that exact target:

- in the sharing review: request field `open_allowed`, up to 5 targets the
  desktop app found in the person's own request ("Open Downloads and ...")
  and listed in the approval dialog. Each must appear in the task text;
  anything else refuses the request.
- or in a single-use review of that very command (review.py: the safety
  gate asked to confirm it, the person chose Allow once, and review.py
  bound the command with `reviewed_seq`).

This hook runs after review.py's (module name order). For every `open` line
the brain sends it removes any `open_approved` the brain may have set, and
sets it to the line's exact target only when one of the two approvals
covers it. Otherwise the line never reaches the native client: the brain
gets a refusal it can recover from (`open_not_approved`). The client opens
nothing without `open_approved` equal to the line's target, checks its own
rules first (clients/core/src/open.rs: an app Start lists, a local folder,
an https link; never a shell, a script, a network path, another scheme or
arguments) and stays bound to the shared app whatever opens.

The client gets `--open` only from the desktop app in Background, the only
mode that acts. Guide and Dry run open nothing.
"""
import re

from freefall.commands import Command, parse_line
from freefall_pc import events, hooks

MAX_ALLOWED = 5
MAX_TARGET = 260


def _norm(text):
    """One spelling for comparing a target the person named with a line's."""
    t = " ".join(str(text).split()).lower()
    t = re.sub(r"^(the|my)\s+", "", t)
    t = re.sub(r"\s+(folder|app|application)$", "", t)
    t = re.sub(r"^https://(www\.)?", "", t)
    return t.rstrip("/")


def _key(text):
    """What an approval covers: a link approves that link only, a name or a
    folder never a link of the same spelling (and the other way round)."""
    link = " ".join(str(text).split()).lower().startswith("https://")
    return ("link" if link else "name", _norm(text))


def check_allowed(value, req):
    if not isinstance(value, list) or len(value) > MAX_ALLOWED:
        raise ValueError("Choose at most 5 things Freefall may open.")
    if value and not (req.get("desktop") is True and req.get("mode") == "background"):
        raise ValueError("Opening apps, folders and links needs Background.")
    task = _norm(req.get("task") or "")
    for item in value:
        if not isinstance(item, str) or not 0 < len(item) <= MAX_TARGET or not item.isprintable():
            raise ValueError("Something Freefall may open is not a plain name, folder or link.")
        norm = _norm(item)
        if not norm or norm not in task:
            raise ValueError("Freefall may open only what your request names.")


hooks.request_field("open_allowed", validate=check_allowed)


def _enabled(ctx):
    return ctx.request.get("desktop") is True and ctx.request.get("mode") == "background"


@hooks.client_args
def flags(ctx):
    return ["--open"] if _enabled(ctx) else []


@hooks.memory_lines
def planner_note(ctx):
    if not _enabled(ctx):
        return None
    app = ctx.request.get("app") or "the shared app"
    return (
        'On this PC, open "..." opens only: an app by the exact name the Start menu shows (open "Notepad"); '
        'a folder (open "Downloads", "Documents", "Desktop", "Pictures", "Music", "Videos", or a full path '
        'such as open "C:\\\\Users\\\\me\\\\Reports"); or an https link in the default browser '
        '(open "https://example.com"). It opens only what the user named in the request or approves when asked; '
        "anything else is refused. Never open a shell, a script, an installer, a file, a network path or any "
        "other kind of link, and never add arguments. Opening an app does not let you see or act in it: you "
        f"still work only in {app}. If the task needs another app, say so with say."
    )


def _target(line):
    cmd = parse_line(line, width=1, height=1) if isinstance(line, str) else None
    return cmd.args["text"] if isinstance(cmd, Command) and cmd.verb == "open" else None


@hooks.on_brain_message("computer.commands")
def approve(ctx, event):
    try:
        cmds = event["data"].get("cmds") or []
        allowed = {_key(a) for a in ctx.request.get("open_allowed") or []}
        keep, refused = [], []
        for cmd in cmds:
            cmd.pop("open_approved", None)  # only this hook sets it
            target = _target(cmd.get("line"))
            if target is None:
                keep.append(cmd)
                continue
            if not _enabled(ctx):
                keep.append(cmd)  # Guide, Dry run: the client plans it and opens nothing
                continue
            reviewed = cmd.get("reviewed_seq") is not None
            if reviewed or _key(target) in allowed:
                cmd["open_approved"] = target
                keep.append(cmd)
            else:
                refused.append(cmd.get("cmd_id"))
        if not refused:
            return None
        events.log("review_open: an open line the person did not approve was refused")
        ctx.send_to_brain("computer.command.results", {"results": [
            {"cmd_id": cmd_id, "ok": False,
             "error": "open_not_approved: the user did not name this in the request or approve it"}
            for cmd_id in refused]})
        if not keep:
            return hooks.DROP
        event["data"]["cmds"] = keep
        return event
    except Exception as exc:  # noqa: BLE001 - a safety hook never passes a line on by failing
        events.log("review_open failed: " + repr(exc)[:300])
        ctx.stop()
        return hooks.DROP
