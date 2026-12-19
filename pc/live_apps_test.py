"""Live voice on real Windows apps, on the app's defaults (whole desktop, Drive).

Our stand-in for trying Live by hand on a real PC. It starts the packaged
worker once, with the scripted Live service of pc/live_desktop_test.py (no
key, no network), and drives real apps on this desktop through the real
client: Chrome, Firefox and Edge on a local page, Start, Notepad, File
Explorer, the Run dialog, Settings and Paint or Task Manager. Each request
is a tone sent as the microphone (one spoken request) and an act the scripted model answers with. The act's
lines are queued by this script as files; `{role:Name}` in a line becomes
the number the newest screen list gives that element (`click {button:Press
me}` -> `click #12`), as a real model writes it, and the model waits for a
list that names every target before it acts.

For each step it prints `RESULT app=<name> step=<what> ok=<true|false>
ms=<n> detail=<short>` (ms: from the act to its result for an act, from the
act's result to the first list that shows the change for a `*_seen` or
`*_listed` step, -1 when there is none), writes a table to
GITHUB_STEP_SUMMARY and saves each app's first screen list to
shots/lists/<app>.txt (the workflow uploads shots/**). For the apps whose
window is opened by an act (Explorer, Settings, Paint or Task Manager) it
also records every list that arrives from that act until the expected content
is listed (or 20 s): one `list_timeline` RESULT line and the whole timeline,
with the worker's log lines of that interval, in shots/lists/<app>-timeline.txt.
Each of these apps is then opened a second time, after it was closed
(`*_again` steps, <app>-timeline-again.txt), to tell a first start from every
start. The worker child reports every message between the brain and the
native client (`test_beat`, every 250 ms), so a timeline shows whether
everything stalled or only the lists. The client's own log is printed only
when it ends; it is saved to shots/lists/client-log.txt at the end of the run.

Then a second pass, on a worker of its own started with
FREEFALL_LIST_OUT_OF_VIEW=1, runs Edge, Chrome, Firefox and File Explorer (a
folder of 150 files): the lists also hold what is scrolled out of view. It
records how many entries out of view each list holds (none is reported, not
failed: that app exposes none), the list times against the first pass
(`list_ms_vs_off`), and whether `click #N` on an entry far below the fold
scrolled to it and clicked it (`far_click_seen`: the page's status names the
row, or the file shows in view). Explorer's list makes its rows only when
they are scrolled to, so it also clicks a file far below by name
(`named_click`, `click @"jm-file-140.txt"`) and one by a part of its name
(`partial_name_click`, `click @"file 075"`): whether the brain found it in
the list, how long the act took, and whether the next list shows it in view
and selected (reported, never failed). `off_pass_unchanged` is false when any list
of the first pass held a line out of view.

It gates nothing. Every app has its own time limit and closes what it
opened, a failure in one app never stops the next, the whole run stops after
eight minutes (four more for the second pass) with what it has, and it always
exits 0.

pc/tests/test_live_apps.py runs the parts that do not need Windows (the
template filling, the act queue, the reporting) against a stand-in client.
"""

import csv
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import time
import uuid

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.append(str(HERE))  # `python -I` leaves the script's own folder off sys.path
import live_desktop_test as ldt  # noqa: E402

ROOT = HERE.parent
LISTS_DIR = ROOT / "shots" / "lists"
APP_TIMEOUT_S = 60.0
TOTAL_S = 480.0  # eight minutes: nine apps
ACT_GAP_S = 1.5  # quiet between two requests, as a person leaves
MAX_TURNS = 400
TIMELINE_S = 20.0  # how long a list timeline follows an act that opens a window
TIMELINE_CHARS = 1500  # the list_timeline RESULT line's detail
ERR_KEEP = 5000  # worker stderr lines kept (their times are searched per timeline)
LOG_WORDS = re.compile(r"time ?out|timed out|not read|uia|budget|stale", re.I)
BEAT_S = 0.25  # the worker child reports the brain <-> client messages it passed this often
BEAT_MAX = 80  # messages named per beat (the rest are counted)
# Extra seconds for the apps that are opened twice (warm against cold).
# explorer_oov: two clicks by name after the far click; still within the
# switch-on pass's OUT_OF_VIEW_S.
CASE_EXTRA_S = {"explorer": 35.0, "settings": 30.0, "extra_app": 30.0, "explorer_oov": 25.0,
                # Room for Firefox's second start (Browser.attempts) and the steps after it.
                "firefox": 30.0, "firefox_oov": 30.0}
NO_WINDOW = ldt.NO_WINDOW

# ------------------------------------------------------------ act templates
# `{button:Press me}`, `{*:alpha-report|alpha-report.txt}`, `{field/combobox:Search}`:
# a role (or roles split by /, * for any) and names split by |.
TEMPLATE = re.compile(r"\{([a-z*/]+):([^{}]+)\}")


def norm(text):
    return str(text).replace("\u2019", "'").replace("\u2018", "'").casefold().strip()


def find_number(text, role, names):
    """The list number of the element with this role and one of these names:
    an exact name first (in the order given), then a name that contains one.
    Names `*`: the first element with this role, whatever its name."""
    roles = None if role == "*" else set(role.split("/"))
    alts = [norm(a) for a in names.split("|") if a.strip()]
    items = [(n, norm(nm)) for n, r, nm in ldt.entries(text) if roles is None or r in roles]
    if alts == ["*"]:
        return items[0][0] if items else None
    for a in alts:
        for n, nm in items:
            if nm == a:
                return n
    for a in alts:
        for n, nm in items:
            if a in nm:
                return n
    return None


def fill(lines, text):
    """The lines with every template replaced by `#N` from this list, or None
    when the list does not name one of them."""
    if text is None:
        return None
    missing = []

    def number(m):
        n = find_number(text, m.group(1), m.group(2))
        if n is None:
            missing.append(m.group(0))
            return m.group(0)
        return f"#{n}"

    out = [TEMPLATE.sub(number, line) for line in lines]
    return None if missing else out


def q(text):
    """Text quoted for an act line, with the escapes the line parser reads."""
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"') + '"'


def has(text, role, names):
    return find_number(text or "", role, names) is not None


def role_counts(items, keep=6):
    """`text:20,button:5`: the commonest roles of list entries, most first."""
    roles = {}
    for _, r, _ in items:
        roles[r] = roles.get(r, 0) + 1
    return ",".join(f"{r}:{c}" for r, c in sorted(roles.items(), key=lambda rc: -rc[1])[:keep])


def describe_list(text, keep=6):
    """A short account of a screen list: its size, roles and first lines."""
    items = ldt.entries(text or "")
    top = "; ".join(line.strip() for line in (text or "").splitlines()[1 : keep + 1])
    return f"lines={len(items)} roles={role_counts(items) or 'none'} first: {top or '(none)'}"


# ------------------------------------------------------------ list timelines
def timeline_entry(ms, text, base_n, marks, fg, content):
    """One list in a timeline: ms since the act, its size and roles, whether
    it shows the new window (`name:<mark>` when an entry names one of marks,
    `jump` when it has clearly more lines than the list before the act,
    else `no`), the foreground window then, and whether it had the content."""
    items = ldt.entries(text or "")
    names = [norm(nm) for _, _, nm in items]
    hit = next((m for m in marks if any(norm(m) in nm for nm in names)), None)
    n = len(items)
    jump = base_n is not None and n - base_n >= max(5, base_n // 5)
    new = f"name:{hit}" if hit else "jump" if jump else "no"
    return dict(ms=int(round(ms)), n=n, roles=role_counts(items, keep=8) or "none", new=new, fg=str(fg or ""),
                content=bool(content))


def timeline_part(e):
    fg = " ".join(e["fg"].replace(";", ",").split())[:40] or "?"
    return f"t={e['ms']} n={e['n']} new={e['new']} fg={fg}" + (" CONTENT" if e["content"] else "")


def format_timeline(entries, limit=TIMELINE_CHARS):
    """The timeline as one line of at most `limit` characters: when too long,
    its first entries and its last three, with how many were left out."""
    parts = [timeline_part(e) for e in entries]
    text = "; ".join(parts)
    if len(text) <= limit:
        return text or "(no list arrived)"
    tail = parts[-3:]
    head = []
    for p in parts[:-3]:
        trial = "; ".join(head + [p, f"... {len(parts) - len(head) - 4} more ..."] + tail)
        if len(trial) > limit:
            break
        head.append(p)
    text = "; ".join(head + [f"... {len(parts) - len(head) - len(tail)} more ..."] + tail)
    return text[:limit]


def log_hits(items, t0, t1):
    """(time, line) items between t0 and t1 that mention a timeout, "not
    read", uia, budget or stale."""
    return [(t, line) for t, line in items if t0 <= t <= t1 and LOG_WORDS.search(line)]


def beat_events(beats):
    """(time, name) of every brain <-> client message the beats name, oldest
    first: a beat that arrived at t says each message came `ago` ms before."""
    out = []
    for t, data in beats:
        for item in data.get("ev") or []:
            try:
                name, ago = str(item[0]), float(item[1])
            except (TypeError, ValueError, IndexError):
                continue
            out.append((t - ago / 1000, name))
    return sorted(out)


def longest_gap(times, t0, t1):
    """(gap ms, from ms, to ms) of the longest gap between two of these times
    within t0..t1, the ms counted from t0; None with fewer than two."""
    inside = sorted(t for t in times if t0 <= t <= t1)
    if len(inside) < 2:
        return None
    a, b = max(zip(inside, inside[1:]), key=lambda ab: ab[1] - ab[0])
    return int(round((b - a) * 1000)), int(round((a - t0) * 1000)), int(round((b - t0) * 1000))


def gap_text(gap, what="any two worker events"):
    if gap is None:
        return f"longest gap between {what} = n/a (fewer than two in the interval)"
    return f"longest gap between {what} = {gap[0]} ms (from t={gap[1]} to t={gap[2]})"


def beat_lines(beats, t0, t1):
    """One line per beat in t0..t1: when it came, the newest message so far
    (any kind) and what it named."""
    out, newest = [], None
    for t, data in beats:
        evs = beat_events([(t, data)])
        if evs:
            newest = evs[-1]
        if t < t0 or t > t1:
            continue
        kinds = {}
        for _, name in evs:
            kinds[name] = kinds.get(name, 0) + 1
        said = ", ".join(f"{k} x{n}" for k, n in sorted(kinds.items(), key=lambda kn: -kn[1])) or "nothing"
        last = f"t={int(round((newest[0] - t0) * 1000))} ({newest[1]})" if newest else "none yet"
        more = f" (+{data.get('dropped')} more)" if data.get("dropped") else ""
        out.append(f"t={int(round((t - t0) * 1000))} newest worker event {last}; since the last beat: {said}{more}")
    return out


def gap_report(beats, list_times, t0, t1):
    """The gaps lines: any message or list, each kind on its own, and the beats
    themselves (a long one: the worker process itself stalled)."""
    evs = beat_events(beats)
    times = [t for t, _ in evs] + list(list_times)
    lines = ["gaps: " + gap_text(longest_gap(times, t0, t1))]
    names = sorted({n for _, n in evs})
    for name in names:
        lines.append("  " + gap_text(longest_gap([t for t, n in evs if n == name] + [t0], t0, t1),
                                     f"{name} messages (and t=0)"))
    lines.append("  " + gap_text(longest_gap(list(list_times) + [t0], t0, t1), "screen lists (and t=0)"))
    lines.append("  " + gap_text(longest_gap([t for t, _ in beats], t0, t1), "worker beats (every 250 ms)"))
    return lines


def timeline_text(app, act_line, base_n, entries, logs, t0, note="", beats=None, gaps=None):
    """The whole timeline as the text of shots/lists/<app>-timeline.txt."""
    out = [
        f"{app}: every screen list from the act {act_line!r} (t=0) until the expected content was listed "
        f"or {TIMELINE_S:.0f} s",
        f"lines in the newest list before the act: {base_n if base_n is not None else 'none'}",
    ]
    if note:
        out.append(note)
    out.append("")
    for e in entries:
        out.append(f"t={e['ms']} ms n={e['n']} new={e['new']} content={'yes' if e['content'] else 'no'} "
                   f"fg={e['fg']!r} roles={e['roles']}")
    if not entries:
        out.append("(no list arrived)")
    if gaps:
        out += [""] + gaps
    if beats is not None:
        out += ["", "worker events every 250 ms (messages between the brain and the native client: c: from the "
                "client, b: from the brain):"]
        out += beats or ["(no beat arrived: the worker reported nothing)"]
    out += ["", "worker log lines in this interval that mention a timeout, not read, uia, budget or stale:"]
    out += [f"t={int((t - t0) * 1000)} ms {line}" for t, line in logs] or ["(none)"]
    out += ["", "(the native client's own output reaches this script only through the worker when the client "
            "ends, so only the worker's stderr is searched here)"]
    return "\n".join(out) + "\n"


class Timeline:
    """Every screen list that arrives while it is open, with the time it
    arrived and the foreground window's title then: hooked where the worker's
    output is read (Worker.watch), not polled."""

    def __init__(self, worker, marks=(), foreground=None):
        self.worker, self.marks, self.foreground = worker, tuple(marks), foreground
        self.seen = []  # (time, test_list line, foreground title)
        self.beats = []  # (time, test_beat data)
        self.created_t = time.monotonic()
        self.base = worker.newest_list() if hasattr(worker, "newest_list") else None
        self.open = True
        worker.watch(self._on)

    def _on(self, t, line):
        if ldt.kind(line, "test_beat"):
            self.beats.append((t, ldt.event(line)))
            return
        if not ldt.kind(line, "test_list"):
            return
        fg = ""
        if self.foreground is not None:
            try:
                fg = self.foreground()
            except Exception as exc:  # noqa: BLE001 - measurement only
                fg = f"? ({type(exc).__name__})"
        self.seen.append((t, line, fg))

    def close(self):
        if self.open:
            self.open = False
            self.worker.unwatch(self._on)


# ------------------------------------------------------------ the worker child
def next_spec(acts):
    """The oldest act queued in folder `acts`, taken off the queue, or None."""
    for path in sorted(Path(acts).glob("act-*.json")):
        try:
            spec = json.loads(path.read_text(encoding="utf-8"))
            path.unlink()
            return spec
        except (OSError, ValueError):
            continue
    return None


def queued_turn(report, acts):
    """Each spoken request: the next queued act, its templates filled from the
    newest screen list that names every target."""
    import asyncio

    async def turn(backend):
        spec = None
        for _ in range(50):
            spec = next_spec(acts)
            if spec is not None:
                break
            await asyncio.sleep(0.1)
        if spec is None:
            report("test_act", lines=[], id=None, reason="no act was queued for this request")
            return [("transcript_out", {"text": "Nothing to do."})]
        wait_s = float(spec.get("wait_s", 10))
        lines = list(spec.get("lines") or [])
        if any(TEMPLATE.search(line) for line in lines):
            text = await backend.wait_context(lambda t: fill(lines, t) is not None, wait_s)
            lines = fill(lines, text)
        if not lines:
            reason = "no screen list named every target in %.0f s" % wait_s
            report("test_act", lines=[], id=spec.get("id"), reason=reason)
            return [("transcript_out", {"text": "I cannot see it."})]
        report("test_act", lines=lines, id=spec.get("id"))
        return [("act", {"lines": lines})]

    return turn


MESSAGE_TYPE = re.compile(r'"type"\s*:\s*"([^"]{1,60})"')


def message_name(direction, msg):
    """`c:client.state`, `b:computer.commands`, `c:binary`: a message between
    the brain and the native client by direction (c: from the client, b: from
    the brain) and type, read from its first characters without parsing it."""
    if isinstance(msg, (bytes, bytearray, memoryview)):
        return direction + ":binary"
    m = MESSAGE_TYPE.search(str(msg)[:300])
    return direction + ":" + (m.group(1) if m else "?")


class Probe:
    """In the worker child: notes each message the worker passes between the
    brain and the native client, and every BEAT_S reports them as one
    `test_beat` line (`ev`: [name, ms before the beat]), from a thread of its
    own, so beats go on while the worker's event loop is stuck."""

    def __init__(self, report):
        self.report = report
        self.lock = threading.Lock()
        self.pending = []
        self.total = 0

    def note(self, name):
        with self.lock:
            self.pending.append((time.monotonic(), name))
            self.total += 1

    def beat(self):
        with self.lock:
            items, self.pending = self.pending, []
            total = self.total
        now = time.monotonic()
        ev = [[name, int((now - t) * 1000)] for t, name in items[-BEAT_MAX:]]
        self.report("test_beat", "", ev=ev, n=total, dropped=max(0, len(items) - BEAT_MAX))

    def run(self):
        while True:
            time.sleep(BEAT_S)
            try:
                self.beat()
            except Exception:  # noqa: BLE001 - measurement only
                pass


PROBE = []


def install_probe(report):
    """Wrap the worker's pass-through (freefall_pc.activity.Activity) in this
    child only, once: messages pass unchanged, each is noted by the Probe."""
    if PROBE:
        return PROBE[0]
    from freefall_pc import activity

    probe = Probe(report)
    PROBE.append(probe)
    passed_on, sent = activity.Activity._from_client, activity.Activity.send

    async def _from_client(self, msg):
        probe.note(message_name("c", msg))
        return await passed_on(self, msg)

    async def send(self, msg):
        probe.note(message_name("b", msg))
        return await sent(self, msg)

    activity.Activity._from_client, activity.Activity.send = _from_client, send
    threading.Thread(target=probe.run, daemon=True).start()
    return probe


def apps_backend(report, silence_ms, acts):
    """The scripted Live backend: every request runs the next queued act.
    Every list it is sent is saved whole (the event holds 4000 characters)."""
    from freefall.live.fake import FakeLiveBackend

    try:
        install_probe(report)
    except Exception as exc:  # noqa: BLE001 - the session runs without beats
        report("test_probe", f"no probe: {type(exc).__name__}: {exc}"[:300])
    lists = Path(acts) / "lists"
    lists.mkdir(parents=True, exist_ok=True)
    count = [0]

    class Backend(FakeLiveBackend):
        async def send_context(self, text):
            ok = await super().send_context(text)
            if ok:
                count[0] += 1
                path = lists / f"{count[0]:05d}.txt"
                try:
                    path.write_text(text, encoding="utf-8")
                except OSError:
                    path = None
                report(
                    "test_list",
                    text[:3500],
                    seq=count[0],
                    lines=len(ldt.entries(text)),
                    chars=len(text),
                    file=str(path) if path else "",
                )
            return ok

        async def send_tool_result(self, call_id, name, result):
            report("test_result", json.dumps(result)[:1500], name=name, ok=result.get("ok"))
            await super().send_tool_result(call_id, name, result)

    turn = queued_turn(report, acts)
    backend = Backend("apps", script=[turn] * MAX_TURNS, silence_ms=silence_ms)
    backend.name = ldt.SCRIPTED_NAME  # acts as a real model may (see live_desktop_test.scripted_backend)
    return backend


def worker_main(settings):
    ldt.worker_main(settings, lambda report, silence_ms: apps_backend(report, silence_ms, settings["acts"]))


# ------------------------------------------------------------ this side
class Worker:
    """One Live session in the worker child, on the app's defaults."""

    def __init__(self, client=None, env=None, log=print):
        self.acts = Path(tempfile.mkdtemp(prefix="jm-acts-"))
        settings = {"acts": str(self.acts)}
        if client:
            settings["client"] = str(client)
        self.cmd = ldt.worker_command(settings, script=__file__)
        self.env, self.log = env, log
        self.proc = self.out = self.err = None
        self.stop_room = threading.Event()
        self.speaking = threading.Event()
        self.lock = threading.Lock()
        self.seq = 0
        self.reviews = 0
        self.texts = {}  # list seq -> whole text
        self.last_result_t = 0.0
        self.watchers = []  # fn(time, line) for each test_list line, called as it is read

    # -- plumbing
    def send(self, op, **fields):
        with self.lock:
            try:
                self.proc.stdin.write((json.dumps(dict(op=op, **fields)) + "\n").encode())
                self.proc.stdin.flush()
            except (OSError, ValueError, AttributeError):
                pass

    def watch(self, fn):
        self.watchers.append(fn)

    def unwatch(self, fn):
        try:
            self.watchers.remove(fn)
        except ValueError:
            pass

    def err_items(self):
        """The worker's stderr lines kept, as (time, line)."""
        if self.err is None:
            return []
        with self.err.cond:
            return list(self.err.items)

    def _on_line(self, line):
        if self.watchers:
            t = time.monotonic()
            for fn in list(self.watchers):
                try:
                    fn(t, line)
                except Exception:  # noqa: BLE001 - a timeline never stops the reader
                    pass
        if ldt.kind(line, "review"):  # the gate asks: approve, as the person would (counted)
            self.reviews += 1
            self.send("review", id=ldt.event(line).get("id"), approve=True)

    def _audio(self, pcm):
        import base64

        self.seq += 1
        self.send("audio", pcm=base64.b64encode(pcm).decode(), seq=self.seq)

    def _room(self):
        while not self.stop_room.is_set():
            if not self.speaking.is_set():
                self._audio(ldt.QUIET)
            time.sleep(0.04)

    def speak(self):
        pcm = ldt.tone()
        self.speaking.set()
        t0 = time.monotonic()
        try:
            for n, i in enumerate(range(0, len(pcm), ldt.CHUNK)):
                self._audio(pcm[i : i + ldt.CHUNK].ljust(ldt.CHUNK, b"\0"))
                wait = t0 + (n + 1) * 0.04 - time.monotonic()
                if wait > 0:
                    time.sleep(wait)
        finally:
            self.speaking.clear()

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self, timeout=60.0):
        """Start the worker and turn Live on: (ok, ms, detail)."""
        t0 = time.monotonic()
        self.proc = subprocess.Popen(
            self.cmd,
            cwd=str(ldt.RUNTIME if ldt.RUNTIME.exists() else HERE),
            env=self.env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=NO_WINDOW,
        )
        track(self.proc)
        self.out = ldt.Lines(self.proc.stdout, on_line=self._on_line)
        self.err = ldt.Lines(self.proc.stderr, keep=ERR_KEEP)
        with self.lock:
            self.proc.stdin.write((json.dumps(ldt.request("drive")) + "\n").encode())
            self.proc.stdin.flush()
        on = self.out.wait(
            lambda s: ldt.kind(s, "live_state") or ldt.kind(s, "error") or ldt.kind(s, "done"), timeout=timeout
        )
        ms = int((time.monotonic() - t0) * 1000)
        if on is None or ldt.event(on[1][1]).get("on") is not True:
            return False, ms, (on[1][1][:200] if on else f"no live_state in {timeout:.0f} s")
        threading.Thread(target=self._room, daemon=True).start()
        return True, ms, "provider=%s" % ldt.event(on[1][1]).get("provider")

    def stop(self):
        self.stop_room.set()
        if self.proc is None:
            return
        self.send("live_stop")
        try:
            self.proc.wait(10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                pass

    # -- lists
    def list_text(self, line):
        """The whole text of a test_list line (read from its file once)."""
        data = ldt.event(line)
        seq = data.get("seq")
        if seq not in self.texts:
            text = data.get("text", "")
            try:
                if data.get("file"):
                    text = Path(data["file"]).read_text(encoding="utf-8")
            except OSError:
                pass
            self.texts[seq] = text
        return self.texts[seq]

    def count(self):
        return self.out.count() if self.out else 0

    def wait_list(self, test, after=0, timeout=10.0):
        """The first list at line index >= after that passes test(text):
        (index, time, text), or None."""
        if self.out is None or timeout <= 0:
            return None
        found = self.out.wait(
            lambda s: ldt.kind(s, "test_list") and bool(test(self.list_text(s))), after=after, timeout=timeout
        )
        if found is None:
            return None
        return found[0], found[1][0], self.list_text(found[1][1])

    def newest_list(self, after=0):
        lines = self.out.lines() if self.out else []
        for line in reversed(lines[after:]):
            if ldt.kind(line, "test_list"):
                return self.list_text(line)
        return None

    # -- acts
    def act(self, lines, wait_s=10.0, result_s=20.0):
        """Queue an act and speak a request: dict(ok, lines, ms, result,
        index, result_t, reason). ms: from the model's act to its result."""
        gap = ACT_GAP_S - (time.monotonic() - self.last_result_t)
        if gap > 0:
            time.sleep(gap)
        aid = uuid.uuid4().hex[:8]
        path = self.acts / f"act-{time.time_ns():020d}-{aid}.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"id": aid, "lines": list(lines), "wait_s": wait_s}), encoding="utf-8")
        os.replace(tmp, path)
        before = self.count()
        self.speak()
        got = self.out.wait(
            lambda s: ldt.kind(s, "test_act") and ldt.event(s).get("id") == aid, after=before, timeout=wait_s + 8
        )
        out = dict(ok=False, lines=None, ms=None, result=None, index=self.count(), result_t=None, reason="")
        if got is None:
            for p in (path, tmp):
                try:
                    p.unlink()
                except OSError:
                    pass
            out["reason"] = "the scripted model did not answer (worker alive=%s)" % self.alive()
            return out
        data = ldt.event(got[1][1])
        out["lines"], out["index"], out["act_t"] = data.get("lines"), got[0], got[1][0]
        if not out["lines"]:
            out["reason"] = str(data.get("reason"))
            return out
        res = self.out.wait(lambda s: ldt.kind(s, "test_result"), after=got[0], timeout=result_s)
        if res is None:
            out["reason"] = f"no tool result in {result_s:.0f} s"
            return out
        self.last_result_t = res[1][0]
        rdata = ldt.event(res[1][1])
        out.update(ok=rdata.get("ok") is True, ms=int((res[1][0] - got[1][0]) * 1000))
        out.update(result=str(rdata.get("text", ""))[:400], result_t=res[1][0])
        if not out["ok"]:
            out["reason"] = out["result"]
        return out


# ------------------------------------------------------------ reporting
def one_line(text, limit=180):
    return " ".join(str(text).split())[:limit]


def result_line(app, step, ok, ms, detail, limit=180):
    return "RESULT app=%s step=%s ok=%s ms=%d detail=%s" % (
        app,
        step,
        "true" if ok else "false",
        -1 if ms is None else int(ms),
        one_line(detail, limit),
    )


class Report:
    def __init__(self, emit=print):
        self.rows, self.emit = [], emit
        self.lock = threading.Lock()
        self.closed = False

    def add(self, app, step, ok, ms=None, detail="", limit=180):
        with self.lock:
            if self.closed:
                return
            self.rows.append((app, step, bool(ok), ms, one_line(detail, limit)))
            self.emit(result_line(app, step, ok, ms, detail, limit))

    def markdown(self):
        def cell(v):
            return str(v).replace("|", "/")

        ok = sum(1 for r in self.rows if r[2])
        out = [
            "### Live on real apps (whole desktop, Drive, scripted Live service)",
            "",
            f"{ok} of {len(self.rows)} steps ok.",
            "",
            "| app | step | ok | ms | detail |",
            "|---|---|---|---|---|",
        ]
        for app, step, good, ms, detail in self.rows:
            out.append(
                f"| {cell(app)} | {cell(step)} | {'yes' if good else 'NO'} | {'' if ms is None else int(ms)} | "
                f"{cell(detail)} |"
            )
        return "\n".join(out) + "\n"

    def finish(self):
        """Print and write the summary once."""
        with self.lock:
            if self.closed:
                return
            self.closed = True
            text = self.markdown()
        self.emit(text)
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary:
            try:
                with open(summary, "a", encoding="utf-8") as f:
                    f.write(text + "\n")
            except OSError as exc:
                self.emit(f"could not write the job summary: {exc}")


class Case:
    """One app's run: its own deadline, its steps, its first list."""

    def __init__(self, name, report, worker, timeout=APP_TIMEOUT_S, lists_dir=LISTS_DIR):
        self.name, self.report, self.worker = name, report, worker
        self.deadline = time.monotonic() + timeout
        self.lists_dir = lists_dir
        self.saved = False
        self.start = worker.count()
        self.timelines = []
        self.profile_suffix = ""  # the switch-on pass starts each browser on a profile of its own

    def left(self, cap=None):
        left = max(0.0, self.deadline - time.monotonic())
        return left if cap is None else min(cap, left)

    def step(self, step, ok, ms=None, detail="", limit=180):
        self.report.add(self.name, step, ok, ms, detail, limit)
        return ok

    def save(self, text, note=""):
        """Save the app's first list, once."""
        if self.saved or not text:
            return
        self.saved = True
        try:
            self.lists_dir.mkdir(parents=True, exist_ok=True)
            (self.lists_dir / f"{self.name}.txt").write_text(text + ("\n" + note if note else ""), encoding="utf-8")
        except OSError as exc:
            self.step("save_list", False, detail=str(exc))

    def act(self, step, lines, wait_s=10.0):
        """Run one act and report it: the act's result dict."""
        if self.left() < 3:
            self.step(step, False, detail="no time left for this app")
            return dict(ok=False, lines=None, ms=None, index=self.worker.count(), result_t=None)
        r = self.worker.act(lines, wait_s=self.left(wait_s), result_s=self.left(20))
        detail = " ; ".join(r["lines"] or []) + (" -> " + r["reason"] if r.get("reason") else "")
        self.step(step, r["ok"], r["ms"], detail or "no act")
        return r

    def seen(self, step, test, act, timeout=10.0, show=None):
        """The first list from `act` on that passes test: reported with the ms
        from the act's result (negative: it came before the result). Its text, or None."""
        after = act["index"] if act and act.get("index") is not None else self.worker.count()
        found = self.worker.wait_list(test, after=after, timeout=self.left(timeout))
        if found is None:
            newest = self.worker.newest_list(self.start)
            self.step(step, False, detail="not in any list; newest: " + describe_list(newest))
            return None
        _, t, text = found
        base = act.get("result_t") if act else None
        ms = int((t - base) * 1000) if base else None
        self.step(step, True, ms, show(text) if show else describe_list(text, 3))
        return text

    def timeline(self, marks=(), foreground=None):
        """Start recording every list that arrives (before the act that opens a window)."""
        if foreground is None and sys.platform == "win32":
            try:
                foreground = win().foreground  # Win made here, on this thread
            except Exception:  # noqa: BLE001 - the timeline goes on without titles
                foreground = None
        tl = Timeline(self.worker, marks, foreground)
        self.timelines.append(tl)
        return tl

    def list_timeline(self, tl, act, test, step="list_timeline"):
        """Report the lists `tl` saw from the act's line until the first that
        passes test (or TIMELINE_S): one list_timeline step and
        shots/lists/<app>-timeline.txt. Never raises: a measurement only."""
        tl.close()
        try:
            return self._list_timeline(tl, act, test, step)
        except Exception as exc:  # noqa: BLE001 - the app's other steps still run
            self.step(step, False, detail=f"{type(exc).__name__}: {exc}")
            return []

    def _list_timeline(self, tl, act, test, step):
        t0 = (act or {}).get("act_t")
        note = ""
        if not t0:
            t0 = tl.created_t
            note = "the act never reached the model: t=0 is when the timeline started"
        end = t0 + TIMELINE_S
        base = tl.base
        entries, first = [], None
        for t, line, fg in tl.seen:
            text = self.worker.list_text(line)
            if t < t0:
                base = text  # the newest list before the act
                continue
            if t > end:
                break
            e = timeline_entry((t - t0) * 1000, text, None, tl.marks, fg, test(text))
            entries.append((e, text))
            if e["content"]:
                first = e["ms"]
                break
        base_n = len(ldt.entries(base)) if base else None
        rows = [timeline_entry(e["ms"], text, base_n, tl.marks, e["fg"], e["content"]) for e, text in entries]
        stop = t0 + (first / 1000 if first is not None else TIMELINE_S)
        logs = log_hits(self.worker.err_items() if hasattr(self.worker, "err_items") else [], t0, stop)
        act_line = " ; ".join((act or {}).get("lines") or []) or "(no act)"
        list_times = [t for t, _, _ in tl.seen if t0 <= t <= stop]
        gaps = gap_report(tl.beats, list_times, t0, stop)
        beats = beat_lines(tl.beats, t0, stop)
        suffix = step.removeprefix("list_timeline")
        path = self.lists_dir / f"{self.name}-timeline{suffix.replace('_', '-')}.txt"
        try:
            self.lists_dir.mkdir(parents=True, exist_ok=True)
            path.write_text(timeline_text(self.name, act_line, base_n, rows, logs, t0, note, beats, gaps),
                            encoding="utf-8")
        except OSError as exc:
            self.step("save_timeline", False, detail=str(exc))
        detail = format_timeline(rows) + " | " + gaps[0] + (f" | {len(logs)} worker log hits" if logs else "")
        self.step(step, True, first, detail, limit=TIMELINE_CHARS + 200)
        return rows

    def again(self, line, seen_step, test, marks, show=None):
        """Open the window again after it was closed (warm against cold): the
        act `open_again`, `seen_step` and `list_timeline_again`. Its text or None."""
        if self.left() < 15:
            self.step("open_again", False, detail="no time left for the second open")
            return None
        tl = self.timeline(marks)
        opened = self.act("open_again", [line])
        text = self.seen(seen_step, test, opened, timeout=20, show=show)
        self.list_timeline(tl, opened, test, "list_timeline_again")
        return text

    def finish(self):
        for tl in self.timelines:
            tl.close()
        if not self.saved:
            newest = self.worker.newest_list(self.start)
            self.save(newest, "(no list matched; this is the newest list seen while the app ran)")


def run_cases(cases, report, make_worker, total_deadline, app_timeout=APP_TIMEOUT_S, lists_dir=LISTS_DIR):
    """Run each (name, function) with a fresh deadline. A case that raises
    is reported and the next one runs; a worker that ended is started again."""
    worker = None
    try:
        for name, fn in cases:
            if time.monotonic() > total_deadline - 10:
                report.add(name, "skipped", False, detail="the run's time limit was reached")
                continue
            if worker is None or not worker.alive():
                if worker is not None:
                    report.add(name, "worker_restart", False, detail="the Live worker had ended; starting it again")
                    worker.stop()
                worker = make_worker()
                ok, ms, detail = worker.start()
                report.add(name, "live_on", ok, ms, detail)
                if not ok:
                    tail = " | ".join(worker.err.lines()[-5:]) if worker.err else ""
                    report.add(name, "worker_stderr", False, detail=tail or "(empty)")
                    worker.stop()
                    worker = None
                    continue
            limit = app_timeout + CASE_EXTRA_S.get(name, 0.0)
            leave_task_view(report, name)
            case = Case(name, report, worker, timeout=min(limit, total_deadline - time.monotonic()),
                        lists_dir=lists_dir)
            try:
                fn(case)
            except Exception as exc:  # noqa: BLE001 - one app never stops the others
                case.step("error", False, detail=f"{type(exc).__name__}: {exc}")
            finally:
                try:
                    case.finish()
                except Exception as exc:  # noqa: BLE001
                    report.add(name, "save_list", False, detail=f"{type(exc).__name__}: {exc}")
    finally:
        if worker is not None:
            worker.stop()
    return worker


# ------------------------------------------------------------ Windows helpers
STARTED = []  # processes this script started (killed with their trees at the end)


def track(proc):
    STARTED.append(proc)


def run(args, timeout=15):
    """A short command, never through a shell: (returncode, stdout) or (None, why)."""
    try:
        done = subprocess.run(args, capture_output=True, timeout=timeout, creationflags=NO_WINDOW, shell=False)
        return done.returncode, done.stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError) as exc:
        return None, f"{type(exc).__name__}: {exc}"


def pids(image):
    """Running process ids with this image name (tasklist)."""
    code, out = run(["tasklist", "/FO", "CSV", "/NH", "/FI", f"IMAGENAME eq {image}"])
    found = set()
    if code != 0:
        return found
    for row in csv.reader(out.splitlines()):
        if len(row) > 1 and row[0].lower() == image.lower() and row[1].isdigit():
            found.add(int(row[1]))
    return found


def kill_tree(pid):
    run(["taskkill", "/T", "/F", "/PID", str(pid)])


def kill_new(image, before):
    """Kill the processes with this image that were not running before."""
    new = pids(image) - set(before)
    for pid in new:
        kill_tree(pid)
    return new


def kill_started():
    """Kill the trees of the processes this script started that still run (a
    Popen holds its process handle, so a pid seen running here is still ours)."""
    while STARTED:
        proc = STARTED.pop()
        if proc.poll() is None:
            kill_tree(proc.pid)


class Win:
    """The few user32 calls this test needs: window titles, WM_CLOSE, clipboard."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes

        self.ct, self.wt = ctypes, wintypes
        u = self.user32 = ctypes.windll.user32
        k = self.kernel32 = ctypes.windll.kernel32
        self.enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        u.EnumWindows.argtypes = [self.enum_proc, wintypes.LPARAM]
        u.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u.IsWindowVisible.argtypes = [wintypes.HWND]
        u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        u.GetForegroundWindow.restype = wintypes.HWND
        u.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u.OpenClipboard.argtypes = [wintypes.HWND]
        u.GetClipboardData.restype = ctypes.c_void_p
        u.GetClipboardData.argtypes = [wintypes.UINT]
        k.GlobalLock.restype = ctypes.c_void_p
        k.GlobalLock.argtypes = [ctypes.c_void_p]
        k.GlobalUnlock.argtypes = [ctypes.c_void_p]

    def title(self, hwnd):
        n = self.user32.GetWindowTextLengthW(hwnd)
        buf = self.ct.create_unicode_buffer(n + 1)
        self.user32.GetWindowTextW(hwnd, buf, n + 1)
        return buf.value

    def windows(self):
        """(hwnd, title) of every visible top-level window with a title."""
        found = []

        def each(hwnd, _):
            if self.user32.IsWindowVisible(hwnd):
                t = self.title(hwnd)
                if t:
                    found.append((hwnd, t))
            return True

        self.user32.EnumWindows(self.enum_proc(each), 0)
        return found

    def find(self, test):
        return [(h, t) for h, t in self.windows() if test(t)]

    def close(self, test):
        """WM_CLOSE to every visible window whose title passes test: how many."""
        hits = self.find(test)
        for hwnd, _ in hits:
            self.user32.PostMessageW(hwnd, 0x0010, 0, 0)
        return len(hits)

    def class_name(self, hwnd):
        buf = self.ct.create_unicode_buffer(256)
        self.user32.GetClassNameW(hwnd, buf, 256)
        return buf.value

    def foreground_hwnd(self):
        return self.user32.GetForegroundWindow()

    def describe_front(self):
        """The window in front as the client's window list would judge it:
        title, class, rectangle, visible, minimized, cloaked, and whether
        EnumWindows lists it. Evidence for a window the client does not read."""
        ct, wt = self.ct, self.wt
        h = self.user32.GetForegroundWindow()
        if not h:
            return "no window in front"
        rect = wt.RECT()
        self.user32.GetWindowRect(wt.HWND(h), ct.byref(rect))
        cloaked = wt.DWORD(0)
        try:
            ct.windll.dwmapi.DwmGetWindowAttribute(wt.HWND(h), 14, ct.byref(cloaked), 4)
        except OSError:
            pass
        listed = []

        def each(hwnd, _):
            if hwnd == h:
                listed.append(1)
            return True

        self.user32.EnumWindows(self.enum_proc(each), 0)
        pid = wt.DWORD(0)
        self.user32.GetWindowThreadProcessId(wt.HWND(h), ct.byref(pid))
        return (
            f"title={self.title(h)!r} class={self.class_name(h)!r} pid={pid.value} "
            f"rect=({rect.left},{rect.top},{rect.right},{rect.bottom}) "
            f"visible={bool(self.user32.IsWindowVisible(h))} minimized={bool(self.user32.IsIconic(wt.HWND(h)))} "
            f"cloaked={cloaked.value} in_EnumWindows={bool(listed)}"
        )

    def foreground(self):
        h = self.user32.GetForegroundWindow()
        return self.title(h) if h else ""

    def clipboard(self):
        """The clipboard's text, or None."""
        for _ in range(10):
            if self.user32.OpenClipboard(None):
                break
            time.sleep(0.1)
        else:
            return None
        try:
            handle = self.user32.GetClipboardData(13)  # CF_UNICODETEXT
            if not handle:
                return None
            ptr = self.kernel32.GlobalLock(handle)
            if not ptr:
                return None
            try:
                return self.ct.wstring_at(ptr)
            finally:
                self.kernel32.GlobalUnlock(handle)
        finally:
            self.user32.CloseClipboard()


WIN = None


def win():
    global WIN
    if WIN is None:
        WIN = Win()
    return WIN


def window_gone(test, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if not win().find(test):
            return True
        time.sleep(0.3)
    return not win().find(test)


# ------------------------------------------------------------ the apps
PAGE_TITLE = "JM Live Test Page"
PAGE_ITEMS = 40
PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>%(title)s</title>
<style>body{font:16px sans-serif;margin:24px} li{height:44px} input{font-size:16px}</style></head>
<body>
<h1>Jump Master test page</h1>
<p id="status">Status: waiting</p>
<p><label for="name">Your name</label> <input id="name" type="text"></p>
<p><input id="agree" type="checkbox" aria-label="I agree"> <span id="agreetext">I agree</span></p>
<p><button id="go" type="button">Press me</button> <a href="#bottom">Jump to the end</a></p>
<ul id="rows">%(items)s</ul>
<p id="bottom">End of page</p>
<script>
var go = document.getElementById("go"), st = document.getElementById("status");
// One listener on the list, not one per row, so the rows read as before.
document.getElementById("rows").addEventListener("click", function (e) {
  var li = e.target.closest("li");
  if (li) { st.textContent = "Status: " + li.textContent; document.title = "JM Row " + li.textContent; }
});
var agree = document.getElementById("agree"), agreetext = document.getElementById("agreetext");
go.addEventListener("click", function () {
  go.textContent = "Pressed"; st.textContent = "Status: clicked"; document.title = "JM Clicked";
});
agree.addEventListener("change", function () {
  var t = agree.checked ? "I agree (ticked)" : "I agree";
  agree.setAttribute("aria-label", t); agreetext.textContent = t; st.textContent = "Status: " + t;
});
</script>
</body></html>
"""
LAST_ITEM = f"List entry {PAGE_ITEMS} (last)"


def page_html():
    items = "".join(
        f"<li>{LAST_ITEM if i == PAGE_ITEMS else f'List entry {i}'}</li>" for i in range(1, PAGE_ITEMS + 1)
    )
    return PAGE % {"title": PAGE_TITLE, "items": items}


ROW_PX = 44  # li height on the page, in CSS pixels
ROW = re.compile(r"\bList entry (\d+)\b")


def rows_listed(text):
    """The page's list rows named in a screen list, in order."""
    return sorted({int(n) for _, _, nm in ldt.entries(text or "") for n in ROW.findall(nm)})


def app_path(exe):
    """An app's path from the registry's App Paths (HKLM, then HKCU), or None."""
    try:
        import winreg
    except ImportError:
        return None
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(hive, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}") as key:
                value = winreg.QueryValue(key, None)
        except OSError:
            continue
        path = Path(value.strip().strip('"'))
        if path.exists():
            return path
    return None


def find_exe(exe, *folders):
    """`exe` under Program Files (x86), Program Files or LocalAppData in one of
    `folders`, else from App Paths, or None."""
    for var in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        base = os.environ.get(var)
        for folder in folders:
            if base and (Path(base) / folder / exe).exists():
                return Path(base) / folder / exe
    return app_path(exe)


FIREFOX_PREFS = """user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("browser.startup.homepage_override.mstone", "ignore");
user_pref("startup.homepage_welcome_url", "");
user_pref("startup.homepage_welcome_url.additional", "");
user_pref("browser.aboutwelcome.enabled", false);
user_pref("trailhead.firstrun.didSeeAboutWelcome", true);
user_pref("datareporting.policy.dataSubmissionPolicyBypassNotification", true);
user_pref("toolkit.telemetry.reportingpolicy.firstRun", false);
user_pref("browser.startup.page", 0);
user_pref("app.update.auto", false);
user_pref("browser.tabs.warnOnClose", false);
user_pref("browser.sessionstore.resume_from_crash", false);
"""


class Browser:
    """How to start one browser on the test page, with a profile of its own."""

    def __init__(self, name, image, folders, chromium=True, force_retry=True):
        self.name, self.image, self.folders = name, image, folders
        self.chromium, self.force_retry = chromium, force_retry

    def attempts(self):
        """(step suffix, forced accessibility, seconds to wait for the page), in order.
        Chromium is started again with forced accessibility when the page is in no
        list. Firefox on the test machine sometimes opens "New Tab" on a new profile
        and never goes to the address it was started with (twice in the oov pass,
        once in the plain one; a page that does load shows within 21 s), so it is
        started once more, on another new profile."""
        if self.force_retry:
            return [("", False, 30), ("_forced", True, 20)]
        return [("", False, 25), ("_again", False, 30)]

    def exe(self):
        return find_exe(self.image, *self.folders)

    def args(self, exe, url, profile, force=False):
        if not self.chromium:  # Firefox
            profile.mkdir(parents=True, exist_ok=True)
            (profile / "user.js").write_text(FIREFOX_PREFS, encoding="utf-8")
            return [str(exe), "-profile", str(profile), "-no-remote", "-new-window", url]
        args = [
            str(exe),
            "--new-window",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-sync",
            "--disable-background-networking",
            "--user-data-dir=" + str(profile),
        ]
        if self.image == "msedge.exe":
            args.append("--disable-features=msImplicitSignin,msEdgeWelcomePage,EdgeCollections,msUndersideButton")
        if force:
            args.append("--force-renderer-accessibility")
        return args + [url]


BROWSERS = {
    "chrome": Browser("chrome", "chrome.exe", [Path("Google") / "Chrome" / "Application"]),
    "firefox": Browser("firefox", "firefox.exe", [Path("Mozilla Firefox")], chromium=False, force_retry=False),
    "edge": Browser("edge", "msedge.exe", [Path("Microsoft") / "Edge" / "Application"]),
}


def open_page(case, temp, browser, exe, before):
    """Start the browser on the test page (a second time when the page is in
    no list, see Browser.attempts): the first list that names the page's
    button, or None."""
    page = temp / f"jm {browser.name} page.html"  # a space in the path, as real paths have
    page.write_text(page_html(), encoding="utf-8")
    url = page.as_uri()
    listed = lambda t: has(t, "button", "Press me")  # noqa: E731
    for suffix, force, wait in browser.attempts():
        t0 = time.monotonic()
        after = case.worker.count()
        profile = temp / f"{browser.name}-profile{suffix.replace('_', '-')}{case.profile_suffix}"
        proc = subprocess.Popen(browser.args(exe, url, profile, force), stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, shell=False)
        track(proc)
        case.step("launch" + suffix, True, detail=f"{exe} {url}")
        found = case.worker.wait_list(listed, after=after, timeout=case.left(wait))
        step = "page_in_list" + suffix
        if found is not None:
            _, t, text = found
            case.save(text)
            case.step(step, True, int((t - t0) * 1000), describe_list(text, 4) + f" chars={len(text)}")
            return text
        newest = case.worker.newest_list(after)
        case.save(newest, "(the page's button was in no list; this is the newest list)")
        front = win().foreground()
        case.step(step, False, detail=f"foreground={front!r}; newest list: " + describe_list(newest, 10))
        kill_new(browser.image, before)
        if case.left() < 15:
            return None
    return None


def case_browser(case, temp, browser):
    exe = browser.exe()
    if exe is None:
        case.step("present", False, detail=f"absent: {browser.image} not under Program Files, LocalAppData or App Paths")
        return
    before = pids(browser.image)
    try:
        if open_page(case, temp, browser, exe, before) is None:
            return
        click = case.act("click_button", ["click {button:Press me}"])
        if click["ok"]:
            # Firefox on the test machine can stop answering UI Automation for more
            # than ten seconds after this click (the client logs "uia: not
            # responding" and lists only the taskbar), then carries on.
            case.seen("click_seen", lambda t: has(t, "button", "Pressed") or "Status: clicked" in t, click, timeout=30)
        # The next step needs a list that holds the page again, not the taskbar's.
        case.worker.wait_list(lambda t: has(t, "field", "Your name"), after=click.get("index") or case.start, timeout=case.left(20))
        typed = case.act("type_field", ["click {field:Your name}", 'type "Jump test 42"'])
        if typed["ok"]:
            case.seen("type_seen", lambda t: "Jump test 42" in t, typed)
        tick = case.act("checkbox", ["click {checkbox:I agree}"])
        if tick["ok"]:
            case.seen("checkbox_seen", lambda t: "I agree (ticked)" in t, tick)
        scroll_steps(case)
    finally:
        new = kill_new(browser.image, before)
        case.step("closed", True, detail=f"killed {len(new)} new {browser.image} processes")


SCROLLS = (("scroll_down_words", None), ("scroll_1_notch", 120), ("scroll_600px", 600))
SCROLL_AT = re.compile(r"\bscroll (-?\d+) (-?\d+) (-?\d+) (-?\d+)")
DONE = re.compile(r'"done": \[(.*?)\]')


def scroll_target(text):
    """Where a pixel scroll goes, from this (the newest) list: the page row in
    the middle of those listed, as the first and last listed rows can be cut
    by the edge of the page (their centre can then be off the page, on the
    browser's toolbar); with fewer than three rows the page's document.
    (number, description) or (None, why)."""
    items = ldt.entries(text or "")
    rows = {}
    for n, role, nm in items:
        for r in ROW.findall(nm):
            rows.setdefault(int(r), (n, role, nm))
    order = sorted(rows)
    if len(order) >= 3:
        r = order[len(order) // 2]
        n, role, nm = rows[r]
        return n, f"#{n} {role} {nm!r}: row {r}, the middle of rows {order[0]}-{order[-1]} listed"
    doc = next(((n, nm) for n, role, nm in items if role == "document"), None)
    if doc is not None:
        return doc[0], f"#{doc[0]} document {doc[1]!r}: the page ({len(order)} rows listed)"
    if order:
        n, role, nm = rows[order[0]]
        return n, f"#{n} {role} {nm!r}: the only rows listed are {order}"
    return None, "no page row or document in the newest list"


def scroll_point(result):
    """(x, y) the client scrolled at, read from an act result's `done` line."""
    m = SCROLL_AT.search(result or "")
    return (int(m.group(1)), int(m.group(2))) if m else None


def act_done(r):
    """The act result in short: its `done` lines, else its reason or text."""
    text = r.get("result") or ""
    m = DONE.search(text)
    if m:
        return m.group(1).replace('\\"', '"')[:150]
    return (r.get("reason") or text or "no result")[:150]


def scroll_steps(case):
    """Scroll as a model would and report which page row is at the top after
    each scroll. Each pixel scroll's target is picked from the newest list
    (scroll_target) as `scroll #N 0 DY`: DY in screenshot pixels, > 0 down;
    the Windows client turns 40 px into one wheel line (WHEEL_DELTA 120 = 3
    lines = 120 px). `scroll down` runs as page down."""
    last = lambda t: LAST_ITEM.casefold() in t.casefold()  # noqa: E731
    newest = case.worker.newest_list(case.start) or ""
    rows = rows_listed(newest)
    case.step("rows_before_scroll", bool(rows) and not last(newest),
              detail=f"rows {rows[0]}-{rows[-1]} listed ({len(rows)})" if rows else "no page rows listed")
    if not rows:
        return
    visible = len(rows)
    for step, dy in SCROLLS:
        text = case.worker.newest_list(case.start) or ""
        top = rows_listed(text)
        if not top or last(text):
            break
        what = None
        if dy is None:
            line = "scroll down"
        else:
            n, what = scroll_target(text)
            if n is None:
                case.step("scroll_target", False, detail=f"{step}: {what}")
                continue
            line = f"scroll #{n} 0 {dy}"
        r = case.act(step, [line])
        if what is not None:
            pt = scroll_point(r.get("result"))
            at = f"at x={pt[0]} y={pt[1]}" if pt else "at a point the act result does not give"
            case.step("scroll_target", bool(r["ok"]), detail=f"{step}: {what}; {at}", limit=300)
        head = f"line={line!r}; act={act_done(r)}"
        if not r["ok"]:
            case.step(step + "_moved", False, detail=f"{head}; top row was {top[0]}", limit=400)
            continue
        moved = case.worker.wait_list(lambda t, first=top[0]: rows_listed(t)[:1] not in ([], [first]),
                                      after=r["index"], timeout=case.left(4))
        if moved is not None:
            now = rows_listed(moved[2])
            ms = int((moved[1] - r["result_t"]) * 1000) if r.get("result_t") else None
        else:
            now = rows_listed(case.worker.newest_list(r["index"])) or top
            ms = None
        px = (now[0] - top[0]) * ROW_PX
        ratio = f"{px / dy:.2f}" if dy else "n/a (no pixel amount)"
        per = f"; one screen (~{visible * ROW_PX} px) needs DY about {int(visible * ROW_PX * dy / px)}" \
            if dy and px > 0 else ""
        stayed = "" if moved is not None else " (no new list with another top row in 4 s)"
        case.step(step + "_moved", now[0] > top[0], ms,
                  f"{head}; top row {top[0]} -> {now[0]}{stayed} ({now[0] - top[0]} rows, ~{px} px); "
                  f"page px per scroll px {ratio}{per}", limit=400)
    if not last(case.worker.newest_list(case.start) or ""):
        end = case.act("press_end", ["press end"])
        if end["ok"]:
            case.seen("end_key_last_item", last, end, timeout=6)


def notepad_front(text):
    t = text or ""
    return has(t, "field/document", "Text Editor|Text editor") or (
        has(t, "menuitem", "File") and has(t, "menuitem", "Edit") and has(t, "menuitem", "Format|View")
    )


def case_notepad(case, temp):
    before = pids("notepad.exe")
    words = "Jump Master live test 7"
    try:
        opened = case.act("open", ['open "Notepad"'])
        front = case.seen("in_front", notepad_front, opened, timeout=25)
        if front is None and not opened["ok"]:
            proc = subprocess.Popen(["notepad.exe"], shell=False)
            track(proc)
            after = case.worker.count()
            got = case.worker.wait_list(notepad_front, after=after, timeout=case.left(15))
            front = got[2] if got else None
            case.step("in_front_fallback", got is not None, detail="started notepad.exe directly; " +
                      describe_list(front or case.worker.newest_list(after), 6))
        if front is None:
            return
        case.save(front)
        area = [(n, r, nm) for n, r, nm in ldt.entries(front) if r in ("document", "field")]
        case.step("text_area_listed", bool(area), detail=f"#{area[0][0]} {area[0][1]} {area[0][2]!r}" if area
                  else "no document or field line: " + describe_list(front, 8))
        name = (area[0][2] or "*") if area else "*"
        typed = case.act("type", ["click {document/field:%s}" % name, f"type {q(words)}"])
        if typed["ok"]:
            case.seen("text_in_list", lambda t: words in t, typed, timeout=6)
            copy = case.act("copy", ["press ctrl+a", "press ctrl+c"])
            if copy["ok"]:
                time.sleep(0.5)
                clip = win().clipboard()
                case.step("text_on_clipboard", clip is not None and words in clip, detail=f"clipboard={clip!r}"[:120])
        if notepad_front(case.worker.newest_list(case.start)):
            close = case.act("close", ["press alt+f4"])
            dont = "Don't save|Don't Save"
            prompt = case.seen("save_prompt", lambda t: has(t, "button", dont), close, timeout=8)
            if prompt is not None:
                done = case.act("dont_save", ["click {button:%s}" % dont])
                gone = done["ok"] and not wait_for(lambda: not (pids("notepad.exe") - before), 6)
                case.step("closed_without_saving", gone, detail="Notepad ended" if gone else "Notepad still ran")
    finally:
        new = kill_new("notepad.exe", before)
        if new:
            case.step("cleanup", True, detail=f"killed {len(new)} Notepad processes left open")


def wait_for(test, timeout):
    """False once test() passes within timeout, else True (it timed out)."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if test():
            return False
        time.sleep(0.3)
    return not test()


EXPLORER_FILES = ("alpha-report.txt", "beta-notes.txt", "gamma-data.csv")
EXPLORER_FILES_AGAIN = ("delta-plan.txt", "omega-list.csv")


def make_folder(temp, prefix, files):
    folder = temp / f"{prefix}-{uuid.uuid4().hex[:6]}"
    folder.mkdir()
    for name in files:
        (folder / name).write_text(f"{name}\n", encoding="utf-8")
    return folder


def names_in(text, stems):
    return [s for s in stems if s.casefold() in (text or "").casefold()]


class ExplorerPoll:
    """Polls, every 50 ms for 25 s from its start, for the Explorer window
    (class CabinetWClass, the folder's name in its title) and for it being
    the foreground window: Explorer's own start, apart from our list."""

    def __init__(self, title):
        self.title = title.casefold()
        self.exists_t = self.front_t = None
        self.front_title = ""
        self.stop = threading.Event()
        win()  # made here, on this thread
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        end = time.monotonic() + 25
        w = win()
        while time.monotonic() < end and not self.stop.is_set() and self.front_t is None:
            try:
                mine = {h for h, t in w.windows() if self.title in t.casefold() and w.class_name(h) == "CabinetWClass"}
                if mine and self.exists_t is None:
                    self.exists_t = time.monotonic()
                front = w.foreground_hwnd()
                if front in mine:
                    self.front_t = time.monotonic()
                elif front:
                    self.front_title = f"{w.title(front)!r} ({w.class_name(front)})"
            except Exception:  # noqa: BLE001 - polling only
                pass
            time.sleep(0.05)

    def report(self, case, act, text):
        """ms from the open act's line to: window exists, window in front, files listed."""
        self.stop.set()
        t0 = act.get("act_t")

        def ms(t):
            return int((t - t0) * 1000) if t and t0 else None

        case.step("window_exists", self.exists_t is not None, ms(self.exists_t),
                  "CabinetWClass window with the folder name" if self.exists_t else "no such window in 25 s")
        case.step("window_in_front", self.front_t is not None, ms(self.front_t),
                  "it became the foreground window" if self.front_t else
                  f"never the foreground window: our open did not bring it to the front; foreground was {self.front_title}")
        if text is not None and t0:
            found = case.worker.wait_list(lambda t: t == text, after=act["index"], timeout=0.1)
            case.step("files_listed_after_act", True, ms(found[1]) if found else None, "ms from the act line")


def explorer_first(case, temp):
    folder = make_folder(temp, "jm-explorer", EXPLORER_FILES)
    stems = [Path(n).stem for n in EXPLORER_FILES]
    in_title = lambda t: folder.name.casefold() in t.casefold()  # noqa: E731

    def names_found(text):
        return names_in(text, stems)

    def all_found(t):
        return len(names_found(t)) == len(stems)

    try:
        poll = ExplorerPoll(folder.name)
        tl = case.timeline((folder.name, *EXPLORER_FILES, *stems))
        opened = case.act("open", [f"open {q(folder)}"])
        text = case.seen("files_listed", all_found, opened, timeout=20,
                         show=lambda t: "found " + ", ".join(names_found(t)) + "; " + describe_list(t, 3))
        poll.report(case, opened, text)
        case.list_timeline(tl, opened, all_found)
        if text is None and not opened["ok"]:
            after = case.worker.count()
            run(["explorer.exe", str(folder)])  # returns at once (exit code 1 is normal)
            got = case.worker.wait_list(lambda t: names_found(t), after=after, timeout=case.left(15))
            text = got[2] if got else None
            case.step("files_listed_fallback", got is not None,
                      detail="explorer.exe started directly; found " + ", ".join(names_found(text)))
        if text is None:
            some = case.worker.newest_list(case.start)
            case.step("names_found", False, detail="found " + (", ".join(names_found(some)) or "none"))
            return
        case.save(text)
        target = "|".join([EXPLORER_FILES[0], stems[0]])
        click = case.act("click_file", ["click {row/cell/text/*:%s}" % target])
        if click["ok"]:
            case.seen("selection_seen", lambda t: "selected" in t.casefold(), click, timeout=6)
    finally:
        closed = win().close(in_title)
        gone = window_gone(in_title, 5)
        case.step("closed", gone, detail=f"WM_CLOSE to {closed} window(s); gone={gone}")


def case_explorer(case, temp):
    explorer_first(case, temp)
    explorer_again(case, temp)


def explorer_again(case, temp):
    """A second folder, after the first window closed: warm against cold."""
    folder = make_folder(temp, "jm-explorer-again", EXPLORER_FILES_AGAIN)
    stems = [Path(n).stem for n in EXPLORER_FILES_AGAIN]
    in_title = lambda t: folder.name.casefold() in t.casefold()  # noqa: E731
    try:
        case.again(f"open {q(folder)}", "files_listed_again", lambda t: len(names_in(t, stems)) == len(stems),
                   (folder.name, *EXPLORER_FILES_AGAIN, *stems),
                   show=lambda t: "found " + ", ".join(names_in(t, stems)) + "; " + describe_list(t, 3))
    finally:
        closed = win().close(in_title)
        gone = window_gone(in_title, 5)
        case.step("closed_again", gone, detail=f"WM_CLOSE to {closed} window(s); gone={gone}")


SETTINGS_NAV = ("Home", "System", "Bluetooth & devices", "Network & internet", "Personalization", "Apps",
                "Accounts", "Time & language", "Gaming", "Accessibility", "Privacy & security", "Windows Update",
                "Update & Security", "Devices", "Phone", "Ease of Access", "Search")


# Names that only the Settings window lists (its title and its pages).
SETTINGS_MARKS = ("Settings", "Bluetooth & devices", "Network & internet", "Personalization", "Time & language",
                  "Privacy & security", "Windows Update", "Update & Security", "Ease of Access")


def settings_listed(text):
    names = {norm(nm) for _, _, nm in ldt.entries(text or "")}
    return [n for n in SETTINGS_NAV if norm(n) in names]


def case_settings(case, temp):
    before = pids("SystemSettings.exe")
    nav = lambda t: len(settings_listed(t)) >= 3  # noqa: E731
    try:
        tl = case.timeline(SETTINGS_MARKS)
        opened = case.act("open", ['open "Settings"'])
        text = case.seen("nav_listed", nav, opened, timeout=20,
                         show=lambda t: "found " + ", ".join(settings_listed(t)))
        case.list_timeline(tl, opened, nav)
        if text is None:
            after = case.worker.count()
            try:
                os.startfile("ms-settings:")  # noqa: S606 - a fixed URI, no shell text
                started = "ms-settings: started"
            except OSError as exc:
                started = f"ms-settings: failed ({exc})"
            got = case.worker.wait_list(lambda t: len(settings_listed(t)) >= 3, after=after, timeout=case.left(15))
            text = got[2] if got else None
            running = bool(pids("SystemSettings.exe"))
            if got is None and not running:
                case.step("present", False, detail=f"absent: no SystemSettings.exe after open and {started}")
                return
            case.step("nav_listed_fallback", got is not None, detail=f"{started}; SystemSettings running={running}; "
                      + ("found " + ", ".join(settings_listed(text)) if text else
                         describe_list(case.worker.newest_list(after), 8)))
        if text is not None:
            case.save(text)
    finally:
        new = kill_new("SystemSettings.exe", before)
        case.step("closed", True, detail=f"killed {len(new)} SystemSettings processes")
    time.sleep(1.0)  # the killed window leaves the screen
    try:
        case.again('open "Settings"', "nav_listed_again", nav, SETTINGS_MARKS,
                   show=lambda t: "found " + ", ".join(settings_listed(t)))
    finally:
        new = kill_new("SystemSettings.exe", before)
        case.step("closed_again", True, detail=f"killed {len(new)} SystemSettings processes")


def run_dialog(text):
    return has(text, "button", "OK") and has(text, "button", "Cancel") and has(text, "button", "Browse...|Browse")


def case_run(case, temp):
    typed_path = "C:\\Windows\\Temp"
    is_run = lambda t: t == "Run"  # noqa: E731
    try:
        opened = case.act("open", ["press win+r"])
        text = case.seen("dialog_listed", run_dialog, opened, timeout=10,
                         show=lambda t: describe_list(t, 8))
        if text is None:
            return
        case.save(text)
        typed = case.act("type", [f"type {q(typed_path)}"])
        if typed["ok"]:
            case.seen("typed_seen", lambda t: typed_path in t.replace("\\\\", "\\"), typed, timeout=6)
        esc = case.act("escape", ["press escape"])
        if esc["ok"]:
            case.seen("dialog_closed", lambda t: not run_dialog(t), esc, timeout=6)
    finally:
        if win().close(is_run):
            case.step("cleanup", True, detail="closed a Run window left open")


def case_start(case, temp):
    """Start: press win, a list, type notepad, a list naming Notepad, Enter, a Notepad window."""
    before = pids("notepad.exe")
    opened_notepad = False
    try:
        opened = case.act("open", ["press win"])
        text = case.seen("list_not_empty", lambda t: bool(ldt.entries(t)), opened, timeout=10,
                         show=lambda t: describe_list(t, 15))
        if text is None:
            return
        case.save(text)
        print("LIST start (first 15 lines):\n" + "\n".join(text.splitlines()[:16]), flush=True)
        # The list has held only the taskbar's search box: what is in front?
        case.step("front_after_win", True, detail=win().describe_front(), limit=320)
        typed = case.act("type", ['type "notepad"'])
        if not typed["ok"]:
            return
        time.sleep(1.0)
        case.step("front_after_typing", True, detail=win().describe_front(), limit=320)

        def results(t):
            # Lines that name Notepad, other than a search field holding what was typed.
            return [x.strip() for x in t.splitlines() if "notepad" in x.casefold() and '= "notepad"' not in x]

        found = case.seen("notepad_listed", results, typed, timeout=10, show=lambda t: "; ".join(results(t)[:6]))
        if found is None:
            return
        enter = case.act("press_return", ["press return"])
        if enter["ok"]:
            t0 = enter.get("result_t") or time.monotonic()
            late = wait_for(lambda: bool(pids("notepad.exe") - before), case.left(10))
            opened_notepad = not late
            case.step("notepad_opened", opened_notepad, int((time.monotonic() - t0) * 1000) if opened_notepad
                      else None, "a new notepad.exe runs" if opened_notepad else "no new notepad.exe in 10 s")
    finally:
        if not opened_notepad and case.left() > 3:
            case.act("escape", ["press escape"])
        new = kill_new("notepad.exe", before)
        if new:
            case.step("closed", True, detail=f"killed {len(new)} Notepad processes")


def case_extra(case, temp):
    """Paint if it is there, else Task Manager: a list arrives and one click works."""
    system = Path(os.environ.get("SystemRoot", "C:\\Windows")) / "System32"
    if (system / "mspaint.exe").exists():
        # Never "View": with another window in front it named the taskbar's
        # "Task View" button, and Task View then covered every app after it.
        app, image, target = "Paint", "mspaint.exe", "{button/tab/menuitem:Pencil|Brushes|Eraser|Home}"
    else:
        app, image, target = "Task Manager", "Taskmgr.exe", "{tab/menuitem/button/row/radio:Performance|More details}"
    case.step("which", True, detail=app)
    before = pids(image)
    ready = lambda t: fill([target], t) is not None  # noqa: E731
    marks = ("Untitled - Paint", "Paint") if image == "mspaint.exe" else ("Task Manager",)

    def first():
        tl = case.timeline(marks)
        opened = case.act("open", [f"open {q(app)}"])
        text = case.seen("listed", ready, opened, timeout=20, show=lambda t: describe_list(t, 6))
        case.list_timeline(tl, opened, ready)
        if text is None:
            return
        case.save(text)
        click = case.act("click", [f"click {target}"])
        if click["ok"]:
            case.seen("click_seen", lambda t: t != text, click, timeout=6, show=lambda t: describe_list(t, 4))

    try:
        first()
    finally:
        new = kill_new(image, before)
        case.step("closed", bool(new), detail=f"killed {len(new)} {image} processes")
    time.sleep(1.0)  # the killed window leaves the screen
    try:
        case.again(f"open {q(app)}", "listed_again", ready, marks, show=lambda t: describe_list(t, 6))
    finally:
        new = kill_new(image, before)
        case.step("closed_again", bool(new), detail=f"killed {len(new)} {image} processes")


CASES = [
    ("chrome", lambda case, temp: case_browser(case, temp, BROWSERS["chrome"])),
    ("start", case_start),
    ("notepad", case_notepad),
    ("explorer", case_explorer),
    ("firefox", lambda case, temp: case_browser(case, temp, BROWSERS["firefox"])),
    ("edge", lambda case, temp: case_browser(case, temp, BROWSERS["edge"])),
    ("run_dialog", case_run),
    ("settings", case_settings),
    ("extra_app", case_extra),
]


# ------------------------------------------------------------ out of view
# A second pass with FREEFALL_LIST_OUT_OF_VIEW=1 for its worker only: lists
# also hold what the app has scrolled out of view, and `click #N` on one
# scrolls it into view first. Browsers and Explorer only, on a worker of its
# own, after the pass above (whose lists must hold no such line).
OUT_OF_VIEW_ENV = "FREEFALL_LIST_OUT_OF_VIEW"
OUT_OF_VIEW_S = 240.0
# The same pass also turns on the mark for what is inside a web page
# (resolve.LIST_PAGE_MARK), to see on real browsers which lines get it.
PAGE_MARK_ENV = "FREEFALL_LIST_PAGE_MARK"
OUT_OF_VIEW_MARK = re.compile(r"\((above|below|left|right), out of view\)\s*$")
EXPLORER_MANY = 150  # files: far more than one Explorer window shows
# Steps whose ms the two passes share, to compare list times.
COMPARED = ("page_in_list", "click_seen", "files_listed")


def out_of_view_lines(text):
    """(number, role, name, side) for each list line marked out of view."""
    out = []
    for line in (text or "").splitlines():
        m = OUT_OF_VIEW_MARK.search(line)
        e = ldt.entries(line)
        if m and e:
            out.append((*e[0], m.group(1)))
    return out


def in_view(text, name):
    """Whether `name` is listed on screen (a line not marked out of view)."""
    listed = sum(1 for _, _, nm in ldt.entries(text) if nm == name)
    return listed > sum(1 for _, _, nm, _ in out_of_view_lines(text) if nm == name)


def far_below(text, keep=lambda name: True):
    """The entry out of view furthest below, of those listed: (number, name) or None."""
    below = [(n, nm) for n, role, nm, side in out_of_view_lines(text) if side == "below" and keep(nm)]
    return below[-1] if below else None


def report_out_of_view(case, text, what):
    """How many entries out of view the list holds; none is reported, not failed."""
    hidden = out_of_view_lines(text)
    sides = {}
    for *_, side in hidden:
        sides[side] = sides.get(side, 0) + 1
    if hidden:
        detail = f"{len(hidden)} out of view (" + ", ".join(f"{k}:{v}" for k, v in sorted(sides.items())) + ")"
    else:
        detail = f"none: {what} exposes nothing out of view here; " + describe_list(text, 4)
    case.step("in_page_marked", True, *page_marked(text))
    case.step("out_of_view_listed", True, len(hidden), detail)
    return hidden


def page_marked(text):
    """(count, detail) of the list lines marked (in page): how many, the
    first few, and whether the browser's own controls stayed unmarked."""
    lines = [line for line in (text or "").splitlines() if line.startswith("#")]
    marked = [line for line in lines if "(in page)" in line]
    chrome = [line for line in marked if re.search(r'"(Address and search bar|Back|Refresh|Reload|New Tab|Start)', line)]
    detail = f"{len(marked)} of {len(lines)} lines in page"
    if marked:
        detail += ": " + "; ".join(line[:60] for line in marked[:4])
    if chrome:
        detail += " | browser controls marked by mistake: " + "; ".join(line[:60] for line in chrome[:3])
    return len(marked), detail


def row_clicked(own):
    """A list that shows the test page reacted to a click on the row `own`."""
    return lambda t: f"JM Row {own}" in t or f"Status: {own}" in t


def far_click(case, text, keep, seen):
    """`click #N` on the entry furthest below the fold, then the first list
    that shows it clicked (`seen(name)`)."""
    far = far_below(text, keep)
    if far is None:
        case.step("far_click", True, detail="skipped: no entry below the fold to click")
        return
    n, name = far
    r = case.act("far_click", [f"click #{n}"], wait_s=15.0)
    if not r["ok"]:
        return
    # Firefox reports a change late (its plain click took 4.6 s to show): on
    # the runner the list with the clicked row arrived just after 8 s.
    case.seen("far_click_seen", seen(name), r, timeout=15, show=lambda t: f"{name!r} in view; " + describe_list(t, 3))


def lists_since(worker, index):
    """One line for each list the worker saw from line `index` on: how many
    lines it had, its tab and row lines in short, to read what a click did."""
    out = []
    lines = worker.out.lines() if getattr(worker, "out", None) else []
    for line in lines[index:]:
        if not ldt.kind(line, "test_list"):
            continue
        text = worker.list_text(line) or ""
        rows = [x for x in text.splitlines() if x.startswith("#")]
        named = [x[:40] for x in rows if " tab " in x or " row \"jm-file" in x]
        out.append(f"list: {len(rows)} lines; " + "; ".join(named[:3] + named[-2:]))
    return "\n".join(out) or "no list after the act"


def leave_task_view(report, name):
    """Esc when Task View (or the Start menu's search) is in front before an
    app's steps: one stray click on the taskbar must not hide every app
    after it. Reported when it was needed."""
    if sys.platform != "win32":
        return
    try:
        title = win().foreground() or ""
        if title.strip() not in ("Task View", "Task Switching", "Search"):
            return
        import ctypes

        for flags in (0, 2):  # VK_ESCAPE down, then up
            ctypes.windll.user32.keybd_event(0x1B, 0, flags, 0)
        time.sleep(0.8)
        report.add(name, "left_task_view", True, detail=f"{title!r} was in front; Esc sent; now {win().foreground()!r}")
    except Exception as exc:  # noqa: BLE001 - a courtesy before the case, never its failure
        report.add(name, "left_task_view", True, detail=f"{type(exc).__name__}: {exc}")


def front_window():
    """The foreground window's title and place now, or why it is unknown."""
    if sys.platform != "win32":
        return "foreground: not Windows"
    try:
        return f"foreground: {win().foreground()!r}"
    except Exception as exc:  # noqa: BLE001 - a note only
        return f"foreground: {type(exc).__name__}: {exc}"


def named_click(case, step, target, name):
    """`click @"target"` on a file far below the fold that File Explorer has
    not made (its list is virtualized, so nothing of it is out of view): the
    brain looks for it in the list by name and the client scrolls it into
    view. Reports whether it was found, how long the act took (the lookup,
    the scroll and the click), and whether the next lists show `name` in
    view and selected. Reported, never failed: a measurement only."""
    if case.left() < 15:
        case.step(step, True, detail="skipped: no time left for this app")
        return
    # The list the click is resolved against: three runs clicked 445,182
    # for "file 075" and no replay of the list saved after the click before
    # it does that.
    before = case.worker.newest_list(case.start) or ""
    r = case.worker.act([f'click @"{target}"'], wait_s=case.left(15.0), result_s=case.left(20))
    how = r.get("result") if r["ok"] else r.get("reason")
    case.step(step, True, r["ms"], f"found={'yes' if r['ok'] else 'no'}; act ms is the lookup, scroll and click; "
              + (how or "no result"))
    if not r["ok"]:
        return
    # File Explorer hides extensions by default: the row is "jm-file-140".
    names = {name, name.rsplit(".", 1)[0]}
    shown = lambda t: any(in_view(t, n) for n in names)  # noqa: E731
    selected = lambda t: shown(t) and "selected" in t.casefold()  # noqa: E731
    got = case.worker.wait_list(selected, after=r["index"], timeout=case.left(8))
    # Keep the list that followed, to read what the click did.
    after = (got[2] if got is not None else case.worker.newest_list(case.start)) or ""
    try:
        case.lists_dir.mkdir(parents=True, exist_ok=True)
        (case.lists_dir / f"{case.name}-{step}.txt").write_text(
            f"{target}\n{how}\n{lists_since(case.worker, r['index'])}\n{front_window()}\n{after}"
            f"\n--- the list before the click ---\n{before}", encoding="utf-8")
    except OSError:
        pass
    if got is not None:
        base = r.get("result_t")
        ms = int((got[1] - base) * 1000) if base else None
        case.step(step + "_seen", True, ms, f"{name!r} in view and selected; " + describe_list(got[2], 3))
        return
    newest = case.worker.newest_list(case.start) or ""
    case.step(step + "_seen", True, None, f"in_view={shown(newest)} selected={'selected' in newest.casefold()}; "
              + describe_list(newest, 3))


def case_browser_out_of_view(case, temp, browser):
    exe = browser.exe()
    if exe is None:
        case.step("present", False, detail=f"absent: {browser.image} not under Program Files, LocalAppData or App Paths")
        return
    before = pids(browser.image)
    case.profile_suffix = "-oov"
    try:
        text = open_page(case, temp, browser, exe, before)
        if text is None:
            return
        # The first list can come before the page's rows are read.
        got = case.worker.wait_list(lambda t: bool(out_of_view_lines(t)), after=case.start, timeout=case.left(5))
        text = got[2] if got else case.worker.newest_list(case.start) or text
        report_out_of_view(case, text, browser.name)
        click = case.act("click_button", ["click {button:Press me}"])
        if click["ok"]:
            case.seen("click_seen", lambda t: has(t, "button", "Pressed") or "Status: clicked" in t, click)
        else:
            # Firefox, two runs: the button was in the list and the click
            # said it was no longer on screen. What was in front, and what
            # did the newest list hold?
            newest = case.worker.newest_list(case.start) or ""
            case.step("click_failed_front", True, detail=win().describe_front(), limit=320)
            case.step("click_failed_list", True, limit=400,
                      detail=f"Press me listed={'Press me' in newest}; " + describe_list(newest, 6))
        text = case.worker.newest_list(case.start) or text
        far_click(case, text, lambda nm: bool(ROW.search(nm)),
                  # Firefox names a row with its bullet ("• List entry 40"); the page's
                  # title and status carry the row's own text.
                  lambda name: row_clicked(name.lstrip("•·*- ").strip()))
    finally:
        new = kill_new(browser.image, before)
        case.step("closed", True, detail=f"killed {len(new)} new {browser.image} processes")


def case_explorer_out_of_view(case, temp):
    files = [f"jm-file-{i:03d}.txt" for i in range(EXPLORER_MANY)]
    folder = make_folder(temp, "jm-explorer-many", files)
    in_title = lambda t: folder.name.casefold() in t.casefold()  # noqa: E731
    first = Path(files[0]).stem
    try:
        opened = case.act("open", [f"open {q(folder)}"])
        text = case.seen("files_listed", lambda t: first in t, opened, timeout=20, show=lambda t: describe_list(t, 3))
        if text is None:
            return
        got = case.worker.wait_list(lambda t: bool(out_of_view_lines(t)), after=opened["index"], timeout=case.left(5))
        text = got[2] if got else text
        case.save(text)
        report_out_of_view(case, text, "File Explorer")
        far_click(case, text, lambda nm: "jm-file-" in nm, lambda name: lambda t: in_view(t, name))
    finally:
        closed = win().close(in_title)
        gone = window_gone(in_title, 5)
        case.step("closed", gone, detail=f"WM_CLOSE to {closed} window(s); gone={gone}")


def shell_alive(case, step, before):
    """Whether File Explorer's processes are the ones from `before`: a new
    or missing explorer.exe after a lookup means the lookup took it down."""
    now = pids("explorer.exe")
    case.step(step, bool(before) and before <= now, detail=f"explorer.exe before={sorted(before)} now={sorted(now)}; "
              + front_window())
    return now


def case_explorer_lookup(case, temp):
    """A click by name on a file far below the fold, which File Explorer has
    not made (its list makes rows only when scrolled to): the whole name,
    then a part of one. Run on its own at the very end of the Windows checks
    (`--item-lookup`): on the test machine the second lookup left Explorer
    not answering and with no window in front, and a check that ran after
    it could not capture its window."""
    files = [f"jm-file-{i:03d}.txt" for i in range(EXPLORER_MANY)]
    folder = make_folder(temp, "jm-explorer-lookup", files)
    in_title = lambda t: folder.name.casefold() in t.casefold()  # noqa: E731
    first = Path(files[0]).stem
    try:
        opened = case.act("open", [f"open {q(folder)}"])
        text = case.seen("files_listed", lambda t: first in t, opened, timeout=20, show=lambda t: describe_list(t, 3))
        if text is None:
            return
        shell = shell_alive(case, "shell_before", pids("explorer.exe"))
        named_click(case, "named_click", files[140], files[140])
        shell_alive(case, "shell_after_named", shell)
        # Explorer keeps the first row in its tree after the scroll, placed
        # under the column headers: the client must not list it as a row.
        newest = case.worker.newest_list(case.start) or ""
        stale = f'row "{first}"' in newest
        case.step("stale_row_gone", True, None, f"row {first!r} listed after the scroll: {'yes' if stale else 'no'}")
        # Far above where the first one scrolled to, so it is not on screen.
        named_click(case, "partial_name_click", "file 075", files[75])
        time.sleep(3)
        shell_alive(case, "shell_after_partial", shell)
    finally:
        closed = win().close(in_title)
        gone = window_gone(in_title, 5)
        case.step("closed", gone, detail=f"WM_CLOSE to {closed} window(s); gone={gone}")


OUT_OF_VIEW_CASES = [
    ("edge_oov", lambda case, temp: case_browser_out_of_view(case, temp, BROWSERS["edge"])),
    ("chrome_oov", lambda case, temp: case_browser_out_of_view(case, temp, BROWSERS["chrome"])),
    ("firefox_oov", lambda case, temp: case_browser_out_of_view(case, temp, BROWSERS["firefox"])),
    ("explorer_oov", case_explorer_out_of_view),
]


def lists_of(workers):
    """Every list the workers saw."""
    out = []
    for w in workers:
        lines = w.out.lines() if getattr(w, "out", None) else []
        out.extend(w.list_text(line) for line in lines if ldt.kind(line, "test_list"))
    return out


def check_off_pass(report, texts):
    """The pass with the switch off lists nothing out of view: it must read as
    it did before the switch existed."""
    marked = [line for t in texts for line in (t or "").splitlines() if OUT_OF_VIEW_MARK.search(line)]
    report.add("all", "off_pass_unchanged", not marked, None,
               f"{len(texts)} lists, none with a line out of view" if not marked
               else f"{len(marked)} lines out of view with the switch off: " + " / ".join(marked[:3]))


def compare_passes(report):
    """List times with the switch on against off, per app: the steps both
    passes took (ms from the launch or act to the list that showed it)."""
    ms = {(app, step): m for app, step, ok, m, _ in report.rows if ok and m is not None}
    for app, _ in OUT_OF_VIEW_CASES:
        off_app = app.removesuffix("_oov")
        parts = [f"{step} on={ms[(app, step)]} off={ms.get((off_app, step), 'n/a')}"
                 for step in COMPARED if (app, step) in ms]
        if parts:
            report.add(app, "list_ms_vs_off", True, None, "; ".join(parts))


def client_log_lines(items):
    """The native client's output as the worker logged it when the client
    ended (`freefall_pc: client ...`), without the prefix."""
    return [line.split("freefall_pc: ", 1)[1] for _, line in items if "freefall_pc: client" in line]


def save_client_log(report, worker, lists_dir=LISTS_DIR, wait_s=2.0, name="client-log"):
    """The client prints its log only when it ends (clients/core runner.rs),
    and the worker reads it then (worker.py, proc.communicate): save it once
    the worker stopped, untimed, to client-log.txt."""
    if worker is None or not hasattr(worker, "err_items"):
        return
    time.sleep(wait_s)  # the worker's stderr is read to its end on a thread
    lines = client_log_lines(worker.err_items())
    hits = [x for x in lines if LOG_WORDS.search(x)]
    path = lists_dir / f"{name}.txt"
    try:
        lists_dir.mkdir(parents=True, exist_ok=True)
        path.write_text("The native client's log, printed when it ended (no times: the client does not stream it "
                        "while it runs):\n" + "\n".join(lines) + "\n", encoding="utf-8")
    except OSError as exc:
        report.add("all", name.replace("-", "_"), False, detail=str(exc))
        return
    report.add("all", name.replace("-", "_"), bool(lines),
               detail=f"{len(lines)} lines in {path}; {len(hits)} mention a timeout, not read, uia, budget or "
               f"stale: " + " / ".join(hits[:5]), limit=600)


def main(total_s=TOTAL_S, out_of_view_s=OUT_OF_VIEW_S, item_lookup=False):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="backslashreplace")
        except (AttributeError, ValueError):
            pass
    if sys.platform != "win32":
        print("Live apps test skipped: it drives real Windows apps (pc/tests/test_live_apps.py runs here)")
        return
    if not (ldt.RUNTIME / "python.exe").exists():
        print("Live apps test skipped: no packaged runtime at", ldt.RUNTIME)
        return
    report = Report(lambda text: print(text, flush=True))
    temp = Path(tempfile.mkdtemp(prefix="jm-live-apps-")).resolve()  # long names, as Explorer shows them
    started = time.monotonic()

    def overall_limit():
        report.add("all", "time_limit", False, int((time.monotonic() - started) * 1000),
                   f"stopped after {total_s + out_of_view_s:.0f} s; what ran is above")
        kill_started()
        report.finish()
        sys.stdout.flush()
        os._exit(0)

    timer = threading.Timer(total_s + out_of_view_s, overall_limit)
    timer.daemon = True
    timer.start()
    cases = [(name, lambda case, fn=fn: fn(case, temp)) for name, fn in CASES]
    workers = []

    def make_worker(env=None):
        workers.append(Worker(env=env))
        return workers[-1]

    if item_lookup:
        # Only the lookup by name, with the switch on, for the end of the run.
        try:
            env = dict(os.environ, **{OUT_OF_VIEW_ENV: "1"})
            only = [("explorer_lookup", lambda case: case_explorer_lookup(case, temp))]
            save_client_log(report, run_cases(only, report, lambda: make_worker(env), started + out_of_view_s),
                            name="client-log-lookup")
        finally:
            timer.cancel()
            kill_started()
            report.finish()
        return
    try:
        # First with the switch off (it is on by default): the lists as they
        # read before it existed, to compare against.
        off = dict(os.environ, **{OUT_OF_VIEW_ENV: "0"})
        worker = run_cases(cases, report, lambda: make_worker(off), started + total_s)
        save_client_log(report, worker)
        check_off_pass(report, lists_of(workers))
        # The same apps with the switch on, for this worker only.
        env = dict(os.environ, **{OUT_OF_VIEW_ENV: "1", PAGE_MARK_ENV: "1"})
        oov = [(name, lambda case, fn=fn: fn(case, temp)) for name, fn in OUT_OF_VIEW_CASES]
        save_client_log(report, run_cases(oov, report, lambda: make_worker(env), time.monotonic() + out_of_view_s),
                        name="client-log-oov")
        compare_passes(report)
    finally:
        timer.cancel()
        kill_started()
        report.add("all", "total", True, int((time.monotonic() - started) * 1000), f"lists in {LISTS_DIR}")
        report.finish()


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        worker_main(json.loads(sys.argv[2]) if len(sys.argv) > 2 else {})
    else:
        try:
            main(item_lookup="--item-lookup" in sys.argv[1:])
        except BaseException as exc:  # noqa: BLE001 - it reports, it never fails a build
            print("Live apps test FAILED to run:", type(exc).__name__, exc, flush=True)
        sys.exit(0)
