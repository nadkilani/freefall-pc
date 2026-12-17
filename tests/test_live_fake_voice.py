"""The fake live backend speaks: scripted voice, agent words and a barge-in
reach the client as a real model's would, with no microphone and no key."""

import asyncio
import json
import struct

import pytest

from freefall.config import Config
from freefall.live import fake as fake_live
from freefall.live.agent import voiced
from freefall.server.session import Session
from freefall.types import Frame

from test_live import jpeg, silence, tone

SPOKEN = [
    [
        ("audio_out", {"seconds": 0.2}),
        ("transcript_out", {"text": "On it."}),
        ("interrupted", {}),
        ("say", {"text": "Done."}),
    ]
]


class WS:
    def __init__(self):
        self.sent = []

    async def send(self, m):
        self.sent.append(m)


def session():
    # 300 ms: the clip below is followed by half a second of silence.
    s = Session(
        Config(provider="fake:scripted", decider="local", grounder="", live_provider="fake:spoken", live_silence_ms=300)
    )
    s.ws, s.local = WS(), False
    s.ring.push(Frame(jpeg(), 1280, 831, s.clock.now()))
    return s


async def utterance(s):
    for chunk in (tone(0.4), silence(0.5)):
        for i in range(0, len(chunk), 1920):
            s.media(bytes([2]) + b"\0" * 12 + chunk[i : i + 1920])
        await asyncio.sleep(0.02)


def events(sent, kind):
    return [json.loads(m)["data"] for m in sent if isinstance(m, str) and json.loads(m)["type"] == kind]


@pytest.fixture
def spoken(monkeypatch):
    monkeypatch.setitem(fake_live.SCRIPTS, "spoken", SPOKEN)


@pytest.mark.parametrize("speak", [True, False])
def test_a_scripted_reply_speaks_interrupts_and_acts(spoken, speak):
    async def run():
        s = session()
        await s.receive(json.dumps({"type": "live.start", "data": {"speak": speak}}))
        assert s.live.backend.model == "spoken"
        await utterance(s)
        for _ in range(200):
            if s.live.backend.results:
                break
            await asyncio.sleep(0.02)
        results = list(s.live.backend.results)
        await s.live_stop()
        return s.ws.sent, results

    sent, results = asyncio.run(run())
    voice = [m for m in sent if isinstance(m, bytes) and m[0] == 3]
    if speak:
        assert len(voice) == 1
        pcm = voice[0][13:]
        assert len(pcm) == 2 * 4800 and voiced(pcm)  # 0.2 s at 24 kHz
        assert struct.unpack_from(">BdI", voice[0])[0] == 3
    else:
        assert voice == []
    assert {"who": "agent", "active": False, "interrupted": True} in events(sent, "live.activity")
    assert any(t["role"] == "agent" and t["text"] == "On it." for t in events(sent, "live.transcript"))
    # Tool calls still run after the outputs, in script order.
    assert [n for n, _ in results] == ["say"]


def test_named_scripts_and_the_fixture_default():
    assert fake_live.create("", None).script == fake_live.FIXTURE_SCRIPT
    assert fake_live.create("fixture", None).script == fake_live.FIXTURE_SCRIPT
    assert fake_live.create("other", None, script=[[("say", {"text": "x"})]]).script == [[("say", {"text": "x"})]]
    assert len(fake_live.tone(0.1)) == 2 * 2400
