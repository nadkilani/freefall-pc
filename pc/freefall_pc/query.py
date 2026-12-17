"""`bridge.py --query <name> [args]`: one question from the settings page (a
model list, a sign-in check), answered with one JSON line on stdout.

No task and no request: nothing is read from stdin, no key is passed, and the
environment is scrubbed of every FREEFALL_* setting and provider key first, as
for a task. A feature answers with hooks.settings_query(name)."""
import json
import sys

from . import hooks
from .worker import scrub_environment


def answer(name, args):
    scrub_environment()
    hooks.load_features()
    fn = hooks.registry().queries.get(name)
    if fn is None:
        return {"ok": False, "error": "Unknown question."}
    try:
        result = fn(list(args))
    except ValueError as exc:
        return {"ok": False, "error": str(exc)[:300]}
    except Exception as exc:  # noqa: BLE001 - the page shows a plain problem, never a trace
        print("freefall_pc: query " + name + " failed: " + repr(exc)[:300], file=sys.stderr, flush=True)
        return {"ok": False, "error": "Jump Master could not answer this. Try again."}
    out = {"ok": True}
    out.update(result or {})
    return out


def main(argv):
    name, args = (argv[0], argv[1:]) if argv else ("", [])
    result = answer(name, args)
    sys.stdout.write(json.dumps(result) + "\n")
    sys.stdout.flush()
    sys.exit(0 if result.get("ok") else 1)
