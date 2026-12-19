"""Task report (#45): one report per task with steps, errors and timings, and
without typed text, key names or labels unless the person asks.
pc/freefall_pc/features/task_report.py, pc/features/TaskReport.cs."""

SENTINEL = "SENTINEL-typed-73519"


def report_of(w):
    return w.wait_kind("task_report")


def test_the_default_report_leaves_out_typed_text(bridge):
    script = f'say "I will type it"\nclick 10 20\ntype "{SENTINEL}"\npress ctrl+s\ndone "Typed {SENTINEL}"\n'
    w = bridge.start(task=f"Fill in the form with {SENTINEL}", scripts={"demo": script})
    assert w.finish() == 0, w.events
    event = report_of(w)
    report, detailed = event["report"], event["detailed"]
    assert SENTINEL not in report
    assert "ctrl+s" not in report and "I will type it" not in report
    assert "click 10 20 | ok" in report
    assert "type (text left out) | ok" in report
    assert "Mode: Dry run" in report and "Model service: fake" in report and "Model: demo" in report
    assert "Freefall engine: " in report and "Outcome: done" in report
    # Timings are present; unknown ones say so and are never 0.
    assert "screen to model " in report and "result after " in report
    assert "app response unknown" in report
    assert " 0 ms" not in report
    # The detailed copy has the steps in full, only when chosen.
    assert SENTINEL in detailed and "press ctrl+s" in detailed
    # Summary fields for the dashboard.
    assert event["steps"] == 5 and event["app_ms"] is None
    assert isinstance(event["screen_ms"], float) and isinstance(event["model_ms"], float)


def test_unchecked_results_are_bound_to_the_local_session_and_task():
    from types import SimpleNamespace
    from freefall_pc.features.task_report import result_unchecked
    session = SimpleNamespace(id="owned", unchecked={3})
    ctx = SimpleNamespace(request={"mode": "background"}, hub=SimpleNamespace(sessions=[session]))
    event = {"session": "owned", "data": {"task_id": 3, "state": "done"}}
    assert result_unchecked(ctx, event)
    assert not result_unchecked(ctx, dict(event, session="other"))
    assert not result_unchecked(ctx, dict(event, data=dict(event["data"], task_id=4)))
    assert not result_unchecked(ctx, dict(event, data=dict(event["data"], state="stopped")))
    ctx.request["mode"] = "guide"
    assert not result_unchecked(ctx, event)


def test_the_report_is_the_same_text_every_time_it_is_read(bridge):
    w = bridge.start()
    assert w.finish() == 0
    first = report_of(w)["report"]
    assert first == report_of(w)["report"] and first.endswith("\n")


def test_nothing_is_written(bridge, tmp_path):
    before = set(p.name for p in tmp_path.rglob("*"))
    w = bridge.start()
    assert w.finish() == 0
    after = set(p.name for p in tmp_path.rglob("*"))
    # Only the harness's own trace file appears.
    assert {n for n in after - before if not n.startswith("trace-")} == set()


def test_step_and_error_redaction():
    from freefall_pc.features.task_report import safe_error, safe_step
    assert safe_step(f'type "{SENTINEL}"') == "type (text left out)"
    assert safe_step('point #12 "Save button"') == "point #12 (text left out)"
    assert safe_step("scroll 10 20 0 -3") == "scroll 10 20 0 -3"
    assert safe_step("press ctrl+alt+del") == "press (text left out)"
    assert SENTINEL not in safe_error(f'could not find "{SENTINEL}" on screen')
    assert "sk-proj-abcdefghijklmnopqrstuvwxyz123456" not in safe_error("key sk-proj-abcdefghijklmnopqrstuvwxyz123456 refused")


def test_the_summary_says_unknown_not_zero():
    from freefall_pc.features.task_report import median, ms, summary
    assert ms(None) == "unknown" and ms(0.0) == "0.0 ms"
    assert median([None, None]) is None and median([3, None, 5]) == 4
    steps = [{"frame": 1, "clocks": {"obs": 10, "net": 1, "inf": 2, "line": 3, "disp": 4, "app": None}},
             {"frame": 1, "clocks": {"obs": 99, "net": 9, "inf": 9, "line": 9, "disp": 9, "app": 40}},
             {"frame": 2, "clocks": {"obs": 20}}]
    assert summary(steps) == {"screen_ms": 15, "model_ms": 10, "app_ms": 40}


LIVE_TRACE = [
    {"t": 1.0, "vad": "start"},
    {"t": 2.1, "screen_list": 40, "chars": 900, "diff": False},
    {"t": 5.071, "user": "Open SENTINEL-heard settings"},
    {"t": 5.9, "ms": 28, "tool": "act", "args": {"lines": ["click #8", 'type "SENTINEL-typed"']},
     "result": {"ok": True, "done": ["click 950 147 (ok)"]}, "meant": {"#8": "button 'SENTINEL-label'"}},
    {"t": 6.2, "ms": 0, "tool": "act", "args": {"lines": ["click #18"]},
     "result": {"ok": False, "done": [], "error": "#18 (row 'SENTINEL-gone') is no longer on screen"}},
    {"t": 7.195, "agent": "Got it, SENTINEL-said."},
    {"t": 7.3, "nudged": "Got it, SENTINEL-said."},
    {"t": 8.0, "repeat_skipped": ["click #8"]},
    {"t": 9.0, "wait_timed_out": "SENTINEL-wait", "s": 8},
    {"t": 9.5, "spoken_stop": True},
    {"t": 9.9, "something_new": 1},
]


def live_ctx(trace):
    from types import SimpleNamespace
    return SimpleNamespace(state={"live": {"agent": SimpleNamespace(trace=trace, timings=lambda: {"lines": []})}},
                           request={"mode": "background", "vendor": "gemini", "model": "gemini-live-1"})


def test_a_live_session_is_listed_in_order_without_its_words():
    from freefall_pc.features.task_report import live_session, render
    plain = "\n".join(live_session(live_ctx(LIVE_TRACE), False))
    assert "SENTINEL" not in plain
    # Verbs, numbers and outcomes stay: enough to see a failed call and a note.
    assert "     5.1 s  Heard: (text left out)" in plain
    assert "Call act | ok | 28 ms" in plain and "click #8" in plain and "type (text left out)" in plain
    assert "Call act | failed | 0 ms" in plain and "problem: #18 " in plain
    assert "Note to the model: it agreed and sent no call." in plain
    assert "Repeat skipped: click #8" in plain and "Gave up waiting after 8 s" in plain and "Spoken stop" in plain
    assert "Event: something_new" in plain
    # What the voice detector and the screen lists did is not in it.
    assert "vad" not in plain and "screen_list" not in plain
    order = [plain.index(x) for x in ("Heard:", "Call act | ok", "Call act | failed", "Said:", "Note to the model")]
    assert order == sorted(order)
    report = render(live_ctx(LIVE_TRACE), "done", False)
    assert "Live session, in order (seconds from the start of Live)\n     5.1 s  Heard: " in report and "SENTINEL" not in report


def test_the_detailed_live_session_has_the_words_and_what_each_number_meant():
    from freefall_pc.features.task_report import live_session
    full = "\n".join(live_session(live_ctx(LIVE_TRACE), True))
    assert "Heard: Open SENTINEL-heard settings" in full and "Said: Got it, SENTINEL-said." in full
    assert 'type "SENTINEL-typed"' in full
    assert "#8 was button 'SENTINEL-label'" in full and "did: click 950 147 (ok)" in full
    assert "problem: #18 (row 'SENTINEL-gone') is no longer on screen" in full
    assert "for: SENTINEL-wait" in full


def test_a_live_session_outside_live_or_with_a_broken_trace_never_fails_the_report():
    from types import SimpleNamespace
    from freefall_pc.features.task_report import MAX_LIVE_LINES, live_session
    assert live_session(SimpleNamespace(state={}), False) is None
    odd = [None, "text", {"t": "soon", "user": 5}, {"tool": "act", "args": "click", "result": None}, {"t": True, "agent": None}]
    lines = live_session(live_ctx(odd), True)
    assert any("Heard: 5" in x for x in lines) and any("Call act | ok" in x for x in lines)
    many = live_session(live_ctx([{"t": i, "user": "x"} for i in range(MAX_LIVE_LINES + 7)]), False)
    assert many[-1] == "7 more events not listed" and len(many) == MAX_LIVE_LINES + 1


def test_a_live_session_where_nothing_finished_still_gets_a_report():
    from freefall_pc.features import task_report
    sent = []
    ctx = live_ctx([{"t": 3.0, "user": "Open settings"}, {"t": 6.0, "agent": "Got it."}])
    ctx.emit = lambda kind, text, **kw: sent.append((kind, kw))
    ctx.state["task_report"] = {"started": 0.0, "wall": 0.0, "steps": [], "by_id": {}, "errors": [], "ended": None}
    task_report.live_off(ctx, {"data": {"on": False}})
    assert [k for k, _ in sent] == ["task_report"]
    assert "Heard: Open settings" in sent[0][1]["detailed"] and "Open settings" not in sent[0][1]["report"]
    # Live that never heard anything has nothing to report.
    quiet = live_ctx([{"t": 1.0, "vad": "start"}])
    quiet.emit = lambda kind, text, **kw: sent.append((kind, kw))
    task_report.live_off(quiet, {"data": {"on": False}})
    assert len(sent) == 1


def test_ending_live_is_a_stop_and_the_report_still_goes_out():
    from freefall_pc.features import task_report
    sent = []
    ctx = live_ctx([{"t": 3.0, "user": "Open settings"}])
    ctx.emit = lambda kind, text, **kw: sent.append((kind, kw))
    ctx.state["task_report"] = {"started": 0.0, "wall": 0.0, "steps": [], "by_id": {}, "errors": [], "ended": None}
    task_report.end(ctx, "stopped")
    assert [k for k, _ in sent] == ["task_report"] and sent[0][1]["live"] is True
    assert "Outcome: ended" in sent[0][1]["report"]
    # Once: Live turning off afterwards does not send a second one.
    task_report.live_off(ctx, {"data": {"on": False}})
    assert len(sent) == 1
    # A stopped task that is not Live still gets none.
    from types import SimpleNamespace
    plain = SimpleNamespace(state={}, request={"mode": "background"}, emit=lambda *a, **k: sent.append("task"))
    task_report.end(plain, "stopped")
    assert len(sent) == 1


PASSWORD = "SENTINEL-pw-90417"


def password_ctx():
    from types import SimpleNamespace
    return SimpleNamespace(state={}, request={"mode": "background", "vendor": "fake", "model": "demo",
                                              "task": "Sign in"})


def send(ctx, cmd_id, line, **extra):
    from freefall_pc.features import task_report
    task_report.commands(ctx, {"data": {"cmds": [dict(cmd_id=cmd_id, line=line, frame_seq=1, **extra)]}})


def test_text_typed_into_a_password_field_is_left_out_of_both_copies():
    from freefall_pc.features import task_report
    ctx = password_ctx()
    # The client reports focus on a password field: the next typing step is a secret.
    task_report.focus(ctx, {"data": {"ax_focus": {"role": "securefield", "title": "Password"}}})
    send(ctx, "c1", f'type "{PASSWORD}"')
    task_report.focus(ctx, {"data": {"ax_focus": {"role": "field", "title": "User name"}}})
    send(ctx, "c2", 'type "sam"')
    # A field named like a password in the element table, typed by number.
    task_report.table(ctx, {"data": {"table": "t3", "frame_seq": 2, "elements": [
        {"n": 4, "role": "field", "label": "PIN", "x": 0, "y": 0, "w": 9, "h": 9},
        {"n": 5, "role": "field", "label": "City", "x": 0, "y": 0, "w": 9, "h": 9}]}})
    send(ctx, "c3", 'type #4 "SENTINEL-pin-5521"', element={"table": "t3", "n": 4})
    send(ctx, "c4", 'type #5 "Lisbon"', element={"table": "t3", "n": 5})
    # The same text again where the report repeats it (a problem the brain sent).
    task_report.error(ctx, {"data": {"message": f"Could not type {PASSWORD} into the box"}})
    full, plain = task_report.render(ctx, "done", True), task_report.render(ctx, "done", False)
    for text in (full, plain):
        assert PASSWORD not in text and "SENTINEL-pin-5521" not in text
    assert "1. type (text left out) |" in full and "3. type #4 (text left out) |" in full
    # Other typing stays in full in the detailed copy.
    assert '2. type "sam" |' in full and '4. type #5 "Lisbon" |' in full
    assert "Could not type (text left out) into the box" in full


def test_a_password_in_a_live_call_is_left_out_of_the_detailed_copy():
    from freefall_pc.features import task_report
    ctx = live_ctx([{"t": 2.0, "ms": 12, "tool": "act", "args": {"lines": ["click #3", f'type "{PASSWORD}"']},
                     "result": {"ok": True, "done": [f'type "{PASSWORD}" (ok)']}}])
    task_report.focus(ctx, {"data": {"ax_focus": {"role": "securefield", "title": ""}}})
    send(ctx, "c1", f'type "{PASSWORD}"')
    full = task_report.render(ctx, "ended", True)
    assert PASSWORD not in full and "Call act | ok" in full and "click #3" in full
