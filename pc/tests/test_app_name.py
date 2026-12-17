"""The engine's old name never reaches the app as its own words.

The engine under this app still says Freefall in a few messages it writes for
people. freefall_pc.events turns those words into Jump Master on the way to
the app, for prose kinds only, and leaves commands, paths and the person's own
words exactly as they were.
"""
import json

from freefall_pc import events
from freefall_pc.features import offline_speech


def lines(capsys):
    return [json.loads(l) for l in capsys.readouterr().out.splitlines() if l.strip()]


def test_app_words_replaces_the_old_name_whole_words_only():
    assert events.app_words("Freefall PC's Settings") == "Jump Master's Settings"
    assert events.app_words("which Freefall does not allow") == "which Jump Master does not allow"
    assert events.app_words("Freefall.") == "Jump Master."
    # Case-sensitive and word-bounded: paths, packages and longer words stay.
    for same in ("~/.freefall/config.toml", "freefall-windows.exe", "FreefallPC", "Freefalls",
                 "FREEFALL_PYTHON", "freefall_status"):
        assert events.app_words(same) == same
    assert events.app_words(None) is None


def test_prose_kinds_are_renamed_and_verbatim_kinds_are_not(capsys):
    events.report("reply", "Freefall opened the file.")
    events.report("error", "Codex started a step, which Freefall does not allow")
    events.report("summary", "Freefall PC clicked Save.")
    events.report("step", 'type "hello from Freefall"')
    events.report("point", "Freefall button", x=1, y=2)
    events.report("live_text", "Freefall")
    events.report("task_report", "Freefall engine: 1.0")
    out = lines(capsys)
    assert [o["text"] for o in out] == [
        "Jump Master opened the file.",
        "Codex started a step, which Jump Master does not allow",
        "Jump Master clicked Save.",
        'type "hello from Freefall"',
        "Freefall button",
        "Freefall",
        "Freefall engine: 1.0",
    ]


def test_error_fields_on_other_kinds_are_renamed(capsys):
    events.report("live_state", "", on=False, error="Freefall could not connect.", provider="Freefall")
    (out,) = lines(capsys)
    assert out["error"] == "Jump Master could not connect." and out["provider"] == "Freefall"


def test_offline_speech_renames_its_messages_but_never_what_was_heard(capsys):
    offline_speech.emit("speech.error", "Reinstall Freefall PC.")
    offline_speech.emit("speech.text", "open Freefall")
    out = lines(capsys)
    assert out[0]["text"] == "Reinstall Jump Master." and out[1]["text"] == "open Freefall"


def test_the_worker_asks_the_engine_for_its_own_name():
    from freefall_pc.request import core_config
    cfg = core_config({"vendor": "fake", "model": "demo", "mode": "dry-run", "task": "hello"})
    assert cfg.assistant_name == "Jump Master"
