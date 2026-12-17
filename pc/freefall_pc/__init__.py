"""The Jump Master worker: one authenticated desktop task per process.

`pc/bridge.py` is the entry point the desktop app starts. The modules here:

- `events`    JSON event lines on stdout for the UI (`report`).
- `request`   request validation and the brain `Config` (`configure`).
- `hooks`     the registry feature modules use (fields, config, ops, messages,
              memory lines, lifecycle).
- `context`   the per-task object handed to every hook (`TaskContext`).
- `control`   control lines from the UI on stdin after the request.
- `activity`  the WebSocket wrapper between the brain and the native client.
- `worker`    the run loop and `main()`.
- `features/` one module per feature, imported at startup in sorted order.

Nothing here imports a Windows-only module at import time, so the package
and its tests run on any OS. See pc/ARCHITECTURE.md.
"""
import time as _time

# When this process began loading the worker (bridge.py imports this package
# first): the Live start timings count the worker's own start from here.
STARTED = _time.perf_counter()
