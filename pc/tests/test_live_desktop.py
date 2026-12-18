"""pc/live_desktop_test.py, the parts that run off Windows: the scripted
model that finds the fixture's button in the screen list and answers
`click #N`, the requests it sends (the app's Live defaults: whole desktop,
Drive), and the whole session through its worker child (the worker with the
scripted Live backend) against the POSIX stand-in client pushing the
fixture's elements."""

import json
import os
import sys
import time

import pytest

from freefall.live.resolve import ScreenList
from freefall_pc import hooks, request as worker_request

import live_desktop_test as ldt
from harness import PC, script_client

posix = pytest.mark.skipif(sys.platform == "win32", reason="stand-in clients are POSIX scripts")
STANDIN = PC / "tests" / "live_client.py"

# What the Windows client's UI Automation table holds for the fixture window
# (clients/windows/src/bin/fixture.rs), in a 64 x 40 frame, and a taskbar.
ELEMENTS = [
    dict(n=1, role="text", title="Name", x=1, y=2, w=6, h=6),
    dict(n=2, role="field", title="Name", x=10, y=2, w=40, h=8),  # centre 30 6
    dict(n=3, role="field", title="Password", x=10, y=12, w=40, h=8),  # centre 30 16
    dict(n=4, role="button", title="Press me", x=10, y=22, w=30, h=8),  # centre 25 26
    dict(n=5, role="button", title="Start", x=0, y=34, w=8, h=6),
]


def listed(elements=ELEMENTS):
    text, _ = ScreenList().build([{k: v for k, v in e.items() if k != "n"} for e in elements])
    return text


def test_the_script_finds_the_button_and_the_name_field_by_name():
    text = listed()
    by_name = {name: n for n, role, name in ldt.entries(text) if role != "text"}
    assert ldt.button_number(text) == by_name["Press me"]
    assert ldt.field_number(text) == by_name["Name"]
    # A list without the fixture (another window in front) names neither.
    other = listed([ELEMENTS[4]])
    assert ldt.button_number(other) is None and ldt.field_number(other) is None
    # A field that is not named Name: the first one not named like a secret.
    unnamed = listed([dict(ELEMENTS[3], title="Password"), dict(ELEMENTS[1], title="")])
    assert ldt.field_number(unnamed) == next(n for n, role, name in ldt.entries(unnamed) if name == "")
    assert ldt.entries('#12 button "Say \\"hi\\""\n#3 row') == [(12, "button", 'Say "hi"'), (3, "row", "")]


def test_the_scripted_turns_answer_with_the_listed_numbers():
    import asyncio

    from freefall.live.fake import FakeLiveBackend

    seen = []

    def report(kind, text="", **fields):
        seen.append((kind, fields))

    async def run():
        backend = FakeLiveBackend("desktop")
        press = asyncio.ensure_future(ldt.press_turn(report, wait_s=2)(backend))
        await asyncio.sleep(0.05)
        assert not press.done()  # waits for a list that names the button
        await backend.send_context(listed([ELEMENTS[4]]))
        await asyncio.sleep(0.05)
        assert not press.done()
        text = listed()
        await backend.send_context(text)
        first = await asyncio.wait_for(press, 2)
        second = await ldt.type_turn(report, wait_s=0.1)(backend)
        missing = await ldt.press_turn(report, wait_s=0.1)(FakeLiveBackend("desktop"))
        return text, first, second, missing

    text, first, second, missing = asyncio.run(run())
    button, field = ldt.button_number(text), ldt.field_number(text)
    assert first == [("act", {"lines": [f"click #{button}"]})]
    assert second == [("act", {"lines": [f"click #{field}", 'type "hello"', f"click #{button}"]})]
    assert missing[0][0] == "transcript_out"
    assert [k for k, _ in seen] == ["test_act"] * 3 and seen[2][1]["lines"] == []


def test_the_requests_are_the_apps_live_defaults_and_pass_the_worker_checks():
    hooks.load_features()
    whole = ldt.request("drive")
    assert whole["whole"] is True and whole["app"] == "" and whole["live"]["provider"] == "gemini-live"
    cfg = worker_request.configure(whole)
    assert cfg.dry_run is False and cfg.live_provider.startswith("gemini-live:")
    app = ldt.request("background", "freefall-fixture", "1234-133000000000000000")
    assert "whole" not in app
    assert worker_request.configure(app).dry_run is False


@posix
@pytest.mark.parametrize("mode,app", [("drive", False), ("background", True)])
def test_a_live_session_clicks_the_button_by_its_list_number(tmp_path, mode, app):
    log = tmp_path / "client.jsonl"
    client = script_client(tmp_path, f"import runpy\nrunpy.run_path({str(STANDIN)!r}, run_name='__main__')\n")
    env = dict(os.environ, STANDIN_LOG=str(log), STANDIN_ELEMENTS=json.dumps(ELEMENTS))
    req = ldt.request(mode, "freefall-fixture", "%d-1" % os.getpid()) if app else ldt.request(mode)
    row = ldt.session("test", req, ldt.worker_command({"client": str(client)}), env=env, log=lambda *a: None)
    lines = row.pop("worker_lines")
    assert row["errors"] == [] and row["network"] == [], (row, lines)
    assert row["provider"] == ldt.SCRIPTED_NAME and row["ended"] == 0
    assert row["list_lines"] >= 4 and row["first_list_button"] is True and row["list_s"] is not None
    first = next(json.loads(s) for s in lines if s.startswith('{"kind": "test_list"'))
    assert row["act"] == [f"click #{first['button']}"]
    assert row["type_act"] == [f"click #{first['field']}", 'type "hello"', f"click #{first['button']}"]
    assert all(json.loads(r)["ok"] is True for r in row["results"]), row["results"]
    seen = [json.loads(s) for s in log.read_text().splitlines()]
    argv = seen[0]["argv"]
    assert argv[argv.index("--mode") + 1] == mode and "--live" in argv
    assert ("--desktop" in argv) is (not app) and ("--private" in argv) is app
    sent = [c["line"] for s in seen if s.get("type") == "computer.commands" for c in s["data"]["cmds"]]
    # Each number became the listed element's centre; the text went to the field.
    assert sent[0] == "click 25 26", sent
    assert sent[1:] == ["click 30 6", 'type "hello"', "click 25 26"], sent


@posix
def test_a_refused_request_is_reported_at_once(tmp_path):
    req = dict(ldt.request("drive"), app="freefall-fixture", identity="1-1")  # an app and the whole desktop
    started = time.monotonic()
    row = ldt.session("test", req, ldt.worker_command({"client": "/nonexistent"}), log=lambda *a: None)
    assert time.monotonic() - started < 20
    assert row["errors"][0].startswith("Live did not turn on: ") and "whole desktop" in row["errors"][0], row
    assert row["act"] is None and row["stderr_tail"] is not None


def test_realtime_turns_are_opt_in_and_exclusive(monkeypatch):
    from freefall.live.openai import create
    from freefall_pc.request import configure

    base = dict(approved=True, desktop=True, vendor="openai", model="gpt-4o", key="k",
                mode="drive", whole=True, task="", live_key="k")
    live = dict(provider="openai-realtime", semantic_turns=True)
    cfg = configure(dict(base, live=live))
    monkeypatch.setattr(type(cfg), "api_key", lambda self, vendor: "test-only")
    turn = create("", cfg).session_update("", [])["session"]["audio"]["input"]["turn_detection"]
    assert turn == dict(type="semantic_vad", eagerness="low", create_response=True, interrupt_response=True)
    for invalid in (dict(live, provider="gemini-live"), dict(live, silence_ms=300), dict(live, semantic_turns=1)):
        with pytest.raises(ValueError):
            configure(dict(base, live=invalid))
    default = configure(dict(base, live=dict(provider="openai-realtime")))
    assert create("", default).session_update("", [])["session"]["audio"]["input"]["turn_detection"]["type"] == "server_vad"


def test_live_silence_ms_is_validated_and_forwarded():
    from freefall_pc.request import configure

    base = dict(approved=True, desktop=True, vendor="gemini", model="gemini-3.5-flash", key="k",
                mode="drive", whole=True, task="", live_key="k")
    cfg = configure(dict(base, live={"provider": "gemini-live", "speak": True, "silence_ms": 700}))
    assert cfg.live_silence_ms == 700
    cfg_patient = configure(dict(base, live={"provider": "openai-realtime", "speak": False, "silence_ms": 1200}))
    assert cfg_patient.live_silence_ms == 1200
    for bad in (0, 100, 5000, True, "700", None):
        with pytest.raises(ValueError, match="pause before acting"):
            configure(dict(base, live={"provider": "gemini-live", "silence_ms": bad}))
