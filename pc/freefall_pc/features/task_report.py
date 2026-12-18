"""Task report: steps, errors and timings of one task (pc/features/TaskReport.cs).

Nothing is written here. When the brain finishes the task (or the task
fails) the worker sends the UI one `task_report` event with two renderings
of the same report:

  report     the default: no task text, no typed text, no key names, no
             labels or spoken text, no window titles, no screenshots
  detailed   the same with the step lines in full (the person ticks a box)

and the timing summary for the dashboard. The UI shows a preview and writes
the file only when the person picks a place and saves it.

A Live session (features/live.py) adds one plain line per request, verbs
and seconds only: `Heard to click: 0.8 s (heard to decided 0.6 s, found
0.01 s by list, clicked 0.2 s)`, and its report goes out when Live turns off.

Timings: the brain's six clocks per step (`clock.report`, milliseconds, on
time.perf_counter) and the worker's own step-to-result time, also on
time.perf_counter. A value nobody measured is written "unknown", never 0.
"""
import platform
import re
import statistics
import time

from freefall_pc import hooks

MAX_STEPS = 300
MAX_ERRORS = 30
MODES = {"dry-run": "Dry run", "guide": "Guide", "background": "Background"}
CLOCKS = (("obs", "screen to model"), ("net", "request"), ("inf", "model"), ("line", "line"),
          ("disp", "dispatch"), ("app", "app response"), ("fb", "feedback"))
LEFT_OUT = "(text left out)"
_NUMBER = re.compile(r"#?-?\d+(?:\.\d+)?")
# Verbs whose arguments are text or key names, never coordinates (aliases included).
_WORD_VERBS = {"type", "write", "say", "done", "finish", "note", "task", "open", "answer",
               "press", "key", "hotkey", "keypress", "hold", "release"}
_QUOTED = re.compile(r'"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'')


def safe_step(line):
    """A step line with only its verb and numbers: no typed text, key names or labels."""
    parts = str(line).split()
    if not parts:
        return ""
    verb, out = parts[0][:24], []
    words = verb.lower() in _WORD_VERBS
    for i, arg in enumerate(parts[1:]):
        # Numbers up to the first word only: after it they may be typed text.
        # A typing or key line keeps only its element (#N): `type 4821`, `press 5`.
        if not _NUMBER.fullmatch(arg) or (words and not (i == 0 and arg.startswith("#"))):
            out.append(LEFT_OUT)
            break
        out.append(arg)
    return " ".join([verb] + out)


def safe_error(text):
    """An error line without quoted text and with keys and token shapes scrubbed."""
    from freefall.redact import redact
    return " ".join(redact(_QUOTED.sub(LEFT_OUT, str(text))).split())[:300]


def full_text(text):
    from freefall.redact import redact
    return " ".join(redact(str(text)).split())[:500]


def ms(value):
    return "unknown" if value is None else f"{value:.1f} ms"


def median(values):
    known = [v for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
    return round(statistics.median(known), 1) if known else None


def _state(ctx):
    return ctx.state.setdefault("task_report", {
        "started": time.perf_counter(), "wall": time.time(), "steps": [], "by_id": {}, "errors": [], "ended": None})


@hooks.on_start
def start(ctx):
    _state(ctx)


@hooks.on_brain_message("computer.commands")
def commands(ctx, event):
    s = _state(ctx)
    now = time.perf_counter()
    for cmd in event.get("data", {}).get("cmds", []):
        if len(s["steps"]) >= MAX_STEPS:
            s["more"] = s.get("more", 0) + 1
            continue
        step = {"id": cmd.get("cmd_id"), "line": str(cmd.get("line", "")), "frame": cmd.get("frame_seq"),
                "sent": now, "result": None, "ok": None, "clocks": {}}
        s["steps"].append(step)
        if isinstance(step["id"], str):
            s["by_id"][step["id"]] = step


@hooks.on_client_message("computer.command.results")
def results(ctx, event):
    s = _state(ctx)
    now = time.perf_counter()
    for r in event.get("data", {}).get("results", []):
        step = s["by_id"].get(r.get("cmd_id")) if isinstance(r, dict) else None
        if step is not None and step["result"] is None:
            step["result"] = round((now - step["sent"]) * 1000, 1)
            step["ok"] = r.get("ok") is True
            code = r.get("code") or (r.get("error") if isinstance(r.get("error"), str) else None)
            if isinstance(code, str) and re.fullmatch(r"[a-z_]{1,40}", code):
                step["code"] = code


@hooks.on_brain_message("clock.report")
def clocks(ctx, event):
    data = event.get("data", {})
    step = _state(ctx)["by_id"].get(data.get("cmd_id"))
    if step is not None:
        # A later report adds the app response and feedback: keep the newest.
        step["clocks"] = {k: data.get(k) for k, _ in CLOCKS if isinstance(data.get(k), (int, float))}


@hooks.on_brain_message("error")
def error(ctx, event):
    s = _state(ctx)
    if len(s["errors"]) < MAX_ERRORS:
        s["errors"].append(str(event.get("data", {}).get("message", "The task failed.")))


def summary(steps):
    """Medians for the dashboard: screen to model, model to the first step of
    each screen, and step to app response. None where nothing was measured."""
    firsts, seen = [], set()
    for step in steps:
        if step["frame"] not in seen:
            seen.add(step["frame"])
            firsts.append(step)

    def model(step):
        c = step["clocks"]
        parts = [c.get(k) for k in ("net", "inf", "line", "disp")]
        return None if any(p is None for p in parts) else sum(parts)
    return {"screen_ms": median(s["clocks"].get("obs") for s in firsts),
            "model_ms": median(model(s) for s in firsts),
            "app_ms": median(s["clocks"].get("app") for s in steps)}


def live_lines(ctx):
    """The Live agent's request lines (LiveAgent.timings), or None outside Live."""
    agent = (ctx.state.get("live") or {}).get("agent")
    if agent is None:
        return None
    try:
        return [str(line)[:200] for line in agent.timings().get("lines", [])]
    except Exception:  # noqa: BLE001 - a report line is never a reason to fail the report
        return []


def render(ctx, outcome, detailed):
    """The report as plain text. Same input, same text."""
    import freefall
    s = _state(ctx)
    req = ctx.request
    took = (s["ended"] or time.perf_counter()) - s["started"]
    sums = summary(s["steps"])
    out = ["Jump Master task report",
           "Started: " + time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(s["wall"])),
           "Outcome: " + outcome,
           "Mode: " + MODES.get(req.get("mode"), "unknown"),
           "Model service: " + str(req.get("vendor", "unknown")),
           "Model: " + str(req.get("model", "") or "unknown"),
           "Shared: " + ("one app" if req.get("app") else "a desk (its own browser)" if req.get("desk")
                         else "the primary screen" if req.get("vendor") != "fake" else "the simulated screen"),
           "Freefall engine: " + getattr(freefall, "__version__", "unknown"),
           "Python: " + platform.python_version(),
           f"Duration: {took:.2f} s",
           "Left out: screenshots" + (", window titles" if detailed else
                                      ", the task, typed text, key names, labels, spoken text and window titles"),
           "",
           "Timing (median): screen to model " + ms(sums["screen_ms"]) + ", model to first step " + ms(sums["model_ms"]) +
           ", step to app response " + ms(sums["app_ms"])]
    if s.get("unchecked"):
        out.insert(3, "The model reported completion. The final state was not independently checked.")
    if detailed:
        out.insert(2, "Task: " + full_text(req.get("task", "")))
    live = live_lines(ctx)
    if live is not None:
        out += ["", f"Live requests ({len(live)})"] + (live or ["none"])
    out += ["", f"Steps ({len(s['steps'])}" + (f", {s['more']} more not listed" if s.get("more") else "") + ")"]
    if not s["steps"]:
        out.append("none")
    for i, step in enumerate(s["steps"], 1):
        line = full_text(step["line"]) if detailed else safe_step(step["line"])
        state = "not checked" if step["ok"] is None else "ok" if step["ok"] else "failed" + (" (" + step["code"] + ")" if step.get("code") else "")
        c = step["clocks"]
        times = ", ".join(name + " " + ms(c.get(key)) for key, name in CLOCKS)
        out.append(f"{i}. {line} | {state} | result after {ms(step['result'])} | {times}")
    out += ["", f"Problems ({len(s['errors'])})"]
    out += [("- " + (full_text(e) if detailed else safe_error(e))) for e in s["errors"]] or ["none"]
    out += ["", "Times are milliseconds from this PC's high-resolution clock. Unknown means it was not measured."]
    return "\n".join(out) + "\n"


def emit(ctx, outcome):
    s = _state(ctx)
    if s.get("sent") or ctx.request.get("setup_ping"):
        return  # one report per task; the model check is not a task
    s["sent"] = True
    s["ended"] = time.perf_counter()
    sums = summary(s["steps"])
    ctx.emit("task_report", "", report=render(ctx, outcome, False), detailed=render(ctx, outcome, True),
             steps=len(s["steps"]), result_unchecked=s.get("unchecked", False), **sums)


def result_unchecked(ctx, event):
    """Use the local session verdict, never model text or a field from the client."""
    data = event.get("data", {})
    if data.get("state") != "done" or ctx.request.get("mode") not in ("background", "drive"):
        return False
    hub = getattr(ctx, "hub", None)
    return any(session.id == event.get("session") and data.get("task_id") in getattr(session, "unchecked", ())
               for session in getattr(hub, "sessions", ()))


@hooks.on_brain_message("task.updated")
def finished(ctx, event):
    # The brain's last word on the task, before the worker's own `done`: the
    # report goes out then, so `done` stays the task's last event.
    state = event.get("data", {}).get("state")
    if isinstance(state, str) and state not in ("active", "stopped"):
        _state(ctx)["unchecked"] = result_unchecked(ctx, event)
        emit(ctx, state[:20])


@hooks.on_end
def end(ctx, outcome):
    # A task that failed before the brain finished it still gets its report.
    # A stopped task gets none: the UI ignores what follows a stop.
    if outcome == "error":
        emit(ctx, "failed")


@hooks.on_brain_message("live.state")
def live_off(ctx, event):
    # A Live session has no task.updated of its own: its report goes out when
    # Live turns off, before the worker's `done`.
    if (event.get("data") or {}).get("on") is not True and live_lines(ctx):
        emit(ctx, "done")
    return None
