"""Opt-in regression tests. A loopback planner can only press a disposable button."""
import asyncio
import ctypes
import json
from pathlib import Path
import re
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fixture_test import bridge, root


class Planner(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        packet = self.rfile.read(int(self.headers["Content-Length"]))
        assert b"fixture-secret-7f3a" not in packet
        assert b"image_url" in packet
        text = "\n".join(part.get("text", "") for part in json.loads(packet)["messages"][-1]["content"])
        button = next(re.search(r"#\d+", line)[0] for line in text.splitlines() if "Press me" in line and "#" in line)
        self.server.calls += 1
        reason, chunks = self.server.script if self.server.calls == 1 else ("stop", ['done "Replanned"\n'])
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for chunk in chunks:
            self.event({"delta": {"content": chunk.replace("BUTTON", button)}})
        self.event({"delta": {}, "finish_reason": reason})
        self.wfile.write(b"data: [DONE]\n\n")

    def event(self, choice):
        self.wfile.write(b"data: " + json.dumps({"choices": [choice]}).encode() + b"\n\n")
        self.wfile.flush()


async def case(mock, name, reason, chunks, expected):
    mock.calls = 0
    mock.script = reason, chunks
    with subprocess.Popen([root / "clients/target/debug/freefall-fixture.exe"], stdout=subprocess.PIPE,
                          creationflags=subprocess.CREATE_NO_WINDOW) as fixture:
        try:
            assert fixture.stdout.readline().startswith(b"ready pid=")
            times = (ctypes.c_uint64 * 4)()
            assert ctypes.windll.kernel32.GetProcessTimes(ctypes.c_void_p(fixture._handle),
                *[ctypes.byref(times, i * 8) for i in range(4)])
            req = dict(task="Operate the disposable test button", approved=True, vendor="lmstudio",
                       model="test", mode="background", app="freefall-fixture",
                       identity=f"{fixture.pid}-{times[0]}")
            result = await asyncio.wait_for(bridge.run(req), 25)
        finally:
            fixture.terminate()
        presses = len(fixture.stdout.read().splitlines())
        assert mock.calls > 0 and result == 0, (name, result)
        print(f"{name}: presses={presses} expected={expected} calls={mock.calls} status={result}", flush=True)
        return presses == expected


async def main():
    bridge.job_guard().Detach()
    with ThreadingHTTPServer(("127.0.0.1", 0), Planner) as mock:
        Thread(target=mock.serve_forever, daemon=True).start()
        config = bridge.configure
        def configured(req):
            cfg = config(req)
            cfg.base_urls["lmstudio"] = "http://127.0.0.1:%d/v1" % mock.server_port
            return cfg
        bridge.configure = configured
        try:
            cases = [
                ("rejected line", "stop", ['click 99999 1\npress BUTTON\ndone "OK"\n'], 0),
                ("rejected across chunks", "stop", ["click 99999 1\n", 'press BUTTON\ndone "OK"\n'], 0),
                ("truncated", "length", ["press BUTTON"], 0),
                ("complete without newline", "stop", ["press BUTTON"], 1),
            ]
            results = [await case(mock, *c) for c in cases]
            assert all(results), results
        finally:
            mock.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
