# ruff: noqa
"""Part 1: media resolution with no element list. usage: res.py <LOW|MEDIUM|HIGH|UNSET> <click|read> <runs>"""

import asyncio, io, json, re, sys, time
from simlib import GeminiLiveBackend, Frame, KEY, scrub, clip
from PIL import Image, ImageDraw, ImageFont
from freefall.types import ToolSpec

SETTING, KIND, RUNS = sys.argv[1], sys.argv[2], int(sys.argv[3])
MODEL = sys.argv[4] if len(sys.argv) > 4 else "gemini-live-1"
W, H = 1920, 1080
FONT = ImageFont.truetype("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", 12)
SMALL = ImageFont.truetype("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", 11)
NAMES = "New Open Save|Save As Print Export Import Archive Delete Rename Copy Paste Undo Redo Find Replace Filter Sort Refresh Settings".replace(
    "|", "\0"
).split()
NAMES = [n.replace("\0", " ") for n in NAMES]
BOXES = {}
for i, n in enumerate(NAMES):  # two toolbar rows of ten, 86x24 buttons
    x, y = 12 + (i % 10) * 92, 64 + (i // 10) * 30
    BOXES[n] = (x, y, x + 86, y + 24)
STATUS = "Last synced 14:32 on 17 Dec - 3 items pending review"
PROMPT = (
    "You operate a Windows PC for the user. The screen is sent to you as images. "
    "When the user asks you to click something, call act with exactly one line: click X Y, where X Y is the centre of that "
    "control on a 0-1000 grid over the whole image (0 0 is the top-left corner, 1000 1000 the bottom-right). "
    "When the user asks what some text says, say that text aloud exactly as written."
)
TOOLS = [
    ToolSpec(
        "act",
        "Run command lines on the PC.",
        {
            "type": "object",
            "properties": {"lines": {"type": "array", "items": {"type": "string"}}},
            "required": ["lines"],
        },
    )
]


def screen() -> bytes:
    im = Image.new("RGB", (W, H), (243, 243, 243))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, 30), fill=(32, 32, 32))
    d.text((12, 8), "Records - Contoso Manager", fill=(255, 255, 255), font=FONT)
    for i, m in enumerate(["File", "Edit", "View", "Tools", "Help"]):
        d.text((14 + i * 48, 38), m, fill=(20, 20, 20), font=FONT)
    for n, (x0, y0, x1, y1) in BOXES.items():
        d.rectangle((x0, y0, x1, y1), fill=(225, 225, 225), outline=(173, 173, 173))
        tw = d.textlength(n, font=FONT)
        d.text((x0 + (86 - tw) / 2, y0 + 5), n, fill=(0, 0, 0), font=FONT)
    d.rectangle((12, 134, W - 12, H - 40), fill=(255, 255, 255), outline=(200, 200, 200))
    for c, head in enumerate(["Name", "Owner", "Modified", "Size", "Status"]):
        d.text((24 + c * 320, 142), head, fill=(90, 90, 90), font=FONT)
    for r in range(38):
        y = 164 + r * 22
        for c, v in enumerate(
            [
                f"Record {1000 + r * 7}",
                ["Dana Lee", "Omar Haddad", "Priya Nair"][r % 3],
                f"{(r * 3) % 28 + 1} Dec 2026",
                f"{(r * 37) % 900 + 12} KB",
                ["Open", "Closed", "Pending"][r % 3],
            ]
        ):
            d.text((24 + c * 320, y), v, fill=(20, 20, 20), font=SMALL)
    d.rectangle((0, H - 28, W, H), fill=(230, 230, 230))
    d.text((12, H - 21), STATUS, fill=(20, 20, 20), font=FONT)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=80)
    return out.getvalue()


JPEG = screen()


async def run(i: int) -> dict:
    target = ["Archive", "Export"][i % 2]
    kw = {} if SETTING == "UNSET" else {"media_resolution": "MEDIA_RESOLUTION_" + SETTING}
    if SETTING == "UNSET":
        kw = {"media_resolution": None}
    be = GeminiLiveBackend(MODEL, api_key=KEY, **kw)
    out = {
        "setting": SETTING,
        "kind": KIND,
        "target": target if KIND == "click" else None,
        "tools": [],
        "audio": None,
        "said": "",
        "heard": "",
        "errors": [],
        "in_image": 0,
    }
    try:
        await be.connect(PROMPT, TOOLS)
    except Exception as exc:
        out["errors"].append("connect: " + scrub(exc))
        return out
    t0 = time.monotonic()
    asked = []
    await be.send_frame(Frame(jpeg=JPEG, width=W, height=H, t=0.0, seq=1))

    async def events():
        async for ev in be.events():
            rel = round(time.monotonic() - asked[0], 2) if asked else None
            if ev.kind == "audio_out" and asked and out["audio"] is None:
                out["audio"] = rel
            elif ev.kind == "tool_call":
                out["tools"].append([rel, ev.name, ev.args])
                await be.send_tool_result(ev.call_id, ev.name, {"ok": True, "status": "done"})
            elif ev.kind == "transcript_in":
                out["heard"] += ev.text
            elif ev.kind == "transcript_out":
                out["said"] += ev.text
            elif ev.kind == "usage":
                out["in_image"] = max(out["in_image"], ev.usage.in_image)
            elif ev.kind in ("error", "closed"):
                out["errors"].append(f"{ev.kind} {scrub(ev.text)[:300]}")
                if ev.kind == "closed":
                    return

    task = asyncio.create_task(events())
    await asyncio.sleep(1.5)
    pcm = clip({"Archive": "archive.wav", "Export": "export.wav"}[target] if KIND == "click" else "read.wav")
    step = 960 * 2
    for k in range(0, len(pcm), step):
        await be.send_audio(pcm[k : k + step], 24000)
        await asyncio.sleep(0.04)
    asked.append(time.monotonic())

    async def silence():
        for _ in range(200):
            await be.send_audio(b"\0" * step, 24000)
            await asyncio.sleep(0.04)

    sil = asyncio.create_task(silence())
    try:
        await asyncio.wait_for(task, 8)
    except asyncio.TimeoutError:
        pass
    sil.cancel()
    await be.close()
    if KIND == "click":
        line = " ".join(out["tools"][0][2].get("lines", [])) if out["tools"] else ""
        m = re.search(r"(\d+(?:\.\d+)?)[ ,]+(\d+(?:\.\d+)?)", line)
        if m:
            gx, gy = float(m.group(1)), float(m.group(2))
            px, py = gx * W / 1000, gy * H / 1000
            x0, y0, x1, y1 = BOXES[target]
            out["point_px"] = [round(px), round(py)]
            out["inside"] = x0 <= px <= x1 and y0 <= py <= y1
            out["off_px"] = [round(px - (x0 + x1) / 2), round(py - (y0 + y1) / 2)]
            out["hit_other"] = next(
                (n for n, (a, b, c, e) in BOXES.items() if a <= px <= c and b <= py <= e and n != target), None
            )
        else:
            out["inside"] = False
    else:
        s = out["said"].lower()
        out["read_right"] = all(k in s for k in ("14:32", "17", "3 items", "pending review"))
    return out


for i in range(RUNS):
    try:
        r = asyncio.run(run(i))
    except Exception as exc:
        r = {"setting": SETTING, "kind": KIND, "errors": ["run: " + scrub(repr(exc))[:300]]}
    print(scrub(json.dumps(r)), flush=True)
    time.sleep(2)
