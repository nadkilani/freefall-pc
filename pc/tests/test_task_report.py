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
