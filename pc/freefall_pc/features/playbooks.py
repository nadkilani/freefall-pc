"""A taught step must still resolve to one named control of the same role."""
import re

from freefall_pc import hooks
from freefall_pc.discovery import available, names, ROLES

COMMAND = re.compile(r"(?:click|tap|select)\s+(.+)", re.I)


def validate(value, req):
    if (not isinstance(value, str) or (value and value not in ROLES)
            or req.get("vendor") != "controls" or not req.get("app") or req.get("live")
            or req.get("routine") or req.get("mode") not in ("guide", "background")
            or not COMMAND.fullmatch(req.get("task", "").strip())):
        raise ValueError("Use one named Local command in the selected application.")


hooks.request_field("playbook_role", validate)


def match(task, expected, elements):
    parsed = COMMAND.fullmatch(task.strip().rstrip(".!?"))
    if not parsed:
        return None
    name = parsed[1].strip()
    if len(name) > 96 or not name.isprintable() or not name:
        return None
    controls = [e for e in elements if available(e) and name.casefold() in names(e)]
    if len(controls) != 1:
        return None
    role = controls[0].get("role")
    if role not in ROLES or (expected and role != expected):
        return None
    return name, role
