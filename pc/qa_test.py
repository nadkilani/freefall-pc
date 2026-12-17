"""Opt-in regression tests. A loopback planner can only press a disposable button."""
import asyncio
import ctypes
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fixture_test import bridge, root
from freefall_pc import hooks  # noqa: E402


class Planner(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        packet = self.rfile.read(int(self.headers["Content-Length"]))
        assert b"fixture-secret-7f3a" not in packet
        self.gemini = "streamGenerateContent" in self.path
        self.is_responses = self.path.endswith("/responses")
        self.anthropic = self.path.endswith("/messages")
        if self.gemini:
            assert b"inline_data" in packet
            parts = json.loads(packet)["contents"][-1]["parts"]
        elif self.anthropic:
            assert b"image/jpeg" in packet
            parts = json.loads(packet)["messages"][-1]["content"]
        else:
            assert b"image_url" in packet
            parts = json.loads(packet)["input" if self.is_responses else "messages"][-1]["content"]
        text = "\n".join(part.get("text", "") for part in parts)
        button = next(re.search(r"#\d+", line)[0] for line in text.splitlines() if "Press me" in line and "#" in line)
        self.server.calls += 1
        reason, chunks = self.server.script if self.server.calls == 1 else ("stop", ['done "Replanned"\n'])
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for chunk in chunks:
            text = chunk.replace("BUTTON", button)
            if self.is_responses:
                self.send_event({"type": "response.output_text.delta", "delta": text})
            elif self.anthropic:
                self.send_event({"type": "content_block_delta", "delta": {"type": "text_delta", "text": text}})
            else:
                self.event({"delta": {"content": text}})
        if self.anthropic:
            self.send_event({"type": "message_delta", "delta": {"stop_reason": "end_turn" if reason == "stop" else reason}})
            self.send_event({"type": "message_stop"})
            return
        if reason is not None:
            if self.is_responses:
                if reason == "stop":
                    self.send_event({"type": "response.completed", "response": {"status": "completed"}})
            else:
                self.event({"delta": {}, "finish_reason": reason})
            self.wfile.write(b"data: [DONE]\n\n")

    def event(self, choice):
        if self.gemini:
            candidate = {"content": {"parts": [{"text": choice["delta"].get("content", "")}]}}
            if "finish_reason" in choice:
                reason = choice["finish_reason"]
                candidate["finishReason"] = {"length": "MAX_TOKENS", "stop": "STOP"}.get(reason, reason)
            event = {"candidates": [candidate]}
        else:
            event = {"choices": [choice]}
        self.send_event(event)

    def send_event(self, event):
        self.wfile.write(b"data: " + json.dumps(event).encode() + b"\n\n")
        self.wfile.flush()


async def case(mock, name, reason, chunks, expected, vendor="lmstudio"):
    mock.calls = 0
    mock.script = reason, chunks
    with subprocess.Popen([root / "clients/target/debug/freefall-fixture.exe"], stdout=subprocess.PIPE,
                          creationflags=subprocess.CREATE_NO_WINDOW) as fixture:
        try:
            assert fixture.stdout.readline().startswith(b"ready pid=")
            times = (ctypes.c_uint64 * 4)()
            assert ctypes.windll.kernel32.GetProcessTimes(ctypes.c_void_p(fixture._handle),
                *[ctypes.byref(times, i * 8) for i in range(4)])
            req = dict(task="Operate the disposable test button", approved=True, vendor=vendor, key="fixture-only",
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
    outside = []
    def loopback(event, args):
        if event == "socket.connect" and isinstance(args[1], tuple) and args[1][0] not in {"::1", "127.0.0.1"}:
            outside.append(True)
            raise AssertionError("External connection attempted")
    sys.addaudithook(loopback)
    os.environ["OPENAI_API_KEY"] = "fixture-only"
    with ThreadingHTTPServer(("127.0.0.1", 0), Planner) as mock:
        Thread(target=mock.serve_forever, daemon=True).start()
        # The worker builds its Config in freefall_pc.request: a feature hook
        # points the adapters at the loopback planner (as fixture_test.py does).
        def local_endpoint(cfg, req):
            for vendor in ("gemini", "lmstudio", "openai", "anthropic"):
                cfg.base_urls[vendor] = "http://127.0.0.1:%d/v1" % mock.server_port
        hooks.on_config(local_endpoint)
        try:
            cases = [
                ("rejected line", "stop", ['click 99999 1\npress BUTTON\ndone "OK"\n'], 0),
                ("rejected across chunks", "stop", ["click 99999 1\n", 'press BUTTON\ndone "OK"\n'], 0),
                ("truncated", "length", ["press BUTTON"], 0),
                ("complete without newline", "stop", ["press BUTTON"], 1),
                ("gemini command ID", "stop", ['press BUTTON\ndone "OK"\n'], 1, "gemini"),
                ("gemini truncated", "length", ["press BUTTON"], 0, "gemini"),
                ("filtered", "content_filter", ["press BUTTON"], 0),
                ("early EOF", None, ["press BUTTON"], 0),
                ("gemini blocked", "SAFETY", ["press BUTTON"], 0, "gemini"),
                ("gemini early EOF", None, ["press BUTTON"], 0, "gemini"),
                ("gemini clean split", "stop", ["pre", "ss BUTTON"], 1, "gemini"),
                ("responses missing completion", "sentinel", ["press BUTTON"], 0, "openai"),
                ("responses normal", "stop", ["press BUTTON"], 1, "openai"),
                ("anthropic refused", "refusal", ["press BUTTON"], 0, "anthropic"),
                ("anthropic normal", "stop", ["press BUTTON"], 1, "anthropic"),
            ]
            results = [await case(mock, *c) for c in cases]
            assert not outside, "Non-local connection attempted"
            assert all(results), results
        finally:
            mock.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
