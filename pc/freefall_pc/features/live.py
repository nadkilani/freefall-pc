"""Live mode: one realtime model hears the person continuously, watches the
screen and acts through the brain's tools while they talk, as in the
original's Live mode (src/freefall/live). The desktop app owns the
microphone and the speaker; this worker relays between it and the brain.

Request fields:
- `live`: {"provider": "gemini-live" | "gemini-duplex" | "openai-realtime",
  "model": optional model id, "speak": true to hear the model's voice}.
  The offline demo (vendor "fake") may use {"provider": "fake"} (the brain's
  scripted backend, no network). With `live`, `task` may be empty.
- `live_key`: the key for the Live provider's service, for the brain only.
  Absent when the task's own key is that service's.

The native client starts with `--live` and keeps capturing frames and
running commands until the brain turns Live off, Esc twice, or the brain
closes. There is no session time limit (the original has none).

UI to worker  `audio`  {"pcm": base64 PCM16 LE 24 kHz mono, up to 200 ms, "seq": n}
                       goes to the brain as a binary kind-2 frame. Mute is the
                       UI not sending audio.
              `live_stop` turns Live off; the session then ends. `stop` does too.
worker to UI  `voice`  {"pcm", "seq"}: the model's voice (kind-3 frames from the
                       brain), only with speak; never sent to the native client.
              `live_state` {"on", "provider", "error"}
              `live_text` {"role": "user" | "agent", "text", "final"}
              `live_activity` {"who", "active", "interrupted"}: on interrupted
                       the UI drops the voice it has queued.
              `usage` phase "live": what the session used so far (seconds of
                       audio heard, frames sent, tokens, an estimated cost,
                       screen lists sent, median request timings in ms and
                       the newest plain timing lines).
"""
import asyncio
import base64
import binascii
import re
import secrets
import struct
import time

from freefall.config import DEFAULT_KEY_ENVS

from freefall_pc import events, hooks
from freefall_pc.request import LIVE_PROVIDERS

MODEL = re.compile(r"[a-zA-Z0-9_./:@+-]{1,160}")
# The brain's default model for each provider (src/freefall/live).
DEFAULT_MODELS = {"gemini-live": "gemini-live-1", "gemini-duplex": "gemini-live-duplex-1",
                  "openai-realtime": "gpt-realtime-2.1", "fake": "fixture"}
RATE = 24000
MAX_AUDIO_BYTES = RATE * 2 // 5   # 200 ms of PCM16 mono
USAGE_EVERY_S = 10.0
END_GRACE_S = 3.0  # after Live turned off, the client has this long to end on its own
HEADER = struct.Struct(">BdI")


def check_live(value, req):
    if not isinstance(value, dict) or set(value) - {"provider", "model", "speak"}:
        raise ValueError("Choose a Live model in Settings.")
    provider = value.get("provider")
    if provider == "fake":
        if req.get("vendor") != "fake":
            raise ValueError("Choose a Live model in Settings.")
    elif provider not in LIVE_PROVIDERS:
        raise ValueError("Choose a Live model in Settings.")
    model = value.get("model")
    if model is not None and not (isinstance(model, str) and MODEL.fullmatch(model)):
        raise ValueError("Enter the Live model name in Settings.")
    if "speak" in value and type(value["speak"]) is not bool:
        raise ValueError("Choose whether Live speaks its replies in Settings.")
    if req.get("desktop") is not True:
        raise ValueError("Live runs from the Jump Master app.")
    vendor = LIVE_PROVIDERS.get(provider)
    if vendor is not None and key_for(req) is None:
        raise ValueError("Add your key for Live in Settings.")


def check_key(value, req):
    if not isinstance(value, str) or len(value) > 1024 or "\0" in value or not isinstance(req.get("live"), dict):
        raise ValueError("A Live key was sent that this task does not use.")


hooks.request_field("live", validate=check_live)
hooks.request_field("live_key", validate=check_key)


def key_for(req):
    """The Live provider's key: `live_key`, or the task's key for the same service."""
    vendor = LIVE_PROVIDERS.get((req.get("live") or {}).get("provider"))
    key = req.get("live_key")
    if isinstance(key, str) and key.strip():
        return key.strip()
    if vendor is not None and req.get("vendor") == vendor and isinstance(req.get("key"), str) and req["key"].strip():
        return req["key"].strip()
    return None


def spec(req):
    live = req["live"]
    provider = live["provider"]
    return provider + ":" + (live.get("model") or DEFAULT_MODELS[provider])


def active(ctx):
    return isinstance(ctx.request.get("live"), dict)


def _state(ctx):
    return ctx.state.setdefault("live", {"on": False, "seen_on": False, "agent": None, "usage": None,
                                         "id": secrets.token_hex(6), "started": None, "ending": None})


@hooks.on_config
def provider(cfg, req):
    if isinstance(req.get("live"), dict):
        cfg.live_provider = spec(req)
    return None


@hooks.on_start
def start(ctx):
    if not active(ctx):
        return
    req = ctx.request
    vendor = LIVE_PROVIDERS.get(req["live"]["provider"])
    if vendor is not None:
        ctx.state.setdefault("brain_keys", {})[DEFAULT_KEY_ENVS[vendor][0]] = key_for(req)
    # No session time limit; the client runs until Live is off (no --seconds).
    ctx.client_seconds = None
    ctx.worker_seconds = None
    s = _state(ctx)
    # Sent to the brain as soon as it accepted the client (Activity._adopt).
    ctx.send_to_brain("live.start", {"provider": spec(req), "speak": req["live"].get("speak") is True})
    ctx.on_stop(lambda: _turn_off(ctx))
    s["started"] = time.monotonic()


def _turn_off(ctx):
    s = _state(ctx)
    if s["on"] or not s["seen_on"]:
        ctx.send_to_brain("live.stop", {})


@hooks.client_args
def flag(ctx):
    return ["--live"] if active(ctx) else []


@hooks.on_op("audio")
def audio(ctx, msg):
    s = _state(ctx)
    if not active(ctx) or not s["on"] or ctx.stopping:
        return  # before Live is on the brain would keep it for push to talk
    pcm, seq = msg.get("pcm"), msg.get("seq", 0)
    if not isinstance(pcm, str) or type(seq) is not int:
        events.log("live: an audio line could not be read")
        return
    try:
        data = base64.b64decode(pcm, validate=True)
    except (binascii.Error, ValueError):
        events.log("live: an audio line could not be read")
        return
    if not data or len(data) % 2 or len(data) > MAX_AUDIO_BYTES:
        events.log("live: an audio chunk of " + str(len(data)) + " bytes was dropped")
        return
    ctx.send_media_to_brain(2, data, seq)


@hooks.on_op("live_stop")
def live_stop(ctx, msg):
    if active(ctx):
        ctx.send_to_brain("live.stop", {})


@hooks.on_brain_media
def voice(ctx, data):
    """The model's voice goes to the desktop app, never to the native client."""
    if len(data) < HEADER.size or data[0] != 3:
        return None
    _, _, seq = HEADER.unpack_from(data)
    pcm = data[HEADER.size:]
    if pcm:
        ctx.emit("voice", pcm=base64.b64encode(pcm).decode("ascii"), seq=seq)
    return hooks.DROP


@hooks.on_brain_message("live.state")
def state(ctx, event):
    data = event.get("data") or {}
    s = _state(ctx)
    on = data.get("on") is True
    error = data.get("error")
    ctx.emit("live_state", on=on, provider=str(data.get("provider") or "")[:200],
             error=str(error)[:300] if error else None)
    if on and not s["on"]:
        s["on"] = s["seen_on"] = True
        s["agent"] = _agent(ctx)
        if s["usage"] is None:
            s["usage"] = asyncio.ensure_future(_report_usage(ctx))
    elif not on:
        was_on, s["on"] = s["on"], False
        if was_on or error:
            _usage(ctx)
            if s["usage"] is not None:
                s["usage"].cancel()
            if s["ending"] is None:
                # The client ends on its own when Live is off; if it does not, stop.
                s["ending"] = asyncio.get_running_loop().call_later(END_GRACE_S, _end, ctx)
    return None


def _end(ctx):
    if not ctx.stopping:
        events.log("live: the client did not end after Live turned off")
        ctx.stop()


@hooks.on_brain_message("live.transcript")
def transcript(ctx, event):
    data = event.get("data") or {}
    role = data.get("role")
    if role in ("user", "agent") and isinstance(data.get("text"), str):
        ctx.emit("live_text", data["text"][:4000], role=role, final=data.get("final") is True)
    return None


@hooks.on_brain_message("live.activity")
def activity(ctx, event):
    data = event.get("data") or {}
    ctx.emit("live_activity", who=str(data.get("who") or "")[:20], active=data.get("active") is True,
             interrupted=data.get("interrupted") is True)
    return None


def _agent(ctx):
    for session in (ctx.hub.sessions if ctx.hub is not None else ()):
        agent = getattr(session, "live", None)
        if agent is not None:
            return agent
    return None


def _usage(ctx):
    """One `usage` line from the Live agent's own counters."""
    s = _state(ctx)
    agent = s["agent"]
    if agent is None:
        return
    try:
        summary = agent.summary()
        usage = summary.get("usage") or {}
        timings = summary.get("timings") or {}
        ctx.emit("usage", "", call=s["id"] + "-live", phase="live", provider=summary.get("provider"),
                 audio_seconds=summary.get("audio_s"), frames=summary.get("frames_sent"),
                 input_tokens=sum(usage.get(k, 0) for k in ("in_text", "in_audio", "in_image")) or None,
                 output_tokens=sum(usage.get(k, 0) for k in ("out_text", "out_audio")) or None,
                 cost_usd=summary.get("cost_usd"), tool_calls=summary.get("tool_calls"),
                 lists=summary.get("lists_sent"), timing=timings.get("median_ms"),
                 timing_lines=(timings.get("lines") or [])[-5:],
                 seconds=round(time.monotonic() - s["started"], 1) if s["started"] else None)
    except Exception as exc:  # noqa: BLE001 - usage is a report, never a reason to end Live
        events.log("live usage failed: " + repr(exc)[:200])


async def _report_usage(ctx):
    while True:
        await asyncio.sleep(USAGE_EVERY_S)
        if _state(ctx)["on"]:
            _usage(ctx)


@hooks.on_end
def end(ctx, outcome):
    s = ctx.state.get("live")
    if not s:
        return
    for name in ("usage", "ending"):
        if s[name] is not None:
            s[name].cancel()
