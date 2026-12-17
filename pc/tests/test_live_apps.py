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
        if line == "scroll down":
            return dict(ok=False, lines=lines, ms=3, index=len(self.lists), result_t=time.monotonic(),
                        reason="scroll needs X Y DX DY")
        index = len(self.lists)
        if line.endswith(" 0 120"):
            self.top += 3
        elif line.endswith(" 0 600"):
            self.top += 12
        elif line == "press end":
            self.top = lat.PAGE_ITEMS - 9
        self.lists.append(self.page())
        return dict(ok=True, lines=lines, ms=5, index=index, result_t=time.monotonic(), reason="")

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
    rows = {r[1]: r for r in report.rows}
    assert rows["rows_before_scroll"][2] and "rows 1-10" in rows["rows_before_scroll"][4]
    assert not rows["scroll_down_words"][2]
    assert rows["scroll_1_notch_moved"][2] and "top row 1 -> 4 (3 rows, ~132 px)" in rows["scroll_1_notch_moved"][4]
    assert "DY about 400" in rows["scroll_1_notch_moved"][4], rows["scroll_1_notch_moved"]
    assert "top row 4 -> 16" in rows["scroll_600px_moved"][4]
    assert rows["end_key_last_item"][2]
    # The model fills the template with the top row's number (exact name first, not "List entry 10").
    assert worker.acts[1] == ["scroll {row/text:List entry 1} 0 120"]
    assert lat.fill(worker.acts[1], worker.lists[0]) == [
        "scroll #%d 0 120" % next(n for n, _, nm in lat.ldt.entries(worker.lists[0]) if nm == "List entry 1")]
