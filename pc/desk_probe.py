"""Desk probe: can several browser profiles work at once on one PC?

A "desk" is one agent's own browser: Microsoft Edge started with its own profile folder and
driven through the DevTools protocol, with no window. This probe measures what the parallel
desks feature depends on, on a real machine, before any of it is built:

  1. N desks start side by side, each streaming frames (the live thumbnail).
  2. Clicks and typing sent over the protocol reach the page as real input (takeover).
  3. A cookie and stored value set at one desk are invisible at the others (same site).
  4. How long a desk takes to start and how much memory it holds.
  5. Closing leaves no process behind.
  6. Optional: a desk with a window (parked off screen, then minimised) still streams frames
     and does not take the foreground from the person; and desks run beside an Edge the
     person already has open.

Run it:  python pc/desk_probe.py --agents 5 --out probe-out [--real-pages] [--headed]
         [--beside-user-browser]
Needs `websockets` and `psutil`. Stopping it with Ctrl+C ends every browser it started and
removes their profiles. Prints one JSON report and exits 1 if 1, 2, 3 or 5 failed.
"""
import argparse
import asyncio
import base64
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

import psutil
import websockets

PAGE = b"""<!doctype html><meta charset=utf-8><title>Desk probe</title>
<body style="font:20px sans-serif;margin:40px">
<h1 id=h>Desk probe</h1><p id=clock></p>
<input id=name style="font:inherit;width:300px"> <button id=go style="font:inherit">Go</button>
<script>
var clicked=0, trusted=null, keys=0;
var $=function(id){return document.getElementById(id);};
$('go').addEventListener('click', function(e){clicked++; trusted=e.isTrusted;});
$('name').addEventListener('keydown', function(e){keys++;});
setInterval(function(){$('clock').textContent=new Date().toISOString();}, 100);
</script>"""

REAL_PAGES = [
    "https://en.wikipedia.org/wiki/Spreadsheet",
    "https://developer.mozilla.org/en-US/docs/Web/HTML",
    "https://www.python.org/",
    "https://news.ycombinator.com/",
    "https://github.com/microsoft/playwright",
]


def find_browser():
    named = os.environ.get("DESK_BROWSER")
    if named:
        return named
    if sys.platform == "win32":
        for root in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
            if root:
                path = os.path.join(root, "Microsoft", "Edge", "Application", "msedge.exe")
                if os.path.exists(path):
                    return path
    for name in ("microsoft-edge", "chromium", "chromium-browser", "google-chrome"):
        path = shutil.which(name)
        if path:
            return path
    path = "/opt/pw-browsers/chromium/chrome-linux64/chrome"
    if os.path.exists(path):
        return path
    raise SystemExit("No Edge or Chromium found. Set DESK_BROWSER to its path.")


def serve_page():
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(PAGE)))
            self.end_headers()
            self.wfile.write(PAGE)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class Cdp:
    """One DevTools connection: commands by id, events by (session, method)."""

    def __init__(self, ws):
        self.ws, self.next_id, self.waiting, self.handlers = ws, 0, {}, {}
        self.reader = asyncio.ensure_future(self._read())

    async def _read(self):
        try:
            async for raw in self.ws:
                msg = json.loads(raw)
                if "id" in msg:
                    future = self.waiting.pop(msg["id"], None)
                    if future and not future.done():
                        if "error" in msg:
                            future.set_exception(RuntimeError(msg["error"].get("message", "error")))
                        else:
                            future.set_result(msg.get("result", {}))
                else:
                    for handler in self.handlers.get((msg.get("sessionId"), msg.get("method")), []):
                        handler(msg.get("params", {}))
        except Exception:
            pass
        for future in self.waiting.values():
            if not future.done():
                future.set_exception(RuntimeError("connection closed"))

    def on(self, session, method, handler):
        self.handlers.setdefault((session, method), []).append(handler)

    async def send(self, method, params=None, session=None, timeout=30):
        self.next_id += 1
        future = asyncio.get_event_loop().create_future()
        self.waiting[self.next_id] = future
        msg = {"id": self.next_id, "method": method, "params": params or {}}
        if session:
            msg["sessionId"] = session
        await self.ws.send(json.dumps(msg))
        return await asyncio.wait_for(future, timeout)


def tree_memory(pid):
    """Processes in the browser's tree, their working set, and the memory only they hold."""
    try:
        root = psutil.Process(pid)
        procs = [root] + root.children(recursive=True)
    except psutil.Error:
        return {"processes": 0, "rss_mb": 0, "unique_mb": None}
    rss, unique, read_unique = 0, 0, 0
    count = 0
    for p in procs:
        try:
            rss += p.memory_info().rss
            count += 1
        except psutil.Error:
            continue
        try:
            unique += p.memory_full_info().uss
            read_unique += 1
        except (psutil.Error, AttributeError):
            pass
    return {"processes": count, "rss_mb": round(rss / 2**20), "unique_mb": round(unique / 2**20), "unique_read_of": read_unique}


def still_running(pid):
    try:
        return psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
    except psutil.Error:
        return False


def foreground():
    if sys.platform != "win32":
        return None
    import ctypes
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    text = ctypes.create_unicode_buffer(200)
    user32.GetWindowTextW(hwnd, text, 200)
    pid = ctypes.c_ulong()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return {"hwnd": int(hwnd or 0), "title": text.value, "pid": pid.value}


# Every browser this probe started and every folder it made, so that an end by Ctrl+C or by an
# error leaves none behind: the report is not the only way out of a run.
OWNED, FOLDERS = [], []


def own(proc):
    OWNED.append(proc)
    return proc


def clean_up():
    """End every browser the probe started that still runs, with its child processes, then
    remove the profiles. Safe to call twice, and after a run that closed everything itself."""
    left = 0
    for proc in OWNED:
        if proc.poll() is not None:
            continue
        left += 1
        try:
            for child in psutil.Process(proc.pid).children(recursive=True):
                try:
                    child.kill()
                except psutil.Error:
                    pass
        except psutil.Error:
            pass
        try:
            proc.kill()
            proc.wait(timeout=10)
        except Exception:
            pass
    OWNED.clear()
    for folder in FOLDERS:
        shutil.rmtree(folder, ignore_errors=True)
    FOLDERS.clear()
    return left


def positive(text):
    """An argparse type: a whole number above zero. No desks is no probe, and no seconds is no rate."""
    try:
        n = int(text)
    except ValueError:
        n = 0
    if n < 1:
        raise argparse.ArgumentTypeError("give a whole number above zero, not %r" % text)
    return n


class Desk:
    def __init__(self, index, browser, work, url, headless=True, extra=()):
        self.index, self.browser, self.url = index, browser, url
        self.profile = os.path.join(work, "desk-%d" % index)
        self.headless, self.extra = headless, list(extra)
        self.report = {"desk": index}
        self.frames, self.last_frame, self.first_frame_at = 0, None, None

    async def start(self):
        # `stage` names what was running when a start fails; `stages` times each one.
        self.stage, self.stages = "launch", {}
        t0 = time.monotonic()

        def reached(name):
            self.stages[self.stage + "_ms"] = round((time.monotonic() - t0) * 1000)
            self.stage = name
        args = [self.browser, "--user-data-dir=" + self.profile, "--remote-debugging-port=0",
                "--no-first-run", "--no-default-browser-check", "--disable-sync",
                "--window-size=1280,800"] + self.extra
        if self.headless:
            args.append("--headless=new")
        if sys.platform != "win32" and os.geteuid() == 0:
            args.append("--no-sandbox")
        args.append("about:blank")
        port_file = os.path.join(self.profile, "DevToolsActivePort")
        try:
            os.remove(port_file)   # a profile used before still names its last port
        except OSError:
            pass
        self.proc = own(subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        lines = []
        while time.monotonic() - t0 < 60:
            try:
                with open(port_file) as f:
                    lines = f.read().split("\n")
                if len(lines) >= 2 and lines[1]:
                    break
            except OSError:
                pass
            if self.proc.poll() is not None:
                raise RuntimeError("the browser exited with code %s before it opened its port" % self.proc.returncode)
            await asyncio.sleep(0.05)
        else:
            raise RuntimeError("the browser did not open its DevTools port in 60 s")
        self.report["port_ms"] = round((time.monotonic() - t0) * 1000)
        reached("connect")
        self.ws = await websockets.connect("ws://127.0.0.1:%s%s" % (lines[0], lines[1]), max_size=None, open_timeout=120)
        self.cdp = Cdp(self.ws)
        reached("targets")
        targets = (await self.cdp.send("Target.getTargets", timeout=120))["targetInfos"]
        self.report["targets"] = [t["type"] + ":" + t["url"][:40] for t in targets]
        pages = [t for t in targets if t["type"] == "page"]
        target = pages[0]["targetId"] if pages else (await self.cdp.send("Target.createTarget", {"url": "about:blank"}, timeout=120))["targetId"]
        reached("attach")
        self.session = (await self.cdp.send("Target.attachToTarget", {"targetId": target, "flatten": True}, timeout=120))["sessionId"]
        reached("page_enable")
        await self.page("Page.enable", timeout=120)
        reached("navigate")
        await self.goto(self.url, timeout=120)
        reached("ready")
        self.report["ready_ms"] = round((time.monotonic() - t0) * 1000)
        self.report["stages"] = self.stages
        self.report["version"] = (await self.cdp.send("Browser.getVersion")).get("product")

    async def page(self, method, params=None, timeout=30):
        return await self.cdp.send(method, params, self.session, timeout)

    async def goto(self, url, timeout=30):
        loaded = asyncio.get_event_loop().create_future()

        def done(_):
            if not loaded.done():
                loaded.set_result(True)
        self.cdp.on(self.session, "Page.loadEventFired", done)
        result = await self.page("Page.navigate", {"url": url}, timeout=timeout)
        if result.get("errorText"):
            raise RuntimeError(result["errorText"])
        await asyncio.wait_for(loaded, timeout)

    async def js(self, expression):
        result = await self.page("Runtime.evaluate", {"expression": expression, "returnByValue": True})
        if "exceptionDetails" in result:
            raise RuntimeError(result["exceptionDetails"].get("text", "script failed"))
        return result["result"].get("value")

    async def stream(self, seconds):
        """Count the frames the browser pushes for `seconds`; return (frames, ms to the first)."""
        self.frames, self.first_frame_at = 0, None
        t0 = time.monotonic()

        def frame(params):
            self.frames += 1
            if self.first_frame_at is None:
                self.first_frame_at = time.monotonic()
            self.last_frame = params["data"]
            asyncio.ensure_future(self.page("Page.screencastFrameAck", {"sessionId": params["sessionId"]}))
        self.cdp.handlers[(self.session, "Page.screencastFrame")] = [frame]
        await self.page("Page.startScreencast", {"format": "jpeg", "quality": 60, "maxWidth": 480, "maxHeight": 300})
        await asyncio.sleep(seconds)
        await self.page("Page.stopScreencast")
        first = round((self.first_frame_at - t0) * 1000) if self.first_frame_at else None
        return self.frames, first

    async def take_over(self):
        """Click the button and type in the field with protocol input, as a person's takeover would."""
        async def centre(selector):
            r = await self.js("(function(){var r=document.querySelector('%s').getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]})()" % selector)
            return r[0], r[1]

        async def click(x, y):
            for kind in ("mousePressed", "mouseReleased"):
                await self.page("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "button": "left", "clickCount": 1})
        await click(*(await centre("#go")))
        await click(*(await centre("#name")))
        text = "hello from desk %d" % self.index
        for ch in text[:5]:
            await self.page("Input.dispatchKeyEvent", {"type": "keyDown", "text": ch, "key": ch})
            await self.page("Input.dispatchKeyEvent", {"type": "keyUp", "key": ch})
        await self.page("Input.insertText", {"text": text[5:]})
        state = await self.js("[clicked, trusted, document.querySelector('#name').value, keys]")
        return {"clicked": state[0], "trusted": state[1], "typed": state[2] == text, "keydowns": state[3]}

    async def close(self):
        try:
            await self.cdp.send("Browser.close", timeout=5)
        except Exception:
            pass
        try:
            await self.ws.close()
        except Exception:
            pass
        t0 = time.monotonic()
        while self.proc.poll() is None and time.monotonic() - t0 < 10:
            await asyncio.sleep(0.1)
        left = self.proc.poll() is None
        if left:
            self.proc.kill()
        return not left


async def run(opts):
    browser = find_browser()
    work = tempfile.mkdtemp(prefix="desk-probe-")
    FOLDERS.append(work)
    os.makedirs(opts.out, exist_ok=True)
    server = serve_page()
    url = "http://127.0.0.1:%d/" % server.server_address[1]
    report = {"browser": browser, "platform": sys.platform, "agents": opts.agents,
              "machine": {"cpus": psutil.cpu_count(), "memory_gb": round(psutil.virtual_memory().total / 2**30, 1)},
              "failures": []}
    fail = report["failures"].append

    user_browser = None
    if opts.beside_user_browser:
        # An Edge the person has open already, on their usual profile, with a window.
        extra = ["--no-sandbox"] if sys.platform != "win32" and os.geteuid() == 0 else []
        user_browser = own(subprocess.Popen([browser, "--no-first-run"] + extra + [url],
                                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        await asyncio.sleep(4)
        report["user_browser_running"] = user_browser.poll() is None or sys.platform == "win32"

    free_before = psutil.virtual_memory().available
    desks = [Desk(i, browser, work, url) for i in range(opts.agents)]
    t0 = time.monotonic()
    started = await asyncio.gather(*[d.start() for d in desks], return_exceptions=True)
    report["all_ready_ms"] = round((time.monotonic() - t0) * 1000)
    for d, outcome in zip(desks, started):
        if isinstance(outcome, Exception):
            d.report["error"] = "start, at %s: %s" % (d.stage, str(outcome) or type(outcome).__name__)
            d.report["stages"] = d.stages
            fail("desk %d did not start, at %s: %s" % (d.index, d.stage, str(outcome) or type(outcome).__name__))
            try:
                d.proc.kill()
            except Exception:
                pass
    live = [d for d in desks if "error" not in d.report]

    # 3 (set): the same site at every desk, each with its own cookie and stored value.
    await asyncio.gather(*[d.js("document.cookie='desk=%d; max-age=3600'; localStorage.setItem('desk','%d'); 1" % (d.index, d.index)) for d in live])

    # 1: every desk streams at once.
    streams = await asyncio.gather(*[d.stream(opts.seconds) for d in live], return_exceptions=True)
    for d, s in zip(live, streams):
        if isinstance(s, Exception):
            fail("desk %d could not stream: %s" % (d.index, s))
            continue
        d.report["frames"], d.report["first_frame_ms"] = s
        d.report["frames_per_s"] = round(s[0] / opts.seconds, 1)
        if s[0] < 2:
            fail("desk %d sent %d frames in %d s" % (d.index, s[0], opts.seconds))
        if d.last_frame:
            with open(os.path.join(opts.out, "desk-%d.jpg" % d.index), "wb") as f:
                f.write(base64.b64decode(d.last_frame))

    # 2: takeover input.
    for d in live:
        try:
            d.report["takeover"] = t = await d.take_over()
            if t["clicked"] != 1 or t["trusted"] is not True or not t["typed"]:
                fail("desk %d takeover input did not arrive as real input: %s" % (d.index, t))
        except Exception as e:
            fail("desk %d takeover failed: %s" % (d.index, e))

    # 3 (read): after a reload each desk sees only its own.
    for d in live:
        try:
            await d.goto(url)
            seen = await d.js("[document.cookie, localStorage.getItem('desk')]")
            d.report["sees"] = seen
            if seen != ["desk=%d" % d.index, str(d.index)]:
                fail("desk %d sees another desk's state: %s" % (d.index, seen))
        except Exception as e:
            fail("desk %d isolation check failed: %s" % (d.index, e))

    # 4: memory on the small test page.
    await asyncio.sleep(1)
    for d in live:
        d.report["memory_idle"] = tree_memory(d.proc.pid)
    report["memory_all_desks_mb"] = round((free_before - psutil.virtual_memory().available) / 2**20)

    if opts.real_pages:
        async def real(d):
            page = REAL_PAGES[d.index % len(REAL_PAGES)]
            t = time.monotonic()
            try:
                await d.goto(page, timeout=45)
                await asyncio.sleep(2)
                shot = await d.page("Page.captureScreenshot", {"format": "jpeg", "quality": 50})
                with open(os.path.join(opts.out, "desk-%d-real.jpg" % d.index), "wb") as f:
                    f.write(base64.b64decode(shot["data"]))
                d.report["real_page"] = {"url": page, "load_ms": round((time.monotonic() - t) * 1000), "title": await d.js("document.title")}
            except Exception as e:
                d.report["real_page"] = {"url": page, "error": str(e) or type(e).__name__}
        await asyncio.gather(*[real(d) for d in live])
        for d in live:
            d.report["memory_real_page"] = tree_memory(d.proc.pid)
        report["memory_all_desks_real_pages_mb"] = round((free_before - psutil.virtual_memory().available) / 2**20)

    # 5: closing leaves nothing.
    pids = {}
    for d in live:
        try:
            pids[d.index] = [p.pid for p in psutil.Process(d.proc.pid).children(recursive=True)] + [d.proc.pid]
        except psutil.Error:
            pids[d.index] = [d.proc.pid]
    closed = await asyncio.gather(*[d.close() for d in live])
    await asyncio.sleep(1)
    for d, ok in zip(live, closed):
        left = [p for p in pids[d.index] if still_running(p)]
        d.report["closed_cleanly"] = ok and not left
        if not ok or left:
            fail("desk %d left processes after closing: %s" % (d.index, left))
    report["desks"] = [d.report for d in desks]

    # 4 again: the same profiles a second time, now that each exists on disk.
    warm = [Desk(d.index, browser, work, url) for d in desks]
    t0 = time.monotonic()
    again = await asyncio.gather(*[d.start() for d in warm], return_exceptions=True)
    report["warm"] = {"all_ready_ms": round((time.monotonic() - t0) * 1000),
                      "ready_ms": [d.report.get("ready_ms") for d in warm],
                      "errors": ["desk %d at %s: %s" % (d.index, d.stage, str(o) or type(o).__name__) for d, o in zip(warm, again) if isinstance(o, Exception)]}
    for d, o in zip(warm, again):
        if isinstance(o, Exception):
            try:
                d.proc.kill()
            except Exception:
                pass
        else:
            await d.close()
    # One at a time, each on a new profile: what a single extra desk costs to start.
    alone = []
    for i in range(2):
        d = Desk(50 + i, browser, work, url)
        try:
            await d.start()
            alone.append(d.report.get("stages"))
            await d.close()
        except Exception as e:
            alone.append("at %s: %s" % (d.stage, str(e) or type(e).__name__))
            try:
                d.proc.kill()
            except Exception:
                pass
    report["alone_new_profile"] = alone

    if opts.headed:
        # 6: a desk with a real window, parked off screen, then minimised.
        headed = {"foreground_before": foreground()}
        d = Desk(99, browser, work, url, headless=False, extra=["--window-position=-32000,-32000"])
        try:
            await d.start()
            await asyncio.sleep(2)
            headed["foreground_after"] = foreground()
            before, after = headed["foreground_before"], headed["foreground_after"]
            headed["took_foreground"] = bool(before and after and before["hwnd"] != after["hwnd"])
            headed["frames_off_screen"], headed["first_frame_ms"] = await d.stream(3)
            window = await d.cdp.send("Browser.getWindowForTarget", session=d.session)
            headed["bounds"] = window.get("bounds")
            await d.cdp.send("Browser.setWindowBounds", {"windowId": window["windowId"], "bounds": {"windowState": "minimized"}})
            await asyncio.sleep(1)
            headed["frames_minimised"], _ = await d.stream(3)
            headed["takeover_minimised"] = await d.take_over()
            headed["memory"] = tree_memory(d.proc.pid)
            await d.close()
        except Exception as e:
            headed["error"] = str(e) or type(e).__name__
            try:
                d.proc.kill()
            except Exception:
                pass
        report["headed"] = headed

    if user_browser is not None:
        try:
            for p in psutil.Process(user_browser.pid).children(recursive=True):
                p.kill()
            user_browser.kill()
        except Exception:
            pass
    server.shutdown()
    shutil.rmtree(work, ignore_errors=True)
    report["ok"] = not report["failures"]
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--agents", type=positive, default=5)
    parser.add_argument("--seconds", type=positive, default=5)
    parser.add_argument("--out", default="probe-out")
    parser.add_argument("--real-pages", action="store_true")
    parser.add_argument("--headed", action="store_true")
    parser.add_argument("--beside-user-browser", action="store_true")
    opts = parser.parse_args()
    try:
        report = asyncio.run(run(opts))
    except KeyboardInterrupt:
        print("stopped: %d browsers were still running and were ended" % clean_up(), file=sys.stderr)
        sys.exit(130)
    finally:
        clean_up()
    text = json.dumps(report, indent=1)
    with open(os.path.join(opts.out, "report.json"), "w") as f:
        f.write(text)
    print(text)
    if os.environ.get("GITHUB_ACTIONS"):
        # One line a reader of the run can see without opening the log.
        desks = [d for d in report.get("desks", []) if "error" not in d]
        summary = {"ok": report["ok"], "desks": len(desks), "all_ready_ms": report.get("all_ready_ms"),
                   "fps": [d.get("frames_per_s") for d in desks],
                   "unique_mb": [d.get("memory_idle", {}).get("unique_mb") for d in desks],
                   "real_mb": [d.get("memory_real_page", {}).get("unique_mb") for d in desks],
                   "all_mb": report.get("memory_all_desks_mb"), "all_real_mb": report.get("memory_all_desks_real_pages_mb"),
                   "warm": report.get("warm"), "alone": report.get("alone_new_profile"),
                   "stages": [d.get("stages") for d in report.get("desks", [])], "failures": report["failures"][:5]}
        print("::notice title=desk probe::" + json.dumps(summary))
    sys.exit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()
