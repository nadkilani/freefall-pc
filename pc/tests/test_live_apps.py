"""pc/live_apps_test.py, the parts that run off Windows: act templates filled
from a screen list, the RESULT lines and the job summary, one app's failure
not stopping the next, and a whole Live session through the worker child and
its act queue against the POSIX stand-in client."""

import json
import os
import sys
import time

import pytest

from freefall.live.resolve import ScreenList

import live_apps_test as lat
from harness import PC, script_client

posix = pytest.mark.skipif(sys.platform == "win32", reason="stand-in clients are POSIX scripts")
STANDIN = PC / "tests" / "live_client.py"

ELEMENTS = [
    dict(n=1, role="text", title="Name", x=1, y=2, w=6, h=6),
    dict(n=2, role="field", title="Name", x=10, y=2, w=40, h=8),  # centre 30 6
    dict(n=3, role="button", title="Press me", x=10, y=22, w=30, h=8),  # centre 25 26
    dict(n=4, role="button", title="Don\u2019t save", x=44, y=22, w=10, h=8),
    dict(n=5, role="row", title="alpha-report.txt", x=0, y=12, w=8, h=6),
]


def listed(elements=ELEMENTS):
    text, _ = ScreenList().build([{k: v for k, v in e.items() if k != "n"} for e in elements])
    return text


def numbers(text):
    return {name: n for n, role, name in lat.ldt.entries(text) if role != "text"}


def test_templates_become_the_listed_numbers():
    text = listed()
    by = numbers(text)
    assert lat.fill(["click {button:Press me}", 'type "a {b}"'], text) == [f"click #{by['Press me']}", 'type "a {b}"']
    # Alternatives in order, curly apostrophes as straight ones, any role, roles split by /.
    assert lat.find_number(text, "button", "Don't Save|Cancel") == by["Don\u2019t save"]
    assert lat.find_number(text, "*", "alpha-report") == by["alpha-report.txt"]
    assert lat.find_number(text, "field/combobox", "Name") == by["Name"]
    # Exact names first, then a name that contains one; the role must match.
    assert lat.find_number(text, "button", "press") == by["Press me"]
    assert lat.find_number(text, "field", "Press me") is None
    assert lat.fill(["click {button:Press me}", "click {checkbox:I agree}"], text) is None
    assert lat.fill(["press win"], None) is None and lat.fill(["press win"], text) == ["press win"]
    assert lat.q('C:\\a "b"') == '"C:\\\\a \\"b\\""'
    assert lat.describe_list(text).startswith("lines=5 roles=button:2,")
    assert lat.describe_list(None) == "lines=0 roles=none first: (none)"


def test_result_lines_and_the_job_summary(tmp_path, monkeypatch):
    out = []
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    report = lat.Report(out.append)
    report.add("edge", "page_in_list", True, 1234.6, "lines=12\nfirst: #1 button \"A|B\"")
    report.add("notepad", "type", False, None, "x" * 500)
    assert out[0] == 'RESULT app=edge step=page_in_list ok=true ms=1234 detail=lines=12 first: #1 button "A|B"'
    assert out[1].startswith("RESULT app=notepad step=type ok=false ms=-1 detail=x") and len(out[1]) < 260
    report.finish()
    report.finish()  # once only
    report.add("late", "step", True)  # after the summary: dropped
    text = summary.read_text(encoding="utf-8")
    assert text.count("### Live on real apps") == 1 and "1 of 2 steps ok." in text
    assert '| edge | page_in_list | yes | 1234 | lines=12 first: #1 button "A/B" |' in text
    assert len(report.rows) == 2


class FakeWorker:
    """What run_cases needs of a Worker, with no process."""

    started = 0

    def __init__(self):
        FakeWorker.started += 1
        self.on = True
        self.err = None
        self.stopped = False

    def start(self):
        return True, 5, "provider=test"

    def alive(self):
        return self.on

    def count(self):
        return 0

    def newest_list(self, after=0):
        return '[Screen list] What is on screen now:\n#1 button "Start"'

    def wait_list(self, test, after=0, timeout=10.0):
        return None

    def stop(self):
        self.stopped = True


def test_one_app_failing_does_not_stop_the_others(tmp_path):
    out = []
    report = lat.Report(out.append)
    FakeWorker.started = 0
    workers = []

    def make():
        workers.append(FakeWorker())
        return workers[-1]

    def boom(case):
        case.step("open", True, 10)
        workers[-1].on = False  # the worker ended under this app
        raise RuntimeError("the app went away")

    def fine(case):
        case.save("[Screen list] What is on screen now:\n#7 button \"OK\"")
        case.step("open", True, 3)

    def slow(case):
        assert case.left() <= 0.5
        case.seen("listed", lambda t: True, {"index": 0, "result_t": None})

    lat.run_cases([("a", boom), ("b", fine), ("c", slow)], report, make, time.monotonic() + 60,
                  app_timeout=0.5, lists_dir=tmp_path)
    steps = [(r[0], r[1], r[2]) for r in report.rows]
    assert steps == [
        ("a", "live_on", True), ("a", "open", True), ("a", "error", False),
        ("b", "worker_restart", False), ("b", "live_on", True), ("b", "open", True),
        ("c", "listed", False),
    ], steps
    assert "RuntimeError: the app went away" in report.rows[2][4]
    assert FakeWorker.started == 2 and workers[0].stopped and workers[1].stopped
    # Every app's first list is saved; one with no match saves the newest list seen.
    assert (tmp_path / "b.txt").read_text(encoding="utf-8").endswith('#7 button "OK"')
    assert "(no list matched" in (tmp_path / "a.txt").read_text(encoding="utf-8")
    # Past the run's limit, an app is reported skipped and nothing starts.
    report2 = lat.Report(out.append)
    lat.run_cases([("d", fine)], report2, make, time.monotonic() + 5)
    assert [(r[0], r[1]) for r in report2.rows] == [("d", "skipped")]


def test_the_act_queue_takes_the_oldest_act_once(tmp_path):
    for i, lines in enumerate((["press win"], ["press escape"])):
        (tmp_path / f"act-{i:020d}-x.json").write_text(json.dumps({"id": str(i), "lines": lines}))
    (tmp_path / "act-00000000000000000009-bad.json").write_text("{")
    assert lat.next_spec(tmp_path)["lines"] == ["press win"]
    assert lat.next_spec(tmp_path)["lines"] == ["press escape"]
    assert lat.next_spec(tmp_path) is None


@posix
def test_a_live_session_runs_queued_acts_by_list_number(tmp_path):
    log = tmp_path / "client.jsonl"
    client = script_client(tmp_path, f"import runpy\nrunpy.run_path({str(STANDIN)!r}, run_name='__main__')\n")
    env = dict(os.environ, STANDIN_LOG=str(log), STANDIN_ELEMENTS=json.dumps(ELEMENTS))
    out = []
    report = lat.Report(out.append)

    def app(case):
        first = case.worker.wait_list(lambda t: lat.has(t, "button", "Press me"), timeout=15)
        assert first is not None
        case.save(first[2])
        click = case.act("click", ["click {button:Press me}"])
        typed = case.act("type", ["click {field:Name}", 'type "hello"'])
        missing = case.act("missing", ["click {checkbox:I agree}"], wait_s=1)
        assert click["ok"] and typed["ok"] and not missing["ok"], out
        assert "no screen list named every target" in report.rows[-1][4]
        # The worker child names every message it passes between brain and client, in beats.
        beats = [lat.ldt.event(x) for x in case.worker.out.lines() if lat.ldt.kind(x, "test_beat")]
        names = {e[0] for b in beats for e in b["ev"]}
        assert len(beats) >= 4 and "c:ax.elements" in names and "b:computer.commands" in names, names

    lat.run_cases([("standin", app)], report, lambda: lat.Worker(client=client, env=env, log=lambda *a: None),
                  time.monotonic() + 120, lists_dir=tmp_path / "lists")
    assert [r[1] for r in report.rows] == ["live_on", "click", "type", "missing"], out
    assert all(r[3] is not None and r[3] >= 0 for r in report.rows[1:3]), report.rows
    saved = (tmp_path / "lists" / "standin.txt").read_text(encoding="utf-8")
    assert saved.startswith("[Screen list]") and '"Press me"' in saved
    seen = [json.loads(s) for s in log.read_text().splitlines()]
    argv = seen[0]["argv"]
    assert argv[argv.index("--mode") + 1] == "drive" and "--desktop" in argv and "--live" in argv
    sent = [c["line"] for s in seen if s.get("type") == "computer.commands" for c in s["data"]["cmds"]]
    assert sent == ["click 25 26", "click 30 6", 'type "hello"'], sent


def test_any_name_and_page_rows():
    text = listed([dict(role="document", title="", x=0, y=0, w=60, h=30), *ELEMENTS])
    assert lat.find_number(text, "document/field", "*") == next(n for n, r, _ in lat.ldt.entries(text)
                                                                 if r in ("document", "field"))
    assert lat.find_number(text, "checkbox", "*") is None
    rows = listed([dict(role="text", title=f"List entry {i}", x=0, y=i, w=9, h=1) for i in (12, 3, 40)])
    assert lat.rows_listed(rows) == [3, 12, 40]


def test_browser_command_lines(tmp_path):
    chrome, firefox = lat.BROWSERS["chrome"], lat.BROWSERS["firefox"]
    args = chrome.args("C:/chrome.exe", "file:///p.html", tmp_path / "c", force=True)
    assert args[0] == "C:/chrome.exe" and args[-1] == "file:///p.html"
    assert {"--no-first-run", "--no-default-browser-check", "--disable-sync", "--force-renderer-accessibility",
            "--user-data-dir=" + str(tmp_path / "c")} <= set(args)
    assert not any("msEdge" in a for a in args)
    args = firefox.args("ff.exe", "file:///p.html", tmp_path / "f")
    assert args == ["ff.exe", "-profile", str(tmp_path / "f"), "-no-remote", "-new-window", "file:///p.html"]
    assert 'browser.shell.checkDefaultBrowser", false' in (tmp_path / "f" / "user.js").read_text()
    assert not firefox.force_retry and chrome.force_retry
    # Chromium starts again with forced accessibility; Firefox starts again as it is, since
    # on the test machine it sometimes opens "New Tab" and never goes to its address.
    assert [(s, f) for s, f, _ in chrome.attempts()] == [("", False), ("_forced", True)]
    assert [(s, f) for s, f, _ in firefox.attempts()] == [("", False), ("_again", False)]
    assert sum(w for _, _, w in firefox.attempts()) < lat.APP_TIMEOUT_S + lat.CASE_EXTRA_S["firefox"] - 20
    if sys.platform != "win32":
        assert lat.find_exe("no-such-browser.exe", "Nowhere") is None


class PageWorker(FakeWorker):
    """A page whose rows move as scroll lines say: 10 rows on screen."""

    def __init__(self):
        super().__init__()
        self.top, self.lists, self.acts = 1, [], []
        self.lists.append(self.page())

    def page(self):
        rows = range(self.top, min(self.top + 10, lat.PAGE_ITEMS + 1))
        return listed([dict(role="text", title=lat.LAST_ITEM if i == lat.PAGE_ITEMS else f"List entry {i}",
                            x=0, y=i * 5, w=9, h=4) for i in rows])

    def count(self):
        return len(self.lists)

    def newest_list(self, after=0):
        return self.lists[-1]

    def act(self, lines, wait_s=10.0, result_s=20.0):
        self.acts.append(lines)
        line = lines[0]
        index = len(self.lists)
        if line == "scroll down":  # runs as page down
            self.top += 6
        elif line.endswith(" 0 120"):
            self.top += 3
        elif line.endswith(" 0 600"):
            self.top += 12
        elif line == "press end":
            self.top = lat.PAGE_ITEMS - 9
        self.lists.append(self.page())
        done = lat.re.sub(r"#\d+", "5 60", line)
        result = json.dumps({"ok": True, "done": [done + " (ok)"]})
        return dict(ok=True, lines=lines, ms=5, index=index, result=result, result_t=time.monotonic(), reason="")

    def wait_list(self, test, after=0, timeout=10.0):
        for text in self.lists[after:]:
            if test(text):
                return len(self.lists) - 1, time.monotonic(), text
        return None


def test_scroll_steps_report_rows_moved(tmp_path):
    out = []
    report = lat.Report(out.append)
    worker = PageWorker()
    case = lat.Case("page", report, worker, timeout=30, lists_dir=tmp_path)
    case.start = 0
    lat.scroll_steps(case)
    rows = {}
    for r in report.rows:
        rows.setdefault(r[1], []).append(r)
    first = {k: v[0] for k, v in rows.items()}
    assert first["rows_before_scroll"][2] and "rows 1-10" in first["rows_before_scroll"][4]
    assert first["scroll_down_words"][2]
    assert first["scroll_down_words_moved"][2] and "top row 1 -> 7 (6 rows, ~264 px)" in first[
        "scroll_down_words_moved"][4]
    assert "page px per scroll px n/a" in first["scroll_down_words_moved"][4]
    # Each pixel scroll goes to the middle row of the newest list, not its top row.
    after_down, after_notch = worker.lists[1], worker.lists[2]
    num = lambda text, name: next(n for n, _, nm in lat.ldt.entries(text) if nm == name)  # noqa: E731
    assert worker.acts[1] == ["scroll #%d 0 120" % num(after_down, "List entry 12")]
    assert worker.acts[2] == ["scroll #%d 0 600" % num(after_notch, "List entry 15")]
    targets = rows["scroll_target"]
    assert "row 12, the middle of rows 7-16" in targets[0][4] and "at x=5 y=60" in targets[0][4], targets
    assert "row 15, the middle of rows 10-19" in targets[1][4]
    notch = first["scroll_1_notch_moved"]
    assert notch[2] and "top row 7 -> 10 (3 rows, ~132 px)" in notch[4], notch
    assert "page px per scroll px 1.10" in notch[4] and "DY about 400" in notch[4]
    assert "line='scroll #" in notch[4] and "act=" in notch[4] and "(ok)" in notch[4]
    assert "top row 10 -> 22" in first["scroll_600px_moved"][4]
    assert first["end_key_last_item"][2]


def test_scroll_target_choice():
    rows = listed([dict(role="text", title=f"List entry {i}", x=0, y=i * 5, w=9, h=4) for i in (7, 8, 9, 10)])
    n, what = lat.scroll_target(rows)
    assert lat.ldt.entries(rows)[[nm for _, _, nm in lat.ldt.entries(rows)].index("List entry 9")][0] == n
    assert "row 9" in what
    doc = listed([dict(role="document", title="JM Live Test Page", x=0, y=0, w=90, h=90),
                  dict(role="text", title="List entry 3", x=0, y=5, w=9, h=4)])
    n, what = lat.scroll_target(doc)
    assert what.startswith(f"#{n} document 'JM Live Test Page'")
    assert lat.scroll_target(listed(ELEMENTS)) == (None, "no page row or document in the newest list")
    assert lat.scroll_point('{"ok": true, "done": ["scroll 640 410 0 120 (ok)"]}') == (640, 410)
    assert lat.scroll_point("no point") is None
    assert lat.act_done({"result": '{"ok": true, "done": ["scroll 1 2 0 120 (ok)"], "note": "x"}'}) == \
        '"scroll 1 2 0 120 (ok)"'
    assert lat.act_done({"reason": "busy"}) == "busy"


class WatchWorker(FakeWorker):
    """Lists arrive through watch(), as Worker._on_line hands them on."""

    def __init__(self):
        super().__init__()
        self.watchers, self.texts, self.err = [], {}, None
        self.logs = []

    def watch(self, fn):
        self.watchers.append(fn)

    def unwatch(self, fn):
        self.watchers.remove(fn)

    def arrive(self, t, text):
        line = json.dumps({"kind": "test_list", "text": text, "seq": len(self.texts)})
        self.texts[len(self.texts)] = text
        for fn in list(self.watchers):
            fn(t, line)

    def list_text(self, line):
        return self.texts[json.loads(line)["seq"]]

    def err_items(self):
        return self.logs


def test_list_timeline_from_the_act_to_the_content(tmp_path):
    out = []
    report = lat.Report(out.append)
    worker = WatchWorker()
    case = lat.Case("explorer", report, worker, timeout=30, lists_dir=tmp_path)
    titles = iter(["Program Manager", "Program Manager", "jm-explorer-1; x", "jm-explorer-1", "x"])
    tl = case.timeline(("jm-explorer-1", "alpha-report.txt"), foreground=lambda: next(titles))
    desk = [dict(role="button", title=f"Icon {i}", x=i * 10, y=0, w=8, h=8) for i in range(10)]
    files = [dict(role="row", title="alpha-report.txt", x=0, y=50, w=80, h=10)]
    t0 = time.monotonic()
    worker.arrive(t0 - 0.5, listed(desk))  # before the act: the baseline
    worker.arrive(t0 + 0.31, listed(desk))
    worker.arrive(t0 + 1.29, listed(desk + [dict(role="text", title="jm-explorer-1", x=0, y=30, w=80, h=10)]))
    worker.arrive(t0 + 2.3, listed(desk + files))
    worker.logs = [(t0 + 1.0, "freefall_pc: uia read timed out"), (t0 + 1.1, "freefall_pc: fine"),
                   (t0 - 2, "freefall_pc: stale before")]
    has_files = lambda t: "alpha-report.txt" in t  # noqa: E731
    rows = case.list_timeline(tl, {"act_t": t0, "lines": ['open "C:\\jm-explorer-1"']}, has_files)
    worker.arrive(t0 + 3, listed(desk))  # after the report: not recorded
    assert [r["ms"] for r in rows] == [310, 1290, 2300] and len(tl.seen) == 4
    assert rows[0]["new"] == "no" and rows[1]["new"] == "name:jm-explorer-1" and rows[2]["content"]
    assert rows[0]["n"] == 10 and rows[0]["roles"] == "button:10"
    step = report.rows[-1]
    assert step[1] == "list_timeline" and step[2] and step[3] == 2300
    assert step[4].startswith("t=310 n=10 new=no fg=Program Manager; t=1290 n=11 new=name:jm-explorer-1 "
                              "fg=jm-explorer-1, x; t=2300"), step[4]
    assert step[4].endswith("CONTENT | gaps: longest gap between any two worker events = 1010 ms "
                            "(from t=1290 to t=2300) | 1 worker log hits"), step[4]
    saved = (tmp_path / "explorer-timeline.txt").read_text(encoding="utf-8")
    assert "lines in the newest list before the act: 10" in saved
    assert "t=1290 ms n=11 new=name:jm-explorer-1 content=no fg='jm-explorer-1; x' roles=button:10,text:1" in saved
    assert "uia read timed out" in saved and "fine" not in saved and "stale before" not in saved


def test_timeline_helpers():
    text = listed([dict(role="button", title=f"B {i}", x=i * 10, y=0, w=8, h=8) for i in range(12)])
    assert lat.timeline_entry(5, text, 6, (), "", False)["new"] == "jump"
    assert lat.timeline_entry(5, text, 10, (), "", False)["new"] == "no"
    assert lat.timeline_entry(5, text, None, ("b 3",), "", True)["new"] == "name:b 3"
    many = [dict(ms=i * 100, n=30, roles="", new="no", fg="Some window title " * 3, content=i == 99)
            for i in range(100)]
    line = lat.format_timeline(many)
    assert len(line) <= lat.TIMELINE_CHARS and line.startswith("t=0 n=30") and "more ..." in line
    assert line.endswith("t=9900 n=30 new=no fg=Some window title Some window title Some CONTENT")
    assert lat.format_timeline([]) == "(no list arrived)"
    assert lat.log_hits([(1, "Budget spent"), (2, "a NOT READ b"), (3, "ok"), (9, "timeout")], 0, 5) == [
        (1, "Budget spent"), (2, "a NOT READ b")]
    report = lat.Report(lambda _: None)
    report.add("a", "b", True, 1, "x" * 2000, limit=1540)
    assert len(report.rows[0][4]) == 1540


def test_beats_and_gaps():
    out = []
    probe = lat.Probe(lambda kind, text="", **f: out.append((kind, f)))
    probe.note(lat.message_name("c", '{"type": "media.frame.meta", "data": {"seq": 3}}'))
    probe.note(lat.message_name("b", b"\x01binary"))
    probe.note(lat.message_name("c", "not json"))
    probe.beat()
    probe.beat()
    assert out[0][0] == "test_beat" and [e[0] for e in out[0][1]["ev"]] == [
        "c:media.frame.meta", "b:binary", "c:?"]
    assert out[0][1]["n"] == 3 and out[1][1]["ev"] == [] and out[1][1]["n"] == 3
    t0 = 100.0
    beats = [(t0 + 0.25, {"ev": [["c:media.frame.meta", 100], ["c:client.state", 50]]}),
             (t0 + 0.5, {"ev": []}),
             (t0 + 9.5, {"ev": [["c:media.frame.meta", 0]]}),  # the worker itself stalled 9 s
             (t0 + 9.75, {"ev": [["b:computer.commands", 10, "x"], ["bad"]], "dropped": 2})]
    evs = lat.beat_events(beats)
    assert [n for _, n in evs] == ["c:media.frame.meta", "c:client.state", "c:media.frame.meta",
                                   "b:computer.commands"]
    assert lat.longest_gap([t for t, _ in evs] + [t0 + 9.6], t0, t0 + 10) == (9300, 200, 9500)
    assert lat.longest_gap([t0 + 1], t0, t0 + 10) is None
    gaps = lat.gap_report(beats, [t0 + 9.6], t0, t0 + 10)
    assert gaps[0] == "gaps: longest gap between any two worker events = 9300 ms (from t=200 to t=9500)"
    assert any("c:media.frame.meta messages (and t=0) = 9350 ms" in g for g in gaps), gaps
    assert any("screen lists (and t=0) = 9600 ms (from t=0 to t=9600)" in g for g in gaps), gaps
    assert any("worker beats (every 250 ms) = 9000 ms" in g for g in gaps), gaps
    lines = lat.beat_lines(beats, t0, t0 + 10)
    assert lines[0] == "t=250 newest worker event t=200 (c:client.state); since the last beat: " \
                       "c:media.frame.meta x1, c:client.state x1"
    assert lines[1] == "t=500 newest worker event t=200 (c:client.state); since the last beat: nothing"
    assert lines[3].endswith("b:computer.commands x1 (+2 more)")


def test_client_log_is_saved_at_the_end(tmp_path):
    class Done(FakeWorker):
        def err_items(self):
            return [(1, "freefall_pc: client log: window in front not read: uia timeout"),
                    (2, "freefall_pc: something else"), (3, "freefall_pc: client session s1 with b")]

    report = lat.Report(lambda _: None)
    lat.save_client_log(report, Done(), lists_dir=tmp_path, wait_s=0)
    text = (tmp_path / "client-log.txt").read_text(encoding="utf-8")
    assert "client log: window in front not read: uia timeout\nclient session s1 with b\n" in text
    row = report.rows[-1]
    assert row[1] == "client_log" and row[2] and "2 lines" in row[4] and "1 mention" in row[4]
    lat.save_client_log(report, None, lists_dir=tmp_path, wait_s=0)  # no worker: nothing
    assert len(report.rows) == 1


def test_opened_again_has_its_own_timeline(tmp_path):
    class AgainWorker(WatchWorker):
        def act(self, lines, wait_s=10.0, result_s=20.0):
            t = time.monotonic()
            self.arrive(t + 0.1, listed([dict(role="button", title="Icon", x=0, y=0, w=8, h=8)]))
            self.arrive(t + 0.2, listed([dict(role="row", title="delta-plan.txt", x=0, y=0, w=8, h=8)]))
            return dict(ok=True, lines=lines, ms=3, index=0, act_t=t, result_t=t + 0.05, reason="")

        def wait_list(self, test, after=0, timeout=10.0):
            for text in self.texts.values():
                if test(text):
                    return 0, time.monotonic(), text
            return None

    report = lat.Report(lambda _: None)
    case = lat.Case("explorer", report, AgainWorker(), timeout=30, lists_dir=tmp_path)
    text = case.again('open "C:\\\\x"', "files_listed_again", lambda t: "delta-plan" in t, ("delta-plan.txt",))
    assert "delta-plan.txt" in text
    steps = [r[1] for r in report.rows]
    assert steps == ["open_again", "files_listed_again", "list_timeline_again"], steps
    assert report.rows[-1][3] == 200 and "gaps: longest gap" in report.rows[-1][4]
    saved = (tmp_path / "explorer-timeline-again.txt").read_text(encoding="utf-8")
    assert "t=200 ms n=1 new=name:delta-plan.txt content=yes" in saved
    assert "worker events every 250 ms" in saved
    short = lat.Case("explorer", report, AgainWorker(), timeout=5, lists_dir=tmp_path)
    assert short.again("open x", "s", lambda t: True, ()) is None and report.rows[-1][1] == "open_again"


def listed_out_of_view(shown, hidden, monkeypatch):
    """A list as the switch-on pass sees it: `hidden` scrolled out of view."""
    from freefall.elements import AxAnswer
    from freefall.live import resolve

    monkeypatch.setattr(resolve, "LIST_OUT_OF_VIEW", True)
    answer = AxAnswer(dict(e) for e in shown)
    answer.out_of_view = tuple(dict(e) for e in hidden)
    text, _ = ScreenList().build(answer)
    return text


def page_rows(rows, side=None, top=0):
    return [dict(role="row", title=lat.LAST_ITEM if i == lat.PAGE_ITEMS else f"List entry {i}", x=0,
                 y=top + i * 50, w=90, h=40, **({"side": side} if side else {})) for i in rows]


def test_out_of_view_lines_and_the_row_furthest_below(monkeypatch):
    text = listed_out_of_view(ELEMENTS + page_rows(range(1, 6)),
                              page_rows(range(6, 30), "below") + page_rows([0], "above", top=-100), monkeypatch)
    hidden = lat.out_of_view_lines(text)
    assert len(hidden) == 25 and {side for *_, side in hidden} == {"above", "below"}
    assert lat.far_below(text) == next((n, nm) for n, _, nm, _ in hidden if nm == "List entry 29")
    assert lat.far_below(text, lambda nm: nm.endswith("7")) == next(
        (n, nm) for n, _, nm, _ in hidden if nm == "List entry 27")
    assert lat.in_view(text, "List entry 3") and not lat.in_view(text, "List entry 20")
    assert not lat.in_view(text, "List entry 99")
    # The rows a list names still count every row, on screen or not.
    assert lat.rows_listed(text) == list(range(0, 30))
    assert lat.out_of_view_lines(listed()) == [] and lat.far_below(listed()) is None


def test_the_page_names_a_clicked_row_and_its_rows_read_as_before():
    html = lat.page_html()
    assert '<ul id="rows">' in html and "<li>List entry 1</li>" in html
    assert '"JM Row " + li.textContent' in html and '"Status: " + li.textContent' in html
    assert "<li onclick" not in html


def test_none_out_of_view_is_reported_not_failed(monkeypatch):
    report = lat.Report(lambda _: None)
    case = lat.Case("firefox_oov", report, FakeWorker(), timeout=30)
    lat.report_out_of_view(case, listed(), "firefox")
    row = report.rows[-1]
    assert row[1] == "out_of_view_listed" and row[2] and row[3] == 0
    assert row[4].startswith("none: firefox exposes nothing out of view here")
    text = listed_out_of_view(ELEMENTS, page_rows(range(6, 9), "below"), monkeypatch)
    lat.report_out_of_view(case, text, "edge")
    assert report.rows[-1][3] == 3 and report.rows[-1][4] == "3 out of view (below:3)"


def test_a_far_click_clicks_the_row_furthest_below_and_waits_for_it(tmp_path, monkeypatch):
    class Page(FakeWorker):
        def __init__(self):
            super().__init__()
            self.acts, self.lists = [], [listed_out_of_view(page_rows(range(1, 6)), page_rows(range(6, 30), "below"),
                                                            monkeypatch)]

        def act(self, lines, wait_s=10.0, result_s=20.0):
            self.acts.append(lines)
            self.lists.append(listed([dict(role="document", title="JM Row List entry 29", x=0, y=0, w=9, h=9)]))
            return dict(ok=True, lines=lines, ms=5, index=1, result_t=time.monotonic(), reason="")

        def wait_list(self, test, after=0, timeout=10.0):
            for text in self.lists[after:]:
                if test(text):
                    return len(self.lists) - 1, time.monotonic(), text
            return None

    report = lat.Report(lambda _: None)
    worker = Page()
    case = lat.Case("edge_oov", report, worker, timeout=30, lists_dir=tmp_path)
    lat.far_click(case, worker.lists[0], lambda nm: bool(lat.ROW.search(nm)),
                  lambda name: lambda t: f"JM Row {name}" in t)
    n = lat.far_below(worker.lists[0])[0]
    assert worker.acts == [[f"click #{n}"]]
    assert [(r[1], r[2]) for r in report.rows] == [("far_click", True), ("far_click_seen", True)]
    lat.far_click(case, listed(), lambda nm: True, lambda name: lambda t: True)
    assert report.rows[-1][1:3] == ("far_click", True) and "skipped" in report.rows[-1][4]


def test_the_off_pass_check_and_the_list_times_against_it(monkeypatch):
    report = lat.Report(lambda _: None)
    lat.check_off_pass(report, [listed(), listed()])
    assert report.rows[-1][1:3] == ("off_pass_unchanged", True) and "2 lists" in report.rows[-1][4]
    bad = listed_out_of_view(ELEMENTS, page_rows([7], "below"), monkeypatch)
    lat.check_off_pass(report, [listed(), bad])
    assert report.rows[-1][1:3] == ("off_pass_unchanged", False)
    assert '(below, out of view)' in report.rows[-1][4]

    report = lat.Report(lambda _: None)
    report.add("chrome", "page_in_list", True, 900)
    report.add("chrome", "click_seen", True, 300)
    report.add("chrome_oov", "page_in_list", True, 1100)
    report.add("chrome_oov", "click_seen", True, 350)
    report.add("explorer_oov", "files_listed", True, 700)
    report.add("edge_oov", "page_in_list", False, None)
    lat.compare_passes(report)
    rows = {r[0]: r[4] for r in report.rows if r[1] == "list_ms_vs_off"}
    assert rows == {"chrome_oov": "page_in_list on=1100 off=900; click_seen on=350 off=300",
                    "explorer_oov": "files_listed on=700 off=n/a"}


def test_a_named_click_reports_found_and_whether_the_row_shows_selected_never_failing(tmp_path):
    files = [dict(role="row", title=f"jm-file-{i:03d}.txt", x=0, y=30 * i, w=90, h=24) for i in range(130, 150)]
    status = dict(role="text", title="1 item selected", x=0, y=800, w=90, h=20)

    class Explorer(FakeWorker):
        def __init__(self, ok):
            super().__init__()
            self.ok, self.acts, self.lists = ok, [], [listed(files[:3])]

        def act(self, lines, wait_s=10.0, result_s=20.0):
            self.acts.append(lines)
            if not self.ok:
                return dict(ok=False, lines=lines, ms=1600, index=1, result_t=None,
                            reason="could not find 'jm-file-140.txt' on screen")
            self.lists.append(listed([*files, status]))
            return dict(ok=True, lines=lines, ms=900, index=1, result_t=time.monotonic(), result="done", reason="")

        def wait_list(self, test, after=0, timeout=10.0):
            for text in self.lists[after:]:
                if test(text):
                    return len(self.lists) - 1, time.monotonic(), text
            return None

        def newest_list(self, after=0):
            return self.lists[-1]

    report = lat.Report(lambda _: None)
    worker = Explorer(ok=True)
    case = lat.Case("explorer_oov", report, worker, timeout=60, lists_dir=tmp_path)
    lat.named_click(case, "named_click", "jm-file-140.txt", "jm-file-140.txt")
    assert worker.acts == [['click @"jm-file-140.txt"']]
    assert [r[1:4] for r in report.rows] == [("named_click", True, 900), ("named_click_seen", True, report.rows[1][3])]
    assert "found=yes" in report.rows[0][4] and "in view and selected" in report.rows[1][4]

    report = lat.Report(lambda _: None)
    case = lat.Case("explorer_oov", report, Explorer(ok=False), timeout=60, lists_dir=tmp_path)
    lat.named_click(case, "partial_name_click", "file 075", "jm-file-075.txt")
    assert [(r[1], r[2]) for r in report.rows] == [("partial_name_click", True)]
    assert "found=no" in report.rows[0][4] and "could not find" in report.rows[0][4]

    report = lat.Report(lambda _: None)
    case = lat.Case("explorer_oov", report, Explorer(ok=True), timeout=5, lists_dir=tmp_path)
    lat.named_click(case, "named_click", "x", "x")
    assert report.rows[-1][1:3] == ("named_click", True) and "skipped" in report.rows[-1][4]
