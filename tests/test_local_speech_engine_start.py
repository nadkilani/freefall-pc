"""A speech model on this computer whose engine cannot start.

The model files and the local-stt packages can be in place while ONNX Runtime
still fails to load; on Windows it raises "DLL load failed" when the Microsoft
C++ runtime is missing. The error used to escape as the raw exception, and the
background preload printed a thread traceback.

Now the load failure carries the engine's own reason (with a Visual C++
Redistributable hint for a DLL failure), and the preload prints one note.
Offline fakes only: a meta path finder makes `import onnxruntime` fail, and
mock modules stand in for a working engine.
"""

import asyncio
import importlib.abc
import sys
import threading
from unittest.mock import MagicMock

import pytest

from freefall.audio import local_speech
from freefall.audio.local_speech import LocalSpeechError
from freefall.config import Config
from freefall.server.session import Session

SPEC = "parakeet:v3"
DLL = "DLL load failed while importing onnxruntime_pybind11_state: The specified module could not be found."
MESSAGE = (
    f"The speech model {SPEC} could not start: {DLL} "
    "On Windows, install the latest Microsoft Visual C++ Redistributable (x64), then try again."
)
VOICED = b"\x00\x10\x00\xf0" * 80  # speech-like PCM16 for push to talk, not silence


class NoEngine(importlib.abc.MetaPathFinder):
    """`import onnxruntime` fails the way a missing Windows DLL makes it fail."""

    def __init__(self):
        self.attempts = 0

    def find_spec(self, name, path=None, target=None):
        if name == "onnxruntime" or name.startswith("onnxruntime."):
            self.attempts += 1
            raise ImportError(DLL)
        return None


@pytest.fixture
def broken(monkeypatch):
    monkeypatch.setattr(local_speech, "_model", None)
    monkeypatch.setattr(local_speech, "problem", lambda _spec: None)  # files and packages are in place
    monkeypatch.setitem(sys.modules, "numpy", MagicMock())
    monkeypatch.setitem(sys.modules, "onnx_asr", MagicMock())
    monkeypatch.delitem(sys.modules, "onnxruntime", raising=False)
    finder = NoEngine()
    monkeypatch.setattr(sys, "meta_path", [finder, *sys.meta_path])
    return finder


def test_serve_prints_one_note_instead_of_a_thread_traceback(broken, monkeypatch, capsys):
    hooks, threads = [], []

    class Recorded(threading.Thread):
        def start(self):
            threads.append(self)
            super().start()

    monkeypatch.setattr(threading, "excepthook", hooks.append)
    monkeypatch.setattr(local_speech.threading, "Thread", Recorded)
    local_speech.preload(SPEC)
    for t in threads:
        t.join(10)
    out = capsys.readouterr()
    assert len(threads) == 1 and hooks == []
    assert out.out.splitlines() == [f"note: push to talk will not work yet. {MESSAGE}"]


def test_push_to_talk_keeps_the_overlay_short_and_logs_the_reason(broken):
    async def go():
        session = Session(Config(stt=SPEC, provider="fake:scripted", decider="local"))
        events = []

        async def emit(kind, **data):
            events.append((kind, data))

        session.emit = emit
        await session.listen(VOICED)
        await session.close()
        return events, session.last_error

    events, last_error = asyncio.run(go())
    assert events == [("error", {"code": "audio", "message": "Speech model not ready. See Settings."})]
    assert last_error == MESSAGE


def test_a_failed_load_is_tried_again_once_the_engine_works(broken, monkeypatch):
    with pytest.raises(LocalSpeechError):
        local_speech._run(SPEC, None)
    monkeypatch.setattr(sys, "meta_path", [f for f in sys.meta_path if f is not broken])
    monkeypatch.setitem(sys.modules, "onnxruntime", MagicMock())
    local_speech._run(SPEC, None)
    assert local_speech._model is not None and sys.modules["onnx_asr"].load_model.call_count == 1


@pytest.mark.parametrize(
    "exc, reason, hint",
    [
        (ImportError(DLL), DLL.rstrip("."), True),
        (
            RuntimeError("[ONNXRuntimeError] : 7 : INVALID_PROTOBUF : Load model failed:Protobuf parsing failed."),
            "[ONNXRuntimeError] : 7 : INVALID_PROTOBUF : Load model failed:Protobuf parsing failed",
            False,
        ),
        (MemoryError(), "MemoryError", False),
        (OSError("."), "OSError", False),
        (OSError("first line\nsecond line"), "first line", False),
    ],
)
def test_the_reason_is_kept_and_only_a_dll_failure_gets_the_windows_hint(exc, reason, hint):
    message = str(local_speech.cannot_start(SPEC, exc))
    assert message.startswith(f"The speech model {SPEC} could not start: {reason}.")
    assert ("Visual C++ Redistributable" in message) is hint
