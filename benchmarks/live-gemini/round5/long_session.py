# ruff: noqa
"""Part 2: one Live session through LiveAgent for N minutes. Prints JSON lines: events, then a summary."""

import asyncio, json, random, sys, time
from simlib import make, clip, scrub

MODEL, MINUTES = sys.argv[1], float(sys.argv[2])
STEP = 960 * 2


def out(**kw):
    print(scrub(json.dumps(kw, default=str)), flush=True)


async def main():
    agent, sim, s, be = make(MODEL, agent_kw={"idle_gap_s": 1.0})
    clock = s.clock
    await agent.start()
    sess = be.session
    last = {"keys": None, "t": None, "n": 0}
    orig = sess.recv_message

    async def recv():
        msg = await orig()
        last.update(keys=sorted(msg.keys()), t=round(clock.now(), 3), n=last["n"] + 1)
        if "goAway" in msg or "go_away" in msg:
            out(ev="goAway", t=round(clock.now(), 3), time_left=sess.state.go_away_time_left)
        return msg

    sess.recv_message = recv
    pcm = clip("click_press_me.wav")
    rng = random.Random(5)
    speaking = {"on": False}
    reqs = []

    async def frames():
        n = 0
        while True:
            await asyncio.sleep(1.0)
            n += 1
            sim.tick = f"  {n // 60:02d}:{n % 60:02d}"
            sim.push()

    async def say(why):
        if speaking["on"]:
            return
        speaking["on"] = True
        r = {"why": why, "start": round(clock.now(), 3), "presses_before": sim.presses, "acts_before": len(sim.log)}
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

    async def watch():
        down_at, count = None, 0
        seen = [0]
        while True:
            await asyncio.sleep(0.01)
            now = clock.now()
            if sess._ws is None and down_at is None:
                down_at = now
                out(ev="socket down", t=round(now, 3), last_msg=last["keys"], last_msg_t=last["t"])
                asyncio.create_task(say("during reconnect"))
            elif sess._ws is not None and down_at is not None:
                out(
                    ev="socket up",
                    t=round(now, 3),
                    gap_s=round(now - down_at, 3),
                    reconnects=sess.state.reconnect_count,
                )
                down_at = None
            if sess.state.reconnect_count != count:
                count = sess.state.reconnect_count
            while seen[0] < len(agent.trace):
                e = dict(agent.trace[seen[0]])
                seen[0] += 1
                if "result" in e:
                    e["result"] = {
                        k: v for k, v in e["result"].items() if k in ("ok", "error", "done", "found", "note")
                    }
                out(ev="trace", **{("tt" if k == "t" else k): v for k, v in e.items()})

    tasks = [asyncio.create_task(c()) for c in (frames, mic, watch)]
    t_next = 20.0
    end = MINUTES * 60
    while clock.now() < end:
        await asyncio.sleep(0.2)
        if all(t.done() for t in agent.loops[:1]):
            out(
                ev="event loop ended",
                t=round(clock.now(), 3),
                last_msg=last["keys"],
                errors=[scrub(e) for e in agent.metrics.errors],
            )
            break
        if clock.now() >= t_next:
            await say("scheduled")
            t_next = clock.now() + rng.uniform(60, 90)
    await asyncio.sleep(6)
    for t in tasks:
        t.cancel()
    for r in reqs:
        acts = [a for a in sim.log[r["acts_before"] :] if a["t"] >= r["end"] - 1.5]
        nxt = acts[0] if acts else None
        r["click_after_end_s"] = None if nxt is None else round(nxt["t"] - r["end"], 3)
        r["on"] = None if nxt is None else nxt["on"]
    for i, r in enumerate(reqs):  # only acts before the next request count
        lim = reqs[i + 1]["start"] if i + 1 < len(reqs) else 1e9
        if r["click_after_end_s"] is not None and r["end"] + r["click_after_end_s"] > lim:
            r["click_after_end_s"], r["on"] = None, None
    out(
        ev="summary",
        model=MODEL,
        ran_s=round(clock.now(), 1),
        requests=reqs,
        rows=[q.row() for q in agent.metrics.requests],
        tool_calls=agent.metrics.tool_calls,
        presses=sim.presses,
        acts=len(sim.log),
        reconnects=sess.state.reconnect_count,
        frames_sent=agent.metrics.frames_sent,
        frames_dropped=sess.state.frames_dropped_rate_limit,
        lists_sent=agent.metrics.lists_sent,
        repeats_skipped=agent.repeats_skipped,
        usage=vars(agent.metrics.usage),
        errors=[scrub(e) for e in agent.metrics.errors],
        last_msg=last,
        closed=agent.closed,
        trace_tail=agent.trace[-6:],
    )
    try:
        await agent.close()
    except Exception as exc:
        out(ev="close error", err=scrub(exc))


asyncio.run(main())
