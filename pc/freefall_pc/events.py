"""Event lines for the UI: one JSON object per line on stdout.

Every line has `kind` and `text`. The UI handles step, summary, reply, point,
error, stopped and done, and ignores kinds it does not know, so a feature can
add its own kinds (register a handler in C# with `On("kind", ...)`).
"""
import json
import re
import sys
import threading

_lock = threading.Lock()

# The engine under this app still calls itself Freefall in a few messages it
# writes for people (the Mac app's name). On their way to this app those words
# become the app's own name. Word-bounded and case-sensitive, so a path such as
# ~/.freefall or a package name stays as it is. Only the kinds below are prose
# the app shows as its own words: steps, points and reports quote commands and
# text verbatim, and the person's own words are never changed.
_OLD_NAME = re.compile(r"\bFreefall(?: PC)?\b")
APP_NAME = "Jump Master"
PROSE = frozenset((
    "reply", "summary", "error", "stopped", "done", "question", "paused",
    "usage_limit", "frames_held", "guide_act", "time_left", "completed",
    "speech.status", "speech.error",
))
PROSE_FIELDS = ("error", "problem")


def app_words(text):
    """`text` with the engine's old name replaced by this app's name."""
    return _OLD_NAME.sub(APP_NAME, text) if isinstance(text, str) else text


def report(kind, text="", **attrs):
    text = str(text)
    if kind in PROSE:
        text = app_words(text)
    for k in PROSE_FIELDS:
        if k in attrs:
            attrs[k] = app_words(attrs[k])
    line = json.dumps(dict(kind=kind, text=text[:4000], **attrs))
    with _lock:
        print(line, flush=True)


def log(text):
    """A diagnostic line on stderr. The UI never shows stderr to the user."""
    with _lock:
        print("freefall_pc: " + str(text)[:2000], file=sys.stderr, flush=True)
