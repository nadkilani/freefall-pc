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
It also lists the session in order: heard, said, each tool call and how it
ended, the notes the app sent the model, and waits. The default copy has no
words, only verbs, numbers and outcomes. The detailed copy has what was
heard and said, the lines in full and what each list number named
(`#8 was button "Windows Update"`), which is what tells a wrong click from a
wrong hearing.

Timings: the brain's six clocks per step (`clock.report`, milliseconds, on
time.perf_counter) and the worker's own step-to-result time, also on
time.perf_counter. A value nobody measured is written "unknown", never 0.

Passwords: text a step types into a password field is left out of both
copies, and of every other line of the detailed copy that repeats it. A
field is a password field when the client reports it focused with a secure
role (client.state `ax_focus`, the Windows client's `securefield`), or the
step names an element of a table whose role is secure or whose name says
secret (review.SECRET: "Password", "PIN", "One-time code").
"""
import platform
import re
import statistics
import time

from freefall_pc import hooks

MAX_STEPS = 300
MAX_ERRORS = 30
MAX_LIVE_LINES = 600
MODES = {"dry-run": "Dry run", "guide": "Guide", "background": "Background"}
CLOCKS = (("obs", "screen to model"), ("net", "request"), ("inf", "model"), ("line", "line"),
          ("disp", "dispatch"), ("app", "app response"), ("fb", "feedback"))
LEFT_OUT = "(text left out)"
_NUMBER = re.compile(r"#?-?\d+(?:\.\d+)?")
# Verbs whose arguments are text or key names, never coordinates (aliases included).
_WORD_VERBS = {"type", "write", "say", "done", "finish", "note", "task", "open", "answer",
               "press", "key", "hotkey", "keypress", "hold", "release"}
_QUOTED = re.compile(r'"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'')
# Verbs that type text, and the tables kept to tell whether a step's element is a password field.
_TYPING = {"type", "write", "el_type"}
MAX_TABLES = 8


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


def secret_field(el):
    """A password field, or a field whose name says its value is secret."""
    from freefall.safety.gate import secure_field

    from freefall_pc.features.review import SECRET
    if not isinstance(el, dict):
        return False
    name = " ".join(str(el.get(k) or "") for k in ("title", "label", "placeholder"))
    return secure_field(el) or bool(SECRET.search(name))


def typed_text(line):
    """The quoted text of a typing step, as written in the line and with its spaces
    run together as full_text writes it."""
    out = []
    for quoted in _QUOTED.findall(str(line)):
        inner = quoted[1:-1]
        out += [inner, " ".join(inner.split())]
    return [t for t in out if len(t) >= 3]


@hooks.on_client_message("client.state")
def focus(ctx, event):
    f = (event.get("data") or {}).get("ax_focus")
    if isinstance(f, dict):
        _state(ctx)["secret_focus"] = secret_field(f)


@hooks.on_client_message("ax.elements")
def table(ctx, event):
    data = event.get("data") or {}
    if not isinstance(data.get("table"), str) or not isinstance(data.get("elements"), list):
        return
    tables = _state(ctx).setdefault("tables", {})
    tables[data["table"]] = {el.get("n") for el in data["elements"] if secret_field(el)}
    while len(tables) > MAX_TABLES:
        del tables[next(iter(tables))]


def secret_step(s, cmd):
    """A step that types into a password field: by its element, else by the focus."""
    if str(cmd.get("line", "")).split(" ", 1)[0] not in _TYPING:
        return False
    el = cmd.get("element")
    if isinstance(el, dict) and el.get("n") in s.get("tables", {}).get(el.get("table"), ()):
        return True
    return bool(s.get("secret_focus"))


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
        if secret_step(s, cmd):
            step["secret"] = True
            s.setdefault("secrets", set()).update(typed_text(step["line"]))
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


def _live_call(e, detailed):
    """One tool call of a Live session as report lines."""
    args = e.get("args") if isinstance(e.get("args"), dict) else {}
    result = e.get("result") if isinstance(e.get("result"), dict) else {}
    name = str(e.get("tool"))[:40]
    state = "ok" if result.get("ok", True) else "failed"
    if result.get("repeated") is True:
        state = "skipped as a repeat"
    took = e.get("ms")
    head = f"Call {name} | {state}" + (f" | {took} ms" if isinstance(took, (int, float)) else "")
    out = []
    lines = args.get("lines")
    if name == "act" and lines:
        for line in ([lines] if isinstance(lines, str) else list(lines))[:20]:
            out.append("    " + (full_text(line) if detailed else safe_step(line)))
    elif detailed and args:
        out.append("    asked: " + full_text(", ".join(f"{k}={v}" for k, v in args.items())))
    if result.get("error"):
        out.append("    problem: " + (full_text(result["error"]) if detailed else safe_error(result["error"])))
    if detailed:
        for number, what in (e.get("meant") or {}).items():
            out.append(f"    {number} was {full_text(what)}")
        for done in (result.get("done") or [])[:20]:
            out.append("    did: " + full_text(done))
        for key in ("label", "via", "found", "answer"):
            if result.get(key) not in (None, ""):
                out.append(f"    {key}: " + full_text(result[key]))
    return [head] + out


def live_session(ctx, detailed):
    """A Live session in order, from the agent's trace: what was heard and
    said, each tool call with its result, the notes the app sent the model
    and the waits. None outside Live. The default copy keeps verbs, numbers
    and outcomes; the detailed copy has the words, the labels and what each
    list number meant."""
    agent = (ctx.state.get("live") or {}).get("agent")
    if agent is None:
        return None
    try:
        trace = [e for e in list(getattr(agent, "trace", ()) or ()) if isinstance(e, dict)]
    except Exception:  # noqa: BLE001 - a report line is never a reason to fail the report
        return []

    def words(value):
        return full_text(value) if detailed else LEFT_OUT

    out, dropped = [], 0
    for e in trace:
        if "vad" in e or "screen_list" in e:
            continue
        if len(out) >= MAX_LIVE_LINES:
            dropped += 1
            continue
        try:
            if "user" in e:
                body = ["Heard: " + words(e["user"])]
            elif "agent" in e:
                body = ["Said: " + words(e["agent"])]
            elif "tool" in e:
                body = _live_call(e, detailed)
            elif "nudged" in e:
                body = ["Note to the model: it agreed and sent no call. It had said: " + words(e["nudged"])]
            elif "silent_note" in e:
                body = ["Note to the model: no answer to what was heard: " + words(e["silent_note"])]
            elif "repeat_skipped" in e:
                body = ["Repeat skipped: " + "; ".join(full_text(x) if detailed else safe_step(x) for x in e["repeat_skipped"])]
            elif "repeated_call" in e:
                body = ["Same call sent twice: " + str(e["repeated_call"])[:40]]
            elif "refused_after_stop" in e:
                body = ["Call refused after a spoken stop: " + str(e["refused_after_stop"])[:40]]
            elif "barge_in" in e:
                body = ["The person spoke over the reply"]
            elif "spoken_stop" in e:
                body = ["Spoken stop"]
            elif "scroll_as_keys" in e:
                body = ["Scrolled with keys: " + full_text(e["scroll_as_keys"]) + (" (" + full_text(e.get("why", "")) + ")" if detailed else "")]
            elif "waited_for" in e:
                body = [f"Waited {e.get('s')} s for: " + words(e["waited_for"])]
            elif "wait_timed_out" in e:
                body = [f"Gave up waiting after {e.get('s')} s for: " + words(e["wait_timed_out"])]
            elif "undo" in e:
                body = ["Undo: " + ("ok" if e["undo"] else "failed")]
            else:
                body = ["Event: " + ", ".join(k for k in e if k not in ("t", "ms", "s"))[:80]]
        except Exception:  # noqa: BLE001
            continue
        t = e.get("t")
        stamp = f"{t:8.1f} s  " if isinstance(t, (int, float)) and not isinstance(t, bool) else " " * 12
        out.append(stamp + body[0])
        out += [" " * 12 + extra for extra in body[1:]]
    if dropped:
        out.append(f"{dropped} more events not listed")
    return out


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
        session = live_session(ctx, detailed) or []
        out += ["", "Live session, in order (seconds from the start of Live)"] + (session or ["none"])
    out += ["", f"Steps ({len(s['steps'])}" + (f", {s['more']} more not listed" if s.get("more") else "") + ")"]
    if not s["steps"]:
        out.append("none")
    for i, step in enumerate(s["steps"], 1):
        line = full_text(step["line"]) if detailed and not step.get("secret") else safe_step(step["line"])
        state = "not checked" if step["ok"] is None else "ok" if step["ok"] else "failed" + (" (" + step["code"] + ")" if step.get("code") else "")
        c = step["clocks"]
        times = ", ".join(name + " " + ms(c.get(key)) for key, name in CLOCKS)
        out.append(f"{i}. {line} | {state} | result after {ms(step['result'])} | {times}")
    out += ["", f"Problems ({len(s['errors'])})"]
    out += [("- " + (full_text(e) if detailed else safe_error(e))) for e in s["errors"]] or ["none"]
    out += ["", "Times are milliseconds from this PC's high-resolution clock. Unknown means it was not measured."]
    text = "\n".join(out) + "\n"
    # What went into a password field is left out wherever else it shows (the Live calls, a problem).
    for secret in sorted(s.get("secrets", ()), key=len, reverse=True):
        text = text.replace(secret, LEFT_OUT)
    return text


def emit(ctx, outcome):
    s = _state(ctx)
    if s.get("sent") or ctx.request.get("setup_ping"):
        return  # one report per task; the model check is not a task
    s["sent"] = True
    s["ended"] = time.perf_counter()
    sums = summary(s["steps"])
    ctx.emit("task_report", "", report=render(ctx, outcome, False), detailed=render(ctx, outcome, True),
             steps=len(s["steps"]), result_unchecked=s.get("unchecked", False),
             live=live_lines(ctx) is not None, **sums)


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
    # A stopped task gets none: the UI ignores what follows a stop, except the
    # report of a Live session (App.cs reads that one line after End).
    if outcome == "error":
        emit(ctx, "failed")
    elif outcome == "stopped" and live_session(ctx, False):
        # Ending Live is a stop, and it is the ordinary way a session ends.
        emit(ctx, "ended")


@hooks.on_brain_message("live.state")
def live_off(ctx, event):
    # A Live session has no task.updated of its own: its report goes out when
    # Live turns off, before the worker's `done`.
    # A session where nothing got done is the one most worth a report, so
    # anything heard, said or called is enough, not only a finished request.
    if (event.get("data") or {}).get("on") is not True and (live_lines(ctx) or live_session(ctx, False)):
        emit(ctx, "done")
    return None
