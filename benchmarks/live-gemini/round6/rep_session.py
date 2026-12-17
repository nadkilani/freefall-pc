"""Round six: repeated requests in one session. usage: rep_session.py <label> <plan>
plan: ten      -> "Click the Press me button." ten times, 20 to 30 s apart
      three    -> "Click the Press me button three times." once (expect 3 presses)
      again    -> "Click the Press me button." then 5 s later "Again." (expect 2 presses)
The agent variant comes from FF_VARIANT (w, e, g), the sim's status text element from SIM_STATUS."""
import asyncio, json, os, random, sys
from simlib import make, clip, scrub

LABEL, PLAN = sys.argv[1], sys.argv[2]
SEED = int(sys.argv[3]) if len(sys.argv) > 3 else 6
STEP = 960 * 2


async def main():
    agent, sim, s, be = make("gemini-live-1", agent_kw={"idle_gap_s": 1.0})
    clock = s.clock
    await agent.start()
    speaking = {"on": False}
    reqs = []

    async def frames():
        n = 0
        while True:
            await asyncio.sleep(1.0)
            n += 1
            sim.tick = f"  {n // 60:02d}:{n % 60:02d}"
            sim.push()

    async def say(name):
        speaking["on"] = True
        pcm = clip(name)
        r = {"clip": name, "start": round(clock.now(), 3), "acts_before": len(sim.log)}
        for i in range(0, len(pcm), STEP):
            agent.feed_audio(pcm[i : i + STEP])
            await asyncio.sleep(0.04)
        r["end"] = round(clock.now(), 3)
        reqs.append(r)
        speaking["on"] = False

    async def mic():
        while True:
            if not speaking["on"]:
                agent.feed_audio(b"\0" * STEP)
            await asyncio.sleep(0.04)

    tasks = [asyncio.create_task(frames()), asyncio.create_task(mic())]
    rng = random.Random(SEED)
    await asyncio.sleep(8)
    if PLAN == "ten":
        for i in range(10):
            await say("click_press_me.wav")
            await asyncio.sleep(rng.uniform(20, 30))
    elif PLAN == "three":
        await say("three.wav")
        await asyncio.sleep(14)
    else:
        await say("click_press_me.wav")
        await asyncio.sleep(5)
        await say("again.wav")
        await asyncio.sleep(14)
    for t in tasks:
        t.cancel()
    for i, r in enumerate(reqs):
        lim = reqs[i + 1]["start"] if i + 1 < len(reqs) else 1e9
        acts = [a for a in sim.log if r["start"] <= a["t"] < lim and a["on"] == "Press me"]
        r["presses"] = len(acts)
        r["first_click_after_end_s"] = round(acts[0]["t"] - r["end"], 3) if acts else None
        r["press_gaps_s"] = [round(b["t"] - a["t"], 2) for a, b in zip(acts, acts[1:])]
        r["other_acts"] = [a["on"] for a in sim.log if r["start"] <= a["t"] < lim and a["on"] != "Press me"]
    trace = []
    for e in agent.trace:
        if "vad" in e:
            continue
        e = dict(e)
        if "result" in e:
            e["result"] = {k: v for k, v in e["result"].items() if k != "note"}
        trace.append(e)
    print(scrub(json.dumps(dict(
        label=LABEL, plan=PLAN, variant=os.environ.get("FF_VARIANT", ""), sim_status=bool(os.environ.get("SIM_STATUS")),
        requests=reqs, total_presses=sim.presses, guard_skips=agent.repeats_skipped, lists_sent=agent.metrics.lists_sent,
        errors=[scrub(x) for x in agent.metrics.errors], heard=[e["user"] for e in trace if "user" in e], trace=trace,
    ), default=str)), flush=True)
    await agent.close()


asyncio.run(main())
