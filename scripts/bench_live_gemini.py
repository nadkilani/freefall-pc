"""Time the real Gemini Live models on one drawn screen.

Unlike scripts/bench_speed.py this calls the service, so it needs GEMINI_API_KEY
(read from the environment, never printed) and costs money. Results recorded with
it are in benchmarks/live-gemini/.

    python scripts/bench_live_gemini.py <model> <cell> [--runs 5] [--wav clip.wav]

Each run opens a session, shows a drawn "New message" window with a Send button,
asks for a click on Send and prints one JSON line: seconds from the request to
each tool call and to the first voice audio, what the model said, and anything
that came before the request.

Cells (the request is typed unless the cell says voice):
  A  image, then the request as realtime text (what the app sends today)
  S  image, the element list as realtime text, 1 s, the request (the list starts a turn of its own)
  B  image, then the element list and the request in one clientContent turn
  C  image, the element list with turnComplete false, 1 s, the request
  D  as C with no image at all
  E  as A, the act result says the click was done once and the next frame has no Send button
  F  image at connect, 4 s of nothing, then list and request as in C
  G  image every 1.05 s, the last one 1.5 s before the request, list and request as in C
  H  as G, the last image 0.2 s before the request
  I  a 150-element list, no image, then the request
  J  as I with one image at connect and none in the last 5 s
  K  voice: no image, short list, then --wav streamed in real time (default: "Click the Send button.")
  V  voice: image, no list, then --wav streamed in real time
"""

from __future__ import annotations

import argparse
import asyncio
import io
import json
import os
import random
import sys
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import certifi  # noqa: E402

PROXY_CA = os.environ.get("SSL_CERT_FILE", "")
if PROXY_CA and os.path.exists(PROXY_CA):
    certifi.where = lambda: PROXY_CA  # a proxy that re-terminates TLS: trust its bundle

from PIL import Image, ImageDraw  # noqa: E402

from freefall.live import LIVE_PROMPT, TOOLS  # noqa: E402
from freefall.live.gemini import GeminiLiveBackend  # noqa: E402
from freefall.types import Frame  # noqa: E402

REQUEST = "Click the Send button."
SHORT_LIST = (
    "Screen elements: #1 text 'To: dana@example.com' at 264,190; #2 text 'Subject: Lunch on Friday' at 264,230; "
    "#3 button 'Cancel' at 770,633; #4 button 'Send' at 930,633. You may act on these by number without calling find."
)
STRICT_RESULT = "Done. The click on Send was performed once. Do not repeat it. A new picture of the screen follows."
DEFAULT_WAV = ROOT / "benchmarks" / "live-gemini" / "click_send.wav"
CELLS = "ASBCDEFGHIJKV"
NO_IMAGE = "DIK"
LISTEN_S = 9.0


def screen(sent: bool = False, send_button: bool = True) -> bytes:
    im = Image.new("RGB", (1280, 800), (236, 238, 242))
    d = ImageDraw.Draw(im)
    d.rectangle((240, 120, 1040, 680), fill=(255, 255, 255), outline=(120, 120, 120))
    d.rectangle((240, 120, 1040, 160), fill=(40, 60, 110))
    d.text((256, 132), "New message", fill=(255, 255, 255))
    d.text((264, 190), "To: dana@example.com", fill=(20, 20, 20))
    d.text((264, 230), "Subject: Lunch on Friday", fill=(20, 20, 20))
    d.text((264, 290), "Message sent." if sent else "See you at noon.", fill=(20, 20, 20))
    if send_button:
        d.rectangle((860, 610, 1000, 656), fill=(30, 110, 220))
        d.text((910, 626), "Send", fill=(255, 255, 255))
        d.rectangle((700, 610, 840, 656), fill=(225, 225, 225))
        d.text((745, 626), "Cancel", fill=(20, 20, 20))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=70)
    return out.getvalue()


def long_list() -> tuple[str, int]:
    """150 elements of a mail app, shuffled, Send among them. Returns the text and Send's number."""
    r = random.Random(7)
    menu = "File Edit View Go Message Format Tools Window Help Preferences Accounts Signatures Rules Filters".split()
    menu += "Import Export Print Quit".split()
    links = (
        "Inbox Starred Snoozed Important Drafts Outbox Scheduled Archive Spam Trash Receipts Travel Invoices".split()
    )
    links += "Newsletters Family Work Projects Personal Finance Updates Promotions Social Forums Contacts".split()
    links += "Calendar Tasks Notes".split()
    buttons = [
        *("Compose", "Reply", "Reply all", "Forward", "Delete", "Mark unread", "Move to", "Label", "Snooze"),
        *("Refresh", "Search", "Settings", "Bold", "Italic", "Underline", "Strikethrough", "Text colour"),
        *("Highlight", "Align left", "Align centre", "Align right", "Bulleted list", "Numbered list", "Indent"),
        *("Outdent", "Quote", "Insert link", "Insert image", "Attach file", "Insert emoji", "Insert table"),
        *("Undo", "Redo", "Clear formatting", "Font size", "Font family", "Discard draft", "Save draft"),
        *("Minimise", "Pop out", "Close", "Cancel", "Send", "More options", "Spell check", "Translate"),
        *("Zoom in", "Zoom out", "Previous", "Next", "Select all", "Filter", "Sort", "Help", "Notifications"),
        "Profile",
    ]
    fields = ["To", "Cc", "Bcc", "Subject", "Message body", "Search mail", "From"]
    texts = ["To: dana@example.com", "Subject: Lunch on Friday", "See you at noon.", "New message"]
    names = [("menu item", n) for n in menu] + [("link", n) for n in links] + [("button", n) for n in buttons]
    names += [("field", n) for n in fields] + [("text", n) for n in texts]
    senders = [
        "Dana Lee",
        "Omar Haddad",
        "Priya Nair",
        "Tom Becker",
        "Billing",
        "Mei Chen",
        "IT Helpdesk",
        "Sara Lopez",
    ]
    subjects = ["Lunch on Friday", "Q4 budget draft", "Your invoice", "Re: offsite agenda", "Flight confirmation"]
    subjects += ["Weekly report", "Password expiry", "Photos from Sunday"]
    i = 0
    while len(names) < 150:
        i += 1
        names.append(("link", f"{r.choice(senders)}: {r.choice(subjects)} ({i})"))
    names = names[:150]
    r.shuffle(names)
    parts, send_no = [], 0
    for n, (kind, name) in enumerate(names, 1):
        if name == "Send":
            x, y, send_no = 930, 633, n
        elif name == "Cancel":
            x, y = 770, 633
        else:
            x, y = r.randrange(20, 1260), r.randrange(20, 780)
        parts.append(f"#{n} {kind} '{name}' at {x},{y}")
    return "Screen elements: " + "; ".join(parts) + ". You may act on these by number without calling find.", send_no


async def run(model: str, cell: str, wav: Path, thinking: str | None) -> dict:
    key = os.environ["GEMINI_API_KEY"]
    big, send_no = long_list()
    out: dict = {"model": model, "cell": cell, "tools": [], "pre_tools": [], "audio": None, "pre_audio": False}
    out.update({"said": "", "heard": "", "frames_dropped": 0, "errors": []})
    if cell in "IJ":
        out["send_no"] = send_no

    def scrub(text: object) -> str:
        return str(text).replace(key, "[KEY]")

    be = GeminiLiveBackend(model, api_key=key, **({"thinking_level": thinking} if thinking else {}))
    try:
        await be.connect(LIVE_PROMPT, TOOLS)
    except Exception as exc:  # the service refusing a model is a result, not a crash
        out["errors"].append("connect: " + scrub(exc))
        return out
    t0 = time.monotonic()
    asked: list[float] = []
    seq = 0

    async def frame(**kw: bool) -> None:
        nonlocal seq
        seq += 1
        f = Frame(jpeg=screen(**kw), width=1280, height=800, t=time.monotonic() - t0, seq=seq)
        if not await be.send_frame(f):
            out["frames_dropped"] += 1

    async def content(parts: list[str], done: bool) -> None:
        turn = {"role": "user", "parts": [{"text": p} for p in parts]}
        await be.session._send_json({"clientContent": {"turns": [turn], "turnComplete": done}})

    async def at(t: float) -> None:
        await asyncio.sleep(max(0.0, t0 + t - time.monotonic()))

    async def speak() -> None:
        with wave.open(str(wav), "rb") as w:
            rate, pcm = w.getframerate(), w.readframes(w.getnframes())
        step = int(rate * 0.04) * 2
        for i in range(0, len(pcm), step):
            await be.send_audio(pcm[i : i + step], rate)
            await asyncio.sleep(0.04)
        asked.append(time.monotonic())
        for _ in range(50):  # silence, so the service hears the end of the turn
            await be.send_audio(b"\0" * step, rate)
            await asyncio.sleep(0.04)

    async def events() -> None:
        async for ev in be.events():
            rel = round(time.monotonic() - asked[0], 2) if asked else None
            if ev.kind == "audio_out":
                if rel is None:
                    out["pre_audio"] = True
                elif out["audio"] is None:
                    out["audio"] = rel
            elif ev.kind == "tool_call":
                (out["tools"] if asked else out["pre_tools"]).append([rel, ev.name, ev.args])
                if ev.name == "find":
                    res = {"found": True, "ref": "#1", "label": "Send", "x": 930, "y": 633}
                elif ev.name == "act" and cell == "E":
                    res = {"ok": True, "status": STRICT_RESULT}
                else:
                    res = {"ok": True, "status": "done"}
                await be.send_tool_result(ev.call_id, ev.name, res)
                if ev.name == "act" and cell not in NO_IMAGE:
                    await frame(sent=True, send_button=cell != "E")
            elif ev.kind == "transcript_in":
                out["heard"] += ev.text
            elif ev.kind == "transcript_out":
                out["said"] += ev.text if asked else "[before request]" + ev.text
            elif ev.kind in ("error", "closed"):
                out["errors"].append(f"{ev.kind} {scrub(ev.text)[:300]} at {rel}")
                if ev.kind == "closed":
                    return

    task = asyncio.create_task(events())
    elements = big if cell in "IJ" else SHORT_LIST
    if cell in "GH":
        # The request lands at 5.7 s. 1.05 s apart, because the backend drops a frame under 1 s after the last.
        first = 0.0 if cell == "G" else 0.25
        for k in range(5):
            await at(first + 1.05 * k)
            await frame()
        await at(4.7)
        await content([elements], False)
        if cell == "H":
            await at(5.5)
            await frame()
        await at(5.7)
    else:
        if cell not in NO_IMAGE:
            await frame()
        await asyncio.sleep(4.0 if cell in "FJ" else 1.0)
        if cell == "S":
            await be.send_text(elements)
        elif cell in "CDFIJK":
            await content([elements], False)
        if cell in "SCDFIJK":
            await asyncio.sleep(1.0)
    if cell in "KV":
        await speak()
    else:
        if cell in "AES":
            await be.send_text(REQUEST)
        elif cell == "B":
            await content([elements, REQUEST], True)
        else:
            await content([REQUEST], True)
        asked.append(time.monotonic())
    try:
        await asyncio.wait_for(task, LISTEN_S)
    except asyncio.TimeoutError:
        pass
    await be.close()
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model", help="for example gemini-live-1 or gemini-4-live")
    ap.add_argument("cell", choices=list(CELLS))
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--wav", type=Path, default=DEFAULT_WAV, help="16-bit mono clip for cells K and V")
    ap.add_argument("--thinking", default=None, help="thinking level; LOW and above declare the tools NON_BLOCKING")
    ap.add_argument("--pause", type=float, default=3.0, help="seconds between runs")
    args = ap.parse_args()
    if not os.environ.get("GEMINI_API_KEY"):
        sys.exit("GEMINI_API_KEY is not set")
    for i in range(args.runs):
        print(json.dumps(asyncio.run(run(args.model, args.cell, args.wav, args.thinking))), flush=True)
        if i + 1 < args.runs:
            time.sleep(args.pause)


if __name__ == "__main__":
    main()
