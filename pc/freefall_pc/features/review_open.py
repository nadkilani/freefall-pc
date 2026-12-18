"""Opening apps, folders and links (#18), as the original Mac app does.

In every acting mode (Background and Drive) an `open` line goes through the
brain's normal safety gate like any other step, and nothing else: no list of
names from the request and no limit on how many things open. The original
opens apps, folders, http and https links and mailto drafts; so does this.
What stays refused, here and again in the client (clients/core/src/open.rs):
a shell or a script interpreter, a script file, and any other kind of link.
Those never reach the client; the brain gets a refusal it can recover from
(`open_refused`).

For every `open` line the brain sends, this hook removes any `open_approved`
the brain may have set and sets it to the line's exact target, which the
client requires before it opens anything. The client opens in the background
in Background and brings the app to the front in Drive.

The client gets `--open` in Background and Drive. Guide and Dry run open
nothing: the line goes on unapproved and the client only plans it.

Request field `open_allowed` (old desktop apps): accepted and ignored.
"""
import re

from freefall.commands import Command, parse_line
from freefall.open_links import SCHEME, link_error
from freefall_pc import events, hooks
from freefall_pc.request import ACTING

# Programs that run commands or scripts: never opened (the original's gate
# denies these too), whatever the spelling ("cmd", "cmd.exe", a full path).
SHELLS = frozenset({
    "cmd", "command", "powershell", "powershell_ise", "pwsh", "wsl", "bash", "sh", "wt", "windowsterminal",
    "terminal", "windows terminal", "command prompt", "windows powershell", "wscript", "cscript", "mshta",
    "rundll32", "regsvr32", "msiexec", "certutil", "bitsadmin", "installutil", "msbuild", "schtasks", "at",
    "reg", "regedit", "conhost", "python", "pythonw", "py", "node", "perl", "ruby", "java", "javaw",
})
SCRIPTS = (".bat", ".cmd", ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".hta", ".msi",
           ".msp", ".scr", ".com", ".pif", ".lnk", ".reg", ".py", ".pyw", ".sh", ".jar", ".cpl", ".inf")


def check_allowed(value, req):
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError("Something Jump Master may open is not a plain name, folder or link.")


hooks.request_field("open_allowed", validate=check_allowed)


def _enabled(ctx):
    return ctx.request.get("desktop") is True and ctx.request.get("mode") in ACTING


@hooks.client_args
def flags(ctx):
    return ["--open"] if _enabled(ctx) else []


@hooks.memory_lines
def planner_note(ctx):
    # A desk says what `open` does there itself (features/desk.py).
    if not _enabled(ctx) or ctx.request.get("desk"):
        return None
    front = ("It comes to the front, and you can act in it."
             if ctx.request.get("mode") == "drive" else
             f"It opens in the background: you still work only in {ctx.request.get('app') or 'the shared app'}.")
    return (
        'On this PC, open "..." opens an app by the name the Start menu shows (open "Notepad"); a folder '
        '(open "Downloads", or a full path such as open "C:\\\\Users\\\\me\\\\Reports"); an http or https '
        'link in the default browser (open "https://example.com"); or a mailto draft. ' + front + " "
        "Never open a shell, a script or an installer, never add arguments, and use no other kind of link."
    )


def refusal(target):
    """Why `target` is never opened, or None."""
    text = " ".join(str(target).split())
    if SCHEME.match(text) and not re.match(r"^[a-zA-Z]:[\\/]", text):
        return link_error(text)  # open_scheme_refused or open_invalid_url, or None
    name = re.split(r"[\\/]", text.strip('"'))[-1].lower()
    stem = name[:-4] if name.endswith(".exe") else name
    if stem in SHELLS or text.lower() in SHELLS or name.endswith(SCRIPTS):
        return "open_refused: shells, scripts and installers are never opened"
    return None


def _target(line):
    cmd = parse_line(line, width=1, height=1) if isinstance(line, str) else None
    return cmd.args["text"] if isinstance(cmd, Command) and cmd.verb == "open" else None


@hooks.on_brain_message("computer.commands")
def approve(ctx, event):
    try:
        cmds = event["data"].get("cmds") or []
        keep, refused = [], []
        for cmd in cmds:
            cmd.pop("open_approved", None)  # only this hook sets it
            target = _target(cmd.get("line"))
            if target is None or not _enabled(ctx):
                keep.append(cmd)  # Guide, Dry run: the client plans it and opens nothing
                continue
            why = refusal(target)
            if why is None:
                cmd["open_approved"] = target
                keep.append(cmd)
            else:
                refused.append((cmd.get("cmd_id"), why))
        if not refused:
            return None
        events.log("review_open: a shell, a script or another kind of link was not opened")
        ctx.send_to_brain("computer.command.results", {"results": [
            {"cmd_id": cmd_id, "ok": False, "error": why} for cmd_id, why in refused]})
        if not keep:
            return hooks.DROP
        event["data"]["cmds"] = keep
        return event
    except Exception as exc:  # noqa: BLE001 - a safety hook never passes a line on by failing
        events.log("review_open failed: " + repr(exc)[:300])
        ctx.stop()
        return hooks.DROP
