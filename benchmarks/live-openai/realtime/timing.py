"""Timing + frame check for src/freefall/live/openai.py against the real service.
Key comes from OPENAI_API_KEY (env of this process only). Logs scrub audio/image payloads."""
import asyncio, base64, io, json, os, ssl, sys, time, wave
sys.path[:0] = [os.path.join(os.getcwd(), "src"), os.path.join(os.getcwd(), "pc")]
import certifi
from freefall.config import Config
from freefall.live import make_backend
from freefall.live.agent import live_prompt, live_tools
from freefall.types import Frame
import freefall.live.openai as oa

OUT = sys.argv[1]; CLIPS = sys.argv[2]
MODEL = os.environ.get("RT_MODEL", "gpt-realtime-2.1")
LIST = '[Screen list] What is on screen now:\n#1 button "Export as PDF"\n#2 button "Export as CSV"'
TALLY = os.path.join(OUT, "tally.txt")
log = None

def scrub(o):
    if isinstance(o, dict):
        r = {}
        for k, v in o.items():
            if isinstance(v, str) and v.startswith("data:") and ";base64," in v: r[k] = {"data_url_chars": len(v)}
            elif k in ("audio", "delta") and isinstance(v, str) and len(v) > 400: r[k] = {"b64_chars": len(v), "bytes": len(v)*3//4}
            else: r[k] = scrub(v)
        return r
    if isinstance(o, list): return [scrub(x) for x in o]
    return o

class Tap(oa.OpenAIRealtimeBackend):
    """Raw event log of the socket, without touching src/."""
    async def _send(self, payload):
        if log and payload.get("type") != "input_audio_buffer.append":
            log.write(json.dumps({"t": round(time.monotonic()-T0[0],4), "dir": "send", "ev": scrub(payload)})+"\n")
        await super()._send(payload)
    async def events(self):
        orig = self._ws.recv
        async def rec():
            raw = await orig()
            ev = json.loads(raw)
            if log: log.write(json.dumps({"t": round(time.monotonic()-T0[0],4), "dir": "recv", "ev": scrub(ev)})+"\n"); log.flush()
            return raw
        self._ws.recv = rec
        async for e in super().events(): yield e
T0 = [time.monotonic()]

def pcm(name):
    with wave.open(os.path.join(CLIPS, name + ".wav")) as w: return w.readframes(w.getnframes())

async def one(tag, speak, clip="pdf", frame_test=False):
    global log
    log = open(os.path.join(OUT, f"{tag}.jsonl"), "w")
    cfg = Config()
    be = Tap(MODEL, api_key=os.environ["OPENAI_API_KEY"], speak=speak)
    t_open = time.monotonic(); T0[0] = t_open
    res = {"tag": tag, "speak": speak, "model": MODEL, "silence_ms": be.silence_ms}
    try:
        await be.connect(live_prompt("windows", checks=False), live_tools(checks=False))
        await be.send_context(LIST)
        evs = []
        async def pump():
            async for e in be.events():
                evs.append((time.monotonic(), e))
                if e.kind == "closed": return
        task = asyncio.create_task(pump())
        await asyncio.sleep(1.5)
        data = pcm(clip); n = 24000*2*20//1000; start = time.monotonic(); seq = 0
        async def push(b):
            nonlocal seq
            await be.send_audio(b, 24000); seq += 1
            await asyncio.sleep(max(0, start + seq*0.02 - time.monotonic()))
        for _ in range(15): await push(bytes(n))
        for i in range(0, len(data), n): await push(data[i:i+n])
        t_end = time.monotonic()
        for _ in range(int(0.4/0.02)): pass
        # keep silence flowing like an open mic for up to 8 s or until the turn completes
        deadline = t_end + 8
        while time.monotonic() < deadline:
            await push(bytes(n))
            if any(e.kind == "turn_complete" and t > t_end for t, e in evs): break
        calls = [(t-t_end, e) for t, e in evs if e.kind == "tool_call" and t > t_end-0.5]
        aud = [t-t_end for t, e in evs if e.kind == "audio_out" and t > t_end]
        txt = [t-t_end for t, e in evs if e.kind == "transcript_out" and t > t_end]
        res.update(first_tool_s=round(calls[0][0],3) if calls else None, tool_name=calls[0][1].name if calls else None,
                   tool_args=calls[0][1].args if calls else None, first_audio_s=round(aud[0],3) if aud else None,
                   first_text_s=round(txt[0],3) if txt else None,
                   heard="".join(e.text for t,e in evs if e.kind=="transcript_in" and e.final),
                   usage=[vars(e.usage) for t,e in evs if e.kind=="usage"],
                   errors=[e.text for t,e in evs if e.kind=="error"])
        if frame_test:
            from PIL import Image, ImageDraw
            im = Image.new("RGB",(1280,800),(235,238,245)); d = ImageDraw.Draw(im)
            d.rectangle([0,0,1280,48],fill=(30,60,140)); d.text((20,16),"QUARTERLY BUDGET - Spreadsheet Studio",fill="white")
            from PIL import ImageFont
            try: f = ImageFont.load_default(size=40)
            except TypeError: f = None
            d.text((200,300),"Quarterly Budget",fill=(0,0,0),font=f); d.text((200,380),"Spreadsheet Studio",fill=(60,60,60),font=f)
            b = io.BytesIO(); im.save(b,"JPEG",quality=80)
            fr = Frame(jpeg=b.getvalue(), width=1280, height=800, t=0.0)
            be.prefers_crops = False
            n0 = len(evs); acc = await be.send_frame(fr, note="[screen]")
            await be.send_text("What is the window title in the picture? Answer in a few words.")
            t_q = time.monotonic()
            while time.monotonic() - t_q < 12 and not any(e.kind=="turn_complete" and t>t_q for t,e in evs): await asyncio.sleep(0.05)
            res["frame"] = dict(accepted=acc, jpeg_bytes=len(fr.jpeg), answer="".join(e.text for t,e in evs if e.kind=="transcript_out" and t>t_q),
                                errors_after=[e.text for t,e in evs[n0:] if e.kind=="error"])
        await be.close()
    except Exception as ex:
        res["exception"] = repr(ex)[:400]
        try: await be.close()
        except Exception: pass
    dt = time.monotonic() - t_open; res["session_s"] = round(dt,2)
    open(TALLY,"a").write(f"{dt:.2f}\n"); log.write(json.dumps({"summary": res}, default=str)+"\n"); log.close()
    return res

async def main():
    mode = sys.argv[3]
    if mode == "cfg":
        be = oa.OpenAIRealtimeBackend(MODEL, api_key="x"); 
        print(json.dumps({k:v for k,v in be.session_update("<prompt>", [])["session"].items() if k not in("tools",)}, indent=1)); return
    if mode == "timing":
        for i in range(5): print(json.dumps(await one(f"t{i+1}-text", False), default=str), flush=True)
        for i in range(3): print(json.dumps(await one(f"t{i+1}-speak", True), default=str), flush=True)
    if mode == "frame": print(json.dumps(await one("frame", False, frame_test=True), default=str), flush=True)
asyncio.run(main())
