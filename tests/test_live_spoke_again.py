"""An act that arrives while the user has started talking again after a pause
is not run: the service ended the turn at a pause inside a sentence. With
400 ms of end-of-speech silence, "Click Export as PDF. [0.6 s] Wait, click
Export as CSV." got its PDF click 0.65 s into the second half in 7 of 8 tries
against gemini-live-1. The model is told once the user stops, and then acts on
everything they said.

The microphone is fed here as the client feeds it: 40 ms chunks of PCM16 at
24 kHz through the agent's own audio pump."""

import asyncio
import math
import struct
import time
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

from freefall.capture.ring import FrameRing
from freefall.clock import SessionClock
from freefall.live import agent as live_agent
from freefall.live.agent import ACT_DONE, SPOKE_AGAIN, LiveAgent
from freefall.live.base import LiveEvent
from freefall.live.fake import FakeLiveBackend
from freefall.live.gemini import GeminiLiveBackend
from freefall.types import Frame

CHUNK_S = 0.04
SAMPLES = int(24000 * CHUNK_S)
VOICE = struct.pack(f"<{SAMPLES}h", *(int(6000 * math.sin(i / 7)) for i in range(SAMPLES)))
QUIET = b"\0\0" * SAMPLES


def agent(silence_ms=None, duplex=False):
    act = AsyncMock(side_effect=lambda lines: [f"{lines[0]} (ok)"])

    @contextmanager
    def live_turn():
        yield True

    ring = FrameRing()
    clock = SessionClock()
    ring.push(Frame(b"jpeg", 100, 100, clock.now()))
    session = SimpleNamespace(ring=ring, clock=clock, live_act=act, live_turn=live_turn, emit=AsyncMock())
    backend = FakeLiveBackend()
    if silence_ms is not None:
        backend.silence_ms = silence_ms  # what the service was told, as GeminiLiveBackend keeps it
    if duplex:
        backend.full_duplex = True
    a = LiveAgent(session, backend, None, None)
    a._resolve_line = AsyncMock(side_effect=lambda line: (line, None))
    return a, act


async def mic(a, *parts):
    """Feed (chunk, seconds) parts in real time through the audio pump. Each
    chunk has its own due time: a 40 ms sleep lasts up to 56 ms on Windows, so
    chunks fed one sleep after another fell behind the test's clock."""
    loop = asyncio.get_running_loop()
    pump = asyncio.create_task(a._audio())
    due = loop.time()
    try:
        for chunk, seconds in parts:
            for _ in range(round(seconds / CHUNK_S)):
                a.feed_audio(chunk)
                due += CHUNK_S
                await asyncio.sleep(max(0.0, due - loop.time()))
    finally:
        a.audio_q.put_nowait(None)
        await pump


def test_an_act_that_arrives_while_the_user_talks_again_waits_for_them_and_does_not_run():
    a, act = agent()

    async def run():
        talk = asyncio.create_task(mic(a, (VOICE, 1.0), (QUIET, 0.6), (VOICE, 0.8), (QUIET, 0.6)))
        await asyncio.sleep(1.0 + 0.6 + 0.3)  # 0.3 s into the second half
        t0 = time.perf_counter()
        out = await a.tool_act(['click @"Export as PDF"'])
        held = time.perf_counter() - t0
        await talk
        return out, held

    out, held = asyncio.run(run())
    assert out == {"ok": False, "done": [], "error": SPOKE_AGAIN}
    assert act.await_count == 0, "PDF was never clicked"
    assert 0.4 <= held < 1.5, f"answered once the user stopped ({held:.2f} s)"
    assert a.spoke_again == 1 and any("spoke_again" in e for e in a.trace)
    assert "everything they said" in SPOKE_AGAIN


def test_after_the_user_stops_the_next_act_runs():
    a, act = agent()

    async def run():
        await mic(a, (VOICE, 0.8), (QUIET, 0.5))
        return await a.tool_act(['click @"Export as CSV"'])

    t0 = time.perf_counter()
    out = asyncio.run(run())
    assert out["note"] == ACT_DONE and act.await_count == 1
    assert time.perf_counter() - t0 < 1.6, "no wait when the user is quiet"


def test_steady_noise_above_the_threshold_holds_nothing(monkeypatch):
    monkeypatch.setattr(live_agent, "SPOKE_AGAIN_WITHIN_S", 0.6)  # the run is older than this

    a, act = agent()

    async def run():
        noise = asyncio.create_task(mic(a, (VOICE, 0.4), (QUIET, 0.4), (VOICE, 1.2)))
        await asyncio.sleep(0.4 + 0.4 + 0.9)
        out = await a.tool_act(['click @"Save"'])
        await noise
        return out

    assert asyncio.run(run())["note"] == ACT_DONE and act.await_count == 1


def test_a_single_click_on_the_desk_holds_nothing():
    a, act = agent()

    async def run():
        sound = asyncio.create_task(mic(a, (VOICE, 0.6), (QUIET, 0.4), (VOICE, CHUNK_S), (QUIET, 0.5)))
        await asyncio.sleep(0.6 + 0.4 + CHUNK_S + 0.05)
        out = await a.tool_act(['click @"Save"'])
        await sound
        return out

    assert asyncio.run(run())["note"] == ACT_DONE and act.await_count == 1


def test_the_agents_own_voice_heard_back_holds_nothing():
    a, act = agent()

    async def run():
        a.playing_until = a.s.clock.now() + 2.0  # the agent is speaking
        echo = asyncio.create_task(mic(a, (VOICE, 0.4), (QUIET, 0.3), (VOICE, 0.8)))
        await asyncio.sleep(0.4 + 0.3 + 0.3)
        out = await a.tool_act(['click @"Save"'])
        await echo
        return out

    assert asyncio.run(run())["note"] == ACT_DONE and act.await_count == 1


def test_the_request_itself_still_arriving_holds_nothing():
    """No earlier words before a pause: the voice still coming in is the
    request the act answers (the desktop app's test sends it faster than real
    time), not the user talking again."""
    a, act = agent()

    async def run():
        talk = asyncio.create_task(mic(a, (QUIET, 0.2), (VOICE, 1.2)))
        await asyncio.sleep(0.2 + 0.9)
        out = await a.tool_act(["press enter"])
        await talk
        return out

    assert asyncio.run(run())["note"] == ACT_DONE and act.await_count == 1


# The quiet floor (SETTLE_EXTRA_S): at 400 ms the act waits for 0.7 s of quiet.


def test_an_act_inside_the_pause_waits_and_is_held_when_the_user_goes_on():
    # Gemini ended the turn 0.4 s into a 0.6 s pause and clicked PDF before
    # the second half began.
    a, act = agent(silence_ms=400)

    async def run():
        talk = asyncio.create_task(mic(a, (VOICE, 1.0), (QUIET, 0.6), (VOICE, 0.8), (QUIET, 0.6)))
        await asyncio.sleep(1.0 + 0.45)  # inside the pause
        out = await a.tool_act(['click @"Export as PDF"'])
        await talk
        return out

    assert asyncio.run(run()) == {"ok": False, "done": [], "error": SPOKE_AGAIN}
    assert act.await_count == 0 and a.spoke_again == 1


def test_a_second_half_that_starts_just_before_the_quiet_is_over_still_holds():
    # 0.65 s of pause against 0.7 s of floor: the voice is 0.05 s old when the
    # floor ends, too new to tell from a click, so the act waits to see.
    a, act = agent(silence_ms=400)

    async def run():
        talk = asyncio.create_task(mic(a, (VOICE, 1.0), (QUIET, 0.64), (VOICE, 0.8), (QUIET, 0.6)))
        await asyncio.sleep(1.0 + 0.45)
        out = await a.tool_act(['click @"Export as PDF"'])
        await talk
        return out

    assert asyncio.run(run())["error"] == SPOKE_AGAIN and act.await_count == 0


def test_an_act_inside_the_pause_runs_once_the_quiet_is_long_enough():
    a, act = agent(silence_ms=400)

    async def run():
        talk = asyncio.create_task(mic(a, (VOICE, 1.0), (QUIET, 1.5)))
        await asyncio.sleep(1.0 + 0.4)
        t0 = time.perf_counter()
        out = await a.tool_act(['click @"Export as CSV"'])
        waited = time.perf_counter() - t0
        await talk
        return out, waited

    out, waited = asyncio.run(run())
    assert out["note"] == ACT_DONE and act.await_count == 1
    assert 0.15 <= waited < 0.6, f"waited until 0.7 s of quiet ({waited:.2f} s)"
    assert a.settled == 1 and any("settled_ms" in e for e in a.trace)


def test_no_quiet_floor_after_long_quiet_voice_still_going_or_a_reply_already_playing():
    async def act_after(a, parts, at):
        talk = asyncio.create_task(mic(a, *parts))
        await asyncio.sleep(at)
        t0 = time.perf_counter()
        out = await a.tool_act(['click @"Save"'])
        waited = time.perf_counter() - t0
        await talk
        return out, waited

    cases = {
        "quiet for 0.8 s": (agent(silence_ms=400), [(VOICE, 0.6), (QUIET, 1.0)], 0.6 + 0.8, None),
        "voice still going": (agent(silence_ms=400), [(VOICE, 1.2)], 0.9, None),
        "reply playing": (agent(silence_ms=400), [(VOICE, 0.6), (QUIET, 1.0)], 0.6 + 0.4, 2.0),
        "silence not known": (agent(), [(VOICE, 0.6), (QUIET, 1.0)], 0.6 + 0.4, None),
        "model decides turns": (agent(silence_ms=400, duplex=True), [(VOICE, 0.6), (QUIET, 1.0)], 0.6 + 0.4, None),
    }
    for name, ((a, act), parts, at, playing) in cases.items():
        if playing:
            a.playing_until = a.s.clock.now() + playing
        out, waited = asyncio.run(act_after(a, parts, at))
        assert out["note"] == ACT_DONE and act.await_count == 1, name
        assert waited < 0.1 and a.settled == 0, f"{name}: waited {waited:.2f} s"


def test_the_model_that_decides_turns_itself_is_never_held():
    a, act = agent(silence_ms=400, duplex=True)

    async def run():
        talk = asyncio.create_task(mic(a, (VOICE, 1.0), (QUIET, 0.6), (VOICE, 0.8), (QUIET, 0.4)))
        await asyncio.sleep(1.0 + 0.6 + 0.3)
        out = await a.tool_act(['click @"Export as PDF"'])
        await talk
        return out

    assert asyncio.run(run())["note"] == ACT_DONE and act.await_count == 1


def test_gemini_live_keeps_the_silence_it_was_told_and_the_floor_follows_it():
    assert GeminiLiveBackend(api_key="k", silence_ms=400).silence_ms == 400

    def floor(ms):
        return LiveAgent(
            SimpleNamespace(ring=FrameRing(), clock=SessionClock()),
            GeminiLiveBackend(api_key="k", silence_ms=ms),
            None,
            None,
        ).settle_s

    # Quick 0.6 s, Balanced 0.7 s; 700 and Patient wait that long already.
    assert [round(floor(ms), 3) for ms in (300, 400, 700, 1200)] == [0.6, 0.7, 0.7, 0.7]
    assert floor(None) == 0


# The agent's voice waits for the same quiet as an act (the voice note under
# SETTLE_MAX_S): a reply begun inside a pause talks over the rest of the
# request, and with speakers the app holds the microphone while it plays.
REPLY = b"\1\0" * 2400  # 0.05 s of the agent's voice at 24 kHz


def speaking(silence_ms=400, duplex=False):
    a, act = agent(silence_ms=silence_ms, duplex=duplex)
    a.speak = True
    heard = []

    async def emit_media(_kind, pcm):
        heard.append((a.s.clock.now(), pcm))

    a.s.emit_media = emit_media
    return a, heard


async def reply(a, chunks=4):
    for _ in range(chunks):
        await a._on_event(LiveEvent("audio_out", audio=REPLY))
        await asyncio.sleep(0.01)


def test_a_reply_inside_the_pause_waits_for_the_quiet_then_plays_whole_and_in_order():
    a, heard = speaking(silence_ms=400)

    async def run():
        talk = asyncio.create_task(mic(a, (VOICE, 1.0), (QUIET, 1.5)))
        await asyncio.sleep(1.0 + 0.4)
        t0 = a.s.clock.now()
        await reply(a)
        assert heard == []
        await talk
        return t0

    t0 = asyncio.run(run())
    assert [pcm for _, pcm in heard] == [REPLY] * 4
    first = heard[0][0] - t0
    assert 0.15 <= first < 0.5, f"played after 0.7 s of quiet ({first:.2f} s after it came)"
    assert a.voice_held == 1 and a.voice_dropped == 0 and a.playing_until > t0


def test_a_held_reply_is_dropped_when_the_service_hears_the_user_again():
    for drop in (LiveEvent("activity", active=True), LiveEvent("interrupted")):
        a, heard = speaking(silence_ms=400)

        async def run(a, drop):
            talk = asyncio.create_task(mic(a, (VOICE, 1.0), (QUIET, 0.6), (VOICE, 0.8), (QUIET, 1.0)))
            await asyncio.sleep(1.0 + 0.45)
            await reply(a)
            await asyncio.sleep(0.4)  # the user is talking again
            await a._on_event(drop)
            await talk

        asyncio.run(run(a, drop))
        assert heard == [] and a.voice_dropped == 1, drop.kind
        assert any("voice_dropped" in e for e in a.trace)


def test_voice_heard_here_makes_a_held_reply_wait_but_never_loses_it():
    # A cough the service does not take for a turn: the reply plays after it.
    a, heard = speaking(silence_ms=400)

    async def run():
        talk = asyncio.create_task(mic(a, (VOICE, 1.0), (QUIET, 0.6), (VOICE, 0.4), (QUIET, 1.5)))
        await asyncio.sleep(1.0 + 0.45)
        await reply(a)
        await talk
        return a.s.clock.now()

    asyncio.run(run())
    assert len(heard) == 4 and a.voice_dropped == 0
    # not before 0.7 s of quiet after the second run of voice (it ends 2.0 s in)
    assert heard[0][0] >= a._voice_run_t + 0.4 + 0.6


def test_no_wait_for_a_reply_after_long_quiet_one_already_playing_or_a_model_that_decides_turns():
    cases = {
        "quiet for 0.8 s": (speaking(400), 0.8, False),
        "silence not known": (speaking(None), 0.4, False),
        "model decides turns": (speaking(400, duplex=True), 0.4, False),
        "a reply already playing": (speaking(400), 0.4, True),
    }
    for name, ((a, heard), quiet, playing) in cases.items():

        async def run(a, quiet, playing):
            talk = asyncio.create_task(mic(a, (VOICE, 0.6), (QUIET, 1.2)))
            await asyncio.sleep(0.6 + quiet)
            if playing:
                a.playing_until = a.s.clock.now() + 1.0
            t0 = a.s.clock.now()
            await reply(a, chunks=1)
            await talk
            return t0

        t0 = asyncio.run(run(a, quiet, playing))
        assert len(heard) == 1 and heard[0][0] - t0 < 0.05 and a.voice_held == 0, name


def test_a_reply_that_comes_while_the_user_talks_again_waits_until_they_stop():
    a, heard = speaking(silence_ms=400)

    async def run():
        talk = asyncio.create_task(mic(a, (VOICE, 1.0), (QUIET, 0.6), (VOICE, 0.8), (QUIET, 1.2)))
        await asyncio.sleep(1.0 + 0.6 + 0.3)  # 0.3 s into the second half
        await reply(a, chunks=1)
        await talk

    asyncio.run(run())
    assert len(heard) == 1 and heard[0][0] >= a.last_voice_t + 0.6


def test_voice_going_on_that_is_not_talking_again_holds_no_reply():
    # Voice heard just now, with no words before a pause (steady noise, or a
    # request the service ended early): no reason to wait.
    a, heard = speaking(silence_ms=400)

    async def run():
        talk = asyncio.create_task(mic(a, (VOICE, 0.6), (QUIET, 0.4), (VOICE, 2.0)))
        await asyncio.sleep(0.6 + 0.4 + 0.5)
        a._voice_before_t = -1e9  # nothing said before this run of voice
        t0 = a.s.clock.now()
        await reply(a, chunks=1)
        await talk
        return t0

    t0 = asyncio.run(run())
    assert len(heard) == 1 and heard[0][0] - t0 < 0.05


def test_a_held_reply_never_plays_after_stop():
    # The stop button and the Live `task stop` tool run Session.stop, which
    # calls cancel_tools: a reply held for the pause must not start after it.
    a, heard = speaking(silence_ms=400)

    async def run():
        talk = asyncio.create_task(mic(a, (VOICE, 1.0), (QUIET, 1.5)))
        await asyncio.sleep(1.0 + 0.4)
        await reply(a)
        a.cancel_tools()
        await talk

    asyncio.run(run())
    assert heard == [] and a._voice_gate is None


def test_held_voice_that_fails_to_send_is_not_played_late_before_the_next_reply():
    a, heard = speaking(silence_ms=400)
    later = b"\2\0" * 2400
    failing = True

    async def emit_media(_kind, pcm):
        if failing:
            raise ConnectionError("the app is gone")
        heard.append((a.s.clock.now(), pcm))

    a.s.emit_media = emit_media

    async def run():
        nonlocal failing
        talk = asyncio.create_task(mic(a, (VOICE, 0.6), (QUIET, 1.0)))
        await asyncio.sleep(0.6 + 0.4)
        await reply(a)  # held, then sending it fails
        await talk
        assert heard == [] and a.voice_held == 1
        failing = False
        talk = asyncio.create_task(mic(a, (VOICE, 0.6), (QUIET, 1.0)))
        await asyncio.sleep(0.6 + 0.4)
        for _ in range(4):  # the next reply, held for its own pause
            await a._on_event(LiveEvent("audio_out", audio=later))
        await talk

    asyncio.run(run())
    assert [pcm for _, pcm in heard] == [later] * 4
    assert any("ConnectionError" in e for e in a.metrics.errors)
