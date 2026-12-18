"""Main's code against the branch, per task and arm, from the passes of 18 December.

    SCORECARD_DIR=<scorecard folder> python compare.py runs

Arms: (code, silence). Prints right/total and the median first act per task,
the totals, and the voice measures: Live talking before the user finished
(spoke_mid), a call that came mid-request (calls_mid), the first voice heard
(end_to_first_heard_s), held and dropped voice."""

import json
import os
import statistics
import sys

sys.path.insert(0, os.environ["SCORECARD_DIR"])  # scorecard/ from bench/live
os.environ.setdefault("GEMINI_API_KEY", "x")
import scorecard as sc  # noqa: E402

RUNS = sys.argv[1]
FILES = {
    "main": ("main-g4-pause.jsonl", "main-g4-tasks.jsonl"),
    "branch": ("branch-g4-pause.jsonl", "branch-g4-tasks.jsonl"),
}


def t_of(tid, r):
    if tid == 9:
        return r.get("end_to_first_audio_s")
    if tid == 18:
        return None
    if tid in (26, 27):
        return r["tools"][0][0] if r.get("tools") else None
    return sc.first_act(tid, r)


def pct(ts, f):
    return ts[min(len(ts) - 1, int(len(ts) * f))]


rows = []
for code, names in FILES.items():
    for n in names:
        p = os.path.join(RUNS, n)
        if not os.path.exists(p):
            continue
        for line in open(p):
            r = json.loads(line)
            if "run error" in r.get("note", ""):
                continue
            ms = r.get("silence") or "700"
            rows.append((code, ms, int(r["scenario"]), "pause" in n, r))

arms = [("main", "400"), ("branch", "400"), ("main", "700"), ("branch", "700")]


def table(pause: bool):
    tids = sorted({t for c, m, t, p, r in rows if p == pause})
    print("| # | " + " | ".join(f"{c} {m}" for c, m in arms) + " |")
    print("|---|" + "---:|" * len(arms))
    tot = {a: [0, 0, []] for a in arms}
    for tid in tids:
        cells = []
        for a in arms:
            rs = [r for c, m, t, p, r in rows if (c, m) == a and t == tid and p == pause]
            ok = sum(bool(r.get("passed")) for r in rs)
            ts = [x for x in (t_of(tid, r) for r in rs) if x is not None]
            tot[a][0] += ok
            tot[a][1] += len(rs)
            if tid not in (9, 18, 29):
                tot[a][2] += ts
            cells.append(
                f"{ok}/{len(rs)}, {statistics.median(ts):.2f}" if ts and rs else (f"{ok}/{len(rs)}" if rs else "-")
            )
        print(f"| {tid} | " + " | ".join(cells) + " |")
    for a in arms:
        ts = sorted(tot[a][2])
        if not ts:
            continue
        print(
            f"{a[0]} {a[1]}: right {tot[a][0]}/{tot[a][1]}; first act median {statistics.median(ts):.2f} s, p25 {pct(ts, 0.25):.2f}, p75 {pct(ts, 0.75):.2f}, p90 {pct(ts, 0.9):.2f} (n={len(ts)})"
        )


def voice(pause: bool):
    for a in arms:
        rs = [r for c, m, t, p, r in rows if (c, m) == a and p == pause]
        if not rs:
            continue
        spoke = sum(bool(r.get("spoke_mid")) for r in rs)
        calls = sum(bool(r.get("calls_mid")) for r in rs)
        heard = sorted(x for x in (r.get("end_to_first_heard_s") for r in rs) if isinstance(x, (int, float)))
        held = sum(r.get("voice_held") or 0 for r in rs)
        dropped = sum(r.get("voice_dropped") or 0 for r in rs)
        med = f"{statistics.median(heard):.2f}" if heard else "-"
        early = sum(1 for x in heard if x < 0.7)
        print(
            f"{a[0]} {a[1]}: runs {len(rs)}; spoke before the user finished {spoke}; call mid-request {calls}; first voice median {med} s, under 0.7 s {early} of {len(heard)}; held {held}, dropped {dropped}"
        )


for pause in (True, False):
    print("\n## " + ("Pause tasks" if pause else "The 30 tasks"))
    table(pause)
    voice(pause)
