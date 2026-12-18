"""Offline speech (#22): the helper process the desktop app runs for dictation
with a downloaded model (freefall_pc/features/offline_speech.py).

No real model is downloaded or run here: a tiny catalog entry stands in for
Parakeet, served by a mock transport, and a fake recognizer stands in for
ONNX Runtime. Everything else (hosts, hashes, deletion, the line protocol,
no network while transcribing) is the real code."""
import base64
import hashlib
import json
from pathlib import Path
import socket
import subprocess
import sys

import httpx
import pytest

from freefall.audio import local_speech
from freefall_pc.features import offline_speech as speech_mod

PC = Path(__file__).resolve().parents[1]
DATA = {"encoder-model.int8.onnx": b"e" * 5000, "vocab.txt": b"v" * 10}
PINNED = "https://huggingface.co/org/tiny/resolve/abc123/"


@pytest.fixture
def tiny(monkeypatch, tmp_path):
    files = {n: (n, len(d), hashlib.sha256(d).hexdigest()) for n, d in DATA.items()}
    model = local_speech.LocalModel("tiny", "org/tiny", "abc123", files, "nemo-conformer-tdt", "int8")
    monkeypatch.setitem(local_speech.MODELS, speech_mod.SPEC, model)
    monkeypatch.delenv("FREEFALL_MODELS_DIR", raising=False)
    s = speech_mod.Speech(tmp_path / "models")
    monkeypatch.setattr(s, "runtime_problem", lambda: None)
    return s


def serve_files(seen, data=DATA, redirect=None):
    """Hugging Face as a mock: small files from huggingface.co, the model file
    redirected to `redirect` when given (as Hugging Face does for large files)."""
    def handler(request):
        seen.append(str(request.url))
        name = request.url.path.rsplit("/", 1)[-1]
        if redirect and request.url.host == "huggingface.co" and name.endswith(".onnx"):
            return httpx.Response(302, headers={"location": redirect + name})
        return httpx.Response(200, content=data[name]) if name in data else httpx.Response(404)
    return httpx.MockTransport(handler)


def use_transport(monkeypatch, transport):
    real = speech_mod.http_client
    monkeypatch.setattr(speech_mod, "http_client", lambda: real(transport))


def events(capsys):
    return [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.strip()]


def test_status_names_the_model_size_source_and_says_nothing_is_downloaded(tiny, capsys):
    speech_mod.handle(tiny, {"op": "status"})
    (e,) = events(capsys)
    assert e["kind"] == "speech.status" and e["state"] == "missing" and not e["downloaded"]
    assert e["bytes"] == sum(len(d) for d in DATA.values()) and e["files"] == 2
    assert e["source"] == "huggingface.co/org/tiny" and e["host"] == "huggingface.co"
    assert not (tiny.folder / "tiny").exists()


def test_the_real_catalog_entry_is_pinned_to_huggingface_by_revision_and_hash():
    m = local_speech.MODELS[speech_mod.SPEC]
    assert speech_mod.SPEC == "parakeet:v3" and len(m.revision) == 40 and not m.languages
    assert all(len(sha) == 64 for _, _, sha in m.files.values())
    assert sum(size for _, size, _ in m.files.values()) == 670480073


def test_download_fetches_the_pinned_revision_from_the_pinned_host_and_checks_each_file(tiny, monkeypatch, capsys):
    seen = []
    use_transport(monkeypatch, serve_files(seen))
    speech_mod.handle(tiny, {"op": "download"})
    out = events(capsys)
    assert [e["kind"] for e in out if e["kind"] != "speech.progress"] == ["speech.status"]
    assert out[-1]["state"] == "ready" and out[-1]["downloaded"]
    progress = [e["done"] for e in out if e["kind"] == "speech.progress"]
    assert progress == sorted(progress) and progress[-1] == out[-1]["bytes"]
    assert seen and all(u.startswith(PINNED) for u in seen)
    assert (tiny.folder / "tiny" / "vocab.txt").read_bytes() == DATA["vocab.txt"]


def test_a_redirect_to_hugging_face_file_hosts_is_followed(tiny, monkeypatch, capsys):
    seen = []
    use_transport(monkeypatch, serve_files(seen, redirect="https://cas-bridge.xethub.hf.co/files/"))
    speech_mod.handle(tiny, {"op": "download"})
    assert events(capsys)[-1]["state"] == "ready"
    assert any(u.startswith("https://cas-bridge.xethub.hf.co/") for u in seen)


@pytest.mark.parametrize("where", ["https://files.example.net/", "http://cdn-lfs.hf.co/", "https://huggingface.co.example.net/"])
def test_a_redirect_anywhere_else_stops_the_download_before_it_is_sent(tiny, monkeypatch, capsys, where):
    seen = []
    use_transport(monkeypatch, serve_files(seen, redirect=where))
    speech_mod.handle(tiny, {"op": "download"})
    (e,) = [e for e in events(capsys) if e["kind"] != "speech.progress"]
    host = httpx.URL(where).host
    assert e["kind"] == "speech.error" and host in e["text"] and "not Hugging Face" in e["text"]
    assert not any(httpx.URL(u).host == host for u in seen)  # never requested
    assert not (tiny.folder / "tiny" / "encoder-model.int8.onnx").exists()
    assert not list((tiny.folder / "tiny").glob("*.part"))


def test_a_download_that_does_not_match_its_hash_is_deleted_and_says_so(tiny, monkeypatch, capsys):
    use_transport(monkeypatch, serve_files([], data={**DATA, "encoder-model.int8.onnx": b"x" * 5000}))
    speech_mod.handle(tiny, {"op": "download"})
    (e,) = [e for e in events(capsys) if e["kind"] != "speech.progress"]
    assert e["kind"] == "speech.error" and "SHA-256 did not match" in e["text"] and "deleted" in e["text"]
    folder = tiny.folder / "tiny"
    assert not (folder / "encoder-model.int8.onnx").exists() and not list(folder.glob("*.part"))


class FakeModel:
    loads = 0

    def __init__(self, spec):
        FakeModel.loads += 1

    def transcribe(self, pcm, rate):
        return "[BLANK_AUDIO] open the downloads folder" if pcm else ""


def downloaded(tiny, monkeypatch, capsys):
    use_transport(monkeypatch, serve_files([]))
    speech_mod.handle(tiny, {"op": "download"})
    capsys.readouterr()
    FakeModel.loads = 0
    monkeypatch.setattr(local_speech, "Model", FakeModel)


def test_every_file_is_checked_again_before_the_model_loads(tiny, monkeypatch, capsys):
    downloaded(tiny, monkeypatch, capsys)
    target = tiny.folder / "tiny" / "encoder-model.int8.onnx"
    target.write_bytes(b"y" * 5000)  # same size, other bytes: installed() alone would pass it
    speech_mod.handle(tiny, {"op": "warm"})
    (e,) = events(capsys)
    assert e["kind"] == "speech.error" and "did not match its SHA-256" in e["text"] and "deleted" in e["text"]
    assert not target.exists() and FakeModel.loads == 0
    speech_mod.handle(tiny, {"op": "status"})
    assert events(capsys)[0]["state"] == "missing"


@pytest.fixture
def no_network(monkeypatch):
    """Any attempt to open a connection or resolve a name fails the test."""
    tried = []

    def refuse(*args, **kwargs):
        tried.append(args)
        raise AssertionError("network used while transcribing")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    return tried


def test_prepare_only_loads_an_installed_model_once(tiny, monkeypatch, capsys, no_network):
    speech_mod.handle(tiny, {"op": "prepare"})
    assert not capsys.readouterr().out and tiny.model is None
    downloaded(tiny, monkeypatch, capsys)
    speech_mod.handle(tiny, {"op": "prepare"})
    assert tiny.model is not None and "speech.prepared" in capsys.readouterr().out
    speech_mod.handle(tiny, {"op": "warm"})
    assert FakeModel.loads == 1 and no_network == []


def test_transcription_runs_on_this_pc_with_the_network_blocked(tiny, monkeypatch, capsys, no_network):
    downloaded(tiny, monkeypatch, capsys)
    audio = base64.b64encode(b"\x01\x00" * 16000).decode()
    speech_mod.handle(tiny, {"op": "warm"})
    speech_mod.handle(tiny, {"op": "transcribe", "rate": 16000, "audio": audio})
    speech_mod.handle(tiny, {"op": "transcribe", "rate": 16000, "audio": audio})
    out = events(capsys)
    assert [e["kind"] for e in out] == ["speech.warm", "speech.text", "speech.text"]
    assert out[1]["text"] == "open the downloads folder"  # noise tags removed
    assert FakeModel.loads == 1 and no_network == []


def test_transcription_refuses_what_it_cannot_read(tiny, monkeypatch, capsys):
    downloaded(tiny, monkeypatch, capsys)
    for msg in ({"rate": 16000, "audio": "not base64!"}, {"rate": 12345, "audio": ""},
                {"rate": 8000, "audio": base64.b64encode(b"\0" * (8000 * 2 * 61)).decode()}):
        speech_mod.handle(tiny, {"op": "transcribe", **msg})
    out = events(capsys)
    assert [e["kind"] for e in out] == ["speech.error"] * 3 and FakeModel.loads == 0


def test_without_a_download_dictation_says_what_to_do(tiny, capsys):
    speech_mod.handle(tiny, {"op": "transcribe", "rate": 16000, "audio": ""})
    (e,) = events(capsys)
    assert e["kind"] == "speech.error" and "Download the offline speech model in Settings" in e["text"]


def test_remove_deletes_the_files_and_unloads_the_model(tiny, monkeypatch, capsys):
    downloaded(tiny, monkeypatch, capsys)
    speech_mod.handle(tiny, {"op": "warm"})
    speech_mod.handle(tiny, {"op": "remove"})
    out = events(capsys)
    assert out[-1]["kind"] == "speech.status" and out[-1]["state"] == "missing"
    assert not (tiny.folder / "tiny").exists() and tiny.model is None


def test_without_the_engine_offline_speech_is_unavailable_in_windows_words(monkeypatch, tmp_path, capsys):
    s = speech_mod.Speech(tmp_path / "models")
    monkeypatch.setattr(local_speech, "runtime_available", lambda: False)
    speech_mod.handle(s, {"op": "status"})
    speech_mod.handle(s, {"op": "download"})
    status, error = events(capsys)
    assert status["state"] == "unavailable" and error["kind"] == "speech.error"
    for text in (status["text"], error["text"]):
        assert "Jump Master" in text and "Mac" not in text and "make app" not in text


def test_a_missing_cpp_runtime_shows_before_any_download(monkeypatch, tmp_path, capsys):
    s = speech_mod.Speech(tmp_path / "models")
    monkeypatch.setattr(local_speech, "runtime_available", lambda: True)
    monkeypatch.setattr(local_speech, "python_supported", lambda: True)
    monkeypatch.setitem(sys.modules, "onnxruntime", None)  # import fails like a DLL that will not load
    speech_mod.handle(s, {"op": "status"})
    (e,) = events(capsys)
    assert e["state"] == "unavailable" and "could not start" in e["text"]


def test_the_models_folder_must_be_a_full_local_path():
    for bad in ("models", r"\\server\share\models", "//server/share"):
        with pytest.raises(ValueError):
            speech_mod.models_folder(bad)


def test_keys_and_freefall_settings_are_removed_from_its_environment(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("FREEFALL_STT", "openai:whisper-1")
    speech_mod.scrub_environment()
    import os
    assert "OPENAI_API_KEY" not in os.environ and "FREEFALL_STT" not in os.environ


def test_the_process_answers_lines_and_ends_with_stdin(tmp_path):
    """As the app runs it: one op per line in, one event per line out, and
    the end of stdin ends the process at once."""
    code = ("import sys; sys.path.insert(0, sys.argv[1]); "
            "from freefall_pc.features import offline_speech as s; s.main(sys.argv[2:])")
    p = subprocess.Popen([sys.executable, "-I", "-B", "-c", code, str(PC), "--models", str(tmp_path / "models")],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        p.stdin.write('{"op": "status"}\nnot json\n{"op": "transcribe", "rate": 16000, "audio": ""}\n')
        p.stdin.flush()
        out = [json.loads(p.stdout.readline()) for _ in range(2)]
        p.stdin.close()
        assert p.wait(timeout=10) == 0
    finally:
        p.kill()
    assert [e["kind"] for e in out] == ["speech.status", "speech.error"]
    assert out[0]["bytes"] == 670480073 and out[0]["source"].startswith("huggingface.co/istupakov/")
    assert not (tmp_path / "models").exists()  # status and a failed dictation write nothing


def test_a_cancelled_download_leaves_no_partial_file_after_the_next_status(tiny, capsys):
    folder = tiny.folder / "tiny"
    folder.mkdir(parents=True)
    (folder / "encoder-model.int8.onnx.abc.part").write_bytes(b"e" * 100)  # the app ended the helper mid-file
    speech_mod.handle(tiny, {"op": "status"})
    assert events(capsys)[0]["state"] == "missing" and not list(folder.glob("*.part"))


def test_the_process_ends_itself_after_a_while_without_ops(tiny, monkeypatch):
    ended = []
    monkeypatch.setattr(speech_mod, "IDLE_S", -1)
    monkeypatch.setattr(speech_mod.queue.Queue, "get", lambda self, timeout=None: (_ for _ in ()).throw(speech_mod.queue.Empty()) if not ended else None)
    t = speech_mod.serve(tiny, iter(()), on_idle=lambda: ended.append(True))
    t.join(5)
    assert ended and not t.is_alive()
