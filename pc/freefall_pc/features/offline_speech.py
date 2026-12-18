"""Offline speech (#22): English dictation turned into text on this PC by one
pinned open model, when Settings picks it over Windows speech.

Not a task feature: the worker imports this module and it registers nothing.
The desktop app (pc/features/OfflineSpeech.cs) runs it as its own process,
at most one at a time:

    runtime\\python.exe -I -B -m freefall_pc.features.offline_speech --models <folder>

stdin: one JSON op per line. stdout: one JSON event per line. End of stdin
(the app is gone) ends the process at once.

    {"op": "status"}                     -> speech.status
    {"op": "download"}                   -> speech.progress ..., then speech.status
    {"op": "remove"}                     -> speech.status
    {"op": "warm"}                       -> checks and loads the model; speech.error if it cannot
    {"op": "transcribe", "rate": 16000, "audio": "<base64 PCM16 mono>"}
                                         -> speech.text {"text": ...}
    any failure                          -> speech.error {"text": ..., "op": ...}

Rules (issue #22):
- Nothing is downloaded except on the `download` op, which the app sends only
  from a button that names what, from where and how large.
- Requests go to the host pinned for the model in freefall.audio.local_speech
  (huggingface.co). Hugging Face serves large files from its own hosts under
  hf.co, so a redirect is followed only to https on huggingface.co or hf.co;
  any other host stops the download. Every file is checked against its
  pinned SHA-256 as it is written and again before every load: a mismatch
  deletes the file and says so.
- Transcription opens no connection: the model and its files are local.
"""
from __future__ import annotations

import argparse
import base64
import binascii
import contextlib
import faulthandler
import gc
import json
import os
from pathlib import Path
import queue
import shutil
import sys
import threading
import time

SPEC = "parakeet:v3"     # one good English model; Windows speech stays the default
NAME = "Parakeet v3"
HOST = "huggingface.co"  # the host local_speech pins for every model
FILE_HOSTS = ("huggingface.co", "hf.co")  # Hugging Face's own file hosts (redirects)
MAX_SECONDS = 60         # the app stops recording at 45 s
RATES = (8000, 16000, 22050, 24000, 32000, 44100, 48000)
IDLE_S = 10 * 60         # end the process (and free the model) after this long without an op

_out = threading.Lock()


def emit(kind, text="", **fields):
    """One event line for the app."""
    from freefall_pc.events import PROSE, app_words
    if kind in PROSE:  # never speech.text: those are the person's own words
        text = app_words(text)
    line = json.dumps({"kind": kind, "text": text, **fields}, ensure_ascii=False)
    with _out:
        # UTF-8 bytes, as the app reads them: the runtime's own text encoding
        # for a pipe is the Windows code page, which cannot write every word.
        sys.stdout.buffer.write(line.encode("utf-8") + b"\n")
        sys.stdout.buffer.flush()


@contextlib.contextmanager
def watched(seconds=15):
    """Diagnostics: if the block takes longer, every thread's stack goes to
    stderr once. The person never sees it; the app's self-test quotes it."""
    try:
        faulthandler.dump_traceback_later(seconds, file=sys.stderr)
    except (AttributeError, OSError, ValueError):  # no usable stderr
        yield
        return
    try:
        yield
    finally:
        faulthandler.cancel_dump_traceback_later()


def scrub_environment():
    """Like the worker: no FREEFALL_* setting and no provider key from the
    user's environment. This process needs neither."""
    from freefall.config import DEFAULT_KEY_ENVS

    keys = {k for names in DEFAULT_KEY_ENVS.values() for k in names}
    for name in list(os.environ):
        if name.startswith("FREEFALL_") or name in keys:
            del os.environ[name]


def models_folder(path):
    """The app's models folder: an absolute path on a local drive, never a share."""
    p = Path(path)
    text = str(path)
    if not p.is_absolute() or text.startswith(("\\\\", "//")):
        raise ValueError("The models folder must be a full path on this PC.")
    return p


def allowed_url(url):
    """True for https on the pinned host or Hugging Face's own file hosts."""
    host = (url.host or "").lower().rstrip(".")
    return url.scheme == "https" and any(host == h or host.endswith("." + h) for h in FILE_HOSTS)


def http_client(transport=None):
    """The download client: every request, redirects included, is checked
    against the allowed hosts before it is sent. `transport`: tests only."""
    import httpx

    def check(request):
        if not allowed_url(request.url):
            raise RefusedHost(request.url.host or "an unknown host")

    return httpx.Client(follow_redirects=True, timeout=httpx.Timeout(30.0), event_hooks={"request": [check]},
                        transport=transport)


class RefusedHost(Exception):
    def __init__(self, host):
        super().__init__(host)
        self.host = host


class Speech:
    """The model and its files. Ops run one at a time on one thread."""

    def __init__(self, folder):
        from freefall.audio import local_speech

        self.ls = local_speech
        self.folder = folder
        self.model = None
        self.used = time.perf_counter()
        os.environ["FREEFALL_MODELS_DIR"] = str(folder)

    # ---- facts
    def files(self):
        return self.ls.MODELS[SPEC].files

    def total(self):
        return sum(size for _, size, _ in self.files().values())

    def source(self):
        m = self.ls.MODELS[SPEC]
        return f"{HOST}/{m.repo}"

    def runtime_problem(self):
        """Why offline speech cannot run in this runtime, or None. Imports the
        engine, so a missing Microsoft C++ runtime shows before any download."""
        why = None
        if not self.ls.python_supported():
            why = self.ls.unsupported("windows")
        elif not self.ls.runtime_available():
            why = self.ls.no_runtime("windows")
        else:
            try:
                import onnxruntime  # noqa: F401
                import onnx_asr  # noqa: F401
            except Exception as exc:  # noqa: BLE001 - its own message is the only clue
                why = str(self.ls.cannot_start(SPEC, exc))
        return why

    def status(self):
        self.clean_parts()  # left by a download the app cancelled
        with watched():
            why = self.runtime_problem()
        downloaded = self.ls.installed(SPEC)
        state = "ready" if downloaded and why is None else "unavailable" if why else "missing"
        emit("speech.status", why or "", state=state, downloaded=downloaded, model=SPEC, name=NAME,
             bytes=self.total(), files=len(self.files()), source=self.source(), host=HOST)

    # ---- files
    def clean_parts(self):
        d = self.ls.model_dir(SPEC)
        if d.is_dir():
            for part in d.glob("*.part"):
                try:
                    part.unlink(missing_ok=True)
                except OSError:  # still closing in a helper the app just ended; the next try gets it
                    pass

    def download(self):
        why = self.runtime_problem()
        if why:
            raise self.ls.LocalSpeechError(why)
        self.folder.mkdir(parents=True, exist_ok=True)
        total = self.total()
        free = shutil.disk_usage(self.folder).free
        if free < total + (64 << 20):
            raise self.ls.LocalSpeechError(
                f"Not enough free space: the model needs {total >> 20} MB and the drive has {free >> 20} MB free."
            )
        self.clean_parts()  # a download the app cancelled earlier
        shown = [-1]

        def progress(fraction):
            done = int(fraction * total)
            if done - shown[0] >= total // 200 or fraction >= 1:
                shown[0] = done
                emit("speech.progress", "", done=done, total=total)

        client = http_client()
        try:
            self.ls.install(SPEC, progress, copies=[], http=client)
        except RefusedHost as exc:
            raise self.ls.LocalSpeechError(
                f"The download was sent to {exc.host}, which is not Hugging Face, so it stopped and nothing "
                "from there was saved. Files already checked were kept."
            ) from None
        finally:
            client.close()
        self.status()

    def remove(self):
        self.model = None
        gc.collect()  # the engine lets go of the files before they are deleted
        self.ls.remove(SPEC)
        self.status()

    # ---- speech
    def load(self):
        if self.model is not None:
            return self.model
        why = self.runtime_problem()
        if why:
            raise self.ls.LocalSpeechError(why)
        if not self.ls.installed(SPEC):
            raise self.ls.LocalSpeechError("Download the offline speech model in Settings first, or choose Windows speech.")
        self.ls.verify(SPEC)  # every file against its pinned SHA-256, before it is loaded
        try:
            self.model = self.ls.Model(SPEC)
        except Exception as exc:  # noqa: BLE001
            raise self.ls.cannot_start(SPEC, exc) from exc
        return self.model

    def transcribe(self, msg):
        from freefall.audio.utterance import clean_transcript

        rate = msg.get("rate")
        if rate not in RATES:
            raise ValueError("Unsupported sample rate.")
        try:
            pcm = base64.b64decode(msg.get("audio") or "", validate=True)
        except (binascii.Error, ValueError, TypeError):
            raise ValueError("The recording could not be read.") from None
        if len(pcm) > rate * 2 * MAX_SECONDS:
            raise ValueError("The recording is longer than 60 seconds.")
        model = self.load()
        text = clean_transcript(model.transcribe(pcm, rate))
        emit("speech.text", text)

    def idle(self):
        """True after a while without an op: the process ends and frees the
        model's memory. The app starts it again for the next dictation."""
        return time.perf_counter() - self.used > IDLE_S


def handle(speech, msg):
    op = msg.get("op") if isinstance(msg, dict) else None
    try:
        if op == "status":
            speech.status()
        elif op == "download":
            speech.download()
        elif op == "remove":
            speech.remove()
        elif op == "prepare":
            # Best effort only. Never fetch missing files or begin a recording.
            # The user's warm/transcribe operations still surface any errors.
            if speech.ls.installed(SPEC):
                speech.load()
                emit("speech.prepared")
        elif op == "warm":
            speech.load()
            emit("speech.warm")
        elif op == "transcribe":
            speech.transcribe(msg)
        else:
            print("offline speech: unknown op " + repr(op)[:40], file=sys.stderr, flush=True)
    except (speech.ls.LocalSpeechError, ValueError) as exc:
        emit("speech.error", str(exc), op=op)
    except Exception as exc:  # noqa: BLE001 - one failed op never ends the helper
        print("offline speech: " + repr(exc)[:300], file=sys.stderr, flush=True)
        emit("speech.error", "Offline speech failed. Try again, or choose Windows speech in Settings.", op=op)


def leave():
    sys.stdout.flush()
    os._exit(0)


def serve(speech, lines, on_idle=leave):
    """Run ops from `lines` in order on one thread; return when `lines` ends."""
    jobs = queue.Queue()

    def work():
        while True:
            try:
                msg = jobs.get(timeout=30)
            except queue.Empty:
                if speech.idle():
                    on_idle()
                continue
            if msg is None:
                return
            speech.used = time.perf_counter()
            handle(speech, msg)
            speech.used = time.perf_counter()

    t = threading.Thread(target=work, name="offline-speech", daemon=True)
    t.start()
    for line in lines:
        try:
            msg = json.loads(line)
        except ValueError:
            print("offline speech: bad line", file=sys.stderr, flush=True)
            continue
        jobs.put(msg)
    jobs.put(None)
    return t


def main(argv=None):
    parser = argparse.ArgumentParser(prog="offline_speech")
    parser.add_argument("--models", required=True)
    args = parser.parse_args(argv)
    scrub_environment()
    speech = Speech(models_folder(args.models))
    # The engine is imported here, before this thread waits on stdin. The
    # first op (status) needs it anyway, and it then runs on the worker
    # thread while this one is inside a read of the pipe.
    with watched():
        speech.runtime_problem()
    serve(speech, sys.stdin)
    # End of stdin: the app is gone. Stop now, even mid-download; the next
    # download removes the partial file.
    leave()


if __name__ == "__main__":
    main()
