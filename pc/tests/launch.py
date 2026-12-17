"""Test launcher: runs pc/bridge.py as the desktop app does, after setting the
test-only overrides by import (never through the environment or the request).

    python -I -B launch.py SETTINGS_JSON

SETTINGS_JSON: {"client": path of the native client, "scripts": {model: reply
or list of replies} for freefall.providers.fake.SCRIPTS, "features": extra
feature files to run after pc/freefall_pc/features (test features), "trace": a
file that gets one JSON line per message between brain and client}.
"""
import json
import os
import runpy
import sys

PC = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.append(PC)

from freefall.providers import fake  # noqa: E402
from freefall_pc import hooks, worker  # noqa: E402

settings = json.loads(sys.argv[1])
worker._client_path = settings["client"]
fake.SCRIPTS.update(settings.get("scripts") or {})
hooks.load_features()
for path in settings.get("features") or []:
    runpy.run_path(path, run_name="test_feature")

trace = settings.get("trace")
if trace:
    out = open(trace, "a", encoding="utf-8", buffering=1)

    def record(direction):
        # Registered after every feature: sees what the other side receives.
        def hook(ctx, event):
            out.write(json.dumps({"dir": direction, "event": event}) + "\n")
        return hook

    hooks.on_client_message(record("to_brain"))
    hooks.on_brain_message(record("to_client"))

    @hooks.on_end
    def finished(ctx, outcome):
        names = sorted(n for n in os.environ if n.startswith("FREEFALL_") or "API_KEY" in n or n.endswith("_KEY"))
        out.write(json.dumps({"dir": "end", "outcome": outcome, "env": names, "pid": os.getpid()}) + "\n")

sys.argv = [os.path.join(PC, "bridge.py")]
runpy.run_path(sys.argv[0], run_name="__main__")
