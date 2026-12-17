"""Part 4: barge-in. usage: barge.py <model> <runs>. The model counts to thirty aloud; the click clip is played over it."""

import asyncio, json, sys, time
from simlib import make, clip, scrub, GeminiLiveBackend

MODEL, RUNS = sys.argv[1], int(sys.argv[2])
STEP = 960 * 2


class Tap(GeminiLiveBackend):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.seen = []

    async def events(self):
        async for ev in super().events():
            self.seen.append(
                (
                    time.perf_counter(),
                    ev.kind,
                    len(ev.audio or b"") if ev.kind == "audio_out" else (ev.text or ev.name or ""),
                )
            )
            yield ev


async def run() -> dict:
    agent, sim, s, be = make(MODEL, backend_cls=Tap)
    out = {"model": MODEL, "errors": []}
    await agent.start()
    await asyncio.sleep(2.0)
    await agent.request_text(
        "Count from one to thirty aloud, slowly, one number at a time. Do not stop until you reach thirty."
    )
    t_req = time.perf_counter()
    while not any(k == "audio_out" for _, k, _ in be.seen) and time.perf_counter() - t_req < 8:
        agent.feed_audio(b"\0" * STEP)
        await asyncio.sleep(0.04)
    first_audio = next((t for t, k, _ in be.seen if k == "audio_out"), None)
    if first_audio is None:
        out["errors"].append("the model never started speaking")
        await agent.close()
        return out
    while time.perf_counter() - first_audio < 3.0:
        agent.feed_audio(b"\0" * STEP)
        await asyncio.sleep(0.04)
    pcm = clip("click_press_me.wav")
    clip_start = time.perf_counter()
    for i in range(0, len(pcm), STEP):
        agent.feed_audio(pcm[i : i + STEP])
        await asyncio.sleep(0.04)
    clip_end = time.perf_counter()
    while time.perf_counter() - clip_end < 9:
        agent.feed_audio(b"\0" * STEP)
        await asyncio.sleep(0.04)
    ev = be.seen
    audio_bytes_before = sum(n for t, k, n in ev if k == "audio_out" and t < clip_start)
    interrupted = [round(t - clip_end, 2) for t, k, _ in ev if k == "interrupted" and t > clip_start]
    tools = [(round(t - clip_end, 2), n) for t, k, n in ev if k == "tool_call" and t > clip_start]
    first_tool = tools[0][0] if tools else None
    # audio chunks that arrived after the clip started and before the tool call: the old reply still coming
    cut = clip_end + (first_tool if first_tool is not None else 9)
    old_audio = [t for t, k, _ in ev if k == "audio_out" and clip_start < t < cut]
    said_after = "".join(str(n) for t, k, n in ev if k == "transcript_out" and t > clip_end)
    said_before = "".join(str(n) for t, k, n in ev if k == "transcript_out" and t <= clip_start)
    t0c = s.clock.t0_mono
    acts = [a for a in sim.log if a["t"] + t0c > clip_start]
    out.update(
        reply_audio_before_clip_s=round(audio_bytes_before / 48000, 1),
        said_before=said_before[-60:],
        interrupted_after_clip_end_s=interrupted,
        interrupted_after_clip_start_s=[round(x + (clip_end - clip_start), 2) for x in interrupted],
        last_old_audio_after_clip_end_s=round(old_audio[-1] - clip_end, 2) if old_audio else None,
        tool_after_clip_end_s=first_tool,
        tools=tools,
        click_on=[a["on"] for a in acts],
        click_done_after_clip_end_s=round(acts[0]["t"] + t0c - clip_end, 2) if acts else None,
        said_after=said_after[:120],
        heard=agent.user_text,
        interrupts=agent.metrics.interrupts,
        repeats_skipped=agent.repeats_skipped,
    )
    out["errors"] += [scrub(e) for e in agent.metrics.errors]
    await agent.close()
    return out


for i in range(RUNS):
    try:
        r = asyncio.run(run())
    except Exception as exc:
        r = {"model": MODEL, "errors": ["run: " + scrub(repr(exc))[:300]]}
    print(scrub(json.dumps(r, default=str)), flush=True)
    time.sleep(2)
