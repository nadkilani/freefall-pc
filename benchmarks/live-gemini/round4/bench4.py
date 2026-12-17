# ruff: noqa
"""Round four. One JSON line per run. Key from env only."""
import argparse, asyncio, json, os, sys, time, wave
ap = argparse.ArgumentParser()
ap.add_argument("model"); ap.add_argument("tag")
ap.add_argument("--voice", default=""); ap.add_argument("--split", type=float, default=0.0)
ap.add_argument("--silence", type=int, default=300)
ap.add_argument("--big", action="store_true")
ap.add_argument("--prompt", default="")  # "3" or "3d"
ap.add_argument("--note", action="store_true")
ap.add_argument("--nonblocking", action="store_true"); ap.add_argument("--scheduling", default="")
ap.add_argument("--immediate", action="store_true")
ap.add_argument("--listen", type=float, default=6.0)
a = ap.parse_args()
sys.path.insert(0, "/home/user/freefall-pc/src"); sys.path.insert(0, "/home/user/freefall-pc/scripts")
import certifi
certifi.where = lambda: "/root/.ccr/ca-bundle.crt"
from freefall.live import LIVE_PROMPT, TOOLS
from freefall.live.gemini import GeminiLiveBackend
import freefall.providers.gemini_live as gl
from bench_live_gemini import long_list, SHORT_LIST, REQUEST

KEY = os.environ["GEMINI_API_KEY"]
scrub = lambda s: str(s).replace(KEY, "[KEY]")
P3 = ("\n\nThe app sends you a numbered list of what is on screen. To use a listed element write its number, for example click #12. "
      "For anything not in the list write a short description in quotes, for example click @\"blue Save button\". Never write coordinates.")
PD = "\nEach act call runs exactly once. Never send the same act twice unless the user asks again."
prompt = LIVE_PROMPT + (P3 if "3" in a.prompt else "") + (PD if "d" in a.prompt else "")
if a.nonblocking:
    orig = gl.build_setup_message
    def patched(*x, **k):
        m = orig(*x, **k)
        for t in m["setup"].get("tools", []):
            for d in t.get("functionDeclarations", []):
                if d["name"] == "act": d["behavior"] = "NON_BLOCKING"
        return m
    gl.build_setup_message = patched
big, send_no = long_list()
elements = big if a.big else SHORT_LIST
out = {"model": a.model, "tag": a.tag, "tools": [], "pre_tools": [], "audio": None, "said": "", "heard": "", "errors": [],
       "connect_s": None, "clip_end": None, "results_sent": []}
async def main():
    be = GeminiLiveBackend(a.model, api_key=KEY, silence_ms=a.silence)
    c0 = time.monotonic()
    try:
        await be.connect(prompt, TOOLS)
    except Exception as e:
        out["errors"].append("connect: " + scrub(e)); return
    c1 = time.monotonic(); out["connect_s"] = round(c1 - c0, 3)
    asked = []
    cc = lambda parts, done: be.session._send_json({"clientContent": {"turns": [{"role": "user", "parts": [{"text": p} for p in parts]}], "turnComplete": done}})
    async def events():
        async for ev in be.events():
            now = time.monotonic(); rel = round(now - asked[0], 2) if asked else None
            if ev.kind == "audio_out":
                if asked and out["audio"] is None: out["audio"] = rel
            elif ev.kind == "tool_call":
                (out["tools"] if asked else out["pre_tools"]).append([rel, ev.name, ev.args])
                res = {"ok": True, "status": "done"}
                if ev.name == "find": res = {"found": True, "ref": "#4", "label": "Send", "x": 930, "y": 633}
                elif a.note: res["note"] = "This step ran once and worked. Do not call it again."
                fr = {"id": ev.call_id, "name": ev.name, "response": res}
                if a.scheduling and ev.name == "act": fr["scheduling"] = a.scheduling
                await be.session.send_tool_response([fr])
                out["results_sent"].append(round(time.monotonic() - asked[0], 2) if asked else None)
            elif ev.kind == "transcript_in": out["heard"] += ev.text
            elif ev.kind == "transcript_out": out["said"] += ev.text
            elif ev.kind in ("error", "closed"):
                out["errors"].append("%s %s @%s" % (ev.kind, scrub(ev.text)[:300], rel))
                if ev.kind == "closed": return
    task = asyncio.create_task(events())
    if a.immediate:
        await cc([elements, REQUEST], True); asked.append(time.monotonic())
        out["setup_to_request"] = round(asked[0] - c1, 3)
    else:
        await asyncio.sleep(1.0); await cc([elements], False); await asyncio.sleep(1.0)
        if a.voice:
            w = wave.open(a.voice, "rb"); rate = w.getframerate(); pcm = w.readframes(w.getnframes()); w.close()
            step = int(rate * 0.04) * 2
            split = int(a.split * rate) * 2 if a.split else len(pcm)
            for i in range(0, len(pcm), step):
                await be.send_audio(pcm[i:i + step], rate); await asyncio.sleep(0.04)
                if not asked and i + step >= split: asked.append(time.monotonic())
            if not asked: asked.append(time.monotonic())
            out["clip_end"] = round(time.monotonic() - asked[0], 2)
            async def sil():
                for _ in range(75):
                    await be.send_audio(b"\0" * step, rate); await asyncio.sleep(0.04)
            s = asyncio.create_task(sil())
        else:
            await cc([REQUEST], True); asked.append(time.monotonic())
    try: await asyncio.wait_for(task, a.listen + (out["clip_end"] or 0))
    except asyncio.TimeoutError: pass
    try: await be.close()
    except Exception: pass
try: asyncio.run(main())
except Exception as e: out["errors"].append("run: " + scrub(repr(e))[:300])
print(json.dumps(out))
