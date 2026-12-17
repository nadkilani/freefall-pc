"""Offline checks and a disposable loopback endpoint, never a real model."""
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
import threading

import pytest

from freefall_pc import team_text as team


def job(role="Actions"):
    return dict(role=role, source="# Brief\nAction due\nRisk pending", approved=True, vendor="offline")


def test_offline_workers_keep_outputs_separate():
    def launch(role):
        child = subprocess.run([sys.executable, "-I", "-B", str(Path(team.__file__))],
                               input=json.dumps(job(role)).encode(), capture_output=True, timeout=10)
        assert not child.stderr and child.returncode == 0
        return json.loads(child.stdout)["result"]
    with ThreadPoolExecutor(3) as pool:
        assert list(pool.map(launch, ["Outline", "Actions", "Risks"])) == [
            "# Brief", "Action due", "Risk pending"]


@pytest.mark.parametrize("change", [{"approved": 1}, {"approved": False}, {"vendor": "remote", "task": "x", "model": "x"},
                                    {"source": " "}, {"source": "A"*32001}, {"role": "Execute"}],
                         ids=["number", "no-consent", "remote", "blank", "oversize", "unknown"])
def test_invalid_jobs_fail_before_network(change):
    with pytest.raises(ValueError):
        team.run(job() | change)


def test_concurrent_requests_and_failure_isolation(monkeypatch):
    gate = threading.Barrier(3, timeout=10)
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            assert self.path == "/v1/chat/completions" and not self.headers.get("authorization")
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            prompt = json.loads(data["messages"][1]["content"])
            seen.append(prompt)
            gate.wait()
            task = prompt["task"]
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"choices": [{
                "message": {"content": task}, "finish_reason": "length" if task=="cut" else "stop"
            }]}).encode())

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        monkeypatch.setitem(team.PORTS, "lmstudio", server.server_port)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with ThreadPoolExecutor(3) as pool:
                a, b, c = [pool.submit(team.run, job() | dict(task=t, model="test", vendor="lmstudio"))
                           for t in ("first", "cut", "last")]
                assert a.result() == "first"
                with pytest.raises(ValueError):
                    b.result()
                assert c.result() == "last"
            assert len(seen)==3 and all(p["source"]==job()["source"] for p in seen)
        finally:
            server.shutdown()
            thread.join()
