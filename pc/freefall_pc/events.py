"""Event lines for the UI: one JSON object per line on stdout.

Every line has `kind` and `text`. The UI handles step, summary, reply, point,
error, stopped and done, and ignores kinds it does not know, so a feature can
add its own kinds (register a handler in C# with `On("kind", ...)`).
"""
import json
import sys
import threading

_lock = threading.Lock()


def report(kind, text="", **attrs):
    line = json.dumps(dict(kind=kind, text=str(text)[:4000], **attrs))
    with _lock:
        print(line, flush=True)


def log(text):
    """A diagnostic line on stderr. The UI never shows stderr to the user."""
    with _lock:
        print("freefall_pc: " + str(text)[:2000], file=sys.stderr, flush=True)
