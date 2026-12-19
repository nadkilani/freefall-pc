"""Opt-in: a real model at three desks at once, on real pages, timed.

Runs only when DESK_TEST_GEMINI_KEY is set; without it this prints "skipped"
and exits 0. The Windows workflow sets it only for a run a person starts by
hand with "desk_real" ticked (Actions, windows, Run workflow): it passes the
repository secret GEMINI_API_KEY under that name, so nothing else in the build
reads it. A push or a pull request never sets it, so the regular checks stay
offline. It calls the Gemini API and opens pages on the web, so each run costs
a little: three tasks of at most 9 model requests each (2 each when it was
last run by hand, since a desk reads its page's text).

What runs is what the Desks window runs: the packaged worker (bridge.py in the
stage's runtime), the native client bound to a headless Microsoft Edge with a
new profile, and the app's default Gemini model. The task is the first example
the Desks window offers a new person (DeskSheet.Examples in
pc/features/DeskSheet.cs; pc/tests/test_desk_link.py holds the two together),
so this is a check of the first thing a new person runs. Each desk gets the
task as the app gives it (the task, its line, and the form of the answer), and
its answer is read by name the way the table reads it.

It answers the questions the scripted checks cannot: does a real model find
its way on the web from an empty page, does it answer in the form it is asked
for, and how many requests and seconds does that take. It gates nothing: a
slow or failed run prints what happened and still exits 0.

DESK_TEST_DRY=1 runs the same plumbing with a scripted model and a page on
this computer (no key, no network): a check of this file, not of a model.
"""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

root = Path(__file__).resolve().parents[1]
STAGE = root / "dist" / os.getenv("PC_STAGE", "JumpMaster")  # verify.ps1 sets an absolute path
SECONDS = 180          # each desk's time limit: 9 model requests at the worker's 3 a minute
TASK = "Find the capital city, the population and the currency of this country on en.wikipedia.org."
COLUMNS = ["Capital", "Population", "Currency"]
# Each line, and what its capital and currency must contain to count as right.
STEP_FAULT = re.compile(r"c_\d+ ok=false ")   # one step's result, as the worker passes it on
LINES = {"Portugal": ("lisbon", "euro"), "Japan": ("tokyo", "yen"), "Kenya": ("nairobi", "shilling")}


def task_for(task, line, columns):
    """The words of DeskSheet.TaskFor, kept the same here."""
    form = "; ".join(c + ": ..." for c in columns) + "; Source: the address of the page the answer came from"
    return (f"{task}\n\nDo this for: {line}\n\nWhen you have the answer, finish with done and give it in exactly "
            f"this form, on one line: {form}\nWrite \"not found\" for anything the pages did not say. Do not guess.")


def cells(answer, names):
    """An answer read by name, as DeskSheet.Cells reads it: a name where the asked form puts
    it (at the start, or after a separator), and anywhere else only when it is nowhere like that.
    No two names share any of the answer. The end of a longer name's heading is that longer name's
    while it has no place yet, and after that a shorter name's only when it has no heading of its own."""
    def loose(name):
        return r"(?<![A-Za-z0-9])(" + re.escape(name) + r" *:)"

    def within(m, name):
        found = 0
        for other in names:
            if len(other) > len(name) and any(o.start(1) <= m.start(1) and o.end(1) >= m.end(1)
                                              for o in re.finditer(loose(other), answer, re.I)):
                if not any(n == other for _, _, n in marks):
                    return 2
                found = 1
        return found

    marks = []
    for asked in (True, False):
        for name in sorted(names, key=len, reverse=True):
            if any(n == name for _, _, n in marks):
                continue
            pattern = r"(?:^|[;|\n\r])[ \t]*(" + re.escape(name) + r" *:)" if asked else loose(name)
            free = [m for m in re.finditer(pattern, answer, re.I)
                    if not any(m.start(1) < end and m.end(1) > start for start, end, _ in marks)]
            m = next((m for m in free if within(m, name) == 0), None) or next((m for m in free if within(m, name) == 1), None)
            if m:
                marks.append((m.start(1), m.end(1), name))
    marks.sort()
    got = {n: "" for n in names}
    for i, (_, end, name) in enumerate(marks):
        stop = marks[i + 1][0] if i + 1 < len(marks) else len(answer)
        got[name] = answer[end:stop].strip().rstrip(";|,").strip()
    return got


def app_default(name):
    """A constant of the app (pc/App.cs), so this follows the app's default model."""
    m = re.search(r'const string ' + name + r'="([^"]+)"', (root / "pc" / "App.cs").read_text(encoding="utf-8"))
    return m.group(1)


def find_browser():
    places = [os.path.join(os.environ[r], "Microsoft", "Edge", "Application", "msedge.exe")
              for r in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA") if os.environ.get(r)]
    places += ["/usr/bin/microsoft-edge", "/usr/bin/google-chrome", "/usr/bin/chromium", "/opt/pw-browsers/chromium/chrome-linux64/chrome"]
    return next((p for p in places if os.path.exists(p)), None)


def start_browser(exe, profile):
    """The browser a desk gets (DeskRules.BrowserArgs). Returns the process and its DevTools address."""
    args = [exe, "--headless=new", "--user-data-dir=" + str(profile), "--remote-debugging-port=0", "--no-first-run",
            "--no-default-browser-check", "--disable-sync", "--mute-audio", "--window-size=1280,800"]
    if sys.platform.startswith("linux") and os.geteuid() == 0:
        args.append("--no-sandbox")
    proc = subprocess.Popen(args + ["about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    port_file = Path(profile) / "DevToolsActivePort"
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline and proc.poll() is None:
        lines = port_file.read_text().split("\n") if port_file.exists() else []
        if len(lines) >= 2 and lines[1]:
            return proc, "ws://127.0.0.1:%s%s" % (lines[0], lines[1])
        time.sleep(0.05)
    proc.kill()
    raise RuntimeError("the browser opened no DevTools port")


def outcome(finished, problem, step_fault):
    """How a desk ended, and why. A step that failed on the way to an answer is not a failure:
    the model went on and answered. It is the reason only when the task ended without one."""
    problem = problem or ("" if finished else step_fault)
    return ("finished" if finished and not problem else "stopped" if problem else "ended early"), problem


def desk(line, exe, command, cwd, fields, secret, rows):
    """One desk from its browser's start to its worker's end. Adds one row."""
    row = {"line": line, "outcome": "did not start", "steps": [], "requests": 0, "seconds": 0.0, "answer": "",
           "problem": "", "step_fault": "", "asked_first": 0, "browser_s": 0.0}
    rows.append(row)
    profile = tempfile.mkdtemp(prefix="desk-real-")
    browser = worker = None
    try:
        t0 = time.monotonic()
        browser, endpoint = start_browser(exe, profile)
        row["browser_s"] = round(time.monotonic() - t0, 2)
        req = dict(fields, task=task_for(TASK, line, COLUMNS), context="", instructions="", desktop=True, mode="background",
                   app="", identity="", approved=True, time_limit=SECONDS, desk={"endpoint": endpoint})
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        worker = subprocess.Popen(command, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=flags)
        started = time.monotonic()
        worker.stdin.write((json.dumps(req) + "\n").encode())
        worker.stdin.flush()
        killer = threading.Timer(SECONDS + 60, worker.kill)
        killer.start()
        finished = False
        for raw in worker.stdout:
            try:
                event = json.loads(raw.decode("utf-8", "replace"))
            except ValueError:
                continue
            kind, text = event.get("kind"), str(event.get("text") or "")
            if kind == "step":
                row["steps"].append(text[:120])
            elif kind == "usage" and event.get("phase") == "start":
                row["requests"] += 1
            elif kind == "summary":
                row["answer"] = text
            elif kind == "error":
                which = "step_fault" if STEP_FAULT.match(text) else "problem"
                row[which] = row[which] or (text.replace(secret, "<key>") if secret else text)[:300]
            elif kind == "review":
                row["asked_first"] += 1   # nobody answers here, so the step is declined after 45 s
            elif kind == "done":
                finished = True
        killer.cancel()
        worker.wait(timeout=30)
        row["seconds"] = round(time.monotonic() - started, 1)
        row["outcome"], row["problem"] = outcome(finished, row["problem"], row["step_fault"])
    except Exception as exc:  # noqa: BLE001 - this test reports, it never fails a build
        row["problem"] = (type(exc).__name__ + ": " + str(exc))[:300]
        if secret:
            row["problem"] = row["problem"].replace(secret, "<key>")
    finally:
        for proc in (worker, browser):
            if proc is not None and proc.poll() is None:
                proc.kill()
        shutil.rmtree(profile, ignore_errors=True)


def report(rows, model, title):
    for r in rows:
        got = cells(r["answer"], COLUMNS + ["Source"])
        want = LINES.get(r["line"])
        r["in_form"] = all(got[c] for c in COLUMNS)
        r["right"] = bool(want) and want[0] in got["Capital"].lower() and want[1] in got["Currency"].lower()
        r["cells"] = got
        print("RESULT desk", json.dumps({k: r[k] for k in ("line", "outcome", "requests", "seconds", "browser_s", "in_form", "right",
                                                            "asked_first", "answer", "problem", "steps")}), flush=True)
    done = [r for r in rows if r["outcome"] == "finished"]
    print(f"RESULT desks: {len(done)} of {len(rows)} finished with {model}, {sum(r['in_form'] for r in rows)} answered in the form, "
          f"{sum(r['right'] for r in rows)} right", flush=True)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(f"### {title}\n\n| line | outcome | model requests | seconds | steps | in the form | right | capital | population | currency | source |\n|---|---|---|---|---|---|---|---|---|---|---|\n")
            for r in rows:
                c = {k: v.replace("|", "/")[:80] for k, v in r["cells"].items()}
                f.write(f"| {r['line']} | {r['outcome']} {r['problem'][:120].replace('|', '/')} | {r['requests']} | {r['seconds']} | {len(r['steps'])} | "
                        f"{r['in_form']} | {r['right']} | {c['Capital']} | {c['Population']} | {c['Currency']} | {c['Source']} |\n")


def main():
    dry = os.environ.get("DESK_TEST_DRY") == "1"
    key = os.environ.get("DESK_TEST_GEMINI_KEY", "").strip()
    if not key and not dry:
        print("Desk real test skipped: DESK_TEST_GEMINI_KEY is not set")
        return
    exe = find_browser()
    if not exe:
        print("Desk real test skipped: no Microsoft Edge or Chrome here")
        return
    rows = []
    if dry:
        sys.path.insert(0, str(root / "pc" / "tests"))
        import harness
        from mock_model import MockModel
        answers = {"Portugal": "Capital: Lisbon; Population: 10.6 million; Currency: Euro; Source: https://en.wikipedia.org/wiki/Portugal"}
        command = [sys.executable, "-I", "-B", str(root / "pc" / "tests" / "launch.py"), json.dumps({"client": str(harness.build_client())})]
        with MockModel(plan=['done "%s"' % answers["Portugal"]]) as m:
            fields = dict(vendor="openai-compatible", model="m", key="", base_url=m.url, key_for=m.url)
            desk("Portugal", exe, command, str(root / "pc"), fields, "", rows)
        report(rows, "a scripted model", "Desks, dry run of the real test")
        return
    model = app_default("GeminiDefault")
    command = [str(STAGE / "runtime" / "python.exe"), "-I", "-B", "bridge.py"]
    fields = dict(vendor="gemini", model=model, key=key)
    threads = [threading.Thread(target=desk, args=(line, exe, command, str(STAGE / "runtime"), fields, key, rows)) for line in LINES]
    for t in threads:
        t.start()
    for t in threads:
        t.join(SECONDS + 150)
    report(rows, model, f"Three desks at once on this runner, real {model}: the first example a new person is offered")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        print("Desk real test FAILED to run:", type(exc).__name__, flush=True)
    sys.exit(0)
