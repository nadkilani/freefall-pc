"""One authenticated desktop request. Only this process gets the selected API key.

The desktop app runs `python.exe -I -B bridge.py` in the runtime folder; the
logic is in the freefall_pc package beside this file (pc/ARCHITECTURE.md).
"""
import os
import sys

# -I keeps the script's folder off sys.path. Add this file's own folder, and
# only that, after the standard library, so freefall_pc is found beside it.
_here = os.path.dirname(os.path.realpath(__file__))
if not any(os.path.realpath(p or os.curdir) == _here for p in sys.path):
    sys.path.append(_here)

from freefall_pc.request import CLOUD, LOCAL, configure, control_script  # noqa: E402,F401
from freefall_pc.worker import job_guard, main, run  # noqa: E402,F401

if __name__ == "__main__":
    if sys.argv[1:2] == ["--query"]:  # the settings page asks: no task, no key
        from freefall_pc.query import main as query  # noqa: E402
        query(sys.argv[2:])
    else:
        main()
