"""Setup check (#26): "Test model connection" sends one short text-only
message, only when asked, shares nothing, never starts the native client, and
never shows the key. pc/freefall_pc/features/setup_check.py."""
import sys

import pytest

from harness import script_client

posix = pytest.mark.skipif(sys.platform == "win32", reason="stand-in clients are POSIX scripts")
KEY = "sk-proj-SENTINELab12cd34ef56gh78ij90kl"


def recording_provider(tmp_path, error=None, reply="ok"):
    """A test feature: the model the ping reaches is a recording stand-in."""
    feature = tmp_path / "stand_in_model.py"
    feature.write_text(
        "import json\n"
        "import freefall.providers as providers\n"
        "from freefall.providers.base import ProviderError\n"
        f"LOG = {str(tmp_path / 'calls.jsonl')!r}\n"
        "class Model:\n"
        "    async def stream(self, messages, images=(), tools=(), max_tokens=800):\n"
        "        with open(LOG, 'a') as fh:\n"
        "            fh.write(json.dumps({'messages': [m.content for m in messages], 'images': len(images),\n"
        "                                 'max_tokens': max_tokens}) + '\\n')\n"
        f"        if {error!r}:\n"
        f"            raise ProviderError({error!r})\n"
        f"        yield {reply!r}\n"
        "providers.get_provider = lambda spec, cfg=None: Model()\n")
    return feature


def ping(bridge, tmp_path, **fields):
    marker = tmp_path / "client-started"
    client = script_client(tmp_path, f"open({str(marker)!r}, 'w').close()\n")
    req = dict(vendor="openai", model="gpt-4.1-mini", key=KEY, task="Check the model connection",
               setup_ping=True)
    req.update(fields)
    w = bridge.start(client=client, **req)
    return w, marker


@posix
def test_the_ping_is_text_only_and_shares_nothing(bridge, tmp_path):
    w, marker = ping(bridge, tmp_path, features=[recording_provider(tmp_path)])
    assert w.finish() == 0, w.events
    event = w.wait_kind("setup_ping")
    assert event["ok"] is True and event["text"].startswith("OpenAI answered in ")
    assert w.kinds()[-1] == "stopped"
    assert not marker.exists()  # the native client never started: nothing captured
    calls = [line for line in (tmp_path / "calls.jsonl").read_text().splitlines()]
    assert len(calls) == 1
    import json
    call = json.loads(calls[0])
    assert call["images"] == 0 and call["messages"] == ["Reply with the single word: ok"]
    assert call["max_tokens"] >= 512  # room for reasoning models
    assert "task_report" not in w.kinds()


@posix
@pytest.mark.parametrize("error, says", [
    (f"HTTP 401: Incorrect API key provided: {KEY}", "refused the key"),
    (f"HTTP 401: invalid key {KEY[:14]}****{KEY[-6:]}", "refused the key"),
    (f"HTTP 404: The model `gpt-4.1-mini` does not exist (key {KEY[3:20]})", "does not know this model name"),
    (f"HTTP 500: upstream said {KEY[5:30]}", "did not answer the check"),
])
def test_errors_never_show_the_key(bridge, tmp_path, error, says):
    w, marker = ping(bridge, tmp_path, features=[recording_provider(tmp_path, error=error)])
    assert w.finish() == 0, w.events
    event = w.wait_kind("setup_ping")
    assert event["ok"] is False and says in event["text"], event
    everything = "\n".join(e["text"] for e in w.events) + w.stderr
    for i in range(len(KEY) - 7):
        assert KEY[i:i + 8] not in everything, KEY[i:i + 8]
    assert not marker.exists()


def test_the_offline_demo_answers_without_network(bridge):
    w = bridge.start(task="Check the model connection", setup_ping=True)
    assert w.finish() == 0, w.events
    assert w.wait_kind("setup_ping")["ok"] is True


@pytest.mark.parametrize("fields", [
    dict(setup_ping="yes"),
    dict(setup_ping=True, vendor="controls", model="controls", app="notepad", identity="1-2"),
    dict(setup_ping=True, vendor="openai", model="m", key="k", app="notepad", identity="1-2"),
])
def test_the_ping_is_refused_with_an_app_or_bad_value(bridge, fields):
    w = bridge.start(**fields)
    assert w.finish() == 1
    assert w.kinds() == ["error"]


def test_scrub_key_removes_every_piece():
    from freefall_pc.features.setup_check import scrub_key
    assert scrub_key("x " + KEY + " y", KEY) == "x [key] y"
    assert KEY[4:16] not in scrub_key("echo " + KEY[4:16], KEY)
    assert scrub_key("nothing here", KEY) == "nothing here"
    assert scrub_key("short", "abc") == "short"


@posix
def test_the_ping_for_a_custom_server_needs_the_address_settings_shows(bridge, tmp_path):
    """SetupCheck.cs PingRequest: without base_url (what it sent before) the
    custom server test is refused before any model is asked; with the address
    and the key's address, the stand-in model answers."""
    old, _ = ping(bridge, tmp_path, vendor="openai-compatible", model="m", key="",
                  features=[recording_provider(tmp_path)])
    assert old.finish() == 1 and old.kinds() == ["error"], old.events
    url = "https://gw.example.com/v1"
    w, marker = ping(bridge, tmp_path, vendor="openai-compatible", model="m", base_url=url, key_for=url,
                     features=[recording_provider(tmp_path)])
    assert w.finish() == 0, w.events
    assert w.wait_kind("setup_ping")["ok"] is True
    assert not marker.exists()
