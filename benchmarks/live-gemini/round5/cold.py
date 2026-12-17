"""Part 3: cold start. usage: cold.py <model> <fast|realtime> <runs>
fast: audio is fed to the agent from the instant start() is called; what queued while the socket connected is flushed at once.
realtime: the same audio is held until the session is up, then fed at real-time pace."""

import asyncio, json, sys, time
from simlib import make, clip, scrub

MODEL, MODE, RUNS = sys.argv[1], sys.argv[2], int(sys.argv[3])
STEP = 960 * 2


async def run() -> dict:
    agent, sim, s, be = make(MODEL)
    pcm = clip("click_press_me.wav")
    chunks = [pcm[i : i + STEP] for i in range(0, len(pcm), STEP)]
    out = {"model": MODEL, "mode": MODE, "clip_s": round(len(pcm) / 48000, 3), "errors": []}
    t0 = time.perf_counter()
    start = asyncio.create_task(agent.start())
    up = {}
    start.add_done_callback(lambda _: up.setdefault("t", time.perf_counter()))
    sent_end = None
    if MODE == "fast":
        for c in chunks:  # the person speaks at once, in real time
            agent.feed_audio(c)
            await asyncio.sleep(0.04)
        sent_end = time.perf_counter()
    try:
        await start
    except Exception as exc:
        out["errors"].append("start: " + scrub(exc))
        return out
    out["connect_s"] = round(up["t"] - t0, 3)  # start() returns when setup is complete (may be mid-clip)
    if MODE == "realtime":
        for c in chunks:
            agent.feed_audio(c)
            await asyncio.sleep(0.04)
        sent_end = time.perf_counter()
    out["audio_all_fed_s"] = round(sent_end - t0, 3)
    deadline = time.perf_counter() + 9
    while time.perf_counter() < deadline:
        agent.feed_audio(b"\0" * STEP)
        await asyncio.sleep(0.04)
        if sim.log and not agent.tasks and time.perf_counter() - sent_end > 4:
            break
    t0_clock = t0 - s.clock.t0_mono  # t0 on the session clock
    first = sim.log[0] if sim.log else None
    out.update(
        heard=agent.user_text,
        calls=[
            (round(c["t"] - t0_clock, 2), c["name"], c["args"].get("lines", c["args"]), c["ok"])
            for c in agent.metrics.tool_calls
        ],
        click_on=None if first is None else first["on"],
        start_to_click_s=None if first is None else round(first["t"] - t0_clock, 3),
        clip_end_to_click_s=None if first is None else round(first["t"] - t0_clock - out["clip_s"], 3),
        presses=sim.presses,
        lists_sent=agent.metrics.lists_sent,
        list_t=next((round(e["t"] - t0_clock, 2) for e in agent.trace if "screen_list" in e), None),
        rows=[q.row() for q in agent.metrics.requests],
        said=agent.agent_text,
    )
    out["errors"] += [scrub(e) for e in agent.metrics.errors]
    await agent.close()
    return out


for i in range(RUNS):
    try:
        r = asyncio.run(run())
    except Exception as exc:
        r = {"model": MODEL, "mode": MODE, "errors": ["run: " + scrub(repr(exc))[:300]]}
    print(scrub(json.dumps(r, default=str)), flush=True)
    time.sleep(2)
