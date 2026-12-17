"""#20: the decision model, model speed and the pointer server.

End to end: the task's model and the decision model are a mock server on
127.0.0.1 (mock_model.py) reached as Ollama at a custom loopback address, and
the native client runs its fake backends."""
import json
import os
import sys

import pytest

from freefall_pc import hooks, request, worker
from harness import script_client
from mock_model import MockModel

posix = pytest.mark.skipif(sys.platform == "win32", reason="script clients are POSIX")
APP = dict(app="notepad", identity="4312-1")


def fake_client(bridge, tmp_path):
    """The real native client with its fake backends, for a task with a model."""
    return script_client(tmp_path, f"os.execv({str(bridge.client)!r}, [{str(bridge.client)!r}] + sys.argv[1:] + ['--fake'])\n")


def configure(**fields):
    req = dict(vendor="openai", model="gpt-4.1-mini", key="sk-task", task="Open the menu", context="",
               instructions="", desktop=True, mode="dry-run", app="", identity="", approved=True)
    req.update(fields)
    hooks.load_features()
    return request.configure(req)


# ------------------------------------------------------------------ policy
def test_the_default_follows_the_original_on_the_keys_the_task_already_carries():
    # The original's defaults: OpenAI Decisions checks steps, Gemini grounds `find`.
    assert configure().decider == "floored:openai:gpt-6-luna"  # the task's OpenAI key
    assert configure().grounder == ""
    gemini = configure(vendor="gemini", model="gemini-3.1-flash-lite", key="g")
    assert gemini.decider == "local"
    assert gemini.grounder == "gemini-computer-use:gemini-3.5-flash-lite"
    # Live's key counts the same way: Gemini Live gives the grounder, OpenAI Realtime the decider.
    live = configure(vendor="ollama", model="m", key="", live={"provider": "gemini-live"}, live_key="g", task="")
    assert (live.decider, live.grounder) == ("local", "gemini-computer-use:gemini-3.5-flash-lite")
    live = configure(vendor="ollama", model="m", key="", live={"provider": "openai-realtime"}, live_key="o", task="")
    assert (live.decider, live.grounder) == ("floored:openai:gpt-6-luna", "")
    # No key for either service: the offline check, no grounder.
    local = configure(vendor="ollama", model="m", key="")
    assert (local.decider, local.grounder) == ("local", "")


def test_the_persons_choice_wins():
    assert configure(decider="local").decider == "local"
    assert configure(decider="structured:openai:gpt-4.1-mini").decider == "floored:structured:openai:gpt-4.1-mini"
    assert configure(vendor="fake", model="demo", key="", approved=False).decider == "local"


@pytest.mark.parametrize("spec", ["structured:openai:gpt-4.1-mini", "openai:gpt-6-luna",
                                  "structured:ollama:qwen3-vl:8b", "structured:lmstudio:m"])
def test_a_decision_model_never_lowers_the_offline_floor(spec):
    assert configure(decider=spec).decider == "floored:" + spec


def test_a_second_service_needs_its_own_saved_key():
    with pytest.raises(ValueError, match="key"):
        configure(decider="structured:anthropic:claude-haiku-5-5")
    cfg = configure(decider="structured:anthropic:claude-haiku-5-5", decider_key="sk-ant")
    assert cfg.decider == "floored:structured:anthropic:claude-haiku-5-5"
    # The task's own service reuses its key; a key sent anyway is refused.
    with pytest.raises(ValueError):
        configure(decider="structured:openai:gpt-4.1-mini", decider_key="sk-other")
    with pytest.raises(ValueError):
        configure(decider="local", decider_key="sk-other")


@pytest.mark.parametrize("spec", ["structured:fake:demo", "structured:openai-compatible:m", "openai:gpt-5",
                                  "jev:x", "floored:local", "structured:openai:", " local", "nemotron",
                                  "structured:chatgpt:default", 3])
def test_unknown_decision_models_are_refused(spec):
    with pytest.raises(ValueError):
        configure(decider=spec, decider_key="k")


def test_a_decision_model_on_this_pc_must_stay_on_this_pc():
    with pytest.raises(ValueError, match="127.0.0.1"):
        configure(vendor="ollama", model="m", key="", base_url="https://gpu.example.com/v1",
                  decider="structured:ollama:m")
    assert configure(vendor="ollama", model="m", key="", base_url="http://127.0.0.1:9000/v1",
                     decider="structured:ollama:m").decider == "floored:structured:ollama:m"


def test_demo_and_local_commands_keep_the_offline_check():
    cfg = configure(vendor="fake", model="demo", key="", decider="structured:openai:gpt-4.1-mini", decider_key="k")
    assert cfg.decider == "local"


def test_model_speed_is_its_own_setting():
    assert configure().effort == ""
    assert configure(model_speed="default").effort == ""
    fast = configure(model_speed="fast")
    assert fast.effort == "low"
    # Speed changes how the model thinks, not how Freefall acts (the time limit
    # feature sets the turn and time budget the same way for both).
    base = configure()
    for name in ("max_turns", "max_seconds", "app_response_timeout_s", "fps", "confirmations", "risk_threshold"):
        assert getattr(fast, name) == getattr(base, name), name
    with pytest.raises(ValueError):
        configure(model_speed="ludicrous")


@pytest.mark.parametrize("url", ["wss://pointer.example.com/ws", "ws://127.0.0.1:8770/ws", "ws://localhost:8770/ws"])
def test_pointer_server_loopback_or_tls(url):
    cfg = configure(pointer_url=url, **APP)
    assert cfg.pointer == "dexter:" + url and cfg.dexter_allow_cleartext is False


@pytest.mark.parametrize("url", ["ws://192.168.1.4:8770/ws", "ws://pointer.example.com/ws", "http://127.0.0.1/ws",
                                 "wss://user:pw@host/ws", "wss://host/ws?key=abc", "", "wss://"])
def test_cleartext_or_unsafe_pointer_addresses_are_refused(url):
    with pytest.raises(ValueError):
        configure(pointer_url=url, **APP)


def test_the_pointer_only_sees_the_one_shared_app():
    assert configure(pointer_url="wss://p.example.com/ws").pointer == ""  # primary screen: never


def test_receivers_name_every_extra_host():
    from freefall_pc.features import decisions

    req = dict(vendor="openai", decider="structured:anthropic:claude-haiku-5-5", pointer_url="wss://p.example.com/ws",
               app="notepad")
    assert decisions.receivers(req) == ["api.anthropic.com", "p.example.com"]
    assert decisions.receivers(dict(vendor="openai", decider="local")) == []
    assert decisions.receivers(dict(vendor="openai", key="k")) == ["api.openai.com"]  # the default decider
    assert decisions.receivers(dict(vendor="gemini", key="k")) == ["generativelanguage.googleapis.com"]


def test_the_decision_key_goes_to_the_brain_only():
    ctx = type("Ctx", (), {})()
    ctx.request = dict(vendor="openai", decider="structured:anthropic:claude-haiku-5-5", decider_key=" sk-ant ")
    ctx.state = {}
    from freefall_pc.features import decisions

    decisions.decider_key(ctx)
    assert worker.brain_keys(ctx) == {"ANTHROPIC_API_KEY": "sk-ant"}
    ctx.state["brain_keys"] = {"FREEFALL_PROVIDER": "x"}
    with pytest.raises(ValueError):
        worker.brain_keys(ctx)
    ctx.state["brain_keys"] = {"PATH": "/tmp"}
    with pytest.raises(ValueError):
        worker.brain_keys(ctx)


# ------------------------------------------------------------- end to end
@posix
def test_done_is_checked_by_the_decision_model(bridge, tmp_path):
    with MockModel(plan=['done "It is saved in Documents"'], done=0.95) as m:
        w = bridge.start(client=fake_client(bridge, tmp_path), vendor="ollama", model="m", key="",
                         base_url=m.url, decider="structured:ollama:judge", task="Find where this document is saved")
        assert w.finish() == 0, (w.events, w.stderr)
        assert "done" in w.kinds()
        asked = m.decisions()
        assert asked, "the decision model was never asked"
        assert any("step_done" in json.dumps(r["body"]) for r in asked)
        assert all(r["body"]["model"] == "judge" for r in asked)
        assert all(r["body"]["model"] == "m" for r in m.plans())


@posix
def test_the_offline_check_sends_no_decision_request(bridge, tmp_path):
    with MockModel(plan=['done "It is saved in Documents"']) as m:
        w = bridge.start(client=fake_client(bridge, tmp_path), vendor="ollama", model="m", key="", base_url=m.url)
        assert w.finish() == 0, (w.events, w.stderr)
        assert m.plans() and not m.decisions()


@posix
def test_a_done_the_decision_model_rejects_is_not_shown_as_finished(bridge, tmp_path):
    with MockModel(plan=['done "It is saved in Documents"'], done=0.05) as m:
        w = bridge.start(client=fake_client(bridge, tmp_path), vendor="ollama", model="m", key="",
                         base_url=m.url, decider="structured:ollama:judge", task="Find where this document is saved")
        w.finish()
        assert any("without verification" in t for t in w.texts("error")), w.events
    # The offline check answers 0.5 to every "is it done?": it never rejects one.
    with MockModel(plan=['done "It is saved in Documents"']) as m:
        w = bridge.start(client=fake_client(bridge, tmp_path), vendor="ollama", model="m", key="", base_url=m.url,
                         task="Find where this document is saved")
        assert w.finish() == 0
        assert not w.texts("error")


@posix
def test_the_native_client_never_gets_the_decision_key(bridge, tmp_path):
    seen = tmp_path / "client.json"
    client = script_client(tmp_path, f"json.dump(dict(os.environ), open({str(seen)!r}, 'w'))\n")
    w = bridge.start(client=client, vendor="openai", model="gpt-4.1-mini", key="sk-task",
                     decider="structured:anthropic:claude-haiku-5-5", decider_key="sk-decider")
    assert w.finish() == 0, w.events
    env = json.loads(seen.read_text())
    assert "sk-decider" not in json.dumps(env) and "sk-task" not in json.dumps(env)
    assert {"OPENAI_API_KEY", "ANTHROPIC_API_KEY"} <= set(w.ended()["env"])
