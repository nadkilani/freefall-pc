"""Option 2: act on a simple spoken click with no model, from the scorecard's own clips and screens.

For each scorecard task: what the user said (its clips), transcribed on this machine
with the app's offline model (parakeet:v3); a strict matcher that fires only for a
whole request of the form "click/press/tap/select/open [on] [the] NAME [ROLE] [please...]"
naming exactly one enabled element on the task's screen; that click applied to the
task's simulated app; and the task's own judge. A task where the matcher does not
fire goes to the model as today. Latency: the end of speech found locally (an
energy endpoint holding SILENCE_MS of quiet, the same hold Gemini is given), plus
the measured transcription time, plus an allowance of 25 ms for the click itself."""
import asyncio
import json
import os
import re
import sys
import time
HERE = os.environ["SCORECARD_DIR"]  # scorecard/ from bench/live, beside a src/ of the code under test
sys.path.insert(0, HERE)
os.environ.setdefault("FREEFALL_MODELS_DIR", os.path.expanduser("~/.freefall-models"))
import scorecard as sc  # noqa: E402
from freefall.audio.local_speech import Model  # noqa: E402
from freefall.capture.ring import FrameRing  # noqa: E402
from freefall.clock import SessionClock  # noqa: E402

SILENCE_MS = int(os.environ.get("SILENCE_MS", "300"))
CLICK_MS = 25  # an allowance for the client's click after the line; not measured here
TIMING = os.environ.get("TIMING") == "1"
ROLE_WORDS = {"button": {"button"}, "link": {"link"}, "checkbox": {"checkbox"}, "check box": {"checkbox"},
              "box": {"checkbox"}, "tab": {"tab"}, "menu": {"menuitem", "menu"}, "item": {"menuitem", "row", "listitem"},
              "option": {"radio", "option", "listitem"}, "row": {"row", "listitem"}, "field": {"field", "textfield"}}
VERBS = r"(?:click|press|tap|select|open|hit)"
POLITE = r"(?:\s+(?:for me|please|right away|now|thanks|thank you))*"
PAT = re.compile(rf"^(?:please\s+)?{VERBS}(?:\s+on)?(?:\s+the)?\s+(?P<name>.+?){POLITE}$", re.I)
NOT_SIMPLE = re.compile(r"\b(then|and|again|times|twice|when|wait|no|not|after|until|before|if)\b|\d", re.I)


def norm(t):
    return re.sub(r"\s+", " ", re.sub(r"[^\w&+'\- ]", " ", t.lower())).strip()


def match(text, elements):
    """The one element a simple click names, or None (the model handles it)."""
    sentences = [s for s in re.split(r"[.!?]+", text) if s.strip()]
    if len(sentences) != 1 or NOT_SIMPLE.search(text.replace(",", " ")):
        return None
    m = PAT.match(norm(sentences[0]))
    if not m:
        return None
    name, roles = m["name"].strip(), None
    for word, rs in sorted(ROLE_WORDS.items(), key=lambda kv: -len(kv[0])):
        if name.endswith(" " + word):
            name, roles = name[: -len(word) - 1].strip(), rs
            break
    hits = [e for e in elements if e.get("enabled", True) is not False and norm(e.get("title", "")) == name
            and (roles is None or e.get("role") in roles)]
    return hits[0] if len(hits) == 1 else None


def endpoint_ms(chunk_s=0.04, hold_ms=SILENCE_MS):
    """ms after the last voiced chunk at which SILENCE_MS of quiet has been heard: the mic's
    chunks are judged when complete, so the hold ends on the first chunk boundary past it."""
    import math

    return math.ceil(hold_ms / 1000 / chunk_s) * chunk_s * 1000


class Rec:
    """Stands in for scorecard.Run: records which clips a task's script speaks."""
    def __init__(self, sim):
        self.sim, self.said, self.ends = sim, [], [0.0]
        self.agent = type("A", (), {"metrics": type("M", (), {"tool_calls": []})(), "tasks": [], "cancel_tools": lambda s: []})()
    async def say(self, name):
        self.said.append(name)
        return 0.0
    async def settle(self, *a, **k):
        return None
    def __getattr__(self, k):
        raise AttributeError(k)


async def clips_of(script, sim):
    r = Rec(sim)
    try:
        await asyncio.wait_for(script(r), 2)
    except Exception:
        pass
    return r.said


def main():
    model = Model(os.environ.get("ASR", "parakeet:v3"))
    model.transcribe(b"\0\0" * 24000, 24000)  # warm
    rows = []
    for tid, (name, (cls, script, judge), _rule) in sorted(sc.TASKS.items()):
        if tid >= 100:
            continue
        sim = cls(FrameRing(), SessionClock())
        said = asyncio.run(clips_of(script, sim))
        heard, asr_ms = [], []
        for c in said:
            pcm = b"\0\0" * int(24000 * 0.3) + sc.clip(c) + b"\0\0" * int(24000 * SILENCE_MS / 1000)  # lead-in, and the quiet that ended it
            t = time.perf_counter()
            text = model.transcribe(pcm, 24000)
            asr_ms.append((time.perf_counter() - t) * 1000)
            heard.append(text)
        row = dict(task=tid, name=name, clips=said, heard=heard, asr_ms=[round(x) for x in asr_ms])
        if len(said) == 1:
            e = match(heard[0], sim.elements())
            if e is not None:
                x, y = e["x"] + e["w"] // 2, e["y"] + e["h"] // 2
                sim.apply(f"click {x} {y}")
                res = dict(acts=[(0.0, f"click {x} {y}", e.get("title"))], tools=[], said=[], heard=heard, trace=[],
                           end_to_first_audio_s=None, skips=0, errors=[])
                try:
                    ok, _ = judge(res, sim)
                except Exception:
                    ok = None
                row.update(fired=f'{e.get("role")} "{e.get("title")}"', right=ok,
                           local_ms=round(endpoint_ms() + asr_ms[0] + CLICK_MS))
        rows.append(row)
        print(json.dumps(row), flush=True)


main()
