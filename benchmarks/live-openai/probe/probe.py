"""Probe for OpenAI GPT-Live (gpt-live-1.2) over WebSocket.

Usage: probe.py MODE OUT.jsonl   (MODE: text | audio | image | barge | hello)
Reads the key from the file named in $LIVE_KEY_FILE; sends it only in the
Authorization header. Every event sent and received is written to OUT.jsonl as
one JSON line {t, dir, ev}; t is seconds since connect (time.monotonic), audio
and image payloads are replaced by their byte length. The key is never written.
"""

import asyncio
import base64
import json
import os
import ssl
import sys
import time
import wave

import certifi
from websockets.asyncio.client import connect

URL = "wss://api.openai.com/v1/live/sessions"
MODEL = os.environ.get("LIVE_MODEL", "gpt-live-1.2")
KEY = open(os.environ["LIVE_KEY_FILE"]).read().strip()
LIST = '[Screen list]\n#1 button "Export as PDF" @640,300\n#2 button "Export as CSV" @640,340'


def scrub(o):
    """Replace big payloads (audio, data URLs) by their size."""
    if isinstance(o, dict):
        out = {}
        for k, v in o.items():
            if k in ("audio", "delta") and isinstance(v, str) and str(o.get("type", "")).find("audio") >= 0:
                out[k] = {"b64_chars": len(v), "bytes": len(v) * 3 // 4}
            elif isinstance(v, str) and v.startswith("data:") and ";base64," in v:
                out[k] = {"data_url_chars": len(v), "mime": v[5 : v.index(";")]}
            else:
                out[k] = scrub(v)
        return out
    if isinstance(o, list):
        return [scrub(x) for x in o]
    return o


class Probe:
    def __init__(self, out_path):
        self.out = open(out_path, "w")
        self.t0 = time.monotonic()
        self.ws = None
        self.events = []  # (t, ev)
        self.waiters = []
        self.audio_bytes = 0

    def now(self):
        return time.monotonic() - self.t0

    def log(self, d, ev, t=None):
        t = self.now() if t is None else t
        self.out.write(json.dumps({"t": round(t, 4), "dir": d, "ev": scrub(ev)}) + "\n")
        self.out.flush()

    async def open(self):
        ctx = ssl.create_default_context(cafile=certifi.where())
        self.t_open = time.monotonic()
        self.ws = await connect(
            URL, ssl=ctx, additional_headers={"Authorization": f"Bearer {KEY}"}, max_size=32 << 20, proxy=True
        )
        self.t0 = time.monotonic()
        self.log("info", {"type": "ws.open", "status": getattr(self.ws.response, "status_code", None)})
        # rate-limit style headers, if any (names only matter; no key in them)
        hs = {k: v for k, v in self.ws.response.headers.items() if k.lower().startswith(("x-ratelimit", "openai-", "x-request", "retry-after"))}
        self.log("info", {"type": "ws.response_headers", "headers": hs})
        self.reader = asyncio.create_task(self._read())

    async def _read(self):
        try:
            async for raw in self.ws:
                t = self.now()
                ev = json.loads(raw)
                self.events.append((t, ev))
                if ev.get("type") == "session.output_audio.delta":
                    self.audio_bytes += len(ev.get("delta", "")) * 3 // 4
                self.log("recv", ev, t)
        except Exception as e:  # closed
            self.log("info", {"type": "ws.closed", "detail": repr(e)[:300]})
        self.events.append((self.now(), {"type": "__closed__"}))

    async def send(self, ev):
        self.log("send", ev)
        await self.ws.send(json.dumps(ev))

    async def wait_for(self, pred, timeout, since=0):
        end = time.monotonic() + timeout
        i = since
        while time.monotonic() < end:
            while i < len(self.events):
                t, ev = self.events[i]
                i += 1
                if pred(ev):
                    return t, ev
                if ev.get("type") == "__closed__":
                    return None
            await asyncio.sleep(0.01)
        return None

    async def close(self):
        try:
            await self.send({"type": "session.close", "event_id": "close"})
            await self.wait_for(lambda e: e.get("type") == "session.closed", 15)
        finally:
            dt = time.monotonic() - self.t_open
            self.log("info", {"type": "probe.session_seconds", "wall_seconds_open": round(dt, 2)})
            with open(os.environ.get("LIVE_TALLY", "/dev/null"), "a") as f:
                f.write(f"{round(dt, 2)}\n")
            await self.ws.close()
            await asyncio.sleep(0.1)


def is_fn_call(ev):
    inner = ev.get("event") or {}
    it = inner.get("item") or {}
    return ev.get("type") == "response.event" and inner.get("type") == "response.output_item.done" and it.get("type") == "function_call"


def session_config(delegation="responses", eagerness=None, instructions=None):
    sys.path.insert(0, os.path.join(os.getcwd(), "src"))
    sys.path.insert(0, os.path.join(os.getcwd(), "pc"))
    from freefall.live.agent import live_prompt, live_tools

    prompt = live_prompt("windows", checks=False)
    tools = [
        {"type": "function", "name": t.name, "description": t.description, "parameters": t.parameters}
        for t in live_tools(checks=False)
    ]
    s = {
        "model": MODEL,
        "instructions": instructions
        or "You are Jump Master, a voice and screen assistant. Keep spoken replies to a few words. "
        "Delegate every request to act on the screen to the backend; never read out coordinates.",
        "audio": {"format": {"type": "audio/pcm", "rate": 24000}, "output": {"voice": "marin"}},
    }
    if eagerness:
        s["speech_eagerness"] = eagerness
    if delegation == "responses":
        s["delegation"] = {
            "type": "responses",
            "responses": {"model": "gpt-6-luna", "instructions": prompt, "tools": tools, "tool_choice": "auto"},
        }
    else:
        s["delegation"] = {"type": "client"}
    return s


async def start(p, **kw):
    await p.open()
    await p.send({"type": "session.start", "event_id": "start", "session": session_config(**kw)})
    r = await p.wait_for(lambda e: e.get("type") in ("session.started", "error"), 20)
    return r


def pcm_from_wav(path):
    w = wave.open(path)
    assert w.getframerate() == 24000 and w.getnchannels() == 1 and w.getsampwidth() == 2
    return w.readframes(w.getnframes())


async def stream_pcm(p, pcm, lead_s=0.3, tail_s=0.0, chunk_ms=20):
    """Send pcm paced in real time. Returns monotonic-relative time when the
    last speech chunk was sent (end of speech)."""
    n = 24000 * 2 * chunk_ms // 1000
    start = time.monotonic()
    seq = 0

    async def push(b):
        nonlocal seq
        await p.send_audio(b)
        seq += 1
        await asyncio.sleep(max(0, start + seq * chunk_ms / 1000 - time.monotonic()))

    for _ in range(int(lead_s * 1000 / chunk_ms)):
        await push(bytes(n))
    for i in range(0, len(pcm), n):
        await push(pcm[i : i + n])
    t_end = p.now()
    for _ in range(int(tail_s * 1000 / chunk_ms)):
        await push(bytes(n))
    return t_end


async def _send_audio(self, b):
    # audio appends are logged compactly: only first and every 50th
    ev = {"type": "session.input_audio.append", "audio": base64.b64encode(b).decode()}
    self.n_app = getattr(self, "n_app", 0) + 1
    if self.n_app == 1 or self.n_app % 50 == 0:
        self.log("send", {"type": "session.input_audio.append", "n": self.n_app, "bytes": len(b)})
    await self.ws.send(json.dumps(ev))


Probe.send_audio = _send_audio


async def answer_tool(p, since, result='{"ok": true}'):
    r = await p.wait_for(is_fn_call, 0.01, since)
    return r


async def mode_text(path, variant):
    p = Probe(path)
    r = await start(p)
    if not r or r[1]["type"] != "session.started":
        await p.close() if p.ws else None
        return
    await p.send({"type": "session.thinking.append", "event_id": "ctx", "delegation_id": None, "content": LIST})
    await asyncio.sleep(0.5)
    i = len(p.events)
    if variant == "backend":  # typed straight to the backend
        t_send = p.now()
        await p.send(
            {
                "type": "response.item.create",
                "event_id": "u1",
                "item": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "click the Export as CSV button"}]},
            }
        )
        await p.send({"type": "response.create", "event_id": "rc1"})
    else:  # typed to the voice model
        t_send = p.now()
        await p.send(
            {
                "type": "session.thinking.append",
                "event_id": "typed",
                "delegation_id": None,
                "content": 'The caller typed "click the Export as CSV button". Do it now.',
            }
        )
    r = await p.wait_for(is_fn_call, 15, i)
    if r:
        t_call, ev = r
        p.log("info", {"type": "probe.metric", "send_to_tool_call_s": round(t_call - t_send, 3)})
        item = ev["event"]["item"]
        await p.send(
            {
                "type": "response.item.create",
                "event_id": "res1",
                "item": {"type": "function_call_output", "call_id": item["call_id"], "output": json.dumps({"ok": True, "result": "clicked #2"})},
            }
        )
        await p.send({"type": "response.create", "event_id": "rc2"})
        await p.wait_for(lambda e: e.get("type") == "session.output_transcript.delta" or e.get("type") == "response.event" and (e.get("event") or {}).get("type") == "response.completed", 8, i)
        await asyncio.sleep(2.5)
    await p.close()


async def mode_audio(path, clip, tries=1, eagerness=None, delegation="responses"):
    """One session, `tries` repeats of the clip; each try after the last tool result."""
    p = Probe(path)
    r = await start(p, eagerness=eagerness, delegation=delegation)
    if not r or r[1]["type"] != "session.started":
        await p.close() if p.ws else None
        return
    await p.send({"type": "session.thinking.append", "event_id": "ctx", "delegation_id": None, "content": LIST})
    await asyncio.sleep(0.5)
    pcm = pcm_from_wav(clip)
    for k in range(tries):
        i = len(p.events)
        t_end = await stream_pcm(p, pcm, tail_s=0.0)
        # keep streaming silence (real mic) while waiting
        got = None
        deadline = time.monotonic() + 9
        n = 24000 * 2 * 20 // 1000
        first_audio = None
        call = None
        while time.monotonic() < deadline:
            await p.send_audio(bytes(n))
            await asyncio.sleep(0.02)
            for t, ev in p.events[i:]:
                if call is None and (is_fn_call(ev) or ev.get("type") == "session.delegation.created"):
                    call = (t, ev)
                if first_audio is None and ev.get("type") == "session.output_audio.delta":
                    first_audio = t
            if call is not None and any(is_fn_call(ev) for _, ev in p.events[i:]):
                break
        fc = next(((t, ev) for t, ev in p.events[i:] if is_fn_call(ev)), None)
        dc = next(((t, ev) for t, ev in p.events[i:] if ev.get("type") == "session.delegation.created"), None)
        p.log("info", {"type": "probe.metric", "try": k + 1, "end_of_speech_t": round(t_end, 3),
                       "to_delegation_created_s": round(dc[0] - t_end, 3) if dc else None,
                       "to_tool_call_s": round(fc[0] - t_end, 3) if fc else None,
                       "to_first_audio_s": round(first_audio - t_end, 3) if first_audio else None})
        if fc:
            item = fc[1]["event"]["item"]
            await p.send({"type": "response.item.create", "event_id": f"res{k}", "item": {"type": "function_call_output", "call_id": item["call_id"], "output": json.dumps({"ok": True, "result": "clicked"})}})
            await p.send({"type": "response.create", "event_id": f"rc{k}"})
        # let the model finish speaking and settle; send silence
        for _ in range(100):
            await p.send_audio(bytes(n))
            await asyncio.sleep(0.02)
    await p.close()


async def mode_image(path, img_path):
    p = Probe(path)
    r = await start(p)
    if not r or r[1]["type"] != "session.started":
        await p.close() if p.ws else None
        return
    b64 = base64.b64encode(open(img_path, "rb").read()).decode()
    # 1. guessed dedicated image/video events on the primary socket (expect errors)
    for typ in ("session.input_image.append", "session.input_video.append", "session.input_frame.append"):
        await p.send({"type": typ, "event_id": typ, "image": b64[:100], "mime_type": "image/jpeg"})
        await asyncio.sleep(0.4)
    # 2. image as a backend input item (Responses delegation) + question
    i = len(p.events)
    await p.send(
        {
            "type": "response.item.create",
            "event_id": "img1",
            "item": {"type": "message", "role": "user", "content": [
                {"type": "input_text", "text": "Here is the current screenshot. What is the title of this window? Answer in one short sentence."},
                {"type": "input_image", "image_url": f"data:image/jpeg;base64,{b64}"}]},
        }
    )
    t_send = p.now()
    await p.send({"type": "response.create", "event_id": "rc_img"})
    r = await p.wait_for(lambda e: e.get("type") == "response.event" and (e.get("event") or {}).get("type") == "response.completed", 25, i)
    if r:
        p.log("info", {"type": "probe.metric", "image_question_to_completed_s": round(r[0] - t_send, 3)})
    await asyncio.sleep(2)
    await p.close()


async def mode_barge(path, clip):
    p = Probe(path)
    r = await start(p, instructions="You are a friendly assistant. When asked to explain something, speak at length, at least six sentences.")
    if not r or r[1]["type"] != "session.started":
        await p.close() if p.ws else None
        return
    i = len(p.events)
    await p.send({"type": "session.thinking.append", "event_id": "talk", "delegation_id": None, "content": "The caller typed: explain slowly and in detail how a rainbow forms. Reply aloud now, at length."})
    # output audio streams continuously (silence too), so wait for words instead
    # the session clock runs on input audio, so stream silence while waiting
    r = None
    n0 = 24000 * 2 * 20 // 1000
    for _ in range(1000):
        await p.send_audio(bytes(n0))
        await asyncio.sleep(0.02)
        if any(ev.get("type") == "session.output_transcript.delta" for _, ev in p.events[i:]):
            r = True
            break
    if r:
        await asyncio.sleep(2.5)  # let it speak a while
        j = len(p.events)
        t_b = p.now()
        p.log("info", {"type": "probe.barge_start", "audio_bytes_before": p.audio_bytes})
        pcm = pcm_from_wav(clip)
        await stream_pcm(p, pcm, lead_s=0.0, tail_s=0.0)
        n = 24000 * 2 * 20 // 1000
        for _ in range(300):  # 6 s of silence mic after, watch what the model does
            await p.send_audio(bytes(n))
            await asyncio.sleep(0.02)
        p.log("info", {"type": "probe.barge_end", "audio_bytes_after": p.audio_bytes, "barge_at_t": round(t_b, 3)})
    await p.close()


async def mode_hello(path):
    p = Probe(path)
    r = await start(p)
    await asyncio.sleep(1)
    if p.ws:
        await p.close()


if __name__ == "__main__":
    mode, out = sys.argv[1], sys.argv[2]
    extra = sys.argv[3:]
    if mode == "hello":
        asyncio.run(mode_hello(out))
    elif mode == "text":
        asyncio.run(mode_text(out, extra[0] if extra else "voice"))
    elif mode == "audio":
        asyncio.run(mode_audio(out, extra[0], int(extra[1]) if len(extra) > 1 else 1, *(extra[2:3] or [None]), *(extra[3:4] or ["responses"])))
    elif mode == "image":
        asyncio.run(mode_image(out, extra[0]))
    elif mode == "barge":
        asyncio.run(mode_barge(out, extra[0]))
